"""A股牛市流动性条件的规则测试。不访问网络。"""

import unittest
from datetime import date
from unittest.mock import patch

from bull_liquidity import backtest_liquidity, evaluate_bear_liquidity, evaluate_bull_liquidity
from liquidity_confirmations import breadth_point, credit_structure, financing_strength
from liquidity_funds import etf_share_history, etf_share_summary, money_stock_history, social_financing_view


def _monthly(start, values):
    year, month = start
    points = []
    for value in values:
        points.append({"date": f"{year:04d}-{month:02d}", "value": value})
        month += 1
        if month == 13:
            month = 1
            year += 1
    return points


class BullLiquidityTests(unittest.TestCase):
    def test_launch_soil_when_first_five_hold(self):
        report = evaluate_bull_liquidity({
            "m2_yoy": _monthly((2024, 1), [7.0, 7.2, 7.5, 7.8, 8.0, 8.2, 8.4, 8.6]),
            "nominal_gdp_yoy": [
                {"date": "2024-03", "value": 4.0},
                {"date": "2024-06", "value": 4.0},
                {"date": "2024-09", "value": 4.0},
            ],
            "m1_yoy": _monthly((2024, 1), [2.0, 1.8, 1.5, 1.2, 1.0, 0.9, 0.8, 0.7]),
            "lpr_1y": _monthly((2024, 1), [3.45, 3.45, 3.45, 3.45, 3.45, 3.45, 3.35, 3.25]),
            "rrr": [
                {"date": "2024-02", "value": 10.5},
                {"date": "2024-05", "value": 10.0},
                {"date": "2024-08", "value": 9.5},
            ],
            "cn_10y": _monthly((2024, 1), [2.40, 2.35, 2.30, 2.28, 2.20, 2.15, 2.12, 2.05]),
            "credit_yoy": _monthly((2024, 1), [8.5, 8.5, 8.5, 8.5, 8.5, 8.5, 8.5, 8.5]),
            "industrial_profit_yoy": _monthly((2024, 1), [-8, -7, -6, -5, -4, -4, -3, -2]),
            "margin_balance": _monthly((2024, 1), [15000, 15000, 15000, 15000, 15000, 15000, 15000, 15000]),
        })
        status = {item["id"]: item["status"] for item in report["conditions"]}
        self.assertEqual(report["stage"], "启动土壤")
        self.assertEqual([status[i] for i in (1, 2, 3, 4, 5)], ["met"] * 5)
        self.assertEqual(status[6], "unmet")
        self.assertEqual(status[7], "unmet")
        self.assertEqual(status[8], "unmet")

    def test_main_uptrend_when_credit_and_earnings_follow(self):
        report = evaluate_bull_liquidity({
            "m2_yoy": _monthly((2024, 1), [8.0, 8.2, 8.4, 8.6, 8.8, 9.0, 9.2, 9.4]),
            "nominal_gdp_yoy": [{"date": "2024-06", "value": 5.0}],
            "m1_yoy": _monthly((2024, 1), [0.2, 0.1, 0.0, 0.4, 1.0, 1.8, 2.4, 3.0]),
            "lpr_1y": _monthly((2024, 1), [3.45, 3.45, 3.35, 3.35, 3.25, 3.10, 3.10, 3.00]),
            "rrr": [
                {"date": "2024-03", "value": 10.0},
                {"date": "2024-07", "value": 9.5},
            ],
            "cn_10y": _monthly((2024, 1), [2.30, 2.25, 2.20, 2.10, 2.00, 1.90, 1.85, 1.80]),
            "credit_yoy": _monthly((2024, 1), [8.0, 8.0, 7.8, 7.9, 8.2, 8.6, 9.0, 9.4]),
            "industrial_profit_yoy": _monthly((2024, 1), [-6, -4, -2, -1, 1, 3, 4, 6]),
            "margin_balance": _monthly((2024, 1), [14000, 14100, 14200, 14300, 14500, 14800, 15200, 15600]),
        })
        self.assertEqual(report["stage"], "主升条件")
        status = {item["id"]: item["status"] for item in report["conditions"]}
        self.assertEqual(status[8], "met")
        self.assertEqual(status[6], "met")
        self.assertEqual(status[7], "met")

    def test_tight_liquidity_stays_incomplete(self):
        report = evaluate_bull_liquidity({
            "m2_yoy": _monthly((2023, 10), [7.0, 6.8, 6.6, 6.4, 6.2, 6.0, 5.8, 5.6]),
            "nominal_gdp_yoy": [
                {"date": "2023-12", "value": 8.0},
                {"date": "2024-03", "value": 8.0},
            ],
            "lpr_1y": _monthly((2023, 10), [2.80, 2.90, 3.00, 3.10, 3.20, 3.30, 3.40, 3.50]),
            "rrr": [{"date": "2023-10", "value": 10.5}, {"date": "2024-05", "value": 10.5}],
            "cn_10y": _monthly((2023, 10), [2.10, 2.20, 2.30, 2.40, 2.50, 2.60, 2.70, 2.80]),
            "credit_yoy": _monthly((2023, 10), [8.4, 8.6, 8.8, 9.0, 9.2, 9.4, 9.6, 9.8]),
        })
        self.assertEqual(report["stage"], "条件未齐")
        status = {item["id"]: item["status"] for item in report["conditions"]}
        self.assertEqual(status[1], "unmet")
        self.assertEqual(status[2], "unmet")
        self.assertEqual(status[3], "unmet")
        self.assertEqual(status[5], "unmet")


