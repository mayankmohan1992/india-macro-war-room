"""raw/key_rates.json must be derived from the payload the daily fetch already downloads.

Measured 2026-11-28: the daily refresh had been failing for two days on `usdinr_cross_feed` - the
weekly WSS row said 92.97 for 20 Nov while the key-rates snapshot still said 95.07 for 15 Oct. The
snapshot was a hand-saved copy of `dbie_getPublicationDataImpala` that nothing ever refreshed, even
though fetch_series.py re-downloaded that same response every morning. The dashboard shipped a
six-week-old USD/INR as the current rate off the back of it.

These tests pin the two properties that make the fix safe: a good payload produces the snapshot, and
a payload that has lost the rows the dashboard reads leaves the previous file alone instead of
replacing it with something emptier.

Runs on the standard library alone:  python -m unittest discover -s tests -v
"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import fetch_series                                                # noqa: E402

NBSP = "\xa0"                     # the portal writes "Policy\xa0Repo\xa0Rate"


def row(name, rate, ms):
    return {"currencyDesc": None, "rate": rate, "name": name, "timeMonth": None, "timeDate": ms}


def payload(rows):
    return {"header": {"status": "success"}, "body": {"result": rows}}


GOOD = [
    row(f"Policy{NBSP}Repo{NBSP}Rate", 5.5, 1791311400000),
    row("Cash" + NBSP + "Reserve" + NBSP + "Ratio", 3, 1764354600000),
    row("Statutory" + NBSP + "Liquidity" + NBSP + "Ratio", 18, 1586543400000),
    row("CPI" + NBSP + "Inflation", 6.09, 1790706600000),
    row("Exchange" + NBSP + "Rate", 92.9139, 1795761000000),
]


class KeyRatesSnapshot(unittest.TestCase):
    def test_a_complete_payload_becomes_the_snapshot(self):
        snap = fetch_series._key_rates_snapshot(payload(GOOD))
        assert snap is not None, "a complete payload must produce a snapshot"
        # the shape every consumer reads: build_dashboard -> ["body"]["result"],
        # verify_provenance -> _key_rates() keyed by the de-NBSP'd name
        names = [r["name"].replace(NBSP, " ").strip() for r in snap["body"]["result"]]
        self.assertIn("Exchange Rate", names)
        self.assertEqual(snap["header"], {"status": "success"})

    def test_a_payload_without_the_exchange_rate_is_refused(self):
        rows = [r for r in GOOD if "Exchange" not in r["name"]]
        self.assertIsNone(fetch_series._key_rates_snapshot(payload(rows)),
                          "a payload that lost the FX row must not overwrite the previous snapshot")

    def test_an_exchange_rate_without_a_date_or_value_is_refused(self):
        rows = [dict(r) for r in GOOD]
        rows[-1]["timeDate"] = None
        self.assertIsNone(fetch_series._key_rates_snapshot(payload(rows)))
        rows[-1]["timeDate"] = 1795761000000
        rows[-1]["rate"] = None
        self.assertIsNone(fetch_series._key_rates_snapshot(payload(rows)))

    def test_nothing_at_all_is_refused(self):
        self.assertIsNone(fetch_series._key_rates_snapshot(None))
        self.assertIsNone(fetch_series._key_rates_snapshot({}))
        self.assertIsNone(fetch_series._key_rates_snapshot({"body": {}}))


if __name__ == "__main__":
    unittest.main()
