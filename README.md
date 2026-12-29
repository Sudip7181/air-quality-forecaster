# Air Quality Forecaster

Collects PM2.5 (fine dust) readings and weather for New Delhi every day, and forecasts
tomorrow's average. Built with Django and PostgreSQL.

![The dashboard, showing a forecast of 224 for 30 December 2026](docs/dashboard.png)

**Status:** data collection, analysis, the forecast, the dashboard and alerts are done. Putting it online
comes next.

## What the data says

From ten years of hourly readings (November 2016 to December 2026):

- **Winter is the problem.** The typical day is 190 µg/m³ in November to January and 30 in July to September.
- **Winter nights are worst.** The average falls from 231 at 1 am to 138 at 5 pm.
- **Wind helps.** The windiest winter days have about 30% less PM2.5 than the calmest.
- **Missing data can mislead.** 2022 has the highest simple average, but only because its clean months are
  missing. Compared with the same months in other years, it was 7% below usual.

The charts and code are in [analysis/new_delhi.ipynb](analysis/new_delhi.ipynb).

## How good is the forecast?

Each year from 2020 to 2026 was predicted by a model trained only on earlier data. The table shows the
average error in µg/m³, so lower is better.

| Forecast | 2 days ahead | 5 days ahead |
| --- | --- | --- |
| **Random forest** | **28.6** | **32.1** |
| Same as the last known day | 32.6 | 40.1 |
| Usual level for the month | 34.2 | 34.4 |

- **Two days ahead is the best case.** The job runs in the morning, when yesterday is the newest complete
  day. There the model beat both simple guesses in every year.
- **Five days ahead is the situation today,** because the free archive runs about four days behind. The
  model still beats "same as the last known day" every year, but it is only slightly better than the usual
  level for the month, and in 2024 it was slightly worse. Fresher data is the most useful next improvement.

`python manage.py evaluate` prints the results for each year.

## How the forecast works

`python manage.py forecast` predicts tomorrow's average for every active station:

1. Works out daily averages, skipping days with fewer than 18 measured hours.
2. Describes the newest complete day: its average, the day before, the last week, the evening and the time
   of year.
3. Trains a random forest on the full history, for the exact number of days between that day and tomorrow.
4. Saves the forecast next to the baseline, so they can be compared once the real value arrives.

Training takes a few seconds, so there is no model file to store or keep up to date. If the newest complete
day is more than seven days before the target, no forecast is made.

Weather is not used by the model yet. In tests it helped by about 2 µg/m³ at five days ahead, but those
tests used the actual weather. A real weather forecast is less accurate, so the gain would be smaller.

## The dashboard

One Django page shows tomorrow's forecast, recent daily averages, how accurate past forecasts turned out to be
and the pattern across the year. PostgreSQL works out the daily averages, so only one row per day is sent
instead of every hour. Colours follow India's six official bands, from Good to Severe, and always come with a name or number.
The page is cached for 15 minutes. Charts use [Chart.js](https://www.chartjs.org), which
is included in the repository.

`render.yaml` holds the settings for hosting the site on Render's free plan.

## Alerts

`python manage.py alert` sends a Telegram message when tomorrow's forecast is above 120 µg/m³, which is where
India's "Very poor" band starts. Each forecast day is announced at most once.

The limit was chosen by testing on 2023 to 2026, five days ahead. At 120, 78% of alerts were right and 94% of
days above the limit were caught. At 250 ("Severe"), only 2% were caught, because the model rarely predicts
extreme days. The limit can be changed with `ALERT_LIMIT`.

To receive alerts, create a bot with [@BotFather](https://t.me/BotFather) and set `TELEGRAM_BOT_TOKEN` and
`TELEGRAM_CHAT_ID`. Without them, the command does nothing.

## How collection works

`python manage.py collect` does this for every active station:

1. Finds the newest saved hour and goes back five days, because files can arrive late.
2. Downloads PM2.5 from the OpenAQ archive and weather from Open-Meteo.
3. Rejects bad values: negative numbers, and 985 or more, which the monitors report at their limit or when faulty.
4. Saves new hours and updates changed ones, so running it twice is safe.
5. Records the run, so failures are easy to see in the admin site.

The first run downloads about ten years of history and takes around a minute. A GitHub Actions
schedule is included to collect data and forecast every day.

| Table | One row is |
| --- | --- |
| Station | A place where PM2.5 is measured |
| Reading | One measured hour of PM2.5 |
| Weather | One hour of modelled weather |
| JobRun | One collection, with its result |
| Forecast | One day's prediction, with the baseline |

## Run it yourself

You need Python 3.13 and PostgreSQL with a database called `airquality`.

```bash
pip install -r requirements.txt
export DEBUG=1
export DATABASE_URL=postgres://postgres:postgres@localhost:5432/airquality
python manage.py migrate
python manage.py collect
python manage.py forecast
python manage.py test
python manage.py runserver   # then open http://localhost:8000
```

To open the analysis notebook, also run `pip install -r requirements-analysis.txt`, then `jupyter lab`.

## Data sources

- PM2.5: [OpenAQ](https://openaq.org), measured at the US Embassy in New Delhi. The archive runs a few days behind.
- Weather: [Open-Meteo](https://open-meteo.com), CC BY 4.0, free for non-commercial use.
