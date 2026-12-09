"""公开社融数据及可选的 A 股市场宽度数据。"""

from collections import defaultdict, deque
from datetime import date, timedelta
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from math import isfinite
import os
import re
from time import monotonic, sleep
from urllib.parse import urljoin

import pandas as pd
import requests
from lxml import html

from liquidity_confirmations import breadth_point, breadth_trend, credit_structure
from liquidity_funds import ETF_BASKET, etf_share_history, etf_share_summary, money_stock_history, social_financing_history, social_financing_view

PBOC = "https://www.pbc.gov.cn/diaochatongjisi/116219/index.html"
PBOC_REPORTS = "https://www.pbc.gov.cn/diaochatongjisi/116219/116225/index.html"
NBS_REPORTS = "https://www.stats.gov.cn/sj/zxfb/"
NEWTRUVIEW_BASE = "http://newtruview.cn:8800/v1/market"
NEWTRUVIEW_DAILY = NEWTRUVIEW_BASE + "/daily"


def _get(session, url):
    response = session.get(url, timeout=8)
    response.raise_for_status()
    try:
        return response.content.decode("utf-8")
    except UnicodeDecodeError:
        return response.content.decode("gb18030")


def _links(session, url):
    return [
        (" ".join(node.text_content().split()), urljoin(url, node.get("href")))
        for node in html.fromstring(_get(session, url)).xpath("//a[@href]")
    ]


def _release_index(url):
    try:
        with requests.Session() as session:
            return _links(session, url)
    except (OSError, ValueError, requests.RequestException) as exc:
        print(f"发布日期索引获取失败：{type(exc).__name__}")
        return []


def fetch_release_dates():
    """从官方公告链接读取实际发布日。目录没有涵盖的历史交给回测的滞后规则。"""
    indexes = [PBOC_REPORTS, NBS_REPORTS, *(f"{NBS_REPORTS}index_{i}.html" for i in range(1, 5))]
    results = {key: {} for key in ("m1_yoy", "m2_yoy", "credit_yoy", "industrial_profit_yoy", "nominal_gdp_yoy")}
    quarters = {"一": 3, "二": 6, "三": 9, "四": 12}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for listings in pool.map(_release_index, indexes):
            for title, url in listings:
                matches = re.search(r"/(?:t)?(20\d{6})(?:_|\d|/)", url)
                if not matches:
                    continue
                raw = matches[1]
                try:
                    published = date.fromisoformat(f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}")
                except ValueError:
                    continue
                period = re.match(r"^(20\d\d)年(.*)", title)
                if not period:
                    continue
                year, rest = period.groups()
                if "金融统计数据报告" in rest and url.startswith("https://www.pbc.gov.cn/"):
                    name = rest.split("金融统计数据报告", 1)[0]
                    mon = re.fullmatch(r"(\d{1,2})月", name)
                    month = int(mon[1]) if mon else {"一季度": 3, "上半年": 6, "前三季度": 9, "": 12}.get(name)
                    keys = ("m1_yoy", "m2_yoy", "credit_yoy")
                elif "国内生产总值初步核算结果" in rest:
                    found = re.match(r"第?([一二三四])季度", rest)
                    month = quarters[found[1]] if found else None
                    keys = ("nominal_gdp_yoy",)
                elif "全国规模以上工业企业利润" in rest:
                    name = rest.split("全国规模以上工业企业利润", 1)[0]
                    found = re.search(r"(\d{1,2})月份?$", name)
                    month = int(found[1]) if found else 12 if not name else None
                    keys = ("industrial_profit_yoy",)
                else:
                    continue
                if month and 1 <= month <= 12 and published > _end_of_period(int(year), month):
                    period_key = f"{year}-{month:02d}"
                    for key in keys:
                        old = results[key].get(period_key, published.isoformat())
                        results[key][period_key] = min(old, published.isoformat())
    return results


def _end_of_period(year, month):
    next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)
    return date(next_year, next_month, 1) - timedelta(days=1)


