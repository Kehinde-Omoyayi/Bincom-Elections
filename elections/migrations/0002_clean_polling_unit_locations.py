from django.db import migrations, models
import django.db.models.deletion


def clean_and_relink_polling_units(apps, schema_editor):
    """Remove coordinate-only placeholders and repair LGA from the linked ward."""
    db = schema_editor.connection.alias
    PollingUnit = apps.get_model("elections", "PollingUnit")
    Ward = apps.get_model("elections", "Ward")
    PollingUnitResult = apps.get_model("elections", "PollingUnitResult")

    placeholders = []
    for unit in PollingUnit.objects.using(db).all().iterator():
        has_identity = any(
            (getattr(unit, field) or "").strip()
            for field in ("polling_unit_number", "polling_unit_name", "description")
        )
        has_admin_id = any(
            int(getattr(unit, field) or 0) > 0
            for field in ("polling_unit_id", "source_ward_id", "source_lga_id", "source_ward_uniqueid")
        )
        if not has_identity and not has_admin_id:
            placeholders.append(unit.pk)

    for unit_id in placeholders:
        if PollingUnitResult.objects.using(db).filter(polling_unit_id=unit_id).exists():
            raise RuntimeError(
                f"Cannot remove empty polling-unit placeholder {unit_id}: it has result rows."
            )
    if placeholders:
        PollingUnit.objects.using(db).filter(pk__in=placeholders).delete()

    # The source's uniquewardid references ward.uniqueid. The ward's LGA
    # is the authoritative relationship when polling_unit.lga_id disagrees.
    for unit in PollingUnit.objects.using(db).all().iterator():
        ward = Ward.objects.using(db).filter(
            uniqueid=unit.source_ward_uniqueid
        ).first()
        if ward is None:
            raise RuntimeError(
                f"Polling unit {unit.pk} has no valid ward reference; refusing to enforce relationships."
            )
        unit.ward_id = ward.pk
        unit.lga_id = ward.lga_id
        unit.save(using=db, update_fields=["ward", "lga"])


class Migration(migrations.Migration):
    dependencies = [("elections", "0001_initial")]

    operations = [
        migrations.RunPython(clean_and_relink_polling_units, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="pollingunit",
            name="lga",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="polling_units",
                to="elections.lga",
            ),
        ),
        migrations.AlterField(
            model_name="pollingunit",
            name="ward",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="polling_units",
                to="elections.ward",
            ),
        ),
        migrations.RemoveField(model_name="pollingunit", name="source_ward_id"),
        migrations.RemoveField(model_name="pollingunit", name="source_lga_id"),
        migrations.RemoveField(model_name="pollingunit", name="source_ward_uniqueid"),
    ]
