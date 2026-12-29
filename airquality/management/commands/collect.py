"""Download new data for every active station: python manage.py collect"""

from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Max
from django.utils import timezone

from airquality import sources
from airquality.models import JobRun, Reading, Station, Weather

# Look back a few days each time, because files can arrive late or be corrected.
OVERLAP = timedelta(days=5)


def next_start(rows, station):
    """The day to download from: a little before the newest saved row, or the very start."""
    newest = rows.aggregate(newest=Max("time"))["newest"]
    if newest is None:
        return station.history_start
    return max(newest.date() - OVERLAP, station.history_start)


def save(model, rows, update_fields):
    """Insert new rows and update existing ones. Returns how many were new."""
    station = rows[0].station if rows else None
    if station is None:
        return 0
    before = model.objects.filter(station=station).count()
    model.objects.bulk_create(
        rows,
        batch_size=2000,
        update_conflicts=True,
        unique_fields=["station", "time"],
        update_fields=update_fields,
    )
    return model.objects.filter(station=station).count() - before


def collect_station(station, run):
    readings, run.readings_rejected = sources.fetch_readings(
        station.openaq_id, next_start(station.readings, station)
    )
    run.readings_added = save(
        Reading, [Reading(station=station, time=t, pm25=v) for t, v in readings.items()], ["pm25"]
    )

    weather = sources.fetch_weather(
        station.latitude,
        station.longitude,
        next_start(station.weather, station),
        timezone.now().date() - timedelta(days=1),
    )
    run.weather_added = save(
        Weather,
        [Weather(station=station, time=t, **values) for t, values in weather.items()],
        list(sources.WEATHER_FIELDS),
    )


class Command(BaseCommand):
    help = "Download new PM2.5 and weather data for every active station."

    def handle(self, *args, **options):
        failed = []
        for station in Station.objects.filter(active=True):
            run = JobRun.objects.create(station=station)
            try:
                collect_station(station, run)
                run.status = JobRun.Status.OK
            except Exception as error:  # one broken station must not stop the others
                run.status = JobRun.Status.FAILED
                run.error = f"{type(error).__name__}: {error}"
                failed.append(station.name)
            run.finished = timezone.now()
            run.save()
            self.stdout.write(
                f"{station}: {run.status}, {run.readings_added} readings and "
                f"{run.weather_added} weather hours added, {run.readings_rejected} rejected. {run.error}"
            )
        if failed:
            # A non-zero exit makes the scheduled job show as failed.
            raise CommandError(f"Collection failed for: {', '.join(failed)}")
