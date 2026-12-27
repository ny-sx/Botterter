"""Template of a Nikkei idea: copy to jp_<idea>.py. One file version = one trial (`botterter fx jp225 test <file>`)."""
import numpy as np
import pandas as pd

NAME = "_template"                 # the file name without .py
KIND = "lunch"                     # us_close_to_tokyo | residual | cash_close | lunch | boj | other
REASON = "Who has to trade at that moment, and why the price should go on or come back because of it."


def signals(m):
    """m.jp, m.us500, m.us100, m.usdjpy, m.events, m.schedule: fx/jp225/market.py Market. Return ts (UTC ms, the moment of
    the decision: a bar is known at its ts + 60,000), dir, stop and target in points (target may be NaN), hold_min."""
    jp = m.jp[m.jp.cash_day]
    at = jp[jp.hm == 1229]                                       # the last minute of the lunch break
    noon = jp[jp.hm == 1130].set_index("day").open               # its first one
    move = at.close.to_numpy() - noon.reindex(at.day).to_numpy()
    size = pd.Series(np.abs(move)).rolling(20, min_periods=20).median().shift(1).to_numpy()
    s = pd.DataFrame({"ts": at.ts.to_numpy() + 60_000, "dir": np.sign(move), "stop": 3 * size, "target": np.nan,
                      "hold_min": 120})
    return s[(np.abs(move) > size) & (size > 0)]
