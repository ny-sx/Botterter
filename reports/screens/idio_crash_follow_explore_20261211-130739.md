# Screen `idio_crash_follow` — explore

- version `001afe92e2ef5b98`, family `other`
- window 2023-12-01 .. 2025-12-10, 121 events on 44 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 159
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: dip buyers who anchor on the pre-crash price after coin-specific bad news
- **why_they_lose**: the crash is information (exploit, insider/unlock selling, delisting risk); informed sellers keep distributing for days into their bids
- **why_not_arbitraged**: post-crash squeeze risk and coin-specific reading; funds avoid shorting small alts after news
- **cost_budget_bps**: HL taker round trip ~15-30 bps plus funding (often negative after a crash, i.e. shorts pay); needs > 60 bps gross at 3 d
- **kill_rule**: confirm-year mean net <= 0 at 3 d, or forward mean net < 0 after 30 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 147 | 90 | 44 | -147.9 / -143.1 | 44% | 20.2 | +0.0 | -6.34 | -0.03 | 0.381 | 0/3 | 36% | -130.7 (+0.10) |
| 1440m | fade | 147 | 90 | 44 | +107.5 / +101.1 | 56% | 20.2 | -0.0 | +6.34 | -0.28 | 0.105 | 3/3 | 55% | +124.7 (-0.15) |
| 4320m | follow | 147 | 78 | 44 | -285.9 / -299.5 | 43% | 20.2 | -7.5 | -13.18 | -0.63 | 0.0852 | 0/3 | 27% | -268.7 (-0.55) |
| 4320m | fade | 147 | 78 | 44 | +245.6 / +265.5 | 56% | 20.2 | +7.5 | +13.18 | +0.43 | 1.29 | 3/3 | 73% | +262.7 (+0.51) |
| 10080m | follow | 147 | 58 | 44 | -125.3 / -110.0 | 48% | 20.2 | -9.6 | -5.22 | -0.26 | 0.182 | 2/3 | 64% | -108.1 (-0.20) |
| 10080m | fade | 147 | 58 | 44 | +85.0 / +76.0 | 51% | 20.2 | +9.6 | +5.22 | +0.11 | 0.379 | 1/3 | 36% | +102.1 (+0.18) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
