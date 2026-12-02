"""Tests for report assembly: fee-tier honesty, the dual-window
analysis, the break-even holding estimate, and attribution.

Hand-computed expectations used below (40-digit decimal arithmetic,
independent of the module code):

- Short window closes [100, 110, 99] on 1h candles: log returns
  ln(1.1) and ln(0.9), sample stdev 0.14189561 per candle, annualized
  x sqrt(8760) = 13.28070136. Range: low 97, high 112, change -1.00%.
- Break-even at -25% on the fixture pool (0.25% API fee, $1M volume,
  $5M reserve) with a $10,000 position: shortfall $89.745962, fees
  $5.00/day, so 17.949192 days of fees offset the gap.
"""

import json
import os
import unittest

from lpplanner import client
from lpplanner.report import build_report, render_html, render_text

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
CANDLES = [
    {"ts": 1735660800, "open": 200.5, "high": 202.0, "low": 196.0, "close": 199.0, "volume": 61000.0},
    {"ts": 1735675200, "open": 199.0, "high": 203.0, "low": 197.5, "close": 201.0, "volume": 48000.0},
    {"ts": 1735689600, "open": 201.0, "high": 205.0, "low": 198.0, "close": 202.0, "volume": 55000.0},
]
# Hourly candles with closes [100, 110, 99] - the hand-checked series.
SHORT_CANDLES = [
    {"ts": 1735754400, "open": 98.0, "high": 101.0, "low": 97.0, "close": 100.0, "volume": 1000.0},
    {"ts": 1735758000, "open": 100.0, "high": 112.0, "low": 100.0, "close": 110.0, "volume": 2000.0},
    {"ts": 1735761600, "open": 110.0, "high": 111.0, "low": 98.0, "close": 99.0, "volume": 3000.0},
]


