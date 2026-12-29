from django.contrib import admin

from .models import JobRun, Station


@admin.register(Station)
class StationAdmin(admin.ModelAdmin):
    list_display = ["name", "city", "openaq_id", "active"]


@admin.register(JobRun)
class JobRunAdmin(admin.ModelAdmin):
    list_display = ["started", "station", "status", "readings_added", "readings_rejected", "weather_added"]
    list_filter = ["status", "station"]
