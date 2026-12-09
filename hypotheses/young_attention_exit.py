"""Attention exit in young coins (A1 on the listing cycle). Event: a coin listed on Binance USD-M 14-90 days ago
whose last 3 days of quote volume fall to <= 15 % of its first-week average 3-day volume (the listing crowd has
left). Short it for 1-7 days. Extended universe (every Binance perp incl. delisted ones), so the cross-sectional
"faded attention bleeds" result (xs_volume_shock_follow, short leg) is tested on different coins and without
survivorship.
Mechanism: the listing week brings a one-off crowd; once its volume has collapsed, the remaining supply (airdrop
recipients, unlocks, market-maker loan inventory, farmers) keeps selling into a market with no new buyers, so the
coin bleeds. Who loses: holders who bought the listing hype and wait for a recovery that needs buyers who left.
Caveat stated before exploring: young coins bleed vs BTC anyway (+680 bps / 7d for < 30 days, less later); the
claim is that this event beats same-age alts, which must be checked separately before any decision.
Fixed before exploring: 14-90 days, 15 % of first-week volume, short @7d pre-registered, hourly entry.
"""
import numpy as np
import pandas as pd

NAME = "young_attention_exit"
FAMILY = "other"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 30 * 1440
WARMUP_DAYS = 1
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "listing-hype holders waiting for a recovery after the listing crowd left",
    "why_they_lose": "supply (airdrops, unlocks, MM loan inventory) keeps arriving while new demand has gone",
    "why_not_arbitraged": "young thin coins, squeeze risk and negative funding for shorts; small capacity",
    "cost_budget_bps": "~25-40 bps round trip + funding over 7 d; needs > 300 bps gross (alt bleed alone ~250-680)",
    "kill_rule": "same-age excess <= 0, or forward ledger mean net < 0 after 30 events",
}
DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    ld = bars["listed_days"]
    first = ld.first_valid_index()
    if first is None or ld.loc[first] > 1.5:
        return empty
    i0 = bars.index.get_loc(first)
    wk1 = bars["quote_volume"].iloc[i0:i0 + 7 * DAY]
    if len(wk1) < 7 * DAY or not wk1.sum() > 0:
        return empty
    base3 = wk1.sum() * 3 / 7
    vol3 = bars["quote_volume"].rolling(3 * DAY, min_periods=3 * DAY).sum()
    cond = (ld >= 14) & (ld <= 90) & (vol3 <= 0.15 * base3)
    hit = cond & ~cond.shift(1, fill_value=False)
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.fillna(False).to_numpy()])
