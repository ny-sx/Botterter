r"""Attention exit after a pump, on old HL coins: short a coin listed >= 365 days that is up >= 30 % vs BTC over the
last 14 days when its last-3-day volume has fallen to <= 1x its single biggest day in those 14 days (i.e. the three
days together trade no more than the peak day alone). Event file, HL universe, entry hourly, short, 7 days.

Mechanism (A1 at the end of the attention cycle; `young_attention_exit` (e 18, t 2.5) found it for coins 14-90 days
old, this asks whether it holds for old coins, where the young-coin bleed cannot explain it). A pump needs new buyers;
the volume tells whether they are still arriving. When volume collapses while the price still holds most of the
gain, the marginal buyer is gone and the holders who bought the move (and the project / MM inventory) have no one
left to sell to except at lower prices. The attention factor (`xs_volume_shock_follow`) says the week after a volume
spike is strong; this tests the week after the spike has faded, which is the opposite phase.

Who loses: late holders of a pumped coin waiting for a second leg that the vanished attention cannot deliver.
Why it is not arbitraged: shorting a coin that is up 30 %+ looks like fighting a trend; the timing comes from volume
decay, which momentum books ignore; thin alts.

Fixed before looking: >= 30 % vs BTC over 14 d (a real pump), 3-day volume <= the 14-day peak day (attention
roughly a third of its peak rate), old coins only, 14-day refractory, 7-day hold.
"""
import numpy as np
import pandas as pd

NAME = "post_pump_attention_exit"
FAMILY = "other"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 14 * 1440
WARMUP_DAYS = 15
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "late holders of a pumped old coin waiting for a second leg after the buyers have gone",
    "why_they_lose": "with volume back to a third of its peak rate there is no marginal buyer; holders and MM "
                     "inventory can only sell lower",
    "why_not_arbitraged": "looks like fighting a trend; the timing is a volume decay that momentum books ignore",
    "cost_budget_bps": "HL taker round trip ~15-25 bps plus 7 d funding (shorts usually receive after a pump); "
                       "needs > 60 bps gross at 7 d",
    "kill_rule": "confirm-year mean net <= 0 at 7 d, or forward mean net < 0 after 30 HL events",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    qv = bars["quote_volume"].fillna(0.0)
    v24 = qv.rolling(DAY, min_periods=DAY).sum()
    v3d = qv.rolling(3 * DAY, min_periods=3 * DAY).sum()
    peak = v24.rolling(14 * DAY, min_periods=14 * DAY - 60).max()
    rel = np.log(bars["close"] / bars["btc_close"])
    ex14 = np.exp(rel - rel.shift(14 * DAY)) - 1
    hit = (bars["listed_days"] >= 365) & (ex14 >= 0.30) & (v3d <= peak) & (peak > 0)
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
