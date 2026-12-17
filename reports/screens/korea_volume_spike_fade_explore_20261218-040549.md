# Screen `korea_volume_spike_fade` — explore

- version `278abe9af78923a4`, family `other`
- window 2023-12-01 .. 2025-12-16, 296 events on 35 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 491
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: Korean spot retail on Upbit that dominates a coin's volume for an hour: chasing a rally or panic-selling a drop, passed offshore by coin-transfer arbitrageurs
- **why_they_lose**: a burst of long-only retail attention moves the price beyond what any continuing flow supports; when the burst ends the inventory market makers absorbed is laid off against them
- **why_not_arbitraged**: needs Upbit volume data plus an offshore short; Korean residents cannot short on Upbit; squeeze tails deter funds; small coins and small size
- **cost_budget_bps**: HL taker round trip ~15-25 bps incl. slippage on mid caps; 1 d hold, no material funding; needs > 40 bps gross per event
- **kill_rule**: confirm fails, or once a live Upbit feed exists: forward mean <= 0 over 50 events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 325 | 231 | 35 | -3.8 / -13.7 | 47% | 17.6 | +0.0 | +0.78 | -0.09 | 0.0817 | 1/3 | 44% | +15.6 (+1.29) | +10.8 (+0.84) |
| 240m | fade | 325 | 231 | 35 | -31.5 / -24.5 | 44% | 17.6 | -0.0 | -0.78 | -2.16 | 0.035 | 0/3 | 28% | -15.6 (-1.29) | -16.8 (-1.22) |
| 1440m | follow | 325 | 231 | 35 | +33.3 / -20.8 | 48% | 17.6 | +0.0 | +2.89 | +1.21 | 0.432 | 2/3 | 60% | +48.2 (+1.94) | +47.9 (+1.64) |
| 1440m | fade | 325 | 231 | 35 | -68.6 / -18.7 | 48% | 17.6 | -0.0 | -2.89 | -2.24 | 0.0383 | 0/3 | 28% | -48.2 (-1.94) | -53.9 (-1.81) |
| 4320m | follow | 324 | 162 | 35 | +19.5 / -42.7 | 47% | 17.6 | -0.2 | +2.11 | -0.45 | 0.119 | 2/3 | 64% | +71.5 (+0.98) | +34.2 (-0.17) |
| 4320m | fade | 324 | 162 | 35 | -54.8 / +12.2 | 50% | 17.6 | +0.2 | -2.11 | -0.23 | 0.129 | 1/3 | 32% | -71.5 (-0.98) | -40.2 (+0.05) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#4) would need e >= 20.
