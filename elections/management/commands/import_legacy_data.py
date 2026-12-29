import re
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.core.management.color import no_style
from django.db import connection, transaction
from django.utils import timezone

from elections.models import (
    AnnouncedLGAResult,
    LGA,
    Party,
    PollingUnit,
    PollingUnitResult,
    State,
    Ward,
)


INSERT_PATTERN = re.compile(
    r"INSERT\s+INTO\s+`(?P<table>[^`]+)`\s*"
    r"\((?P<columns>.*?)\)\s*VALUES\s*(?P<values>.*?);",
    re.IGNORECASE | re.DOTALL,
)


def parse_value_rows(value_text):
    rows = []
    index = 0
    length = len(value_text)

    while index < length:
        while index < length and (value_text[index].isspace() or value_text[index] == ","):
            index += 1
        if index >= length:
            break
        if value_text[index] != "(":
            raise ValueError(f"Expected '(' near {value_text[index:index + 30]!r}")
        index += 1
        row = []

        while True:
            while index < length and value_text[index].isspace():
                index += 1
            if index < length and value_text[index] == ")":
                index += 1
                break

            if index < length and value_text[index] == "'":
                index += 1
                chars = []
                while index < length:
                    char = value_text[index]
                    if char == "\\" and index + 1 < length:
                        escaped = value_text[index + 1]
                        translation = {
                            "0": "\0", "b": "\b", "n": "\n", "r": "\r",
                            "t": "\t", "Z": "\x1a", "\\": "\\",
                            "'": "'", '"': '"',
                        }
                        chars.append(translation.get(escaped, escaped))
                        index += 2
                        continue
                    if char == "'":
                        if index + 1 < length and value_text[index + 1] == "'":
                            chars.append("'")
                            index += 2
                            continue
                        index += 1
                        break
                    chars.append(char)
                    index += 1
                else:
                    raise ValueError("Unterminated quoted SQL value.")
                row.append("".join(chars))
            else:
                start = index
                while index < length and value_text[index] not in ",)":
                    index += 1
                token = value_text[start:index].strip()
                if token.upper() == "NULL":
                    value = None
                elif re.fullmatch(r"[+-]?\d+", token):
                    value = int(token)
                elif re.fullmatch(r"[+-]?(?:\d+\.\d*|\d*\.\d+)", token):
                    value = float(token)
                else:
                    value = token
                row.append(value)

            while index < length and value_text[index].isspace():
                index += 1
            if index < length and value_text[index] == ",":
                index += 1
                continue
            if index < length and value_text[index] == ")":
                index += 1
                break
            raise ValueError(f"Unexpected SQL near {value_text[index:index + 40]!r}")

        rows.append(row)

    return rows


def parse_dump(sql_text):
    tables = {}
    for match in INSERT_PATTERN.finditer(sql_text):
        table = match.group("table").lower()
        columns = re.findall(r"`([^`]+)`", match.group("columns"))
        for values in parse_value_rows(match.group("values")):
            if len(values) != len(columns):
                raise ValueError(
                    f"{table}: expected {len(columns)} values, received {len(values)}"
                )
            tables.setdefault(table, []).append(dict(zip(columns, values)))
    return tables


def integer(value, default=0):
    if value in (None, ""):
        return default
    return int(value)


def source_datetime(value):
    if not value or str(value).startswith("0000-00-00"):
        return None
    parsed = datetime.strptime(str(value), "%Y-%m-%d %H:%M:%S")
    if settings.USE_TZ:
        return timezone.make_aware(parsed, timezone.get_current_timezone())
    return parsed


def is_empty_polling_unit(row):
    has_identity = any(
        str(row.get(field) or "").strip()
        for field in ("polling_unit_number", "polling_unit_name", "polling_unit_description")
    )
    has_administrative_id = any(
        integer(row.get(field)) > 0
        for field in ("polling_unit_id", "ward_id", "lga_id", "uniquewardid")
    )
    return not has_identity and not has_administrative_id


