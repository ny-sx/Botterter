r"""Month-end NAV marking ("leaning for the tape") in illiquid coins, self-controlled: at the last hourly close of
each UTC month, SHORT every coin whose prior-30-day mean daily Binance quote volume is below $30M (BTC-hedged); at the
last hourly close of the 14th of each month (a placebo date with no marking), LONG the same kind of coin. Hold 1-3 days.
Event file, HL coins, entry next bar (the decision time is a calendar time, known in advance).

Mechanism (new). Crypto funds and treasuries report NAV and performance at month-end UTC marks, and many hold
illiquid tokens. As in equities (Carhart, Kaniel, Musto and Reed 2002, "Leaning for the tape"), the holder of an
illiquid position can raise its month-end mark cheaply by buying into the close (or by not selling until after it);
the price concession reverses in the first days of the new month. Who loses: whoever buys from them after the mark
(and the funds' own investors). Small coins are where a little buying moves the mark.
Design: the pooled "follow" mean = ( -(return after month end) + (return after the mid-month placebo) ) / 2, so the
alt bleed of small coins vs BTC, which would make any short of small coins look good, cancels out. A positive follow
means small coins do worse after month-end than after mid-month, as marking predicts.
Thresholds before looking: last hour of the month, $30M/day (the small half of HL coins on Binance), placebo the 14th.
Caveat stated before exploring: ~24 month-ends in the explore window, so the day-clustered t has little power;
this is a cheap test of a new counterparty, not a confirmation candidate unless it is very strong.
"""
import numpy as np
import pandas as pd

NAME = "month_end_marking"
FAMILY = "other"
UNIVERSE = "hl"
ENTRY = "next_bar"
HORIZONS = [1440, 4320]
REFRACTORY_MINUTES = 5 * 1440
WARMUP_DAYS = 31
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = short after month-end, long after the 14th (placebo)
MECHANISM = {
    "counterparty": "buyers after the month-end mark of illiquid tokens that funds and treasuries leaned on (bought "
                    "into, or held back selling) to raise their reported NAV",
    "why_they_lose": "the month-end price carries a temporary marking premium that reverses in the first days of the "
                     "new month",
    "why_not_arbitraged": "small coins, 12 events per year per coin, day-clustered risk; nobody builds a desk for it",
    "cost_budget_bps": "HL taker ~20-30 bps round trip on small coins per leg + funding; needs > 50 bps per leg at 3 d",
    "kill_rule": "confirm-year mean <= 0 at 3 d; or 12 forward month-ends with a negative spread",
}
H = 60


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    qv = bars["quote_volume"].resample("1D").sum(min_count=1)
    vol30 = qv.rolling(30, min_periods=20).mean()           # includes the current day only up to its end
    idx = bars.index
    last_min = idx[(idx.minute == 59) & (idx.hour == 23)]
    if len(last_min) == 0:
        return empty
    nxt = last_min + pd.Timedelta(minutes=1)
    month_end = last_min[nxt.month != last_min.month]
    placebo = last_min[last_min.day == 14]
    out = []
    for ts, d in ((month_end, -1), (placebo, 1)):
        if len(ts) == 0:
            continue
        day = ts.normalize()
        v = vol30.reindex(day).to_numpy()   # day's own volume is complete at 23:59 close
        ok = np.isfinite(v) & (v < 30e6)
        if ok.any():
            out.append(pd.Series(d, index=ts[ok]))
    if not out:
        return empty
    s = pd.concat(out).sort_index()
    return pd.DataFrame({"direction": s.astype(int)}, index=s.index)
