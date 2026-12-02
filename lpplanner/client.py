"""CoinGecko API client for Solana on-chain pool data (stdlib only).

Uses the CoinGecko on-chain endpoints (GeckoTerminal data served through
the CoinGecko API):

  GET /onchain/networks/solana/pools/{pool_address}?include=base_token,quote_token,dex
  GET /onchain/networks/solana/pools/{pool_address}/ohlcv/{timeframe}
  GET /onchain/networks/solana/pools

The parsing helpers (parse_pool, parse_ohlcv, parse_pool_list) are pure
functions so they can be unit-tested against sanitized fixtures without
any network access or API key.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

NETWORK = "solana"

PRO_BASE = "https://pro-api.coingecko.com/api/v3"
DEMO_BASE = "https://api.coingecko.com/api/v3"


class ApiError(Exception):
    """Raised when the CoinGecko API returns an error or bad payload."""


def _f(value):
    """Convert an API numeric (often a string) to float, else None."""
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_pool(payload: dict) -> dict:
    """Normalize a single-pool API response into a plain dict of numbers."""
    data = payload.get("data") or {}
    attrs = data.get("attributes") or {}
    rels = data.get("relationships") or {}

    included = {}
    for item in payload.get("included") or []:
        included[item.get("id")] = (item.get("attributes") or {})

    def token_symbol(rel_name):
        rel = (rels.get(rel_name) or {}).get("data") or {}
        token = included.get(rel.get("id")) or {}
        return token.get("symbol")

    name = attrs.get("name") or ""
    name_parts = [p.strip() for p in name.split("/")]
    base_symbol = token_symbol("base_token") or (name_parts[0] if name_parts else None)
    quote_symbol = token_symbol("quote_token") or (
        name_parts[1] if len(name_parts) > 1 else None
    )

    dex_rel = (rels.get("dex") or {}).get("data") or {}
    dex_id = dex_rel.get("id")

    volume = attrs.get("volume_usd") or {}
    change = attrs.get("price_change_percentage") or {}
    txns = (attrs.get("transactions") or {}).get("h24") or {}

    return {
        "address": attrs.get("address"),
        "name": name or None,
        "dex_id": dex_id,
        "base_symbol": base_symbol,
        "quote_symbol": quote_symbol,
        "created_at": attrs.get("pool_created_at"),
        "base_price_usd": _f(attrs.get("base_token_price_usd")),
        "quote_price_usd": _f(attrs.get("quote_token_price_usd")),
        "reserve_usd": _f(attrs.get("reserve_in_usd")),
        "volume_usd": {k: _f(volume.get(k)) for k in ("m5", "h1", "h6", "h24")},
        "price_change_pct": {k: _f(change.get(k)) for k in ("m5", "h1", "h6", "h24")},
        "txns_h24": {"buys": txns.get("buys"), "sells": txns.get("sells")},
        # Present only for some pools/DEXes. None means: the API did not
        # expose a fee tier for this pool, and callers must say so rather
        # than guess one.
        "pool_fee_percentage": _f(attrs.get("pool_fee_percentage")),
    }


def parse_pool_list(payload: dict) -> list:
    """Normalize the network pool-list response (top pools)."""
    pools = []
    for item in payload.get("data") or []:
        sub = {"data": item, "included": payload.get("included") or []}
        pools.append(parse_pool(sub))
    return pools


def parse_ohlcv(payload: dict) -> list:
    """Normalize an OHLCV response into candles sorted oldest-first.

    Each candle: {"ts", "open", "high", "low", "close", "volume"} with the
    price of the pool's base token in USD (currency=usd requested).
    """
    attrs = (payload.get("data") or {}).get("attributes") or {}
    candles = []
    for row in attrs.get("ohlcv_list") or []:
        if len(row) < 6:
            continue
        ts, o, h, l, c, v = row[:6]
        candles.append(
            {
                "ts": int(ts),
                "open": float(o),
                "high": float(h),
                "low": float(l),
                "close": float(c),
                "volume": float(v),
            }
        )
    candles.sort(key=lambda c: c["ts"])
    return candles


class CoinGeckoClient:
    """Minimal CoinGecko API client (urllib, no third-party packages)."""

    def __init__(self, api_key=None, plan="pro", base_url=None, timeout=30):
        plan = (plan or "pro").lower()
        if base_url:
            self.base_url = base_url.rstrip("/")
        elif plan == "demo":
            self.base_url = DEMO_BASE
        else:
            self.base_url = PRO_BASE
        self.api_key = api_key
        self.key_header = "x-cg-demo-api-key" if plan == "demo" else "x-cg-pro-api-key"
        self.timeout = timeout

    def _get(self, path: str, params: dict | None = None) -> dict:
        url = self.base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"User-Agent": "lpplanner/0.1"})
        if self.api_key:
            req.add_header(self.key_header, self.api_key)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:300]
            raise ApiError(f"CoinGecko API HTTP {exc.code} for {path}: {body}") from exc
        except urllib.error.URLError as exc:
            raise ApiError(f"CoinGecko API request failed for {path}: {exc.reason}") from exc

    def get_pool(self, pool_address: str) -> dict:
        payload = self._get(
            f"/onchain/networks/{NETWORK}/pools/{pool_address}",
            {"include": "base_token,quote_token,dex"},
        )
        pool = parse_pool(payload)
        if not pool["address"]:
            raise ApiError(f"Pool {pool_address} not found on {NETWORK}")
        return pool

    def get_top_pools(self, limit: int = 10) -> list:
        payload = self._get(
            f"/onchain/networks/{NETWORK}/pools",
            {"include": "base_token,quote_token,dex", "page": 1},
        )
        pools = parse_pool_list(payload)
        # Do not trust list order: sort by 24h volume ourselves.
        pools.sort(key=lambda p: (p["volume_usd"].get("h24") or 0.0), reverse=True)
        return pools[:limit]

    def get_ohlcv(self, pool_address: str, candle_hours: int, limit: int) -> list:
        if candle_hours == 1:
            timeframe, aggregate = "hour", 1
        elif candle_hours in (4, 12):
            timeframe, aggregate = "hour", candle_hours
        elif candle_hours == 24:
            timeframe, aggregate = "day", 1
        else:
            raise ValueError("candle_hours must be one of 1, 4, 12, 24")
        payload = self._get(
            f"/onchain/networks/{NETWORK}/pools/{pool_address}/ohlcv/{timeframe}",
            {"aggregate": aggregate, "limit": limit, "currency": "usd"},
        )
        return parse_ohlcv(payload)
