# Wiki index

Shared memory for research agents. **Read this first, then grep `wiki/` for your idea before testing it.**
One line per page: `- [title](path) — status — one-line takeaway`. Keep this index short; details live in pages.

## Markets
- [Hyperliquid](markets/hyperliquid.md) — reference — fees, funding, limits, data quirks

## Methods
- [Backtesting & gate](methods/backtesting.md) — reference — timing, costs, WFO, DSR, known biases
- [Scanners](methods/scanners.md) — reference — the 9 scanners, caveats, and the inbox workflow

## Edges (live / paper / candidate)
- [xs_reversal_3d](edges/xs_reversal_3d.md) — paper — 3-day XS reversal. With calibrated costs: OOS +17.9%, SR 1.91, DSR 0.65. **Only +1.08 bps/trade net, very cost-sensitive.** PnL comes from shorting pumped small caps. Deployable since the risk-budget sizing change on 2026-12-07 (≈ $369 bot capital).

## Failed / rejected ideas
- [funding_carry](failed/funding_carry.md) — rejected — directional funding carry, OOS −63.8%, DD −74%. Extreme-funding coins trend against you. A partial-data dry run had looked like +6.6%.
- [xs_funding_carry_neutral](failed/xs_funding_carry_neutral.md) — rejected — dollar-neutral XS funding carry: funding +6.8% eaten by 5% costs, DSR 0.32
- [fade_pump_top2](failed/fade_pump_top2.md) — rejected — short the top-2 winners vs BTC: OOS −15.2%, DSR 0.38, DD −72%. Wins 63% of trades but squeezes kill it; the reversal edge does not survive concentration.
- [tsmom_majors](failed/tsmom_majors.md) — rejected — BTC/ETH time-series momentum: OOS −5.7%, SR −0.04, DSR 0.17. IS +43%, but the best lookback keeps changing, so WFO picks the wrong one.

## Logs
- [Research log](research_log.md) — dated notes per agent run, incl. quick checks that never reached the gate
