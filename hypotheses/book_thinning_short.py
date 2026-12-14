r"""Book thinning in old coins (market-maker withdrawal), short 7 days.

Event: an old Binance perp (listed >= 180 d) whose 1-minute price noise jumps relative to its hourly volatility.
Measured by the variance ratio VR = (sum of squared 1m log returns) / (sum of squared 1h log returns) over the last
7 days. In a deep, market-made book 1-minute returns add up to the hourly variance (VR ~ 1); when the designated
market maker leaves (paid MM contracts typically run 6-12 months and are not renewed when a project runs out of
money) quotes widen and the price bounces between thin levels, so 1m variance rises relative to hourly variance.
Event = VR_7d >= 1.5 AND VR_7d >= 1.5 x VR_90d (own baseline), first time (refractory 30 d). The ratio is used
instead of volume or Amihud on purpose: it does not fire on a plain volume drop (`delist_risk_short`, L11) or a
volatility spike (both legs scale together); it fires when the book itself gets worse.

Expected move: down over the next week. Who loses: holders who read price and volume but not book quality. A
missing market maker means (1) no inventory absorbing sell flow, (2) a project that stopped paying for liquidity
(often a project winding down), and (3) Binance's listing review explicitly scores liquidity / spread, so this is a
precursor of the monitoring tag (L20: +1890 bps @7d after the tag) days or weeks before the notice.

Thresholds chosen from the mechanism before looking (1.5 = noise adds half again the hourly variance; 1.5x own
90 d level = a regime change, not a coin that always had a thin book). One caveat stated up front: a falling price
makes the tick size relatively larger, which also raises 1m bounce variance; the same-age excess column and the
event count by year are what to read.
Explore 2026-12-14 (run 20261214-100108), UNIVERSE all, hourly entry.
"""
import numpy as np
import pandas as pd

NAME = "book_thinning_short"
FAMILY = "listing_event"      # delisting-review precursor, same family as delist_risk_short (L11)
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 30 * 1440
WARMUP_DAYS = 91
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "holders of old coins who watch price and volume but not book quality, and the project that "
                    "stopped paying its market maker",
    "why_they_lose": "without the MM nobody absorbs sell flow, and a thin book / wide spread is a stated Binance "
                     "listing-review criterion: the monitoring tag and delisting usually follow (L20 / L3 moves)",
    "why_not_arbitraged": "illiquid coins, small capacity, squeeze risk in thin books; large funds cannot short them "
                          "at size, and book quality is not on standard dashboards",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip + 7 d funding; needs > 100 bps gross @7d",
    "kill_rule": "confirm-year mean <= 0 or same-age excess t < 1; forward mean net < 0 after 30 HL events",
}
DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    lc = np.log(bars["close"].ffill())
    r1 = lc.diff().fillna(0.0)
    hour_end = bars.index.minute == 59
    r60 = (lc - lc.shift(60)).where(hour_end, 0.0).fillna(0.0)
    v1_7 = (r1 ** 2).rolling(7 * DAY, min_periods=7 * DAY).sum()
    v60_7 = (r60 ** 2).rolling(7 * DAY, min_periods=7 * DAY).sum()
    v1_90 = (r1 ** 2).rolling(90 * DAY, min_periods=90 * DAY).sum()
    v60_90 = (r60 ** 2).rolling(90 * DAY, min_periods=90 * DAY).sum()
    vr7 = v1_7 / v60_7.where(v60_7 > 0)
    vr90 = v1_90 / v60_90.where(v60_90 > 0)
    cond = (vr7 >= 1.5) & (vr7 >= 1.5 * vr90) & (bars["listed_days"] >= 180) & hour_end
    cond = cond.fillna(False).astype(bool)
    if not cond.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[cond.to_numpy()])
