r"""C14b (new detector, 2026-12-22): the end of a long hedged-supply regime. A coin whose settled funding averaged
<= -0.5 bp/h (about -44 % a year) over the previous 14 days, and was below zero on at least 80 % of that time, has
now had non-negative funding for 48 hours. Long, hourly entry, hold 7 days.

Mechanism. Weeks of deeply negative funding mean somebody pays a large carry to stay short: airdrop / vesting holders
and market makers with loaned tokens who hedge spot they cannot sell yet. When the hedge is lifted they buy back the
perp and the overhang is gone; funding returns to normal. Who loses: directional shorts who joined because "supply is
coming" and stay short after the hedgers have left. Difference from `hedge_unwind_long` (C14, dead): that file used a
24 h OI drop, which only picked market-wide liquidation days (66 events on 19 days). The funding regime itself is
coin-specific and dates back to 2023-12. Difference from `neg_funding_supply_short`: that one is the START of the
regime. The funding family is otherwise dead on this data, so the prior is low. The competing outcome is that the
hedgers now sell the spot they held (both legs are closed), which would make the move ~0 or negative.
Thresholds chosen before looking: 14 d, -0.5 bp/h, 80 %, 48 h, >= 30 days listed; refractory 14 days.
Expected shape: event effect in same-age excess at 3-7 d.
"""
import numpy as np
import pandas as pd

NAME = "hedge_release_long"
FAMILY = "funding_oi"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 14 * 1440
WARMUP_DAYS = 17
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long
MECHANISM = {
    "counterparty": "directional shorts who joined hedgers of locked / loaned tokens and stay short after they left",
    "why_they_lose": "the hedgers' supply overhang has ended and the shorts no longer collect a crowd's price "
                     "pressure; they must buy back",
    "why_not_arbitraged": "nobody publishes when a hedge ends; the coin looks weak and small",
    "cost_budget_bps": "HL taker ~12-25 bps round trip, funding ~0; needs > 40 bps gross excess at 7 d",
    "kill_rule": "same-age excess t < 2 in the explore window, or forward mean net < 0 after 30 HL events",
}
DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    f = bars["funding_rate_h"]
    if f.notna().sum() < 17 * DAY:
        return empty
    past = f.shift(2 * DAY)
    mean14 = past.rolling(14 * DAY, min_periods=13 * DAY).mean()
    neg14 = (past < 0).astype(float).where(past.notna()).rolling(14 * DAY, min_periods=13 * DAY).mean()
    calm = f.rolling(2 * DAY, min_periods=2 * DAY).min() >= 0
    hit = (mean14 <= -0.5e-4) & (neg14 >= 0.8) & calm & (bars["listed_days"] >= 30)
    hit = hit.fillna(False).to_numpy()
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": 1}, index=bars.index[hit])