def parse_credit_table(text, year):
    for table in pd.read_html(StringIO(text), header=None):
        table = table.fillna("")
        labels = table.iloc[:, 0].astype(str)
        rows = {}
        for name, pattern in (
            ("total", r"^社会融资规模存量(?:\s+AFRE\(stock\)|$)|^AFRE\s*\(stock\)$"),
            ("loans", r"RMB\s+loans|^人民币贷款"),
            ("government", r"Government\s+bonds|^政府债券"),
        ):
            matches = table[labels.str.contains(pattern, case=False, regex=True)]
            if not matches.empty:
                rows[name] = matches.iloc[0]
        if len(rows) != 3:
            continue
        periods = next((
            row for _, row in table.iterrows()
            if re.fullmatch(fr"{year}[./年-]0?1月?", str(row.iloc[1]).strip())
        ), None)
        if periods is None:
            continue
        result = []
        for month in range(1, 13):
            stock_col = 2 * month - 1
            if stock_col + 1 >= len(periods):
                break
            try:
                total = float(rows["total"].iloc[stock_col])
                government = float(rows["government"].iloc[stock_col])
                yoy = float(rows["total"].iloc[stock_col + 1])
                loans_yoy = float(rows["loans"].iloc[stock_col + 1])
            except (TypeError, ValueError):
                continue
            if 0 < government < total:
                result.append({
                    "month": f"{year}-{month:02d}", "total": total, "government": government,
                    "total_yoy": yoy, "rmb_loans_yoy": loans_yoy,
                })
        return result
    return []


def fetch_credit_structure():
    with requests.Session() as session:
        links = _links(session, PBOC)
        annual = {
            int(label[:4]): url for label, url in links
            if re.fullmatch(r"20\d\d年统计数据", label.replace(" ", ""))
        }
        result = []
        for year in sorted(annual)[-3:]:
            financing = next((url for label, url in _links(session, annual[year]) if label.startswith("社会融资规模")), None)
            if not financing:
                continue
            for label, url in _links(session, financing):
                if label.lower() not in {"htm", "html"} or "/attachDir/" not in url:
                    continue
                rows = parse_credit_table(_get(session, url), year)
                if rows:
                    result.extend(rows)
                    break
    return credit_structure(result)


def _weekly_sessions(index, today):
    weeks = {}
    current_week = today - timedelta(days=today.weekday())
    sessions = sorted({date.fromisoformat(row["date"]) for row in index})
    for day in sessions:
        if day < current_week:
            weeks[day.isocalendar()[:2]] = day.isoformat()
    return [day.isoformat() for day in sessions], list(weeks.values())


def _tushare_weekly_breadth(weeks, previous, token):
    saved = {row["date"]: row for row in previous if row.get("source", "Tushare Pro") == "Tushare Pro"}
    with requests.Session() as session:
        for day in weeks[-10:]:
            if day in saved:
                continue
            response = session.post(
                "https://api.tushare.pro",
                json={
                    "api_name": "stk_factor_pro",
                    "token": token,
                    "params": {"trade_date": day.replace("-", "")},
                    "fields": "ts_code,trade_date,close_hfq,ma_hfq_60,vol",
                },
                timeout=8,
            )
            response.raise_for_status()
            payload = response.json()
            if payload.get("code") != 0:
                raise ValueError("Tushare 技术因子接口不可用，请检查权限")
            batch = payload.get("data") or {}
            rows = [dict(zip(batch.get("fields", []), values)) for values in batch.get("items") or []]
            point = breadth_point(day, rows)
            if point and point["eligible"] >= 3000:
                saved[day] = {**point, "source": "Tushare Pro"}
    return [saved[day] for day in sorted(saved)[-520:]]


def _newtruview_rows(payload):
    if not isinstance(payload, dict) or payload.get("code") != 0:
        raise ValueError("NewTruView 接口拒绝请求")
    data = payload.get("data")
    if isinstance(data, dict):
        for field in ("items", "rows", "list", "data"):
            if isinstance(data.get(field), list):
                items = data[field]
                fields = data.get("fields") or payload.get("fields")
                if fields and items and isinstance(items[0], list):
                    return [dict(zip(fields, row)) for row in items]
                return items
    if isinstance(data, list):
        if payload.get("fields") and data and isinstance(data[0], list):
            return [dict(zip(payload["fields"], row)) for row in data]
        return data
    raise ValueError("NewTruView 数据结构不符")


def _adjusted_quotes(day, rows, prices):
    observed = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        code = str(row.get("ts_code") or "")
        if not re.fullmatch(r"(?:6\d{5}\.SH|[03]\d{5}\.SZ)", code) or code in observed:
            continue
        if str(row.get("trade_date")).replace("-", "") != day.replace("-", ""):
            continue
        try:
            close = float(row["close"])
            factor = float(row["adj_factor"])
            volume = float(row["vol"] if row.get("vol") is not None else row["volume"])
        except (KeyError, ValueError, TypeError):
            continue
        adjusted = close * factor
        if not all(isfinite(value) and value > 0 for value in (close, factor, adjusted, volume)):
            continue
        observed[code] = (adjusted, volume)
    if len(observed) < 4000:
        raise ValueError("NewTruView 日线截面覆盖不足")

    quotes = []
    for code, (adjusted, volume) in observed.items():
        window = prices[code]
        window.append(adjusted)
        if len(window) == 60:
            quotes.append({
                "ts_code": code, "trade_date": day.replace("-", ""), "close_hfq": adjusted,
                "ma_hfq_60": sum(window) / 60, "vol": volume,
            })
    return quotes


