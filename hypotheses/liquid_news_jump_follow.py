r"""Liquid-coin minute news jump follows through (new N2; the liquid-coin counterpart of P6 / P7).

Event: an established (>= 90 d), liquid (Binance 30d mean >= $50M/day) coin moves >= 4 % against BTC within five
minutes on >= 15x its normal 5-minute volume, while BTC itself is calm (|BTC 5-min| <= 0.5 %, so the minute is not a
market-wide liquidation minute: the P7 lesson of 2026-12-16). Both directions; direction = sign of the jump.
Trade from the first HH:11 >= 15 min later (hourly runtime), follow, hold 1 day.

Why a different result from P6 is expected: in thin coins a minute burst is cheap to organise and carries no
information (P6 round-trips, confirmed). In a coin trading >= $50M/day, moving the price 4 % vs BTC in five minutes
needs real size: it is almost always coin-specific news (exchange listing elsewhere, ETF / treasury purchase,
partnership, hack, unlock news, exploit). Evidence in our record that points this way: `thin_pump_fade_hl` (P3b, HL
coins' 24 h pumps CONTINUE, 10 events), `lottery_fade` (24 h +15 % fade dead), `idio_crash_follow` (N1 at 24 h, dead
but without the volume/minute filter).

Who loses: liquidity providers and stat-arb / mean-reversion bots that fade large minute moves (they learned that most
minute spikes revert, which is true for thin coins), plus slow holders who re-anchor on the pre-news price and sell
into the news (Hong-Stein gradual information diffusion; analysts' underreaction).

Thresholds chosen from the mechanism, before looking: 4 % is ~ 10 x a liquid alt's typical 5-min sd; 15x volume is
half the P6 bar (liquid coins have deeper normal flow); $50M/day ~ the HL top-30 liquidity; BTC calm 0.5 %.
"""
import numpy as np
import pandas as pd

NAME = "liquid_news_jump_follow"
FAMILY = "other"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [240, 1440, 4320]
REFRACTORY_MINUTES = 1440
WARMUP_DAYS = 31
CONFIRM = {"horizon": 1440, "side": "follow"}
MECHANISM = {
    "counterparty": "mean-reversion bots / liquidity providers that fade large minute moves, and holders who re-anchor on the pre-news price and sell into coin-specific news",
    "why_they_lose": "in a liquid coin a 4 % five-minute jump vs BTC on 15x volume is information, not an organised burst; information is absorbed over hours to days (underreaction), so faders and anchored sellers supply the move at a discount",
    "why_not_arbitraged": "the fast part is taken by news bots in seconds; what is left is a slower drift that is risky to hold (headline reversal, BTC beta) and that mean-reversion desks are on the wrong side of by design",
    "cost_budget_bps": "HL liquid tier ~10-15 bps round trip plus the BTC hedge, no funding at 1 d; needs > 30 bps gross at 1 d",
    "kill_rule": "same-age excess t < 2 at 1 d in the explore, or forward mean net < 0 after 30 HL events",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    qv = bars["quote_volume"].fillna(0.0)
    v5 = qv.rolling(5, min_periods=5).sum()
    base5 = qv.rolling(DAY, min_periods=DAY).sum().shift(5) / (DAY / 5)       # prior-24 h mean 5-min volume
    base30 = qv.rolling(DAY, min_periods=DAY).sum().shift(DAY).rolling(30 * DAY, min_periods=29 * DAY).mean()
    rel = np.log(bars["close"] / bars["btc_close"])
    ex5 = np.exp(rel - rel.shift(5)) - 1
    btc5 = bars["btc_close"] / bars["btc_close"].shift(5) - 1
    hit = ((bars["listed_days"] >= 90) & (base30 >= 50e6) & (base5 > 0) & (v5 >= 15 * base5)
           & (ex5.abs() >= 0.04) & (btc5.abs() <= 0.005))
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    idx = bars.index[hit.to_numpy()]
    return pd.DataFrame({"direction": np.sign(ex5[idx]).astype(int)}, index=idx)
