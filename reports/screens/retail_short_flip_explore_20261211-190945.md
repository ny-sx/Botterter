# Screen `retail_short_flip` — explore

- version `eee3294375b77650`, family `funding_oi`
- window 2023-12-01 .. 2025-12-10, 176 events on 53 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 191
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: small (retail) accounts that turn majority-short a coin, usually after it rose
- **why_they_lose**: a crowded small-account short with high leverage and tight stops; its stop and liquidation orders are market buys that push the price up, and retail fades trends that persist
- **why_not_arbitraged**: the account ratio is a public but noisy sentiment number most funds ignore; going long a coin that already rose feels late; small coins and small size
- **cost_budget_bps**: HL taker ~15-30 bps round trip + 3 d funding (shorts crowded -> often received); needs > 60 bps
- **kill_rule**: confirm-year mean <= 0 at 3 d, or excess vs market <= 0 in the explore screen

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 193 | 135 | 53 | +54.9 / -41.1 | 46% | 20.0 | +0.0 | +3.75 | -1.78 | 0.0817 | 1/2 | 40% | +46.1 (-0.82) | +71.8 (-1.43) |
| 1440m | fade | 193 | 135 | 53 | -94.8 / -8.9 | 49% | 20.0 | -0.0 | -3.75 | +0.94 | 0.24 | 1/2 | 53% | -46.1 (+0.82) | -77.8 (+1.30) |
| 4320m | follow | 193 | 86 | 53 | +128.9 / -12.3 | 50% | 20.0 | +19.5 | +7.45 | -1.41 | 0.156 | 1/2 | 33% | +56.6 (-0.50) | +145.9 (-1.20) |
| 4320m | fade | 193 | 86 | 53 | -168.8 / -37.7 | 48% | 20.0 | -19.5 | -7.45 | +0.91 | 0.167 | 1/2 | 60% | -56.6 (+0.50) | -151.9 (+1.12) |
| 10080m | follow | 189 | 50 | 53 | -12.8 / -158.8 | 46% | 19.9 | +34.6 | +0.36 | -1.76 | 0.23 | 1/2 | 31% | +116.2 (+0.54) | +4.1 (-1.62) |
| 10080m | fade | 189 | 50 | 53 | -27.0 / +108.8 | 53% | 19.9 | -34.6 | -0.36 | +1.42 | 0.294 | 1/2 | 46% | -116.2 (-0.54) | -10.1 (+1.56) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
