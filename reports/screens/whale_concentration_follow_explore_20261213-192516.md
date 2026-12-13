# Screen `whale_concentration_follow` — explore

- version `f79f904c6d3a4ba7`, family `funding_oi`
- window 2023-12-01 .. 2025-12-12, 353 events on 63 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 288
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: Retail and medium accounts that take the other side of a few large top-20% accounts loading one side with size (visible as top_ls_positions moving away from top_ls_accounts).
- **why_they_lose**: The large accounts trade on information or inventory knowledge (project-linked wallets, market makers, funds); the crowd trades on price and does not read the size/count split.
- **why_not_arbitraged**: The ratio split is a noisy 5-minute public metric that few read as a pair; the edge is small per coin and the coins are mid-caps where large funds cannot scale it.
- **cost_budget_bps**: HL taker round trip ~10-25 bps on these coins plus funding; the 1-day gross must exceed ~30 bps to matter.
- **kill_rule**: Forward HL net <= 0 over 100 events, or Binance stops publishing the top-trader position ratio.

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 386 | 207 | 63 | -24.0 / -22.2 | 46% | 18.6 | +0.0 | -0.29 | +0.27 | 0.13 | 1/2 | 44% | +14.5 (+0.95) | -8.4 (+1.18) |
| 240m | fade | 386 | 207 | 63 | -13.2 / -15.3 | 47% | 18.6 | -0.0 | +0.29 | -2.43 | 0.0404 | 0/2 | 49% | -14.5 (-0.95) | +2.4 (-1.53) |
| 1440m | follow | 386 | 207 | 63 | -28.8 / -17.4 | 49% | 18.6 | +0.0 | -0.55 | +0.09 | 0.219 | 0/2 | 44% | +29.1 (+0.81) | -13.1 (+0.52) |
| 1440m | fade | 386 | 207 | 63 | -8.5 / -28.3 | 48% | 18.6 | -0.0 | +0.55 | -1.13 | 0.0575 | 1/2 | 51% | -29.1 (-0.81) | +7.1 (-0.69) |
| 4320m | follow | 385 | 109 | 63 | -162.4 / -78.1 | 46% | 18.6 | +5.2 | -7.72 | -1.23 | 0.128 | 0/2 | 28% | -7.9 (+0.05) | -146.8 (-1.03) |
| 4320m | fade | 385 | 109 | 63 | +125.2 / +43.2 | 52% | 18.6 | -5.2 | +7.72 | +0.77 | 0.188 | 2/2 | 72% | +7.9 (-0.05) | +140.8 (+0.96) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
