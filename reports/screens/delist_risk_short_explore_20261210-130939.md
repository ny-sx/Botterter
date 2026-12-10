# Screen `delist_risk_short` — explore

- version `2b72f9d5757263d5`, family `listing_event`
- window 2023-12-01 .. 2025-12-09, 161 events on 111 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 122
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: holders of old, fading coins anchored to past prices who ignore Binance's periodic delisting reviews; they sell after the notice instead of before
- **why_they_lose**: low volume / liquidity is the stated delisting criterion; the notice gaps the price 20-50 %, and attentive holders and market makers withdraw before it
- **why_not_arbitraged**: illiquid coins, small capacity, short squeezes in thin books; big funds cannot size it
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip + 7 d funding; needs > 100 bps gross
- **kill_rule**: confirm-year mean <= 0, or forward mean net < 0 after 30 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 162 | 120 | 111 | -39.2 / -19.3 | 48% | 25.0 | +0.0 | -0.57 | -1.58 | 0.0941 | 0/2 | nan% | -17.2 (-1.00) |
| 1440m | fade | 162 | 120 | 111 | -10.8 / -30.7 | 46% | 25.0 | -0.0 | +0.57 | +0.26 | 0.121 | 1/2 | nan% | +11.2 (+0.84) |
| 4320m | follow | 156 | 82 | 106 | +52.5 / +78.3 | 57% | 25.0 | -4.5 | +3.10 | +0.55 | 0.74 | 1/2 | nan% | +74.5 (+0.87) |
| 4320m | fade | 156 | 82 | 106 | -102.5 / -128.3 | 39% | 25.0 | +4.5 | -3.10 | -1.28 | 0.0727 | 1/2 | nan% | -80.5 (-0.96) |
| 10080m | follow | 150 | 53 | 100 | +176.0 / +269.5 | 68% | 25.0 | -10.5 | +8.04 | +2.02 | 5.33 | 2/2 | nan% | +198.0 (+2.27) |
| 10080m | fade | 150 | 53 | 100 | -226.0 / -319.5 | 29% | 25.0 | +10.5 | -8.04 | -2.58 | 0.0765 | 0/2 | nan% | -204.0 (-2.33) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
