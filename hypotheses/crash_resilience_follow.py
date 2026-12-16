r"""Crash resilience reveals an unconstrained buyer (event, new F7): when BTC has fallen >= 5 % over 24 h, a coin
that is still up over the same 24 h ("green on a red day") is long vs BTC for 7 days; mirror: when BTC has risen
>= 5 % over 24 h, a coin that is down over the same 24 h ("red on a green day") is short. Hourly entry.

Mechanism. A market-wide BTC move forces flows in every alt (liquidations, de-risking, beta-chasing). A coin that
moves AGAINST such a move must have a large one-sided participant who does not care about the market: a treasury or
team buying back, an accumulating fund, an unlock seller or a distributing whale. Such participants work orders over
days, so the coin should keep drifting their way after the market move ends. Who loses: the holders who sold it into
the crash with everything else (or bought it in the rally with everything else) and the late counter-trend traders.
Different from F5 `crash_overshoot_rebound` (everything rebounds after a crash), F5b `xs_beta_overshoot_reversal`
(long high BETA after a BTC move; its short leg = low-beta coins lost -62.6 bps, i.e. resilient coins kept rising,
which is the prior that motivated this file, stated) and F6 capitulation: this file conditions on the REALISED
counter-move, not on beta, and follows it.

Thresholds before looking (round numbers): BTC 24 h log move <= -5 % / >= +5 %, coin 24 h return >= 0 / <= 0 in
absolute terms, decision on full hours, refractory 3 d per coin and direction, 7 d horizon (orders worked over days),
coins >= $10M/day on Binance and >= 30 days listed. Events cluster on few days (a market-wide trigger): the
day-clustered t and the same-age excess decide, not the event count.
"""
import numpy as np
import pandas as pd

NAME = "crash_resilience_follow"
FAMILY = "other"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 3 * 1440
WARMUP_DAYS = 31
CONFIRM = {"horizon": 10080, "side": "follow"}
ENTRY = "hourly"
MECHANISM = {
    "counterparty": "holders who sell a coin into a market-wide crash (or buy it in a rally) along with everything "
                    "else, against a large one-sided participant (buyback, accumulator, distributor) who keeps working",
    "why_they_lose": "the counter-market move reveals a patient order that is not finished; they trade against it",
    "why_not_arbitraged": "the signal fires during market stress, when capital and attention are scarce, and the "
                          "event count is small (a few dozen crash / rally days a year)",
    "cost_budget_bps": "one HL round trip ~15-25 bps + 7 d funding on the hedged leg; needs > 100 bps per event",
    "kill_rule": "confirm-year mean <= 0 or same-age excess t < 1; forward: 50 events with mean <= 0",
}
UNIVERSE = "hl"


def events(bars: pd.DataFrame) -> pd.DataFrame:
    c = bars["close"]
    b = bars["btc_close"]
    n = 1440
    btc24 = np.log(b / b.shift(n))
    coin24 = np.log(c / c.shift(n))
    vol30 = bars["quote_volume"].rolling(30 * 1440, min_periods=10 * 1440).mean() * 1440
    ok = (bars["listed_days"] >= 30) & (vol30 >= 10e6) & (bars.index.minute == 0)
    long_ = ok & (btc24 <= -0.05) & (coin24 >= 0)
    short_ = ok & (btc24 >= 0.05) & (coin24 <= 0)
    d = pd.Series(0, index=bars.index)
    d[long_] = 1
    d[short_] = -1
    d = d[d != 0]
    return pd.DataFrame({"direction": d.astype(int)}, index=d.index)