def _newtruview_quotes(session, day, prices, token):
    for attempt in range(1, 4):
        started = monotonic()
        try:
            response = session.get(
                NEWTRUVIEW_DAILY,
                params={"token": token, "trade_date": day.replace("-", ""), "adj": "none", "limit": 8000},
                timeout=12,
                allow_redirects=False,
            )
            if response.status_code != 200:
                print(f"NewTruView {day} 第 {attempt} 次请求：HTTP {response.status_code}")
            else:
                return _adjusted_quotes(day, _newtruview_rows(response.json()), prices)
        except (requests.RequestException, ValueError) as exc:
            print(f"NewTruView {day} 第 {attempt} 次请求：{type(exc).__name__}")
        finally:
            sleep(max(0, 0.6 - (monotonic() - started)))
        if attempt < 3:
            sleep(attempt)
    raise ValueError(f"NewTruView {day} 日线三次请求均未通过校验")


def _newtruview_weekly_breadth(sessions, weeks, previous, token):
    saved = {row["date"]: row for row in previous if row.get("source") == "NewTruView"}
    target = set(weeks[-6:]) - saved.keys()
    if not target:
        return previous
    first = sessions.index(min(target))
    last = sessions.index(max(target))
    prices = defaultdict(lambda: deque(maxlen=60))
    with requests.Session() as session:
        for day in sessions[max(0, first - 74):last + 1]:
            quotes = _newtruview_quotes(session, day, prices, token)
            if day in target:
                point = breadth_point(day, quotes)
                if point and point["eligible"] >= 4000:
                    saved[day] = {**point, "source": "NewTruView"}
                    print(f"NewTruView {day} 市场宽度 {point['pct']:.2f}%（{point['eligible']} 只）")
    return [saved[day] for day in sorted(saved)[-520:]] if saved else previous


def fetch_weekly_breadth(index, today: date, previous: list[dict]):
    sessions, weeks = _weekly_sessions(index, today)
    newtruview = os.getenv("NEWTRUVIEW_TOKEN", "").strip()
    if newtruview and os.getenv("NEWTRUVIEW_ENABLE", "") == "1":
        return _newtruview_weekly_breadth(sessions, weeks, previous, newtruview)
    tushare = os.getenv("TUSHARE_TOKEN", "").strip()
    if tushare:
        return _tushare_weekly_breadth(weeks, previous, tushare)
    return previous


def fetch_confirmations(index, today, previous, release_dates):
    credit = previous.get("credit_history") or []
    try:
        newer = fetch_credit_structure()
        if newer and (not credit or newer[-1]["date"] >= credit[-1]["date"]):
            credit = newer
    except (ValueError, OSError, requests.RequestException) as exc:
        print(f"社融存量分项获取失败：{type(exc).__name__}")
    weekly = previous.get("breadth_history") or []
    try:
        weekly = fetch_weekly_breadth(index, today, weekly)
    except (ValueError, OSError, requests.RequestException) as exc:
        print(f"市场宽度获取失败：{type(exc).__name__}")
    for row in credit:
        actual = release_dates.get(row["date"])
        if actual:
            row["available_date"] = actual
    return {
        "credit_history": credit,
        "credit": credit[-1] if credit else None,
        "breadth_history": weekly,
        "breadth": breadth_trend(weekly, index),
    }


def _fetch_card_rows(token, job):
    key, endpoint, params = job
    try:
        response = requests.get(
            f"{NEWTRUVIEW_BASE}/{endpoint}", params={"token": token, **params}, timeout=10, allow_redirects=False,
        )
        if response.status_code != 200:
            print(f"NewTruView {key}：HTTP {response.status_code}")
            return key, []
        rows = _newtruview_rows(response.json())
        return key, [row for row in rows if isinstance(row, dict)]
    except (requests.RequestException, ValueError) as exc:
        print(f"NewTruView {key} 获取失败：{type(exc).__name__}")
        return key, []


def _merge_observations(previous, incoming, limit):
    dated = {row["date"]: row for row in (*previous, *incoming)}
    return [dated[day] for day in sorted(dated)[-limit:]]


