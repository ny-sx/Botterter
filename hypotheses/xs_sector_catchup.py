r"""Sector catch-up (D2 sector propagation, cross-sectional). News about a narrative (an AI launch, a meme mania, an
L2 airdrop season) is priced first in the sector's most liquid names; slower traders and baskets rotate into the
rest of the sector over the next days. Score = mean 24h log return of the coin's sector peers (excluding itself)
minus its own 24h log return: long the coins that lagged a rising sector (and short the ones that ran ahead of a
falling one), hold 1-3 days. Who is on the other side: holders of the laggard who sell before the sector news
reaches it, and late chasers of the leader. Sector map: hand-made, written before the screen (research/sectors.py);
coins outside it, or in sectors with < 4 scored peers, are not ranked. Differs from xs_reversal_3d (own return
only, failed): a laggard with flat peers scores 0 here."""
import numpy as np
import pandas as pd

NAME = "xs_sector_catchup"
KIND = "cross"
FAMILY = "lead_lag"
BAR_MINUTES = 60
HORIZONS = [1440, 4320]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 30
CONFIRM = None
MECHANISM = {
    "counterparty": "laggard holders who sell before sector news diffuses, and late chasers of the sector leader",
    "why_they_lose": "slow, attention-limited repricing across related coins",
    "why_not_arbitraged": "sector maps are subjective and change; capacity in small sector members is small",
    "cost_budget_bps": "turnover x ~10-25 bps per side; needs > 30 bps per 1d period",
    "kill_rule": "gate failure, or sector membership changes making the map stale",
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
    r = np.log(close / close.shift(24))
    liquid = panel["quote_volume"].rolling(24 * 7, min_periods=24 * 3).mean() > 2e6
    r = r.where(liquid)
    out = pd.DataFrame(np.nan, index=r.index, columns=r.columns)
    for members in SECTORS.values():
        cols = [c for c in members if c in r.columns]
        if len(cols) < 4:
            continue
        sub = r[cols]
        n = sub.notna().sum(axis=1)
        tot = sub.sum(axis=1, min_count=1)
        peer = (-sub).add(tot, axis=0).div((n - 1).where(n - 1 >= 3), axis=0)   # mean of the others
        out[cols] = peer - sub
    return out
