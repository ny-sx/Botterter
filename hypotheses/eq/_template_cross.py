r"""<One paragraph: which US stocks you rank high / low, why the high ones should beat the low ones over the horizon,
and WHO IS ON THE OTHER SIDE (why the spread exists and is not arbitraged away).>

Equity cross-sectional hypothesis (moomoo domain, KIND = "cross"). At every rebalance (every h trading days) the
screen ranks the tradable universe by scores(md) and measures
  BOOK "long_only":  the top QUANTILE (equal weight) minus the equal-weighted universe. Only the long leg is traded
                     and charged, so this is the alpha a long-only book keeps.
  BOOK "long_short": the top QUANTILE long, the bottom QUANTILE short, 0.5 gross each; shorts pay borrow.
fade = the mirror book (long_only: the bottom QUANTILE minus the universe).
Decision at the close of day t, entry at the close of t+1, exit at the close of t+1+h. Costs: moomoo commission 0.132%
per side + a spread tier by dollar volume (config/moomoo.yaml).

Copy to hypotheses/eq/<name>.py (NAME = file name), then:
  .venv\Scripts\botterter.exe eq screen hypotheses/eq/<name>.py            explore (repeatable, logged)
  .venv\Scripts\botterter.exe eq screen hypotheses/eq/<name>.py --confirm  ONCE per file version, newest year
A confirmation needs explore net > 0 with t >= 2 at the pre-registered horizon / side and passes at e >= 20.
A confirmed hypothesis becomes a strategy in strategies/eq/ and goes through `botterter eq backtest`.
Survivorship: the universe is today's ~250 most traded US names; past winners and large caps look better than
they were. Prefer mechanisms that do not simply buy what went up or what is big.
"""
import numpy as np
import pandas as pd

NAME = "_template_cross"
KIND = "cross"
HORIZONS = [1, 5, 21]       # trading days (subset of config research.horizons_days)
EXECUTION = "close"         # when it trades after the close of t: close (t+1 close) | post (19-20 h ET of t) |
                            # pre (08-09 h ET of t+1) | open (t+1 open); entry and exit at that point.
                            # post / pre / open may use md.pending_earnings(); pre / post: data since ~2019
EXIT = None                 # session holding: exit at the next EXIT point after entry (close + "open" = overnight
                            # only, open + "close" = intraday only); needs HORIZONS = [1]. None = hold h days.
QUANTILE = 0.2
BOOK = "long_only"          # "long_only" | "long_short"
CONFIRM = None              # REQUIRED before the first explore: e.g. {"horizon_days": 5, "side": "follow"}
MECHANISM = {               # REQUIRED before the first explore (one or two sentences each)
    "counterparty": "<who is on the other side>",
    "why_they_lose": "<the constraint, mistake or forced flow that makes them pay>",
    "why_not_arbitraged": "<friction, capital, capacity, risk or attention that keeps it alive>",
    "cost_budget_bps": "<turnover x round-trip cost (~30 bps for liquid names) the edge must beat>",
    "kill_rule": "<when you would stop trading it>",
}


def scores(md) -> pd.DataFrame:
    """md: EqMarketData (src/botterter/equity/data.py). Wide frames, index = trading day, columns = symbols:
    md.open md.high md.low md.close (split/dividend adjusted), md.raw_close, md.volume (shares),
    md.dollar_volume (USD), md.returns(), md.dollar_volume_median(n), md.market("US.SPY"), md.fx() (USD/JPY).
    Fundamentals (SEC, point in time; NaN for ETFs / foreign issuers): md.fund(field) (md.fund_fields()), md.market_cap(),
    md.earnings() (1 on earnings reaction days), md.days_since_earnings(). Example: -md.market_cap() / md.fund("net_income").
    Row t may use rows <= t only (rolling windows and shift(+n) are fine; shift(-n), centred windows and full-sample
    statistics are look-ahead: the screen recomputes on truncated data and refuses if rows change).
    Return the same shape: higher = expected to do better. NaN = not ranked."""
    return -(md.close / md.close.shift(5) - 1)          # example only: 1-week reversal