def load_pool(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        return client.parse_pool(json.load(fh))


class TestFeeHonesty(unittest.TestCase):
    def test_api_fee_used_and_labeled(self):
        r = build_report(load_pool("pool.json"), CANDLES, candle_hours=4, position_usd=10_000.0)
        self.assertAlmostEqual(r["fee_pct"], 0.25)
        self.assertIn("pool_fee_percentage", r["fee_source"])
        # Fixture numbers equal the hand-checked fee case in test_metrics.
        self.assertAlmostEqual(r["fees"]["position_daily_fees_usd"], 5.0, places=9)
        self.assertAlmostEqual(r["fees"]["apr_pct"], 18.25, places=9)

    def test_missing_fee_reported_not_invented(self):
        r = build_report(load_pool("pool_no_fee.json"), CANDLES, candle_hours=4, position_usd=1000.0)
        self.assertIsNone(r["fee_pct"])
        self.assertIsNone(r["fees"])
        text = render_text(r)
        self.assertIn("NOT EXPOSED", text)

    def test_user_override_wins_and_is_labeled(self):
        r = build_report(
            load_pool("pool_no_fee.json"),
            CANDLES,
            candle_hours=4,
            position_usd=1000.0,
            fee_tier_pct_override=0.04,
        )
        self.assertAlmostEqual(r["fee_pct"], 0.04)
        self.assertIn("user-supplied", r["fee_source"])
        self.assertIsNotNone(r["fees"])


class TestWindows(unittest.TestCase):
    def build(self, **kw):
        return build_report(
            load_pool("pool.json"), CANDLES, candle_hours=4, position_usd=1000.0, **kw
        )

    def test_two_windows_with_hand_computed_short_stats(self):
        r = self.build(short_candles=SHORT_CANDLES, short_candle_hours=1, short_hours=48)
        self.assertEqual(len(r["windows"]), 2)
        main, short = r["windows"]
        self.assertEqual(main["candle_hours"], 4)
        self.assertEqual(short["candle_hours"], 1)
        self.assertEqual(short["span_hours"], 3)
        self.assertAlmostEqual(short["volatility"]["per_candle"], 0.14189561, places=6)
        self.assertAlmostEqual(short["volatility"]["annualized"], 13.28070136, places=5)
        self.assertEqual(short["range"]["min_low"], 97.0)
        self.assertEqual(short["range"]["max_high"], 112.0)
        self.assertAlmostEqual(short["range"]["change_pct"], -1.0, places=9)
        # The legacy top-level keys still describe the main window.
        self.assertEqual(r["volatility"], main["volatility"])
        self.assertEqual(r["range"], main["range"])

    def test_single_window_by_default(self):
        r = self.build()
        self.assertEqual(len(r["windows"]), 1)
        self.assertNotIn("WINDOW COMPARISON", render_text(r))

    def test_comparison_rendered_in_text_and_html(self):
        r = self.build(short_candles=SHORT_CANDLES, short_candle_hours=1, short_hours=48)
        text = render_text(r)
        self.assertIn("WINDOW COMPARISON", text)
        self.assertIn("Short window (last 48h, 1h candles)", text)
        self.assertIn("1328.1%", text)  # short-window annualized vol, formatted
        page = render_html(r)
        self.assertIn("Window comparison", page)
        self.assertIn("Short window (last 48h, 1h candles)", page)
        self.assertIn("card risks", page)  # risk section stays visually distinct


class TestBreakeven(unittest.TestCase):
    def test_breakeven_with_api_fee(self):
        r = build_report(load_pool("pool.json"), CANDLES, candle_hours=4, position_usd=10_000.0)
        be = r["breakeven"]
        self.assertIsNotNone(be)
        self.assertEqual(be["move_pct"], -25)
        self.assertAlmostEqual(be["shortfall_usd"], 89.745962, places=4)
        self.assertAlmostEqual(be["position_daily_fees_usd"], 5.0, places=9)
        self.assertAlmostEqual(be["days"], 17.949192, places=4)
        text = render_text(r)
        self.assertIn("Break-even holding estimate", text)
        self.assertIn("about 17.9 days of fees", text)
        self.assertIn("stay constant", text)  # the assumption, in plain words
        self.assertIn("Break-even holding estimate", render_html(r))

    def test_breakeven_needs_fee_tier_when_fee_missing(self):
        r = build_report(
            load_pool("pool_no_fee.json"), CANDLES, candle_hours=4, position_usd=1000.0
        )
        self.assertIsNone(r["breakeven"])
        text = render_text(r)
        self.assertIn("needs", text)
        self.assertIn("a fee tier", text)
        self.assertIn("needs a fee tier", render_html(r))

    def test_breakeven_with_user_supplied_tier(self):
        r = build_report(
            load_pool("pool_no_fee.json"),
            CANDLES,
            candle_hours=4,
            position_usd=1000.0,
            fee_tier_pct_override=0.25,
        )
        self.assertIsNotNone(r["breakeven"])
        # This fixture pool: $20,000 daily volume, $250,000 reserve.
        # Pool fees $50/day, position share 0.4%, so $0.20/day against
        # the $8.974596 shortfall at -25% -> 44.872981 days.
        self.assertAlmostEqual(r["breakeven"]["position_daily_fees_usd"], 0.20, places=9)
        self.assertAlmostEqual(r["breakeven"]["days"], 44.872981, places=4)


class TestRendering(unittest.TestCase):
    def test_attribution_present(self):
        r = build_report(load_pool("pool.json"), CANDLES, candle_hours=4, position_usd=1000.0)
        self.assertIn("Data by CoinGecko API", render_text(r))
        self.assertIn("Data by CoinGecko API", render_html(r))

    def test_risks_present(self):
        r = build_report(load_pool("pool.json"), CANDLES, candle_hours=4, position_usd=1000.0)
        text = render_text(r)
        self.assertIn("RISKS, PLAINLY", text)
        self.assertIn("IMPERMANENT LOSS TABLE", text)


if __name__ == "__main__":
    unittest.main()
