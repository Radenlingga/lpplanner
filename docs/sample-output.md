# Sample output (live run, 2 Dec 2026)

Produced by LPPlanner against the live CoinGecko API (Analyst key) on
2 Dec 2026, 15:31 UTC. Pool: SOL / USDC on Meteora (Solana),
`HTvjzsfX3yU6BUodCjZ5vZkUrAxMDTrBs3CJaq43ashR`. Market numbers move;
your run will differ. Data by CoinGecko API.

## Top pools (`python3 -m lpplanner top --limit 5`)

```
Top Solana pools by 24h volume (Data by CoinGecko API)
  #  Pool                         DEX                    24h volume        Liquidity  Address
  1  BRK.Bx / SOL                 meteora               $11,667,542          $52,012  Bxmqw98rbnVUBX4FdzqZVY1HiYwsomh2oek93dkHeers
  2  CLAUDIA / SOL                pumpswap              $11,443,614          $582,920  Fe7bpDYCs74GqiCUF14HwgUMToPKV1d9mDYVX5BTohFr
  3  BRK.Bx / SOL                 meteora                $10,007,936          $38,945  9heAJ37E1MGBKUmSGXkXrj7N745RjFHB6ND2SeXnNVwC
  4  SOL / USDC                   pancakeswap-v3-s       $8,628,362          $2,359,727  DJNtGuBGEQiUCWE8F981M2C3ZghZt2XLD8f2sQdZ6rsZ
  5  Warren / BRK.Bx              raydium                $7,250,786          $80,372  3xwCGDWimy9xYBiWBbjwfhsSMsVbVdGMFeapBBbve391
```

## Plan report

Command:

```
python3 -m lpplanner plan HTvjzsfX3yU6BUodCjZ5vZkUrAxMDTrBs3CJaq43ashR \
    --days 7 --candle-hours 4 --position 1000 --html docs/sample-report.html
```

Output:

