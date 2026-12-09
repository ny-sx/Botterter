r"""Sector (narrative) momentum. Crypto attention moves in narratives (AI, memes, L2s, perp DEXs) that last weeks:
new money arrives in a sector over days as the story spreads, so a sector that outperformed over the last 7 days
keeps outperforming over the next 3-7 days, and a sector that is out of fashion keeps bleeding as its holders
rotate out. Score = equal-weight mean 7-day log return of the coin's sector (same for every member, hand-made map
written before the screen, research/sectors.py; sectors with < 4 scored coins are not ranked). Follow: long the
hot sectors' coins, short the cold sectors'. Who is on the other side: holders of out-of-fashion coins who sell
late, and contrarians who fade narratives too early. Differs from coin momentum (mom factors in reports/factors.md,
weak): the sector average removes coin-specific noise."""
import numpy as np
import pandas as pd

NAME = "xs_sector_momentum"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 1440
HORIZONS = [4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 30
CONFIRM = None
MECHANISM = {
    "counterparty": "late sellers of out-of-fashion sectors and early contrarians fading a narrative",
    "why_they_lose": "narrative attention diffuses slowly through retail; flows persist for weeks",
    "why_not_arbitraged": "sector definitions are subjective and narratives end abruptly (crash risk)",
    "cost_budget_bps": "turnover is low (sector ranks change slowly); needs > 50 bps per 3d period",
    "kill_rule": "gate failure or a negative long-history (3y) walk-forward",
}
SECTORS = {
    "payments_pow": ["BCH", "BSV", "LTC", "XMR", "ZEC", "XRP", "XLM", "KAS"],
    "l1": ["ETH", "SOL", "ADA", "AVAX", "DOT", "ATOM", "NEAR", "APT", "SUI", "SEI", "ICP", "HBAR", "ALGO", "TRX",
           "BNB", "BERA", "MON", "FOGO", "INJ", "TIA", "INIT"],
    "l2": ["ARB", "OP", "POL", "STRK", "ZK", "LINEA", "MEGA", "MERL", "STX", "SOPH", "AZTEC"],
    "defi": ["AAVE", "COMP", "CRV", "UNI", "LDO", "PENDLE", "MORPHO", "JUP", "JTO", "ETHFI", "RUNE", "AERO", "SKY",
             "ENA", "RESOLV", "USUAL", "ONDO", "WLFI"],
    "perp_dex": ["HYPE", "ASTER", "LIT"],
    "ai": ["FET", "RENDER", "TAO", "VIRTUAL", "IO", "GRASS", "KAITO", "VVV", "WLD"],
    "meme": ["DOGE", "kPEPE", "kSHIB", "kBONK", "WIF", "FARTCOIN", "MEME", "PENGU", "TRUMP", "SPX", "USELESS", "PUMP"],
    "gaming": ["APE", "GALA", "BIGTIME", "ACE"],
    "infra": ["LINK", "PYTH", "W", "ZRO", "EIGEN", "FIL", "ZETA"],
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    r = np.log(close / close.shift(7))
    liquid = panel["quote_volume"].rolling(7, min_periods=3).mean() > 2e6
    r = r.where(liquid)
    out = pd.DataFrame(np.nan, index=r.index, columns=r.columns)
    for members in SECTORS.values():
        cols = [c for c in members if c in r.columns]
        if len(cols) < 4:
            continue
        m = r[cols].mean(axis=1).where(r[cols].notna().sum(axis=1) >= 4)
        for c in cols:
            out[c] = m.where(r[c].notna())
    return out
