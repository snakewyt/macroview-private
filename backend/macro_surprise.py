"""Strictly compare a first release to a dated, same-series consensus."""
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

_BEIJING = timezone(timedelta(hours=8))
_ZONED_STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})$")
_RELEASE_TIME = re.compile(r"^\d{2}:\d{2}$")
_UNITS = {"%": "个百分点", "bp": "基点", "万": "万", "千": "千", "点": "点"}


def _value(reading):
    if isinstance(reading, bool) or not isinstance(reading, (float, int)):
        return None
    try:
        number = Decimal(str(reading))
        return number if number.is_finite() else None
    except InvalidOperation:
        return None


def _source(reading):
    value = reading.get("source_url")
    if not isinstance(value, str):
        return None
    try:
        parsed = urlsplit(value)
        return value if parsed.scheme == "https" and parsed.hostname and not parsed.username else None
    except ValueError:
        return None


def compare_market_surprise(event, evidence):
    """Return None when release timing, comparable units or provenance are missing."""
    if event.get("status") != "released" or not event.get("actual") or not isinstance(evidence, dict):
        return None
    actual, expected = evidence.get("initial"), evidence.get("consensus")
    if not isinstance(actual, dict) or not isinstance(expected, dict):
        return None
    if actual.get("kind") != "initial_release" or expected.get("kind") != "market_consensus":
        return None
    for field in ("series", "period", "unit"):
        if not actual.get(field) or actual[field] != expected.get(field):
            return None
    unit = actual["unit"]
    metric = actual.get("metric")
    if unit not in _UNITS or not isinstance(metric, str) or not metric.strip():
        return None
    a, e = _value(actual.get("value")), _value(expected.get("value"))
    source_url, actual_url = _source(expected), _source(actual)
    if a is None or e is None or not source_url or not actual_url:
        return None

    release_time, quoted_at = event.get("time"), expected.get("as_of")
    precision = expected.get("as_of_precision")
    if (
        not isinstance(release_time, str) or not _RELEASE_TIME.fullmatch(release_time)
        or not isinstance(quoted_at, str) or not _ZONED_STAMP.fullmatch(quoted_at)
        or precision not in ("date", "timestamp")
    ):
        return None
    try:
        release = datetime.fromisoformat(event["date"]+"T"+release_time).replace(tzinfo=_BEIJING)
        source_dt = datetime.fromisoformat(quoted_at.replace("Z", "+00:00"))
    except (KeyError, TypeError, ValueError):
        return None
    # A date-only source must clear the entire local day, not just its start.
    upper_bound = source_dt.replace(hour=23, minute=59, second=59, microsecond=999999) if precision == "date" else source_dt
    if upper_bound >= release:
        return None

    difference = a - e
    return {
        "metric": metric, "series": actual["series"], "period": actual["period"], "unit": unit,
        "actual": float(a), "expectation": float(e), "difference": float(difference),
        "difference_unit": _UNITS[unit],
        "status": "above" if difference > 0 else "below" if difference < 0 else "inline",
        "as_of": upper_bound.isoformat(timespec="seconds"),
        "as_of_precision": precision,
        "as_of_label": (expected.get("as_of_label") or source_dt.date().isoformat()) if precision == "date" else source_dt.astimezone(_BEIJING).strftime("%Y-%m-%d %H:%M（北京时间）"),
        "source_url": source_url,
        "source_label": expected.get("source_label") or "会前市场共识",
        "release_at": release.isoformat(timespec="seconds"),
        "actual_source_url": actual_url,
    }
