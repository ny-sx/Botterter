# Screen `ann_spot_listing_fade` — explore

- version `762c2d7183a6065f`, family `listing_event`
- window 2023-12-01 .. 2025-12-08, 14 events on 20 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 69
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: announcement chasers buying a coin because Binance will list its spot pair
- **why_they_lose**: the listing gives early holders (VCs, airdrop recipients) the liquidity they waited for; the new demand is front-loaded into the announcement pop
- **why_not_arbitraged**: the drift is slow and squeeze-prone in small caps; the trade is crowded only in the first minutes, which we do not trade
- **cost_budget_bps**: 25 bps round trip (worst tier) + funding over 1-7 days
- **kill_rule**: forward ledger: mean net < 0 after 20 HL events, or Binance changes listing format so that spot listings coincide with token generation (no prior perp, no event here)

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 20 | 14 | 20 | +127.9 / +41.8 | 50% | 23.7 | +0.0 | +6.40 | -0.08 | 0.383 | 1/2 | nan% | +148.6 (-0.05) |
| 240m | fade | 20 | 14 | 20 | -175.3 / -91.8 | 45% | 23.7 | -0.0 | -6.40 | +0.00 | 0.83 | 0/2 | nan% | -154.6 (+0.04) |
| 1440m | follow | 20 | 14 | 20 | +830.1 / +388.4 | 70% | 23.7 | +0.0 | +36.03 | +0.67 | 0.844 | 1/2 | nan% | +850.8 (+0.71) |
| 1440m | fade | 20 | 14 | 20 | -877.5 / -438.4 | 30% | 23.7 | -0.0 | -36.03 | -0.76 | 0.385 | 1/2 | nan% | -856.8 (-0.72) |
| 4320m | follow | 20 | 14 | 20 | +1526.8 / +998.0 | 70% | 23.7 | +2.4 | +65.42 | +1.27 | 0.688 | 1/2 | nan% | +1547.5 (+1.30) |
| 4320m | fade | 20 | 14 | 20 | -1574.2 / -1048.0 | 30% | 23.7 | -2.4 | -65.42 | -1.34 | 0.45 | 1/2 | nan% | -1553.5 (-1.31) |
| 10080m | follow | 20 | 13 | 20 | +2096.8 / +1895.0 | 70% | 23.7 | -2.9 | +89.47 | +1.58 | 0.702 | 1/2 | nan% | +2117.5 (+1.60) |
| 10080m | fade | 20 | 13 | 20 | -2144.2 / -1945.0 | 30% | 23.7 | +2.9 | -89.47 | -1.62 | 0.479 | 1/2 | nan% | -2123.5 (-1.60) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#1) would need e >= 36.1.
