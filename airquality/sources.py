"""Download PM2.5 and weather data. Nothing here touches the database.

PM2.5 comes from OpenAQ's public archive: one compressed CSV file per station per day.
Weather comes from Open-Meteo's free archive API.
"""

import csv
import gzip
import io
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import requests

ARCHIVE_URL = "https://openaq-data-archive.s3.amazonaws.com/"
WEATHER_URL = "https://archive-api.open-meteo.com/v1/archive"
XML_NAMESPACE = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}

# Embassy monitors report 985 or 1985 when they are at their limit or faulty, and negative
# numbers (often -999) when a reading is missing.
MONITOR_LIMIT = 985

WEATHER_FIELDS = {
    "temperature": "temperature_2m",
    "humidity": "relative_humidity_2m",
    "wind_speed": "wind_speed_10m",
    "precipitation": "precipitation",
}


def download(url, params=None):
    response = requests.get(url, params=params, timeout=60)
    response.raise_for_status()
    return response


def list_archive_files(openaq_id, since):
    """Names of the station's daily files from `since` (a date) onwards."""
    folder = f"records/csv.gz/locationid={openaq_id}/"
    first = f"{folder}year={since:%Y}/month={since:%m}/location-{openaq_id}-{since:%Y%m%d}"
    # "start-after" skips names that sort before `first`, so old files are not listed again.
    params = {"list-type": "2", "prefix": folder, "start-after": first}
    names = []
    while True:
        page = ET.fromstring(download(ARCHIVE_URL, params).content)
        names += [key.text for key in page.iterfind("s3:Contents/s3:Key", XML_NAMESPACE)]
        token = page.findtext("s3:NextContinuationToken", namespaces=XML_NAMESPACE)
        if not token:
            return names
        params["continuation-token"] = token


def parse_readings(text):
    """Turn one daily CSV into ({time: pm25}, number of rejected rows)."""
    readings, rejected = {}, 0
    for row in csv.DictReader(io.StringIO(text)):
        if row["parameter"] != "pm25":
            continue
        value = float(row["value"])
        if row["units"] != "µg/m³" or not 0 <= value < MONITOR_LIMIT:
            rejected += 1
            continue
        time = datetime.fromisoformat(row["datetime"]).astimezone(timezone.utc)
        readings[time] = value
    return readings, rejected


def fetch_readings(openaq_id, since):
    """All good PM2.5 readings from `since` onwards, and how many rows were rejected."""

    def fetch_file(name):
        return parse_readings(gzip.decompress(download(ARCHIVE_URL + name).content).decode())

    readings, rejected = {}, 0
    # The first run has thousands of small files, so download several at a time.
    with ThreadPoolExecutor(max_workers=16) as pool:
        for file_readings, file_rejected in pool.map(fetch_file, list_archive_files(openaq_id, since)):
            readings.update(file_readings)
            rejected += file_rejected
    return readings, rejected


def parse_weather(hourly):
    """Turn Open-Meteo's lists into {time: {field: value}}, skipping incomplete hours."""
    weather = {}
    for i, time in enumerate(hourly["time"]):
        values = {field: hourly[name][i] for field, name in WEATHER_FIELDS.items()}
        if None not in values.values():
            weather[datetime.fromisoformat(time).replace(tzinfo=timezone.utc)] = values
    return weather


def fetch_weather(latitude, longitude, since, until):
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": since.isoformat(),
        "end_date": until.isoformat(),
        "hourly": ",".join(WEATHER_FIELDS.values()),
        "timezone": "GMT",
    }
    return parse_weather(download(WEATHER_URL, params).json()["hourly"])
