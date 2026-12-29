"""Save tomorrow's forecast for every active station: python manage.py forecast"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand, CommandError

from airquality import forecasting
from airquality.models import Forecast, Station


class Command(BaseCommand):
    help = "Train on everything collected so far and save tomorrow's forecast."

    def handle(self, *args, **options):
        failed = []
        for station in Station.objects.filter(active=True):
            today = datetime.now(ZoneInfo(station.timezone)).date()
            hourly = forecasting.load_hourly(station)
            hourly = hourly[hourly.index < str(today)]  # today is not over yet
            try:
                based_on, predicted, baseline = forecasting.forecast(hourly, today + timedelta(days=1))
            except forecasting.NotEnoughData as error:
                self.stderr.write(f"{station}: {error}")
                failed.append(station.name)
                continue
            saved, _ = Forecast.objects.update_or_create(
                station=station,
                target_date=today + timedelta(days=1),
                defaults={"based_on": based_on, "predicted": predicted, "baseline": baseline},
            )
            self.stdout.write(
                f"{station}, {saved.target_date}: {predicted:.0f} µg/m³ "
                f"(baseline {baseline:.0f}, from data up to {based_on}, {saved.days_ahead} days ahead)"
            )
        if failed:
            raise CommandError(f"No forecast for: {', '.join(failed)}")
