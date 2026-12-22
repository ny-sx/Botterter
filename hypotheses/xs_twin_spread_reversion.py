r"""X5 (new, 2026-12-22): distance / pairs book (Gatev-Goetzmann-Rouwenhorst). Each coin is compared with its closest
twins: the 3 coins with the highest trailing 60-day correlation of 4 h market-relative returns (at least 0.3 AFTER
the common alt move is removed, so the link is a shared narrative or holder base, not alt beta). Score = minus the
60-day z-score of log(coin / twin basket). Long the coin that fell behind its twins, short the one that ran ahead.

Who loses: holders who rotate between substitutes (they sell the lagging twin to chase the leading one) and pay for
immediacy; the spread closes when new money picks the cheaper substitute. Difference from the dead files:
`xs_sector_catchup` used a hand-made map and hourly / 1-3 d leader moves; `xs_reversal_3d` compares a coin with ALL
coins over 3 days. Here the peer is chosen from data known at the bar and the gap is a 60-day level, which needs a
persistent link. `xs_decoupled_residual_follow` argues the opposite sign for coins whose link broke, so a link floor
is required. Thresholds chosen before looking: 60 d, 3 twins, correlation floor 0.3, 7 d hold.
Expected shape (mean reversion): the gain grows to ~7 d; both legs contribute.
"""
import numpy as np
import pandas as pd

NAME = "xs_twin_spread_reversion"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 240
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 70
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long the laggard twin, short the leader
MECHANISM = {
    "counterparty": "holders rotating between substitute coins who sell the lagging twin to chase the leading one",
    "why_they_lose": "they pay for immediacy to swap two claims on the same narrative; new money later prefers the "
                     "cheaper substitute",
    "why_not_arbitraged": "alt pairs break for good (unlocks, news), so pair desks keep to majors and short holding "
                          "periods",
    "cost_budget_bps": "turnover ~1 per 7 d x HL taker ~12 bps = ~12-15 bps; needs > 30 bps gross per week",
    "kill_rule": "explore t_day < 2 at 7 d, or confirm-year mean net per week <= 0",
}
D = 6                 # 4 h bars per day
N, TWINS, FLOOR = 60 * D, 3, 0.3


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    liquid = (panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D >= 20e6) & (panel["age_days"] >= 60)
    if "BTC" in liquid:
        liquid["BTC"] = False
    lp = np.log(close)
    lr = lp.diff()
    rel = lr.sub(lr.where(liquid).mean(axis=1), axis=0)
    out = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    midnight = np.flatnonzero(close.index.hour == 20)   # the bar that closes at 00:00 UTC: every horizon rebalances there
    for t in midnight:
        if t < N:
            continue
        w = slice(t - N + 1, t + 1)
        ok = liquid.columns[liquid.iloc[t].to_numpy() & (rel.iloc[w].notna().sum().to_numpy() >= 0.95 * N)]
        if len(ok) < 10:
            continue
        c = np.array(rel.iloc[w][ok].corr())
        np.fill_diagonal(c, -np.inf)
        p = lp.iloc[w][ok].ffill().bfill().to_numpy()
        p = p - p[0]
        for j, coin in enumerate(ok):
            top = np.argsort(-c[j])[:TWINS]
            top = top[c[j][top] >= FLOOR]
            if len(top) == 0:
                continue
            spread = p[:, j] - p[:, top].mean(axis=1)
            sd = spread.std()
            if sd > 0:
                out.iat[t, out.columns.get_loc(coin)] = -(spread[-1] - spread.mean()) / sd
    return out
