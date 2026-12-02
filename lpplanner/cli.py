"""LPPlanner command line interface.

Usage:
  python3 -m lpplanner top [--limit 10]
  python3 -m lpplanner plan <pool_address> [--candle-hours 4] [--days 7]
      [--position 1000] [--fee-tier 0.25] [--horizon-days 30]
      [--short-hours 48] [--no-short-window]
      [--html report.html] [--json]

The plan report analyses two windows by default: the main window
(--days of --candle-hours candles) and a short window of the last
--short-hours of hourly candles, so recent and weekly behaviour are
both visible. --no-short-window skips the short window (one less API
call).

The CoinGecko API key is read from the COINGECKO_API_KEY environment
variable, or from a local .env file (see .env.example). Keys are never
printed and never written to any output.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from .client import ApiError, CoinGeckoClient
from .report import build_report, render_html, render_text

MAX_CANDLES = 1000  # CoinGecko OHLCV limit per request


def load_dotenv(path=".env"):
    """Load KEY=VALUE lines from a local .env without overriding the env."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def make_client() -> CoinGeckoClient:
    load_dotenv()
    plan = os.environ.get("COINGECKO_API_PLAN", "pro")
    return CoinGeckoClient(
        api_key=os.environ.get("COINGECKO_API_KEY"),
        plan=plan,
        base_url=os.environ.get("COINGECKO_API_BASE"),
    )


def cmd_top(args) -> int:
    client = make_client()
    pools = client.get_top_pools(limit=args.limit)
    print(f"Top Solana pools by 24h volume (Data by CoinGecko API)")
    print(f"{'#':>3}  {'Pool':<28} {'DEX':<16} {'24h volume':>16} {'Liquidity':>16}  Address")
    for i, p in enumerate(pools, 1):
        name = (p.get("name") or "?")[:28]
        dex = (p.get("dex_id") or "?")[:16]
        vol = p["volume_usd"].get("h24")
        res = p.get("reserve_usd")
        vol_s = f"${vol:,.0f}" if vol is not None else "n/a"
        res_s = f"${res:,.0f}" if res is not None else "n/a"
        print(f"{i:>3}  {name:<28} {dex:<16} {vol_s:>16} {res_s:>16}  {p.get('address')}")
    return 0


SHORT_CANDLE_HOURS = 1  # the short window is always hourly candles


def cmd_plan(args) -> int:
    client = make_client()
    pool = client.get_pool(args.pool)
    candles_wanted = int(args.days * 24 / args.candle_hours)
    limit = max(2, min(MAX_CANDLES, candles_wanted))
    candles = client.get_ohlcv(args.pool, args.candle_hours, limit)
    short_candles = None
    if not args.no_short_window:
        short_limit = max(2, min(MAX_CANDLES, int(args.short_hours / SHORT_CANDLE_HOURS)))
        short_candles = client.get_ohlcv(args.pool, SHORT_CANDLE_HOURS, short_limit)
    report = build_report(
        pool,
        candles,
        candle_hours=args.candle_hours,
        position_usd=args.position,
        fee_tier_pct_override=args.fee_tier,
        horizon_days=args.horizon_days,
        short_candles=short_candles,
        short_candle_hours=SHORT_CANDLE_HOURS,
        short_hours=args.short_hours,
    )
    if args.json:
        print(json.dumps(report, indent=2, default=str))
    else:
        print(render_text(report), end="")
    if args.html:
        with open(args.html, "w", encoding="utf-8") as fh:
            fh.write(render_html(report))
        print(f"HTML report written to {args.html}", file=sys.stderr)
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="lpplanner", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_top = sub.add_parser("top", help="List top Solana pools by 24h volume")
    p_top.add_argument("--limit", type=int, default=10)
    p_top.set_defaults(func=cmd_top)

    p_plan = sub.add_parser("plan", help="Build an LP planning report for one pool")
    p_plan.add_argument("pool", help="Solana pool address")
    p_plan.add_argument("--candle-hours", type=int, default=4, choices=[1, 4, 12, 24])
    p_plan.add_argument("--days", type=int, default=7, help="OHLCV window in days")
    p_plan.add_argument("--position", type=float, default=1000.0, help="Position size in USD")
    p_plan.add_argument(
        "--fee-tier",
        type=float,
        default=None,
        help="Fee tier in percent (e.g. 0.25). Use only a tier you verified "
        "on the DEX; overrides the API value when given.",
    )
    p_plan.add_argument("--horizon-days", type=int, default=30)
    p_plan.add_argument(
        "--short-hours",
        type=int,
        default=48,
        help="Length of the short analysis window in hours (hourly candles)",
    )
    p_plan.add_argument(
        "--no-short-window",
        action="store_true",
        help="Skip the short analysis window (one less API call)",
    )
    p_plan.add_argument("--html", metavar="FILE", help="Also write a static HTML report")
    p_plan.add_argument("--json", action="store_true", help="Print the report as JSON")
    p_plan.set_defaults(func=cmd_plan)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except ApiError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
