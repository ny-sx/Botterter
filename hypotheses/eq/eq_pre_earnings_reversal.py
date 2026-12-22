r"""Short-term reversal ahead of earnings releases (E1 x E9; So & Wang 2014, "News-driven return reversals: liquidity
provision ahead of earnings announcements"). Three trading days before the predicted reaction day (last year's
same-quarter reaction day + 252 rows) take stocks whose last-5-day return is in the bottom / top fifth of all stocks
and expect it to revert over the 5 days that span the release.

Who pays: investors who must trade right before a release (de-risking, positioning). Market makers do not want to carry
inventory through the news, so they ask for a larger price concession, which is paid back once the release is out.
Unconditional reversal (eq_nonews_reversal, eq_sector_resid21_reversal) failed here; the claim tested is that the
concession is several times larger just before a release. Thresholds (fifths, 5 days) fixed before any return was read
(run eq-20261222-010107). The release date is predicted from last year's only, never from the actual future date.
"""
import numpy as np
import pandas as pd

NAME = "eq_pre_earnings_reversal"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": "investors who need to cut or add positions in the last days before an earnings release",
    "why_they_lose": "liquidity providers avoid inventory over the release and charge a larger price concession, which "
                     "reverts when the uncertainty is resolved",
    "why_not_arbitraged": "whoever provides the liquidity carries the full earnings jump risk of single names",
    "cost_budget_bps": "one round trip ~30 bps per event over 5 days, plus ~3 bps borrow on shorts",
    "kill_rule": "stop if 12 months of paper events have net 5-day follow return <= 0",
}

LAG = 249           # rows since last year's same-quarter reaction day: predicted reaction in ~3 rows


def events(md) -> pd.DataFrame:
    from botterter.equity.features import ETFS
    e = md.earnings().fillna(0)
    stocks = [c for c in md.symbols if c not in ETFS]
    r5 = (md.close / md.close.shift(5) - 1)[stocks]
    rank = r5.rank(axis=1, pct=True).reindex(columns=md.symbols)
    due = (e.shift(LAG) > 0) & (md.days_since_earnings() >= 40)
    out = pd.DataFrame(0.0, index=md.index, columns=md.symbols)
    out[due & (rank <= 0.2)] = 1.0
    out[due & (rank >= 0.8)] = -1.0
    return out
