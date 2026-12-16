r"""Industry momentum on sector ETFs (Moskowitz & Grinblatt 1999; Hong, Torous & Valkanov 2007: industry news
diffuses slowly into prices). Universe = the sector / industry ETFs only (XLK XLF XLE XLV XLI XLP XLU XLY XLC SMH XBI
KRE GDX; no survivorship: ETFs do not get selected for having gone up the way single names do). Score = 6-1 month
return (close 21 days ago / close 126 days ago). Long the top quarter, short the bottom quarter (3 ETFs each, 0.5
gross per side), weekly rebalance of a slow signal.

Equity cross hypothesis (moomoo domain, KIND = "cross").
"""
import numpy as np
import pandas as pd

NAME = "eq_sector_etf_momentum"
KIND = "cross"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.25
BOOK = "long_short"
CONFIRM = {"horizon_days": 5, "side": "follow"}
UNIV = ("US.XLK", "US.XLF", "US.XLE", "US.XLV", "US.XLI", "US.XLP", "US.XLU", "US.XLY", "US.XLC", "US.SMH", "US.XBI",
        "US.KRE", "US.GDX")
MECHANISM = {
    "counterparty": 'investors who react slowly to industry-wide news (demand, input costs, regulation) and rebalance sector weights late',
    "why_they_lose": 'gradual information diffusion across the stocks of an industry and slow-moving allocators extend sector trends for months',
    "why_not_arbitraged": 'sector bets carry large tracking risk and momentum crashes at turning points; career risk limits sizing',
    "cost_budget_bps": 'ETF spreads ~1 bp + commission 13.2 bps per side; slow signal ~15 % one-side turnover per week ~ 4 bps per week + borrow on ETF shorts',
    "kill_rule": 'stop if 52 weeks of paper / live trading net <= 0',
}


def scores(md) -> pd.DataFrame:
    c = md.close
    s = c.shift(21) / c.shift(126) - 1
    keep = [x for x in md.symbols if x in UNIV]
    out = pd.DataFrame(np.nan, index=s.index, columns=md.symbols)
    out[keep] = s[keep]
    return out
