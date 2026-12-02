"""Report assembly and rendering (plain text and a static HTML page).

The report only prints numbers that are either (a) copied from the
CoinGecko API response, or (b) computed by lpplanner.metrics from those
values, with the formula named. Anything the API does not expose is
reported as not exposed - never guessed.
"""

from __future__ import annotations

import html
from datetime import datetime, timezone

from . import metrics

ATTRIBUTION = "Data by CoinGecko API"


def _fmt_usd(value, digits=2):
    if value is None:
        return "n/a"
    return f"${value:,.{digits}f}"


def _fmt_pct(value, digits=2):
    if value is None:
        return "n/a"
    return f"{value:+.{digits}f}%"


def _window_stats(candles: list, candle_hours: int) -> dict:
    """Volatility and price range for one candle window.

    Both analysis windows (main and short) go through this one helper so
    the two sets of figures are always computed with identical formulas
    from their own API candles.
    """
    closes = [c["close"] for c in candles]
    if len(closes) >= 3:
        vol = metrics.volatility(closes, candle_hours)
    else:
        vol = {
            "n_returns": max(0, len(closes) - 1),
            "per_candle": None,
            "annualized": None,
            "candles_per_year": 365.0 * 24.0 / candle_hours,
        }
    return {
        "candle_hours": candle_hours,
        "span_hours": len(candles) * candle_hours,
        "volatility": vol,
        "range": metrics.price_range(candles),
    }


def build_report(
    pool: dict,
    candles: list,
    candle_hours: int,
    position_usd: float,
    fee_tier_pct_override: float | None = None,
    horizon_days: int = 30,
    network: str = "solana",
    short_candles: list | None = None,
    short_candle_hours: int = 1,
    short_hours: int = 48,
) -> dict:
    """Assemble every number that will appear in the report.

    `candles` is the main window (default: 7 days of 4h candles).
    `short_candles`, when given, is a second, recent window (default:
    the last 48h of 1h candles) analysed with the same formulas so the
    plan reflects both recent and weekly behaviour.
    """
    main_window = _window_stats(candles, candle_hours)
    main_window["name"] = "Main window"
    main_window["detail"] = f"{main_window['span_hours']}h span, {candle_hours}h candles"
    windows = [main_window]
    if short_candles:
        short_window = _window_stats(short_candles, short_candle_hours)
        short_window["name"] = "Short window"
        short_window["detail"] = f"last {short_hours}h, {short_candle_hours}h candles"
        windows.append(short_window)

    # Fee tier: user override wins, then an API-exposed value, else none.
    if fee_tier_pct_override is not None:
        fee_pct, fee_source = fee_tier_pct_override, "user-supplied via --fee-tier"
    elif pool.get("pool_fee_percentage") is not None:
        fee_pct = pool["pool_fee_percentage"]
        fee_source = "CoinGecko API field pool_fee_percentage"
    else:
        fee_pct, fee_source = None, None

    fees = None
    if fee_pct is not None and pool.get("volume_usd", {}).get("h24") and pool.get("reserve_usd"):
        fees = metrics.fee_estimate(
            volume_h24_usd=pool["volume_usd"]["h24"],
            fee_fraction=fee_pct / 100.0,
            reserve_usd=pool["reserve_usd"],
            position_usd=position_usd,
            days=horizon_days,
        )

    il_rows = metrics.il_table(position_usd)

    # Break-even holding estimate: days of fees, at the current estimated
    # daily rate, that would offset the IL shortfall at a -25% move.
    # Only computed when a real fee estimate exists; never guessed.
    breakeven = None
    if fees is not None:
        row_down25 = next((row for row in il_rows if row["move_pct"] == -25), None)
        if row_down25 is not None:
            days_needed = metrics.breakeven_days(
                fees["position_daily_fees_usd"], row_down25["shortfall_usd"]
            )
            if days_needed is not None:
                breakeven = {
                    "move_pct": -25,
                    "shortfall_usd": row_down25["shortfall_usd"],
                    "position_daily_fees_usd": fees["position_daily_fees_usd"],
                    "days": days_needed,
                }

    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "network": network,
        "pool": pool,
        "position_usd": position_usd,
        "candle_hours": candle_hours,
        "horizon_days": horizon_days,
        "volatility": main_window["volatility"],
        "range": main_window["range"],
        "windows": windows,
        "short_hours": short_hours,
        "fee_pct": fee_pct,
        "fee_source": fee_source,
        "fees": fees,
        "breakeven": breakeven,
        "il_rows": il_rows,
        "attribution": ATTRIBUTION,
    }


