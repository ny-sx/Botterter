# Screen `monitoring_tag_short` — explore

- version `05543fb330185229`, family `listing_event`
- window 2023-12-01 .. 2025-12-12, 12 events on 34 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 290
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: holders of coins a major spot venue has publicly flagged as at risk of delisting (Binance monitoring tag, Upbit caution designation) who keep holding or buy the dip
- **why_they_lose**: the warning is a dated step towards delisting: buyer friction on the main venues (Binance quiz, Upbit banner), funds / market makers / index products with venue-quality rules cut exposure over days, and many warned coins are delisted later, so supply exceeds demand for days after the notice
- **why_not_arbitraged**: tiny illiquid coins, short-squeeze and borrow risk on tagged coins, ~10 events a month; capacity is a few $10k, too small for funds
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip + 7 d funding (shorts of tagged coins often pay, ~0-50 bps); needs > 150 bps gross @7d
- **kill_rule**: same-age excess t < 1 in the confirm year, or forward mean net < 0 after 30 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 34 | 12 | 34 | +369.0 / +256.6 | 74% | 24.3 | +0.0 | +16.19 | +2.41 | 1.18 | 2/2 | nan% | +303.9 (+2.33) | +390.3 (+2.55) |
| 240m | fade | 34 | 12 | 34 | -417.6 / -300.5 | 24% | 24.3 | -0.0 | -16.19 | -2.72 | 0.342 | 0/2 | nan% | -303.9 (-2.33) | -396.3 (-2.58) |
| 1440m | follow | 34 | 12 | 34 | +929.0 / +841.8 | 85% | 24.3 | +0.0 | +39.24 | +4.29 | 1.77 | 2/2 | nan% | +882.0 (+3.90) | +950.3 (+4.38) |
| 1440m | fade | 34 | 12 | 34 | -977.6 / -891.8 | 12% | 24.3 | -0.0 | -39.24 | -4.50 | 0.298 | 0/2 | nan% | -882.0 (-3.90) | -956.3 (-4.40) |
| 4320m | follow | 34 | 12 | 34 | +1381.9 / +1103.4 | 88% | 24.3 | -4.7 | +57.88 | +5.42 | 310 | 2/2 | nan% | +1492.6 (+4.65) | +1403.2 (+5.50) |
| 4320m | fade | 34 | 12 | 34 | -1430.5 / -1153.4 | 12% | 24.3 | +4.7 | -57.88 | -5.59 | 0.117 | 0/2 | nan% | -1492.6 (-4.65) | -1409.2 (-5.52) |
| 10080m | follow | 34 | 12 | 34 | +1889.9 / +1536.5 | 94% | 24.3 | -12.1 | +78.79 | +4.84 | 132 | 2/2 | nan% | +1833.1 (+4.49) | +1911.1 (+4.89) |
| 10080m | fade | 34 | 12 | 34 | -1938.4 / -1586.5 | 6% | 24.3 | +12.1 | -78.79 | -4.96 | 0.133 | 0/2 | nan% | -1833.1 (-4.49) | -1917.1 (-4.91) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
