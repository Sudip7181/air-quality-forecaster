"""Show how well the model would have done in past years: python manage.py evaluate"""

from django.core.management.base import BaseCommand

from airquality import forecasting
from airquality.models import Station


class Command(BaseCommand):
    help = "Compare the model with two simple guesses, year by year."

    def add_arguments(self, parser):
        parser.add_argument("--days-ahead", type=int, nargs="+", default=[2, 5])
        parser.add_argument("--from-year", type=int, default=2020)

    def handle(self, *args, **options):
        for station in Station.objects.filter(active=True):
            hourly = forecasting.load_hourly(station)
            years = range(options["from_year"], hourly.index[-1].year + 1)
            for days_ahead in options["days_ahead"]:
                table = forecasting.evaluate(hourly, days_ahead, years)
                overall = table.drop(columns="days").mul(table["days"], axis=0).sum() / table["days"].sum()
                self.stdout.write(f"\n{station}, {days_ahead} day(s) ahead. Average error in µg/m³:")
                self.stdout.write(table.round(1).to_string())
                self.stdout.write("All years: " + ", ".join(f"{k} {v:.1f}" for k, v in overall.items()))
