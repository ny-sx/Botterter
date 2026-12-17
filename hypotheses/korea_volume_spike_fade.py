r"""Korean retail makes the move: fade a coin's move when Korean volume suddenly dominates it (K6, no-premium arm;
new data 2026-12-17: Upbit KRW traded value, `korea_share`).

Event: in hour H the coin's Upbit KRW share of traded value (`korea_share` = Upbit / (Upbit + Binance USD-M quote
volume)) is >= 3x its trailing 7-day median and >= 10 %, the first such hour for the coin in 7 days, and the coin
moved >= 2 % vs BTC over the last 24 h. Direction = sign of that 24 h move vs BTC. Side pre-registered: FADE
(short after a Korean-volume rally, long after a Korean-volume drop), hourly entry, 1 day.

Who loses: Upbit is a spot-only, long-only retail venue (no shorting, no leverage, KRW only). When its share of a
coin's volume triples, the marginal trader of the coin is Korean retail: chasing a rally or panic-selling a drop.
Coin-transfer arbitrageurs keep the price gap closed (the `kimchi` premium stays near 0 in ~all of these hours:
research/chk_korea_share_dist.py found 645 spike hours with |kimchi| < 1 % and only 4 with kimchi >= +2 %), so the
Korean flow is passed through to offshore books as inventory that market makers must lay off; once the Korean
attention burst ends (typically within a day: Upbit "pump" episodes), nobody continues the flow and the price
gives back the part the retail burst pushed. Korean retail is the counterparty: they buy the top of their own
burst and sell the bottom of their own panic.

Why not arbitraged: the share needs Upbit data that offshore funds rarely watch; Korean residents cannot short on
Upbit, and the fade needs an offshore perp account plus tolerance for squeeze tails (the reason pump fades died on
liquid coins: here the trigger identifies the buyer, not the shape of the move).

The K6 "chase" arm (kimchi >= +2 %, retail outrunning the arbitrage) has 4 events in the explore window: untestable,
not written. The factor sweep's korea_share_1d fade @1d (+5 bps, t 1.13) was read before this file (same sign).
Caveat: kimchi / korea_share are not available on HL forward data (NaN): a pass can be confirmed but not watched or
traded until a live Upbit feed exists (a human decision).
"""
import numpy as np
import pandas as pd

NAME = "korea_volume_spike_fade"
FAMILY = "other"
HORIZONS = [240, 1440, 4320]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 8
CONFIRM = {"horizon": 1440, "side": "fade"}
ENTRY = "hourly"
MECHANISM = {
    "counterparty": "Korean spot retail on Upbit that dominates a coin's volume for an hour: chasing a rally or "
                    "panic-selling a drop, passed offshore by coin-transfer arbitrageurs",
    "why_they_lose": "a burst of long-only retail attention moves the price beyond what any continuing flow supports; "
                     "when the burst ends the inventory market makers absorbed is laid off against them",
    "why_not_arbitraged": "needs Upbit volume data plus an offshore short; Korean residents cannot short on Upbit; "
                          "squeeze tails deter funds; small coins and small size",
    "cost_budget_bps": "HL taker round trip ~15-25 bps incl. slippage on mid caps; 1 d hold, no material funding; "
                       "needs > 40 bps gross per event",
    "kill_rule": "confirm fails, or once a live Upbit feed exists: forward mean <= 0 over 50 events",
}
UNIVERSE = "hl"
SPIKE_X = 3.0
SPIKE_MIN = 0.10
MOVE_MIN = 0.02
HOURS_7D = 168


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": []}, index=bars.index[:0])
    if "korea_share" not in bars or bars["korea_share"].notna().sum() == 0:
        return empty
    # hourly series of the latest korea_share known at each hour's last minute (causal: placed at H:59)
    ks_h = bars["korea_share"].resample("1h").last()
    ks_h.index = ks_h.index + pd.Timedelta(minutes=59)
    med = ks_h.rolling(HOURS_7D, min_periods=HOURS_7D // 2).median().shift(1)
    spike = (ks_h >= SPIKE_X * med) & (ks_h >= SPIKE_MIN)
    prev = spike.astype(float).rolling(HOURS_7D, min_periods=1).max().shift(1).fillna(1.0)
    first = spike & (prev == 0)
    first = first[first].index.intersection(bars.index)
    if len(first) == 0:
        return empty
    rel = np.log(bars["close"] / bars["close"].shift(1440)) - np.log(bars["btc_close"] / bars["btc_close"].shift(1440))
    r = rel.reindex(first)
    r = r[r.abs() >= MOVE_MIN]
    return pd.DataFrame({"direction": np.sign(r)}, index=r.index)
