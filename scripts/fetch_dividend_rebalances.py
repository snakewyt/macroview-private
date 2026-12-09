"""Build a dividend-index rebalance snapshot from public index provider files."""

import argparse
import io
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests


CSI = "https://www.csindex.com.cn"
API = f"{CSI}/csindex-home"
FILES = "https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/file/autofile/cons"
OUTPUT = Path(__file__).resolve().parents[1] / "frontend/src/data/dividendRebalances.json"
FEATURED_NAMES = {
    "000922": "中证红利",
    "000015": "上证红利",
    "H30269": "中证红利低波动",
    "930955": "中证红利低波动100",
    "000825": "中证央企红利",
    "931468": "中证红利质量",
    "932315": "中证全指红利质量",
    "930914": "中证港股通高股息投资",
}

WEIGHT_CAP = "单只样本权重取三者中的最低值：10%、该股票总市值占比的 8 倍、近 3 个月日均成交额占比的 4 倍。"
DECEMBER_RULES = {
    "000015": ("20261120154314-上证红利指数编制方案.pdf", WEIGHT_CAP),
    "H30269": ("20261120155035-中证红利低波动指数编制方案.pdf", "选样时要求过去三年平均股利支付率大于 0 且小于 100%。" + WEIGHT_CAP),
}
CSI_METHODS = "https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/indices/detail/files/zh_CN"
CSI_CROSS_NOTICE = "https://oss-ch.csindex.com.cn/notice/20261127113011-修订指数清单.xlsx"
CSI_HK_UNIVERSE = "香港候选样本从中证香港 300 中筛选，并须满足中证港股通综合指数的样本条件。"
DECEMBER_CROSS_RULES = {
    "930836": (CSI_HK_UNIVERSE, "930836_Index_Methodology_cn.pdf"),
    "930907": (CSI_HK_UNIVERSE, "930907_Index_Methodology_cn.pdf"),
    "930917": ("列入本轮编制方案修订清单。官方指数单张将香港样本限定在符合港股通条件的证券。", "930917factsheet.pdf"),
    "930992": (CSI_HK_UNIVERSE, "930992_Index_Methodology_cn.pdf"),
}
DECEMBER_CNI = "https://www.cnindex.com.cn/zh_information/data_resource/tymd/202611/"
DECEMBER_HSI = "https://www.hsi.com.hk/content/dam/wpb/hsil/zh_cn/notices/content/"
DECEMBER_OTHER_RULES = {
    "987016": (
        "2026-11-13",
        "新增上市满一年以上的入选门槛。A+H 股以任一市场首次上市日计算。流动性同时看过去一年日均成交额和过去 12 个月平均月换手率。仅因上市时间不达标的原样本本次保留。",
        "https://www.cnindex.com.cn/zh_information/notices_news/2026/202611/P020261113636255586008.pdf?act_menu=2",
    ),
    "HSSSCHD": (
        "2026-10-16",
        "修订成交活跃度要求，在截至 2026 年 9 月 30 日的指数检讨中采用，股息数据截止 10 月 31 日。对应成份股变动于 12 月 14 日生效。",
        "https://www.hsi.com.hk/content/dam/wpb/hsil/en_hk/notices/content/20261016T163000.pdf",
    ),
}


def download(url, **params):
    for attempt in range(3):
        try:
            response = requests.get(url, params=params, timeout=(5, 10))
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            if attempt == 2 or (exc.response is not None and 400 <= exc.response.status_code < 500):
                raise
            time.sleep(attempt + 1)


def get_csi(path, **params):
    response = download(f"{API}/{path}", **params)
    result = response.json() if response is not None else {}
    if result.get("success") is not True:
        raise ValueError(f"中证接口返回异常：{path} {params}")
    return result


def dividend_catalog():
    indices = {}
    for term in ("红利", "高股息", "高息", "股息"):
        result = get_csi("index-list/search-result-about-index", lang="cn", pageNum=1, pageSize=200, searchInput=term)
        pages = [result]
        for page in range(2, int(result["size"]) + 1):
            pages.append(get_csi("index-list/search-result-about-index", lang="cn", pageNum=page, pageSize=200, searchInput=term))
        for result_page in pages:
            for item in result_page["data"] or []:
                if item.get("assetsClassify") == "股票":
                    indices[item["indexCode"]] = item
    return indices


