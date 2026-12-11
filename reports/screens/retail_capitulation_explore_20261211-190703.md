# Screen `retail_capitulation` — explore

- version `f8ab75bff0f7741c`, family `funding_oi`
- window 2023-12-01 .. 2025-12-10, 159 events on 60 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 189
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: small long accounts liquidated or capitulating in a coin-specific drop (account ratio -20 %)
- **why_they_lose**: forced or panicked, price-insensitive selling concentrated in hours; the concession reverts once the small-account supply is gone
- **why_not_arbitraged**: buying a coin that just fell 10 % on its own looks like catching bad news; rare events in small coins, small capacity
- **cost_budget_bps**: HL taker ~15-30 bps round trip + 3 d funding; needs > 60 bps
- **kill_rule**: confirm-year mean <= 0 at 3 d, or excess vs market <= 0 in the explore screen

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 239 | 86 | 60 | +209.6 / +205.9 | 65% | 20.4 | +0.0 | +11.27 | -1.10 | 0.128 | 2/2 | 79% | +11.0 (-1.01) | +227.0 (-0.94) |
| 1440m | fade | 239 | 86 | 60 | -250.5 / -241.1 | 34% | 20.4 | -0.0 | -11.27 | +0.72 | 0.266 | 0/2 | 12% | -11.0 (+1.01) | -233.0 (+0.89) |
| 4320m | follow | 239 | 62 | 60 | +269.7 / +324.3 | 66% | 20.4 | +14.8 | +14.21 | -0.40 | 0.365 | 2/2 | 75% | +20.6 (-0.53) | +287.1 (-0.30) |
| 4320m | fade | 239 | 62 | 60 | -310.5 / -362.5 | 32% | 20.4 | -14.8 | -14.21 | +0.16 | 0.165 | 0/2 | 21% | -20.6 (+0.53) | -293.1 (+0.26) |
| 10080m | follow | 238 | 40 | 60 | -44.5 / -52.3 | 47% | 20.4 | +26.4 | -1.18 | -2.18 | 0.183 | 1/2 | 50% | -23.7 (-1.83) | -27.1 (-2.08) |
| 10080m | fade | 238 | 40 | 60 | +3.7 / +3.3 | 50% | 20.4 | -26.4 | +1.18 | +1.96 | 0.594 | 1/2 | 42% | +23.7 (+1.83) | +21.1 (+2.05) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
