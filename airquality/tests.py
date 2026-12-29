from datetime import date, datetime, timedelta, timezone
from io import StringIO
from unittest.mock import patch

import numpy as np
import pandas as pd
import requests
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase, override_settings

from airquality import bands, forecasting, sources
from airquality.models import Forecast, JobRun, Reading, Station

HEADER = "location_id,sensors_id,location,datetime,lat,lon,parameter,units,value\n"


def row(time, value, parameter="pm25", units="µg/m³"):
    return f'1,1,"Delhi, Embassy",{time},28.6,77.2,{parameter},{units},{value}\n'


def hour(day, h=0):
    return datetime(2026, 1, day, h, tzinfo=timezone.utc)


WEATHER = {"temperature": 10, "humidity": 50, "wind_speed": 5, "precipitation": 0}


class ParseTests(SimpleTestCase):
    def test_times_become_utc(self):
        readings, _ = sources.parse_readings(HEADER + row("2026-01-01T05:30:00+05:30", 80))
        self.assertEqual(readings, {hour(1): 80.0})

    def test_bad_values_are_rejected_and_other_pollutants_ignored(self):
        text = HEADER + "".join(
            [
                row("2026-01-01T06:30:00+05:30", -999),
                row("2026-01-01T07:30:00+05:30", 985),
                row("2026-01-01T08:30:00+05:30", 0.1, units="ppm"),
                row("2026-01-01T09:30:00+05:30", 30, parameter="o3"),
                row("2026-01-01T10:30:00+05:30", 0),
            ]
        )
        readings, rejected = sources.parse_readings(text)
        self.assertEqual(list(readings.values()), [0.0])
        self.assertEqual(rejected, 3)

    def test_weather_hours_with_missing_values_are_skipped(self):
        hourly = {name: [1, None] for name in sources.WEATHER_FIELDS.values()}
        weather = sources.parse_weather({"time": ["2026-01-01T00:00", "2026-01-01T01:00"], **hourly})
        self.assertEqual(list(weather), [hour(1)])


@patch("airquality.sources.fetch_weather", return_value={hour(20): WEATHER})
@patch("airquality.sources.fetch_readings")
class CollectTests(TestCase):
    def setUp(self):
        Station.objects.all().delete()  # start without the station the migration adds
        self.station = Station.objects.create(
            openaq_id=1, name="Embassy", city="Delhi", latitude=28.6, longitude=77.2,
            timezone="Asia/Kolkata", history_start=date(2026, 1, 1),
        )

    def test_running_twice_adds_nothing_new_but_keeps_corrections(self, readings, weather):
        readings.return_value = ({hour(20): 80.0}, 0)
        call_command("collect", verbosity=0)
        readings.return_value = ({hour(20): 90.0}, 0)
        call_command("collect", verbosity=0)
        self.assertEqual(Reading.objects.get().pm25, 90.0)
        self.assertEqual(list(JobRun.objects.order_by("id").values_list("readings_added", flat=True)), [1, 0])

    def test_first_run_starts_at_history_start_then_looks_back_five_days(self, readings, weather):
        readings.return_value = ({hour(20): 80.0}, 0)
        call_command("collect", verbosity=0)
        call_command("collect", verbosity=0)
        starts = [call.args[1] for call in readings.call_args_list]
        self.assertEqual(starts, [date(2026, 1, 1), date(2026, 1, 15)])

    def test_failure_is_recorded_and_other_stations_still_run(self, readings, weather):
        Station.objects.create(
            openaq_id=2, name="Other", city="Delhi", latitude=28.6, longitude=77.2,
            timezone="Asia/Kolkata", history_start=date(2026, 1, 1),
        )
        readings.side_effect = [ConnectionError("no network"), ({hour(20): 80.0}, 0)]
        with self.assertRaises(CommandError):
            call_command("collect", verbosity=0)
        self.assertCountEqual(JobRun.objects.values_list("status", flat=True), ["failed", "ok"])
        self.assertIn("no network", JobRun.objects.get(status="failed").error)


