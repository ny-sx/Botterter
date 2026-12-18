"""Dataset schemas. Every dataset is stored as data/<dataset>/exchange=<ex>/date=<YYYY-MM-DD>/*.parquet.

All timestamps are int64 epoch milliseconds (UTC). `symbol` is the canonical coin name
(Hyperliquid naming, e.g. "BTC", "kPEPE"); exchange-native symbols are mapped via adapters.symbols.
"""
from __future__ import annotations

import pyarrow as pa

_CANDLE_SCHEMA = pa.schema([
    ("ts", pa.int64()),
    ("symbol", pa.string()),
    ("open", pa.float64()),
    ("high", pa.float64()),
    ("low", pa.float64()),
    ("close", pa.float64()),
    ("volume", pa.float64()),      # base units
    ("trades", pa.int64()),        # nullable (not all venues report)
])

SCHEMAS: dict[str, pa.Schema] = {
    # closed 1h bars (long history: HL serves ~5000 bars ≈ 200 days)
    "candles_1h": _CANDLE_SCHEMA,
    # closed OHLCV bars; ts = bar open time
    "candles": pa.schema([
        ("ts", pa.int64()),
        ("symbol", pa.string()),
        ("open", pa.float64()),
        ("high", pa.float64()),
        ("low", pa.float64()),
        ("close", pa.float64()),
        ("volume", pa.float64()),      # base units
        ("trades", pa.int64()),        # nullable (not all venues report)
    ]),
    # settled funding payments (history; rate per interval as reported by venue)
    "funding": pa.schema([
        ("ts", pa.int64()),            # settlement time
        ("symbol", pa.string()),
        ("rate", pa.float64()),
        ("interval_h", pa.float64()),
        ("premium", pa.float64()),     # nullable
    ]),
    # perp context snapshots: funding / OI / prices
    "market_ctx": pa.schema([
        ("ts", pa.int64()),
        ("symbol", pa.string()),
        ("mark", pa.float64()),
        ("index", pa.float64()),       # oracle / index price
        ("mid", pa.float64()),
        ("funding_rate", pa.float64()),  # rate per funding interval, as reported by venue
        ("funding_interval_h", pa.float64()),
        ("open_interest", pa.float64()),      # base units
        ("open_interest_usd", pa.float64()),
        ("premium", pa.float64()),
        ("day_volume_usd", pa.float64()),
    ]),
    # Hyperliquid public trades (includes both counterparties' addresses)
    "trades": pa.schema([
        ("ts", pa.int64()),
        ("symbol", pa.string()),
        ("side", pa.string()),         # 'B' = taker bought, 'A' = taker sold
        ("px", pa.float64()),
        ("sz", pa.float64()),
        ("tid", pa.int64()),
        ("hash", pa.string()),
        ("buyer", pa.string()),
        ("seller", pa.string()),
    ]),
    # sampled L2 book snapshots, one row per level
    "l2": pa.schema([
        ("ts", pa.int64()),
        ("symbol", pa.string()),
        ("side", pa.string()),         # 'bid' / 'ask'
        ("level", pa.int16()),
        ("px", pa.float64()),
        ("sz", pa.float64()),
        ("n", pa.int32()),
    ]),
    # point-in-time universe: one row per HL asset per universe refresh (hourly), delisted ones included
    "universe": pa.schema([
        ("ts", pa.int64()),
        ("symbol", pa.string()),
        ("day_volume_usd", pa.float64()),
        ("mark", pa.float64()),
        ("is_delisted", pa.bool_()),
        ("in_universe", pa.bool_()),
    ]),
    # large HL accounts' positions (clearinghouseState): who holds what, at which leverage / liquidation price
    "positions": pa.schema([
        ("ts", pa.int64()),
        ("address", pa.string()),
        ("symbol", pa.string()),
        ("szi", pa.float64()),               # signed size (base units)
        ("entry_px", pa.float64()),
        ("position_value", pa.float64()),    # USD
        ("liquidation_px", pa.float64()),    # nullable (cross margin may have none)
        ("leverage", pa.float64()),
        ("unrealized_pnl", pa.float64()),
        ("account_value", pa.float64()),
    ]),
    # (2026-12-18, human decision: venue-rule research VR4) per-asset venue limits, one row per HL asset per poll:
    # whether the asset is at its open-interest cap (info `perpsAtOpenInterestCap`: orders that raise OI are
    # rejected) and its max leverage / margin mode from `meta` (a cut raises margin on the next modify)
    "venue_limits": pa.schema([
        ("ts", pa.int64()),
        ("symbol", pa.string()),
        ("max_leverage", pa.float64()),
        ("oi_capped", pa.bool_()),
        ("only_isolated", pa.bool_()),
        ("is_delisted", pa.bool_()),
    ]),
    # (2026-12-18, MT5 domain stage 1, src/botterter/fx) exchange = the bridge (one MT5 account, e.g. xm_std_demo);
    # symbol = canonical name (account-type suffix dropped). Times converted from the MT5 server clock to UTC.
    # bid / ask of every selected symbol, written only when its tick changed (ts = the tick's time)
    "fx_quotes": pa.schema([
        ("ts", pa.int64()),
        ("symbol", pa.string()),
        ("bid", pa.float64()),
        ("ask", pa.float64()),
    ]),
    # the broker's bars (bid prices, MT5 convention); ts = bar open (D1 opens at the server's midnight = 21:00 /
    # 22:00 UTC the evening before); spread = the bar's spread in points as MT5 reports it
    "fx_bars": pa.schema([
        ("ts", pa.int64()),
        ("symbol", pa.string()),
        ("tf", pa.string()),
        ("open", pa.float64()),
        ("high", pa.float64()),
        ("low", pa.float64()),
        ("close", pa.float64()),
        ("tick_volume", pa.int64()),
        ("spread", pa.int64()),
        ("real_volume", pa.int64()),
    ]),
    # point-in-time contract specs per symbol: swaps change often, margin per lot gives the instrument's leverage
    # (leverage = notional_1lot / margin_1lot, both in the account currency at `price`)
    "fx_symbols": pa.schema([
        ("ts", pa.int64()),
        ("symbol", pa.string()),
        ("mt5_symbol", pa.string()),
        ("asset_class", pa.string()),
        ("path", pa.string()),
        ("description", pa.string()),
        ("currency_base", pa.string()),
        ("currency_profit", pa.string()),
        ("currency_margin", pa.string()),
        ("calc_mode", pa.int64()),
        ("trade_mode", pa.int64()),
        ("digits", pa.int64()),
        ("point", pa.float64()),
        ("contract_size", pa.float64()),
        ("volume_min", pa.float64()),
        ("volume_max", pa.float64()),
        ("volume_step", pa.float64()),
        ("swap_mode", pa.int64()),
        ("swap_long", pa.float64()),
        ("swap_short", pa.float64()),
        ("swap_3day", pa.int64()),           # weekday of the triple swap (0 = Sunday ... 3 = Wednesday)
        ("stops_level", pa.int64()),
        ("filling_mode", pa.int64()),
        ("spread_points", pa.int64()),       # current spread when the snapshot was taken
        ("spread_float", pa.bool_()),
        ("price", pa.float64()),
        ("margin_1lot", pa.float64()),
        ("notional_1lot", pa.float64()),
        ("leverage", pa.float64()),
        ("account_currency", pa.string()),
        ("account_leverage", pa.float64()),
    ]),
}

# columns that identify a unique row (used for dedup during compaction); None = no dedup
DEDUP_KEYS: dict[str, list[str] | None] = {
    "candles": ["symbol", "ts"],
    "candles_1h": ["symbol", "ts"],
    "funding": ["symbol", "ts"],
    "market_ctx": ["symbol", "ts"],
    "trades": ["symbol", "tid"],
    "l2": None,
    "universe": ["symbol", "ts"],
    "positions": ["address", "symbol", "ts"],
    "venue_limits": ["symbol", "ts"],
    "fx_quotes": ["symbol", "ts"],
    "fx_bars": ["symbol", "tf", "ts"],
    "fx_symbols": ["symbol", "ts"],
}
