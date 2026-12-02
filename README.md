# LPPlanner

A liquidity-provider (LP) position planner for Solana DEX pools -
Raydium, Orca, Meteora and any other Solana pool indexed by the
CoinGecko API (GeckoTerminal data). Built for the Superteam Long Tail
hackathon, track **Trading & Financial Markets with CoinGecko Data**.

Give LPPlanner a Solana pool address (or pick one from the live top
pools list) and it produces an honest planning report:

- Pool snapshot: prices, liquidity, 24h volume, transaction counts
- Two-window analysis from historical OHLCV: a main window (default
  7 days of 4h candles) and a short window (default the last 48h of
  hourly candles), with volatility (per-candle and annualized) and
  observed price range shown side by side, so the plan reflects both
  recent and weekly behaviour
- Fee earnings estimate from pool volume and fee tier - only when the
  fee tier is actually known (see the honesty rule below)
- A break-even holding estimate: how many days of fees at the current
  estimated rate would offset the impermanent loss of a -25% price
  move, with the constant-volume assumption stated next to it - only
  when a fee tier is known; otherwise the report says the estimate
  needs a fee tier
- Impermanent-loss table for price moves of +/-10%, +/-25% and +/-50%,
  including the fees a position must earn to break even with holding
- The risks, stated plainly, in every report

**Honesty rule:** every number in the report is either copied from the
CoinGecko API response or computed from those values with the formula
named next to it. Where the API does not expose a value - in practice,
the exact fee tier of most Solana pools - the report says so and does
not estimate, instead of inventing a number. You may supply a tier you
verified on the DEX yourself with `--fee-tier`; the report then labels
it as user-supplied.

LPPlanner is a planning tool. It does not trade, sign, or send anything
on-chain, and its output is not financial advice.

Data by CoinGecko API.

## Screenshots

From the live run documented in
[docs/sample-output.md](docs/sample-output.md) (SOL / USDC pool on
Meteora, 2 Dec 2026):

![Pool snapshot](docs/images/terminal-snapshot.png)

*Pool snapshot: base and quote prices, liquidity, volume and
transaction counts, copied from the CoinGecko API response.*

![Window analysis and two-window comparison](docs/images/terminal-windows.png)

*Window analysis and the two-window comparison: the 7-day main window
(4h candles) next to the last 48 hours (1h candles), same formulas on
both sides.*

![Fee section and impermanent-loss table](docs/images/terminal-il-table.png)

*The fee section states plainly that the API does not expose this
pool's fee tier, so no fee earnings are estimated; below it, the
impermanent-loss table for a $1,000 position, including the fees
needed to break even with holding.*

## Setup

Requirements: Python 3.10 or newer. No third-party packages - the
Python standard library only, nothing to pip install.

1. Get a CoinGecko API key (the free Analyst key from the Long Tail
   builder claim form works, as does any CoinGecko Pro or Demo key).
2. Copy the environment template and add your key:

   ```
   cp .env.example .env
   # edit .env and set COINGECKO_API_KEY
   ```

   Never commit your real key. A leaked key disqualifies the entry.
3. Run from the repository root (so the `lpplanner` package and the
   local `.env` are found).

## Usage

List the top Solana pools by 24h volume:

```
python3 -m lpplanner top --limit 10
```

Build a planning report for one pool:

```
python3 -m lpplanner plan <POOL_ADDRESS> \
    --days 7 --candle-hours 4 --position 1000 \
    --html report.html
```

Options for `plan`:

| Option | Meaning | Default |
| --- | --- | --- |
| `--days` | Main OHLCV window length in days | 7 |
| `--candle-hours` | Main window candle size: 1, 4, 12 or 24 hours | 4 |
| `--short-hours` | Short window length in hours (always hourly candles) | 48 |
| `--no-short-window` | Skip the short window (one less API call) | off |
| `--position` | Hypothetical position size in USD | 1000 |
| `--fee-tier` | Fee tier in percent, user-supplied and labeled as such | API value if exposed, else none |
| `--horizon-days` | Fee-estimate horizon in days | 30 |
| `--html FILE` | Also write a static HTML version of the report | off |
| `--json` | Print the report data as JSON | off |

