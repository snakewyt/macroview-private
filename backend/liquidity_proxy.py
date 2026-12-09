"""全球 vs 中国流动性。

主图参考 TradingView 默认预设，使用公开数据。按日、周或月分别滚动计算标准分，
央行资产与 M2 在日周线中沿用最近可用值。计算不访问网络。
"""

from __future__ import annotations

import math
from bisect import bisect_right
from datetime import date, timedelta

Z_WINDOW = 24
PLOT_MONTHS = 96


def _month(value: str) -> str:
    text = str(value)[:7]
    return text if len(text) == 7 and text[4] == "-" else ""


def monthly_last(points) -> list:
    """每个月保留最后一条有效观测。"""
    chosen = {}
    for point in points or []:
        if not point or point.get("value") is None:
            continue
        month = _month(point.get("date") or "")
        if not month:
            continue
        try:
            value = float(point["value"])
        except (TypeError, ValueError):
            continue
        if not math.isfinite(value):
            continue
        date = str(point["date"])
        current = chosen.get(month)
        if current is None or date >= current[0]:
            chosen[month] = (date, value)
    return [{"date": month, "value": chosen[month][1]} for month in sorted(chosen)]


def net_liquidity(walcl, tga, rrp) -> list:
    """WALCL、TGA 为百万美元，RRP 为十亿美元。结果仍是百万美元。"""
    sheets = {
        "walcl": {item["date"]: item["value"] for item in monthly_last(walcl)},
        "tga": {item["date"]: item["value"] for item in monthly_last(tga)},
        "rrp": {item["date"]: item["value"] for item in monthly_last(rrp)},
    }
    months = sorted(set(sheets["walcl"]) & set(sheets["tga"]) & set(sheets["rrp"]))
    return [
        {
            "date": month,
            "value": sheets["walcl"][month] - sheets["tga"][month] - sheets["rrp"][month] * 1000.0,
        }
        for month in months
    ]


def year_over_year(monthly) -> list:
    indexed = {item["date"]: item["value"] for item in monthly}
    points = []
    for item in monthly:
        year, month = item["date"].split("-")
        base = indexed.get(f"{int(year) - 1}-{month}")
        if not base:
            continue
        points.append({"date": item["date"], "value": (item["value"] / base - 1.0) * 100.0})
    return points


def _shift_month(month: str, offset: int) -> str:
    year, month_number = map(int, month.split("-"))
    index = year * 12 + (month_number - 1) + offset
    shifted_year, shifted_month = divmod(index, 12)
    return f"{shifted_year:04d}-{shifted_month + 1:02d}"


def _pct(latest, base):
    if base in (None, 0):
        return None
    return round((latest / base - 1.0) * 100.0, 2)


def period_changes(monthly) -> dict | None:
    """存量相对 3、6、12 个月前的变化，单位是百分比。"""
    rows = monthly_last(monthly)
    if not rows:
        return None
    indexed = {item["date"]: item["value"] for item in rows}
    last = rows[-1]
    changes = {
        "date": last["date"],
        "m3": _pct(last["value"], indexed.get(_shift_month(last["date"], -3))),
        "m6": _pct(last["value"], indexed.get(_shift_month(last["date"], -6))),
        "m12": _pct(last["value"], indexed.get(_shift_month(last["date"], -12))),
    }
    if changes["m12"] is not None and changes["m12"] > 0 and changes["m3"] is not None and changes["m3"] < 0:
        changes["note"] = "近3个月已转负，同比仍为正。"
    elif changes["m12"] is not None and changes["m12"] < 0 and changes["m3"] is not None and changes["m3"] > 0:
        changes["note"] = "近3个月已转正，同比仍为负。"
    else:
        changes["note"] = ""
    return changes


def growth_inflation(pmi, cpi, pmi_date=None, cpi_date=None) -> dict:
    """PMI 低于 50 算收缩，CPI 同比高于 3% 算通胀偏高。只出状态，不进仓位分。"""
    base = {"pmi": pmi, "cpi": cpi, "pmi_date": pmi_date, "cpi_date": cpi_date}
    if pmi is None or cpi is None:
        return {**base, "label": "缺数据", "detail": "官方制造业 PMI 或 CPI 这次没有数。"}
    pmi = float(pmi)
    cpi = float(cpi)
    growing = pmi >= 50
    hot = cpi > 3
    if growing and not hot:
        label = "扩张且通胀不高"
    elif growing and hot:
        label = "扩张且通胀偏高"
    elif hot:
        label = "收缩且通胀偏高"
    else:
        label = "收缩且通胀不高"
    return {
        **base,
        "pmi": round(pmi, 2),
        "cpi": round(cpi, 2),
        "label": label,
        "detail": f"官方制造业 PMI {pmi:.1f}，CPI 同比 {cpi:.1f}%。",
    }