class BearLiquidityTests(unittest.TestCase):
    def test_bear_soil_when_first_five_hold(self):
        report = evaluate_bear_liquidity({
            "m2_yoy": _monthly((2023, 1), [5.0] * 16),
            "nominal_gdp_yoy": [
                {"date": "2023-03", "value": 8.0},
                {"date": "2023-12", "value": 8.0},
                {"date": "2024-03", "value": 8.0},
            ],
            "m1_yoy": _monthly((2023, 1), [i * 0.2 for i in range(16)]),
            "lpr_1y": _monthly((2023, 1), [3.0] * 16),
            "rrr": [{"date": "2023-01", "value": 10.5}],
            "cn_10y": _monthly((2023, 1), [round(2.0 + i * 0.05, 2) for i in range(16)]),
            "credit_yoy": _monthly((2023, 1), [9.0] * 12 + [8.5, 8.0, 7.5, 7.0]),
            "industrial_profit_yoy": _monthly((2023, 1), [5.0] * 16),
            "margin_balance": _monthly((2023, 1), [15000] * 16),
            "gc001": [{"date": "2024-04", "value": 1.4}],
        })
        status = {item["id"]: item["status"] for item in report["conditions"]}
        self.assertEqual(report["stage"], "退潮土壤")
        self.assertEqual([status[i] for i in (1, 2, 3, 4, 5)], ["met"] * 5)
        self.assertEqual(status[6], "unmet")
        self.assertEqual(status[7], "unmet")
        self.assertEqual(status[8], "partial")

    def test_main_downtrend_when_credit_and_earnings_fall(self):
        report = evaluate_bear_liquidity({
            "m2_yoy": _monthly((2023, 1), [6.0] * 16),
            "nominal_gdp_yoy": [{"date": "2023-03", "value": 8.0}],
            "m1_yoy": _monthly((2023, 1), [4.0, 4.2, 4.4, 4.6, 4.8, 5.0, 4.6, 4.2, 3.8, 3.4, 3.0, 2.6, 2.2, 1.8, 1.4, 1.0]),
            "lpr_1y": _monthly((2023, 1), [3.0 + i * 0.05 for i in range(16)]),
            "rrr": [{"date": "2023-01", "value": 10.5}],
            "cn_10y": _monthly((2023, 1), [2.0 + i * 0.05 for i in range(16)]),
            "credit_yoy": _monthly((2023, 1), [9.0] * 12 + [8.4, 8.0, 7.4, 6.8]),
            "industrial_profit_yoy": _monthly((2023, 1), [6, 5, 4, 3, 2, 1, 0, -1, -1, -2, -2, -3, -3, -4, -4, -5]),
            "margin_balance": _monthly((2023, 1), [16000 - i * 50 for i in range(16)]),
            "gc001": [{"date": "2024-04", "value": 6.2}],
        })
        status = {item["id"]: item["status"] for item in report["conditions"]}
        self.assertEqual(report["stage"], "主跌条件")
        self.assertEqual(status[8], "met")
        self.assertEqual(status[6], "met")
        self.assertEqual(status[7], "met")
        self.assertEqual(status[1], "met")

    def test_positive_narrowing_excess_is_only_partial(self):
        report = evaluate_bear_liquidity({
            "m2_yoy": _monthly((2024, 1), [9.0, 8.8, 8.6, 8.4, 8.2, 8.0, 7.8, 7.6]),
            "nominal_gdp_yoy": [{"date": "2024-03", "value": 6.0}],
            "lpr_1y": _monthly((2024, 1), [3.45, 3.35, 3.25, 3.10, 3.00, 3.00, 3.00, 3.00]),
            "cn_10y": _monthly((2024, 1), [2.40, 2.30, 2.20, 2.10, 2.00, 1.90, 1.80, 1.70]),
            "credit_yoy": _monthly((2024, 1), [8.0] * 8),
        })
        status = {item["id"]: item["status"] for item in report["conditions"]}
        self.assertEqual(status[1], "partial")
        self.assertEqual(status[2], "unmet")
        self.assertEqual(report["stage"], "条件未齐")

    def test_low_rate_regime_does_not_trigger_bear_tightening(self):
        report = evaluate_bear_liquidity({
            "m2_yoy": _monthly((2024, 1), [8.0] * 14),
            "nominal_gdp_yoy": [{"date": "2024-03", "value": 5.0}],
            "lpr_1y": _monthly((2024, 1), [3.0] * 14),
            "cn_10y": _monthly((2024, 1), [1.75] * 14),
            "credit_yoy": _monthly((2024, 1), [8.0] * 14),
            "gc001": [{"date": "2025-02", "value": 3.2}],
        })
        status = {item["id"]: item["status"] for item in report["conditions"]}
        self.assertEqual(status[3], "unmet")
        self.assertEqual(status[5], "unmet")
        self.assertEqual(status[7], "met")

    def test_backtest_liquidity_produces_monthly_timeline(self):
        series = {
            "m2_yoy": _monthly((2023, 1), [8.0 + i * 0.1 for i in range(16)]),
            "nominal_gdp_yoy": [{"date": "2023-03", "value": 5.0}, {"date": "2024-03", "value": 5.0}],
            "m1_yoy": _monthly((2023, 1), [1.0 + i * 0.2 for i in range(16)]),
            "lpr_1y": _monthly((2023, 1), [3.45] * 12 + [3.35, 3.25, 3.10, 3.00]),
            "cn_10y": _monthly((2023, 1), [2.6 - i * 0.05 for i in range(16)]),
            "credit_yoy": _monthly((2023, 1), [8.5] * 16),
        }
        hs300 = _monthly((2023, 1), [3800 + i * 20 for i in range(16)])
        history = backtest_liquidity(series, hs300=hs300, max_months=16)
        self.assertEqual(len(history), 16)
        self.assertEqual(history[-1]["date"], "2024-04")
        self.assertEqual(history[-1]["hs300"], 4100.0)

    def test_backtest_uses_release_date_and_falls_back_to_following_month(self):
        series = {
            "m2_yoy": _monthly((2025, 10), [7.0] * 13),
            "industrial_profit_yoy": [{"date": "2026-10", "value": 16.0, "available_date": "2026-11-27"}],
            "nominal_gdp_yoy": [{"date": "2026-09", "value": 5.0}],
        }
        captured = []

        def evaluate(rows):
            captured.append(rows)
            return {"met_count": 0, "stage": ""}

        with patch("bull_liquidity.evaluate_bull_liquidity", side_effect=evaluate):
            history = backtest_liquidity(series, max_months=3, as_of=date(2026, 12, 8))
        self.assertEqual([row["date"] for row in history], ["2026-09", "2026-10", "2026-11"])
        self.assertEqual(captured[0]["nominal_gdp_yoy"], [])
        self.assertEqual(captured[1]["nominal_gdp_yoy"][0]["value"], 5.0)
        self.assertEqual(captured[1]["industrial_profit_yoy"], [])
        self.assertEqual(captured[2]["industrial_profit_yoy"][0]["value"], 16.0)

    def test_forward_returns_begin_on_first_following_session(self):
        series = {"m2_yoy": _monthly((2025, 1), [7] * 12)}
        index = [
            {"date": "2025-12-31", "value": 90},
            {"date": "2026-01-05", "value": 100},
            {"date": "2026-01-15", "value": 120},
            {"date": "2026-01-20", "value": 108},
            {"date": "2026-01-30", "value": 110},
        ]
        history = backtest_liquidity(series, index, as_of=date(2026, 2, 2))
        last_december = next(row for row in history if row["date"] == "2025-12")
        self.assertEqual(last_december["forward"]["1"], {"return_pct": 10.0, "drawdown_pct": -10.0})


