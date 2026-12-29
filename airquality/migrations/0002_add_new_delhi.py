from datetime import date

from django.db import migrations


def add_station(apps, schema_editor):
    apps.get_model("airquality", "Station").objects.get_or_create(
        openaq_id=8118,
        defaults={
            "name": "US Embassy",
            "city": "New Delhi",
            "latitude": 28.63576,
            "longitude": 77.22445,
            "timezone": "Asia/Kolkata",
            "history_start": date(2016, 11, 9),
        },
    )


class Migration(migrations.Migration):
    dependencies = [("airquality", "0001_initial")]
    operations = [migrations.RunPython(add_station, migrations.RunPython.noop)]
