"""Fetch official FRED observations, with public sources as fallback."""
import csv
import io
import math
import re
from datetime import date

import requests

_FRED = "https://fred.stlouisfed.org"
_FRED_API = "https://api.stlouisfed.org/fred/series/observations"
_SERIES = re.compile(r'<th\b[^>]*>\s*Series ID\s*</th>\s*<td\b[^>]*>\s*([A-Z0-9_]+)\s*</td>', re.I)
_TABLE = re.compile(r'<table\b[^>]*\bid=["\']data-table-observations["\'][^>]*>(.*?)</table>', re.I | re.S)
_ROW = re.compile(r'<th\b[^>]*>\s*(\d{4}-\d{2}-\d{2})\s*</th>\s*<td\b[^>]*>\s*([^<>]+?)\s*</td>', re.I)
_EXTRA = re.compile(r'<div\b[^>]*\bid=["\']extra-rows["\'][^>]*>(.*?)</div>', re.I | re.S)
_EXTRA_ROW = re.compile(r'#(\d{4}-\d{2}-\d{2})\|[ \t]*([^\s<]+)')


def _observations(pairs, start_date):
    points = {}
    for timestamp, raw in pairs:
        try:
            day = date.fromisoformat(timestamp.strip()).isoformat()
            value = float(raw.replace(",", "").strip())
            if day >= start_date and math.isfinite(value):
                points[day] = value
        except (ValueError, AttributeError):
            continue
    return [{"date": day, "value": value} for day, value in sorted(points.items())]


def parse_fred_csv(text, series_id, start_date):
    rows = csv.reader(io.StringIO(text.lstrip("\ufeff")))
    header = [field.strip() for field in next(rows, ())]
    if len(header) != 2 or header[0].lower() not in {"date", "observation_date"} or header[1] != series_id:
        return []
    return _observations((row for row in rows if len(row) == 2), start_date)


def parse_fred_table(text, series_id, start_date):
    series = _SERIES.search(text)
    table = _TABLE.search(text)
    if not series or series.group(1) != series_id or not table:
        return []
    extra = _EXTRA.search(text)
    pairs = _ROW.findall(table.group(1))
    if extra:
        pairs.extend(_EXTRA_ROW.findall(extra.group(1)))
    return _observations(pairs, start_date)


def _fetch_fred_api_history(get, series_id, start_date, api_key):
    try:
        response = get(
            _FRED_API,
            params={
                "series_id": series_id,
                "api_key": api_key,
                "file_type": "json",
                "observation_start": start_date,
                "units": "lin",
            },
            timeout=(3, 6),
            allow_redirects=False,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or "error_code" in payload:
            return []
        rows = payload.get("observations")
        if not isinstance(rows, list):
            return []
        return _observations(
            ((row.get("date"), row.get("value")) for row in rows if isinstance(row, dict)),
            start_date,
        )
    except (requests.RequestException, ValueError):
        # A requests exception may contain the URL including the API key.
        return []


def fetch_public_fred_history(series_id, start_date="2012-01-01", *, api_key="", get=None):
    """Prefer the official key-backed API; preserve the same series and units on fallback."""
    if not re.fullmatch(r"[A-Z0-9_]+", series_id):
        return []
    get = get or requests.get
    if api_key := api_key.strip():
        points = _fetch_fred_api_history(get, series_id, start_date, api_key)
        if points:
            return points
    routes = (
        (f"{_FRED}/graph/fredgraph.csv", {"id": series_id}, parse_fred_csv),
        (f"{_FRED}/data/{series_id}", None, parse_fred_table),
    )
    for url, params, parse in routes:
        try:
            response = get(url, params=params, timeout=(3, 6))
            response.raise_for_status()
            points = parse(response.text, series_id, start_date)
            if points:
                return points
        except (requests.RequestException, ValueError, csv.Error):
            pass
    return []
