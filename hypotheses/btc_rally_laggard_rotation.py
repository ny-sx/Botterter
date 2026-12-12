"""Wealth-effect rotation after a BTC rally (new W2; market timing for lagging old alts vs BTC).

Event: BTC has risen >= 15 % over 14 days while an old coin (Binance perp >= 365 days) has lagged BTC by >= 10
points over the same 14 days. Trade: long the coin, BTC-hedged, from the first HH:11, hold 1-7 days.

Mechanism (the crypto "rotation" folk story, never tested here): holders who made money on BTC rotate part of the
gain into alts with a lag of days to weeks, starting with old, familiar large caps that have not moved yet; the lag
exists because rotation is a portfolio decision, not a reflex. Who loses: holders of lagging alts who sell them to
chase BTC at the top of its run (and BTC late buyers when the flow turns).

Different from tested files: `btc_diffusion_slow` (D1, 1-12 h laggards after a 60-minute BTC move: t 0.0) and
`xs_beta_overshoot_reversal` (cross, beta-implied overshoot over 3 d) measure fast diffusion; this is a slow, 2-week
regime trigger with a 1-week hold. Prior: 2024-25 was an alt bear vs BTC, so the test is adverse for the long side
and the screen's day clustering makes the effective sample the number of BTC rally episodes (~10-15): expect weak
power. Thresholds from the story before looking (15 % BTC, 10 points lag, 14 days, coins >= 1 year old).
"""
import numpy as np
import pandas as pd

NAME = "btc_rally_laggard_rotation"
FAMILY = "other"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 14 * 1440
WARMUP_DAYS = 15
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long the lagging alt vs BTC for 7 days
MECHANISM = {
    "counterparty": "holders who sell lagging old alts to chase BTC late in its rally",
    "why_they_lose": "BTC gains are rotated into familiar alts with a lag of days to weeks (portfolio decisions, "
                     "not reflexes), so lagging alts catch up after the BTC run",
    "why_not_arbitraged": "the timing of rotation is uncertain and the trade fights the dominant BTC trend; few "
                          "episodes a year, so systematic funds cannot size it",
    "cost_budget_bps": "HL taker ~10-20 bps round trip + 7 d funding; needs > 80 bps gross at 7 d",
    "kill_rule": "confirm-year mean <= 0 at 7 d, or BTC ETF flows replace on-chain rotation (alts decouple)",
}
DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    c, b = bars["close"], bars["btc_close"]
    rb = b / b.shift(14 * DAY) - 1
    rc = c / c.shift(14 * DAY) - 1
    cond = ((rb >= 0.15) & (rc - rb <= -0.10) & (bars["listed_days"] >= 365)).fillna(False).astype(bool)
    hit = cond & ~cond.shift(1, fill_value=False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": 1}, index=bars.index[hit.to_numpy()])
