# Screen `liquid_news_jump_follow` — explore

- version `871957d0d0306e33`, family `other`
- window 2023-12-01 .. 2025-12-14, 331 events on 55 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 356
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: mean-reversion bots / liquidity providers that fade large minute moves, and holders who re-anchor on the pre-news price and sell into coin-specific news
- **why_they_lose**: in a liquid coin a 4 % five-minute jump vs BTC on 15x volume is information, not an organised burst; information is absorbed over hours to days (underreaction), so faders and anchored sellers supply the move at a discount
- **why_not_arbitraged**: the fast part is taken by news bots in seconds; what is left is a slower drift that is risky to hold (headline reversal, BTC beta) and that mean-reversion desks are on the wrong side of by design
- **cost_budget_bps**: HL liquid tier ~10-15 bps round trip plus the BTC hedge, no funding at 1 d; needs > 30 bps gross at 1 d
- **kill_rule**: same-age excess t < 2 at 1 d in the explore, or forward mean net < 0 after 30 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 422 | 214 | 55 | -122.7 / -90.4 | 38% | 19.3 | +0.0 | -5.35 | -1.63 | 0.0863 | 0/2 | 21% | -12.6 (-0.17) | -106.4 (-0.90) |
| 240m | fade | 422 | 214 | 55 | +84.0 / +51.9 | 57% | 19.3 | -0.0 | +5.35 | -0.09 | 0.123 | 2/2 | 67% | +12.6 (+0.17) | +100.4 (+0.63) |
| 1440m | follow | 422 | 214 | 55 | -109.2 / -157.3 | 41% | 19.3 | +0.0 | -4.65 | -0.03 | 0.134 | 0/2 | 24% | +7.3 (+0.56) | -92.9 (+0.34) |
| 1440m | fade | 422 | 214 | 55 | +70.6 / +119.2 | 57% | 19.3 | -0.0 | +4.65 | -0.85 | 0.11 | 1/2 | 67% | -7.3 (-0.56) | +86.9 (-0.48) |
| 4320m | follow | 422 | 147 | 55 | -261.0 / -269.4 | 39% | 19.3 | -0.7 | -12.50 | -1.07 | 0.0718 | 0/2 | 9% | -32.3 (-0.16) | -244.7 (-0.84) |
| 4320m | fade | 422 | 147 | 55 | +222.4 / +233.5 | 60% | 19.3 | +0.7 | +12.50 | +0.53 | 0.278 | 2/2 | 85% | +32.3 (+0.16) | +238.7 (+0.76) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#3) would need e >= 20.
