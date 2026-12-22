"""Refresh the macro calendar from the public WSCN calendar in Beijing time.

No credentials, no retrospective forecasts or invented first-release evidence.
A failed/incomplete fetch leaves the previous calendar untouched.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/macro_events.json"
TZ = ZoneInfo("Asia/Shanghai")
FEED = "https://api-one-wscn.awtmt.com/apiv1/finance/macrodatas"
PUBLIC = "https://wallstreetcn.com/calendar"
BOJ = "https://www.boj.or.jp/en/mopo/mpmdeci/"
COUNTRIES = {"中国": "CN", "美国": "US", "日本": "JP", "英国": "GB", "欧元区": "EU"}
# The first ten IDs are shared with the dashboard's fallback schedule. Match explicit
# headline measures; e.g. retail excluding autos must not replace headline retail.
RULES = {
    "CN": [
        ("cn_activity",r"规模以上工业增加值同比$|社会消费品零售总额同比$|城镇固定资产投资同比$", "中国工业、零售与投资"),
        ("cn_cpi",r"(?:中国)?[CP]PI同比$", "中国 CPI / PPI"),
        ("cn_pmi",r"(?:官方|统计局)制造业PMI$", "中国官方制造业 PMI"),
        ("cn_caixin",r"(?:财新|RatingDog|标普全球)制造业PMI$", "中国财新/民间制造业 PMI"),
        ("cn_lpr",r"(?:一年期|五年期|1年期|5年期).*?(?:LPR|贷款市场报价利率)|(?:LPR|贷款市场报价利率).*?(?:1年|5年|一年|五年)", "中国 LPR 报价"),
        ("cn_credit",r"社会融资规模增量|新增人民币贷款|M[12]货币供应同比", "中国社融 / M1 / M2"),
        ("cn_gdp",r"GDP同比", "中国 GDP"),
        ("cn_trade",r"(?:出口|进口)同比", "中国进出口"),
    ],
    "US": [
        ("us_fomc",r"(?:美联储|联邦基金).*(?:目标利率|政策利率|利率决议)|联邦基金利率上限", "美联储 FOMC 议息决议"),
        ("us_cpi",r"(?:核心)?CPI(?:同比|环比)$", "美国 CPI"),
        ("us_ppi",r"(?:核心)?PPI(?:同比|环比)$", "美国 PPI"),
        ("us_retail",r"零售销售环比$", "美国零售销售"),
        ("us_pce",r"(?:核心)?PCE物价指数(?:同比|环比)$", "美国 PCE 通胀"),
        ("us_nfp",r"非农就业(?:人口|人数).*?(?:变动|变化)|新增非农就业人数|失业率$", "美国非农就业"),
        ("us_gdp",r"GDP(?:年化季环比|同比)", "美国 GDP"),
        ("us_ism",r"ISM(?:非)?制造业(?:PMI|指数)", "美国 ISM PMI"),
        ("us_claims",r"首次申请失业救济人数|初请失业金人数", "美国初请失业金"),
    ],
    "GB": [
        ("uk_boe",r"央行政策利率$|英国央行公布利率决议|英国央行利率决议", "英国央行 BOE 议息决议"),
        ("uk_cpi",r"(?:核心)?CPI(?:同比|环比)$", "英国 CPI"),
        ("uk_gdp",r"GDP(?:同比|环比)", "英国 GDP"),
        ("uk_retail",r"零售销售(?:同比|环比)$", "英国零售销售"),
    ],
    "EU": [
        ("eu_ecb",r"欧洲央行(?:存款便利利率|主要再融资利率|边际贷款利率|公布利率决议)", "欧洲央行 ECB 议息决议"),
        ("eu_cpi",r"(?:核心)?(?:调和)?CPI(?:同比|环比)(?:初值|终值)?$", "欧元区 CPI"),
        ("eu_gdp",r"GDP(?:同比|季环比)", "欧元区 GDP"),
    ],
    "JP": [
        ("jp_boj",r"日本央行(?:公布利率决议|政策利率|利率决议)|央行政策利率$", "日本央行 BOJ 议息决议"),
        ("jp_tokyo_cpi",r"东京.*CPI(?:\([^)]*\))?(?:同比|环比)$", "日本东京 CPI"),
        ("jp_cpi",r"CPI(?:\([^)]*\))?(?:同比|环比)$", "日本 CPI"),
        ("jp_gdp",r"GDP(?:年化季环比|同比)", "日本 GDP"),
    ],
}
RATE_IDS = {"us_fomc","uk_boe","eu_ecb","jp_boj"}
DEDUPE_MONTH = {"cn_cpi","cn_activity","cn_credit","cn_pmi","cn_caixin","cn_lpr","us_nfp","us_cpi","us_pce","us_ppi","us_retail","uk_cpi"}
# Official releases recorded during the initial backfill. Later updates retain these verified results.
VERIFIED = {
 ("cn_activity","2026-12-15"): ("11月工业增加值同比 +4.6%；社会消费品零售总额同比 +0.5%；1—11月固定资产投资同比 -8.9%。",[
  ("国家统计局工业数据","https://www.stats.gov.cn/sj/zxfb/202612/t20261215_1966083.html"),("国家统计局零售数据","https://www.stats.gov.cn/sj/zxfb/202612/t20261215_1966080.html"),("国家统计局固定资产投资","https://www.stats.gov.cn/sj/zxfb/202612/t20261215_1966082.html")]),
 ("us_ppi","2026-12-15"): ("最终需求 PPI 环比 -0.1%、同比 +5.7%。",[("美国劳工统计局公告","https://www.bls.gov/news.release/archives/ppi_12152026.pdf")]),
 ("uk_cpi","2026-12-16"): ("CPI 同比 +3.6%。",[("英国国家统计局公告","https://www.ons.gov.uk/economy/inflationandpriceindices/bulletins/consumerpriceinflation/november2026")]),
 ("us_retail","2026-12-16"): ("11月零售与餐饮销售环比基本持平（0.0%），同比 +6.2%。",[("美国人口普查局公告","https://www.census.gov/retail/sales.html")]),
 ("uk_boe","2026-12-17"): ("银行利率维持 4.00%，投票 5 比 4。",[("英国央行决议","https://www.bankofengland.co.uk/monetary-policy-summary-and-minutes/2026/december-2026?t=1217")]),
 ("eu_ecb","2026-12-17"): ("三项政策利率上调25个基点；存款便利 2.75%、主要再融资 2.90%、边际贷款 3.15%，12月23日起生效。",[("欧洲央行决议","https://www.ecb.europa.eu/press/pr/date/2026/html/ecb.mp261217~97b834c192.en.html")]),
 ("jp_boj","2026-12-18"): ("政策目标约 1.50%，投票 7 比 2；新指引12月21日起生效。",[("日本央行决议","https://www.boj.or.jp/en/mopo/mpmdeci/mpr_2026/k261218a.pdf")]),
}

def clean_num(value, unit=""):
    v = str(value).strip() if value is not None else ""
    if not re.fullmatch(r"[+-]?(?:\d[\d,]*(?:\.\d+)?|\.\d+)(?:%|万|亿|[KMBT])?",v):
        return ""
    u = str(unit or "").strip()
    if u and re.fullmatch(r"[%a-zA-Z\u4e00-\u9fa5/]+",u) and not v.endswith(u):
        v+=u
    return v

def safe_url(uri):
    if isinstance(uri,str):
        parsed=urlparse(uri)
        if parsed.scheme=="https" and parsed.netloc=="wallstreetcn.com" and parsed.path.startswith("/calendar/"):
            return uri
    return PUBLIC

def parse_rows(rows, now, first, last):
    grouped=defaultdict(dict)
    for raw in rows:
        country=COUNTRIES.get(raw.get("country"))
        if country is None or raw.get("deleted_at"):
            continue
        title=str(raw.get("title") or "").strip()
        name=str(raw.get("event") or title)
        if not title or len(title)>100:
            continue
        rule=next((r for r in RULES[country] if re.search(r[1],name,re.I) or re.search(r[1],title,re.I)),None)
        if rule is None:continue
        series,_,label=rule
        try:
            dt=datetime.fromtimestamp(int(raw["public_date"]),tz=TZ)
            importance=int(raw.get("importance") or 0)
        except (ValueError,TypeError,KeyError,OverflowError):continue
        if not first<=dt.date()<=last:continue
        key=(series,dt.date().isoformat())
        actual=clean_num(raw.get("actual"),raw.get("unit")) if dt<=now else ""
        rec={"title":title,"date":dt,"region":country,"label":label,
             "impact":"高" if importance>=3 or series in RATE_IDS else "中",
             "actual":actual,"previous":clean_num(raw.get("revised") or raw.get("previous"),raw.get("unit")),
             "forecast":clean_num(raw.get("forecast"),raw.get("unit")) if dt>now else "",
             "url":safe_url(raw.get("uri"))}
        # Multiple copies from the same provider should not replace a non-empty value with an empty value.
        old=grouped[key].get(title)
        if not old or (actual and not old["actual"]):grouped[key][title]=rec
    return {k:sorted(v.values(),key=lambda x:(x["date"],x["title"])) for k,v in grouped.items()}

def snapshot_text(rows, field):
    return "；".join(f"{x['title']} {x[field]}" for x in rows if x[field])

def append_source(row,label,url):
    if all(s.get("url")!=url for s in row.setdefault("sources",[])):
        row["sources"].append({"label":label,"url":url})

def merge(old, groups, now, official_boj=None):
    doc=deepcopy(old)
    events={(r["id"],r["date"]):r for r in doc["events"]}
    # Independently verified releases are kept as editorial entries; do not overwrite.
    for key,(actual,sources) in VERIFIED.items():
        row=events.get(key)
        if row is None or row.get("actual") or date.fromisoformat(key[1])>now.date():continue
        row.update(actual=actual,date_kind="reported",conclusion=actual)
        for label,url in sources:append_source(row,label,url)
    for key, rows in sorted(groups.items()):
        series,day=key
        row=events.get(key)
        # Avoid presenting a changed provider date as a second instance of an existing
        # official release for the same reporting month. An official date wins.
        if row is None and series in DEDUPE_MONTH:
            other=[x for (s,d),x in events.items() if s==series and d[:7]==day[:7] and abs((date.fromisoformat(d)-date.fromisoformat(day)).days)<=4]
            if any(x.get("date_kind") in ("official","reported") and not x.get("calendar_provider") for x in other):
                continue
            auto=[x for x in other if x.get("calendar_provider") and not x.get("actual")]
            if len(auto)==1:
                row=auto[0]
                events.pop((series,row["date"]))
                row["date"]=day
                row.pop("forecast",None)
                events[key]=row
        if row is not None and row.get("actual") and not row.get("calendar_provider"):
            continue
        if row is None:
            first=rows[0]
            row={"id":series,"date":day,"time":first["date"].strftime("%H:%M"),"region":first["region"],
                 "category":"rate" if series in RATE_IDS else "data","title":first["label"],
                 "impact":first["impact"],"date_kind":"estimated","calendar_provider":"wallstreetcn"}
            if series=="us_fomc":row["local_date"]=first["date"].astimezone(ZoneInfo("America/New_York")).date().isoformat()
            events[key]=row
        provider_owned=row.get("calendar_provider")=="wallstreetcn"
        if provider_owned:
            row["time"]=rows[0]["date"].strftime("%H:%M")
        for x in rows:append_source(row,"华尔街见闻财经日历",x["url"])
        actual=snapshot_text(rows,"actual")
        # Do not declare an entire grouped release complete if its expected core components are missing.
        if series=="cn_activity" and not all(x in actual for x in ("工业增加值","零售","固定资产投资")):actual=""
        if series=="cn_cpi" and not all(x in actual for x in ("CPI","PPI")):actual=""
        if actual and (provider_owned or not row.get("actual")):
            row["actual"]=actual
            row["date_kind"]="reported"
            row["calendar_provider"]="wallstreetcn"
            row["conclusion"]="日历转录结果："+actual+"。首次公布口径及市场反应尚未独立核实。"
        previous=snapshot_text(rows,"previous")
        if previous and (provider_owned or not row.get("previous")):
            row["previous"]=previous+"（日历前值，可能含修订）"
        future=[x for x in rows if x["date"]>now]
        forecast=snapshot_text(future,"forecast")
        if forecast and not row.get("actual"):
            fs=row.setdefault("forecast",[])
            f=next((x for x in fs if x.get("label")=="华尔街见闻预期快照"),None)
            if f is None or f["text"]!=forecast:
                fs[:]=[x for x in fs if x.get("label")!="华尔街见闻预期快照"]
                fs.append({"label":"华尔街见闻预期快照","text":forecast,"as_of":now.isoformat(timespec="minutes"),"url":future[0]["url"]})
        if not row.get("actual") and provider_owned:
            row["conclusion"]="财经日历排期，待官方确认。" if date.fromisoformat(day)>=now.date() else "尚未取得可核实结果。"
    if official_boj:
        for key,row in list(events.items()):
            if key[0]!="jp_boj" or row.get("actual") or date.fromisoformat(key[1])>now.date():continue
            try:result=official_boj(date.fromisoformat(key[1]))
            except Exception as exc:
                print("WARNING: BOJ statement unavailable:",type(exc).__name__,file=sys.stderr);continue
            if result:
                rate,url=result
                row.update(actual=f"官方隔夜拆借利率目标约 {rate}%。",conclusion=f"官方隔夜拆借利率目标约 {rate}%。",date_kind="reported")
                row.pop("calendar_provider",None)
                append_source(row,"日本央行决议",url)
    doc["events"]=sorted(events.values(),key=lambda r:(r["date"],r.get("time") or "23:59",r["id"]))
    if doc["events"]!=old["events"]:doc["as_of"]=now.isoformat(timespec="seconds")
    return doc

def fetch_window(lo,hi):
    response=requests.get(FEED,params={"start":int(datetime.combine(lo,datetime.min.time(),TZ).timestamp()),
                                      "end":int(datetime.combine(hi,datetime.min.time(),TZ).timestamp())-1},
                          timeout=18)
    response.raise_for_status()
    items=response.json()["data"]["items"]
    if not isinstance(items,list):raise ValueError("invalid calendar payload")
    if any(not isinstance(x,dict) or "public_date" not in x or "title" not in x for x in items):
        raise ValueError("incomplete calendar payload")
    return items

def fetch_all(first,last):
    windows=[]
    curr=first
    while curr<=last:
        nxt=min(curr+timedelta(days=3),last+timedelta(days=1))
        windows.append((curr,nxt));curr=nxt
    with ThreadPoolExecutor(max_workers=4) as ex:
        parts=list(ex.map(lambda pair:fetch_window(*pair),windows))
    items=[row for part in parts for row in part]
    if not items:raise ValueError("empty calendar; retain last snapshot")
    return items

def boj_rate(text):
    # Only the explicit guideline in a dated policy statement; not a number from a press conference or footnote.
    text=" ".join(text.split())
    match=re.search(r"uncollateralized overnight call rate (?:to remain|to be|will remain|to move) at around\s+([0-9]+(?:\.[0-9]+)?)\s*(?:percent|%)",text,re.I)
    return match.group(1) if match else None

def fetch_boj(day):
    from bs4 import BeautifulSoup
    from pypdf import PdfReader
    index=BOJ+f"mpr_{day.year}/index.htm"
    page=requests.get(index,timeout=12);page.raise_for_status()
    for tr in BeautifulSoup(page.text,"html.parser").select("tr"):
        td=tr.find_all("td")
        if len(td)!=2:continue
        raw=" ".join(td[0].get_text().split()).replace(".","").replace("Sept ","Sep ")
        try:d=datetime.strptime(raw,"%b %d, %Y").date()
        except ValueError:continue
        if d!=day:continue
        for a in td[1].select("a[href]"):
            t=" ".join(a.get_text().split())
            if not t.startswith(("Statement on Monetary Policy","Change in the Guideline for Money Market Operations")):continue
            url=urljoin(index,a["href"])
            if urlparse(url).netloc!="www.boj.or.jp" or not url.endswith(".pdf"):continue
            pdf=requests.get(url,timeout=15);pdf.raise_for_status()
            report=PdfReader(BytesIO(pdf.content))
            text=report.pages[0].extract_text() or ""
            if day.strftime("%B ") + str(day.day)+f", {day.year}" not in " ".join(text.split()):continue
            rate=boj_rate(text)
            if rate:return rate,url
    return None

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--dry-run",action="store_true")
    args=ap.parse_args()
    now=datetime.now(TZ)
    old=json.loads(OUT.read_text(encoding="utf-8"))
    start,end=now.date()-timedelta(days=14),now.date()+timedelta(days=31)
    groups=parse_rows(fetch_all(start,end),now,start,end)
    if not groups:raise ValueError("no recognized releases; retain last snapshot")
    updated=merge(old,groups,now,fetch_boj)
    try:
        from .validate_macro_calendar import validate
    except ImportError:
        from validate_macro_calendar import validate
    errors=validate(updated)
    if errors:raise ValueError("invalid refreshed calendar: " + "; ".join(errors))
    changed=updated["events"]!=old["events"]
    print(f"Calendar: {len(groups)} matched dates/groups; {len(updated['events'])} total rows; changed={changed}")
    if changed and not args.dry_run:
        tmp=OUT.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(updated,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        tmp.replace(OUT)
    return 0

if __name__=="__main__":
    raise SystemExit(main())
