r"""Monthly vesting unlocks: short the 3 days before a young coin's monthly listing anniversary, long the same coin
3 days in mid-cycle (self-controlled calendar spread). Event file, UNIVERSE all, entry hourly.

Mechanism (new, L8 at monthly granularity). Since 2023 most Binance USD-M perps launch within hours of the token's
TGE (Launchpool / HODLer / Alpha / pre-market tokens), and team, investor and ecosystem allocations then vest
**linearly every month on the TGE day of the month**. Recipients who want to sell their tranche (VCs, market-making
loans, ecosystem grants) either sell on the unlock day or pre-hedge by shorting the perp in the days before it,
because the tranche is known and dated. Holders who ignore the vesting calendar (retail) carry the supply shock.

Why a spread: `unlock_cliff_fade` (180 / 365-day cliffs) died because young alts fall at every age ("alt bleed"):
a same-age placebo date fell as much. So this file emits, for each coin and month k = 2..24 since listing,
  * a SHORT event at 00:00 UTC three days before the anniversary day (listing day-of-month, clipped to month end),
  * a LONG event at 00:00 UTC twelve days after the anniversary (the placebo, mid-cycle, same coin, same age ± 2
    weeks).
The pooled follow mean is (short-at-unlock + long-at-placebo) / 2 ≈ half the unlock-window excess over the placebo
window; the alt bleed (and the BTC hedge) cancel to first order. A positive follow @3d says prices fall more into
the unlock day than in mid-cycle. Only coins whose perp listed on or after 2023-01-01 (perp ≈ TGE era); months 2..24
(month 1 is the listing hangover). No threshold was tuned: 3 days = the pre-hedge window, 12 days = mid-cycle.

Caveats stated before exploring: (1) the perp listing date is a proxy for TGE; for coins whose TGE was earlier the
anniversary is noise, which only dilutes the effect. (2) Unlock sizes differ hugely; the file cannot see them.
(3) A forward strategy would only trade the short leg (the long placebo leg is the control): if this passes, a
strategy must show the short leg alone beats the alt-bleed base rate.
"""
import numpy as np
import pandas as pd

NAME = "monthly_unlock_spread"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320]
REFRACTORY_MINUTES = 5 * 1440
WARMUP_DAYS = 1
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = short before the unlock, long at the placebo
MECHANISM = {
    "counterparty": "holders ignoring the monthly vesting calendar of young tokens (retail), buying from recipients "
                    "and market-making-loan desks that pre-hedge or sell their known, dated tranche",
    "why_they_lose": "a dated supply shock every month on the TGE day; recipients sell or short ahead of it",
    "why_not_arbitraged": "needs a per-coin vesting calendar; young thin coins with squeeze risk; small capacity",
    "cost_budget_bps": "~30-40 bps round trip (worst HL tier) per leg + 3 d funding; needs > 80 bps gross spread",
    "kill_rule": "spread mean <= 0 on the confirm year, or the short leg alone not beating same-age placebo forward",
}
DAY = pd.Timedelta(days=1)
START = pd.Timestamp("2023-01-01", tz="UTC")


def _anniv(listing: pd.Timestamp, k: int) -> pd.Timestamp:
    m = listing + pd.DateOffset(months=k)          # clips to month end (Jan 31 + 1 month = Feb 28/29)
    return m.normalize()


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    ld = bars["listed_days"]
    first = ld.first_valid_index()
    if first is None:
        return empty
    listing = first - pd.Timedelta(days=float(ld.loc[first]))
    if listing.tzinfo is None:
        listing = listing.tz_localize("UTC")
    if listing < START:
        return empty
    idx = bars.index
    tz_idx = idx if idx.tz is not None else idx.tz_localize("UTC")
    rows, dirs = [], []
    for k in range(2, 25):
        a = _anniv(listing, k)
        for t, d in ((a - 3 * DAY, -1), (a + 12 * DAY, +1)):
            pos = tz_idx.searchsorted(t)
            if pos < len(idx) and tz_idx[pos] == t and np.isfinite(ld.iloc[pos]):
                rows.append(idx[pos])
                dirs.append(d)
    if not rows:
        return empty
    return pd.DataFrame({"direction": dirs}, index=pd.Index(rows)).sort_index()
