r"""Cross-sectional funding-volatility (disagreement) book: long coins whose funding has been calm, short coins whose
funding swings, 7-day hold.

Mechanism (new, C17 in the hypothesis library; Diether-Malloy-Scherbina 2002 dispersion of opinion, Miller 1977):
a coin whose perp funding flips between paying longs and paying shorts within two weeks is a leverage battleground.
The marginal holder there is a short-horizon leveraged speculator whose demand moves with the latest swing; the
price embeds the optimists' valuation during their bursts (funding spikes positive) and the exits come as forced
unwinds. Calm funding means the open interest is held by hedgers / carry holders who do not chase. Expected: high
funding-volatility coins underperform low funding-volatility coins over the following week.

Score = -(std of the hourly-normalised settled funding rate over 14 days), ranked across coins at each bar;
higher score = calmer funding = long. Universe: 7-day mean Binance quote volume >= $5M/day (a funding series on a
thinner perp is the market maker's quote, not a crowd) and >= 30 days listed (young perps' funding is set by the
launch, see the young-listing results). Not a carry book: the funding LEVEL is not ranked (a coin with a high but
stable funding is long here), and the screen charges the funding the book pays.

Thresholds fixed before exploring: 14 days (two weeks of settlements: 42 at 8 h, 84 at 4 h), $5M, 30 days, 7-day
horizon (positioning effects in the library resolved over days, C-family).
"""
import numpy as np
import pandas as pd

NAME = "xs_funding_disagreement"
KIND = "cross"
FAMILY = "funding_oi"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "equal"
MIN_COINS = 10
WARMUP_DAYS = 30
CONFIRM = {"horizon": 10080, "side": "follow"}
MECHANISM = {
    "counterparty": "short-horizon leveraged speculators in coins whose perp funding keeps flipping sign / size "
                    "(a leverage battleground), who buy the optimistic bursts and leave through forced unwinds",
    "why_they_lose": "with dispersed opinions and leverage the price embeds the optimists' bursts (Miller 1977, "
                     "Diether et al. 2002); the exits are forced (stops, liquidations) and sell at the worst moment",
    "why_not_arbitraged": "shorting a battleground coin means paying volatile funding and facing squeezes; the "
                          "spread is a slow weekly drift that HFT and carry desks do not target",
    "cost_budget_bps": "turnover of a 14-day std rank is low (~0.3-0.5 per week) x ~9 bps HL taker round trip = "
                       "~4 bps per week plus funding; needs > ~30 bps per 7 days gross",
    "kill_rule": "explore t_day < 2 at 7 d, or a single leg carrying the result, or forward paper below 0 after "
                 "12 weekly rebalances",
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    f = panel["funding_h"]
    fvol = f.rolling(24 * 14, min_periods=24 * 10).std()
    qv = panel["quote_volume"].rolling(24 * 7, min_periods=24 * 3).mean() * 24
    ok = (qv >= 5e6) & (panel["age_days"] >= 30) & panel["close"].notna()
    return (-fvol).where(ok)
