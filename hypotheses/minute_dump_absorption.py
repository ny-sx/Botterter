r"""Block-dump absorption: buy a coin after a single 1-minute market sell that is far larger than its normal flow:
1m quote volume >= 30x the coin's mean 1m volume over the previous 24 h, the minute falls >= 1.5 % vs BTC, and
<= 30 % of that minute's volume is taker buys (one-sided selling). Event file, HL universe, entry hourly, long, 1 day.

Mechanism (new: inventory / price-pressure reversal of a one-off impatient seller; not a level or breakout). A fund
unwinding, an unlock recipient or a liquidated account that dumps size with one market order pays a temporary price
impact: the makers who absorb it widen and shade their quotes, then sell the inventory back as normal flow returns.
If the seller is uninformed (one-off liquidity need), the impact partly reverts over hours. Earlier tests of stop
clusters (`stop_break_fade`) and premium dislocations died at gross ~0, but those were levels and continuous signals;
this one is a single identifiable forced trade. The hourly entry gives up the first part of the reversion, so the test
asks whether enough of it is left after up to an hour.

Who loses: the impatient block seller (pays the impact). Who earns: liquidity providers over hours, which a small,
patient account can be.
Why it is not arbitraged at the 1-hour-plus scale: fast makers revert the first minutes; the slower part carries
the risk that the seller was informed (the dump starts a news move), which makes inventory holders cut size.

Thresholds before looking: 30x minute volume (one trade dominates a day's flow rate), -1.5 % in one minute vs BTC
(a visible impact on any HL coin), taker-buy share <= 30 % (the minute is a sell), coin trades >= $2M a day (so
30x is a real block, not a dust print), one event per coin per day. If informed selling dominates, the follow side
(long) is negative and the fade (short) positive: that is a valid finding too, but only the long side is
pre-registered.
"""
import numpy as np
import pandas as pd

NAME = "minute_dump_absorption"
FAMILY = "other"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [240, 1440, 4320]
REFRACTORY_MINUTES = 1440
WARMUP_DAYS = 2
CONFIRM = {"horizon": 1440, "side": "follow"}   # follow = trade `direction` = long
MECHANISM = {
    "counterparty": "a one-off impatient seller (fund unwind, unlock recipient, liquidated account) who dumps size "
                    "with a market order",
    "why_they_lose": "they pay a temporary price impact that makers recover by reselling the inventory over hours",
    "why_not_arbitraged": "fast makers take the first minutes; the hours-long part carries the risk that the seller "
                          "was informed, so inventory holders cut size",
    "cost_budget_bps": "HL taker round trip ~15-25 bps (maker-first entry halves it); needs > 40 bps gross at 1 d",
    "kill_rule": "confirm-year mean net <= 0 at 1 d, or forward mean net < 0 after 50 HL events",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    qv = bars["quote_volume"].fillna(0.0)
    base = qv.rolling(DAY, min_periods=DAY - 60).mean().shift(1)
    rel = np.log(bars["close"] / bars["btc_close"])
    r1 = np.exp(rel - rel.shift(1)) - 1
    buy_share = bars["taker_buy_quote_volume"] / qv.where(qv > 0)
    hit = (qv >= 30 * base) & (base * DAY >= 2e6) & (r1 <= -0.015) & (buy_share <= 0.30)
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": 1}, index=bars.index[hit.to_numpy()])