class LiquidityConfirmationTests(unittest.TestCase):
    def test_financing_uses_twenty_sessions(self):
        balances = [{"date": str(i), "value": 100 + i} for i in range(40)]
        self.assertEqual(financing_strength(balances)["change_pct"], 16.81)
        self.assertIsNone(financing_strength(balances)["prior_percentile"])

    def test_credit_subtracts_government_before_calculating_growth(self):
        output = credit_structure([
            {"month": "2025-10", "total": 100, "government": 20, "total_yoy": 5, "rmb_loans_yoy": 5},
            {"month": "2026-10", "total": 112, "government": 28, "total_yoy": 12, "rmb_loans_yoy": 3},
        ])
        self.assertEqual(output[-1]["ex_government_yoy"], 5.0)

    def test_breadth_excludes_suspensions_missing_averages_and_beijing(self):
        def row(code, close, average, volume):
            return {"ts_code": code, "trade_date": "20261204", "close_hfq": close, "ma_hfq_60": average, "vol": volume}

        output = breadth_point("2026-12-04", [
            row("600000.SH", 12, 10, 100),
            row("000001.SZ", 9, 10, 100),
            row("000002.SZ", 10, None, 100),
            row("000003.SZ", 12, 10, 0),
            row("430000.BJ", 9, 10, 100),
        ])
        self.assertEqual(output, {"date": "2026-12-04", "eligible": 2, "above": 1, "pct": 50.0})

    def test_etf_windows_use_trading_dates_and_normalize_share_units(self):
        code = "510300.SH"
        history = etf_share_history([
            {"ts_code": code, "trade_date": "20261203", "total_share": 110},
            {"ts_code": code, "trade_date": "20261207", "total_share": 121},
            {"ts_code": "510050.SH", "trade_date": "20261204", "total_share": 500},
        ], code)
        self.assertEqual(history[-1]["shares"], 1_210_000)
        sessions = ["2026-12-03", "2026-12-04", "2026-12-07"]
        summary = etf_share_summary({code: history}, sessions)[1]
        self.assertNotIn("1", summary["changes"])
        history.insert(1, {"date": "2026-12-04", "shares": 1_200_000})
        self.assertEqual(etf_share_summary({code: history}, sessions)[1]["changes"]["1"]["shares"], 10_000)

    def test_money_uses_new_m1_definition_and_converts_to_trillions(self):
        raw = {"m1": 1168959.97, "m2": 3590550.61, "m1_yoy": 4.4, "m2_yoy": 7.1}
        result = money_stock_history([{**raw, "month": "202412"}, {**raw, "month": "202610"}])
        self.assertEqual([row["date"] for row in result], ["2026-10"])
        self.assertEqual(result[0]["m2_trillion"], 359.0551)

    def test_social_financing_uses_official_total_and_keeps_flow_dates_separate(self):
        official = [{"date": "2026-10", "total_trillion": 469.16, "ex_government_yoy": 5.24}]
        card = [{"date": "2026-09", "total_trillion": 468.17, "flow_trillion": 3.5476}]
        result = social_financing_view(official, card, {})
        self.assertEqual(result["stock"]["ex_government_yoy"], 5.24)
        self.assertEqual(result["stock"]["source"], "人民银行")
        self.assertEqual(result["flow"]["date"], "2026-09")


if __name__ == "__main__":
    unittest.main()
