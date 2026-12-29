"""EUR or GBP moved alone in Tokyo's hours without news of its own: against it when London is open."""
import numpy as np
import pandas as pd

NAME = "mj_tokyo_thin_fade"
KIND = "residual"
REASON = ("In Tokyo's hours few banks quote the euro and the pound in size, so one large order moves that currency alone. "
          "Whoever took the other side holds a position he does not want and closes it when London's banks bring depth: "
          "without a release of its own the currency comes back during London's morning.")
PAIRS = ("EURUSD", "GBPUSD", "EURJPY", "GBPJPY")      # EUR and GBP against both currencies that are not in the move
MATERIAL = ()

LARGE = 2.0          # times the usual own move (median of 60 days)
STOP = 3.0           # times the pair's usual four-hour move
HOLD = 240           # 08:00 to 12:00 London, before the American releases
HOUR = 3_600_000


def signals(m):
    p = np.log(m.closes(60)[["EURUSD", "GBPUSD", "EURJPY", "GBPJPY"]]).dropna() * 1e4
    usual = p.diff(4).abs().rolling(480, min_periods=240).median()
    utc = pd.to_datetime(p.index, unit="ms", utc=True)
    tokyo, london = utc.tz_convert("Asia/Tokyo"), utc.tz_convert("Europe/London")
    a, b = p[tokyo.hour == 9], p[london.hour == 7]
    begin = pd.Series(a.index, index=tokyo[tokyo.hour == 9].strftime("%Y-%m-%d"))
    end = pd.Series(b.index, index=london[london.hour == 7].strftime("%Y-%m-%d"))
    days = begin.index.intersection(end.index)
    begin, end = begin[days].to_numpy(), end[days].to_numpy()
    d = p.loc[end].reset_index(drop=True) - p.loc[begin].reset_index(drop=True)
    cross = d.EURUSD - d.GBPUSD
    own = {"EUR": (d.EURUSD + d.EURJPY + cross) / 3, "GBP": (d.GBPUSD + d.GBPJPY - cross) / 3}
    out = []
    for cur, x in own.items():
        big = x.abs() > LARGE * x.abs().rolling(60, min_periods=40).median().shift(1)
        news = np.sort(m.events.loc[(m.events.importance == 3) & (m.events.currency == cur), "ts"].to_numpy("int64"))
        quiet = np.searchsorted(news, begin) == np.searchsorted(news, end + HOUR, side="right")
        pick = big.to_numpy() & quiet
        for pair in (cur + "USD", cur + "JPY"):
            out.append(pd.DataFrame({"pair": pair, "ts": end[pick] + HOUR, "dir": -np.sign(x[pick]).astype(int).to_numpy(),
                                     "stop_bps": STOP * usual.loc[end[pick], pair].to_numpy(), "target_bps": np.nan,
                                     "hold_min": HOLD}))
    s = pd.concat(out, ignore_index=True)
    return s[s.stop_bps > 0].reset_index(drop=True)
