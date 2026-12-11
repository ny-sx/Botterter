r"""Price delay (Hou & Moskowitz 2005) beyond liquidity: rank coins by how much of their hourly co-movement with BTC
arrives LATE (1-3 hours after BTC moves) rather than in the same hour, after removing what their trading volume
already explains (cross-sectional residual on log 7-day volume, every bar). Follow = long the delayed coins, short
the instantly-repriced ones; inverse-volatility legs; 7-day hold.

Who is on the other side: the mechanism in equities is neglect. Few arbitrageurs and market makers watch a delayed
coin, so investors who hold it bear risk that is not diversified away by an informed marginal trader and demand a
premium; the coins that reprice instantly are the crowded, actively market-made favourites whose holders pay up for
liquidity and attention. The `size_liquidity` factor (long liquid coins works, t 2.2) shows that in crypto plain
illiquidity is a LOSER characteristic (bleeding, dying projects), so this file residualises delay on volume: it
asks whether slow information diffusion is priced once size is held fixed. D1 (`btc_diffusion_slow`) tested the
delay as a short-term trade (laggards do not catch up within hours); this is the risk premium over a week, not the
catch-up.

Delay = (c1^2 + c2^2 + c3^2) / (c0^2 + c1^2 + c2^2 + c3^2), c_k = 30-day rolling correlation of the coin's hourly
log return with BTC's return k hours earlier. Window and lags from the paper (weekly lags 1-4 there; hourly 1-3 here,
because crypto reprices in minutes). Chosen before looking.
"""
import numpy as np
import pandas as pd

NAME = "xs_price_delay"
KIND = "cross"
FAMILY = "lead_lag"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 31
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long delayed (neglected) coins
MECHANISM = {
    "counterparty": "holders of the instantly-repriced, heavily market-made favourites, who pay for liquidity and "
                    "attention; neglected coins must offer a premium to be held",
    "why_they_lose": "attention and liquidity preference: they overpay for coins everybody watches",
    "why_not_arbitraged": "the long leg is in neglected coins that big funds cannot size into; a weekly book with "
                          "slow turnover gives no headline signal",
    "cost_budget_bps": "weekly rebalance, turnover ~0.5-1 per period x ~15-25 bps = ~10-25 bps per week",
    "kill_rule": "confirm-year mean <= 0 at 7 d, or one leg carrying all the return",
}
D = 24
W = 30 * D


def _roll_corr(x: pd.DataFrame, y: pd.Series) -> pd.DataFrame:
    """Rolling correlation of each column of x with y over W bars (pairwise complete within the window)."""
    yy = pd.DataFrame(np.repeat(y.to_numpy()[:, None], x.shape[1], axis=1), index=x.index, columns=x.columns)
    m = x.notna() & yy.notna()
    x, yy = x.where(m), yy.where(m)
    r = lambda f: f.rolling(W, min_periods=20 * D).mean()
    mx, my = r(x), r(yy)
    cov = r(x * yy) - mx * my
    vx = r(x * x) - mx * mx
    vy = r(yy * yy) - my * my
    return cov / np.sqrt(vx * vy)


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    if "BTC" not in close:
        return close * np.nan
    lr = np.log(close / close.shift(1))
    btc = lr["BTC"]
    c2 = [ _roll_corr(lr, btc.shift(k)) ** 2 for k in range(4) ]
    lag = c2[1] + c2[2] + c2[3]
    delay = lag / (c2[0] + lag)
    vol = np.log(panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean())
    ok = delay.notna() & vol.notna() & (vol > np.log(2e5))   # >= ~$5M/day
    ok["BTC"] = False
    d, v = delay.where(ok), vol.where(ok)
    dm, vm = d.sub(d.mean(axis=1), axis=0), v.sub(v.mean(axis=1), axis=0)
    beta = (dm * vm).sum(axis=1) / (vm * vm).sum(axis=1)
    resid = dm - vm.mul(beta, axis=0)
    return resid