def sample_table(response, index_code):
    frame = pd.read_excel(io.BytesIO(response.content), dtype=str, keep_default_na=False)
    columns = {"".join(str(column).split()).replace("份券", "分券"): column for column in frame.columns}
    date_column = columns.get("生效日期EffectiveDate") or columns.get("日期Date")
    values = frame[[date_column, columns["指数代码IndexCode"], columns["成分券代码ConstituentCode"],
                    columns["成分券名称ConstituentName"], columns["交易所Exchange"]]]
    dates = set()
    members = {}
    for raw_date, raw_index, code, name, exchange in values.itertuples(index=False, name=None):
        if not code or not name or not exchange or raw_index.zfill(6) != index_code:
            raise ValueError(f"样本表行不完整：{index_code}")
        dates.add(date.fromisoformat(raw_date.replace("-", "")[:8]))
        if code.isdecimal():
            code = code.zfill(6) if exchange in {"上海证券交易所", "深圳证券交易所", "北京证券交易所"} else code
        key = (exchange, code)
        if key in members:
            raise ValueError(f"重复样本：{index_code} {code}")
        members[key] = {"code": code, "name": name}
    if len(dates) != 1 or not members:
        raise ValueError(f"样本表日期不唯一或为空：{index_code}")
    return dates.pop(), members


def load_index(item, effective_on, announced_on):
    code = item["indexCode"]
    files = get_csi("indexInfo/index-nicons", fileLang=1, indexCode=code)["data"] or {}
    upcoming = files.get("拟生效文件") or []
    if not upcoming:
        return None
    next_url = upcoming[0]["filePath"]
    next_file = download(next_url)
    if next_file is None:
        return None
    next_date, proposed = sample_table(next_file, code)
    if next_date != effective_on:
        return None
    current_url = f"{FILES}/{code}cons.xls"
    current_file = download(current_url)
    if current_file is None:
        raise ValueError(f"缺少调仓前样本：{code}")
    base_date, current = sample_table(current_file, code)
    if not announced_on <= base_date < next_date:
        raise ValueError(f"调仓前样本日期不合适：{code} {base_date}")
    added = [proposed[key] for key in sorted(proposed.keys() - current.keys())]
    removed = [current[key] for key in sorted(current.keys() - proposed.keys())]
    name = FEATURED_NAMES.get(code, item["indexName"])
    record = {
        "code": code,
        "name": name,
        "aliases": [item["indexName"]] if item["indexName"] != name else [],
        "market": item["region"],
        "effectiveOn": next_date.isoformat(),
        "members": {
            "announcedOn": announced_on.isoformat(),
            "baseOn": base_date.isoformat(),
            "status": "中证拟生效样本",
            "added": added,
            "removed": removed,
        },
        "sources": [
            {"label": "中证指数详情", "url": f"{CSI}/#/indices/family/detail?indexCode={code}"},
            {"label": "拟生效样本表", "url": next_url},
            {"label": "现行样本表（随官网更新）", "url": current_url},
        ],
    }
    return record


def is_dividend(name):
    return any(word in name for word in ("红利", "股息", "高息", "红低波"))


def official_changes(frame, *, effective_on, announced_on, source, url, exchange_codes=False):
    records = []
    for (index_code, index_name, market), rows in frame.groupby(["index_code", "index_name", "market"], sort=False):
        added, removed = [], []
        seen = set()
        for row in rows.itertuples(index=False):
            code = row.stock_code
            if exchange_codes:
                code = code.zfill(4) + ".HK" if row.exchange == "香港联交所" else code.zfill(6)
            name = "".join(row.stock_name.split())
            if not code or not name or code in seen or row.action not in {"+", "-"}:
                raise ValueError(f"无效的调样记录：{index_code} {code}")
            seen.add(code)
            (added if row.action == "+" else removed).append({"code": code, "name": name})
        records.append({
            "code": index_code,
            "name": index_name,
            "market": market,
            "effectiveOn": effective_on,
            "members": {"announcedOn": announced_on, "status": source, "added": added, "removed": removed},
            "sources": [{"label": source, "url": url}],
        })
    return records


def december_provider_updates():
    records = []
    for provider, file in (("国证", "P020261127670273216366.xlsx"), ("深证", "P020261127670143284907.xlsx")):
        url = DECEMBER_CNI + file
        frame = pd.read_excel(io.BytesIO(download(url).content), sheet_name=f"{provider}系列指数调整名单", dtype=str, keep_default_na=False)
        frame = frame.loc[frame["指数简称"].map(is_dividend), ["指数代码", "指数简称", "证券代码", "证券简称", "调整类型"]].copy()
        frame.columns = ["index_code", "index_name", "stock_code", "stock_name", "action"]
        frame["market"] = frame["index_name"].map(lambda name: "香港" if "港股" in name else "境内")
        records.extend(official_changes(frame, effective_on="2026-12-14", announced_on="2026-11-27", source=f"{provider}官方调整名单", url=url))
    for file, effective in (("20261120T174510.xlsx", "2026-12-07"), ("20261120T184510.xlsx", "2026-12-14")):
        url = DECEMBER_HSI + file
        frame = pd.read_excel(io.BytesIO(download(url).content), sheet_name="检讨结果", header=3, dtype=str, keep_default_na=False)
        frame = frame.loc[frame["指数名称"].map(is_dividend), ["指数代码", "指数名称", "股票代码", "公司", "加入/剔除", "交易所", "指数类别"]].copy()
        frame.columns = ["index_code", "index_name", "stock_code", "stock_name", "action", "exchange", "market"]
        frame["action"] = frame["action"].map({"加入": "+", "剔除": "-"})
        frame["market"] = frame["market"].map(lambda name: "沪深港" if "跨市场" in name else "香港")
        records.extend(official_changes(frame, effective_on=effective, announced_on="2026-11-20", source="恒生指数检讨结果", url=url, exchange_codes=True))
    for record in records:
        if record["code"] in DECEMBER_OTHER_RULES:
            announced_on, summary, url = DECEMBER_OTHER_RULES[record["code"]]
            record["effectiveOn"] = "2026-12-14"
            record["rule"] = {"announcedOn": announced_on, "summary": summary}
            record["sources"].append({"label": "官方规则修订公告", "url": url})
    return records


