# Screen `binance_listing_exit_fade` — explore

- version `7ccbdceb936517a5`, family `listing_event`
- window 2023-12-01 .. 2025-12-08, 43 events on 48 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 90
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: perp longs and fresh Binance spot buyers absorbing supply from Alpha buyers / airdrop recipients
- **why_they_lose**: zero-cost-basis holders sell price-insensitively into the first deep Binance liquidity
- **why_not_arbitraged**: young thin coins: squeeze risk, negative funding for shorts, low OI caps; small capacity
- **cost_budget_bps**: ~25-40 bps round trip (worst HL tier) + funding over 7d; needs > 300 bps gross vs BTC (alt bleed alone gives ~250-680)
- **kill_rule**: HL forward ledger mean net < 0 after 20 events, or Binance stops listing Alpha / airdrop tokens

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 49 | 42 | 48 | +963.8 / +489.8 | 69% | 23.7 | +0.0 | +41.68 | +1.78 | 0.644 | 1/2 | nan% | +984.5 (+1.83) |
| 1440m | fade | 49 | 42 | 48 | -1011.2 / -539.8 | 31% | 23.7 | -0.0 | -41.68 | -1.89 | 0.178 | 1/2 | nan% | -990.5 (-1.84) |
| 4320m | follow | 49 | 39 | 48 | +1674.7 / +1298.9 | 73% | 23.7 | -0.2 | +71.68 | +2.82 | 4.63 | 1/2 | nan% | +1695.4 (+2.85) |
| 4320m | fade | 49 | 39 | 48 | -1722.1 / -1348.9 | 27% | 23.7 | +0.2 | -71.68 | -2.90 | 0.0905 | 1/2 | nan% | -1701.4 (-2.86) |
| 10080m | follow | 49 | 30 | 48 | +2751.6 / +2227.1 | 76% | 23.7 | -4.3 | +117.13 | +4.22 | 20.2 | 1/2 | nan% | +2772.3 (+4.25) |
| 10080m | fade | 49 | 30 | 48 | -2799.0 / -2277.1 | 24% | 23.7 | +4.3 | -117.13 | -4.29 | 0.0979 | 1/2 | nan% | -2778.3 (-4.26) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#1) would need e >= 36.1.
