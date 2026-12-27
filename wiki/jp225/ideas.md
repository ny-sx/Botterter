# 日経225: ideas (queue and results)

Every idea once, reason before measurement. Results only from `botterter fx jp225 test`. t = t of the days, both eras.

## Rules fixed before the first test (2026-12-28, run jp225-20261227-233108)
Common: weights and usual sizes from the 60 cash days before, entry only when the signal is above its median size, no target,
stop = median range of the holding window over the last 20 cash days, closed at the end of the window.
- `jp_night_residual`: 09:00, against the night's move not explained by S&P 500 and USDJPY, until 11:30. Reason: order pressure in thin night futures, taken back when the cash investors arrive.
- `jp_close_leverage`: 30 min before the cash close, with the day's move, until the close. Reason: leveraged and inverse funds must trade in the direction of the day.
- `jp_lunch_residual`: 12:30, against the lunch move not explained by the S&P 500, until 13:30, not on BoJ decision days. Reason: no arbitrage while the stocks stand still.

## Results
Old = 2018-2020, new = 2024 on. Trades / mean R after costs.

| date | name | reason in short | old | new | t | verdict | learned |
|---|---|---|---|---|---|---|---|
| 2026-12-28 | `jp_night_residual` | night's own move is pressure, taken back at 09:00 | 219 / -0.133 | 292 / -0.081 | -3.17 | failed | the reason is not supported: losses are larger than the costs (about 0.02 R). No trades in 2018: USDJPY bars are missing 2018-05 .. 09 |
| 2026-12-28 | `jp_close_leverage` | leveraged funds push with the day before the close | 326 / -0.194 | 317 / -0.134 | -5.26 | failed | no push left from 30 min before the close; about 0.08 R of the loss is costs |
| 2026-12-28 | `jp_lunch_residual` | lunch move without arbitrage is taken back | 304 / -0.184 | 280 / -0.082 | -4.22 | failed | the reason is not supported; costs about 0.05 R (old) and 0.04 R (new) |

Costs in R are estimated from the difference between the normal and the 1.5 times costs run.
The three mirrors (the opposite direction) are **not** independent ideas: these results suggested them. By the figures above,
before a real test: close about 0 after costs, lunch about +0.08 old and 0 new, night about +0.1 old and +0.05 new. Only the
night's has something left in both eras; a test on the same years would flatter it.

## Queue (not measured)
1. `night_follow`: the night's unexplained move goes on 09:00-11:30, because large Japanese and foreign orders in stocks are worked over the whole morning. Suggested by the failure of `jp_night_residual`: say so in the report; a pass counts only after the seal.
2. `morning_residual`: the part of 09:00-11:30 that the S&P 500 and USDJPY do not explain, in the afternoon (12:30 to 30 min before the close). Fix the direction from a reason first. The `old` afternoons had the BoJ's ETF purchases.
3. `after_close`: a last half hour far beyond its usual size was closing-order pressure; back in the evening session, when the orders are gone.
