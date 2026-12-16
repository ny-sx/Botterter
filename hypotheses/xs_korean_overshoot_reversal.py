r"""K4: among coins that Korean retail can buy on Upbit KRW, 3-day winners overshoot and revert (cross, 3 d).

Rank only coins listed on Upbit KRW at the bar (finite `kimchi`), liquid on Binance (>= $5M/day): score = minus the
3-day return vs the cross-sectional median, so follow = long the 3-day losers, short the 3-day winners, 3-day hold.

Counterparty: Korean retail (Upbit has the largest retail spot volume per coin in the world for many alts and is known
for momentum chasing; KRW capital controls keep it a captive clientele) chases coins that just rose and dumps those
that just fell. Their flow pushes the Upbit price and, through coin-transfer arbitrage, the offshore price beyond what
information justifies; the overshoot reverts when the arbitrage capacity and the attention fade. Coins without a KRW
market lack this clientele, so the reversal should be stronger inside the Upbit set than in the whole market
(the plain 3-day reversal on all coins, `xs_reversal_3d`, is dead after costs).

New angle vs the record: the kimchi files (`kimchi_spike_follow`, `xs_kimchi_persistent_demand`, factor
`kimchi_contrarian`) used the premium LEVEL as the signal; here the premium only defines the clientele (who can trade
the coin) and the signal is the price overshoot. Limitation: `up_klines` contains only coins listed on Upbit KRW today
(delisted Upbit markets missing), so the set is today's survivors from 2023-12 on.
"""
import numpy as np
import pandas as pd

NAME = "xs_korean_overshoot_reversal"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 30
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long high scores = long 3-day losers
MECHANISM = {
    "counterparty": "Korean retail on Upbit KRW chasing 3-day winners and dumping 3-day losers among the coins it can buy",
    "why_they_lose": "captive momentum-chasing clientele (KRW capital controls) pushes prices beyond information; coin-transfer arbitrage exports the overshoot offshore and it reverts as attention fades",
    "why_not_arbitraged": "transfer arbitrage is capacity-limited and slow (withdrawal limits, KRW controls), and fading retail momentum in alts is squeeze-prone",
    "cost_budget_bps": "3-day turnover ~1 x ~10 bps round trip on liquid HL coins; needs > 20 bps per period gross",
    "kill_rule": "t_day < 2 at 3 d or one leg alone in the explore; in a strategy, 3 consecutive months negative after costs",
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    r3 = np.log(close / close.shift(72))
    upbit = panel["kimchi"].notna()
    liquid = panel["quote_volume"].rolling(24 * 7, min_periods=24 * 3).mean() * 24 > 5e6
    ok = upbit & liquid
    r3 = r3.where(ok)
    return -(r3.sub(r3.median(axis=1), axis=0))
