"""A European or British release moved its own currency: with the move for the next hours."""
import numpy as np
import pandas as pd

NAME = "mj_home_news_drift"
KIND = "other"
REASON = ("A release about the euro area or Britain changes what its currency is worth. Fast traders act in the first minutes; "
          "funds and companies decide after reading it and spread their orders over the next hours, so a currency that "
          "clearly moved alone in the first hour after its own release goes on.")
PAIRS = ("EURUSD", "GBPUSD", "EURJPY", "GBPJPY")      # the currency with the news against both that had none
MATERIAL = ()

LARGE = 1.5          # times the usual own move of one hour (median of 20 days)
STOP = 3.0           # times the pair's usual four-hour move
HOLD = 240
HOUR = 3_600_000


def signals(m):
    p = np.log(m.closes(5)[["EURUSD", "GBPUSD", "EURJPY", "GBPJPY"]]).dropna() * 1e4
    usual = p.diff(48).abs().rolling(5760, min_periods=2880).median()
    q = p.diff(12)
    cross = q.EURUSD - q.GBPUSD
    own = {"EUR": (q.EURUSD + q.EURJPY + cross) / 3, "GBP": (q.GBPUSD + q.GBPJPY - cross) / 3}
    e = m.events
    out = []
    for cur, x in own.items():
        z = x / x.abs().rolling(5760, min_periods=2880).median().shift(1)
        at = np.unique(e.loc[(e.importance == 3) & (e.currency == cur), "ts"].to_numpy("int64"))
        hour = pd.to_datetime(at, unit="ms", utc=True).tz_convert("Europe/London").hour
        z = z.reindex(at[(hour >= 7) & (hour < 14)] + HOUR).dropna()
        z = z[z.abs() >= LARGE]
        for pair in (cur + "USD", cur + "JPY"):
            out.append(pd.DataFrame({"pair": pair, "ts": z.index, "dir": np.sign(z).astype(int).to_numpy(),
                                     "stop_bps": STOP * usual.loc[z.index, pair].to_numpy(), "target_bps": np.nan,
                                     "hold_min": HOLD}))
    s = pd.concat(out, ignore_index=True)
    return s[s.stop_bps > 0].reset_index(drop=True)