def rolling_z(monthly, window: int = Z_WINDOW, *, ddof: int = 1) -> list:
    points = []
    for index, item in enumerate(monthly):
        sample = monthly[index - window + 1:index + 1] if index + 1 >= window else []
        if len(sample) < window:
            continue
        values = [row["value"] for row in sample]
        mean = sum(values) / window
        variance = sum((value - mean) ** 2 for value in values) / (window - ddof)
        if variance <= 0:
            continue
        points.append({
            "date": item["date"],
            "value": item["value"],
            "z": (item["value"] - mean) / variance ** 0.5,
        })
    return points


def _summary(point: dict) -> dict:
    global_yoy = point["global_yoy"]
    china_yoy = point["china_yoy"]
    divergence = point["divergence"]
    if global_yoy > 0 and china_yoy > 0:
        regime = "两边都在扩张"
        signal = 1
    elif global_yoy < 0 and china_yoy < 0:
        regime = "两边都在收缩"
        signal = -1
    elif china_yoy > 0:
        regime = "中国松、全球紧"
        signal = 0
    else:
        regime = "中国紧、全球松"
        signal = 0
    if divergence >= 0.5:
        lead = "图上中国高于全球，中国这边相对更松"
    elif divergence <= -0.5:
        lead = "图上中国低于全球，中国这边相对更紧"
    else:
        lead = "两边离各自常态的距离接近"
    narrative = (
        f"{point['date']}：{regime}。"
        f"中国 M2 同比 {china_yoy:.1f}%，美国净流动性同比 {global_yoy:.1f}%。{lead}。"
    )
    return {
        "signal": signal,
        "view": regime,
        "narrative": narrative,
        "regime": regime,
    }


TV_K = 0.20
TV_LEAD_MONTHS = 2
TIMEFRAMES = {
    "day": {"label": "日", "window": 504, "lead": 42, "limit": 2020},
    "week": {"label": "周", "window": 104, "lead": 8, "limit": 416},
    "month": {"label": "月", "window": Z_WINDOW, "lead": TV_LEAD_MONTHS, "limit": PLOT_MONTHS},
}


def apply_tightness(stock: float, tightness: float, k: float = TV_K) -> float:
    """松紧标准分越高，流动性存量被压得越低。"""
    return stock * math.exp(-k * tightness)


def _month_range(start: str, end: str) -> list:
    months = []
    year, month = map(int, start.split("-"))
    while True:
        current = f"{year:04d}-{month:02d}"
        months.append(current)
        if current == end:
            return months
        month += 1
        if month == 13:
            month = 1
            year += 1


def _asof_table(points) -> list:
    return monthly_last(points)


def _lookup_asof(rows, month: str):
    found = None
    for row in rows:
        if row["date"] <= month:
            found = row["value"]
        else:
            break
    return found


def align_asof(series: dict) -> list:
    """各序列按月对齐。某月没有新数时，用该月之前最近的一条，不用未来的数。"""
    tables = {name: _asof_table(points) for name, points in series.items()}
    if any(not rows for rows in tables.values()):
        return []
    start = max(rows[0]["date"] for rows in tables.values())
    end = min(rows[-1]["date"] for rows in tables.values())
    if start > end:
        return []
    aligned = []
    for month in _month_range(start, end):
        values = {name: _lookup_asof(rows, month) for name, rows in tables.items()}
        if any(value is None for value in values.values()):
            continue
        values["date"] = month
        aligned.append(values)
    return aligned


def global_cb_usd(us, jpn, pboc, ecb, usdjpy, usdcny, eurusd) -> float:
    """统一成百万美元。日本资产和中国央行资产的原始单位是本币亿元量级，见调用处注释。"""
    return us + jpn * 100.0 / usdjpy + pboc * 100.0 / usdcny + ecb * eurusd


def _pine_z(points, window) -> dict:
    # Pine ta.stdev() defaults to population standard deviation.
    return {item["date"]: item["z"] for item in rolling_z(points, window, ddof=0)}


def _dated_series(points, *, monthly=False, lag_days=0):
    values = {}
    for point in points or []:
        try:
            raw = str(point["date"])
            value = float(point["value"])
            if monthly:
                month = _month(raw)
                observed = date.fromisoformat(month + "-01")
                # Without a release date, make the monthly value available at the following month end.
                published = point.get("available_date") or (
                    date.fromisoformat(_shift_month(month, 2) + "-01") - timedelta(days=1)
                ).isoformat()
                day = max(date.fromisoformat(published), observed)
            else:
                day = date.fromisoformat(raw[:10]) + timedelta(days=lag_days)
            if math.isfinite(value):
                values[day] = value
        except (KeyError, TypeError, ValueError):
            continue
    return values


