r"""Idiosyncratic crash follow-through: short a coin the first time in 7 days it falls >= 20 % vs BTC within 24 h
while BTC itself is calm (BTC 24h return >= -3 %). Event file, HL universe, entry hourly, short, 3 days.

Mechanism (F6 read the other way; partly post hoc, stated). `capitulation_low_long` (2026-12-11) found that a single
coin's capitulation (90-day low on 3x volume) has a positive event mean only because of market-wide crash days, and a
negative batch-weighted mean: isolated crashes keep falling. That result motivates this file, so the direction is post
hoc; the definition here is new and was fixed before exploring it: a large coin-specific drop on a calm BTC day is
news (exploit, team or unlock-holder selling, delisting rumour, failed product). The sellers who know the news keep
distributing for days, while dip buyers anchor on the pre-crash price and supply them with bids.

Who loses: dip buyers anchoring on the old price (retail, mean-reversion bots).
Why it is not arbitraged: after a -20 % day the perp is volatile and short squeezes are common, funds avoid shorting
small alts after news, and the information is coin-specific (needs reading, not speed).

Thresholds from the mechanism before looking: -20 % vs BTC in 24 h (a clear news-sized drop on any HL coin), BTC calm
(not F5 market deleveraging, which rebounds), one event per coin per 7 days. Survivorship: the HL universe is coins
that still trade today, so crashed-and-delisted coins are missing; this biases the short side DOWN (pessimistic).
"""
import numpy as np
import pandas as pd

NAME = "idio_crash_follow"
FAMILY = "other"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 2
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "dip buyers who anchor on the pre-crash price after coin-specific bad news",
    "why_they_lose": "the crash is information (exploit, insider/unlock selling, delisting risk); informed sellers keep "
                     "distributing for days into their bids",
    "why_not_arbitraged": "post-crash squeeze risk and coin-specific reading; funds avoid shorting small alts after news",
    "cost_budget_bps": "HL taker round trip ~15-30 bps plus funding (often negative after a crash, i.e. shorts pay); "
                       "needs > 60 bps gross at 3 d",
    "kill_rule": "confirm-year mean net <= 0 at 3 d, or forward mean net < 0 after 30 HL events",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    rel = np.log(bars["close"] / bars["btc_close"])
    ex24 = np.exp(rel - rel.shift(DAY)) - 1
    btc24 = bars["btc_close"] / bars["btc_close"].shift(DAY) - 1
    hit = ((ex24 <= -0.20) & (btc24 >= -0.03)).fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
