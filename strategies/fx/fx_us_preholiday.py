"""Pre-holiday long on the US index CFDs: hold US500Cash, US100Cash and US30Cash (inverse-volatility shares) for the
single session before a US stock-market holiday, flat on every other day.

Classic method: the pre-holiday effect (Ariel 1990; Lakonishok and Smidt 1988; Kim and Park 1994): US stocks have
earned several times their normal daily return on the last trading day before an exchange holiday. Usual
explanations: short sellers and hedgers close positions before a long break (less carry risk over a closed market),
light volume with buy-side order flow, and holiday mood among retail traders. The dates are known years ahead from the
exchange's holiday rules, so the rule is fully causal.
What the AI adds: breadth (the three US index CFDs together, inverse-volatility sized so each carries the same risk)
and discipline (one pre-registered rule: only the last session; the second-to-last session and the session after the
holiday were measured and show nothing, which is why they are not traded).
Swaps: the position is held over one rollover per event (about 2 bps long at XM Standard, ~10 events a year), small
against the effect; the strategy is flat ~96 % of days, so it avoids the index long swap that eats the drift.

Research measurement (research/fx/preholiday.py, XM D1 2011-2025 view): the last session before a US holiday returned
US500 +15.2 bps (other days +4.8; excess t +1.7, n 147), US100 +18.3, US30 +10.2; positive in 12 of 15 years and every
year 2018-2025; 9 of 10 holiday types positive (Labor Day the exception). Two sessions before: -3 bps excess; the
session after: -8 bps excess. Basket with spreads floored and x1.5 and XM long swaps: net Sharpe +0.48 (eras
2008-12 +0.73, 2013-16 +0.75, 2017-20 -0.04, 2021-25 +0.50), unlevered +0.5 %/yr at 0.5 %/day vol scaling.
No parameter grid: the rule has no free parameter worth a trial (one combination = one trial).

Holidays (NYSE rules): New Year's Day (not the Friday-before observance), Martin Luther King Jr. Day, Washington's
Birthday, Good Friday, Memorial Day, Juneteenth (from 2022), Independence Day, Labor Day, Thanksgiving, Christmas.
A D1 bar's session date = its open (the server's midnight, 21:00 / 22:00 UTC the evening before) + 3 hours.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from pandas.tseries.holiday import GoodFriday, USFederalHolidayCalendar
from pandas.tseries.offsets import BDay

from botterter.fx import indicators as ta
from botterter.fx.strategy import FxBars, FxStrategy

_EXCLUDE = {"Columbus Day", "Veterans Day"}


def us_market_holidays(start: str, end: str) -> set:
    """NYSE full-day holidays between start and end (dates, midnight), from the exchange's fixed rules."""
    cal = USFederalHolidayCalendar().holidays(start, end, return_name=True)
    out = set()
    for d, name in cal.items():
        if name in _EXCLUDE:
            continue
        if name.startswith("Juneteenth") and d.year < 2022:
            continue
        if name.startswith("New Year") and d.month == 12:       # NYSE does not close on the Friday before
            continue
        out.add(pd.Timestamp(d).normalize())
    for y in range(pd.Timestamp(start).year, pd.Timestamp(end).year + 1):
        out |= {pd.Timestamp(x).normalize() for x in GoodFriday.dates(f"{y}-01-01", f"{y}-12-31")}
    return out


class USPreHoliday(FxStrategy):
    """Long the three US index CFDs through the session before a US market holiday (inverse 60-day vol shares)."""
    SYMBOLS = ["US500Cash", "US100Cash", "US30Cash"]
    TIMEFRAME = "D1"
    LOOKBACK = 200                   # realized vol 60 (a plain rolling window); the calendar needs no history
    FAMILY = "fx_session"
    PARAMS = {"days_before": 1}
    PARAM_GRID = {}

    def weights(self, bars: FxBars) -> pd.DataFrame:
        c = bars.close
        day = (pd.to_datetime(c.index, unit="ms") + pd.Timedelta(hours=3)).normalize()
        hol = us_market_holidays(f"{day.min().year - 1}-01-01", f"{day.max().year + 1}-12-31")
        nxt = day + BDay(1)                                      # the session traded after this bar's close
        after = nxt + BDay(1)
        pre = np.array([(a in hol) and (n not in hol) for n, a in zip(nxt, after)], dtype=float)
        on = pd.Series(pre, index=c.index)
        inv = 1.0 / ta.realized_vol(c, 60).replace(0.0, np.nan)
        share = inv.div(inv.sum(axis=1), axis=0)
        return share.mul(on, axis=0).fillna(0.0)
