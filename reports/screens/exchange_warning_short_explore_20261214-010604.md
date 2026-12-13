# Screen `exchange_warning_short` — explore

- version `11c5fbd96c6f351c`, family `listing_event`
- window 2023-12-01 .. 2025-12-12, 16 events on 37 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 289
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
| 240m | follow | 38 | 16 | 37 | +452.9 / +334.4 | 76% | 24.4 | +0.0 | +19.59 | +2.96 | 3.47 | 2/2 | nan% | +393.2 (+2.81) | +474.3 (+3.07) |
| 240m | fade | 38 | 16 | 37 | -501.6 / -370.4 | 21% | 24.4 | -0.0 | -19.59 | -3.20 | 0.189 | 0/2 | nan% | -393.2 (-2.81) | -480.3 (-3.10) |
| 1440m | follow | 38 | 16 | 37 | +885.5 / +841.8 | 84% | 24.4 | +0.0 | +37.34 | +4.01 | 2.15 | 2/2 | nan% | +847.2 (+4.08) | +906.9 (+4.11) |
| 1440m | fade | 38 | 16 | 37 | -934.2 / -891.8 | 13% | 24.4 | -0.0 | -37.34 | -4.24 | 0.225 | 0/2 | nan% | -847.2 (-4.08) | -912.9 (-4.14) |
| 4320m | follow | 38 | 16 | 37 | +1401.0 / +1259.3 | 87% | 24.4 | -4.6 | +58.49 | +5.88 | 370 | 2/2 | nan% | +1496.3 (+5.53) | +1422.4 (+5.96) |
| 4320m | fade | 38 | 16 | 37 | -1449.8 / -1309.3 | 13% | 24.4 | +4.6 | -58.49 | -6.06 | 0.102 | 0/2 | nan% | -1496.3 (-5.53) | -1428.4 (-5.98) |
| 10080m | follow | 38 | 16 | 37 | +2013.9 / +1624.4 | 95% | 24.4 | -11.6 | +83.64 | +5.64 | 117 | 2/2 | nan% | +1918.8 (+5.69) | +2035.2 (+5.70) |
| 10080m | fade | 38 | 16 | 37 | -2062.6 / -1674.4 | 5% | 24.4 | +11.6 | -83.64 | -5.77 | 0.104 | 0/2 | nan% | -1918.8 (-5.69) | -2041.2 (-5.71) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
