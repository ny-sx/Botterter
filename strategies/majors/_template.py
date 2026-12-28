"""Template of a currencies idea: copy to mj_<idea>.py. One file version = one trial (`botterter fx majors test <file>`)."""
import numpy as np
import pandas as pd

NAME = "_template"                 # the file name without .py
KIND = "residual"                  # residual | spillover | fixing | seen_h1 | other
REASON = "Who has to trade at that moment, and why the price should go on or come back because of it."
PAIRS = ("EURJPY", "GBPJPY")       # every pair the reason covers: fixed before the first test
MATERIAL = ()                      # CHFJPY, USDCHF, USDCAD: to look at only


def signals(m):
    """m.bars[pair], m.closes(step_min), m.events, m.schedule: fx/majors/market.py Market. Return pair, ts (UTC ms, the
    moment of the decision: a bar is known at its ts + 60,000), dir, stop_bps and target_bps (1/10,000 of the price from
    the entry; the target may be NaN), hold_min. The same numbers for every pair."""
    p = np.log(m.closes(60)[["EURJPY", "GBPJPY"]]).dropna()      # hourly, the last price known at the full hour
    gap = (p.EURJPY - p.GBPJPY).diff(6)                          # what one did in six hours and the other did not
    size = gap.abs().rolling(480, min_periods=240).median().shift(1)
    at = pd.to_datetime(p.index, unit="ms", utc=True).tz_convert("Europe/London")
    pick = (at.hour == 8) & (gap.abs() > 2 * size)
    out = [pd.DataFrame({"pair": pair, "ts": p.index[pick], "dir": side * np.sign(gap[pick]).astype(int),
                         "stop_bps": 3e4 * size[pick], "target_bps": np.nan, "hold_min": 240})
           for pair, side in (("EURJPY", -1), ("GBPJPY", 1))]
    return pd.concat(out, ignore_index=True)
