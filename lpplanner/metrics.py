"""Financial math for LP position planning.

Every function is pure and unit-tested. The impermanent-loss model is the
classic full-range constant-product (x*y=k) model with a 50/50 starting
position, which is the right approximation for full-range pools and a
clearly-labeled approximation for concentrated-liquidity pools
(Raydium CLMM, Orca Whirlpools, Meteora DLMM concentrate liquidity, so
real IL inside a narrow range is larger - the report says this).
"""

from __future__ import annotations

import math


def log_returns(closes: list[float]) -> list[float]:
    """Per-candle log returns of a close-price series."""
    out = []
    for prev, cur in zip(closes, closes[1:]):
        if prev and cur and prev > 0 and cur > 0:
            out.append(math.log(cur / prev))
    return out


def sample_stdev(values: list[float]) -> float | None:
    """Sample standard deviation (n-1). None when fewer than 2 values."""
    n = len(values)
    if n < 2:
        return None
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / (n - 1)
    return math.sqrt(var)


def volatility(closes: list[float], candle_hours: int) -> dict:
    """Volatility of a close series.

    per_candle: sample stdev of log returns, as a fraction (0.02 = 2%).
    annualized: per_candle * sqrt(candles per year), the standard
    square-root-of-time scaling; it assumes returns are independent,
    which is an approximation and is labeled as such in the report.
    """
    rets = log_returns(closes)
    per_candle = sample_stdev(rets)
    candles_per_year = 365.0 * 24.0 / candle_hours
    annualized = None
    if per_candle is not None:
        annualized = per_candle * math.sqrt(candles_per_year)
    return {
        "n_returns": len(rets),
        "per_candle": per_candle,
        "annualized": annualized,
        "candles_per_year": candles_per_year,
    }


def price_range(candles: list[dict]) -> dict | None:
    """Observed price range over the candle window (base token, USD)."""
    if not candles:
        return None
    first_close = candles[0]["close"]
    last_close = candles[-1]["close"]
    change_pct = None
    if first_close:
        change_pct = (last_close / first_close - 1.0) * 100.0
    return {
        "candles": len(candles),
        "first_close": first_close,
        "last_close": last_close,
        "min_low": min(c["low"] for c in candles),
        "max_high": max(c["high"] for c in candles),
        "change_pct": change_pct,
        "window_volume_usd": sum(c["volume"] for c in candles),
    }


def il_for_ratio(ratio: float) -> float:
    """Impermanent loss as a fraction for a price ratio r = new/old price.

    IL(r) = 2*sqrt(r)/(1+r) - 1, always <= 0 for r > 0, r != 1.
    """
    if ratio <= 0:
        raise ValueError("price ratio must be positive")
    return 2.0 * math.sqrt(ratio) / (1.0 + ratio) - 1.0


def lp_value_factor(ratio: float) -> float:
    """Value of a full-range LP position after the price moves by `ratio`,
    relative to its starting value (quote token assumed stable)."""
    if ratio <= 0:
        raise ValueError("price ratio must be positive")
    return math.sqrt(ratio)


def hodl_value_factor(ratio: float) -> float:
    """Value of simply holding the initial 50/50 assets, relative to start."""
    if ratio <= 0:
        raise ValueError("price ratio must be positive")
    return 0.5 + 0.5 * ratio


def il_table(position_usd: float, moves_pct=(10, 25, 50)) -> list[dict]:
    """IL scenarios for symmetric price moves of the base token.

    For each move: what the LP position is worth, what holding would be
    worth, the shortfall, and the fees the position would need to earn
    over the holding period to break even with holding.
    """
    rows = []
    for move in moves_pct:
        for sign in (+1, -1):
            ratio = 1.0 + sign * move / 100.0
            lp_value = position_usd * lp_value_factor(ratio)
            hodl_value = position_usd * hodl_value_factor(ratio)
            rows.append(
                {
                    "move_pct": sign * move,
                    "ratio": ratio,
                    "il_pct": il_for_ratio(ratio) * 100.0,
                    "lp_value_usd": lp_value,
                    "hodl_value_usd": hodl_value,
                    "shortfall_usd": hodl_value - lp_value,
                    "fees_needed_usd": hodl_value - lp_value,
                }
            )
    rows.sort(key=lambda r: r["move_pct"])
    return rows


def fee_estimate(
    volume_h24_usd: float,
    fee_fraction: float,
    reserve_usd: float,
    position_usd: float,
    days: int,
) -> dict:
    """Estimate fee earnings assuming 24h volume and reserves stay constant.

    Pool daily fees = volume_24h * fee_fraction.
    A position earns the share position_usd / reserve_usd of pool fees.
    APR is that daily rate annualized linearly (not compounded).
    """
    pool_daily_fees = volume_h24_usd * fee_fraction
    share = position_usd / reserve_usd if reserve_usd else 0.0
    position_daily_fees = pool_daily_fees * share
    apr_pct = (position_daily_fees / position_usd * 365.0 * 100.0) if position_usd else 0.0
    return {
        "pool_daily_fees_usd": pool_daily_fees,
        "position_share_pct": share * 100.0,
        "position_daily_fees_usd": position_daily_fees,
        "position_fees_over_days_usd": position_daily_fees * days,
        "days": days,
        "apr_pct": apr_pct,
    }


def breakeven_days(position_daily_fees_usd, shortfall_usd):
    """Days of fee income, at a constant daily rate, needed to offset an
    impermanent-loss shortfall: days = shortfall / daily fees.

    Returns None when the daily fee rate is missing or not positive -
    the caller must then say the estimate cannot be made instead of
    dividing by a guessed rate. A zero shortfall needs zero days. The
    constant-rate assumption belongs to the caller to state; this
    function is only the division.
    """
    if position_daily_fees_usd is None or position_daily_fees_usd <= 0:
        return None
    if shortfall_usd is None or shortfall_usd < 0:
        return None
    return shortfall_usd / position_daily_fees_usd
