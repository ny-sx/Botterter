r"""Round-hour pump-group signature (P6 mechanism check, 2026-12-18; UNIVERSE all). Event: exactly the P6 event of
`minute_pump_signature_short` (coin listed >= 90 days, < $20M mean daily quote volume over the prior 30 days, a
5-minute move of >= +8 % vs BTC on 5-minute quote volume >= 30x its prior-24 h 5-minute average), kept ONLY when the
event minute (the first minute the 5-minute criteria hold) is minute 00-05 of an hour. Short from the first HH:11 >= 15 min later
(hourly runtime), BTC-hedged, hold 3 days, one event per coin per 7 days.
Why: Telegram / Discord pump groups announce the coin at a pre-advertised round time ("signal at 17:00 UTC"), so a
coordinated pump starts buying within the first minute of the hour (La Morgia et al. 2020: announcements cluster on
the hour; the buy burst follows within seconds). Bursts that start off the hour are more often news, listings
elsewhere or a single operator. If P6's 3-day round trip comes from pump groups (who distribute into their own
members and followers), the round-hour subset should fade at least as much as P6 overall (+322 bps @3d, excess
+328) and the off-hour rest less.
This is a MECHANISM CHECK of the confirmed P6, not a new edge: it is a sister definition (a subset of P6's events)
and must never be confirmed or gated in addition to P6 (one strategy per hypothesis). Its use: evidence for or
against the organiser story behind the P6 fast-lane bot. Uniform timing would put 6 of 60 minutes = 10 % of P6's 779 events (~78) here: a
share well above 10 % is itself evidence of scheduled pumps.
"""
import numpy as np
import pandas as pd

NAME = "round_hour_pump_fade"
FAMILY = "other"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [240, 1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 31
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = trade `direction` = short; never to be confirmed (sister of P6)
MECHANISM = {
    "counterparty": "pump-group members and followers who buy at the announced round-hour minute; the organisers pre-bought and sell into them",
    "why_they_lose": "they buy a scheduled burst with no information; when the organisers are out, demand returns to its old level and the price round-trips",
    "why_not_arbitraged": "thin books, squeeze risk of a second wave, perp-only shorting, hourly entry; same as P6",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip; needs > 80 bps gross at 3 d (as P6)",
    "kill_rule": "round-hour subset fades less than P6 overall (excess @3d < +328 bps) = no support for the organiser story; never traded on its own",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    qv = bars["quote_volume"].fillna(0.0)
    v5 = qv.rolling(5, min_periods=5).sum()
    base5 = qv.rolling(DAY, min_periods=DAY).sum().shift(5) / (DAY / 5)
    base30 = qv.rolling(DAY, min_periods=DAY).sum().shift(DAY).rolling(30 * DAY, min_periods=29 * DAY).mean()
    rel = np.log(bars["close"] / bars["btc_close"])
    ex5 = np.exp(rel - rel.shift(5)) - 1
    hit = ((bars["listed_days"] >= 90) & (base30 > 0) & (base30 < 20e6) & (base5 > 0)
           & (v5 >= 30 * base5) & (ex5 >= 0.08))
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    # keep the event only if its minute is 00-05 of an hour (a burst that began on the hour reaches the 5-minute
    # criteria within its first minutes)
    idx = bars.index[hit.to_numpy()]
    keep = np.asarray(idx.minute) <= 5
    # the engine applies the refractory to the returned rows; to keep the P6 event identity (the FIRST hit of a
    # burst), drop round-hour hits that follow another hit of the same coin within 7 days
    first = pd.Series(True, index=idx)
    last = None
    for i, t in enumerate(idx):
        if last is not None and (t - last) < pd.Timedelta(days=7):
            first.iloc[i] = False
        else:
            last = t
    sel = idx[keep & first.to_numpy()]
    if len(sel) == 0:
        return empty
    return pd.DataFrame({"direction": -1}, index=sel)
