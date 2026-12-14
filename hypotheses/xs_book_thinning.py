r"""Book thinning as a cross book (L24b, the bleed-neutral test suggested after `book_thinning_short`, 2026-12-14):
rank coins by the change of their short-horizon variance ratio, VR = (sum of squared 1 h returns) / (sum of squared
overlapping 24 h returns / 24) over 14 days, against the same ratio over the previous 90 days. A rising VR means more
hour-scale noise that reverts within the day: bid-ask bounce and temporary impact that nobody absorbs, i.e. market
makers have pulled liquidity (a paid market-making contract ended, or the MM expects a listing review). Short the
coins whose book is thinning, long the ones whose book is improving, equal risk (inv-vol), 7 d hold.

Who loses: holders of a coin whose liquidity provider is leaving: the MM (and the project's treasury behind it) sells
inventory as it withdraws, the coin drifts toward the listing-review zone, and holders who only notice the thinner
book later sell into it. In the event version (`book_thinning_short`, UNIVERSE all) the raw short earned
+134 bps / week but the same-age excess was only +56 bps (t 1.45): old thin coins bleed anyway. Here both legs are
drawn from the same liquid HL-tradable universe, so the old-coin bleed largely cancels and only the thinning
signal is left. Caveat stated before looking: 1 h bars dilute the bounce that 1 m bars showed, so the signal is
noisier than the event version; liquid filter >= $20M/day 7d mean (the sweep's universe) keeps it tradable.
"""
import numpy as np
import pandas as pd

NAME = "xs_book_thinning"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 105
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long improving book (falling VR), short thinning
MECHANISM = {
    "counterparty": "holders of coins whose market maker is withdrawing (and the MM itself unloading inventory)",
    "why_they_lose": "liquidity withdrawal precedes listing-review pressure and inventory sales; holders notice the "
                     "thinner book only after the drift",
    "why_not_arbitraged": "VR changes are slow and noisy, the short leg sits in deteriorating books (costly to "
                          "short at size), and funds do not monitor book quality of small alts",
    "cost_budget_bps": "VR ranks turn over slowly (~0.5 per week) x HL taker ~12-20 bps = ~10 bps; needs > 30 bps "
                       "per 7 d period",
    "kill_rule": "confirm-year mean net <= 0 at 7 d, or a negative mean over 30 forward weekly periods",
}
D = 24


def _vr(lr: pd.Series | pd.DataFrame, r24: pd.DataFrame, n: int) -> pd.DataFrame:
    num = (lr ** 2).rolling(n, min_periods=int(n * 0.8)).sum()
    den = (r24 ** 2).rolling(n, min_periods=int(n * 0.8)).sum() / D
    return num / den


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    lc = np.log(close)
    lr = lc.diff()
    r24 = lc - lc.shift(D)
    vr_now = _vr(lr, r24, 14 * D)
    vr_base = _vr(lr, r24, 90 * D).shift(14 * D)       # the 90 days before the current 14
    s = -(np.log(vr_now) - np.log(vr_base))
    liquid = panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D >= 20e6
    old = panel["age_days"] >= 120
    return s.where(liquid & old & np.isfinite(s))
