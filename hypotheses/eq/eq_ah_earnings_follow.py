r"""After-hours earnings reaction, followed from the next pre-market (E12 + E8). When an earnings release is accepted
after the close of t (md.pending_earnings() at EXECUTION "pre") and the stock's last after-hours trade of t is more
than 4 % away from the close of t, we trade in the direction of that move at the pre-market of t+1 and hold 5 days
(pre to pre), relative to the universe. Counterparty: the regular-session crowd that underreacts to the release
(attention limits, anchoring on the old price): the after-hours print is informative (price discovery happens there)
but incomplete. Costs are x4 spread at pre: the move must be large.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

NAME = "eq_ah_earnings_follow"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "pre"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": "investors who react to the earnings release only partly in the first session and anchor on the pre-release price",
    "why_they_lose": "attention limits and anchoring: the after-hours move is informative but the full repricing takes days (post-earnings drift starts at the first print)",
    "why_not_arbitraged": "extended-hours books are thin and costly; institutions cannot trade size there; event risk per name is large",
    "cost_budget_bps": "pre round trip ~ 2 x 13.2 bps commission + 4x spread (~8-30 bps) ~ 40-60 bps; drift must exceed that",
    "kill_rule": "stop if net 5-day follow return <= 0 over 12 months of paper events",
}


def events(md) -> pd.DataFrame:
    pend = md.pending_earnings() > 0
    post = md.day_prices("post")                      # last after-hours trade of day t (known before the pre cut)
    mv = post / md.close - 1                           # both adjusted with the same day factor
    out = pd.DataFrame(0.0, index=md.index, columns=md.symbols)
    out[pend & (mv > 0.04)] = 1.0
    out[pend & (mv < -0.04)] = -1.0
    return out
