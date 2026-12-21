"""Fetch one official FRED series through CSV or its public observations table."""
import csv
import io
import math
import re
from datetime import date

import requests

_FRED = "https://fred.stlouisfed.org"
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


def fetch_public_fred_history(series_id, start_date="2012-01-01", *, get=None):
    """Neither endpoint needs a key; a fallback cannot change series, dates, or units."""
    if not re.fullmatch(r"[A-Z0-9_]+", series_id):
        return []
    get = get or requests.get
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
