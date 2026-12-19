r"""Halloween sector rotation (Jacobsen & Visaltanachoti 2009, Bouman & Jacobsen 2002) on sector SPDRs.

From November to April hold cyclical sectors (XLI industrials, XLY consumer discretionary, XLF financials) against
defensive sectors (XLP staples, XLU utilities, XLV health care); from May to October the reverse. Broad index ETFs
(SPY, IVV, VOO, DIA) are scored 0 only to reach the screen's 10-name minimum (QUANTILE 0.3 -> 3 long / 3 short).
Sectors fixed before exploring: the production / cyclical vs consumer-staple / defensive split of the paper; tech (XLK)
is left out because its 2015-2025 path is the AI / mega-cap story, energy and communication (XLC from 2018) because
the paper's sign for them is mixed. Survivorship-free (ETFs), turnover only at the two season switches.
"""
import numpy as np
import pandas as pd

NAME = "eq_halloween_sector_rotation"
KIND = "cross"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.3
BOOK = "long_short"
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "investors whose risk appetite is seasonal (summer vacations, lower attention and liquidity, "
                    "year-end bonus / new-year allocation flows): they de-risk out of cyclicals in summer and pay up "
                    "for them in winter",
    "why_they_lose": "seasonal shifts in risk aversion move the price of cyclical risk relative to defensive risk "
                     "without a matching change in cash flows (Kamstra-Kramer-Levi; Bouman-Jacobsen)",
    "why_not_arbitraged": "two switches a year, a 10-year sample per decade, large sector risk over 6-month holds; "
                          "widely published, so it may have decayed: the test is whether 2015-2025 still shows it",
    "cost_budget_bps": "about 2 full turnovers per year (~60 bps a year, ~5 bps per 21-day batch); the sector-ETF "
                       "spread is negligible, commission 0.132 % per side dominates",
    "kill_rule": "stop if two consecutive full seasons (winter + summer) of paper are net negative",
}

CYCLICAL = ["US.XLI", "US.XLY", "US.XLF"]
DEFENSIVE = ["US.XLP", "US.XLU", "US.XLV"]
FILL = ["US.SPY", "US.IVV", "US.VOO", "US.DIA"]


def scores(md) -> pd.DataFrame:
    out = pd.DataFrame(np.nan, index=md.index, columns=md.symbols)
    month = pd.Series(md.index.month, index=md.index)
    winter = month.isin([11, 12, 1, 2, 3, 4]).astype(float) * 2 - 1      # +1 Nov-Apr, -1 May-Oct
    legs = [s for s in CYCLICAL + DEFENSIVE if s in out.columns]
    if len(legs) < 6:
        return out
    for s in CYCLICAL:
        out[s] = winter.values
    for s in DEFENSIVE:
        out[s] = -winter.values
    for s in FILL:
        if s in out.columns:
            out[s] = 0.0
    out = out.where(md.close.notna())
    ok = md.close[legs].notna().all(axis=1)
    return out.where(ok, np.nan)