def _etf_missing_sessions(etfs, sessions, suffix):
    codes = [code for code in ETF_BASKET if code.endswith(suffix)]
    positions = {day: i for i, day in enumerate(sessions)}
    needed = set()
    for code in codes:
        dates = {row["date"] for row in etfs.get(code) or []}
        anchors = set(sessions[-2:])
        if dates:
            anchors.add(max(dates))
        for day in anchors:
            pos = positions.get(day)
            if pos is not None:
                needed.update(sessions[pos - step] for step in (0, 1, 5, 20) if pos >= step and sessions[pos - step] not in dates)
    return needed


def _exchange_etf_rows(frame, date_column, suffix, wanted_dates):
    for _, row in frame.iterrows():
        code = str(row["基金代码"]).zfill(6) + suffix
        day = str(row[date_column])[:10]
        if code not in ETF_BASKET or day not in wanted_dates:
            continue
        try:
            shares = float(row["基金份额"])
        except (TypeError, ValueError):
            continue
        if isfinite(shares) and shares > 0:
            yield code, {"date": day, "shares": round(shares)}


def _fill_etf_comparison_gaps(etfs, sessions):
    if not sessions:
        return
    import akshare as ak

    def preserve_newtruview(rows):
        for code, row in rows:
            etfs[code] = _merge_observations([row], etfs.get(code) or [], 130)

    for day in sorted(_etf_missing_sessions(etfs, sessions, ".SH")):
        try:
            frame = ak.fund_etf_scale_sse(date=day.replace("-", ""))
            preserve_newtruview(_exchange_etf_rows(frame, "统计日期", ".SH", {day}))
        except (AttributeError, KeyError, OSError, ValueError, requests.RequestException) as exc:
            print(f"上交所 ETF {day} 份额获取失败：{type(exc).__name__}")
    shenzhen = _etf_missing_sessions(etfs, sessions, ".SZ")
    if shenzhen and hasattr(ak, "fund_scale_daily_szse"):
        try:
            frame = ak.fund_scale_daily_szse(
                start_date=min(shenzhen).replace("-", ""), end_date=max(shenzhen).replace("-", ""), symbol="ETF",
            )
            preserve_newtruview(_exchange_etf_rows(frame, "日期", ".SZ", shenzhen))
        except (ImportError, KeyError, OSError, ValueError, requests.RequestException) as exc:
            print(f"深交所 ETF 份额获取失败：{type(exc).__name__}")


def fetch_funds_data(index, today, previous, credit, snapshot, macro_month, public_money):
    etfs = dict(previous.get("etf_share_history") or {})
    sessions = [row["date"] for row in index if row["date"] <= today.isoformat()]
    if not sessions:
        sessions = previous.get("etf_sessions") or []
    money = previous.get("money_history") or []
    social = previous.get("newtruview_social_history") or []
    token = os.getenv("NEWTRUVIEW_TOKEN", "").strip()
    if token and os.getenv("NEWTRUVIEW_ENABLE", "") == "1":
        end = today.strftime("%Y%m%d")
        etf_range = {"start_date": (today - timedelta(days=145)).strftime("%Y%m%d"), "end_date": end, "limit": 130}
        jobs = [(code, "etf_share_size", {**etf_range, "ts_code": code}) for code in ETF_BASKET]
        jobs.extend([
            ("money", "cn_m", {"start_date": "20241231", "end_date": end, "limit": 96}),
            ("social", "sf_month", {"start_date": f"{today.year - 4}1231", "end_date": end, "limit": 96}),
        ])
        with ThreadPoolExecutor(max_workers=4) as pool:
            replies = dict(pool.map(lambda job: _fetch_card_rows(token, job), jobs))
        for code in ETF_BASKET:
            incoming = etf_share_history(replies[code], code)
            etfs[code] = _merge_observations(etfs.get(code) or [], incoming, 130)
        money = _merge_observations(money, money_stock_history(replies["money"]), 96)
        social = _merge_observations(social, social_financing_history(replies["social"]), 96)
    if not money or money[-1]["date"] < macro_month:
        try:
            money = _merge_observations(money, money_stock_history(public_money()), 96)
        except (OSError, ValueError, requests.RequestException) as exc:
            print(f"统计局货币存量获取失败：{type(exc).__name__}")
    sessions = sorted(set(sessions))[-160:]
    _fill_etf_comparison_gaps(etfs, sessions)
    financing = social_financing_view(credit, social, snapshot)
    return {
        "etf_share_history": etfs,
        "etf_sessions": sessions,
        "etf_shares": etf_share_summary(etfs, sessions),
        "money_history": money,
        "money": money[-1] if money else None,
        "newtruview_social_history": social,
        "social_financing": financing,
    }
