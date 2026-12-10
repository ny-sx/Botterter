# Screen `listing_day1_absorption` — explore

- version `9204edddef4edceb`, family `listing_event`
- window 2023-12-01 .. 2025-12-09, 236 events on 239 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 139
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: day-1 buyers of new perps whose zero-cost-basis supply overhang is still large, and shorts who pile into coins whose overhang was absorbed on day 1
- **why_they_lose**: the day-1 close location reveals whether first-day demand absorbed the airdrop / unlock / hedger supply; the rest of that supply arrives over the next days
- **why_not_arbitraged**: thin, chaotic day-1 books; funds do not size into fresh listings; payoff is a noisy spread
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip + 7 d funding (young coins: +-50 bps); needs > 150 bps gross spread
- **kill_rule**: confirm-year pooled follow mean net <= 0 at 7 d, or forward mean net < 0 after 20 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 239 | 183 | 239 | +275.2 / +422.5 | 64% | 24.5 | +0.0 | +12.25 | +2.87 | 1.39 | 3/3 | nan% | +296.6 (+3.07) |
| 1440m | fade | 239 | 183 | 239 | -324.1 / -472.5 | 36% | 24.5 | -0.0 | -12.25 | -3.32 | 0.0484 | 0/3 | nan% | -302.6 (-3.12) |
| 4320m | follow | 239 | 132 | 239 | +576.0 / +507.1 | 64% | 24.5 | -4.1 | +24.54 | +4.08 | 2.19 | 2/3 | nan% | +597.4 (+4.21) |
| 4320m | fade | 239 | 132 | 239 | -624.9 / -553.1 | 35% | 24.5 | +4.1 | -24.54 | -4.39 | 0.0567 | 1/3 | nan% | -603.4 (-4.25) |
| 10080m | follow | 238 | 81 | 238 | +898.4 / +1142.3 | 66% | 24.5 | -9.6 | +37.73 | +3.68 | 2.77 | 3/3 | nan% | +919.8 (+3.77) |
| 10080m | fade | 238 | 81 | 238 | -947.3 / -1192.3 | 33% | 24.5 | +9.6 | -37.73 | -3.88 | 0.0744 | 0/3 | nan% | -925.8 (-3.79) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
