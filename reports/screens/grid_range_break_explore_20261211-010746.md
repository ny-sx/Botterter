# Screen `grid_range_break` — explore

- version `96c6e11173951df0`, family `other`
- window 2023-12-01 .. 2025-12-09, 547 events on 59 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 129
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: retail grid-trading bots that sell rallies and buy dips inside the recent range and stop (or are stopped out) when price leaves it
- **why_they_lose**: they are short volatility: they sell all their coin before an upside break and hold a full bag after a downside break; the liquidity they provided vanishes at the range edge
- **why_not_arbitraged**: range breaks are noisy (many fail) and the edge per break is small vs taker costs; funds cannot size into many small-coin breaks
- **cost_budget_bps**: HL taker ~12-25 bps round trip + 1 d funding; needs gross > 40 bps at 1 d
- **kill_rule**: confirm-year mean <= 0 at 1 d, or 200 forward HL events with mean <= 0

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 929 | 305 | 59 | -7.7 / -17.5 | 45% | 18.3 | +0.0 | +0.58 | -3.15 | 0.0316 | 2/3 | 44% | +7.6 (-1.53) |
| 240m | fade | 929 | 305 | 59 | -28.9 / -18.4 | 44% | 18.3 | -0.0 | -0.58 | -0.73 | 0.062 | 1/3 | 24% | -13.6 (+0.88) |
| 1440m | follow | 924 | 304 | 59 | +65.3 / +17.5 | 52% | 18.3 | +0.0 | +4.56 | +0.71 | 0.116 | 3/3 | 71% | +80.6 (+1.38) |
| 1440m | fade | 924 | 304 | 59 | -102.0 / -54.0 | 43% | 18.3 | -0.0 | -4.56 | -2.33 | 0.0461 | 0/3 | 20% | -86.6 (-1.66) |
| 4320m | follow | 923 | 173 | 59 | +73.4 / +4.7 | 50% | 18.3 | -2.4 | +5.01 | +1.02 | 0.576 | 3/3 | 64% | +88.7 (+1.48) |
| 4320m | fade | 923 | 173 | 59 | -110.1 / -37.1 | 47% | 18.3 | +2.4 | -5.01 | -2.13 | 0.0432 | 0/3 | 31% | -94.7 (-1.67) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
