r"""Leveraged cost-basis overhang (new C13, cross): rank coins by how far the price is from the average entry price
of the perp positions that are open now, estimated from open-interest changes; long the coins far ABOVE it, short
the coins far BELOW it, 3 days.

Score = log(close / E), where E is an OI-weighted entry price built hourly from Binance open interest in coins:
- when OI rises by dOI, the new positions are assumed opened at this bar's close: E <- (E*OI_prev + P*dOI) / OI;
- when OI falls, positions are assumed closed at the average (E unchanged);
- every hour 1/336 of the book is assumed to roll over at the current price (a two-week typical holding period for
  perp positions, chosen from the mechanism, not from results): E <- E + (P - E) / 336.
Liquid coins only (7-day mean daily volume >= $20M, as in `xs_oi_confirmed_trend`). OI history from 2024-12 (one
explore year, ~115 3-day periods). inv-vol legs.

How this differs from what failed: `xs_capital_gains_overhang` (Grinblatt-Han, 90 d volume VWAP: spot-style
holders, unlevered) was weak (t 1.15); `xs_oi_confirmed_trend` (3 d return x sign of 3 d OI change) was flat. Here
the anchor is where the CURRENTLY OPEN leveraged positions were built, including positions opened weeks ago.

Who is on the other side: the side of the recently built perp book that is underwater. Perp positions are levered,
so the losing side cannot wait: when price sits well above the book's entry, the shorts opened there are under
margin pressure and their stops / liquidations / capitulation are buy orders; below it, the longs' are sell orders.
The profitable side is not forced to act. So the distance from the leveraged cost basis is pending forced flow in
the direction of the distance (follow). A disposition-effect reading (profitable side takes profit) predicts the
opposite; the screen decides which dominates.

Why not arbitraged: the entry estimate needs OI history per coin and is noisy; it lives in mid / small caps where
the forced flow matters relative to depth; it is a slow, crowded-looking momentum cousin that quant books avoid in
alts because of crash risk.
"""
import numpy as np
import pandas as pd

NAME = "xs_oi_entry_overhang"
KIND = "cross"
FAMILY = "funding_oi"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 30
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long price far above the leveraged entry
MECHANISM = {
    "counterparty": "the underwater side of the currently open perp book (shorts opened below the price, longs "
                    "opened above it)",
    "why_they_lose": "levered positions cannot wait out a loss: stops, margin calls and liquidations of the losing "
                     "side are flow in the direction of the distance from their entry",
    "why_not_arbitraged": "needs per-coin OI history and a noisy entry estimate; acts in mid / small caps where "
                          "forced flow matters relative to depth; momentum-like crash risk",
    "cost_budget_bps": "turnover ~1 per 3 d x ~11 bps round trip on liquid coins; needs > 20 bps gross per period",
    "kill_rule": "t_day < 3 in explore (then dropped); later: 2 consecutive quarters of negative net in paper",
}
D = 24
ROLL = 1.0 / 336.0


def _entry(price: np.ndarray, oi: np.ndarray) -> np.ndarray:
    """Recursive OI-weighted entry price, column-wise, causal (row t uses rows <= t only)."""
    n, m = price.shape
    out = np.full((n, m), np.nan)
    e = np.full(m, np.nan)
    prev = np.full(m, np.nan)
    for t in range(n):
        p, q = price[t], oi[t]
        ok = np.isfinite(p) & np.isfinite(q) & (q > 0)
        start = ok & ~np.isfinite(e)
        e[start] = p[start]
        cont = ok & np.isfinite(prev) & ~start
        d = np.where(cont, q - prev, 0.0)
        up = cont & (d > 0)
        e[up] = (e[up] * prev[up] + p[up] * d[up]) / q[up]
        e[cont] = e[cont] + (p[cont] - e[cont]) * ROLL
        prev = np.where(ok, q, prev)
        out[t] = np.where(ok, e, np.nan)
    return out


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    oi = panel["oi_usd"] / close
    e = pd.DataFrame(_entry(close.to_numpy(float), oi.to_numpy(float)), index=close.index, columns=close.columns)
    # the estimate needs ~2 weeks of OI before it means anything: count valid OI hours per coin
    seen = oi.notna().cumsum()
    liquid = panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D >= 20e6
    s = np.log(close / e).where(liquid & (seen >= 14 * D))
    if "BTC" in s:
        s["BTC"] = np.nan
    return s
