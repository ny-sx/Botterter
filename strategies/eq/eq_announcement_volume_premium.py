"""eq_announcement_volume_premium: the earnings-announcement premium in high-attention names (E9, Frazzini & Lamont
2007). hypothesis: eq_announcement_volume_premium gate-direct (unconfirmed): explore 5 d follow +33.1 bps net
(gross +64.5, t 1.42, 7/11 years positive, 1605 positions), below the confirmation rule (t >= 2), so it was never
confirmed; this is the run's single unconfirmed gate attempt (wiki/research_log.md 2026-12-17: earlier E9 files had
gross ~26-35 bps per 5 days, the previous run decided to gate this mechanism once only if a new angle lifted gross
above ~40 bps; the high-past-volume filter gave +64.5).

Who pays: attention-driven buyers who arrive at the release of stocks that drew heavy trading at earlier releases,
and holders who demand a premium for the announcement risk. The release date is predicted from last year's
same-quarter reaction day (249 rows ago); the actual future date is never used.

Rule (identical to hypotheses/eq/eq_announcement_volume_premium.py): on day t a stock qualifies when its earnings
reaction day was exactly 249 trading days ago, it has not reported for >= 40 trading days, and the mean abnormal
dollar volume of its last 4 reaction days (reaction-day dollar volume / median of the 20 days before) is in the top
third of all stocks that day. Hold long for 5 days from the close of t+1.

Implementation for a ~USD 620 allotment (whole shares), fixed before any gate run:
- at most `slots` (4) positions at 1 / slots each (~USD 155); when more names are held at once, all are scaled
  down equally (gross <= 1); cash otherwise (the gate judges alpha = return - beta x SPY, so idle cash is neutral).
- raw price <= USD 140 at the decision close (one share must fit a slot), 20-day median dollar volume >= USD 100M,
  no ETFs. This cap removes the highest-priced megacaps from the explored event set; it is an execution constraint,
  not a tuning choice.
Costs: one round trip (~30 bps) per event; long only, no borrow.
"""
import numpy as np
import pandas as pd

from botterter.equity import features as F
from botterter.strategy import Strategy

LAG = 249
HOLD = 5


def _last4_mean(ratio: pd.DataFrame) -> pd.DataFrame:
    out = {}
    for c in ratio.columns:
        s = ratio[c].dropna()
        if s.empty:
            out[c] = pd.Series(np.nan, index=ratio.index)
            continue
        out[c] = s.rolling(4, min_periods=3).mean().reindex(ratio.index).ffill()
    return pd.DataFrame(out, index=ratio.index)[ratio.columns]


class EqAnnouncementVolumePremium(Strategy):
    NAME = "eq_announcement_volume_premium"
    FAMILY = "eq_event"
    TIMEFRAME = "1d"
    EXECUTION = "close"
    EXIT = None
    PARAM_GRID = {"slots": [4]}
    LOOKBACK_BARS = 300

    def weights(self, md) -> pd.DataFrame:
        slots = int(self.params["slots"])
        e = md.earnings().fillna(0)
        dv = md.dollar_volume
        base = dv.rolling(20, min_periods=10).median().shift(1)
        ratio = (dv / base).where(e > 0)
        att = _last4_mean(ratio)
        rank = att.rank(axis=1, pct=True)
        d = md.days_since_earnings()
        ev = (e.shift(LAG) > 0) & (d >= 40) & (rank >= 2.0 / 3.0)
        ok = (md.raw_close <= 140.0) & (md.dollar_volume_median(20) >= 1e8)
        etf = [c for c in md.symbols if c in F.ETFS]
        ok.loc[:, etf] = False
        ev = (ev & ok).astype(float)
        held = ev.rolling(HOLD, min_periods=1).max()            # rows t .. t+4 -> held close t+1 .. close t+6
        n = held.sum(axis=1)
        scale = (1.0 / np.maximum(n, slots)).where(n > 0, 0.0)
        return held.mul(scale, axis=0).fillna(0.0)
