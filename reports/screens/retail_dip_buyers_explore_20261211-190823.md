# Screen `retail_dip_buyers` — explore

- version `bd5e6a322fbd1ffe`, family `funding_oi`
- window 2023-12-01 .. 2025-12-10, 53 events on 28 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 190
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: retail accounts averaging down into a coin-specific decline (account ratio at a 30-day high)
- **why_they_lose**: anchoring on the pre-decline price; their levered longs are unsold supply with liquidation prices below the market, and the informed seller is still distributing
- **why_not_arbitraged**: shorting after -15 % looks late and risks a squeeze; the account ratio is ignored by most funds; small coins
- **cost_budget_bps**: HL taker ~15-30 bps round trip + 3 d funding (longs crowded -> shorts usually receive); needs > 60 bps
- **kill_rule**: confirm-year mean <= 0 at 3 d, or excess vs market <= 0 in the explore screen

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 53 | 44 | 28 | +50.7 / +6.6 | 51% | 19.9 | +0.0 | +3.54 | +0.84 | 0.45 | 2/2 | 100% | +69.8 (+1.73) | +67.6 (+1.04) |
| 1440m | fade | 53 | 44 | 28 | -90.6 / -37.3 | 49% | 19.9 | -0.0 | -3.54 | -1.32 | 0.174 | 0/2 | 0% | -69.8 (-1.73) | -73.6 (-1.11) |
| 4320m | follow | 53 | 33 | 28 | +141.9 / +141.9 | 58% | 19.9 | -6.3 | +8.11 | +0.93 | 0.326 | 1/2 | 100% | +87.4 (+1.20) | +158.8 (+1.00) |
| 4320m | fade | 53 | 33 | 28 | -181.8 / -175.4 | 40% | 19.9 | +6.3 | -8.11 | -1.11 | 0.307 | 1/2 | 0% | -87.4 (-1.20) | -164.8 (-1.03) |
| 10080m | follow | 53 | 29 | 28 | +348.4 / +600.3 | 62% | 19.9 | -8.5 | +18.47 | +0.65 | 0.287 | 1/2 | 100% | +136.3 (+0.91) | +365.3 (+0.70) |
| 10080m | fade | 53 | 29 | 28 | -388.3 / -650.3 | 38% | 19.9 | +8.5 | -18.47 | -0.76 | 0.481 | 1/2 | 0% | -136.3 (-0.91) | -371.3 (-0.71) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
