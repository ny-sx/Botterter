# gold_asia_breakout (exploration by Claude, 2026-12-20; not a research run, no gate call)

- Idea: classic Asian-range breakout. The range is 01:00 .. 10:00 server time (London opens at about 10:00 on XM's
  NY-close clock all year). The first closed M15 bar beyond the range between 10:00 and 14:00 enters, one trade a day.
  SL = sl_frac × range width (at least the M15 ATR), TP = rr × SL. A day is skipped when the range is wider than the
  D1 ATR. File: `strategies/gold/gold_asia_breakout.mqh` v355767ded58f.
- One test at the defaults (sl_frac 0.5, rr 1.5), run `t20261220113915050c`, GOLD# 2025-07-01 .. 2026-07-10 on
  **XM's real ticks** (the holdout from 2026-07-13 was not touched), fixed 0.01 lot:
  - 115 trades, net +27,833 JPY (+13.3 R), PF 1.19, win rate 51 %, max DD −32,545 JPY (−7.1 R).
  - 2025: +5.9 R; 2026: +7.4 R. 2025-11 .. 12 lost.
  - Entries at 10h: +8.1 R; at 11h: −0.4 R.
  - **42 of 115 exits were the US release window**: the trend leg is often cut at 15:30 server time (US data).
- Reading: thin evidence (115 trades, PF 1.19, one setting). Not tuned. Open questions for a research run:
  - is the edge only at the 10:00 bar?
  - does it survive the release-window exits?
  - and the same on 2024 .. 2025-06.
