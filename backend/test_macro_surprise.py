import copy
import json
import unittest
from pathlib import Path

from backend.macro_surprise import compare_market_surprise


class MacroSurpriseTest(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        payload = json.loads((root / "data/macro_events.json").read_text(encoding="utf-8"))
        self.cpi = next(row for row in payload["events"] if row["id"] == "us_cpi" and row.get("actual"))
        self.cpi["status"] = "released"
        self.evidence = copy.deepcopy(self.cpi["comparison_evidence"])

    def compare(self):
        return compare_market_surprise(self.cpi, self.evidence)

    def test_below_and_decimal_difference(self):
        result = self.compare()
        self.assertEqual((result["status"], result["difference"]), ("below", -0.1))
        self.assertEqual(result["as_of"], "2026-12-04T23:59:59-05:00")
        self.assertEqual(result["release_at"], "2026-12-10T21:30:00+08:00")

    def test_above_and_in_line(self):
        self.evidence["consensus"]["value"] = 3.6
        self.assertEqual(self.compare()["status"], "above")
        self.evidence["consensus"]["value"] = 3.7
        self.assertEqual(self.compare()["status"], "inline")

    def test_same_day_date_precision_is_insufficient(self):
        self.evidence["consensus"]["as_of"] = "2026-12-10T00:00:00-05:00"
        self.assertIsNone(self.compare())

    def test_explicit_pre_release_timestamp_and_same_instant(self):
        self.evidence["consensus"].update(as_of_precision="timestamp", as_of="2026-12-10T13:29:59Z")
        self.assertEqual(self.compare()["status"], "below")
        for value in ("2026-12-10T13:30:00Z", "2026-12-10T13:31:00Z", "2026-12-10T13:29:59"):
            with self.subTest(value=value):
                self.evidence["consensus"]["as_of"] = value
                self.assertIsNone(self.compare())

    def test_rejects_incompatible_or_revised_or_unreleased_values(self):
        for block, key, value in (
            ("initial", "kind", "revision"),
            ("initial", "value", float("nan")),
            ("consensus", "unit", "bp"),
            ("consensus", "series", "us_cpi_headline_mom"),
            ("consensus", "period", "2026-10"),
            ("consensus", "kind", "single_institution"),
            ("consensus", "source_url", ""),
        ):
            with self.subTest(case=key):
                self.evidence = copy.deepcopy(self.cpi["comparison_evidence"])
                self.evidence[block][key] = value
                self.assertIsNone(self.compare())
        self.evidence = self.cpi["comparison_evidence"]
        self.cpi["status"] = "upcoming"
        self.assertIsNone(self.compare())

    def test_calendar_only_exposes_validated_results(self):
        from datetime import date
        from backend.main import build_calendar_payload
        results = build_calendar_payload(date(2026, 12, 11))
        by_id = {event["id"]: event for event in results["recent_events"]}
        self.assertEqual(by_id["us_cpi"]["surprise"]["status"], "below")
        self.assertEqual(by_id["us_fomc"]["surprise"]["status"], "inline")
        self.assertNotIn("surprise", by_id["cn_cpi"])
        self.assertNotIn("comparison_evidence", by_id["us_cpi"])
        earlier = build_calendar_payload(date(2026, 12, 8))
        self.assertFalse(any("surprise" in event or "comparison_evidence" in event for event in earlier["events"]))
