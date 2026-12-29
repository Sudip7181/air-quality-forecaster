from collections import Counter
from datetime import datetime, timedelta
from statistics import mean, median
from zoneinfo import ZoneInfo

from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import cache_page

from .bands import band_for, scale, scale_position
from .models import JobRun, Station

RANGES = {30: "30 days", 90: "3 months", 365: "1 year"}


def band_slugs(values):
    return [band_for(v)["slug"] if v is not None else None for v in values]


def track_record(forecasts, daily):
    """Past forecasts whose real value has since arrived, newest first, and the average errors."""
    checked = [
        {
            "date": f.target_date,
            "predicted": f.predicted,
            "baseline": f.baseline,
            "actual": daily[f.target_date],
            "band": band_for(daily[f.target_date]),
            "error": abs(f.predicted - daily[f.target_date]),
            "baseline_error": abs(f.baseline - daily[f.target_date]),
        }
        for f in forecasts
        if f.target_date in daily
    ]
    if not checked:
        return None
    return {
        "days": len(checked),
        "model_error": mean(c["error"] for c in checked),
        "baseline_error": mean(c["baseline_error"] for c in checked),
        "recent": checked[:5],
    }


@cache_page(15 * 60)
def dashboard(request):
    station = get_object_or_404(Station.objects.filter(active=True).order_by("id")[:1])
    today = datetime.now(ZoneInfo(station.timezone)).date()
    daily = station.daily_averages()
    forecasts = list(station.forecasts.order_by("-target_date"))
    newest = forecasts[0] if forecasts else None

    try:
        days = int(request.GET.get("days", 30))
    except ValueError:
        days = 30
    if days not in RANGES:
        days = 30

    last = max(today, newest.target_date) if newest else today
    dates = [last - timedelta(days=n) for n in range(days, -1, -1)]
    predicted = {f.target_date: f.predicted for f in forecasts}
    measured = [daily.get(d) for d in dates]
    months = [[v for day, v in daily.items() if day.month == m] for m in range(1, 13)]
    month_medians = [median(values) if values else None for values in months]
    last_day = max(daily, default=None)

    # How many of the days on the chart fell into each band.
    counts = Counter(slug for slug in band_slugs(measured) if slug)
    bands = [{**band, "days": counts[band["slug"]]} for band in scale()]

    return render(
        request,
        "airquality/dashboard.html",
        {
            "station": station,
            "forecast": newest,
            "is_current": newest is not None and newest.target_date >= today,
            "band": band_for(newest.predicted) if newest else None,
            "position": scale_position(newest.predicted) if newest else None,
            "bands": bands,
            "measured_days": sum(counts.values()),
            "record": track_record(forecasts, daily),
            "last_run": JobRun.objects.filter(station=station).order_by("-started").first(),
            "last_day": last_day,
            "last_value": daily.get(last_day),
            "last_band": band_for(daily[last_day]) if last_day else None,
            "days": days,
            "ranges": RANGES,
            "charts": {
                "dates": [d.isoformat() for d in dates],
                "measured": [round(v, 1) if v is not None else None for v in measured],
                "measured_bands": band_slugs(measured),
                "predicted": [round(predicted[d], 1) if d in predicted else None for d in dates],
                "months": [round(v) if v is not None else None for v in month_medians],
                "month_bands": band_slugs(month_medians),
            },
        },
    )
