r"""ML v1: LightGBM combiner of the runtime factor library and the composite members (combination family).

Human decision 2026-12-16 (ML lane for HL, ported from the equity ML strategies; wiki/methods/ml_discovery.md):
ML combination strategies need no single mechanism; the model is the combiner of many weak, individually
pre-registered or textbook signals (Gu, Kelly & Xiu 2020: the value is in non-linear interactions of weak
characteristics). It comes after the linear composite xs_combo_v1 and is a separate trial.

Model (discovery/ml.py, every setting fixed before the first run, no grid): features = the 18 factor-sweep factors
the live runtime can compute (momentum 1/3/7/28 d, 28-7 d, residual momentum, volatility, lottery, beta, liquidity,
volume shock, OI change, OI / volume, funding carry and change, premium, listing age, distance to the 30-day high)
plus the five pinned members of xs_combo_v1 as signed ranks, all as cross-sectional ranks among liquid coins.
Label = 7-day forward return rank. One row per day (the 00:00 UTC bar). Purged walk-forward: a model fitted at day r
trains on rows whose label ended at least 7 days (the embargo) before r; refit every 28 days; first model after 180
days of history. TRAIN_END = 2025-12-15 00:00 UTC (before the explore window's end): after it the model is frozen,
`botterter ml train` writes it to strategies/models/xs_ml_v1.lgb.txt and this file pins its SHA256 (MODEL_SHA256):
the confirmation on the hidden newest year scores with exactly that file, and so would a strategy.
LightGBM settings = the equity MLStrategy's (learning rate 0.05, 15 leaves, 300 rows per leaf, 200 rounds).

Book: long the top 20 %, short the bottom 20 % of the model's scores, equal weight, 7-day hold, decisions on the
00:00 UTC bars of 7-day multiples.

Known weaknesses: ~2 years of explore data at a 7-day horizon is only ~100 independent periods for ~95 coins; ML
may not beat the linear composite (`botterter ml check` reports both and the PBO). No horizon under 1 day.
"""
NAME = "xs_ml_v1"
KIND = "cross"
FAMILY = "ml"
BAR_MINUTES = 60
HORIZONS = [10080]
QUANTILE = 0.2
WEIGHTING = "equal"
MIN_COINS = 20
WARMUP_DAYS = 31            # factor windows; the confirmation scores with the pinned frozen model (MODEL_SHA256)
CONFIRM = {"horizon": 10080, "side": "follow"}
TRAIN_END_MS = 1765756800000   # 2025-12-15 00:00 UTC
MEMBER_RULE = {"cutoff": "2026-12-16", "t_min": 2.0}
MEMBERS = {
    "xs_attention_composite": {"version": "0a870187f4da1f3b", "side": "follow"},
    "xs_frog_in_pan": {"version": "80b88965d71d6e10", "side": "follow"},
    "xs_funding_stubborn": {"version": "787b91d0ada9586b", "side": "follow"},
    "xs_participation_shock": {"version": "ed4dbec6ad57bba4", "side": "follow"},
    "xs_young_supply_overhang": {"version": "d1fa462b0aba80b8", "side": "follow"},
}
MECHANISM = {
    "counterparty": "the counterparties of the combined signals (see xs_combo_v1 and reports/factors.md): late "
                    "attention buyers, leveraged longs paying funding, under-reacting holders, unlock supply",
    "why_they_lose": "the members' constraints; the model only learns how they interact across coins",
    "why_not_arbitraged": "small, noisy weekly cross-sectional premia on mid-cap perps; capacity too small for desks",
    "cost_budget_bps": "weekly turnover up to ~1.6 x ~10 bps one-way HL taker = ~16 bps per 7 days",
    "kill_rule": "confirmation e < 20 -> drop (no re-tuning: a new version is a new trial); live: paper "
                 "significantly below the backtest",
}

from botterter.discovery.ml import MLConfig  # noqa: E402

MODEL_FILE = "strategies/models/xs_ml_v1.lgb.txt"
MODEL_SHA256 = "bee281d7863a4fa061c1532a4d3612e4ceafbd1ab2c5b07ac4a84f97daf5c663"   # botterter ml train (2026-12-16)
ML_CONFIG = MLConfig(horizon_min=10080, train_end_ms=TRAIN_END_MS, members=MEMBERS,
                     model_file=MODEL_FILE if MODEL_SHA256 else None, model_sha256=MODEL_SHA256)


def scores(panel):
    from pathlib import Path

    from botterter.discovery.ml import scores as ml_scores

    return ml_scores(panel, ML_CONFIG, Path(__file__).resolve().parents[1])
