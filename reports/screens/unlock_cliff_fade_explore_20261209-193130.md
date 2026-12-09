# Screen `unlock_cliff_fade` — explore

- version `1953bbcfc9ac03d6`, family `listing_event`
- window 2023-12-01 .. 2025-12-08, 429 events on 305 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 72
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: holders and dip buyers absorbing investor/team tokens released at a 6- or 12-month cliff
- **why_they_lose**: a dated block of zero-cost-basis supply is sold over days; buyers do not price the timing
- **why_not_arbitraged**: unlock calendars are public but noisy (cliff vs linear, OTC pre-sales, hedged early); the perp-age proxy is free and the trade is small-cap and slow
- **cost_budget_bps**: 25 bps round trip + funding over 1-7 days; needs > 100 bps gross excess vs same-age alts
- **kill_rule**: forward ledger: mean net < 0 after 30 events, or the same-age excess is not positive

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 445 | 299 | 305 | +24.2 / +6.9 | 51% | 24.5 | +0.0 | +1.99 | +1.19 | 0.0926 | 2/3 | nan% | +45.7 (+1.74) |
| 1440m | fade | 445 | 299 | 305 | -73.2 / -56.9 | 45% | 24.5 | -0.0 | -1.99 | -2.45 | 0.0363 | 0/3 | nan% | -51.7 (-1.90) |
| 4320m | follow | 440 | 181 | 302 | +91.3 / +112.5 | 57% | 24.5 | -6.1 | +4.73 | +0.65 | 0.108 | 2/3 | nan% | +112.9 (+0.94) |
| 4320m | fade | 440 | 181 | 302 | -140.4 / -160.4 | 41% | 24.5 | +6.1 | -4.73 | -1.32 | 0.0801 | 0/3 | nan% | -118.9 (-1.02) |
| 10080m | follow | 436 | 98 | 300 | +232.3 / +325.2 | 62% | 24.5 | -14.3 | +10.47 | +2.44 | 1.07 | 2/3 | nan% | +253.9 (+2.64) |
| 10080m | fade | 436 | 98 | 300 | -281.4 / -369.3 | 36% | 24.5 | +14.3 | -10.47 | -2.90 | 0.0716 | 1/3 | nan% | -259.9 (-2.70) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#1) would need e >= 36.1.
