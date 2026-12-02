"""Tests for lpplanner.metrics.

The impermanent-loss and volatility expectations below were computed by
hand (high-precision decimal arithmetic, independent of this module's
float code) before the tests were written:

  IL% for r = 1.10 -> -0.113443      r = 0.90 -> -0.138600
  IL% for r = 1.25 -> -0.619201      r = 0.75 -> -1.025668
  IL% for r = 1.50 -> -2.020410      r = 0.50 -> -5.719096

Volatility of closes [100, 110, 99]: log returns ln(1.1) and ln(0.9),
sample stdev = 0.14189561 per candle; annualized at 4h candles
(x sqrt(2190)) = 6.64035068.

Fee check: $1,000,000 daily volume, 0.25% fee, $5,000,000 reserve,
$10,000 position -> pool fees $2,500/day, position $5.00/day, APR 18.25%.

Break-even check (hand-computed with 40-digit decimal arithmetic):
at a -25% move on a $10,000 position, LP value = 10000*sqrt(0.75) =
$8,660.254038 and hold value = $8,750, so the shortfall is $89.745962.
At $5.00/day of fees that is 89.745962 / 5 = 17.949192 days. The day
count is scale-invariant: a $1,000 position has a $8.974596 shortfall
and $0.50/day of fees, giving the same 17.949192 days.
"""

import unittest

from lpplanner import metrics


class TestImpermanentLoss(unittest.TestCase):
    def test_hand_computed_il_values(self):
        cases = [
            (1.10, -0.113443),
            (0.90, -0.138600),
            (1.25, -0.619201),
            (0.75, -1.025668),
            (1.50, -2.020410),
            (0.50, -5.719096),
        ]
        for ratio, expected_pct in cases:
            with self.subTest(ratio=ratio):
                self.assertAlmostEqual(
                    metrics.il_for_ratio(ratio) * 100.0, expected_pct, places=4
                )

    def test_no_move_no_loss(self):
        self.assertAlmostEqual(metrics.il_for_ratio(1.0), 0.0, places=12)

    def test_il_always_nonpositive(self):
        for r in (0.2, 0.5, 0.99, 1.01, 2.0, 5.0):
            self.assertLessEqual(metrics.il_for_ratio(r), 0.0)

    def test_value_factors(self):
        self.assertAlmostEqual(metrics.lp_value_factor(1.5), 1.224745, places=6)
        self.assertAlmostEqual(metrics.hodl_value_factor(1.5), 1.25, places=12)
        self.assertAlmostEqual(metrics.lp_value_factor(0.5), 0.707107, places=6)
        self.assertAlmostEqual(metrics.hodl_value_factor(0.5), 0.75, places=12)

    def test_il_table_dollar_values(self):
        rows = {row["move_pct"]: row for row in metrics.il_table(1000.0)}
        up = rows[50]
        self.assertAlmostEqual(up["lp_value_usd"], 1224.744871, places=4)
        self.assertAlmostEqual(up["hodl_value_usd"], 1250.0, places=9)
        self.assertAlmostEqual(up["shortfall_usd"], 25.255129, places=4)
        self.assertAlmostEqual(up["fees_needed_usd"], up["shortfall_usd"], places=9)
        down = rows[-50]
        self.assertAlmostEqual(down["lp_value_usd"], 707.106781, places=4)
        self.assertAlmostEqual(down["hodl_value_usd"], 750.0, places=9)
        self.assertAlmostEqual(down["shortfall_usd"], 42.893219, places=4)
        # A fall hurts more than the same rise: IL is asymmetric in dollars.
        self.assertGreater(down["shortfall_usd"], up["shortfall_usd"])

    def test_invalid_ratio_rejected(self):
        with self.assertRaises(ValueError):
            metrics.il_for_ratio(0)
        with self.assertRaises(ValueError):
            metrics.il_for_ratio(-1.5)


class TestVolatility(unittest.TestCase):
    def test_hand_computed_volatility(self):
        vol = metrics.volatility([100.0, 110.0, 99.0], candle_hours=4)
        self.assertEqual(vol["n_returns"], 2)
        self.assertAlmostEqual(vol["per_candle"], 0.14189561, places=6)
        self.assertAlmostEqual(vol["annualized"], 6.64035068, places=5)

    def test_flat_series_zero_volatility(self):
        vol = metrics.volatility([50.0, 50.0, 50.0, 50.0], candle_hours=1)
        self.assertAlmostEqual(vol["per_candle"], 0.0, places=12)
        self.assertAlmostEqual(vol["annualized"], 0.0, places=12)

    def test_too_short_series(self):
        vol = metrics.volatility([100.0, 101.0], candle_hours=4)
        self.assertIsNone(vol["per_candle"])
        self.assertIsNone(vol["annualized"])


class TestPriceRange(unittest.TestCase):
    def test_range(self):
        candles = [
            {"ts": 1, "open": 100.0, "high": 105.0, "low": 99.0, "close": 102.0, "volume": 10.0},
            {"ts": 2, "open": 102.0, "high": 110.0, "low": 95.0, "close": 96.0, "volume": 20.0},
        ]
        rng = metrics.price_range(candles)
        self.assertEqual(rng["min_low"], 95.0)
        self.assertEqual(rng["max_high"], 110.0)
        self.assertAlmostEqual(rng["change_pct"], (96.0 / 102.0 - 1) * 100, places=9)
        self.assertEqual(rng["window_volume_usd"], 30.0)

    def test_empty(self):
        self.assertIsNone(metrics.price_range([]))


class TestFeeEstimate(unittest.TestCase):
    def test_hand_computed_fees(self):
        est = metrics.fee_estimate(
            volume_h24_usd=1_000_000.0,
            fee_fraction=0.0025,
            reserve_usd=5_000_000.0,
            position_usd=10_000.0,
            days=30,
        )
        self.assertAlmostEqual(est["pool_daily_fees_usd"], 2500.0, places=9)
        self.assertAlmostEqual(est["position_daily_fees_usd"], 5.0, places=9)
        self.assertAlmostEqual(est["position_fees_over_days_usd"], 150.0, places=9)
        self.assertAlmostEqual(est["apr_pct"], 18.25, places=9)
        self.assertAlmostEqual(est["position_share_pct"], 0.2, places=9)


class TestBreakevenDays(unittest.TestCase):
    def test_hand_computed_breakeven(self):
        # $89.745962 shortfall (IL at -25% on $10,000) at $5.00/day.
        self.assertAlmostEqual(
            metrics.breakeven_days(5.0, 89.745962), 17.949192, places=5
        )

    def test_scale_invariance_and_zero_shortfall(self):
        # $1,000 position: $8.974596 shortfall at $0.50/day - same days.
        self.assertAlmostEqual(
            metrics.breakeven_days(0.5, 8.974596), 17.949192, places=5
        )
        self.assertAlmostEqual(metrics.breakeven_days(5.0, 0.0), 0.0, places=12)

    def test_unusable_rate_returns_none(self):
        # No rate, a zero rate, or a negative rate must not be divided by:
        # the report has to say the estimate cannot be made.
        self.assertIsNone(metrics.breakeven_days(None, 89.745962))
        self.assertIsNone(metrics.breakeven_days(0.0, 89.745962))
        self.assertIsNone(metrics.breakeven_days(-1.0, 89.745962))
        self.assertIsNone(metrics.breakeven_days(5.0, None))


if __name__ == "__main__":
    unittest.main()
