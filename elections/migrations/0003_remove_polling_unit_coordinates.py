from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("elections", "0002_clean_polling_unit_locations")]

    operations = [
        migrations.RemoveField(model_name="pollingunit", name="latitude"),
        migrations.RemoveField(model_name="pollingunit", name="longitude"),
    ]
