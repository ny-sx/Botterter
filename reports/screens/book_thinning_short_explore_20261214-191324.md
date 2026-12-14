# Screen `book_thinning_short` — explore

- version `3af2e7c336cf77cf`, family `listing_event`
- window 2023-12-01 .. 2025-12-13, 1012 events on 406 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 320
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: holders of old coins who watch price and volume but not book quality, and the project that stopped paying its market maker
- **why_they_lose**: without the MM nobody absorbs sell flow, and a thin book / wide spread is a stated Binance listing-review criterion: the monitoring tag and delisting usually follow (L20 / L3 moves)
- **why_not_arbitraged**: illiquid coins, small capacity, squeeze risk in thin books; large funds cannot short them at size, and book quality is not on standard dashboards
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip + 7 d funding; needs > 100 bps gross @7d
- **kill_rule**: confirm-year mean <= 0 or same-age excess t < 1; forward mean net < 0 after 30 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 1697 | 386 | 406 | -16.0 / -10.8 | 49% | 24.0 | +0.0 | +0.33 | +1.74 | 0.222 | 1/2 | 47% | +22.6 (+1.35) | +5.0 (+2.51) |
| 1440m | fade | 1697 | 386 | 406 | -32.0 / -39.2 | 45% | 24.0 | -0.0 | -0.33 | -3.49 | 0.0206 | 1/2 | 41% | -22.6 (-1.35) | -11.0 (-2.72) |
| 4320m | follow | 1692 | 177 | 406 | -77.4 / +67.3 | 55% | 24.0 | -6.1 | -2.23 | +1.67 | 0.438 | 1/2 | 52% | +0.4 (+0.29) | -56.4 (+2.05) |
| 4320m | fade | 1692 | 177 | 406 | +29.5 / -115.4 | 43% | 24.0 | +6.1 | +2.23 | -2.54 | 0.0369 | 1/2 | 39% | -0.4 (-0.29) | +50.4 (-2.16) |
| 10080m | follow | 1684 | 91 | 403 | +134.0 / +173.9 | 58% | 24.0 | -12.9 | +6.59 | +3.83 | 53.5 | 2/2 | 67% | +56.3 (+1.45) | +155.0 (+4.10) |
| 10080m | fade | 1684 | 91 | 403 | -182.0 / -222.4 | 40% | 24.0 | +12.9 | -6.59 | -4.45 | 0.0405 | 0/2 | 30% | -56.3 (-1.45) | -161.0 (-4.18) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