Sample output from a live run is in
[docs/sample-output.md](docs/sample-output.md), and the static HTML
report from that run is [docs/sample-report.html](docs/sample-report.html)
(open it in a browser - it doubles as the project's visual demo).

## How CoinGecko API is used

LPPlanner is built entirely on the CoinGecko API's on-chain endpoints
(the GeckoTerminal dataset served through the CoinGecko API), called
with the key in the `x-cg-pro-api-key` header (Analyst/Pro) or
`x-cg-demo-api-key` header (Demo):

- `GET /onchain/networks/solana/pools` - discovers the top Solana
  pools; LPPlanner re-sorts by 24h USD volume itself rather than
  trusting list order.
- `GET /onchain/networks/solana/pools/{pool_address}?include=base_token,quote_token,dex`
  - pool snapshot: base/quote USD prices, reserve (liquidity) in USD,
  volume and price change over 5m/1h/6h/24h, buy/sell counts, DEX and
  token identities, pool creation time.
- `GET /onchain/networks/solana/pools/{pool_address}/ohlcv/{timeframe}`
  with `aggregate`, `limit` and `currency=usd` - historical OHLCV
  candles used for the price-range and volatility analysis. Called
  twice per report: once for the main window (default 4h candles over
  7 days) and once for the short window (1h candles over the last
  48h), unless `--no-short-window` is given.

All computation (volatility, impermanent loss, fee estimates) happens
locally from those responses; no other data source is used. Every
report carries the "Data by CoinGecko API" attribution.

One finding from building this: the on-chain pool response currently
exposes no fee-tier field for Solana pools (checked live against
Meteora, Orca, Raydium and PumpSwap pools). LPPlanner reads
`pool_fee_percentage` when a response does contain it, and otherwise
reports the fee tier as not exposed rather than guessing - see
`docs/sample-output.md`.

## How Solana is used

- Pools are Solana DEX pools, addressed by their Solana pool/program
  account addresses; the network segment of every API call is
  `solana`.
- The DEXes covered are Solana-native: Raydium, Orca, Meteora,
  PumpSwap, PancakeSwap v3 on Solana, and any other Solana DEX the
  CoinGecko API indexes.
- The volatility, range, fee and impermanent-loss analysis is computed
  on the on-chain trading history of those Solana pools (their OHLCV),
  and the risk section addresses Solana DEX specifics, in particular
  concentrated liquidity on Raydium CLMM, Orca Whirlpools and Meteora
  DLMM.
- LPPlanner is read-only: it connects no wallet and signs or sends no
  transaction. Reading Solana on-chain data through the CoinGecko API
  is the Solana integration; nothing needs to be deployed.

## The math

- Volatility: sample standard deviation (n-1) of per-candle log
  returns of the base-token USD close; annualized by the
  square-root-of-time rule, sqrt(365 * 24 / candle_hours). The
  independence assumption is flagged in the report.
- Impermanent loss: full-range constant-product model,
  IL(r) = 2*sqrt(r)/(1+r) - 1 for price ratio r. LP value scales with
  sqrt(r); holding the initial 50/50 assets scales with (1+r)/2. The
  report states that concentrated-liquidity positions deviate from
  this model (more IL inside a narrow range, no fees out of range).
- Fee estimate: pool daily fees = 24h volume x fee tier; a position
  earns position/liquidity of that; APR is the daily rate annualized
  linearly. The constant-volume, constant-liquidity assumption is
  printed with the estimate.
- Break-even holding estimate: days = IL shortfall at a -25% move /
  estimated position fees per day. It inherits the fee estimate's
  constant-volume assumption, which the report states in plain words
  next to the number; with no known fee tier it is not computed.

## Tests

Automated tests use only sanitized fixtures (fake addresses, no key,
no network). The impermanent-loss and volatility expectations were
computed by hand with high-precision decimal arithmetic before the
tests were written, and the fee test uses round numbers checkable by
mental arithmetic ($1M volume, 0.25% fee, $5M reserve, $10K position
-> $5.00/day, 18.25% APR).

Run from the repository root:

```
python3 -m unittest discover -s tests
```

30 tests, all passing (see BUILD-LOG.md). The dual-window and
break-even tests use the same hand-computed discipline: short-window
volatility for closes [100, 110, 99] on hourly candles is 0.14189561
per candle and 13.28070136 annualized, and the break-even day count
for the fixture fee case ($89.745962 shortfall at $5.00/day) is
17.949192 days.

## Limitations

- Fee tiers are usually not exposed by the API for Solana pools, so
  fee estimates need a user-supplied tier in most cases.
- The IL model is the full-range constant-product approximation;
  concentrated-liquidity positions need range-aware math, which the
  report flags but does not yet compute.
- OHLCV history per request is capped at 1000 candles by the API.
- Volatility annualization assumes independent returns.

## License

MIT. Data by CoinGecko API.