def _market_calendar(tables, period) -> list[date]:
    if any(not table for table in tables.values()):
        return []
    end = min(max(table) for table in tables.values())
    days = sorted(day for day in tables["cn10y"] if day <= end and day.weekday() < 5)
    if period == "day":
        return days
    weeks = {}
    for day in days:
        weeks[day.isocalendar()[:2]] = day
    return list(weeks.values())


def _align_market_dates(tables, days):
    if any(not table for table in tables.values()):
        return []
    dates = {key: sorted(table) for key, table in tables.items()}
    result = []
    for day in days:
        positions = {key: bisect_right(available, day) - 1 for key, available in dates.items()}
        if min(positions.values()) < 0:
            continue
        result.append({
            "date": day.isoformat(),
            **{key: tables[key][dates[key][position]] for key, position in positions.items()},
        })
    return result


def _plot_dates(days, period, lead):
    if not days:
        return {}
    projected = days[:]
    next_day = days[-1]
    while len(projected) < len(days) + lead:
        if period == "week":
            next_day += timedelta(days=11 - next_day.weekday())
        else:
            next_day += timedelta(days=1)
            if next_day.weekday() >= 5:
                continue
        projected.append(next_day)
    return {day.isoformat(): projected[i + lead].isoformat() for i, day in enumerate(days)}


def _adjust_stock(stock, first, second, cn10y) -> list:
    adjusted = []
    for point in stock:
        day = point["date"]
        if day in first and day in second and day in cn10y:
            tightness = first[day] + second[day] - cn10y[day]
            adjusted.append({"date": day, "value": apply_tightness(point["value"], tightness)})
    return adjusted


def build_tv_proxy(
    walcl, jpn, pboc, ecb,
    usdjpy, usdcny, eurusd,
    china_m2, dxy, hy, cn10y, interbank,
    pmi=None, cpi=None, pmi_date=None, cpi_date=None,
    *, period="month",
) -> dict:
    """使用对应周期的观察点做两次滚动标准化。"""
    settings = TIMEFRAMES[period]
    label, window, lead = settings["label"], settings["window"], settings["lead"]
    balance_inputs = {
        "us": walcl, "jpn": jpn, "pboc": pboc, "ecb": ecb,
        "usdjpy": usdjpy, "usdcny": usdcny, "eurusd": eurusd,
    }
    modifiers = {"dxy": dxy, "hy": hy, "cn10y": cn10y, "cny": usdcny, "ib": interbank}
    if period == "month":
        balance_sheets = align_asof(balance_inputs)
        china_stock = align_asof({"value": china_m2})
        series = {key: align_asof({"value": rows}) for key, rows in modifiers.items()}
    else:
        quotes = {key: _dated_series(rows) for key, rows in modifiers.items()}
        quotes["usdjpy"] = _dated_series(usdjpy)
        quotes["eurusd"] = _dated_series(eurusd)
        days = _market_calendar(quotes, period)
        sheets = {
            key: _dated_series(rows, monthly=key in {"jpn", "pboc"}, lag_days=2 if key in {"us", "ecb"} else 0)
            for key, rows in balance_inputs.items()
        }
        balance_sheets = _align_market_dates(sheets, days)
        china_stock = _align_market_dates({"value": _dated_series(china_m2, monthly=True)}, days)
        series = {key: _align_market_dates({"value": quotes[key]}, days) for key in modifiers}
        plot_dates = _plot_dates(days, period, lead)
    global_stock = [
        {"date": row["date"], "value": global_cb_usd(
            row["us"], row["jpn"], row["pboc"], row["ecb"], row["usdjpy"], row["usdcny"], row["eurusd"],
        )}
        for row in balance_sheets
        if row["usdjpy"] > 0 and row["usdcny"] > 0 and row["eurusd"] > 0
    ]
    z = {key: _pine_z(rows, window) for key, rows in series.items()}
    global_level = _adjust_stock(global_stock, z["dxy"], z["hy"], z["cn10y"])
    china_level = _adjust_stock(china_stock, z["cny"], z["ib"], z["cn10y"])
    z_global = _pine_z(global_level, window)
    z_china = _pine_z(china_level, window)
    points = []
    for observed in sorted(set(z_global) & set(z_china)):
        points.append({
            "date": _shift_month(observed, lead) if period == "month" else plot_dates[observed],
            "obs": observed,
            "global_z": round(z_global[observed], 2),
            "china_z": round(z_china[observed], 2),
            "divergence": round(z_china[observed] - z_global[observed], 2),
        })
    points = points[-settings["limit"]:]
    grid = growth_inflation(pmi, cpi, pmi_date, cpi_date)
    changes = {"global": period_changes(global_stock), "china": period_changes(china_stock)}
    base = {
        "period": period,
        "transform": f"{window} 期标准分 · 前移 {lead} 期",
        "method": f"公开数据{label}线 · 参考 TradingView 默认预设",
        "source": "美联储 WALCL、日本央行 JPNASSETS、欧洲央行 ECBASSETSW、人民银行总资产、统计局 M2。美元为广义美元，信用利差为穆迪 Baa 减 10 年美债，银行间利率为 Shibor 1周。",
        "global_month": global_stock[-1]["date"] if global_stock else None,
        "china_month": china_stock[-1]["date"] if china_stock else None,
        "points": points,
        "changes": changes,
        "grid": grid,
    }
    if not points:
        return {
            **base,
            "signal": None,
            "view": "缺数据",
            "narrative": "序列还不够长，或某一路数据没对齐，图先空着。",
            "regime": "缺数据",
            "as_of": None,
            "global_z": None,
            "china_z": None,
            "divergence": None,
        }
    last = points[-1]
    if last["global_z"] > 0 and last["china_z"] > 0:
        regime = "两边都高于常态"
        signal = 1
    elif last["global_z"] < 0 and last["china_z"] < 0:
        regime = "两边都低于常态"
        signal = -1
    elif last["china_z"] > last["global_z"]:
        regime = "中国高于全球"
        signal = 0
    else:
        regime = "中国低于全球"
        signal = 0
    narrative = (
        f"观察{'月' if period == 'month' else '日'} {last['obs']}，图上位置 {last['date']}。"
        f"{regime}。全球 {last['global_z']:.2f}，中国 {last['china_z']:.2f}。"
        f"零对应最近 {window} 期的平均水平。"
    )
    return {
        **base,
        "signal": signal,
        "view": regime,
        "narrative": narrative,
        "regime": regime,
        "as_of": last["date"],
        "obs": last["obs"],
        "global_z": last["global_z"],
        "china_z": last["china_z"],
        "divergence": last["divergence"],
    }


