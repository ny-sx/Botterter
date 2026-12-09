# Screen `upbit_usdt_market_fade` — explore

- version `852a3e46e8382b6d`, family `listing_event`
- window 2023-12-01 .. 2025-12-08, 17 events on 21 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 73
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: Korean retail chasing an Upbit BTC/USDT-market listing notice as a KRW-listing precursor
- **why_they_lose**: one-off attention shock on a market with little real KRW demand behind it
- **why_not_arbitraged**: shorting fresh pumps is squeeze-prone, small caps, drift over days
- **cost_budget_bps**: 25 bps round trip + funding; needs > 75 bps gross @3d
- **kill_rule**: forward ledger: mean net < 0 after 20 events; Upbit stops listing BTC/USDT-only markets

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 21 | 17 | 21 | +275.3 / +241.6 | 67% | 23.9 | +0.0 | +12.54 | +2.48 | 0.759 | 2/2 | nan% | +296.2 (+2.65) |
| 240m | fade | 21 | 17 | 21 | -323.0 / -291.6 | 19% | 23.9 | -0.0 | -12.54 | -2.86 | 0.333 | 0/2 | nan% | -302.2 (-2.70) |
| 1440m | follow | 21 | 17 | 21 | +572.1 / +634.2 | 90% | 23.9 | +0.0 | +24.98 | +2.43 | 0.669 | 2/2 | nan% | +592.9 (+2.52) |
| 1440m | fade | 21 | 17 | 21 | -619.8 / -684.2 | 10% | 23.9 | -0.0 | -24.98 | -2.63 | 0.378 | 0/2 | nan% | -598.9 (-2.54) |
| 4320m | follow | 21 | 17 | 21 | +719.6 / +760.6 | 81% | 23.9 | -3.6 | +31.16 | +4.45 | 7.92 | 2/2 | nan% | +740.4 (+4.58) |
| 4320m | fade | 21 | 17 | 21 | -767.3 / -810.6 | 14% | 23.9 | +3.6 | -31.16 | -4.74 | 0.158 | 0/2 | nan% | -746.4 (-4.62) |
| 10080m | follow | 21 | 15 | 21 | +335.6 / +282.6 | 62% | 23.9 | -9.5 | +15.07 | +0.46 | 1.76 | 1/2 | nan% | +356.5 (+0.53) |
| 10080m | fade | 21 | 15 | 21 | -383.3 / -332.6 | 38% | 23.9 | +9.5 | -15.07 | -0.62 | 0.253 | 1/2 | nan% | -362.5 (-0.55) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#1) would need e >= 36.1.
