"""Send a Telegram message if tomorrow looks bad: python manage.py alert"""

from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from airquality.bands import band_for
from airquality.models import Station


def send_telegram(text):
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": settings.TELEGRAM_CHAT_ID, "text": text},
            timeout=30,
        )
    except requests.RequestException as error:
        # The address contains the secret token, so never show the original error text.
        raise CommandError(f"Could not reach Telegram ({type(error).__name__}).") from None
    if not response.ok:
        raise CommandError(f"Telegram refused the message (status {response.status_code}).")


def message(forecast):
    band = band_for(forecast.predicted)
    return (
        f"Air quality alert for {forecast.station.city}, {forecast.target_date:%A %d %B}\n"
        f"Forecast PM2.5: {forecast.predicted:.0f} µg/m³ ({band['name']})\n"
        f"{band['advice']}"
    )


class Command(BaseCommand):
    help = "Send an alert for each upcoming forecast above the limit, once."

    def handle(self, *args, **options):
        if not (settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_CHAT_ID):
            self.stdout.write("Telegram is not set up, so no alerts were sent.")
            return
        for station in Station.objects.filter(active=True):
            today = datetime.now(ZoneInfo(station.timezone)).date()
            upcoming = station.forecasts.filter(
                target_date__gt=today, predicted__gt=settings.ALERT_LIMIT, alert_sent=False
            )
            for forecast in upcoming:
                send_telegram(message(forecast))
                forecast.alert_sent = True  # only after it was really sent
                forecast.save(update_fields=["alert_sent"])
                self.stdout.write(f"Alert sent for {station.city}, {forecast.target_date}.")
