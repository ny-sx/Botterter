r"""Turn-of-month passive inflows into mega caps (E3 + inelastic markets, Gabaix & Koijen 2021): payroll and 401k
contributions arrive in the first days of the month and go mostly to cap-weighted index funds, which buy the
largest names in proportion to their weight. In an inelastic market that price-insensitive dollar flow lifts the
mega caps relative to the rest of the large-cap universe. Event two business days before the month end (US federal
holiday calendar) on the 10 largest names by market cap (point in time): +1, held 5 days (entry the close of the
second-last day, so the hold spans the last day and the first 3-4 days of the new month).
"""
import numpy as np
import pandas as pd

NAME = "eq_tom_megacap_flow"
KIND = "event"
HORIZONS = [5]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
TOP_N = 10
MECHANISM = {
    "counterparty": "cap-weighted index funds receiving scheduled turn-of-month contributions (payroll, 401k)",
    "why_they_lose": "they buy at any price on a calendar; inelastic demand moves the biggest weights most",
    "why_not_arbitraged": "the flow is huge and mega caps are what arbitrageurs would have to short; the effect "
                          "is a few days a month",
    "cost_budget_bps": "one round trip ~26-28 bps per name per month (tier-1 spread)",
    "kill_rule": "5 d net < 0 over 24 months, or confirm fails",
}


def _days_left(idx):
    from pandas.tseries.holiday import USFederalHolidayCalendar
    hol = USFederalHolidayCalendar().holidays(idx.min() - pd.Timedelta(days=40), idx.max() + pd.Timedelta(days=40))
    hol = np.array(hol.values.astype("datetime64[D]"))
    d = np.array(idx.tz_localize(None).values.astype("datetime64[D]")) if idx.tz is not None else \
        np.array(idx.values.astype("datetime64[D]"))
    me = (d.astype("datetime64[M]") + 1).astype("datetime64[D]")
    return np.busday_count(d + 1, me, holidays=hol)


def events(md):
    mc = md.market_cap()
    rk = mc.rank(axis=1, ascending=False)
    day = pd.Series(_days_left(md.index) == 1, index=md.index)
    return ((rk <= TOP_N).mul(day, axis=0)).astype(float)
