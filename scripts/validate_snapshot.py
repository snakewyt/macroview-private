"""Validate the public snapshot before it is committed or deployed."""

from __future__ import annotations

import json
import os
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAPSHOT_PATH = os.path.join(ROOT, "data", "public_snapshot.json")


def validate_snapshot() -> list[str]:
    errors = []
    try:
        with open(SNAPSHOT_PATH, encoding="utf-8") as handle:
            snapshot = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        return [f"无法读取快照: {exc}"]

    for key in ("updated_at", "china_core", "global_macro", "fx_liquidity", "assets", "risk_monitor"):
        if key not in snapshot:
            errors.append(f"缺少顶层字段: {key}")
    try:
        datetime.fromisoformat(snapshot.get("updated_at", ""))
    except (TypeError, ValueError):
        errors.append("updated_at 不是有效 ISO 时间")

    margin = (snapshot.get("china_core") or {}).get("cn_margin_balance")
    if margin is not None:
        for key in ("date", "value", "financing_balance", "securities_lending_balance", "source"):
            if margin.get(key) is None:
                errors.append(f"两融余额缺少字段: {key}")
        if margin.get("value", 0) < 0:
            errors.append("两融余额不能为负数")
        if margin.get("history") and any(
            row.get("value") is None or not row.get("date") for row in margin["history"]
        ):
            errors.append("两融历史记录必须包含 date 和 value")

    if errors:
        return errors
    print(f"快照有效；更新于 {snapshot['updated_at']}；两融余额日期: {(margin or {}).get('date', '暂无')}")
    return []


if __name__ == "__main__":
    problems = validate_snapshot()
    if problems:
        for problem in problems:
            print(f"ERROR: {problem}")
        raise SystemExit(1)
