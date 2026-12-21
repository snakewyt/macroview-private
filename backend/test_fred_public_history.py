import unittest

import requests

from backend.fred_public_history import fetch_public_fred_history, parse_fred_csv, parse_fred_table

_TABLE = """<table><tr><th scope="row">Series ID</th><td>WALCL</td></tr></table>
<table id="data-table-observations"><tbody>
<tr><th scope="row">2026-12-02</th><td>6,737,773</td></tr>
<tr><th scope="row">2026-12-03</th><td>.</td></tr>
</tbody></table>
<div id="extra-rows">#2026-12-09| 6743107
#2026-12-16| 6749679.0
#2026-12-17| NaN
</div><p>#2026-12-18| 999</p>"""


class Response:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        pass


class FredPublicHistoryTests(unittest.TestCase):
    def test_csv_normalizes_headers_missing_values_and_units(self):
        x = parse_fred_csv("observation_date,WALCL\n2026-12-16,6749679\n2026-12-09,.\n", "WALCL", "2026-12-01")
        self.assertEqual(x, [{"date": "2026-12-16", "value": 6749679.0}])
        self.assertEqual(parse_fred_csv("observation_date,DTWEXBGS\n2026-12-16,123\n", "WALCL", "2012-01-01"), [])

    def test_table_includes_both_blocks_sorts_and_filters(self):
        self.assertEqual(parse_fred_table(_TABLE, "WALCL", "2026-12-05"), [
            {"date": "2026-12-09", "value": 6743107.0},
            {"date": "2026-12-16", "value": 6749679.0},
        ])
        self.assertEqual(parse_fred_table(_TABLE, "RRPONTSYD", "2012-01-01"), [])

    def test_timeout_falls_back_and_wrong_series_returns_no_data(self):
        visited = []
        def get(url, **_):
            visited.append(url)
            if "fredgraph" in url:
                raise requests.Timeout()
            return Response(_TABLE)
        self.assertEqual(len(fetch_public_fred_history("WALCL", get=get)), 3)
        self.assertEqual(len(visited), 2)
        self.assertEqual(fetch_public_fred_history("DTWEXBGS", get=get), [])
