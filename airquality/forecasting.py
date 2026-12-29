"""Predict a day's average PM2.5 from the days before it.

The archive runs a few days behind, so the newest full day may be several days old. The
model is therefore trained for the exact number of days between that day and the target.
"""

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

MIN_HOURS = 18  # a day counts only if at least this many of its 24 hours were measured
MAX_DAYS_AHEAD = 7  # refuse to forecast from data older than this
FEATURES = ["last_day", "day_before", "last_week", "last_evening", "season_sin", "season_cos"]


class NotEnoughData(Exception):
    pass


def load_hourly(station):
    """The station's readings in its own local time."""
    rows = station.readings.order_by("time").values_list("time", "pm25")
    times, values = zip(*rows) if rows else ((), ())
    index = pd.DatetimeIndex(pd.to_datetime(times, utc=True)).tz_convert(station.timezone)
    return pd.Series(values, index=index.tz_localize(None), dtype=float)


def daily_averages(hourly):
    by_day = hourly.resample("D")
    return by_day.mean().where(by_day.count() >= MIN_HOURS)


def build_features(hourly, days_ahead):
    """One row per day, holding what was known at the end of that day."""
    daily = daily_averages(hourly)
    evening = hourly[hourly.index.hour >= 18].resample("D").mean()
    # Sine and cosine turn the date into a circle, so 31 December sits next to 1 January.
    target_day = (daily.index + pd.Timedelta(days=days_ahead)).day_of_year
    angle = 2 * np.pi * target_day / 365.25
    features = pd.DataFrame(
        {
            "last_day": daily,
            "day_before": daily.shift(1),
            "last_week": daily.rolling(7, min_periods=4).mean(),
            "last_evening": evening.reindex(daily.index),
            "season_sin": np.sin(angle),
            "season_cos": np.cos(angle),
        },
        index=daily.index,
    )
    return features.dropna()


def build_examples(hourly, days_ahead):
    """Features plus the answer. Rows are labelled by the day being predicted."""
    examples = build_features(hourly, days_ahead)
    examples.index += pd.Timedelta(days=days_ahead)
    examples["actual"] = daily_averages(hourly).reindex(examples.index)
    return examples.dropna()


def train(examples):
    model = RandomForestRegressor(
        n_estimators=300, min_samples_leaf=5, max_features=0.5, random_state=0, n_jobs=-1
    )
    return model.fit(examples[FEATURES], examples["actual"])


def forecast(hourly, target):
    """Predict the average for `target` (a date). Returns (based_on, predicted, baseline)."""
    target = pd.Timestamp(target)
    hourly = hourly[hourly.index < target]
    known = build_features(hourly, days_ahead=1) if len(hourly) else pd.DataFrame()
    if known.empty:
        raise NotEnoughData("There is no complete day to forecast from.")
    based_on = known.index[-1]
    days_ahead = (target - based_on).days
    if days_ahead > MAX_DAYS_AHEAD:
        raise NotEnoughData(f"The newest complete day is {based_on.date()}, which is too old.")

    model = train(build_examples(hourly, days_ahead))
    row = build_features(hourly, days_ahead).loc[[based_on], FEATURES]
    # The baseline is the simplest forecast: the same as the last known day.
    return based_on.date(), float(model.predict(row)[0]), float(row["last_day"].iloc[0])


def evaluate(hourly, days_ahead, years):
    """Test on each year with a model trained only on the time before it."""
    examples = build_examples(hourly, days_ahead)
    results = []
    for year in years:
        past = examples[examples.index < f"{year}-01-01"]
        test = examples[examples.index.year == year]
        month_average = past["actual"].groupby(past.index.month).mean()
        guesses = {
            "model": train(past).predict(test[FEATURES]),
            "same_as_last_day": test["last_day"],
            "month_average": test.index.month.map(month_average),
        }
        errors = {
            name: np.abs(np.asarray(guess) - test["actual"].to_numpy()).mean()
            for name, guess in guesses.items()
        }
        results.append({"year": year, "days": len(test), **errors})
    return pd.DataFrame(results).set_index("year")
