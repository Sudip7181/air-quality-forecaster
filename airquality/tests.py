from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

import numpy as np
import pandas as pd
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase

from airquality import forecasting, sources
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