def made_up_hours(days, start="2025-01-01"):
    """Hourly values where every hour of day 0 is 0, of day 1 is 1, and so on."""
    index = pd.date_range(start, periods=days * 24, freq="h")
    return pd.Series(np.repeat(np.arange(days, dtype=float), 24), index=index)


class ForecastingTests(SimpleTestCase):
    def test_days_with_too_few_hours_do_not_count(self):
        hourly = made_up_hours(2).iloc[: 24 + 17]
        self.assertEqual(forecasting.daily_averages(hourly).notna().tolist(), [True, False])

    def test_examples_only_use_days_before_the_target(self):
        examples = forecasting.build_examples(made_up_hours(30), days_ahead=5)
        # Each day's value is its number, so the gap between answer and input is the days ahead.
        self.assertTrue((examples["actual"] - examples["last_day"] == 5).all())
        self.assertTrue((examples["last_day"] - examples["day_before"] == 1).all())
        self.assertEqual(examples["actual"].iloc[-1], 29)

    def test_forecast_ignores_the_target_day_and_later(self):
        hourly = made_up_hours(60)
        target = date(2025, 2, 20)  # day 50
        changed = hourly.copy()
        changed[changed.index >= str(target)] = 9999
        based_on, predicted, baseline = forecasting.forecast(hourly, target)
        changed_based_on, changed_predicted, changed_baseline = forecasting.forecast(changed, target)
        self.assertEqual(based_on, date(2025, 2, 19))
        self.assertEqual((based_on, baseline), (changed_based_on, changed_baseline))
        # The trees run in parallel and are added up in any order, so the last decimal can differ.
        self.assertAlmostEqual(predicted, changed_predicted, places=6)

    def test_evaluate_trains_only_on_earlier_years(self):
        table = forecasting.evaluate(made_up_hours(500), 2, [2026])
        # Values rise forever, so a model that has not seen 2026 cannot predict above 2025's highest value.
        self.assertGreater(table.loc[2026, "model"], 60)
        self.assertEqual(table.loc[2026, "same_as_last_day"], 2)

    def test_old_data_is_refused(self):
        with self.assertRaises(forecasting.NotEnoughData):
            forecasting.forecast(made_up_hours(60), date(2025, 3, 20))


class ForecastCommandTests(TestCase):
    def test_saves_one_forecast_for_tomorrow(self):
        station = Station.objects.get()  # New Delhi, added by the migration
        today = pd.Timestamp.now(tz=station.timezone).normalize()
        hours = pd.date_range(today - timedelta(days=60), today, freq="h", inclusive="left")
        Reading.objects.bulk_create(Reading(station=station, time=t, pm25=50) for t in hours)
        call_command("forecast", verbosity=0)
        call_command("forecast", verbosity=0)
        saved = Forecast.objects.get()
        self.assertEqual(saved.target_date, today.date() + timedelta(days=1))
        self.assertEqual(saved.days_ahead, 2)
        self.assertAlmostEqual(saved.predicted, 50)


