# Major currencies: ideas (queue and results)

Every idea once, reason before measurement. Results only from `botterter fx majors test`. t = t of the group's days, both eras. "old" = 2018-10..2020, "new" = since 2024.

## Rules fixed before the tests of 2026-12-29 (run majors-20261229-013108)
Common: stop = 3 times the pair's usual four-hour move (median of 20 days), no target, held 4 hours.
- `mj_tokyo_thin_fade`: the own move of EUR (mean against USD, JPY and GBP) or GBP (against USD, JPY and EUR) from 09:00 Tokyo to 07:00 London, more than 2 times its 60-day median, no release of importance 3 of that currency from 09:00 Tokyo to 08:00 London. At 08:00 London against it, in the pairs with USD and JPY.
- `mj_us_news_laggard`: one hour after a US release of importance 3 (07:00-10:59 New York). The middle one of the dollar's moves in USDJPY, EURUSD and GBPUSD is at least 1.5 usual hourly moves, and the weakest did less than half of it: the weakest pair, in the dollar's direction.
- Looked at before the rules were fixed (`research/majors/count_20261229.py`, `signals_20261229.py`): how often each signal comes at 2-3 thresholds, the size of the moves, stops, the share of buys. No price after a signal.

## Results
| date | name | kind | reason | pairs | trades / mean R old | trades / mean R new | t | verdict | learned |
|---|---|---|---|---|---|---|---|---|---|
| 2026-12-29 | `mj_tokyo_thin_fade` | residual | one large order moves EUR or GBP alone while few quote it; the other side closes when London brings depth | EURUSD GBPUSD EURJPY GBPJPY | 444 / -0.041 | 540 / -0.065 | -1.60 | not passed | about zero before costs (costs ~0.05-0.06 R), 47 % of the placebo: these moves do not come back in London's morning. Every pair and every year negative |
| 2026-12-29 | `mj_us_news_laggard` | spillover | orders in the slower pair are still to come | USDJPY EURUSD GBPUSD | 188 / -0.120 | 156 / -0.111 | -3.08 | not passed | the laggard does not catch up: about -0.07 to -0.08 R before costs (costs ~0.04 R). A pair that stays behind probably has a reason of its own |

**Do not turn either rule round.** The opposite of the laggard would be chosen from this result, not from a reason; by the same figures it would also keep only about +0.03 to +0.04 R after costs, far from t 2.5.

## Queue (reasons only, nothing measured)
1. `residual`, going on: EUR or GBP moves alone in London's morning (its home hours, deep market). Such a move needs a large real order, which is split over the day, so the rest is traded in the afternoon. Enter after the 08:30 New York releases. EURUSD, GBPUSD, EURJPY, GBPJPY. The reason concerns home hours, not the result of `mj_tokyo_thin_fade`.
2. `fixing`: gotobi days on which the yen already fell clearly before 09:55 Tokyo: importers' demand ends at the fixing, so against the move after it. Yen pairs. About 60 gotobi days a year, the condition may leave fewer than 100 days in an era: count first. Seen before on hourly bars, counts less.

## Notes for the design of ideas
- A rule that trades every yen pair (or every dollar pair) at once in the same direction can hardly pass: the judge compares it, after costs, with the other pairs before costs. Ideas about EUR or GBP alone, or one pair against the rest, can.
- US releases of importance 3 before 11:00 New York: 654 (old) and 710 (new) instants. EUR or GBP own moves above 2 times the median in Tokyo's hours: 208 and 222 days, typically 16-20 bp.
