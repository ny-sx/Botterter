# Hyperliquid — venue notes

_Last verified: 2026-12-06. Re-check fees/limits against the official docs before relying on them._

## Costs (base tier; verify current schedule)
- Perp taker ≈ 0.045%, maker ≈ 0.015% (volume tiers & staking discounts reduce these).
- Backtest default: taker 0.045% + slippage model (half-spread + impact from `l2`), maker 0.015% only if the strategy realistically rests orders.

## Funding
- Paid **hourly**. `market_ctx.funding_rate` on HL is the hourly rate; Binance/Bybit report per 8h (or 4h — see `funding_interval_h`).
- Compare venues via annualised rate: `rate / funding_interval_h * 24 * 365`.

## Limits
- Min order notional ≈ $10.
- REST info rate limit: 1200 weight/min/IP (collector budgets 800 to leave room for trading).
- `candleSnapshot` serves only the latest ~5000 bars per interval → our own lake is the long history.

## Live sizing at our capital (changed 2026-12-07)
- Until 2026-12-06 each bot got a fixed $25. With the $10 minimum order, that allowed only 1–2 names.
- Since 2026-12-07 sizing is by **risk budget**: bot capital = 10% × $500 ÷ (OOS max DD, floored at 5%, × 1.5), capped at 150% of $500. Account gross is still capped at 3x, and the -20% / -5% day kill switch still applies.
- Examples: xs_reversal_3d (DD 9%) gets ≈ $370, and all 38 names clear the minimum (sizes $8–10 are rounded up to $10). fade_pump_top2 (DD 72%) would get ≈ $46.
- Details are in the "Live sizing" section of CLAUDE.md.

## Data quirks
- `k`-prefixed coins (kPEPE, kBONK, kSHIB…) are 1000× contracts; mapped to `1000XXX/USDT:USDT` on Binance/Bybit.
- Public trades include `[buyer, seller]` addresses → wallet-level analysis is possible from `trades`.
- Initial WebSocket trade subscription replays recent trades; duplicates are removed by `tid` (query views dedup; compaction dedups on disk).
