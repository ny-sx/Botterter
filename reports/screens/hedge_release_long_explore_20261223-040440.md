# Screen `hedge_release_long` — explore

- version `5083458fb8d64e6c`, family `funding_oi`
- window 2023-12-01 .. 2025-12-21, 6 events on 5 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 690
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: directional shorts who joined hedgers of locked / loaned tokens and stay short after they left
- **why_they_lose**: the hedgers' supply overhang has ended and the shorts no longer collect a crowd's price pressure; they must buy back
- **why_not_arbitraged**: nobody publishes when a hedge ends; the coin looks weak and small
- **cost_budget_bps**: HL taker ~12-25 bps round trip, funding ~0; needs > 40 bps gross excess at 7 d
- **kill_rule**: same-age excess t < 2 in the explore window, or forward mean net < 0 after 30 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 6 | 6 | 5 | -188.2 / -202.9 | 33% | 17.7 | +0.0 | -9.65 | -0.76 | 0.929 | 0/2 | nan% | +25.3 (+0.15) | -173.5 (-0.71) |
| 1440m | fade | 6 | 6 | 5 | +152.8 / +160.9 | 67% | 17.7 | -0.0 | +9.65 | +0.63 | 0.859 | 2/2 | nan% | -25.3 (-0.15) | +167.5 (+0.68) |
| 4320m | follow | 6 | 6 | 5 | +186.2 / -61.8 | 50% | 17.7 | +13.5 | +11.54 | +0.26 | 1.89 | 1/2 | nan% | +232.4 (+0.36) | +200.8 (+0.29) |
| 4320m | fade | 6 | 6 | 5 | -221.5 / +33.8 | 50% | 17.7 | -13.5 | -11.54 | -0.32 | 0.528 | 1/2 | nan% | -232.4 (-0.36) | -206.8 (-0.29) |
| 10080m | follow | 6 | 6 | 5 | +344.2 / +117.9 | 50% | 17.7 | +31.6 | +20.48 | +0.45 | 1.51 | 1/2 | nan% | -57.9 (-0.07) | +358.9 (+0.47) |
| 10080m | fade | 6 | 6 | 5 | -379.5 / -145.9 | 50% | 17.7 | -31.6 | -20.48 | -0.50 | 0.597 | 1/2 | nan% | +57.9 (+0.07) | -364.9 (-0.48) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#4) would need e >= 20.
