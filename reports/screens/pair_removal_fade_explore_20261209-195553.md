# Screen `pair_removal_fade` — explore

- version `dbcc63ce0bf965be`, family `listing_event`
- window 2023-12-01 .. 2025-12-08, 2 events on 4 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 80
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: inattentive holders of a coin Binance is demoting (pair / margin removal)
- **why_they_lose**: the notice is low-salience; attentive holders and MMs cut exposure first, liquidity thins
- **why_not_arbitraged**: the signal is weak per event and lives in illiquid coins; capacity is tiny
- **cost_budget_bps**: 25 bps round trip + funding; needs > 75 bps gross excess @3d
- **kill_rule**: forward ledger: mean net < 0 after 30 events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 4 | 2 | 4 | +1177.4 / +1237.0 | 100% | 25.0 | +0.0 | +48.10 | +nan | 1 | 2/2 | nan% | +1199.4 (+nan) |
| 1440m | fade | 4 | 2 | 4 | -1227.4 / -1287.0 | 0% | 25.0 | -0.0 | -48.10 | +nan | 1 | 0/2 | nan% | -1205.4 (+nan) |
| 4320m | follow | 4 | 2 | 4 | +1819.6 / +2018.0 | 100% | 25.0 | -3.7 | +73.79 | +nan | 1 | 2/2 | nan% | +1841.6 (+nan) |
| 4320m | fade | 4 | 2 | 4 | -1869.6 / -2068.0 | 0% | 25.0 | +3.7 | -73.79 | +nan | 1 | 0/2 | nan% | -1847.6 (+nan) |
| 10080m | follow | 4 | 2 | 4 | +3449.6 / +3507.2 | 100% | 25.0 | -9.9 | +138.98 | +nan | 1 | 2/2 | nan% | +3471.6 (+nan) |
| 10080m | fade | 4 | 2 | 4 | -3499.6 / -3557.2 | 0% | 25.0 | +9.9 | -138.98 | +nan | 1 | 0/2 | nan% | -3477.6 (+nan) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#1) would need e >= 36.1.
