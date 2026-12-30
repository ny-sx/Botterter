"""The dollar moved far against the yen while Tokyo was away: against it during Tokyo's business hours."""
import numpy as np
import pandas as pd

NAME = "mj_tokyo_real_demand"
KIND = "other"
REASON = ("Japanese exporters have dollars to sell and importers have to buy them, whatever the price; they choose the day. "
          "After a night that lifted the dollar the exporters sell and the importers wait, after a fall the other way round. "
          "These orders are worked from 09:00 to 15:00 in Tokyo and press against the move of the night.")
PAIRS = ("USDJPY",)      # the trade is invoiced in dollars: no reason for the crosses
MATERIAL = ()

LARGE = 1.5          # times the usual move from 15:00 to 09:00 (median of 60 days)
STOP = 3.0           # times the usual four-hour move (20 days)
HOLD = 360           # 09:00 to 15:00 Tokyo


def signals(m):
    p = np.log(m.closes(60)["USDJPY"]).dropna() * 1e4
    usual = p.diff(4).abs().rolling(480, min_periods=240).median()
    hour = pd.to_datetime(p.index, unit="ms", utc=True).tz_convert("Asia/Tokyo").hour
    keep = (hour == 9) | (hour == 15)
    x, h = p[keep], pd.Series(hour[keep], index=p.index[keep])
    night = x.diff()[(h == 9) & (h.shift(1) == 15)]
    pick = night[night.abs() > LARGE * night.abs().rolling(60, min_periods=40).median().shift(1)]
    s = pd.DataFrame({"pair": "USDJPY", "ts": pick.index, "dir": -np.sign(pick).astype(int).to_numpy(),
                      "stop_bps": STOP * usual.loc[pick.index].to_numpy(), "target_bps": np.nan, "hold_min": HOLD})
    return s[s.stop_bps > 0].reset_index(drop=True)
