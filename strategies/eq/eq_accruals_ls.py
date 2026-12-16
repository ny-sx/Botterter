"""eq_accruals_ls: low-accrual stocks long, high-accrual stocks short, rebalanced monthly (E10, Sloan 1996).

Hypothesis: hypotheses/eq/eq_accruals_ls.py. **Unconfirmed**: explore (2015-2025-12, quintile long-short, 21 days)
net +34.9 bps per month, t 2.34, 9 of 11 years positive; the one confirmation on the newest year FAILED (e 0.89 vs
bar 20; net +65.9 bps but only 11 monthly batches, t 0.82). It is gated as the single strongest exploration of the
2026-12-16 equity run, with the hypothesis' logic unchanged except for the implementation constraints below.

Who pays: investors who price reported earnings without separating cash from accruals. Accrual-heavy earnings
(net income far above operating cash flow) are less persistent; the market is surprised when they revert at later
reports. Accruals = (TTM net income - TTM operating cash flow) / total assets, point in time (SEC filings, known from
the filing's acceptance time; md.fund).

Implementation for a ~USD 640 allotment (whole shares, no fractional orders):
- universe: stocks with fundamentals (no ETFs / foreign issuers), 20-day median dollar volume >= USD 200M (short legs
  stay on liquid names), raw price <= USD 90 at the decision close (one share must fit a ~USD 53 slot).
- the `n_side` lowest-accrual names long and the `n_side` highest short, equal weight 0.5 / n_side each (gross 1).
- rebalance at the last trading day of each month (date rule only: the next weekday falls in a new month); hold in
  between. Costs ~30 bps round trip per changed name; borrow on the short half.
Survivorship: today's 250 most traded names; the high-accrual failures behind the original anomaly are missing,
which should make the short leg's evidence conservative rather than optimistic.
"""
import numpy as np
import pandas as pd

from botterter.equity import features as F
from botterter.strategy import Strategy


class EqAccrualsLS(Strategy):
    NAME = "eq_accruals_ls"
    FAMILY = "eq_cross_section"
    TIMEFRAME = "1d"
    EXECUTION = "close"
    EXIT = None
    PARAM_GRID = {"n_side": [6]}
    LOOKBACK_BARS = 260

    def weights(self, md) -> pd.DataFrame:
        n = int(self.params["n_side"])
        acc = (md.fund("net_income") - md.fund("ocf")) / md.fund("assets")
        ok = (md.dollar_volume_median(20) >= 2e8) & (md.raw_close <= 90.0) & acc.notna()
        etf = [c for c in md.symbols if c in F.ETFS]
        ok.loc[:, etf] = False
        s = acc.where(ok)
        low = s.rank(axis=1, ascending=True, method="first")       # 1 = lowest accruals
        high = s.rank(axis=1, ascending=False, method="first")     # 1 = highest accruals
        cnt = s.notna().sum(axis=1)
        w = pd.DataFrame(0.0, index=md.index, columns=md.symbols)
        w[low <= n] = 0.5 / n
        w[high <= n] = -0.5 / n
        w[(cnt < 4 * n).to_numpy()] = 0.0                          # too few names: stay flat
        idx = md.index
        nxt = idx + pd.offsets.BDay(1)
        month_end = (nxt.month != idx.month)
        w.loc[~month_end] = np.nan
        return w.ffill().fillna(0.0)
