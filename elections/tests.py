from django.conf import settings
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .management.commands.import_legacy_data import is_empty_polling_unit, parse_dump
from .models import (
    AnnouncedLGAResult,
    LGA,
    Party,
    PollingUnit,
    PollingUnitResult,
    State,
    Ward,
)


class SuppliedSQLTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dump = (settings.BASE_DIR / "bincom_test.sql").read_text(encoding="latin1")
        cls.tables = parse_dump(cls.dump)

    def test_source_counts_and_clean_polling_unit_split(self):
        tables = self.tables
        self.assertEqual(len(tables["states"]), 37)
        self.assertEqual(len(tables["lga"]), 25)
        self.assertEqual(len(tables["ward"]), 263)
        self.assertEqual(len(tables["polling_unit"]), 272)
        self.assertEqual(len(tables["party"]), 9)
        self.assertEqual(len(tables["announced_pu_results"]), 150)
        self.assertEqual(len(tables["announced_lga_results"]), 225)

        valid_units = [row for row in tables["polling_unit"] if not is_empty_polling_unit(row)]
        placeholders = [row for row in tables["polling_unit"] if is_empty_polling_unit(row)]
        self.assertEqual(len(valid_units), 102)
        self.assertEqual(len(placeholders), 170)

    def test_import_loads_only_102_mappable_polling_units(self):
        call_command("import_legacy_data", verbosity=0)

        self.assertEqual(State.objects.count(), 37)
        self.assertEqual(LGA.objects.count(), 25)
        self.assertEqual(Ward.objects.count(), 263)
        self.assertEqual(Party.objects.count(), 9)
        self.assertEqual(PollingUnit.objects.count(), 102)
        self.assertEqual(PollingUnitResult.objects.count(), 150)
        self.assertEqual(AnnouncedLGAResult.objects.count(), 225)
        self.assertFalse(PollingUnit.objects.filter(lga__isnull=True).exists())
        self.assertFalse(PollingUnit.objects.filter(ward__isnull=True).exists())

        corrected = PollingUnit.objects.select_related("lga", "ward").get(pk=16)
        self.assertEqual(corrected.lga.lga_code, 6)
        self.assertEqual(corrected.lga.lga_name, "Ethiope West")
        self.assertEqual(corrected.ward.uniqueid, 59)
        self.assertEqual(corrected.ward.lga_id, corrected.lga_id)

        self.assertFalse(PollingUnit.objects.filter(uniqueid__range=(110, 279)).exists())

    def test_import_is_repeatable(self):
        call_command("import_legacy_data", verbosity=0)
        call_command("import_legacy_data", verbosity=0)
        self.assertEqual(PollingUnit.objects.count(), 102)
        self.assertEqual(PollingUnitResult.objects.count(), 150)


class ElectionWorkflowTests(TestCase):
    def setUp(self):
        self.state = State.objects.create(state_id=25, state_name="Delta")
        self.lga = LGA.objects.create(
            uniqueid=15, lga_code=17, lga_name="Sapele", state=self.state
        )
        self.ward = Ward.objects.create(
            uniqueid=181, ward_code=8, ward_name="Sapele Ward 8", lga=self.lga
        )
        self.unit = PollingUnit.objects.create(
            uniqueid=8,
            polling_unit_id=6,
            lga=self.lga,
            ward=self.ward,
            polling_unit_number="DT1708006",
            polling_unit_name="Sapele Ward 8 PU",
        )
        self.pdp = Party.objects.create(id=1, party_id="PDP", party_name="PDP")
        self.dpp = Party.objects.create(id=2, party_id="DPP", party_name="DPP")
        PollingUnitResult.objects.create(
            result_id=111, polling_unit=self.unit, party=self.pdp,
            party_abbreviation="PDP", party_score=802,
        )
        PollingUnitResult.objects.create(
            result_id=112, polling_unit=self.unit, party=self.dpp,
            party_abbreviation="DPP", party_score=719,
        )
        AnnouncedLGAResult.objects.create(
            result_id=1, lga_code="17", party_abbreviation="PDP", party_score=99999,
        )

    def test_individual_polling_unit_page_shows_its_results(self):
        response = self.client.get(reverse("elections:polling_unit_detail", args=[8]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "802")
        self.assertContains(response, "719")
        self.assertContains(response, "Sapele Ward 8")

    def test_lga_total_comes_from_polling_unit_rows_only(self):
        response = self.client.get(
            reverse("elections:lga_results"), {"lga": self.lga.pk}
        )
        self.assertEqual(response.status_code, 200)
        totals = {
            row["party_abbreviation"]: row["total_votes"]
            for row in response.context["party_totals"]
        }
        self.assertEqual(totals["PDP"], 802)
        self.assertEqual(totals["DPP"], 719)
        self.assertNotEqual(totals["PDP"], 99999)

        comparison = {
            row["result_code"]: row["announced_score"]
            for row in response.context["comparison_rows"]
        }
        self.assertEqual(comparison["PDP"], 99999)

    def test_new_polling_unit_saves_one_result_for_every_party(self):
        response = self.client.post(reverse("elections:new_polling_unit"), {
            "lga": self.lga.pk,
            "ward": self.ward.pk,
            "polling_unit_name": "Test Polling Unit",
            # Even forged identifier values are ignored; the model generates them.
            "polling_unit_id": 999,
            "polling_unit_number": "USER-SUPPLIED-ID",
            "description": "Assessment test",
            "score_1": 50,
            "score_2": 25,
        })
        self.assertEqual(response.status_code, 302)
        created = PollingUnit.objects.get(polling_unit_name="Test Polling Unit")
        self.assertIsNotNone(created.pk)
        self.assertNotEqual(created.pk, self.unit.pk)
        self.assertEqual(created.polling_unit_id, 7)
        self.assertEqual(created.polling_unit_number, "DT1708007")
        self.assertEqual(created.lga_id, self.ward.lga_id)
        self.assertEqual(created.results.count(), 2)
        self.assertEqual(set(created.parties.values_list("pk", flat=True)), {1, 2})

    def test_new_polling_unit_form_has_no_manual_identifier_fields(self):
        response = self.client.get(reverse("elections:new_polling_unit"))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("polling_unit_id", response.context["form"].fields)
        self.assertNotIn("polling_unit_number", response.context["form"].fields)
        self.assertNotContains(response, 'name="polling_unit_id"')
        self.assertNotContains(response, 'name="polling_unit_number"')
        self.assertContains(response, "generated by the system")
