# Screen `margin_pair_removal_short` — explore

- version `38a0bf7cb1cb616d`, family `listing_event`
- window 2023-12-01 .. 2025-12-11, 25 events on 82 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 262
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: Binance spot-margin longs in the removed pairs (leveraged retail, forced to close by the effective time ~7 days later) and holders who ignore pair-level demotion notices
- **why_they_lose**: the unwind is price-insensitive and dated (positions are closed at the deadline), it lands on thin spot books, and the removal is the first public step of Binance's listing review
- **why_not_arbitraged**: small illiquid coins, terse batch notices few people read, squeeze risk for shorts and tiny capacity per event; large funds cannot size it
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip + 7 d funding (~10-30 bps); needs > 100 bps gross @7d
- **kill_rule**: confirm-year mean <= 0 or same-age excess t < 1, or forward mean net < 0 after 30 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 89 | 25 | 82 | -54.2 / -6.1 | 46% | 24.5 | +0.0 | -1.21 | -2.07 | 0.178 | 0/2 | nan% | -4.1 (-0.92) | -32.6 (-1.40) |
| 240m | fade | 89 | 25 | 82 | +5.1 / -38.6 | 40% | 24.5 | -0.0 | +1.21 | +0.53 | 0.359 | 2/2 | nan% | +4.1 (+0.92) | +26.6 (+1.21) |
| 1440m | follow | 89 | 25 | 82 | -41.4 / -16.6 | 48% | 24.5 | +0.0 | -0.69 | -0.74 | 0.278 | 0/2 | nan% | +50.1 (+1.92) | -19.9 (-0.46) |
| 1440m | fade | 89 | 25 | 82 | -7.7 / -33.4 | 46% | 24.5 | -0.0 | +0.69 | +0.10 | 0.426 | 1/2 | nan% | -50.1 (-1.92) | +13.9 (+0.38) |
| 4320m | follow | 89 | 24 | 82 | -22.7 / -13.6 | 49% | 24.5 | -5.8 | +0.08 | -0.34 | 0.36 | 1/2 | nan% | +69.4 (+1.56) | -1.1 (-0.12) |
| 4320m | fade | 89 | 24 | 82 | -26.4 / -36.4 | 44% | 24.5 | +5.8 | -0.08 | -0.18 | 0.378 | 1/2 | nan% | -69.4 (-1.56) | -4.9 (+0.05) |
| 10080m | follow | 89 | 23 | 82 | +101.7 / +236.3 | 63% | 24.5 | -13.7 | +5.15 | -0.33 | 0.518 | 1/2 | nan% | +64.0 (+0.28) | +123.3 (-0.20) |
| 10080m | fade | 89 | 23 | 82 | -150.8 / -286.3 | 35% | 24.5 | +13.7 | -5.15 | +0.04 | 0.318 | 1/2 | nan% | -64.0 (-0.28) | -129.3 (+0.17) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
