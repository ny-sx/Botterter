r"""Whale concentration among Binance's top traders: follow the size, not the head count.

Binance publishes two long/short ratios for its top 20 % of accounts (by margin balance): `top_ls_positions`
(long notional / short notional) and `top_ls_accounts` (number of net-long accounts / net-short accounts). Their log
gap d = ln(top_ls_positions / top_ls_accounts) is a stable trait of each coin (per-coin median -0.45 .. +0.39, per-coin
sd ~0.34; research/chk_whale_div.py, no outcomes). A sudden move of d away from its own month means that the LARGEST
of the top accounts have taken one side with size while the head count of top accounts did not follow: a few big
accounts (project-linked wallets, market makers with inventory knowledge, funds with information) are loading.
Event: d leaves its trailing 30-day distribution (z >= 3 against the 30-day mean / sd of the 5-minute series) AND
moves >= 0.5 in log from its 30-day median (the size ratio moved >= 65 % relative to the count ratio); direction =
the sign of the move (d up = the big accounts went long). One event per coin and direction per 3 days.
Expected move: the coin moves the whales' way over the next 1-3 days (BTC-hedged).

Who loses: the counterparties of the concentrated flow, i.e. the rest of the market that sells to (or buys from) a
better-informed large account, mostly retail and medium accounts trading on price patterns.
This is new relative to `top_trader_divergence` (C2, 2026-12-08: a 24 h change of top_ls_positions AGAINST a >= 3 %
price move) and to the sweep's `top_vs_retail` (top accounts vs ALL accounts, by count): here the signal is size vs
count WITHIN the top accounts, which isolates a few large positions, and it needs no price move.
Data: Binance 5m metrics exist from 2024-12 (one explore year, ~66 of the 95 coins carry all fields).
Thresholds (z 3, 0.5 log, 30 d window, 3 d refractory) chosen from the mechanism and the distribution check before
any outcome was looked at. ENTRY hourly: the hourly runtime would act at the next HH:11.
"""
import numpy as np
import pandas as pd

NAME = "whale_concentration_follow"
FAMILY = "funding_oi"
HORIZONS = [240, 1440, 4320]
REFRACTORY_MINUTES = 3 * 1440
WARMUP_DAYS = 31
CONFIRM = {"horizon": 1440, "side": "follow"}
ENTRY = "hourly"
MECHANISM = {
    "counterparty": "Retail and medium accounts that take the other side of a few large top-20% accounts loading one side with size (visible as top_ls_positions moving away from top_ls_accounts).",
    "why_they_lose": "The large accounts trade on information or inventory knowledge (project-linked wallets, market makers, funds); the crowd trades on price and does not read the size/count split.",
    "why_not_arbitraged": "The ratio split is a noisy 5-minute public metric that few read as a pair; the edge is small per coin and the coins are mid-caps where large funds cannot scale it.",
    "cost_budget_bps": "HL taker round trip ~10-25 bps on these coins plus funding; the 1-day gross must exceed ~30 bps to matter.",
    "kill_rule": "Forward HL net <= 0 over 100 events, or Binance stops publishing the top-trader position ratio.",
}
UNIVERSE = "hl"


def events(bars: pd.DataFrame) -> pd.DataFrame:
    pos = bars["top_ls_positions"]
    acc = bars["top_ls_accounts"]
    ok = (pos > 0) & (acc > 0)
    d = np.log((pos / acc).where(ok))
    d5 = d.iloc[::5]                                   # the metric changes every 5 minutes
    win = 30 * 288                                     # 30 days of 5-minute rows
    m = d5.rolling(win, min_periods=20 * 288).mean().shift(1)
    s = d5.rolling(win, min_periods=20 * 288).std().shift(1)
    med = d5.rolling(win, min_periods=20 * 288).median().shift(1)
    z = (d5 - m) / s
    move = d5 - med
    hit = (z.abs() >= 3) & (move.abs() >= 0.5) & (np.sign(z) == np.sign(move))
    hit = hit.fillna(False)
    out = pd.DataFrame({"direction": np.sign(move[hit]).astype(int)}, index=d5.index[hit])
    return out
