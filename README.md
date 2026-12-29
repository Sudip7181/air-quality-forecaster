# Air Quality Forecaster

Collects PM2.5 (fine dust) readings and weather for New Delhi every day, and will forecast
tomorrow's average. Built with Django and PostgreSQL.

**Status:** data collection and analysis are done. The forecast, dashboard and alerts come next.

## What the data says

From ten years of hourly readings (November 2016 to December 2026):

- **Winter is the problem.** The typical day is 190 µg/m³ in November to January and 30 in July to September.
- **Winter nights are worst.** The average falls from 231 at 1 am to 138 at 5 pm.
- **Wind helps.** The windiest winter days have about 30% less PM2.5 than the calmest.
- **Missing data can mislead.** 2022 has the highest simple average, but only because its clean months are
  missing. Compared with the same months in other years, it was 7% below usual.

The charts and code are in [analysis/new_delhi.ipynb](analysis/new_delhi.ipynb).

## How collection works

`python manage.py collect` does this for every active station:

1. Finds the newest saved hour and goes back five days, because files can arrive late.
2. Downloads PM2.5 from the OpenAQ archive and weather from Open-Meteo.
3. Rejects bad values: negative numbers, and 985 or more, which the monitors report at their limit or when faulty.
4. Saves new hours and updates changed ones, so running it twice is safe.
5. Records the run, so failures are easy to see in the admin site.

The first run downloads about ten years of history and takes around a minute. A GitHub Actions
schedule is included for daily runs.

| Table | One row is |
| --- | --- |
| Station | A place where PM2.5 is measured |
| Reading | One measured hour of PM2.5 |
| Weather | One hour of modelled weather |
| JobRun | One collection, with its result |

## Run it yourself

You need Python 3.13 and PostgreSQL with a database called `airquality`.

```bash
pip install -r requirements.txt
export DEBUG=1
export DATABASE_URL=postgres://postgres:postgres@localhost:5432/airquality
python manage.py migrate
python manage.py collect
python manage.py test
```

To open the analysis notebook, also run `pip install -r requirements-analysis.txt`, then `jupyter lab`.

## Data sources

- PM2.5: [OpenAQ](https://openaq.org), measured at the US Embassy in New Delhi. The archive runs a few days behind.
- Weather: [Open-Meteo](https://open-meteo.com), CC BY 4.0, free for non-commercial use.