class DashboardTests(TestCase):
    def setUp(self):
        cache.clear()  # the page is cached for 15 minutes
        self.station = Station.objects.get()
        self.today = pd.Timestamp.now(tz=self.station.timezone).normalize()

    def add_day(self, days_ago, value, hours=24):
        start = self.today - timedelta(days=days_ago)
        Reading.objects.bulk_create(
            Reading(station=self.station, time=start + timedelta(hours=h), pm25=value) for h in range(hours)
        )

    def add_forecast(self, days_ago, predicted, baseline):
        day = self.today.date() - timedelta(days=days_ago)
        Forecast.objects.create(
            station=self.station, target_date=day, based_on=day - timedelta(days=2),
            predicted=predicted, baseline=baseline,
        )

    def test_page_works_with_an_empty_database(self):
        self.assertContains(self.client.get("/"), "No forecast yet")

    def test_shows_the_newest_forecast_and_its_band(self):
        self.add_forecast(-1, predicted=130, baseline=100)
        response = self.client.get("/")
        self.assertContains(response, "<strong>130</strong>")
        self.assertContains(response, "Very poor")

    def test_an_old_forecast_is_not_shown_as_current(self):
        self.add_forecast(10, predicted=130, baseline=100)
        self.assertContains(self.client.get("/"), "No newer forecast has been made")

    def test_accuracy_only_counts_days_that_were_measured(self):
        self.add_day(3, 100)
        self.add_day(2, 100, hours=17)  # too few hours to count
        for days_ago in [3, 2, -1]:
            self.add_forecast(days_ago, predicted=110, baseline=130)
        record = self.client.get("/").context["record"]
        self.assertEqual((record["days"], record["model_error"], record["baseline_error"]), (1, 10, 30))

    def test_bad_range_falls_back_to_30_days(self):
        for bad in ["abc", "7", "999999"]:
            self.assertEqual(self.client.get("/", {"days": bad}).context["days"], 30)

    def test_database_and_pandas_agree_on_daily_averages(self):
        self.add_day(3, 80)
        self.add_day(2, 90, hours=18)
        self.add_day(1, 95, hours=17)
        from_pandas = forecasting.daily_averages(forecasting.load_hourly(self.station)).dropna()
        self.assertEqual(self.station.daily_averages(), {t.date(): v for t, v in from_pandas.items()})


@override_settings(TELEGRAM_BOT_TOKEN="secret-token", TELEGRAM_CHAT_ID="1", ALERT_LIMIT=120)
@patch("airquality.management.commands.alert.requests.post")
class AlertTests(TestCase):
    def add_forecast(self, days_from_now, predicted):
        station = Station.objects.get()
        day = pd.Timestamp.now(tz=station.timezone).date() + timedelta(days=days_from_now)
        return Forecast.objects.create(
            station=station, target_date=day, based_on=day - timedelta(days=5), predicted=predicted, baseline=0
        )

    def test_bad_day_is_announced_once(self, post):
        self.add_forecast(1, 224)
        call_command("alert", stdout=StringIO())
        call_command("alert", stdout=StringIO())
        self.assertEqual(post.call_count, 1)
        self.assertIn("224 µg/m³ (Very poor)", post.call_args.kwargs["json"]["text"])

    def test_no_message_for_clean_or_past_days(self, post):
        self.add_forecast(1, 120)
        self.add_forecast(0, 224)
        call_command("alert", stdout=StringIO())
        post.assert_not_called()

    def test_failed_message_is_retried_next_time_and_hides_the_token(self, post):
        forecast = self.add_forecast(1, 224)
        post.side_effect = requests.ConnectionError("https://api.telegram.org/botsecret-token/sendMessage")
        with self.assertRaises(CommandError) as caught:
            call_command("alert", stdout=StringIO())
        self.assertNotIn("secret-token", str(caught.exception))
        forecast.refresh_from_db()
        self.assertFalse(forecast.alert_sent)

    @override_settings(TELEGRAM_BOT_TOKEN="")
    def test_does_nothing_until_telegram_is_set_up(self, post):
        self.add_forecast(1, 224)
        call_command("alert", stdout=StringIO())
        post.assert_not_called()


class BandTests(SimpleTestCase):
    def test_band_limits(self):
        names = [bands.band_for(v)["name"] for v in [0, 30, 31, 120, 121, 250, 251, 900]]
        self.assertEqual(
            names, ["Good", "Good", "Satisfactory", "Poor", "Very poor", "Very poor", "Severe", "Severe"]
        )

    def test_scale_position_stays_on_the_scale_and_in_the_right_band(self):
        self.assertEqual([bands.scale_position(v) for v in [0, 30, 60, 250, 500, 900]], [0, 16.7, 33.3, 83.3, 100, 100])
