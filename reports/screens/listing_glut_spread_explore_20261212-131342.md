# Screen `listing_glut_spread` — explore

- version `90afb2dfb2cac0a4`, family `listing_event`
- window 2023-12-01 .. 2025-12-11, 106 events on 384 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 233
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: holders of 1-6-month-old perps during a burst of new listings
- **why_they_lose**: speculative capital (farmers, listing-week traders, maker inventory) rotates to the newest tickets, so last month's listings lose their marginal buyer while supply keeps coming
- **why_not_arbitraged**: young coins are thin and squeeze-prone; the signal is weekly and needs a wide young basket, too small for large funds
- **cost_budget_bps**: worst HL tier ~25 bps round trip + 7 d funding; needs > 100 bps gross at 7 d
- **kill_rule**: confirm-year spread <= 0 at 7 d, or Binance changes its listing cadence to fixed batches

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 6800 | 106 | 384 | -98.2 / -125.4 | 39% | 24.6 | +0.0 | -2.99 | -2.22 | 0.0525 | 0/3 | 25% | +24.0 (+3.24) | -76.6 (-1.68) |
| 1440m | fade | 6800 | 106 | 384 | +49.0 / +76.5 | 57% | 24.6 | -0.0 | +2.99 | +0.99 | 0.698 | 3/3 | 66% | -24.0 (-3.24) | +70.6 (+1.53) |
| 4320m | follow | 6799 | 106 | 384 | -156.0 / -179.3 | 40% | 24.6 | +6.2 | -5.34 | -3.13 | 0.0454 | 0/3 | 21% | +40.4 (+2.66) | -134.4 (-2.74) |
| 4320m | fade | 6799 | 106 | 384 | +106.8 / +129.7 | 57% | 24.6 | -6.2 | +5.34 | +2.25 | 4.75 | 3/3 | 72% | -40.4 (-2.66) | +128.4 (+2.63) |
| 10080m | follow | 6681 | 105 | 380 | -317.1 / -345.2 | 39% | 24.6 | +13.9 | -11.90 | -3.27 | 0.0474 | 1/3 | 18% | +70.1 (+2.72) | -295.5 (-3.04) |
| 10080m | fade | 6681 | 105 | 380 | +267.9 / +295.6 | 60% | 24.6 | -13.9 | +11.90 | +2.73 | 8.63 | 2/3 | 80% | -70.1 (-2.72) | +289.5 (+2.97) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