def apply_december_rules(indices):
    for index in indices:
        code = index["code"]
        if code in FEATURED_NAMES:
            index["name"] = FEATURED_NAMES[code]
        if code in DECEMBER_RULES:
            file, summary = DECEMBER_RULES[code]
            announced_on = "2026-11-20"
            sources = [{"label": "中证新版编制方案", "url": f"https://oss-ch.csindex.com.cn/notice/{file}"}]
        elif code in DECEMBER_CROSS_RULES:
            summary, file = DECEMBER_CROSS_RULES[code]
            announced_on = "2026-11-26"
            sources = [
                {"label": "中证规则修订清单", "url": CSI_CROSS_NOTICE},
                {"label": "中证指数单张" if code == "930917" else "中证新版编制方案", "url": f"{CSI_METHODS}/{file}"},
            ]
        else:
            continue
        index["rule"] = {"announcedOn": announced_on, "summary": summary}
        new_urls = {source["url"] for source in sources}
        index["sources"] = [source for source in index["sources"] if source["url"] not in new_urls] + sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--effective-on", type=date.fromisoformat, required=True)
    parser.add_argument("--announced-on", type=date.fromisoformat, required=True)
    parser.add_argument("--supplement", action="store_true", help="保留同一期已核对的中证样本，仅补充官方附件")
    args = parser.parse_args()
    checked_on = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    if not args.announced_on <= checked_on < args.effective_on:
        parser.error("请在公告后、调仓生效前核对样本，避免使用调仓后的现行名单。")
    batch = f"{args.effective_on.year} 年 {args.effective_on.month} 月定期调仓"

    def get_record(item):
        try:
            return load_index(item, args.effective_on, args.announced_on)
        except (requests.RequestException, ValueError, KeyError) as exc:
            return (item, str(exc))

    saved = json.loads(OUTPUT.read_text(encoding="utf-8")) if OUTPUT.exists() else {}
    same_batch = saved.get("batch") == batch
    confirmed = {
        index["code"]: index for index in saved.get("indices", [])
        if same_batch and index.get("members", {}).get("status") == "中证拟生效样本"
        and index["effectiveOn"] == args.effective_on.isoformat()
    }
    if args.supplement:
        if not same_batch:
            parser.error("补充的附件必须对应已有快照的调仓批次。")
        unavailable = saved.get("unavailable", 0)
        unavailable_indices = saved.get("unavailableIndices", [])
    else:
        catalog = dividend_catalog()
        print(f"目录候选 {len(catalog)} 条", flush=True)
        pending = [item for code, item in catalog.items() if code not in confirmed]
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(get_record, pending))
        confirmed.update({result["code"]: result for result in results if isinstance(result, dict)})
        failures = [result for result in results if isinstance(result, tuple)]
        for item, problem in failures:
            print(f"待核对 {item['indexCode']}：{problem}")
        unavailable_indices = [
            {"code": item["indexCode"], "name": item["indexName"], "market": item["region"],
             "url": f"{CSI}/#/indices/family/detail?indexCode={item['indexCode']}"}
            for item, _ in failures
        ]
        unavailable = len(failures)
    indices = list(confirmed.values())
    if not indices:
        raise SystemExit("未找到可核对的样本，保留原快照。")
    scope = "中证部分按现行和拟生效名单比对。"
    if args.effective_on == date(2026, 12, 14):
        apply_december_rules(indices)
        indices.extend(december_provider_updates())
        scope += " 国证、深证和恒生部分依据本轮官方调样表。"
    if unavailable:
        scope += f" 另有 {unavailable} 条中证目录记录暂未能核对。"
    featured = {code: position for position, code in enumerate(FEATURED_NAMES)}
    indices.sort(key=lambda item: (featured.get(item["code"], len(featured)), item["market"], item["code"]))
    report = {
        "batch": batch,
        "checkedOn": checked_on.isoformat(),
        "scope": scope,
        "unavailable": unavailable,
        "unavailableIndices": unavailable_indices,
        "indices": indices,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT.with_suffix(".tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(OUTPUT)
    print(f"已核对 {len(indices)} 条指数，输出 {OUTPUT.relative_to(Path.cwd())}")


if __name__ == "__main__":
    main()
