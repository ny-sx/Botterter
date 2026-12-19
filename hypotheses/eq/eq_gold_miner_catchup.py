r"""Gold miners catch up with gold (slow diffusion of commodity news into equity prices, Hong-Torous-Valkanov 2007;
operating leverage of miners on the gold price).

Signal = 2 x GLD's 21-day return - GDX's 21-day return (miners' beta to gold is ~2 in long samples; fixed, not fitted).
Positive: gold rose more than miners priced -> long GDX / short GLD; negative -> long GLD / short GDX. Ten-name
screen minimum: near-cash and index ETFs are scored 0 and never traded (QUANTILE 0.1 -> 1 long, 1 short).
Survivorship-free (ETFs). Rebalanced every h days, so turnover is the sign changes of a 21-day signal.
"""
import numpy as np
import pandas as pd

NAME = "eq_gold_miner_catchup"
KIND = "cross"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.1
BOOK = "long_short"
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "generalist equity investors and sector-ETF holders who price miners from equity-market mood and "
                    "past miner performance rather than from the gold price that drives their margins",
    "why_they_lose": "miners' cash flows move ~2x the gold price (fixed costs), so a gold move not yet in miner prices "
                     "is under-reaction that later quarters' earnings reveal",
    "why_not_arbitraged": "miners carry cost inflation, hedging and country risk that make the beta unstable; the pair "
                          "has large idiosyncratic swings, so few desks hold it for weeks",
    "cost_budget_bps": "GDX / GLD are liquid (lowest spread tier); ~28 bps per full switch, the signal flips a few "
                       "times a year: ~10 bps per 21-day batch, plus borrow on the short leg (~13 bps / 21 d on 0.5)",
    "kill_rule": "stop if 12 months of paper are net negative",
}

FILL = ["US.BIL", "US.SGOV", "US.BSV", "US.SPY", "US.IVV", "US.VOO", "US.DIA", "US.AGG", "US.BND"]


def scores(md) -> pd.DataFrame:
    out = pd.DataFrame(np.nan, index=md.index, columns=md.symbols)
    if "US.GLD" not in out.columns or "US.GDX" not in out.columns:
        return out
    c = md.close
    sig = 2 * (c["US.GLD"] / c["US.GLD"].shift(21) - 1) - (c["US.GDX"] / c["US.GDX"].shift(21) - 1)
    out["US.GDX"] = sig
    out["US.GLD"] = -sig
    for s in FILL:
        if s in out.columns:
            out[s] = 0.0
    out = out.where(c.notna())
    return out.where(sig.notna(), np.nan)
