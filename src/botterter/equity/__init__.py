"""moomoo証券 domain: Japanese and US equities through the moomoo OpenAPI (added 2026-12-15).

botterter runs two domains side by side, each with its own data, money limits and (later) runtime:
- HL: Hyperliquid perps (everything outside this package).
- moomoo: US stocks and ETFs (this package, config/moomoo.yaml, config/moomoo_risk_limits.yaml). JP is supported by
  the code but disabled in config (human decision 2026-12-15: no OpenAPI quote rights for JP stocks).
They share the lake, DuckDB, wiki, statistics and Discord, never money limits, gate trials or processes.

Stages (human decision 2026-12-15: build stage 1 first, judge whether equities offer testable edges, then go on):
1. data (this): OpenD -> eq_klines (1d, 60m), eq_universe snapshots, eq_calendar, usdjpy. No order code exists here.
2. research: equity screen + gate with an equity cost model (fees, FX cost, borrow, overnight gaps).
3. paper on moomoo's simulated account.  4. live within capital_jpy after Discord approval.

Nothing in this package may import moomoo's trade contexts until stage 3 (tests/test_equity_moomoo.py checks it).
"""
