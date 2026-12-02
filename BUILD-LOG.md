# BUILD-LOG - LPPlanner (Long Tail, Trading & Financial Markets track)

Built 2 Dec 2026 in `~/workspace/longtail-hackathon/track-trading/`
(new directory; the existing PoolScout project in `../project/` was
not touched - only its `.env` was read, for the API key, into the
shell environment of the live runs; the key value was never printed,
never copied into this project, and is not in any file here - this
project ships only `.env.example` with a placeholder).

## What was built

- `lpplanner/client.py` - CoinGecko API client (stdlib urllib) for the
  on-chain endpoints: pool snapshot, top-pools list, OHLCV. Parsing
  helpers are pure functions for fixture testing.
- `lpplanner/metrics.py` - volatility (log-return stdev + sqrt-of-time
  annualization), price range, impermanent loss (full-range
  constant-product), fee estimates.
- `lpplanner/report.py` - report assembly plus plain-text and static
  HTML renderers. Enforces the honesty rule: a fee tier is used only
  when user-supplied (labeled) or present in the API response
  (labeled); otherwise the report states it is not exposed.
- `lpplanner/cli.py` - `top` and `plan` subcommands, `.env` loading,
  `--json` / `--html` output.
- `tests/` - 21 unittest tests with sanitized fixtures.
- `docs/sample-output.md`, `docs/sample-report.html` - live-run output.
- `README.md` with setup, "How CoinGecko API is used" and "How Solana
  is used" sections, and "Data by CoinGecko API" attribution.

## Tests

Command: `python3 -m unittest discover -s tests` from the repo root.

Result: **21 tests, all passing** (0.003s).

Hand-verification: before writing the tests, the expected values were
computed independently with Python's `decimal` module at 40-digit
precision: IL% = -0.113443 (r=1.1), -0.138600 (0.9), -0.619201 (1.25),
-1.025668 (0.75), -2.020410 (1.5), -5.719096 (0.5); volatility of
closes [100, 110, 99] = 0.14189561 per candle and 6.64035068
annualized at 4h; fee case $1M volume / 0.25% / $5M reserve / $10K
position = $5.00 per day and 18.25% APR. The module reproduces all of
them within the asserted tolerances.

## Live run (verification)

2 Dec 2026, ~15:24 UTC, CoinGecko Analyst key, real Solana mainnet
pool data:

1. `python3 -m lpplanner top --limit 10` returned the live top Solana
   pools (Meteora, PumpSwap, PancakeSwap v3 Solana, Raydium, Orca).
2. Full plan run on the Meteora SOL/USDC pool
   `HTvjzsfX3yU6BUodCjZ5vZkUrAxMDTrBs3CJaq43ashR`, 7 days of 4h candles,
   $1,000 position: snapshot SOL $71.99, liquidity $156,467.43, 24h
   volume $6,207,136.03, 51,269 buys / 45,593 sells; 42 candles, close
   $70.30 -> $72.05 (+2.49%), observed range $67.26-$74.19, per-candle
   volatility 0.98%, annualized 45.8%; IL table computed. Full output
   in `docs/sample-output.md`; HTML in `docs/sample-report.html`.
3. Fee-tier probe: `pool_fee_percentage` was absent (null) in the API
   response for every pool checked live - Meteora SOL/USDC, Orca
   STONK/USDC, PancakeSwap v3 SOL/USDC, Raydium Warren/BRK.Bx,
   PumpSwap CLAUDIA/SOL. The report therefore printed the fee tier as
   NOT EXPOSED and skipped the estimate, as designed.
4. A second run with `--fee-tier 0.10` (operator-typed, illustrative,
   labeled user-supplied in the output) exercised the fee path live:
   pool fees $6,208.19/day, position share 0.6395%, $39.70/day,
   $1,191.09 over 30 days, implied APR 1449.15% under the printed
   constant-volume assumption - a deliberately un-sugarcoated number
   for a pool with $6.2M daily volume against $156K liquidity.

## Limitations found / kept visible

- The CoinGecko on-chain API does not currently expose Solana pool fee
  tiers, so fee APRs need a user-supplied tier; LPPlanner never
  guesses one.
- IL uses the full-range constant-product model; concentrated
  liquidity (Raydium CLMM, Orca Whirlpools, Meteora DLMM) deviates,
  which the report states but does not yet model.