```
========================================================================
LPPlanner report - SOL / USDC
Pool:    HTvjzsfX3yU6BUodCjZ5vZkUrAxMDTrBs3CJaq43ashR (Solana)
DEX:     meteora
Created: 2026-05-01T00:00:00Z
Generated: 2026-12-02 15:31 UTC | Data by CoinGecko API
========================================================================

POOL SNAPSHOT (from CoinGecko API)
  Base token price:  $71.982980 (SOL)
  Quote token price: $1.001043 (USDC)
  Liquidity (reserve): $156,358.17
  Volume: 1h $408,979.20 | 6h $1,967,188.46 | 24h $6,218,905.26
  Price change 24h: -1.80%
  Transactions 24h: 51262 buys / 45657 sells

WINDOW ANALYSIS (4h candles, base token USD price)
  Candles: 42 (4h each)
  Close: first $70.297863 -> last $72.021002 (+2.45%)
  Observed range: low $67.259205 - high $74.193998
  Traded volume inside window: $33,895,979.58
  Volatility per 4h candle: 0.98% (stdev of 41 log returns)
  Annualized volatility (square-root-of-time estimate): 45.8%

WINDOW COMPARISON (same formulas, both windows, base token USD price)
  Window                              | Candles | Observed range            | Change  | Vol/candle | Annualized vol
  Main window (168h span, 4h candles)  |      42 | $67.2592 - $74.1940        |  +2.45% |      0.98% |      45.8%
  Short window (last 48h, 1h candles)  |      48 | $70.1130 - $74.1940        |  +1.44% |      0.55% |      51.9%
  The short window is the last 48h of hourly candles (recent
  behaviour); the main window is the full weekly picture above.

FEE EARNINGS ESTIMATE (position $1,000.00, horizon 30 days)
  Fee tier: NOT EXPOSED by the CoinGecko API for this pool.
  Fee earnings are therefore not estimated. Re-run with
  --fee-tier <percent> using the fee tier from the DEX itself
  if you want an estimate based on that tier.
  Break-even holding estimate: NOT COMPUTED - this estimate needs
  a fee tier, and no fee tier is available for this pool.

IMPERMANENT LOSS TABLE (position $1,000.00, full-range constant-product model)
  Price move | IL % | LP value | Hold value | Fees needed to break even
    -50%     | -5.72% | $707.11 | $750.00 | $42.89
    -25%     | -1.03% | $866.03 | $875.00 | $8.97
    -10%     | -0.14% | $948.68 | $950.00 | $1.32
    +10%     | -0.11% | $1,048.81 | $1,050.00 | $1.19
    +25%     | -0.62% | $1,118.03 | $1,125.00 | $6.97
    +50%     | -2.02% | $1,224.74 | $1,250.00 | $25.26

RISKS, PLAINLY
  - Impermanent loss: if the base token price moves, an LP position
    is worth less than holding. The table above quantifies it for a
    full-range constant-product pool. Concentrated-liquidity pools
    (Raydium CLMM, Orca Whirlpools, Meteora DLMM) concentrate this
    effect inside your chosen range and can lose more, faster; a
    position whose range is left behind earns no fees at all.
  - Volatility: the annualized figure assumes returns are
    independent over time. Crypto returns cluster, so real risk
    over short windows can be higher.
  - Fee estimates assume today's volume and liquidity persist.
    Volume usually falls after spikes; treat the APR as an upper
    bound, not a promise. This report shows no profit guarantee.
  - Smart-contract and platform risk: pool contracts and the DEX
    itself can be exploited or paused. This tool does not audit them.
  - Liquidity risk: reserves shown are a snapshot. If liquidity
    leaves, your share of a smaller pool and your exit price change.
  - This is a planning estimate from public market data, not
    financial advice and not an execution tool. Nothing is signed
    or sent on-chain.

INPUTS (traceability)
  CoinGecko API onchain endpoints: networks/solana/pools/HTvjzsfX3yU6BUodCjZ5vZkUrAxMDTrBs3CJaq43ashR
  and .../ohlcv with 4h candles (main window) and 1h candles (short window, last 48h); snapshot values above
  are copied from the API response, computed values name their formula.
Data by CoinGecko API
```

## Fee section with an operator-supplied tier (illustrative)

The CoinGecko API response for this pool contains no fee-tier field
(verified live for Meteora, Orca, Raydium and PumpSwap pools on
2 Dec 2026), so LPPlanner does not invent one. Re-running the same
command with `--fee-tier 0.10` - an illustrative tier typed in by the
operator, NOT a value from the API and NOT a claim about this pool's
actual fee - produces:

```
FEE EARNINGS ESTIMATE (position $1,000.00, horizon 30 days)
  Fee tier: 0.1% (source: user-supplied via --fee-tier)
  Pool fees per day (24h volume x fee tier): $6,218.91
  Your share of pool liquidity: 0.6396%
  Estimated fees to your position: $39.77/day
  Estimated fees over 30 days: $1,193.20
  Implied fee APR (linear, not compounded): 1451.73%
  Assumption: 24h volume and total liquidity stay constant.
  Real volume varies, so real fees will differ.
  Break-even holding estimate (price move -25%): the position
  trails holding by $8.97; at the estimated fee rate
  of $39.77/day, about 0.2 days of fees
  would offset that gap. This assumes volume and liquidity - and
  therefore the fee rate - stay constant on every one of those
  days. Real volume varies, so read the day count as an arithmetic
  yardstick, not a forecast.
```

The very high implied APR is what the arithmetic honestly gives for a
pool with $6.2M of daily volume against only $156K of liquidity; the
report's constant-volume assumption and risk notes are there precisely
so this number is read as an upper bound, not a promise. The break-even
day count (about 0.2 days here) inherits that same assumption: it is
the IL shortfall divided by the daily fee rate, nothing more.

A static HTML version of the report is in `docs/sample-report.html`
(open it in a browser; it is the `--html` output of the run above).
