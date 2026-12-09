"""A股流动性观察指标。计算不访问网络，也不参与牛熊条件计数。"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from datetime import date, timedelta
from math import isfinite
from statistics import median


def financing_series(snapshot: dict) -> list[dict]:
    margin = (snapshot.get("china_core") or {}).get("cn_margin_balance") or {}
    rows = {}
    for row in margin.get("history") or []:
        try:
            day = date.fromisoformat(row["date"]).isoformat()
            value = float(row["financing_balance"])
        except (TypeError, ValueError, KeyError):
            continue
        if isfinite(value) and value > 0:
            rows[day] = {"date": day, "value": value}
    return [rows[day] for day in sorted(rows)]


def financing_strength(series: list[dict]) -> dict | None:
    if len(series) < 21:
        return None
    changes = [
        (row["value"] / series[index - 20]["value"] - 1) * 100
        for index, row in enumerate(series[20:], 20)
    ]
    prior = sorted(changes[-253:-1])
    latest = changes[-1]
    percentile = None
    if len(prior) >= 20:
        rank = (bisect_left(prior, latest) + bisect_right(prior, latest)) / 2
        percentile = round(rank / len(prior) * 100, 1)
    return {
        "date": series[-1]["date"],
        "change_pct": round(latest, 2),
        "prior_percentile": percentile,
        "prior_count": len(prior),
    }


def credit_structure(rows: list[dict]) -> list[dict]:
    """存量先扣政府债券，再在同月之间算同比。"""
    indexed = {row["month"]: row for row in rows}
    result = []
    for month, row in sorted(indexed.items()):
        prior = indexed.get(f"{int(month[:4]) - 1}-{month[5:]}")
        ex_gov_yoy = None
        if prior:
            previous = prior["total"] - prior["government"]
            if previous > 0:
                ex_gov_yoy = round(((row["total"] - row["government"]) / previous - 1) * 100, 2)
        result.append({
            "date": month,
            "available_date": row.get("available_date"),
            "total_trillion": row["total"],
            "government_trillion": row["government"],
            "ex_government_trillion": round(row["total"] - row["government"], 4),
            "total_yoy": row["total_yoy"],
            "ex_government_yoy": ex_gov_yoy,
            "rmb_loans_yoy": row["rmb_loans_yoy"],
        })
    return result


def breadth_point(day: str, quotes: list[dict]) -> dict | None:
    seen = set()
    above = 0
    for row in quotes:
        code = row.get("ts_code")
        if not code or not code.endswith((".SH", ".SZ")) or code in seen:
            continue
        if row.get("trade_date") != day.replace("-", ""):
            continue
        try:
            close, average, volume = (float(row[key]) for key in ("close_hfq", "ma_hfq_60", "vol"))
        except (KeyError, ValueError, TypeError):
            continue
        if not all(isfinite(value) and value > 0 for value in (close, average, volume)):
            continue
        seen.add(code)
        above += close > average
    if not seen:
        return None
    return {"date": day, "eligible": len(seen), "above": above, "pct": round(100 * above / len(seen), 2)}


def breadth_trend(weekly: list[dict], index: list[dict]) -> dict | None:
    if not weekly:
        return None
    latest = weekly[-1]
    if len(weekly) < 5:
        return {**latest, "change_pp": None, "view": "等待满五个周度观测"}
    recent = weekly[-5:]
    first, last = (date.fromisoformat(row["date"]) for row in (recent[0], recent[-1]))
    if not timedelta(days=24) <= last - first <= timedelta(days=35):
        return {**latest, "change_pp": None, "view": "近期周度样本不连续"}
    move = round(latest["pct"] - recent[0]["pct"], 2)
    levels = {row["date"]: row["value"] for row in index}
    closes = [levels.get(row["date"]) for row in recent]
    if move < 0 and all(value is not None for value in closes) and closes[-1] > max(closes[:-1]):
        view = "沪深300创近五周新高，市场宽度收窄"
    else:
        view = "参与面扩大" if move > 0 else "参与面收窄" if move < 0 else "参与面持平"
    return {**latest, "change_pp": move, "view": view}


def compare_confirmations(history, financing, confirmations, index):
    """在同一批有数据的月份内，对比原条件与得到确认的子集。"""
    samples = {}
    trading_days = sorted({row["date"] for row in index})
    breadth = confirmations["breadth_history"]
    credit = confirmations["credit_history"]
    credit_by_month = {row["date"]: row for row in credit}
    for record in history:
        if not record["forward"] or record["bull_met"] == record["bear_met"]:
            continue
        month = record["date"]
        cutoff = month + "-31"
        market_day = bisect_right(trading_days, cutoff) - 1
        balance = None
        if market_day >= 0:
            latest_trading_day = trading_days[market_day]
            balance = financing_strength([row for row in financing if row["date"] < latest_trading_day])
            if balance and (date.fromisoformat(latest_trading_day) - date.fromisoformat(balance["date"])).days > 14:
                balance = None
        recent_breadth = [row for row in breadth if row["date"] <= cutoff][-5:]
        width = breadth_trend(recent_breadth, [])
        if width and width["date"][:7] != month:
            width = None
        issued = [
            row for row in credit
            if (row["available_date"] <= cutoff if row.get("available_date") else row["date"] < month)
        ]
        credit_change = _credit_direction(issued[-1], credit_by_month) if issued else None
        signals = {
            "financing": balance["change_pct"] if balance else None,
            "breadth": width["change_pp"] if width else None,
            "credit": credit_change,
        }
        bull = record["bull_met"] > record["bear_met"]
        mode = "bull" if bull else "bear"
        for key, signal in signals.items():
            if signal is None:
                continue
            for horizon, stats in record["forward"].items():
                base, aligned = samples.setdefault((key, mode, horizon), ([], []))
                base.append(stats)
                if (bull and signal > 0) or (not bull and signal < 0):
                    aligned.append(stats)

    output = {}
    for (key, mode, horizon), (base, aligned) in sorted(samples.items()):
        output.setdefault(mode, {}).setdefault(key, {})[horizon] = {
            "baseline": _median_outcomes(base),
            "confirmed": _median_outcomes(aligned),
        }
    return output


def _credit_direction(latest, by_month):
    year, month = map(int, latest["date"].split("-"))
    prior_year, prior_month = divmod(year * 12 + month - 4, 12)
    prior = by_month.get(f"{prior_year:04d}-{prior_month + 1:02d}")
    if prior is None:
        return None
    fields = ("ex_government_yoy", "rmb_loans_yoy")
    if any(row[field] is None for row in (latest, prior) for field in fields):
        return None
    deltas = [latest[field] - prior[field] for field in fields]
    if min(deltas) > 0:
        return 1
    if max(deltas) < 0:
        return -1
    return 0


def _median_outcomes(rows):
    return {
        "count": len(rows),
        "return_pct": round(median(row["return_pct"] for row in rows), 2) if rows else None,
        "drawdown_pct": round(median(row["drawdown_pct"] for row in rows), 2) if rows else None,
    }
