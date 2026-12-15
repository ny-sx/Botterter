# Hyperliquid — venue notes

_Last verified: 2026-12-15 (rule constants ledger below). Re-check fees/limits against the official docs before relying on them._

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

## Rule constants ledger (verified 2026-12-15 against the official docs)
The constants are kept dated so a strategy can be re-checked when a rule changes. "Same bot, different venue, different
result" usually comes from these (Qiita botter note series, rules ledger). Re-verify before relying on any of them.
Sources are hyperliquid.gitbook.io/hyperliquid-docs: `trading/funding`, `trading/robust-price-indices`,
`trading/liquidations`, `trading/margining`, `trading/contract-specifications`, `trading/fees`, `trading/order-types`,
and `for-developers/api/tick-and-lot-size`.

| area | constant (2026-12-15) | why it matters to us |
|---|---|---|
| funding formula | F = avg premium + clamp(interest − premium, −0.05 %, +0.05 %), on an 8 h basis and paid 1/8 each hour. The premium is sampled every 5 s and averaged over the hour. | Near-zero premia snap to the interest rate, so funding sits at the baseline most hours. Only premia beyond the clamp band move it. |
| interest component | 0.01 % / 8 h = 0.00125 %/h (≈ 11.6 %/yr paid by longs to shorts) | This is the structural carry. Shorts receive it at a neutral premium. |
| funding cap | 0.5 %/h, the same for all assets | This is the extreme an HL funding signal can reach. |
| premium | (max(impact bid − oracle, 0) − max(oracle − impact ask, 0)) / oracle. Impact notional is $20k for BTC/ETH and $6k for all other assets. HIP-3 perps use mid-of-impact / oracle − 1. | A thin alt's funding reacts to a $6k sweep of its book. |
| funding payment | size × **oracle** × rate | — |
| oracle | Weighted median of CEX spot prices, weighted by liquidity (venues and weights not published), updated by validators about every 3 s | — |
| mark | Median of three inputs: (1) oracle + 150 s EMA of (HL mid − oracle); (2) median of HL best bid, best ask and last trade; (3) weighted median of CEX perp mids (Binance 3, OKX 2, Bybit 2, Gate 1, MEXC 1). If only two inputs exist, a 30 s EMA of input (2) is added. | Mark drives margin, liquidations, TP/SL and uPnL. A single HL book print cannot move it alone. See the 2026-12-15 mark–oracle check below. |
| liquidation | A market order for the full size goes to the book. Positions above $100k send only 20 % first, followed by a 30 s cooldown. The backstop (liquidator vault, part of HLP) takes over below 2/3 of maintenance margin. There is no clearance fee. | Large liquidations reach the book in 20 % steps 30 s apart, so a cascade is spread over minutes, not one print. |
| maintenance margin | Half of the initial margin at max leverage: 1.25 % (40x assets) to 16.7 % (3x). Leverage is checked only on open. | Liquidation price formula is in `trading/liquidations`. |
| order limits | Max market order $30M (max lev ≥ 25), $5M (20–25), $2M (10–20), else $0.5M. Max limit order = 10× those. | — |
| fees (perp, 14 d weighted volume) | Tier 0: taker 0.045 % / maker 0.015 %. Tiers reach 0.024 % / 0 % at > $7B. Maker rebates go to −0.003 %. HYPE staking cuts fees by 5–40 %. | We are tier 0. |
| tick / lot | Price: ≤ 5 significant figures and ≤ 6 − szDecimals decimals (perps). Size: szDecimals. | — |
| TWAP | Slices every 30 s, ±20 % random size, max 3 % slippage per slice, catch-up up to 3× a slice. Runs 5 min–7 d, minimum $100. | A detected TWAP has a fixed 30 s cadence, but its total size and end time are not public (see `event_runtime.md`). |
| OI caps | Not documented on the pages above | Unknown. Check `meta` before relying on new-listing capacity. |

### 2026-12-15 check: mark vs oracle divergence is not an hourly edge
Script `research/chk_hl_mark_oracle.py` (output `.txt`) used HL `market_ctx`, 120 coins, 2026-12-06..12-15. That is only 9 days, so the result is descriptive.
- **Size and duration.** The de-meaned |mark − oracle| is median 0.9 bps on coins with ≥ $50M volume and 2.2 bps on coins below $5M. Coins below $5M exceed 15 bps 7 % of minutes; liquid coins almost never do. The half-life is a median 3.8 min.
- **Hourly test.** At HH:11, |dx| > 15 bps fired 729 times on 36 coins. Fading the perp lost: −0.4 bps at 1 h, −38 bps mean (median +20) at 4 h, t_day −1.1. Over the same windows the oracle moved toward the old mark: +8.6 bps at 1 h, +43 bps at 4 h.
- **Reading.** The HL perp leads and the oracle (spot) follows. This matches the dead Binance `premium_dislocation` result. It is not a stale-quote edge: the HL oracle is a 3 s CEX median, not a threshold oracle.

## HIP-3 builder dexes (recorded since 2026-12-15, not traded)
- **What they are.** Builders deploy their own perp dexes on HyperCore. Coins are named `dex:COIN`, for example `xyz:TSLA`. Each dex sets its own oracle updater, funding multipliers and interest rates, OI caps and fee scale, and its premium is mid-of-impact / oracle − 1.
- **Size on 2026-12-15.** There are 10 dexes with 347 assets.
  - `xyz` (equities, indices, metals) carries ~$3.2B of the ~$3.3B day volume, and its 156 assets include SP500, NVDA and SILVER.
  - `io` has $76M and `para` $4M. The other dexes are nearly idle.
- **Data.** Rows sit under `exchange = 'hip3'` in `market_ctx` (5 min), `universe` (hourly) and `l2` (the 10 largest assets plus listings under 7 days old). Dex metadata is in `data/hip3_dexs.json`. There are no candles or trades.
- **Caveats.** The builder controls the oracle and can halt or settle a market. US-equity perps trade 24/7 while their oracle follows the underlying's hours. Treat a mark–oracle gap outside market hours as a feature of the oracle, not an edge.
- **Why record it.** Thin books and frequent new markets make this the "nobody is here yet" venue (edge report). Qiita's HL maker markouts were positive only on thin HIP-3 books.

## Data quirks
- `k`-prefixed coins (kPEPE, kBONK, kSHIB…) are 1000× contracts; mapped to `1000XXX/USDT:USDT` on Binance/Bybit.
- Public trades include `[buyer, seller]` addresses → wallet-level analysis is possible from `trades`.
- Initial WebSocket trade subscription replays recent trades; duplicates are removed by `tid` (query views dedup; compaction dedups on disk).
