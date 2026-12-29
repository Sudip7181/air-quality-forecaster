from zoneinfo import ZoneInfo

from django.db import models
from django.db.models import Avg, Count
from django.db.models.functions import TruncDate

MIN_HOURS = 18  # a day counts only if at least this many of its 24 hours were measured


class Station(models.Model):
    """A place where PM2.5 is measured. Adding a city means adding a row here."""

    openaq_id = models.PositiveIntegerField(unique=True)
    name = models.CharField(max_length=100)
    city = models.CharField(max_length=100)
    latitude = models.FloatField()
    longitude = models.FloatField()
    timezone = models.CharField(max_length=50)
    history_start = models.DateField(help_text="First day to download")
    active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name}, {self.city}"

    def daily_averages(self):
        """{date: average PM2.5} in local time. The database does the work, so little is sent."""
        days = (
            self.readings.values(day=TruncDate("time", tzinfo=ZoneInfo(self.timezone)))
            .annotate(average=Avg("pm25"), hours=Count("id"))
            .filter(hours__gte=MIN_HOURS)
            .order_by("day")
        )
        return {row["day"]: row["average"] for row in days}


class Reading(models.Model):
    """One measured hour of PM2.5."""

    station = models.ForeignKey(Station, on_delete=models.CASCADE, related_name="readings")
    time = models.DateTimeField()
    pm25 = models.FloatField(help_text="µg/m³")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["station", "time"], name="one_reading_per_hour")
        ]


class Weather(models.Model):
    """One hour of weather at a station. These values are modelled, not measured."""

    station = models.ForeignKey(Station, on_delete=models.CASCADE, related_name="weather")
    time = models.DateTimeField()
    temperature = models.FloatField(help_text="°C")
    humidity = models.FloatField(help_text="%")
    wind_speed = models.FloatField(help_text="km/h")
    precipitation = models.FloatField(help_text="mm")

    class Meta:
        verbose_name_plural = "weather"
        constraints = [
            models.UniqueConstraint(fields=["station", "time"], name="one_weather_row_per_hour")
        ]


class JobRun(models.Model):
    """A record of each collection, so a failed or empty run is easy to notice."""

    class Status(models.TextChoices):
        RUNNING = "running"
        OK = "ok"
        FAILED = "failed"

    station = models.ForeignKey(Station, on_delete=models.CASCADE, related_name="runs")
    started = models.DateTimeField(auto_now_add=True)
    finished = models.DateTimeField(null=True)
    status = models.CharField(max_length=10, choices=Status, default=Status.RUNNING)
    readings_added = models.PositiveIntegerField(default=0)
    readings_rejected = models.PositiveIntegerField(default=0)
    weather_added = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)


class Forecast(models.Model):
    """A forecast of one day's average PM2.5, saved before that day happens."""

    station = models.ForeignKey(Station, on_delete=models.CASCADE, related_name="forecasts")
    target_date = models.DateField(help_text="The day being predicted")
    based_on = models.DateField(help_text="The newest complete day the model could see")
    predicted = models.FloatField(help_text="µg/m³")
    baseline = models.FloatField(help_text="Same as the last known day, µg/m³")
    updated = models.DateTimeField(auto_now=True)
    alert_sent = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["station", "target_date"], name="one_forecast_per_day")
        ]

    @property
    def days_ahead(self):
        return (self.target_date - self.based_on).days
