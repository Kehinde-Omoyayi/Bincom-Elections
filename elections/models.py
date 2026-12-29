from django.db import models, transaction
from django.db.models import Max


class State(models.Model):
    state_id = models.IntegerField(primary_key=True)
    state_name = models.CharField(max_length=50)

    class Meta:
        db_table = "states"
        ordering = ["state_name"]

    def __str__(self):
        return self.state_name


class LGA(models.Model):
    # uniqueid is the primary key; lga_code is the source lga.lga_id value.
    uniqueid = models.AutoField(primary_key=True)
    lga_code = models.IntegerField(unique=True)
    lga_name = models.CharField(max_length=50)
    state = models.ForeignKey(State, on_delete=models.PROTECT, related_name="lgas")
    description = models.TextField(blank=True)
    entered_by_user = models.CharField(max_length=50, blank=True)
    date_entered = models.DateTimeField(null=True, blank=True)
    user_ip_address = models.CharField(max_length=50, blank=True)

    class Meta:
        db_table = "lga"
        ordering = ["lga_name"]

    def __str__(self):
        return self.lga_name


class Ward(models.Model):
    # uniqueid is the ward record key used by polling_unit.uniquewardid.
    uniqueid = models.AutoField(primary_key=True)
    ward_code = models.IntegerField()
    ward_name = models.CharField(max_length=50)
    lga = models.ForeignKey(LGA, on_delete=models.PROTECT, related_name="wards")
    description = models.TextField(blank=True)
    entered_by_user = models.CharField(max_length=50, blank=True)
    date_entered = models.DateTimeField(null=True, blank=True)
    user_ip_address = models.CharField(max_length=50, blank=True)

    class Meta:
        db_table = "ward"
        ordering = ["ward_name"]

    def __str__(self):
        return f"{self.ward_name} ({self.lga.lga_name})"


class Party(models.Model):
    id = models.AutoField(primary_key=True)
    party_id = models.CharField(max_length=11, unique=True)
    party_name = models.CharField(max_length=11)

    class Meta:
        db_table = "party"
        ordering = ["id"]

    @property
    def result_code(self):
        # The legacy result column is CHAR(4), so LABOUR appears as LABO.
        return self.party_id[:4].upper()

    def __str__(self):
        return self.party_name


class PollingUnit(models.Model):
    uniqueid = models.AutoField(primary_key=True)
    polling_unit_id = models.IntegerField()
    lga = models.ForeignKey(LGA, on_delete=models.PROTECT, related_name="polling_units")
    ward = models.ForeignKey(Ward, on_delete=models.PROTECT, related_name="polling_units")
    polling_unit_number = models.CharField(max_length=50)
    polling_unit_name = models.CharField(max_length=50)
    description = models.TextField(blank=True)
    entered_by_user = models.CharField(max_length=50, blank=True)
    date_entered = models.DateTimeField(null=True, blank=True)
    user_ip_address = models.CharField(max_length=50, blank=True)

    parties = models.ManyToManyField(
        Party,
        through="PollingUnitResult",
        related_name="polling_units",
        blank=True,
    )

    class Meta:
        db_table = "polling_unit"
        ordering = ["uniqueid"]

    def save(self, *args, **kwargs):
        """Generate all polling-unit identifiers for new application records.

        The legacy SQL import supplies explicit primary keys and identifiers,
        so those source values are preserved. A newly created record without
        an explicit primary key receives its database PK automatically, a
        ward-scoped polling_unit_id, and a formatted polling_unit_number.
        """
        if self._state.adding and self.pk is None:
            database = kwargs.get("using") or self._state.db or "default"
            if not self.ward_id:
                raise ValueError("A ward is required before generating a polling-unit ID.")

            with transaction.atomic(using=database):
                ward = (
                    Ward.objects.using(database)
                    .select_for_update()
                    .select_related("lga")
                    .get(pk=self.ward_id)
                )
                current_max = (
                    type(self).objects.using(database)
                    .filter(ward_id=ward.pk)
                    .aggregate(value=Max("polling_unit_id"))["value"]
                    or 0
                )
                self.polling_unit_id = current_max + 1
                self.polling_unit_number = (
                    f"DT{ward.lga.lga_code:02d}"
                    f"{ward.ward_code:02d}"
                    f"{self.polling_unit_id:03d}"
                )
                # The ward's LGA is authoritative; never trust a separately
                # supplied LGA ID when creating a new polling-unit record.
                self.lga_id = ward.lga_id
                super().save(*args, **kwargs)
            return

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.polling_unit_name} ({self.polling_unit_number})"


class PollingUnitResult(models.Model):
    result_id = models.AutoField(primary_key=True)
    polling_unit = models.ForeignKey(
        PollingUnit, on_delete=models.CASCADE, related_name="results"
    )
    party = models.ForeignKey(
        Party, on_delete=models.PROTECT, related_name="polling_unit_results"
    )
    party_abbreviation = models.CharField(max_length=4)
    party_score = models.IntegerField()
    entered_by_user = models.CharField(max_length=50, blank=True)
    date_entered = models.DateTimeField(null=True, blank=True)
    user_ip_address = models.CharField(max_length=50, blank=True)

    class Meta:
        db_table = "announced_pu_results"
        ordering = ["result_id"]
        # Repeated source submissions are preserved; no unique party/unit key.

    def __str__(self):
        return f"{self.party_abbreviation}: {self.party_score}"


class AnnouncedLGAResult(models.Model):
    result_id = models.AutoField(primary_key=True)
    # In the source dump this column is the LGA code stored as text.
    lga_code = models.CharField(max_length=50)
    party_abbreviation = models.CharField(max_length=4)
    party_score = models.IntegerField()
    entered_by_user = models.CharField(max_length=50, blank=True)
    date_entered = models.DateTimeField(null=True, blank=True)
    user_ip_address = models.CharField(max_length=50, blank=True)

    class Meta:
        db_table = "announced_lga_results"
        ordering = ["result_id"]

    def __str__(self):
        return f"{self.lga_code} / {self.party_abbreviation}: {self.party_score}"
