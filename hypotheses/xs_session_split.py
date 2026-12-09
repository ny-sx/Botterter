r"""Session split: who moved the coin? Over the last 7 days, compare a coin's BTC-relative return made during US
hours (13-21 UTC, institutional / US desks) with the return made during Asian hours (00-08 UTC, Korean and Asian
retail). Moves made by retail in Asian hours are attention-driven and revert; moves made in US hours carry
information and persist. Score = 7d sum of hourly returns in US hours - 7d sum in Asian hours (both demeaned across
coins per hour). Follow: long coins bought in the US session / sold in Asia, short the reverse, hold 1-3 days.
Who is on the other side: Asian-session retail chasers. Differs from session_handover (single 8h event fade, dead):
a persistent 7-day tilt, ranked across coins."""
import numpy as np
import pandas as pd

NAME = "xs_session_split"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 30
CONFIRM = None
MECHANISM = {
    "counterparty": "Asian-session retail whose attention-driven moves revert",
    "why_they_lose": "uninformed flow; informed US-session flow persists",
    "why_not_arbitraged": "needs per-session attribution over many coins; slow and noisy",
    "cost_budget_bps": "turnover x 10-25 bps; needs > 30 bps per 1d period",
    "kill_rule": "gate failure",
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    r = np.log(close / close.shift(1))
    r = r.sub(r.mean(axis=1), axis=0)
    h = pd.Series(r.index.hour, index=r.index)
    us_m = pd.DataFrame(np.repeat(((h >= 13) & (h < 21)).to_numpy()[:, None], r.shape[1], axis=1), r.index, r.columns)
    as_m = pd.DataFrame(np.repeat((h < 8).to_numpy()[:, None], r.shape[1], axis=1), r.index, r.columns)
    us = r.where(us_m, 0.0).where(r.notna())
    asia = r.where(as_m, 0.0).where(r.notna())
    s = us.rolling(24 * 7, min_periods=24 * 5).sum() - asia.rolling(24 * 7, min_periods=24 * 5).sum()
    liquid = panel["quote_volume"].rolling(24 * 7, min_periods=24 * 3).mean() > 2e6
    return s.where(liquid)