def build_liquidity_proxy(walcl, tga, rrp, china_m2=None, china_yoy=None, pmi=None, cpi=None, pmi_date=None, cpi_date=None) -> dict:
    """china_m2 是存量；china_yoy 已经是同比，二者给一个即可。"""
    net = net_liquidity(walcl, tga, rrp)
    china_level = monthly_last(china_m2)
    supplied_yoy = monthly_last(china_yoy)
    china_growth = supplied_yoy if supplied_yoy else year_over_year(china_level)
    china_asof = (supplied_yoy or china_level)
    global_z = {item["date"]: item for item in rolling_z(year_over_year(net))}
    china_z = {item["date"]: item for item in rolling_z(china_growth)}
    points = []
    for month in sorted(set(global_z) & set(china_z)):
        left = global_z[month]
        right = china_z[month]
        points.append({
            "date": month,
            "global_z": round(left["z"], 2),
            "china_z": round(right["z"], 2),
            "divergence": round(right["z"] - left["z"], 2),
            "global_yoy": round(left["value"], 2),
            "china_yoy": round(right["value"], 2),
        })
    points = points[-PLOT_MONTHS:]
    base = {
        "transform": "24个月标准分",
        "global_month": net[-1]["date"] if net else None,
        "china_month": china_asof[-1]["date"] if china_asof else None,
        "source": "美国净流动性：FRED WALCL、WTREGEN、RRPONTSYD。中国 M2：国家统计局。",
        "points": points,
        "changes": {
            "global": period_changes(net),
            "china": period_changes(china_level),
        },
        "grid": growth_inflation(pmi, cpi, pmi_date, cpi_date),
    }
    if not points:
        return {
            **base,
            "signal": None,
            "view": "缺数据",
            "narrative": "全球或中国的序列还不够 3 年，图先空着。",
            "regime": "缺数据",
            "as_of": None,
            "global_yoy": None,
            "china_yoy": None,
            "global_z": None,
            "china_z": None,
            "divergence": None,
        }
    last = points[-1]
    return {
        **base,
        **_summary(last),
        "as_of": last["date"],
        "global_yoy": last["global_yoy"],
        "china_yoy": last["china_yoy"],
        "global_z": last["global_z"],
        "china_z": last["china_z"],
        "divergence": last["divergence"],
    }
