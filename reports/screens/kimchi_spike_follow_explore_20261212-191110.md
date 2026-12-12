# Screen `kimchi_spike_follow` — explore

- version `bc3dbe550e579d78`, family `other`
- window 2023-12-01 .. 2025-12-11, 72 events on 36 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 260
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: offshore sellers (buyers) into the coin-transfer arbitrageurs who close a Korean-specific premium (discount) by buying (selling) offshore
- **why_they_lose**: the arbitrage flow is price-insensitive and lasts until the gap closes; makers read it as noise
- **why_not_arbitraged**: KRW capital controls: only Korean residents with offshore accounts can close the gap, with coin transfers (hours) and limited KRW capital
- **cost_budget_bps**: HL round trip ~15-25 bps + 3 d funding; needs > 50 bps gross per event
- **kill_rule**: forward mean <= 0 over 50 events once kimchi is available on forward data

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 159 | 56 | 36 | +176.3 / +40.8 | 60% | 19.1 | +0.0 | +10.22 | +0.01 | 0.24 | 3/3 | 76% | +15.3 (-0.82) | +192.4 (+0.44) |
| 240m | fade | 159 | 56 | 36 | -214.5 / -82.4 | 33% | 19.1 | -0.0 | -10.22 | -1.02 | 0.145 | 0/3 | 18% | -15.3 (+0.82) | -198.4 (-0.59) |
| 1440m | follow | 159 | 56 | 36 | +108.0 / +23.3 | 52% | 19.1 | +0.0 | +6.65 | +0.01 | 0.415 | 1/3 | 76% | +6.5 (-0.27) | +124.1 (+0.20) |
| 1440m | fade | 159 | 56 | 36 | -146.3 / -53.3 | 44% | 19.1 | -0.0 | -6.65 | -0.44 | 0.146 | 2/3 | 18% | -6.5 (+0.27) | -130.1 (-0.26) |
| 4320m | follow | 159 | 47 | 36 | +367.1 / +388.9 | 60% | 19.1 | +26.8 | +20.19 | +0.49 | 1.22 | 1/3 | 82% | +31.0 (-0.40) | +383.2 (+0.65) |
| 4320m | fade | 159 | 47 | 36 | -405.3 / -421.3 | 40% | 19.1 | -26.8 | -20.19 | -0.87 | 0.098 | 1/3 | 6% | -31.0 (+0.40) | -389.2 (-0.71) |
| 10080m | follow | 159 | 41 | 36 | +365.8 / +398.6 | 65% | 19.1 | +40.0 | +20.12 | +0.84 | 1.13 | 3/3 | 94% | +46.0 (+0.26) | +381.9 (+0.94) |
| 10080m | fade | 159 | 41 | 36 | -404.0 / -432.6 | 35% | 19.1 | -40.0 | -20.12 | -1.09 | 0.135 | 0/3 | 6% | -46.0 (-0.26) | -387.9 (-0.98) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
