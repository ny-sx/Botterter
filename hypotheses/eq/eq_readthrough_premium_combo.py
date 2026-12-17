r"""Two weak pre-release effects in one position (E9 announcement premium + Thomas & Zhang 2008 earnings read-
through). Earlier files found each one real but below one round trip (~30 bps): the pre-release run-up of names about
to report (+26-35 bps gross per 5 d, three files) and the read-through from peers that already reported (+23 bps gross
per 5 d, eq_peer_earnings_readthrough). Neither alone clears costs; held together they pay one round trip for two
premia. This combination was pre-planned in the 2026-12-16 research log (next (c)), not chosen from new results.

Event (long only, +1): a stock whose last-year same-quarter reaction day was 244-250 trading days ago (its release is
expected in about 2-8 days; never the actual future date) and that has not reported in the last 40 days, while at least
2 of its 10 correlated peers reported in the last 5 days with a mean excess reaction (vs SPY) of +2 % or more. Hold 5
days from the close of t+1, relative to the equal-weighted universe. Bad read-through is not shorted: the announcement
premium points the other way there.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

from botterter.equity import features as F

NAME = "eq_readthrough_premium_combo"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": "(1) holders who sell or avoid a stock before its release to dodge event risk (they pay the "
                    "announcement premium); (2) investors who do not update a not-yet-reported stock on its peers' "
                    "good news (slow read-through)",
    "why_they_lose": "event-risk aversion and limited attention: both make the price before the release too low "
                     "when peers already reported good news",
    "why_not_arbitraged": "each premium alone is below the round-trip cost for most traders; holding through a "
                          "release carries idiosyncratic jump risk",
    "cost_budget_bps": "one round trip ~30 bps per event (long only, no borrow); needs gross > ~45 bps per 5 d",
    "kill_rule": "stop if 12 months of paper events have net 5-day excess return <= 0",
}
LAG_LO, LAG_HI = 244, 250


def events(md) -> pd.DataFrame:
    ctx = F.Ctx(md)
    r = md.returns()
    spy = r["US.SPY"]
    e = md.earnings().reindex(index=r.index, columns=r.columns).fillna(0.0)
    react = r.sub(spy, axis=0).where(e > 0)
    last5 = react.rolling(5, min_periods=1).mean()
    has5 = last5.notna().astype(float)
    peer_mean = ctx.peer_mean(last5, "react5")
    peer_cnt = ctx.peer_mean(has5, "has5") * F.PEERS
    dse = md.days_since_earnings().reindex(index=r.index, columns=r.columns)
    due = pd.DataFrame(False, index=r.index, columns=r.columns)
    eb = e > 0
    for lag in range(LAG_LO, LAG_HI + 1):
        due |= eb.shift(lag, fill_value=False)
    ok = due & (dse >= 40) & (peer_cnt >= 2 - 1e-9) & (peer_mean >= 0.02)
    out = ok.astype(float)
    out.loc[:, [c for c in r.columns if c in F.ETFS]] = 0.0
    return out
