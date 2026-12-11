# Screen `vwap_breakeven_old` — explore

- version `ed3efaad7dd6f8eb`, family `other`
- window 2023-12-01 .. 2025-12-10, 126 events on 44 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 163
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: late rally buyers who meet the breakeven supply of holders who refused to sell at a loss
- **why_they_lose**: underwater holders sell at their cost basis (disposition effect), capping the rally there
- **why_not_arbitraged**: the cost basis must be estimated from volume; rare per coin; rallies may carry news
- **cost_budget_bps**: HL taker round trip ~15-25 bps plus 3 d funding (shorts usually receive after a rally); needs > 50 bps gross at 3 d
- **kill_rule**: confirm-year mean net <= 0 at 3 d, or forward mean net < 0 after 30 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 127 | 75 | 44 | -106.3 / -52.5 | 42% | 19.6 | +0.0 | -4.43 | +0.16 | 0.125 | 0/2 | 20% | -89.7 (+0.41) |
| 1440m | fade | 127 | 75 | 44 | +67.1 / +10.8 | 54% | 19.6 | -0.0 | +4.43 | -0.75 | 0.341 | 2/2 | 60% | +83.7 (-0.50) |
| 4320m | follow | 127 | 60 | 44 | -138.1 / +1.4 | 50% | 19.6 | -12.1 | -6.05 | +0.54 | 0.178 | 0/2 | 60% | -121.5 (+0.69) |
| 4320m | fade | 127 | 60 | 44 | +98.9 / -51.4 | 46% | 19.6 | +12.1 | +6.05 | -0.90 | 0.219 | 2/2 | 40% | +115.5 (-0.75) |
| 10080m | follow | 127 | 43 | 44 | +137.5 / +204.8 | 58% | 19.6 | -18.3 | +8.01 | +2.95 | 0.932 | 1/2 | 80% | +154.1 (+3.05) |
| 10080m | fade | 127 | 43 | 44 | -176.7 / -247.2 | 40% | 19.6 | +18.3 | -8.01 | -3.18 | 0.143 | 1/2 | 20% | -160.1 (-3.08) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
