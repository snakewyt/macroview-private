"""Shares and monetary aggregates for the liquidity dashboard."""

from datetime import date
from math import isfinite
import re


ETF_BASKET = {
    "510050.SH": "上证50ETF",
    "510300.SH": "沪深300ETF",
    "510500.SH": "中证500ETF",
    "512100.SH": "中证1000ETF",
    "159915.SZ": "创业板ETF",
    "588000.SH": "科创50ETF",
}


def _number(value):
    try:
        number = float(value)
    except (ValueError, TypeError):
        return None
    return number if isfinite(number) else None


def _month(value):
    digits = str(value).replace("-", "")
    if not re.fullmatch(r"20\d{2}(0[1-9]|1[0-2])", digits):
        return None
    return f"{digits[:4]}-{digits[4:]}"


def etf_share_history(raw, code):
    days = {}
    conflicted = set()
    for row in raw:
        if row.get("ts_code") != code:
            continue
        text = str(row.get("trade_date", ""))
        try:
            day = date.fromisoformat(text).isoformat()
        except ValueError:
            continue
        source_value = _number(row.get("total_share"))
        if source_value is None or source_value <= 0:
            continue
        shares = round(source_value * 10_000)
        if day in days and days[day] != shares:
            conflicted.add(day)
        days[day] = shares
    return [{"date": day, "shares": days[day]} for day in sorted(days.keys() - conflicted)]


def etf_share_summary(histories, sessions):
    days = sorted(set(sessions))
    session_index = {day: index for index, day in enumerate(days)}
    rows = []
    for code, label in ETF_BASKET.items():
        history = {row["date"]: row["shares"] for row in histories.get(code) or []}
        if not history:
            rows.append({"code": code, "label": label})
            continue
        latest = max(history)
        position = session_index.get(latest)
        changes = {}
        for interval in (1, 5, 20):
            if position is None or position < interval:
                continue
            base_day = days[position - interval]
            base = history.get(base_day)
            if base:
                delta = history[latest] - base
                changes[str(interval)] = {"shares": delta, "pct": round(100 * delta / base, 4)}
        rows.append({"code": code, "label": label, "date": latest, "shares": history[latest], "changes": changes})
    return rows


def money_stock_history(raw):
    by_month = {}
    for row in raw:
        month = _month(row.get("month"))
        m1, m2 = _number(row.get("m1")), _number(row.get("m2"))
        if month is None or month < "2025-01" or m1 is None or m2 is None or not 0 < m1 < m2:
            continue
        by_month[month] = {
            "date": month, "m1_trillion": round(m1 / 10_000, 4), "m2_trillion": round(m2 / 10_000, 4),
            "m1_yoy": _number(row.get("m1_yoy")), "m2_yoy": _number(row.get("m2_yoy")),
            "source": row.get("source") or "NewTruView",
        }
    return [by_month[month] for month in sorted(by_month)]


def social_financing_history(raw):
    by_month = {}
    for row in raw:
        month = _month(row.get("month"))
        if month is None:
            continue
        flow = _number(row.get("inc_month"))
        total = _number(row.get("stk_endval"))
        if (total is None or total <= 0) and flow is None:
            continue
        by_month[month] = {
            "date": month, "total_trillion": total if total is not None and total > 0 else None,
            "flow_trillion": round(flow / 10_000, 6) if flow is not None else None,
        }
    return [by_month[month] for month in sorted(by_month)]


def social_financing_view(official, provider, snapshot):
    totals = {
        row["date"]: {"date": row["date"], "total_trillion": row["total_trillion"], "source": "NewTruView"}
        for row in provider if row["total_trillion"] is not None
    }
    for row in official:
        if row.get("total_trillion") is not None:
            totals[row["date"]] = {**row, "source": "人民银行"}
    latest = totals[max(totals)] if totals else None
    if latest and latest.get("total_yoy") is None:
        year, month = latest["date"].split("-")
        previous = totals.get(f"{int(year) - 1}-{month}")
        if previous and previous["total_trillion"] > 0:
            latest["total_yoy"] = round((latest["total_trillion"] / previous["total_trillion"] - 1) * 100, 2)
    government_adjusted = next((row for row in reversed(official) if row.get("ex_government_yoy") is not None), None)
    by_flow = {
        row["date"]: {"date": row["date"], "value_trillion": row["flow_trillion"], "source": "NewTruView"}
        for row in provider if row["flow_trillion"] is not None
    }
    public = (snapshot.get("china_core") or {}).get("cn_social_financing") or {}
    month = _month(str(public.get("date") or "")[:7])
    observed = _number(public.get("value"))
    if month and observed is not None:
        by_flow[month] = {"date": month, "value_trillion": round(observed / 1e12, 6), "source": public.get("source") or "公开快照"}
    return {"stock": latest, "flow": by_flow[max(by_flow)] if by_flow else None, "government_adjusted": government_adjusted}
