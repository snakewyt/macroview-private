"""全球 vs 中国流动性计算。不访问网络。"""

import unittest
from datetime import date, timedelta

from liquidity_proxy import (
    _align_market_dates,
    _dated_series,
    apply_tightness,
    build_liquidity_proxy,
    build_tv_proxy,
    global_cb_usd,
    growth_inflation,
    net_liquidity,
    period_changes,
)


def _monthly(start_year, start_month, values):
    points = []
    year, month = start_year, start_month
    for value in values:
        points.append({"date": f"{year:04d}-{month:02d}-01", "value": value})
        month += 1
        if month == 13:
            month = 1
            year += 1
    return points


class LiquidityProxyTests(unittest.TestCase):
    def test_net_liquidity_converts_rrp_billions(self):
        rows = net_liquidity(
            [{"date": "2024-01-31", "value": 100.0}],
            [{"date": "2024-01-15", "value": 10.0}],
            [{"date": "2024-01-02", "value": 0.02}, {"date": "2024-01-30", "value": 0.02}],
        )
        self.assertEqual(rows, [{"date": "2024-01", "value": 70.0}])

    def test_aligned_zscore_and_regime(self):
        # 前 36 个月持平，之后美国存量下降、中国存量加快，窗口够算出标准分。
        flat = [100.0] * 36
        global_level = flat + [100.0 - index for index in range(1, 18)]
        china_level = flat + [100.0 + index * 2 for index in range(1, 18)]
        report = build_liquidity_proxy(
            _monthly(2018, 1, global_level),
            _monthly(2018, 1, [0.0] * len(global_level)),
            _monthly(2018, 1, [0.0] * len(global_level)),
            _monthly(2018, 1, china_level),
        )
        self.assertGreater(len(report["points"]), 0)
        last = report["points"][-1]
        self.assertLess(last["global_yoy"], 0)
        self.assertGreater(last["china_yoy"], 0)
        self.assertEqual(report["view"], "中国松、全球紧")
        self.assertIn(last["date"], report["narrative"])

    def test_china_yoy_is_not_differenced_again(self):
        global_level = [100.0] * 36 + [100.0 - index for index in range(1, 18)]
        zeros = _monthly(2018, 1, [0.0] * len(global_level))
        slowing = [20.0 - index * 0.2 for index in range(len(global_level))]
        report = build_liquidity_proxy(
            _monthly(2018, 1, global_level), zeros, zeros,
            china_yoy=_monthly(2018, 1, slowing),
        )
        self.assertGreater(report["china_yoy"], 0)
        self.assertEqual(report["china_month"], "2022-05")

    def test_period_changes_use_stock_not_yoy(self):
        levels = _monthly(2024, 1, [100, 100, 100, 110, 110, 110, 90])
        changes = period_changes(levels)
        self.assertEqual(changes["date"], "2024-07")
        self.assertEqual(changes["m3"], -18.18)
        self.assertEqual(changes["m6"], -10.0)
        self.assertIsNone(changes["m12"])
        self.assertEqual(changes["note"], "")
        turning = period_changes(_monthly(2023, 1, [100] * 12 + [130, 130, 130, 120]))
        self.assertGreater(turning["m12"], 0)
        self.assertLess(turning["m3"], 0)
        self.assertEqual(turning["note"], "近3个月已转负，同比仍为正。")

    def test_growth_inflation_four_cells(self):
        self.assertEqual(growth_inflation(51, 0.7)["label"], "扩张且通胀不高")
        self.assertEqual(growth_inflation(51, 3.1)["label"], "扩张且通胀偏高")
        self.assertEqual(growth_inflation(49.3, 3.1)["label"], "收缩且通胀偏高")
        self.assertEqual(growth_inflation(49.3, 0.7)["label"], "收缩且通胀不高")
        self.assertEqual(growth_inflation(None, 0.7)["label"], "缺数据")

    def test_global_balance_sheet_converts_to_million_usd(self):
        value = global_cb_usd(100, 159, 7, 10, 159, 7, 1.1)
        self.assertAlmostEqual(value, 311.0)

    def test_tightness_shrinks_a_tight_stock(self):
        self.assertLess(apply_tightness(100, 2), 100)
        self.assertGreater(apply_tightness(100, -2), 100)

    def test_tv_proxy_leads_two_months(self):
        count = 80
        flat = _monthly(2016, 1, [100.0] * count)
        rising = _monthly(2016, 1, [100.0 + index for index in range(count)])
        report = build_tv_proxy(
            rising, flat, flat, flat,
            _monthly(2016, 1, [150.0] * count),
            _monthly(2016, 1, [7.0 + (index % 6) * 0.01 for index in range(count)]),
            _monthly(2016, 1, [1.1] * count),
            rising,
            _monthly(2016, 1, [100.0 + (index % 5) for index in range(count)]),
            _monthly(2016, 1, [4.0 + (index % 3) * 0.1 for index in range(count)]),
            _monthly(2016, 1, [3.0 - index * 0.01 for index in range(count)]),
            _monthly(2016, 1, [2.0 + (index % 4) * 0.05 for index in range(count)]),
        )
        self.assertGreater(len(report["points"]), 0)
        last = report["points"][-1]
        self.assertEqual(last["obs"], "2022-08")
        self.assertEqual(last["date"], "2022-10")
        self.assertIn("2022-10", report["narrative"])

    def test_tv_proxy_uses_trading_days_and_weekly_closes(self):
        start = date(2018, 1, 1)
        days = [start + timedelta(days=index) for index in range(365 * 6)]
        rates = [
            {"date": day.isoformat(), "value": 2 + (index % 23) / 100}
            for index, day in enumerate(days)
            if day.weekday() < 5
        ]
        assets = _monthly(2018, 1, [100 + index for index in range(72)])
        args = (rates, assets, assets, rates, rates, rates, rates, assets, rates, rates, rates, rates)
        daily = build_tv_proxy(*args, period="day")
        weekly = build_tv_proxy(*args, period="week")

        self.assertGreater(len(daily["points"]), len(weekly["points"]))
        self.assertEqual(daily["points"][-43]["date"], rates[-1]["date"])
        self.assertEqual(weekly["points"][-9]["date"], rates[-1]["date"])
        self.assertTrue(all(date.fromisoformat(point["obs"]).weekday() == 4 for point in weekly["points"]))

    def test_monthly_stock_becomes_available_on_release_date(self):
        stock = _dated_series([
            {"date": "2024-01", "value": 100, "available_date": "2024-02-12"},
            {"date": "2024-02", "value": 110},
        ], monthly=True)
        days = [date(2024, 2, 9), date(2024, 2, 12), date(2024, 3, 29), date(2024, 4, 1)]
        self.assertEqual(_align_market_dates({"value": stock}, days), [
            {"date": "2024-02-12", "value": 100},
            {"date": "2024-03-29", "value": 100},
            {"date": "2024-04-01", "value": 110},
        ])

    def test_short_history_stays_empty(self):
        short = _monthly(2024, 1, [100.0] * 6)
        report = build_liquidity_proxy(short, short, short, short)
        self.assertEqual(report["points"], [])
        self.assertIsNone(report["signal"])
        self.assertEqual(report["view"], "缺数据")
