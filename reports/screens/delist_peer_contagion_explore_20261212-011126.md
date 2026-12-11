# Screen `delist_peer_contagion` — explore

- version `b032df78a14f7a2e`, family `listing_event`
- window 2023-12-01 .. 2025-12-10, 37 events on 216 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 194
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: holders of other old, illiquid Binance coins (exchange-custodied retail, market makers with listing-venue inventory) who reprice their own delisting risk only after a batch notice
- **why_they_lose**: a delisting gaps the price 20-50 %; a batch notice is public evidence that the periodic review is running, and peers that fit the criteria get sold pre-emptively into thin books over the following days
- **why_not_arbitraged**: illiquid coins (< $10M/day), squeeze-prone shorts, small capacity; large funds cannot size it and the effect per coin is small next to its volatility
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip + 7 d funding (~10-30 bps); needs > 100 bps gross @7d
- **kill_rule**: confirm-year mean <= 0 or same-age excess t < 1, or forward mean net < 0 after 50 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 1889 | 37 | 216 | -50.0 / -35.9 | 44% | 25.0 | +0.0 | -1.00 | -0.60 | 0.217 | 1/2 | 28% | +4.5 (-0.71) | -28.1 (-0.14) |
| 1440m | fade | 1889 | 37 | 216 | +0.1 / -14.1 | 48% | 25.0 | -0.0 | +1.00 | -0.44 | 0.219 | 1/2 | 45% | -4.5 (+0.71) | +22.1 (+0.02) |
| 4320m | follow | 1888 | 36 | 216 | -96.2 / -20.6 | 48% | 25.0 | -4.7 | -2.85 | +0.23 | 0.188 | 1/2 | 30% | +6.4 (+1.44) | -74.3 (+0.59) |
| 4320m | fade | 1888 | 36 | 216 | +46.3 / -29.4 | 47% | 25.0 | +4.7 | +2.85 | -1.06 | 0.222 | 1/2 | 55% | -6.4 (-1.44) | +68.3 (-0.69) |
| 10080m | follow | 1876 | 29 | 212 | +187.1 / +257.5 | 68% | 25.0 | -11.1 | +8.49 | +2.07 | 0.95 | 2/2 | 79% | -12.9 (+1.25) | +209.1 (+2.25) |
| 10080m | fade | 1876 | 29 | 212 | -237.1 / -307.5 | 29% | 25.0 | +11.1 | -8.49 | -2.48 | 0.177 | 0/2 | 19% | +12.9 (-1.25) | -215.1 (-2.30) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