def _window_row_cells(w: dict) -> dict:
    """Display cells for one window in the comparison table."""
    rng = w["range"]
    vol = w["volatility"]
    if rng:
        range_s = f"{_fmt_usd(rng['min_low'], 4)} - {_fmt_usd(rng['max_high'], 4)}"
        candles_s = str(rng["candles"])
        change_s = _fmt_pct(rng["change_pct"])
    else:
        range_s, candles_s, change_s = "no candles", "0", "n/a"
    vol_candle_s = f"{vol['per_candle'] * 100:.2f}%" if vol["per_candle"] is not None else "n/a"
    vol_ann_s = f"{vol['annualized'] * 100:.1f}%" if vol["annualized"] is not None else "n/a"
    detail = w.get("detail") or f"{w['span_hours']}h span, {w['candle_hours']}h candles"
    return {
        "label": f"{w['name']} ({detail})",
        "candles": candles_s,
        "range": range_s,
        "change": change_s,
        "vol_candle": vol_candle_s,
        "vol_ann": vol_ann_s,
    }


def render_text(r: dict) -> str:
    p = r["pool"]
    vol = r["volatility"]
    rng = r["range"]
    lines = []
    lines.append("=" * 72)
    lines.append(f"LPPlanner report - {p.get('name') or p.get('address')}")
    lines.append(f"Pool:    {p.get('address')} (Solana)")
    lines.append(f"DEX:     {p.get('dex_id') or 'n/a'}")
    lines.append(f"Created: {p.get('created_at') or 'n/a'}")
    lines.append(f"Generated: {r['generated_at']} | {r['attribution']}")
    lines.append("=" * 72)
    lines.append("")
    lines.append("POOL SNAPSHOT (from CoinGecko API)")
    lines.append(f"  Base token price:  {_fmt_usd(p.get('base_price_usd'), 6)} ({p.get('base_symbol')})")
    lines.append(f"  Quote token price: {_fmt_usd(p.get('quote_price_usd'), 6)} ({p.get('quote_symbol')})")
    lines.append(f"  Liquidity (reserve): {_fmt_usd(p.get('reserve_usd'))}")
    v = p.get("volume_usd") or {}
    lines.append(
        f"  Volume: 1h {_fmt_usd(v.get('h1'))} | 6h {_fmt_usd(v.get('h6'))} | 24h {_fmt_usd(v.get('h24'))}"
    )
    lines.append(f"  Price change 24h: {_fmt_pct((p.get('price_change_pct') or {}).get('h24'))}")
    tx = p.get("txns_h24") or {}
    lines.append(f"  Transactions 24h: {tx.get('buys')} buys / {tx.get('sells')} sells")
    lines.append("")
    lines.append(f"WINDOW ANALYSIS ({r['candle_hours']}h candles, base token USD price)")
    if rng:
        lines.append(f"  Candles: {rng['candles']} ({r['candle_hours']}h each)")
        lines.append(
            f"  Close: first {_fmt_usd(rng['first_close'], 6)} -> last {_fmt_usd(rng['last_close'], 6)}"
            f" ({_fmt_pct(rng['change_pct'])})"
        )
        lines.append(
            f"  Observed range: low {_fmt_usd(rng['min_low'], 6)} - high {_fmt_usd(rng['max_high'], 6)}"
        )
        lines.append(f"  Traded volume inside window: {_fmt_usd(rng['window_volume_usd'])}")
    else:
        lines.append("  No OHLCV candles returned by the API for this window.")
    if vol["per_candle"] is not None:
        lines.append(
            f"  Volatility per {r['candle_hours']}h candle: {vol['per_candle'] * 100:.2f}%"
            f" (stdev of {vol['n_returns']} log returns)"
        )
        lines.append(
            f"  Annualized volatility (square-root-of-time estimate): {vol['annualized'] * 100:.1f}%"
        )
    else:
        lines.append("  Volatility: not enough candles returned to compute it.")
    if len(r["windows"]) > 1:
        lines.append("")
        lines.append("WINDOW COMPARISON (same formulas, both windows, base token USD price)")
        lines.append(
            "  Window                              | Candles | Observed range            | Change  | Vol/candle | Annualized vol"
        )
        for w in r["windows"]:
            c = _window_row_cells(w)
            lines.append(
                f"  {c['label']:<36} | {c['candles']:>7} | {c['range']:<26} | {c['change']:>7} | "
                f"{c['vol_candle']:>10} | {c['vol_ann']:>10}"
            )
        lines.append(
            f"  The short window is the last {r['short_hours']}h of hourly candles (recent"
        )
        lines.append("  behaviour); the main window is the full weekly picture above.")
    lines.append("")
    lines.append(f"FEE EARNINGS ESTIMATE (position {_fmt_usd(r['position_usd'])}, horizon {r['horizon_days']} days)")
    if r["fee_pct"] is None:
        lines.append("  Fee tier: NOT EXPOSED by the CoinGecko API for this pool.")
        lines.append("  Fee earnings are therefore not estimated. Re-run with")
        lines.append("  --fee-tier <percent> using the fee tier from the DEX itself")
        lines.append("  if you want an estimate based on that tier.")
        lines.append("  Break-even holding estimate: NOT COMPUTED - this estimate needs")
        lines.append("  a fee tier, and no fee tier is available for this pool.")
    else:
        lines.append(f"  Fee tier: {r['fee_pct']}% (source: {r['fee_source']})")
        f = r["fees"]
        if f:
            lines.append(f"  Pool fees per day (24h volume x fee tier): {_fmt_usd(f['pool_daily_fees_usd'])}")
            lines.append(f"  Your share of pool liquidity: {f['position_share_pct']:.4f}%")
            lines.append(f"  Estimated fees to your position: {_fmt_usd(f['position_daily_fees_usd'])}/day")
            lines.append(
                f"  Estimated fees over {f['days']} days: {_fmt_usd(f['position_fees_over_days_usd'])}"
            )
            lines.append(f"  Implied fee APR (linear, not compounded): {f['apr_pct']:.2f}%")
            lines.append("  Assumption: 24h volume and total liquidity stay constant.")
            lines.append("  Real volume varies, so real fees will differ.")
            be = r["breakeven"]
            if be:
                lines.append(
                    f"  Break-even holding estimate (price move {be['move_pct']:.0f}%): the position"
                )
                lines.append(
                    f"  trails holding by {_fmt_usd(be['shortfall_usd'])}; at the estimated fee rate"
                )
                lines.append(
                    f"  of {_fmt_usd(be['position_daily_fees_usd'])}/day, about {be['days']:.1f} days of fees"
                )
                lines.append("  would offset that gap. This assumes volume and liquidity - and")
                lines.append("  therefore the fee rate - stay constant on every one of those")
                lines.append("  days. Real volume varies, so read the day count as an arithmetic")
                lines.append("  yardstick, not a forecast.")
        else:
            lines.append("  Pool volume or liquidity missing from API response; cannot estimate.")
            lines.append("  Break-even holding estimate: not computed (no fee rate available).")
    lines.append("")
    lines.append(f"IMPERMANENT LOSS TABLE (position {_fmt_usd(r['position_usd'])}, full-range constant-product model)")
    lines.append("  Price move | IL % | LP value | Hold value | Fees needed to break even")
    for row in r["il_rows"]:
        lines.append(
            f"  {row['move_pct']:+5.0f}%     | {row['il_pct']:5.2f}% | "
            f"{_fmt_usd(row['lp_value_usd'])} | {_fmt_usd(row['hodl_value_usd'])} | "
            f"{_fmt_usd(row['fees_needed_usd'])}"
        )
    lines.append("")
    lines.append("RISKS, PLAINLY")
    lines.append("  - Impermanent loss: if the base token price moves, an LP position")
    lines.append("    is worth less than holding. The table above quantifies it for a")
    lines.append("    full-range constant-product pool. Concentrated-liquidity pools")
    lines.append("    (Raydium CLMM, Orca Whirlpools, Meteora DLMM) concentrate this")
    lines.append("    effect inside your chosen range and can lose more, faster; a")
    lines.append("    position whose range is left behind earns no fees at all.")
    lines.append("  - Volatility: the annualized figure assumes returns are")
    lines.append("    independent over time. Crypto returns cluster, so real risk")
    lines.append("    over short windows can be higher.")
    lines.append("  - Fee estimates assume today's volume and liquidity persist.")
    lines.append("    Volume usually falls after spikes; treat the APR as an upper")
    lines.append("    bound, not a promise. This report shows no profit guarantee.")
    lines.append("  - Smart-contract and platform risk: pool contracts and the DEX")
    lines.append("    itself can be exploited or paused. This tool does not audit them.")
    lines.append("  - Liquidity risk: reserves shown are a snapshot. If liquidity")
    lines.append("    leaves, your share of a smaller pool and your exit price change.")
    lines.append("  - This is a planning estimate from public market data, not")
    lines.append("    financial advice and not an execution tool. Nothing is signed")
    lines.append("    or sent on-chain.")
    lines.append("")
    lines.append("INPUTS (traceability)")
    lines.append(f"  CoinGecko API onchain endpoints: networks/solana/pools/{p.get('address')}")
    ohlcv_desc = f".../ohlcv with {r['candle_hours']}h candles (main window)"
    if len(r["windows"]) > 1:
        short = r["windows"][1]
        ohlcv_desc += (
            f" and {short['candle_hours']}h candles (short window, last {r['short_hours']}h)"
        )
    lines.append(f"  and {ohlcv_desc}; snapshot values above")
    lines.append("  are copied from the API response, computed values name their formula.")
    lines.append(r["attribution"])
    return "\n".join(lines) + "\n"


