# Screen `retail_flush_alt_rebound` — explore

- version `20808fdf57d7c0e3`, family `funding_oi`
- window 2023-12-01 .. 2025-12-11, 592 events on 66 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 232
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: small leveraged long accounts on alts, liquidated or capitulating on a market-wide stress day
- **why_they_lose**: forced, price-insensitive selling concentrated in alts (where retail leverage sits); once the small-account supply is gone, alts recover part of the overshoot vs BTC
- **why_not_arbitraged**: buying alts in a deleveraging day needs balance sheet when makers withdraw; the payoff is lumpy (one bet per flush day) and Sharpe-poor per coin
- **cost_budget_bps**: HL taker ~15-25 bps round trip + 3 d funding; needs > 60 bps gross at 3 d
- **kill_rule**: confirm-year mean <= 0 at 3 d, or forward HL flush days (positions data) show no alt rebound

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 902 | 106 | 66 | +72.0 / +16.1 | 51% | 19.8 | +0.0 | +4.63 | +0.50 | 0.232 | 1/2 | 63% | +21.9 (+0.79) | +88.9 (+0.94) |
| 1440m | fade | 902 | 106 | 66 | -111.7 / -51.2 | 44% | 19.8 | -0.0 | -4.63 | -1.53 | 0.0865 | 0/2 | 33% | -21.9 (-0.79) | -94.9 (-1.09) |
| 4320m | follow | 902 | 67 | 66 | +179.8 / +79.0 | 54% | 19.8 | +9.6 | +10.07 | +0.73 | 0.707 | 2/2 | 73% | +44.9 (+1.23) | +196.6 (+0.97) |
| 4320m | fade | 902 | 67 | 66 | -219.4 / -116.0 | 43% | 19.8 | -9.6 | -10.07 | -1.30 | 0.0928 | 0/2 | 19% | -44.9 (-1.23) | -202.6 (-1.06) |
| 10080m | follow | 886 | 41 | 66 | -32.7 / -96.0 | 46% | 19.8 | +20.4 | -0.65 | -1.41 | 0.203 | 1/2 | 42% | +52.6 (+0.30) | -15.9 (-1.25) |
| 10080m | fade | 886 | 41 | 66 | -6.9 / +56.5 | 53% | 19.8 | -20.4 | +0.65 | +1.02 | 0.411 | 1/2 | 50% | -52.6 (-0.30) | +9.9 (+1.19) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