- OHLCV is capped at 1000 candles per request by the API; long
  windows need coarse candles.
- Submission assets still outstanding (not part of this build): a
  public GitHub repo, a demo video (max 3 min), and 2-4 screenshots -
  the static HTML report (`docs/sample-report.html`) is screenshot
  ready for that step.

Nothing was submitted, no GitHub repo was created, no video was made.

## Strengthening round (2 Dec 2026, ~15:31 UTC)

Four upgrades, same constraints as the original build (stdlib only;
API key only via the environment at runtime - a scan of this project
for the key value still returns 0 matches, and `.env.example` still
ships only its placeholder):

1. **Second analysis window.** `plan` now fetches and analyses two
   windows by default: the main window (7 days of 4h candles, as
   before) and a short window of the last 48h of hourly candles
   (`--short-hours` to change its length, `--no-short-window` to skip
   it and save the API call). Both windows go through one shared
   stats helper, so volatility and price range are computed with
   identical formulas, and the report shows them side by side in a
   WINDOW COMPARISON section (text) and a Window comparison table
   (HTML). Every figure still comes from that window's own API
   candles; the traceability block names both candle sizes.
2. **Break-even holding estimate.** New `metrics.breakeven_days`:
   days = IL shortfall at a -25% price move / estimated position
   fees per day. Printed in the fee section (text and HTML) with the
   constant-volume assumption stated in plain words next to it
   ("volume and liquidity - and therefore the fee rate - stay
   constant on every one of those days... read the day count as an
   arithmetic yardstick, not a forecast"). When no fee tier is
   available the report prints that the estimate is NOT COMPUTED
   because it needs a fee tier - it never divides by a guessed rate.
3. **HTML polish.** `render_html` rewritten: dark masthead, card
   layout, a stat grid for the pool snapshot and the fee estimate,
   full-width striped tables with header shading for the window
   comparison and the IL table, the break-even estimate in a
   highlighted callout box, and the risk section as a visually
   distinct amber card with a heavy left border and a bulleted list.
   "Data by CoinGecko API" attribution kept in the footer.
   `docs/sample-report.html` regenerated from the live run below;
   `docs/sample-output.md` refreshed with the same run.
4. **Tests extended: 21 -> 30, all passing**
   (`python3 -m unittest discover -s tests`, offline, sanitized
   fixtures). New expectations were hand-computed first with
   40-digit decimal arithmetic: break-even for the fixture fee case
   is 17.949192 days ($89.745962 shortfall at $5.00/day; the day
   count is scale-invariant, verified at two position sizes), and
   short-window volatility for closes [100, 110, 99] on 1h candles
   is 0.14189561 per candle / 13.28070136 annualized. One test
   initially asserted the wrong day count for the no-fee fixture
   pool (its volume/reserve differ from the fee fixture); the
   hand-check showed the module was right (44.872981 days at
   $0.20/day) and the test was corrected to the recomputed value.

### Live verification (strengthening round)

Same Meteora SOL/USDC pool
`HTvjzsfX3yU6BUodCjZ5vZkUrAxMDTrBs3CJaq43ashR`, Analyst key,
2 Dec 2026 ~15:31 UTC:

1. `top --limit 5` returned the live top Solana pools again.
2. Default plan run ($1,000 position): snapshot SOL $71.982980,
   liquidity $156,358.17, 24h volume $6,218,905.26. Window
   comparison - main window: 42 x 4h candles, range $67.2592-
   $74.1940, change +2.45%, volatility 0.98%/candle, 45.8%
   annualized; short window: 48 x 1h candles, range $70.1130-
   $74.1940, change +1.44%, volatility 0.55%/candle, 51.9%
   annualized. The two windows telling different stories (calmer
   per-candle moves recently, higher annualized figure because of
   the hourly scaling) is exactly the recent-vs-weekly contrast the
   feature exists to show. Fee tier again NOT EXPOSED, and the
   break-even estimate correctly printed as NOT COMPUTED (needs a
   fee tier).
3. Fee path run with `--fee-tier 0.10` (operator-typed, labeled
   user-supplied): pool fees $6,218.91/day, position $39.77/day,
   APR 1451.73%, and the break-even holding estimate printed -
   the -25% shortfall of $8.97 divided by $39.77/day gives about
   0.2 days of fees, with the constant-volume caveat attached.

Still nothing submitted, no GitHub repo created, no video made.
