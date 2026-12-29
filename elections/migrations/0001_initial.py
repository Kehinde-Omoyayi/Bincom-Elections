from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="State",
            fields=[
                ("state_id", models.IntegerField(primary_key=True, serialize=False)),
                ("state_name", models.CharField(max_length=50)),
            ],
            options={"db_table": "states", "ordering": ["state_name"]},
        ),
        migrations.CreateModel(
            name="Party",
            fields=[
                ("id", models.AutoField(primary_key=True, serialize=False)),
                ("party_id", models.CharField(max_length=11, unique=True)),
                ("party_name", models.CharField(max_length=11)),
            ],
            options={"db_table": "party", "ordering": ["id"]},
        ),
        migrations.CreateModel(
            name="LGA",
            fields=[
                ("uniqueid", models.AutoField(primary_key=True, serialize=False)),
                ("lga_code", models.IntegerField(unique=True)),
                ("lga_name", models.CharField(max_length=50)),
                ("description", models.TextField(blank=True)),
                ("entered_by_user", models.CharField(blank=True, max_length=50)),
                ("date_entered", models.DateTimeField(blank=True, null=True)),
                ("user_ip_address", models.CharField(blank=True, max_length=50)),
                ("state", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="lgas", to="elections.state")),
            ],
            options={"db_table": "lga", "ordering": ["lga_name"]},
        ),
        migrations.CreateModel(
            name="Ward",
            fields=[
                ("uniqueid", models.AutoField(primary_key=True, serialize=False)),
                ("ward_code", models.IntegerField()),
                ("ward_name", models.CharField(max_length=50)),
                ("description", models.TextField(blank=True)),
                ("entered_by_user", models.CharField(blank=True, max_length=50)),
                ("date_entered", models.DateTimeField(blank=True, null=True)),
                ("user_ip_address", models.CharField(blank=True, max_length=50)),
                ("lga", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="wards", to="elections.lga")),
            ],
            options={"db_table": "ward", "ordering": ["ward_name"]},
        ),
        migrations.CreateModel(
            name="PollingUnit",
            fields=[
                ("uniqueid", models.AutoField(primary_key=True, serialize=False)),
                ("polling_unit_id", models.IntegerField()),
                ("source_ward_id", models.IntegerField(default=0)),
                ("source_lga_id", models.IntegerField(default=0)),
                ("source_ward_uniqueid", models.IntegerField(blank=True, null=True)),
                ("polling_unit_number", models.CharField(blank=True, max_length=50)),
                ("polling_unit_name", models.CharField(blank=True, max_length=50)),
                ("description", models.TextField(blank=True)),
                ("latitude", models.CharField(blank=True, max_length=255)),
                ("longitude", models.CharField(blank=True, max_length=255)),
                ("entered_by_user", models.CharField(blank=True, max_length=50)),
                ("date_entered", models.DateTimeField(blank=True, null=True)),
                ("user_ip_address", models.CharField(blank=True, max_length=50)),
                ("lga", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="polling_units", to="elections.lga")),
                ("ward", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="polling_units", to="elections.ward")),
            ],
            options={"db_table": "polling_unit", "ordering": ["uniqueid"]},
        ),
        migrations.CreateModel(
            name="AnnouncedLGAResult",
            fields=[
                ("result_id", models.AutoField(primary_key=True, serialize=False)),
                ("lga_code", models.CharField(max_length=50)),
                ("party_abbreviation", models.CharField(max_length=4)),
                ("party_score", models.IntegerField()),
                ("entered_by_user", models.CharField(blank=True, max_length=50)),
                ("date_entered", models.DateTimeField(blank=True, null=True)),
                ("user_ip_address", models.CharField(blank=True, max_length=50)),
            ],
            options={"db_table": "announced_lga_results", "ordering": ["result_id"]},
        ),
        migrations.CreateModel(
            name="PollingUnitResult",
            fields=[
                ("result_id", models.AutoField(primary_key=True, serialize=False)),
                ("party_abbreviation", models.CharField(max_length=4)),
                ("party_score", models.IntegerField()),
                ("entered_by_user", models.CharField(blank=True, max_length=50)),
                ("date_entered", models.DateTimeField(blank=True, null=True)),
                ("user_ip_address", models.CharField(blank=True, max_length=50)),
                ("party", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="polling_unit_results", to="elections.party")),
                ("polling_unit", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="results", to="elections.pollingunit")),
            ],
            options={"db_table": "announced_pu_results", "ordering": ["result_id"]},
        ),
        migrations.AddField(
            model_name="pollingunit",
            name="parties",
            field=models.ManyToManyField(blank=True, related_name="polling_units", through="elections.PollingUnitResult", to="elections.party"),
        ),
    ]
