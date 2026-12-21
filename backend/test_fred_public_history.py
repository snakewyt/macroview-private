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

    def test_configured_key_uses_api_and_keeps_raw_observations(self):
        calls = []

        class ApiResponse(Response):
            def json(self):
                return {"observations": [
                    {"date": "2026-12-16", "value": "6749679.0"},
                    {"date": "2026-12-15", "value": "."},
                    {"date": "2026-11-01", "value": "1"},
                    {"date": "2026-12-14", "value": "Infinity"},
                    {"date": "2026-12-09", "value": "6743107"},
                ]}

        def get(url, **kwargs):
            calls.append((url, kwargs))
            return ApiResponse("")

        self.assertEqual(
            fetch_public_fred_history("WALCL", "2026-12-01", api_key=" test-key ", get=get),
            [{"date": "2026-12-09", "value": 6743107.0}, {"date": "2026-12-16", "value": 6749679.0}],
        )
        self.assertEqual(len(calls), 1)
        url, kwargs = calls[0]
        self.assertEqual(url, "https://api.stlouisfed.org/fred/series/observations")
        self.assertEqual(kwargs["params"], {
            "series_id": "WALCL", "api_key": "test-key", "file_type": "json",
            "observation_start": "2026-12-01", "units": "lin",
        })
        self.assertFalse(kwargs["allow_redirects"])

    def test_keyed_errors_or_empty_data_fall_back_without_forwarding_key(self):
        for failure in ("request", "empty", "invalid_json"):
            with self.subTest(failure=failure):
                calls = []

                class ApiResponse(Response):
                    def json(self):
                        if failure == "invalid_json":
                            raise ValueError("invalid JSON")
                        return {"observations": [{"date": "2026-12-16", "value": "."}]}

                def get(url, *, params, **kwargs):
                    calls.append((url, params))
                    if "api.stlouisfed.org" in url:
                        if failure == "request":
                            raise requests.HTTPError("mock error")
                        return ApiResponse("")
                    return Response("observation_date,WALCL\n2026-12-16,6749679\n")

                self.assertEqual(fetch_public_fred_history("WALCL", api_key="test-key", get=get), [
                    {"date": "2026-12-16", "value": 6749679.0},
                ])
                self.assertEqual(len(calls), 2)
                self.assertEqual(calls[1], ("https://fred.stlouisfed.org/graph/fredgraph.csv", {"id": "WALCL"}))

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