def _stat(label: str, value: str) -> str:
    return (
        f'<div class="stat"><span class="stat-label">{html.escape(label)}</span>'
        f'<span class="stat-value">{html.escape(value)}</span></div>'
    )


def render_html(r: dict) -> str:
    p = r["pool"]
    e = html.escape
    v = p.get("volume_usd") or {}
    tx = p.get("txns_h24") or {}

    snapshot_stats = "".join(
        [
            _stat(f"Base price ({p.get('base_symbol') or '?'})", _fmt_usd(p.get("base_price_usd"), 6)),
            _stat("Liquidity (reserve)", _fmt_usd(p.get("reserve_usd"))),
            _stat("Volume 24h", _fmt_usd(v.get("h24"))),
            _stat("Price change 24h", _fmt_pct((p.get("price_change_pct") or {}).get("h24"))),
            _stat("Transactions 24h", f"{tx.get('buys')} buys / {tx.get('sells')} sells"),
            _stat("Pool created", p.get("created_at") or "n/a"),
        ]
    )

    window_rows = "\n".join(
        "<tr><td class='left'>{}</td><td>{}</td><td class='left'>{}</td><td>{}</td>"
        "<td>{}</td><td>{}</td></tr>".format(
            e(c["label"]), c["candles"], e(c["range"]), c["change"], c["vol_candle"], c["vol_ann"]
        )
        for c in (_window_row_cells(w) for w in r["windows"])
    )
    if len(r["windows"]) > 1:
        window_note = (
            f"The short window is the last {r['short_hours']}h of hourly candles (recent "
            "behaviour); the main window is the full weekly picture. Both windows use the "
            "same formulas on their own API candles."
        )
    else:
        window_note = "Only the main window was analysed in this run."
    window_block = f"""
<table class="data-table">
<tr><th class="left">Window</th><th>Candles</th><th class="left">Observed range</th><th>Change</th><th>Volatility / candle</th><th>Annualized volatility</th></tr>
{window_rows}
</table>
<p class="note">{e(window_note)}</p>"""

    if r["fee_pct"] is None:
        fee_block = f"""
<p>Fee tier: <strong>not exposed by the CoinGecko API for this pool</strong>, so fee
earnings are not estimated. Re-run with <code>--fee-tier</code> using the tier from the
DEX itself if you want an estimate based on that tier.</p>
<div class="breakeven">
<strong>Break-even holding estimate:</strong> not computed - this estimate needs a fee tier,
and no fee tier is available for this pool.
</div>"""
    elif r["fees"]:
        f = r["fees"]
        fee_stats = "".join(
            [
                _stat("Fee tier", f"{r['fee_pct']}%"),
                _stat("Pool fees / day", _fmt_usd(f["pool_daily_fees_usd"])),
                _stat("Your share of liquidity", f"{f['position_share_pct']:.4f}%"),
                _stat("Est. fees to you / day", _fmt_usd(f["position_daily_fees_usd"])),
                _stat(f"Est. fees over {f['days']} days", _fmt_usd(f["position_fees_over_days_usd"])),
                _stat("Implied fee APR (linear)", f"{f['apr_pct']:.2f}%"),
            ]
        )
        be = r["breakeven"]
        if be:
            breakeven_block = f"""
<div class="breakeven">
<strong>Break-even holding estimate (price move {be['move_pct']:.0f}%):</strong> the position
trails holding by {_fmt_usd(be['shortfall_usd'])}; at the estimated fee rate of
{_fmt_usd(be['position_daily_fees_usd'])}/day, about <strong>{be['days']:.1f} days</strong> of fees
would offset that gap. This assumes volume and liquidity - and therefore the fee rate - stay
constant on every one of those days. Real volume varies, so read the day count as an
arithmetic yardstick, not a forecast.
</div>"""
        else:
            breakeven_block = """
<div class="breakeven">
<strong>Break-even holding estimate:</strong> not computed (no usable fee rate).
</div>"""
        fee_block = f"""
<p class="note">Fee tier source: {e(r['fee_source'])}. Assumption: 24h volume and total
liquidity stay constant; real volume varies, so real fees will differ.</p>
<div class="stats">{fee_stats}</div>
{breakeven_block}"""
    else:
        fee_block = """
<p>Fee tier known, but pool volume or liquidity missing from the API response; cannot estimate.</p>
<div class="breakeven">
<strong>Break-even holding estimate:</strong> not computed (no fee rate available).
</div>"""

    il_rows = "\n".join(
        "<tr><td>{:+.0f}%</td><td>{:.2f}%</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            row["move_pct"],
            row["il_pct"],
            _fmt_usd(row["lp_value_usd"]),
            _fmt_usd(row["hodl_value_usd"]),
            _fmt_usd(row["fees_needed_usd"]),
        )
        for row in r["il_rows"]
    )

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LPPlanner - {e(p.get('name') or '')}</title>
<style>
:root{{--ink:#17222b;--muted:#5b6b76;--line:#d9e1e6;--accent:#0b5fa5;--page:#eef2f4}}
*{{box-sizing:border-box}}
body{{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;background:var(--page);
color:var(--ink);max-width:880px;margin:0 auto;padding:1.5rem 1rem 2.5rem;line-height:1.55}}
.masthead{{background:#10293e;color:#eaf2f7;border-radius:14px;padding:1.4rem 1.6rem;margin-bottom:1.2rem}}
.masthead h1{{margin:0 0 .3rem;font-size:1.55rem;letter-spacing:.01em}}
.masthead .pool-name{{font-size:1.1rem;font-weight:600;margin:0 0 .4rem}}
.masthead .meta{{color:#b9cbd6;font-size:.92rem;margin:0;word-break:break-all}}
.masthead code{{background:rgba(255,255,255,.12);padding:.05rem .35rem;border-radius:5px}}
.card{{background:#fff;border:1px solid var(--line);border-radius:14px;
padding:1.1rem 1.4rem 1.25rem;margin-bottom:1.2rem;box-shadow:0 1px 3px rgba(16,41,62,.06)}}
.card h2{{margin:.1rem 0 .8rem;font-size:1.15rem;color:#10293e}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:.7rem 1.2rem}}
.stat{{border:1px solid var(--line);border-radius:10px;padding:.55rem .8rem;background:#f8fafb}}
.stat-label{{display:block;font-size:.78rem;text-transform:uppercase;letter-spacing:.05em;color:var(--muted)}}
.stat-value{{display:block;font-size:1.12rem;font-weight:650;margin-top:.15rem}}
table.data-table,table.il-table{{border-collapse:collapse;width:100%;font-size:.96rem}}
.data-table th,.il-table th{{background:#e8eff4;color:#10293e;text-align:right;
padding:.5rem .7rem;border-bottom:2px solid var(--line);white-space:nowrap}}
.data-table td,.il-table td{{padding:.45rem .7rem;border-bottom:1px solid var(--line);text-align:right}}
.data-table th.left,.data-table td.left,.il-table th.left{{text-align:left}}
.data-table tbody tr:nth-child(even),.il-table tbody tr:nth-child(even){{background:#f5f8fa}}
.note{{color:var(--muted);font-size:.92rem;margin:.7rem 0 0}}
.breakeven{{background:#eaf2fb;border-left:5px solid var(--accent);border-radius:8px;
padding:.8rem 1rem;margin-top:1rem}}
.card.risks{{background:#fdf3e3;border:1px solid #ecd9b8;border-left:6px solid #d97706}}
.card.risks h2{{color:#8a5205}}
.card.risks ul{{margin:.2rem 0 .2rem 1.1rem;padding:0}}
.card.risks li{{margin-bottom:.45rem}}
footer{{text-align:center;color:var(--muted);font-size:.9rem;margin-top:1.6rem}}
</style></head><body>
<header class="masthead">
<h1>LPPlanner report</h1>
<p class="pool-name">{e(p.get('name') or '')} &middot; {e(p.get('dex_id') or 'unknown DEX')} &middot; Solana</p>
<p class="meta">Pool: <code>{e(p.get('address') or '')}</code><br>
Generated: {e(r['generated_at'])} &middot; Hypothetical position: {_fmt_usd(r['position_usd'])}</p>
</header>

<section class="card">
<h2>Pool snapshot</h2>
<div class="stats">{snapshot_stats}</div>
</section>

<section class="card">
<h2>Window comparison</h2>
{window_block}
</section>

<section class="card">
<h2>Fee earnings estimate</h2>
{fee_block}
</section>

<section class="card">
<h2>Impermanent loss table</h2>
<table class="il-table">
<thead><tr><th class="left">Price move</th><th>IL %</th><th>LP value</th><th>Hold value</th><th>Fees needed to break even</th></tr></thead>
<tbody>
{il_rows}
</tbody></table>
<p class="note">Full-range constant-product model on a position of {_fmt_usd(r['position_usd'])}.
Concentrated-liquidity positions deviate from this model: more loss inside a narrow range,
and no fees while out of range.</p>
</section>

<section class="card risks">
<h2>Risks, plainly</h2>
<ul>
<li><strong>Impermanent loss</strong> grows with price movement; concentrated-liquidity pools
(Raydium CLMM, Orca Whirlpools, Meteora DLMM) concentrate it further and earn nothing while
the price is out of range.</li>
<li><strong>Volatility</strong> annualization assumes returns are independent over time.
Crypto returns cluster, so real short-window risk can be higher.</li>
<li><strong>Fee estimates</strong> assume today's volume and liquidity persist. Treat the APR
as an upper bound, not a promise; this report shows no profit guarantee.</li>
<li><strong>Smart-contract and platform risk:</strong> pool contracts and the DEX itself can
be exploited or paused. This tool does not audit them.</li>
<li><strong>Liquidity risk:</strong> reserves shown are a snapshot. If liquidity leaves, your
share of a smaller pool and your exit price change.</li>
<li>This is a planning estimate from public market data, <strong>not financial advice</strong>
and not an execution tool. Nothing is signed or sent on-chain.</li>
</ul>
</section>

<footer>{e(r['attribution'])}</footer>
</body></html>
"""
