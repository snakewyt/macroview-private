"""True when refreshing the tracked snapshots produced new substantive data."""
import json
from pathlib import Path
import subprocess


FILES = {
    "data/public_snapshot.json": {"updated_at"},
    "data/bull_liquidity.json": {"updated_at"},
    "data/meta.json": {"updated_at", "data_date"},
    "frontend/src/data/fedPolicyHistory.json": {"policy_through"},
    "data/macro_events.json": {"as_of"},
}


def comparable(doc, ignored):
    return {k: v for k, v in doc.items() if k not in ignored}


def main():
    for name, ignored in FILES.items():
        before = json.loads(subprocess.check_output(["git", "show", "HEAD:" + name]))
        after = json.loads(Path(name).read_text(encoding="utf-8"))
        if comparable(before, ignored) != comparable(after, ignored):
            print("Updated data:", name)
            return 0
    print("No data change; not committing a new refresh timestamp.")
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
