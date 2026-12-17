"""Refresh the public Macroview Fed history snapshot from FRED CSV (no key)."""
import csv
import io
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.request import Request, urlopen

OUT = Path(__file__).resolve().parents[1] / "frontend/src/data/fedPolicyHistory.json"
SERIES = ("DFEDTAR", "DFEDTARL", "DFEDTARU", "FEDFUNDS")
CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id="


def fetch_series(series):
    request = Request(CSV + series, headers={"User-Agent": "Macroview/1.0"})
    with urlopen(request, timeout=25) as response:
        rows = csv.DictReader(io.StringIO(response.read().decode("utf-8-sig")))
        out = {}
        for row in rows:
            raw = row[series]
            if raw not in ("", "."):
                day = date.fromisoformat(row["observation_date"]).isoformat()
                value = Decimal(raw) * 100
                if not value.is_finite() or value < 0:
                    raise ValueError(f"{series}: invalid observation {day}")
                if day in out:
                    raise ValueError(f"{series}: duplicate observation {day}")
                out[day] = int(value) if value == int(value) else float(value)
    return out


def make_snapshot(point, lower, upper, actual):
    if (min(point, default="") != "1982-09-27"
            or max(point, default="") != "2008-12-15"
            or min(lower, default="") != "2008-12-16"
            or lower.keys() != upper.keys()
            or min(actual, default="") != "1954-07-01"):
        raise ValueError("Unexpected FRED data coverage or inconsistent policy range")
    if any(lower[day] > upper[day] for day in lower):
        raise ValueError("Lower bound exceeds upper bound")
    last_month_idx = None
    for day in sorted(actual):
        ts = date.fromisoformat(day)
        month_idx = ts.year * 12 + ts.month
        if ts.day != 1 or (last_month_idx is not None and month_idx != last_month_idx + 1):
            raise ValueError(f"Non-contiguous monthly effective rate: {day}")
        last_month_idx = month_idx

    bounds = {day: (v, v) for day, v in point.items()}
    bounds.update({day: (v, upper[day]) for day, v in lower.items()})
    policy = []
    last_day, last_bounds = None, None
    for day, pair in sorted(bounds.items()):
        ts = date.fromisoformat(day)
        if last_day is not None and (ts - last_day).days != 1:
            raise ValueError(f"Policy series has a gap before {day}")
        if pair != last_bounds:
            policy.append([day, *pair])
        last_day, last_bounds = ts, pair
    if len(policy) < 50 or len(actual) < 800:
        raise ValueError("Insufficient history")
    return {"policy_through": max(bounds), "policy": policy,
            "effective_monthly": sorted([day, v] for day, v in actual.items())}


def main():
    with ThreadPoolExecutor(max_workers=4) as executor:
        payload = make_snapshot(*executor.map(fetch_series, SERIES))
    if OUT.exists():
        previous = json.loads(OUT.read_text(encoding="utf-8"))
        if (payload["policy_through"] < previous["policy_through"]
                or payload["effective_monthly"][-1][0] < previous["effective_monthly"][-1][0]):
            raise ValueError("Upstream dates moved backwards; keeping local snapshot")
    temp = OUT.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, separators=(",", ":")) + "\n", encoding="utf-8")
    temp.replace(OUT)
    print(f"Fed snapshot through {payload['policy_through']}; {len(payload['policy']) - 1} changes; "
          f"{len(payload['effective_monthly'])} monthly effective observations")


if __name__ == "__main__":
    main()
