# Screen `smooth_markup_short` — explore

- version `5827743fe4ebde0d`, family `other`
- window 2023-12-01 .. 2025-12-15, 37 events on 36 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 382
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: momentum chasers and trend screens buying a steady uptrend in a thin, low-float coin whose bid is held up by a market maker or team
- **why_they_lose**: the rise is supported inventory, not new holders; once the painter stops bidding and distributes, there is no demand at the marked-up price
- **why_not_arbitraged**: shorting a steady uptrend in a thin coin is squeeze-prone and borrow is scarce; the footprint is visible only on slow data; capacity is tiny
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip plus 7 d of funding (longs usually pay in markups, which helps the short); needs > 100 bps gross at 7 d
- **kill_rule**: same-age excess t < 2 at 7 d in the explore, fewer than 10 HL-tradable events a year, or forward mean net < 0 after 20 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 38 | 25 | 36 | -137.3 / -25.7 | 47% | 24.4 | +0.0 | -4.62 | -0.31 | 0.192 | 1/2 | nan% | -40.7 (-0.25) | -115.8 (-0.24) |
| 1440m | fade | 38 | 25 | 36 | +88.4 / -24.3 | 47% | 24.4 | -0.0 | +4.62 | +0.15 | 0.702 | 1/2 | nan% | +40.7 (+0.25) | +109.8 (+0.22) |
| 4320m | follow | 38 | 19 | 36 | -224.8 / -200.5 | 45% | 24.4 | -13.9 | -8.20 | -0.79 | 0.187 | 0/2 | nan% | -62.2 (-0.81) | -203.3 (-0.74) |
| 4320m | fade | 38 | 19 | 36 | +175.9 / +150.5 | 55% | 24.4 | +13.9 | +8.20 | +0.68 | 1.41 | 2/2 | nan% | +62.2 (+0.81) | +197.3 (+0.73) |
| 10080m | follow | 38 | 17 | 36 | +381.1 / +636.4 | 53% | 24.4 | -27.2 | +16.60 | +0.58 | 0.613 | 2/2 | nan% | +70.8 (-0.30) | +402.5 (+0.63) |
| 10080m | fade | 38 | 17 | 36 | -429.9 / -686.4 | 47% | 24.4 | +27.2 | -16.60 | -0.70 | 0.388 | 0/2 | nan% | -70.8 (+0.30) | -408.5 (-0.65) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#3) would need e >= 20.
