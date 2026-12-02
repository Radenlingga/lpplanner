"""Tests for lpplanner.client parsing, using sanitized fixtures only.

No network access and no API key are involved in these tests.
"""

import json
import os
import unittest

from lpplanner import client

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def load(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        return json.load(fh)


class TestParsePool(unittest.TestCase):
    def test_full_fixture(self):
        pool = client.parse_pool(load("pool.json"))
        self.assertEqual(pool["address"], "FakePool1111111111111111111111111111111111")
        self.assertEqual(pool["dex_id"], "raydium")
        self.assertEqual(pool["base_symbol"], "SOL")
        self.assertEqual(pool["quote_symbol"], "USDC")
        self.assertAlmostEqual(pool["base_price_usd"], 200.50)
        self.assertAlmostEqual(pool["reserve_usd"], 5_000_000.0)
        self.assertAlmostEqual(pool["volume_usd"]["h24"], 1_000_000.0)
        self.assertAlmostEqual(pool["price_change_pct"]["h24"], 2.5)
        self.assertEqual(pool["txns_h24"]["buys"], 4000)
        self.assertAlmostEqual(pool["pool_fee_percentage"], 0.25)

    def test_missing_fee_tier_is_none_not_zero(self):
        # The honest-reporting contract: when the API does not expose a
        # fee tier, parse_pool must return None so the report can say so.
        pool = client.parse_pool(load("pool_no_fee.json"))
        self.assertIsNone(pool["pool_fee_percentage"])
        self.assertEqual(pool["dex_id"], "orca")

    def test_pool_list(self):
        payload = {"data": [load("pool.json")["data"]], "included": load("pool.json")["included"]}
        pools = client.parse_pool_list(payload)
        self.assertEqual(len(pools), 1)
        self.assertEqual(pools[0]["base_symbol"], "SOL")


class TestParseOhlcv(unittest.TestCase):
    def test_sorted_oldest_first_and_typed(self):
        candles = client.parse_ohlcv(load("ohlcv.json"))
        self.assertEqual(len(candles), 3)
        self.assertEqual([c["ts"] for c in candles], [1735660800, 1735675200, 1735689600])
        self.assertAlmostEqual(candles[0]["close"], 199.0)
        self.assertAlmostEqual(candles[-1]["close"], 202.0)
        self.assertIsInstance(candles[0]["volume"], float)


if __name__ == "__main__":
    unittest.main()
