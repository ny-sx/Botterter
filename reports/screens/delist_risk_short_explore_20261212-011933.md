# Screen `delist_risk_short` — explore

- version `2b72f9d5757263d5`, family `listing_event`
- window 2023-12-01 .. 2025-12-10, 164 events on 114 coins
- explorations of this hypothesis so far: 2; of all hypotheses: 204
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: holders of old, fading coins anchored to past prices who ignore Binance's periodic delisting reviews; they sell after the notice instead of before
- **why_they_lose**: low volume / liquidity is the stated delisting criterion; the notice gaps the price 20-50 %, and attentive holders and market makers withdraw before it
- **why_not_arbitraged**: illiquid coins, small capacity, short squeezes in thin books; big funds cannot size it
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip + 7 d funding; needs > 100 bps gross
- **kill_rule**: confirm-year mean <= 0, or forward mean net < 0 after 30 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 165 | 121 | 114 | -47.5 / -21.5 | 47% | 25.0 | +0.0 | -0.90 | -1.68 | 0.0861 | 0/2 | nan% | -38.2 (-1.63) | -25.5 (-1.10) |
| 1440m | fade | 165 | 121 | 114 | -2.5 / -28.5 | 47% | 25.0 | -0.0 | +0.90 | +0.36 | 0.133 | 1/2 | nan% | +38.2 (+1.63) | +19.5 (+0.94) |
| 4320m | follow | 158 | 82 | 108 | +53.1 / +78.3 | 57% | 25.0 | -4.5 | +3.13 | +0.55 | 0.744 | 1/2 | nan% | +10.1 (-0.48) | +75.1 (+0.87) |
| 4320m | fade | 158 | 82 | 108 | -103.1 / -128.3 | 39% | 25.0 | +4.5 | -3.13 | -1.28 | 0.0725 | 1/2 | nan% | -10.1 (+0.48) | -81.1 (-0.96) |
| 10080m | follow | 151 | 53 | 101 | +164.7 / +268.1 | 68% | 25.0 | -10.4 | +7.59 | +1.91 | 4.39 | 2/2 | nan% | -3.9 (-0.06) | +186.7 (+2.16) |
| 10080m | fade | 151 | 53 | 101 | -214.7 / -318.1 | 30% | 25.0 | +10.4 | -7.59 | -2.48 | 0.0787 | 0/2 | nan% | +3.9 (+0.06) | -192.7 (-2.23) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
