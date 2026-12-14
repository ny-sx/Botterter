# Screen `free_token_listing_short` — explore

- version `7793ba1b7af9f287`, family `listing_event`
- window 2023-12-01 .. 2025-12-13, 58 events on 58 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 316
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: first-week buyers of a newly listed perp/spot whose token Binance just distributed for free to BNB holders (HODLer Airdrops / Launchpool / Megadrop)
- **why_they_lose**: zero-cost-basis recipients who did not choose the token sell over the first days, on top of the low-float listing's unlock supply; buyers chase the listing and absorb it
- **why_not_arbitraged**: new perps are thin, squeeze-prone and funding-volatile in week one, spot borrow is unavailable, one week per coin; capacity a few $10k per event
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip + 7 d funding on a new perp (0-100 bps either way); needs > 150 bps EXCESS over same-age new perps @7d
- **kill_rule**: same-age excess t < 2 in explore (then not confirmed), or forward HL mean net < 0 after 20 events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 58 | 57 | 58 | +722.5 / +734.3 | 81% | 24.5 | +0.0 | +30.51 | +3.59 | 1.81 | 1/3 | nan% | +708.1 (+3.74) | +744.0 (+3.70) |
| 1440m | fade | 58 | 57 | 58 | -771.5 / -784.3 | 19% | 24.5 | -0.0 | -30.51 | -3.84 | 0.1 | 2/3 | nan% | -708.1 (-3.74) | -750.0 (-3.73) |
| 4320m | follow | 58 | 53 | 58 | +1430.5 / +1585.7 | 78% | 24.5 | -9.8 | +59.43 | +5.06 | 3.88 | 2/3 | nan% | +1293.2 (+4.92) | +1452.0 (+5.14) |
| 4320m | fade | 58 | 53 | 58 | -1479.5 / -1635.7 | 21% | 24.5 | +9.8 | -59.43 | -5.23 | 0.0915 | 1/3 | nan% | -1293.2 (-4.92) | -1458.0 (-5.16) |
| 10080m | follow | 58 | 48 | 58 | +2159.5 / +2651.3 | 81% | 24.5 | -19.6 | +89.21 | +5.77 | 4.84 | 3/3 | nan% | +1789.8 (+4.92) | +2181.0 (+5.82) |
| 10080m | fade | 58 | 48 | 58 | -2208.5 / -2701.3 | 17% | 24.5 | +19.6 | -89.21 | -5.89 | 0.0942 | 0/3 | nan% | -1789.8 (-4.92) | -2187.0 (-5.84) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
