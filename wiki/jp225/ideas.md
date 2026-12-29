# 日経225: ideas (queue and results)

Every idea once, reason before measurement. Results only from `botterter fx jp225 test`. t = t of the days, both eras.

## Rules fixed before the first test (2026-12-28, run jp225-20261227-233108)
Common: weights and usual sizes from the 60 cash days before, entry only when the signal is above its median size, no target,
stop = median range of the holding window over the last 20 cash days, closed at the end of the window.
- `jp_night_residual`: 09:00, against the night's move not explained by S&P 500 and USDJPY, until 11:30. Reason: order pressure in thin night futures, taken back when the cash investors arrive.
- `jp_close_leverage`: 30 min before the cash close, with the day's move, until the close. Reason: leveraged and inverse funds must trade in the direction of the day.
- `jp_lunch_residual`: 12:30, against the lunch move not explained by the S&P 500, until 13:30, not on BoJ decision days. Reason: no arbitrage while the stocks stand still.

## Rules fixed before the tests of 2026-12-29 (run jp225-20261228-234714)
Weights, usual sizes, stop and exit as on 2026-12-28; no target.
- `jp_morning_follow`: 12:30, with the part of 09:00-11:30 that S&P 500 and USDJPY do not explain, above its median size, until 30 min before the cash close, not on BoJ decision days. Reason: large orders in shares are split over the day, the rest is traded in the afternoon.
- `jp_after_close`: at the cash close, against the last 30 min that the S&P 500 does not explain, above 1.5 times its median size, for two hours. Reason: closing orders must trade at any price; the pressure ends with them.
- `jp_tech_night`: 09:00, with the part of the Nasdaq's night move that the S&P 500 does not explain, above its median size, until 11:30. Reason: the night futures follow the S&P 500, the heavy technology shares can only answer in Tokyo.

## Rules fixed before the tests of 2026-12-30 (run jp225-20261229-233108)
Weights, usual sizes, stop and exit as on 2026-12-28; no target. Looked at beforehand: number of signals, sides, stops, spreads.
- `jp_europe_arrives`: 08:00 London (16:00 / 17:00), with the part of the move since 09:00 that S&P 500 and USDJPY do not explain, above its median size, for three hours. Reason: European funds answer Japan's news only when their own day begins. Overlaps in time with `jp_after_close` (known, went the other way after the last half hour).
- `jp_fix_reversal`: 09:55, against USDJPY's move since 09:00 when above its median size and the Nikkei moved the same way beyond the S&P 500, until 11:30. Reason: fixing orders push USDJPY and with it the Nikkei, then they are gone.
- `jp_china_opens`: 11:00, with the part of 10:30-11:00 that the S&P 500 does not explain, above its median size, until 12:30. Reason: Shanghai and Hong Kong open at 10:30; Japanese funds adjust China-related shares over time. Weak point: no Chinese prices here, so the move need not come from China.

## Results
Old = 2018-2020, new = 2024 on. Trades / mean R after costs.

| date | name | reason in short | old | new | t | verdict | learned |
|---|---|---|---|---|---|---|---|
| 2026-12-28 | `jp_night_residual` | night's own move is pressure, taken back at 09:00 | 219 / -0.133 | 292 / -0.081 | -3.17 | failed | the reason is not supported: losses are larger than the costs (about 0.02 R). No trades in 2018: USDJPY bars are missing 2018-05 .. 09 |
| 2026-12-28 | `jp_close_leverage` | leveraged funds push with the day before the close | 326 / -0.194 | 317 / -0.134 | -5.26 | failed | no push left from 30 min before the close; about 0.08 R of the loss is costs |
| 2026-12-28 | `jp_lunch_residual` | lunch move without arbitrage is taken back | 304 / -0.184 | 280 / -0.082 | -4.22 | failed | the reason is not supported; costs about 0.05 R (old) and 0.04 R (new) |
| 2026-12-29 | `jp_after_close` | closing orders' pressure is taken back in the evening | 194 / +0.046 | 203 / +0.083 | +1.39 | failed | nearest so far: 5 of 6 lines, only t is missing. Uneven: 2019 +0.15, 2024 +0.32, the other four years between -0.03 and +0.03 |
| 2026-12-29 | `jp_morning_follow` | split orders go on in the afternoon | 228 / +0.097 | 288 / -0.051 | +0.40 | failed | only in the old era, gone since 2024; the S&P 500 in its place earned more (+0.031 against +0.014). No trades in 2018 (USDJPY) |
| 2026-12-29 | `jp_tech_night` | technology shares answer the Nasdaq only in Tokyo | 323 / -0.036 | 293 / +0.039 | -0.01 | failed | nothing on average: by 09:00 the price has it. The rise 2024 -> 2026 (-0.10, +0.07, +0.12) is seen afterwards and no reason to retry |
| 2026-12-30 | `jp_europe_arrives` | Europe answers Japan's news at 08:00 London | 229 / -0.014 | 284 / -0.041 | -0.78 | failed | about zero before costs (0.05 R old, 0.04 R new): by then the price has it. No trades in 2018 (USDJPY) |
| 2026-12-30 | `jp_fix_reversal` | the Nikkei's part of the 09:55 fixing push goes back | 164 / -0.128 | 189 / +0.013 | -1.37 | failed | old clearly negative, new zero and below 0 at 1.5 times the costs: no reversal to trade |
| 2026-12-30 | `jp_china_opens` | the answer to Shanghai and Hong Kong goes on until 12:30 | 302 / -0.060 | 296 / -0.101 | -2.75 | failed | no continuation; costs about 0.04 R old, 0.06 R new, so about -0.03 before costs. The mirror would earn nothing after costs |

Costs in R are estimated from the difference between the normal and the 1.5 times costs run.
The three mirrors (the opposite direction) are **not** independent ideas: these results suggested them. By the figures above,
before a real test: close about 0 after costs, lunch about +0.08 old and 0 new, night about +0.1 old and +0.05 new. Only the
night's has something left in both eras; a test on the same years would flatter it.

`jp_after_close` is not to be tried again with another threshold, window or year: its size would need about three times
as many trades for t 2.5, and narrower versions ("only when the last half hour goes with the day") would probably fall below 100 trades an era (not counted).

## Queue (not measured)
Seen on 2026-12-30: of the nine ideas so far, those that follow a move of the Nikkei alone earned nothing after 2024. A new idea of
that kind needs a reason that names other orders than "the rest comes later".
1. `us_last_half_hour`: US index and leveraged funds must trade at the US close (05:00 / 06:00 in Tokyo) and the Nikkei CFD follows by arbitrage; at 09:00 against the part of the Nikkei's move that came with the S&P 500's last half hour. Weak point: the S&P 500 in its place may earn the same, then it fails.
2. `first_half_hour`: 09:00-09:30 far beyond its usual size without the S&P 500: orders collected overnight are filled at the opening. Look first whether 100 trades an era remain and give a reason for one direction. It is close to `jp_morning_follow`.
3. `night_follow` (last): the mirror of `jp_night_residual`. From its figures the mirror would have t about 1.9, below 2.5, on years already seen: a trial would tell nothing new.
