from django.contrib import admin

from .models import Forecast, JobRun, Station


@admin.register(Station)
class StationAdmin(admin.ModelAdmin):
    list_display = ["name", "city", "openaq_id", "active"]


@admin.register(JobRun)
class JobRunAdmin(admin.ModelAdmin):
    list_display = ["started", "station", "status", "readings_added", "readings_rejected", "weather_added"]
    list_filter = ["status", "station"]


@admin.register(Forecast)
class ForecastAdmin(admin.ModelAdmin):
    list_display = ["target_date", "station", "predicted", "baseline", "based_on"]
    list_filter = ["station"]
