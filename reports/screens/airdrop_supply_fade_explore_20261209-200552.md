# Screen `airdrop_supply_fade` — explore

- version `04be5e0a44275929`, family `listing_event`
- window 2023-12-01 .. 2025-12-08, 24 events on 24 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 84
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: perp longs / spot buyers absorbing tokens airdropped to BNB holders with zero cost basis
- **why_they_lose**: recipients are price-insensitive sellers of a token they never chose
- **why_not_arbitraged**: new coins: thin OI, squeezes and negative funding for shorts
- **cost_budget_bps**: 25 bps round trip + funding; needs > 100 bps gross excess vs young alts @3d
- **kill_rule**: forward ledger: mean net < 0 after 20 events; Binance changes airdrop vesting

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 24 | 24 | 24 | +1007.8 / +1055.4 | 58% | 24.7 | +0.0 | +41.86 | +1.48 | 0.657 | 1/2 | nan% | +1029.5 (+1.51) |
| 1440m | fade | 24 | 24 | 24 | -1057.1 / -1105.4 | 42% | 24.7 | -0.0 | -41.86 | -1.55 | 0.283 | 1/2 | nan% | -1035.5 (-1.52) |
| 4320m | follow | 24 | 23 | 24 | +1742.5 / +2085.6 | 71% | 24.7 | -2.1 | +71.64 | +1.96 | 2.64 | 1/2 | nan% | +1764.1 (+1.98) |
| 4320m | fade | 24 | 23 | 24 | -1791.8 / -2135.6 | 29% | 24.7 | +2.1 | -71.64 | -2.01 | 0.16 | 1/2 | nan% | -1770.1 (-1.99) |
| 10080m | follow | 24 | 18 | 24 | +3294.3 / +4073.8 | 75% | 24.7 | -6.0 | +134.55 | +3.93 | 13.2 | 1/2 | nan% | +3316.0 (+3.96) |
| 10080m | fade | 24 | 18 | 24 | -3343.6 / -4123.8 | 25% | 24.7 | +6.0 | -134.55 | -3.99 | 0.139 | 1/2 | nan% | -3322.0 (-3.96) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#1) would need e >= 36.1.
