"""Validate the public macro calendar before publishing."""
from datetime import datetime,date,time
import json
from pathlib import Path

def validate(doc):
    errors=[]
    try:
        moment=datetime.fromisoformat(doc["as_of"])
        if moment.tzinfo is None:raise ValueError
    except (KeyError,TypeError,ValueError):return ["invalid as_of"]
    events=doc.get("events")
    if not isinstance(events,list) or not events:return ["empty or invalid event list"]
    seen=set()
    for e in events:
        try:
            key=(e["id"],e["date"])
            day=date.fromisoformat(e["date"])
            assert key not in seen and isinstance(e.get("title"),str) and e["title"]
            assert e["region"] in {"CN","US","JP","EU","GB"} and e["category"] in {"data","rate","policy"}
            assert e["date_kind"] in {"official","estimated","reported"}
            assert not e.get("actual") or day<=moment.date()
            if e.get("time"): time.fromisoformat(e["time"])
            if e.get("actual") and e.get("calendar_provider"):assert not e.get("comparison_evidence")
            assert isinstance(e.get("sources"),list) and all(s["url"].startswith("https://") and s["label"] for s in e["sources"])
            seen.add(key)
        except (AssertionError,ValueError,TypeError,KeyError,AttributeError):
            errors.append(f"invalid row: {e.get('id')} {e.get('date')}")
    return errors

if __name__=="__main__":
    path=Path(__file__).resolve().parents[1]/"data/macro_events.json"
    doc=json.loads(path.read_text(encoding="utf-8"));errors=validate(doc)
    if errors:
        print("\n".join(errors));raise SystemExit(1)
    print(f"Calendar valid: {len(doc['events'])} events; as_of={doc['as_of']}")