class Command(BaseCommand):
    help = "Populate the active database from the supplied bincom_test.sql dataset."

    def add_arguments(self, parser):
        parser.add_argument(
            "--file",
            default=str(settings.BASE_DIR / "bincom_test.sql"),
            help="SQL dump path. Defaults to bincom_test.sql beside manage.py.",
        )

    def handle(self, *args, **options):
        sql_path = Path(options["file"]).expanduser()
        if not sql_path.is_file():
            raise CommandError(
                f"Cannot find {sql_path}. Place bincom_test.sql beside manage.py "
                "or provide its path with --file."
            )

        try:
            tables = parse_dump(sql_path.read_text(encoding="latin1"))
        except (OSError, UnicodeError, ValueError) as exc:
            raise CommandError(f"Could not parse the supplied SQL dump: {exc}") from exc

        required = {
            "states", "lga", "ward", "polling_unit", "party",
            "announced_pu_results", "announced_lga_results",
        }
        missing = required.difference(tables)
        if missing:
            raise CommandError(
                "The SQL dump is missing INSERT data for: " + ", ".join(sorted(missing))
            )

        source_units = tables["polling_unit"]
        valid_units = [row for row in source_units if not is_empty_polling_unit(row)]
        placeholder_units = [row for row in source_units if is_empty_polling_unit(row)]
        valid_ids = {integer(row["uniqueid"]) for row in valid_units}
        result_unit_ids = {
            integer(row["polling_unit_uniqueid"])
            for row in tables["announced_pu_results"]
        }
        orphan_result_ids = result_unit_ids - valid_ids
        if orphan_result_ids:
            raise CommandError(
                "The source result table refers to polling-unit IDs that would be removed: "
                + ", ".join(map(str, sorted(orphan_result_ids)))
            )

        counts = {}
        corrections = []
        try:
            with transaction.atomic():
                states = self.import_states(tables["states"])
                parties = self.import_parties(tables["party"])
                lgas = self.import_lgas(tables["lga"], states)
                wards = self.import_wards(tables["ward"], lgas)

                self.remove_old_placeholders(placeholder_units)
                corrections = self.import_polling_units(valid_units, wards)

                counts["states"] = len(tables["states"])
                counts["lgas"] = len(tables["lga"])
                counts["wards"] = len(tables["ward"])
                counts["parties"] = len(tables["party"])
                counts["polling_units"] = len(valid_units)
                counts["polling_unit_results"] = self.import_pu_results(
                    tables["announced_pu_results"]
                )
                counts["announced_lga_results"] = self.import_lga_results(
                    tables["announced_lga_results"]
                )
                self.reset_sequences()
        except Exception as exc:
            raise CommandError(f"Import failed; transaction rolled back: {exc}") from exc

        self.stdout.write(self.style.SUCCESS("bincom_test.sql imported successfully."))
        self.stdout.write(f"Source file: {sql_path}")
        self.stdout.write(f"Target database: {connection.vendor}")
        self.stdout.write("Final imported records:")
        for table, count in counts.items():
            self.stdout.write(f"  {table}: {count}")
        self.stdout.write(f"  empty polling-unit placeholders removed: {len(placeholder_units)}")
        self.stdout.write(f"  polling-unit LGA IDs corrected from ward relationships: {len(corrections)}")
        for unit_id, old_code, new_code, lga_name in corrections:
            self.stdout.write(
                f"    polling unit {unit_id}: LGA code {old_code} -> {new_code} ({lga_name})"
            )
        self.stdout.write(
            self.style.SUCCESS(
                f"Location integrity: {counts['polling_units']} of "
                f"{counts['polling_units']} imported polling units have an LGA and ward."
            )
        )

    def import_states(self, rows):
        records = {}
        for row in rows:
            obj, _ = State.objects.update_or_create(
                state_id=integer(row["state_id"]),
                defaults={"state_name": row["state_name"]},
            )
            records[obj.state_id] = obj
        return records

    def import_parties(self, rows):
        records = {}
        for row in rows:
            obj, _ = Party.objects.update_or_create(
                id=integer(row["id"]),
                defaults={"party_id": row["partyid"], "party_name": row["partyname"]},
            )
            records[obj.party_id[:4].upper()] = obj
        return records

    def import_lgas(self, rows, states):
        records = {}
        for row in rows:
            state = states.get(integer(row["state_id"]))
            if state is None:
                raise ValueError(f"LGA {row['uniqueid']} references a missing state.")
            obj, _ = LGA.objects.update_or_create(
                uniqueid=integer(row["uniqueid"]),
                defaults={
                    "lga_code": integer(row["lga_id"]),
                    "lga_name": row["lga_name"],
                    "state": state,
                    "description": row.get("lga_description") or "",
                    "entered_by_user": row.get("entered_by_user") or "",
                    "date_entered": source_datetime(row.get("date_entered")),
                    "user_ip_address": row.get("user_ip_address") or "",
                },
            )
            records[obj.lga_code] = obj
        return records

    def import_wards(self, rows, lgas):
        records = {}
        for row in rows:
            lga = lgas.get(integer(row["lga_id"]))
            if lga is None:
                raise ValueError(
                    f"Ward {row['uniqueid']} references missing LGA code {row['lga_id']}."
                )
            obj, _ = Ward.objects.update_or_create(
                uniqueid=integer(row["uniqueid"]),
                defaults={
                    "ward_code": integer(row["ward_id"]),
                    "ward_name": row["ward_name"],
                    "lga": lga,
                    "description": row.get("ward_description") or "",
                    "entered_by_user": row.get("entered_by_user") or "",
                    "date_entered": source_datetime(row.get("date_entered")),
                    "user_ip_address": row.get("user_ip_address") or "",
                },
            )
            records[obj.uniqueid] = obj
        return records

    def remove_old_placeholders(self, placeholder_rows):
        placeholder_ids = [integer(row["uniqueid"]) for row in placeholder_rows]
        if not placeholder_ids:
            return

        old_placeholders = PollingUnit.objects.filter(
            uniqueid__in=placeholder_ids,
            polling_unit_id=0,
            polling_unit_number="",
            polling_unit_name="",
            description="",
        )
        old_placeholder_ids = list(old_placeholders.values_list("uniqueid", flat=True))
        linked_ids = list(
            PollingUnitResult.objects.filter(
                polling_unit_id__in=old_placeholder_ids
            ).values_list("polling_unit_id", flat=True).distinct()
        )
        if linked_ids:
            raise ValueError(
                "Cannot remove coordinate-only placeholder polling units because result "
                f"rows are attached to IDs: {', '.join(map(str, linked_ids))}."
            )
        old_placeholders.delete()

    def import_polling_units(self, rows, wards):
        corrections = []
        for row in rows:
            ward_uniqueid = integer(row.get("uniquewardid"), None)
            ward = wards.get(ward_uniqueid)
            if ward is None:
                raise ValueError(
                    f"Polling unit {row['uniqueid']} has no valid uniquewardid ({ward_uniqueid})."
                )
            lga = ward.lga
            source_lga_code = integer(row.get("lga_id"))
            if source_lga_code != lga.lga_code:
                corrections.append((
                    integer(row["uniqueid"]), source_lga_code,
                    lga.lga_code, lga.lga_name,
                ))

            if lga.state.state_id != 25:
                raise ValueError(
                    f"Polling unit {row['uniqueid']} resolves outside Delta State."
                )

            PollingUnit.objects.update_or_create(
                uniqueid=integer(row["uniqueid"]),
                defaults={
                    "polling_unit_id": integer(row["polling_unit_id"]),
                    "lga": lga,
                    "ward": ward,
                    "polling_unit_number": str(row.get("polling_unit_number") or "").strip(),
                    "polling_unit_name": str(row.get("polling_unit_name") or "").strip(),
                    "description": row.get("polling_unit_description") or "",
                    "entered_by_user": row.get("entered_by_user") or "",
                    "date_entered": source_datetime(row.get("date_entered")),
                    "user_ip_address": row.get("user_ip_address") or "",
                },
            )
        return corrections

    def import_pu_results(self, rows):
        for row in rows:
            polling_unit_id = integer(row["polling_unit_uniqueid"])
            abbreviation = str(row["party_abbreviation"]).strip().upper()
            party_id = "LABOUR" if abbreviation == "LABO" else abbreviation
            try:
                polling_unit = PollingUnit.objects.get(pk=polling_unit_id)
                party = Party.objects.get(party_id=party_id)
            except (PollingUnit.DoesNotExist, Party.DoesNotExist) as exc:
                raise ValueError(
                    f"Result {row.get('result_id')} references missing polling unit "
                    f"{polling_unit_id} or party {abbreviation}."
                ) from exc

            PollingUnitResult.objects.update_or_create(
                result_id=integer(row["result_id"]),
                defaults={
                    "polling_unit": polling_unit,
                    "party": party,
                    "party_abbreviation": abbreviation,
                    "party_score": integer(row["party_score"]),
                    "entered_by_user": row.get("entered_by_user") or "",
                    "date_entered": source_datetime(row.get("date_entered")),
                    "user_ip_address": row.get("user_ip_address") or "",
                },
            )
        return len(rows)

    def import_lga_results(self, rows):
        for row in rows:
            AnnouncedLGAResult.objects.update_or_create(
                result_id=integer(row["result_id"]),
                defaults={
                    "lga_code": str(row["lga_name"]),
                    "party_abbreviation": row["party_abbreviation"],
                    "party_score": integer(row["party_score"]),
                    "entered_by_user": row.get("entered_by_user") or "",
                    "date_entered": source_datetime(row.get("date_entered")),
                    "user_ip_address": row.get("user_ip_address") or "",
                },
            )
        return len(rows)

    def reset_sequences(self):
        models = [LGA, Ward, Party, PollingUnit, PollingUnitResult, AnnouncedLGAResult]
        for statement in connection.ops.sequence_reset_sql(no_style(), models):
            with connection.cursor() as cursor:
                cursor.execute(statement)
