# Screen `young_atl_break_short` — explore

- version `3120e13f29c89e7b`, family `other`
- window 2023-12-01 .. 2025-12-13, 607 events on 283 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 327
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: dip buyers of a young coin's post-listing base (stops under it) and a holder base that is entirely underwater once the all-time low breaks
- **why_they_lose**: no holder has a breakeven above which to sell later, so the stop cascade meets no natural buyer; capitulation follows the break
- **why_not_arbitraged**: young coins are thin and expensive to short (high funding, squeeze risk), and funds do not trade them at size
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip + funding; needs > 100 bps same-age excess at 3 d
- **kill_rule**: confirm-year same-age excess t < 1 at 3 d, or forward mean net < 0 after 30 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 798 | 175 | 283 | -31.8 / -69.6 | 45% | 24.4 | +0.0 | -0.30 | +1.26 | 0.293 | 1/2 | 54% | +64.9 (+2.19) | -10.3 (+1.57) |
| 1440m | fade | 798 | 175 | 283 | -17.1 / +21.8 | 51% | 24.4 | -0.0 | +0.30 | -1.95 | 0.0569 | 0/2 | 39% | -64.9 (-2.19) | +4.3 (-1.65) |
| 4320m | follow | 789 | 105 | 279 | -155.7 / -46.3 | 47% | 24.4 | -5.3 | -5.37 | +1.48 | 0.382 | 1/2 | 54% | +76.5 (+1.95) | -134.2 (+1.64) |
| 4320m | fade | 789 | 105 | 279 | +106.8 / -3.0 | 50% | 24.4 | +5.3 | +5.37 | -1.84 | 0.0771 | 1/2 | 44% | -76.5 (-1.95) | +128.2 (-1.68) |
| 10080m | follow | 782 | 65 | 277 | +158.3 / +174.5 | 55% | 24.4 | -10.5 | +7.48 | +1.06 | 0.509 | 1/2 | 61% | +64.9 (+0.87) | +179.8 (+1.15) |
| 10080m | fade | 782 | 65 | 277 | -207.2 / -224.5 | 44% | 24.4 | +10.5 | -7.48 | -1.27 | 0.112 | 0/2 | 32% | -64.9 (-0.87) | -185.8 (-1.18) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 20.
