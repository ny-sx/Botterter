# Screen `crash_resilience_follow` — explore

- version `cdff2f298bdf8b22`, family `other`
- window 2023-12-01 .. 2025-12-15, 250 events on 63 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 384
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: holders who sell a coin into a market-wide crash (or buy it in a rally) along with everything else, against a large one-sided participant (buyback, accumulator, distributor) who keeps working
- **why_they_lose**: the counter-market move reveals a patient order that is not finished; they trade against it
- **why_not_arbitraged**: the signal fires during market stress, when capital and attention are scarce, and the event count is small (a few dozen crash / rally days a year)
- **cost_budget_bps**: one HL round trip ~15-25 bps + 7 d funding on the hedged leg; needs > 100 bps per event
- **kill_rule**: confirm-year mean <= 0 or same-age excess t < 1; forward: 50 events with mean <= 0

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 610 | 114 | 63 | +36.5 / -15.0 | 49% | 20.0 | +0.0 | +2.82 | +1.25 | 0.675 | 3/3 | 55% | +26.3 (+1.05) | +53.5 (+1.52) |
| 1440m | fade | 610 | 114 | 63 | -76.5 / -21.3 | 48% | 20.0 | -0.0 | -2.82 | -1.89 | 0.0585 | 0/3 | 37% | -26.3 (-1.05) | -59.5 (-1.62) |
| 4320m | follow | 610 | 82 | 63 | -71.9 / -57.7 | 48% | 20.0 | +3.3 | -2.60 | -1.25 | 0.178 | 2/3 | 29% | -5.2 (-0.77) | -54.9 (-1.12) |
| 4320m | fade | 610 | 82 | 63 | +31.9 / +17.9 | 51% | 20.0 | -3.3 | +2.60 | +0.94 | 0.183 | 1/3 | 59% | +5.2 (+0.77) | +48.9 (+1.07) |
| 10080m | follow | 610 | 58 | 63 | -233.0 / -124.9 | 46% | 20.0 | +7.8 | -10.65 | -2.10 | 0.111 | 1/3 | 22% | -65.1 (-1.19) | -216.0 (-1.99) |
| 10080m | fade | 610 | 58 | 63 | +193.0 / +89.5 | 52% | 20.0 | -7.8 | +10.65 | +1.83 | 0.896 | 1/3 | 78% | +65.1 (+1.19) | +210.0 (+1.95) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#3) would need e >= 20.
