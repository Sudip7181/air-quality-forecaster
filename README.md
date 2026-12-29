# Air Quality Forecaster

Collects PM2.5 (fine dust) readings and weather for New Delhi every day, and will forecast
tomorrow's average. Built with Django and PostgreSQL.

**Status:** data collection works. The analysis, forecast, dashboard and alerts come next.

## How collection works

`python manage.py collect` does this for every active station:

1. Finds the newest saved hour and goes back five days, because files can arrive late.
2. Downloads PM2.5 from the OpenAQ archive and weather from Open-Meteo.
3. Rejects bad values: negative numbers, and 985, which the monitor reports at its limit or when faulty.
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

## Data sources

- PM2.5: [OpenAQ](https://openaq.org), measured at the US Embassy in New Delhi. The archive runs a few days behind.
- Weather: [Open-Meteo](https://open-meteo.com), CC BY 4.0, free for non-commercial use.
