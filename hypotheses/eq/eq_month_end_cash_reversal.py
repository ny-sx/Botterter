r"""Month-end "dash for cash" reversal across stocks (E2 / E3; Etula, Rinne, Suominen & Vaittinen 2020). Institutions
that owe month-end payments sell liquid holdings about 8 to 4 business days before the month end (settlement needs the
cash by the last day), and the pressure is released around the turn of the month. At the close 3 business days before
the month end rank stocks by their last-5-day return; long the bottom fifth, short the top fifth, for 5 days (entry
2 business days before the end, exit ~3 days into the new month).

Who pays: pension and mutual funds that sell for cash on a payment calendar, not on a view. Different from
eq_quarter_end_dressing_reversal (quarter-to-date winners, entered after the quarter end, 4 times a year) and from
eq_tom_megacap_flow (no conditioning on the pressure). Thresholds fixed before any return was read
(run eq-20261222-010107).
"""
import numpy as np
import pandas as pd

NAME = "eq_month_end_cash_reversal"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": "pension and mutual funds that sell liquid stocks before the month end to meet scheduled payments",
    "why_they_lose": "the sale date is set by the payment and settlement calendar; the price concession reverts when the "
                     "selling stops and month-start inflows arrive",
    "why_not_arbitraged": "hedge funds' own month-end funding needs limit their capital on exactly these days",
    "cost_budget_bps": "one round trip ~30 bps per position per month, plus ~3 bps borrow on shorts",
    "kill_rule": "stop if 12 months of paper batches have net 5-day follow return <= 0",
}


def _days_left(idx: pd.DatetimeIndex) -> np.ndarray:
    from pandas.tseries.holiday import USFederalHolidayCalendar
    hol = USFederalHolidayCalendar().holidays(idx.min() - pd.Timedelta(days=40), idx.max() + pd.Timedelta(days=40))
    hol = np.array(hol.values.astype("datetime64[D]"))
    d = np.array(idx.values.astype("datetime64[D]"))
    me = np.array((idx + pd.offsets.MonthEnd(0)).values.astype("datetime64[D]")) + 1
    return np.busday_count(d + 1, me, holidays=hol)        # business days after t until the month end


def events(md) -> pd.DataFrame:
    from botterter.equity.features import ETFS
    stocks = [c for c in md.symbols if c not in ETFS]
    rank = (md.close / md.close.shift(5) - 1)[stocks].rank(axis=1, pct=True).reindex(columns=md.symbols)
    day = pd.Series(_days_left(md.index) == 3, index=md.index)
    out = pd.DataFrame(0.0, index=md.index, columns=md.symbols)
    out[rank <= 0.2] = 1.0
    out[rank >= 0.8] = -1.0
    return out.where(day, 0.0)
