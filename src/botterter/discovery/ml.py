"""ML combination lane for Hyperliquid (added 2026-12-16, human decision; wiki/methods/ml_discovery.md).

Ported from the equity ML strategies (equity/ml.py): a LightGBM model learns, walk-forward, how a library of causal
cross-sectional features predicts each coin's forward return rank over the pre-registered horizon. It is used inside
an ordinary cross hypothesis file (`KIND = "cross"`, `FAMILY = "ml"`, scores(panel) -> ml.scores(panel, CONFIG)),
so the screen's costs (turnover x HL taker cost per coin, funding at Binance rates, maker net), its truncation
look-ahead check, the confirmation queue and the one-shot confirmation all apply unchanged.

Causality and leakage:
- features: the factor-sweep definitions (discovery/factors.py) restricted to fields the live runtime also has
  (RUNTIME_FIELDS), each turned into a cross-sectional rank among liquid coins at the same bar; optionally the
  pinned composite members' signed ranks (discovery/combo.py).
- rows: one per day, the bar that closes at 00:00 UTC. Label of a row = the coin's return from that close over the
  horizon, ranked across coins; it is known at label_end = decision close + horizon.
- a model fitted at decision close r trains only on rows with label_end <= min(r - embargo, TRAIN_END) (embargo
  defaults to the horizon: purged walk-forward). Refits happen on fixed UTC days (every `retrain_days` since the
  epoch), so truncating the panel reproduces every earlier model bit for bit and the screen's look-ahead check works.
- TRAIN_END (ms) is fixed in the hypothesis file before its first exploration and must not be later than the
  explore window's end: after it the model is frozen. The confirmation on the hidden newest year therefore scores
  with the very model that `botterter ml train` writes for a strategy (strategies/models/<name>.lgb.txt), whose
  SHA256 the strategy file pins (load_pinned_model), so the approved code hash covers the model too.

Diagnostics (`botterter ml check`): purged k-fold CV (rank IC per day), the walk-forward IC, the probability of
backtest overfitting (CSCV over {members, composite, ML}) and feature importances, explore window only.

Traps (survey): no fitting of the combination on the history the members were picked on beyond this one fixed
model; no horizons under 1 day (costs); no HRP or meta-labelling at this scale. One file version = one trial: never
tune MODEL settings on screen or gate results.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import logging
import math
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import PROJECT_ROOT, load_settings
from . import combo
from .factors import FACTORS, _liquid

log = logging.getLogger(__name__)

MIN = 60_000
DAY = 86_400_000
# panel fields the live runtime can rebuild from MarketData (panel_from_md); trades / taker flow / L-S ratios /
# kimchi are research-only and therefore not ML features
RUNTIME_FIELDS = ("open", "high", "low", "close", "volume", "quote_volume", "funding_h", "oi_usd", "premium",
                  "age_days")
DEFAULT_FEATURES = ("mom_1d", "mom_3d", "mom_7d", "mom_28d", "mom_28d_skip7", "resid_mom_7d", "low_vol",
                    "low_max_ret", "low_beta", "size_liquidity", "volume_shock", "oi_change_3d", "oi_to_volume",
                    "funding_carry", "funding_change", "premium_level", "young_listing", "near_30d_high")
LGB_PARAMS = {"learning_rate": 0.05, "num_leaves": 15, "min_data_in_leaf": 300, "bagging_fraction": 0.8,
              "bagging_freq": 1, "feature_fraction": 0.7, "lambda_l2": 5.0}
_CACHE: dict[str, object] = {}
_CACHE_MAX = 200


@dataclass
class MLConfig:
    horizon_min: int                         # label horizon (minutes, >= 1 day)
    train_end_ms: int                        # no label after this is ever used for fitting
    features: tuple[str, ...] = DEFAULT_FEATURES
    members: dict | None = None              # pinned composite members, used as extra features
    retrain_days: int = 28
    min_train_days: int = 180                # first model this long after the first liquid row
    embargo_min: int | None = None           # default: the horizon
    rounds: int = 200
    params: dict = field(default_factory=lambda: dict(LGB_PARAMS))
    min_rows: int = 2000
    # the frozen model (botterter ml train), pinned by SHA256: scores rows after TRAIN_END + embargo, so the one
    # confirmation (whose panel holds only WARMUP_DAYS of history) and a strategy use the very same model
    model_file: str | None = None            # relative to the project root, e.g. strategies/models/<name>.lgb.txt
    model_sha256: str | None = None

    @property
    def embargo_ms(self) -> int:
        return int((self.horizon_min if self.embargo_min is None else self.embargo_min) * MIN)

    def validate(self) -> None:
        if self.horizon_min < 1440:
            raise ValueError("ML horizons under 1 day are not allowed (costs eat them: survey traps)")
        bad = [f for f in self.features if f not in FACTORS]
        if bad:
            raise ValueError(f"unknown features: {bad}")
        if self.retrain_days < 1 or self.min_train_days < 30:
            raise ValueError("retrain_days >= 1 and min_train_days >= 30")


# ---------------------------------------------------------------------------------------------------- matrices
def _bar_ms(index: pd.DatetimeIndex) -> int:
    return int((index[1] - index[0]) / pd.Timedelta(milliseconds=1))


def daily_rows(index: pd.DatetimeIndex) -> np.ndarray:
    """Positions of the bars that close at 00:00 UTC."""
    ms = index.as_unit("ms").asi8
    return np.where((ms + _bar_ms(index)) % DAY == 0)[0]


def feature_matrix(panel: dict[str, pd.DataFrame], cfg: MLConfig, rows: np.ndarray, root: Path = PROJECT_ROOT):
    """(names, X rows x coins x features as float32 ranks with NaN, liquid universe rows x coins). Each feature is
    computed on the hourly panel (rolling windows) and ranked among liquid coins on the selected rows only, so only
    the daily slices stay in memory."""
    uni = (_liquid(panel) & panel["close"].notna()).iloc[rows]
    names, cols = [], []
    for n in cfg.features:
        f = FACTORS[n][2](panel).iloc[rows]
        cols.append(combo.xrank(f.where(uni)).to_numpy(dtype=np.float32))
        names.append(n)
        del f
    if cfg.members:
        for n, r in combo.member_ranks(panel, cfg.members, root, rows=rows).items():
            cols.append(r.where(uni).to_numpy(dtype=np.float32))
            names.append(f"m:{n}")
    return names, np.stack(cols, axis=2), uni.to_numpy()


@dataclass
class Design:
    names: list[str]
    rows: np.ndarray            # panel row positions (daily)
    t_close: np.ndarray         # decision close per row (ms)
    label_end: np.ndarray       # label known at (ms)
    X: np.ndarray               # rows x coins x features, NaN -> 0 (the median rank)
    U: np.ndarray               # rows x coins: in the liquid universe
    Y: np.ndarray               # rows x coins: label rank (NaN unknown)
    R: np.ndarray               # rows x coins: raw forward return (for diagnostics)


def design(panel: dict[str, pd.DataFrame], cfg: MLConfig, root: Path = PROJECT_ROOT) -> Design:
    cfg.validate()
    idx = panel["close"].index
    bar = _bar_ms(idx)
    if bar != 60 * MIN:
        raise ValueError("the ML lane runs on 1h panels (BAR_MINUTES = 60)")
    di = daily_rows(idx)
    names, X, U = feature_matrix(panel, cfg, di, root)
    X = np.nan_to_num(X, nan=0.0)
    k = int(cfg.horizon_min * MIN // bar)
    c = panel["close"]
    fwd = (c.shift(-k) / c - 1).iloc[di].where(U)    # used only where label_end <= the fitting cut
    R = fwd.to_numpy(dtype=float)
    Y = (fwd.rank(axis=1, pct=True) - 0.5).to_numpy(dtype=np.float32)
    t_close = idx.as_unit("ms").asi8[di].astype(np.int64) + bar
    return Design(names, di, t_close, t_close + int(cfg.horizon_min * MIN), X, U, Y, R)


def training_mask(d: Design, decision_close_ms: float, cfg: MLConfig) -> np.ndarray:
    """Rows a model fitted at `decision_close_ms` may use (purged walk-forward, capped at TRAIN_END)."""
    cut = min(float(decision_close_ms) - cfg.embargo_ms, float(cfg.train_end_ms))
    return d.label_end <= cut


def _fit(X: np.ndarray, y: np.ndarray, cfg: MLConfig):
    h = hashlib.sha256()
    h.update(json.dumps({"p": cfg.params, "r": cfg.rounds}, sort_keys=True).encode())
    h.update(np.ascontiguousarray(X).tobytes())
    h.update(np.ascontiguousarray(y).tobytes())
    key = h.hexdigest()
    if key in _CACHE:
        return _CACHE[key]
    import lightgbm as lgb

    params = {"objective": "regression", "seed": 7, "deterministic": True, "force_row_wise": True,
              "num_threads": 4, "verbose": -1, **cfg.params}
    m = lgb.train(params, lgb.Dataset(X, label=y, free_raw_data=True), num_boost_round=int(cfg.rounds))
    if len(_CACHE) >= _CACHE_MAX:
        _CACHE.pop(next(iter(_CACHE)))
    _CACHE[key] = m
    return m


def _fit_rows(d: Design, mask_rows: np.ndarray, cfg: MLConfig):
    m = mask_rows[:, None] & d.U & np.isfinite(d.Y)
    if int(m.sum()) < cfg.min_rows:
        return None
    return _fit(d.X[m], d.Y[m], cfg)


def _first_ok(d: Design) -> float | None:
    ok = d.U.any(axis=1)
    return float(d.t_close[int(np.argmax(ok))]) if ok.any() else None


def walk_forward(d: Design, cfg: MLConfig, frozen=None) -> np.ndarray:
    """rows x coins predictions (NaN before the first model or outside the universe). Rows after TRAIN_END +
    embargo are scored by `frozen` when given (the pinned model), otherwise by the last walk-forward model."""
    out = np.full(d.U.shape, np.nan)
    first = _first_ok(d)
    if first is None:
        return out
    model = None
    frozen_from = cfg.train_end_ms + cfg.embargo_ms
    for j, tc in enumerate(d.t_close):
        if frozen is not None and tc > frozen_from:
            use = frozen
        else:
            if (tc // DAY) % cfg.retrain_days == 0 and tc >= first + cfg.min_train_days * DAY:
                fitted = _fit_rows(d, training_mask(d, tc, cfg), cfg)
                model = fitted if fitted is not None else model
            use = model
        if use is not None and d.U[j].sum() >= 10:
            out[j, d.U[j]] = use.predict(d.X[j][d.U[j]])
    return out


def pinned(cfg: MLConfig, root: Path = PROJECT_ROOT):
    """The frozen model of a config (None when the config pins none)."""
    if not cfg.model_file:
        return None
    if not cfg.model_sha256:
        raise ValueError("model_file needs model_sha256")
    return load_pinned_model(root / cfg.model_file, cfg.model_sha256)


def scores(panel: dict[str, pd.DataFrame], cfg: MLConfig, root: Path = PROJECT_ROOT) -> pd.DataFrame:
    """Score frame for a cross hypothesis: model predictions on the daily rows, NaN on every other bar."""
    d = design(panel, cfg, root)
    ref = panel["close"]
    out = np.full(ref.shape, np.nan)
    out[d.rows] = walk_forward(d, cfg, pinned(cfg, root))
    return pd.DataFrame(out, index=ref.index, columns=ref.columns)


def final_model(panel: dict[str, pd.DataFrame], cfg: MLConfig, root: Path = PROJECT_ROOT):
    """The frozen model: every row with label_end <= TRAIN_END (what walk_forward uses after TRAIN_END + embargo)."""
    d = design(panel, cfg, root)
    return _fit_rows(d, training_mask(d, cfg.train_end_ms + cfg.embargo_ms, cfg), cfg), d


# ---------------------------------------------------------------------------------------------------- diagnostics
def daily_ic(pred: np.ndarray, Y: np.ndarray, U: np.ndarray, min_coins: int = 10) -> np.ndarray:
    """Spearman rank correlation per row between predictions and label ranks (NaN where too few coins)."""
    out = np.full(len(pred), np.nan)
    for j in range(len(pred)):
        m = U[j] & np.isfinite(pred[j]) & np.isfinite(Y[j])
        if m.sum() < min_coins:
            continue
        a = pd.Series(pred[j][m]).rank().to_numpy()
        b = pd.Series(Y[j][m]).rank().to_numpy()
        if a.std() > 0 and b.std() > 0:
            out[j] = float(np.corrcoef(a, b)[0, 1])
    return out


def _t(x: np.ndarray, step: int = 1) -> float:
    """t of the mean of a daily series, on every `step`-th value (non-overlapping labels)."""
    x = x[np.isfinite(x)][::max(1, step)]
    if len(x) < 3 or x.std(ddof=1) == 0:
        return float("nan")
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x))))


def purged_cv(d: Design, cfg: MLConfig, k: int = 5) -> list[dict]:
    """Blocked k-fold CV over the explore rows (label_end <= TRAIN_END). A training row is dropped when its label
    interval [t_close, label_end] comes within the embargo of the test block (purge + embargo on both sides)."""
    usable = (d.label_end <= cfg.train_end_ms) & d.U.any(axis=1)
    js = np.where(usable)[0]
    if len(js) < 2 * k:
        return []
    step = max(1, int(cfg.horizon_min // 1440))
    out = []
    for f, block in enumerate(np.array_split(js, k)):
        a, b = d.t_close[block[0]], d.t_close[block[-1]]
        train = usable & ((d.label_end < a - cfg.embargo_ms) | (d.t_close > b + cfg.horizon_min * MIN + cfg.embargo_ms))
        model = _fit_rows(d, train, cfg)
        if model is None:
            out.append({"fold": f, "start": int(a), "end": int(b), "ic": float("nan"), "t": float("nan"), "n": 0})
            continue
        pred = np.full((len(block), d.U.shape[1]), np.nan)
        for i, j in enumerate(block):
            if d.U[j].any():
                pred[i, d.U[j]] = model.predict(d.X[j][d.U[j]])
        ic = daily_ic(pred, d.Y[block], d.U[block])
        out.append({"fold": f, "start": int(a), "end": int(b), "ic": float(np.nanmean(ic)) if np.isfinite(ic).any()
                    else float("nan"), "t": _t(ic, step), "n": int(np.isfinite(ic).sum()),
                    "train_rows": int(train.sum())})
    return out


def pbo(perf: pd.DataFrame, n_blocks: int = 10) -> dict:
    """Probability of backtest overfitting by CSCV (Bailey et al.): rows = periods, columns = candidates. For every
    split of the blocks into halves, take the best candidate in-sample and its relative rank out of sample;
    PBO = share of splits where it ranks at or below the median."""
    perf = perf.dropna()
    n, m = perf.shape
    if m < 2 or n < 2 * n_blocks:
        return {"pbo": float("nan"), "splits": 0, "candidates": m}
    blocks = np.array_split(np.arange(n), n_blocks)
    vals = perf.to_numpy()
    lam = []
    for comb in itertools.combinations(range(n_blocks), n_blocks // 2):
        is_idx = np.concatenate([blocks[i] for i in comb])
        oos_idx = np.concatenate([blocks[i] for i in range(n_blocks) if i not in comb])
        best = int(np.argmax(vals[is_idx].mean(axis=0)))
        oos = vals[oos_idx].mean(axis=0)
        w = (pd.Series(oos).rank().iloc[best]) / (m + 1)
        lam.append(math.log(w / (1 - w)))
    lam = np.array(lam)
    return {"pbo": float((lam <= 0).mean()), "splits": len(lam), "candidates": m,
            "best_is": str(perf.mean().idxmax())}


# ---------------------------------------------------------------------------------------------------- runtime
def load_pinned_model(path: Path, sha256: str):
    """LightGBM model from a text file whose SHA256 must equal the strategy's pinned value (the approval pins the
    strategy file, the strategy file pins the model)."""
    import lightgbm as lgb

    blob = Path(path).read_bytes()
    got = hashlib.sha256(blob).hexdigest()
    if got != sha256:
        raise ValueError(f"model file {path} has sha256 {got[:16]}.., the strategy pins {sha256[:16]}..")
    return lgb.Booster(model_str=blob.decode("utf-8"))


def predict_frozen(panel: dict[str, pd.DataFrame], booster, cfg: MLConfig, root: Path = PROJECT_ROOT) -> pd.DataFrame:
    """Scores of a frozen model on the daily rows of a panel (for strategies)."""
    ref = panel["close"]
    di = daily_rows(ref.index)
    _, X, U = feature_matrix(panel, cfg, di, root)
    X = np.nan_to_num(X, nan=0.0)
    out = np.full(ref.shape, np.nan)
    for i, j in enumerate(di):
        if U[i].sum() >= 10:
            row = np.full(ref.shape[1], np.nan)
            row[U[i]] = booster.predict(X[i][U[i]])
            out[j] = row
    return pd.DataFrame(out, index=ref.index, columns=ref.columns)


def panel_from_md(md, ref: str = "binanceusdm", data_dir: Path | None = None) -> dict[str, pd.DataFrame]:
    """The RUNTIME_FIELDS of a screen panel rebuilt from a strategy's MarketData (1h): Binance bars, Binance funding
    per hour, OI (USD) and premium from market_ctx, days since the Binance listing. quote_volume = volume x close
    (bar-level approximation of Binance's quote volume). Fields outside RUNTIME_FIELDS are NaN."""
    from ..data.listings import onboard_ms

    cols = md.close.columns
    b = md.bars(ref)
    p = {f: b[f].reindex(index=md.index, columns=cols) for f in ("open", "high", "low", "close", "volume")}
    p["quote_volume"] = p["volume"] * p["close"]
    p["funding_h"] = md.funding_rate_hourly(ref).reindex(index=md.index, columns=cols)
    p["oi_usd"] = md.ctx("open_interest_usd", ref).reindex(index=md.index, columns=cols)
    p["premium"] = md.ctx("premium", ref).reindex(index=md.index, columns=cols)
    ob = onboard_ms(data_dir or load_settings().data_dir)
    t_ms = md.index.as_unit("ms").asi8.astype(float) + _bar_ms(md.index)
    p["age_days"] = pd.DataFrame({c: (t_ms - ob[c]) / DAY if c in ob else np.nan for c in cols}, index=md.index)
    for f in ("trades", "taker_buy_quote_volume", "ls_accounts", "top_ls_accounts", "kimchi", "kimchi_mkt",
              "up_value_usd", "korea_share", "korea_share_24h"):
        p[f] = pd.DataFrame(np.nan, index=md.index, columns=cols)
    return p


# ---------------------------------------------------------------------------------------------------- CLI
def _explore_panel(hyp, root: Path, data_dir: Path | None, now_ms: int | None, progress=None):
    """The panel a full explore of this file version sees (same window and warmup as screen.run_screen)."""
    from . import cross
    from .screen import HypothesisLedger, bulk_coins, bulk_first_ms, windows

    s = load_settings(root)
    data_dir = data_dir or s.data_dir
    (e0, e1), _ = windows(float(s.get("bulk.confirm_days", 365)), now_ms)
    fixed = HypothesisLedger().explore_end(hyp.name, hyp.version)
    lo, hi = max(e0, bulk_first_ms(data_dir)), (min(fixed, e1) if fixed is not None else e1)
    warm = int(float(getattr(hyp.module, "WARMUP_DAYS", 3)) * DAY)
    coins = bulk_coins(data_dir, "hl")
    panel, *_ = cross.build_panel(data_dir, coins, int(getattr(hyp.module, "BAR_MINUTES", 60)), max(0, lo - warm),
                                  hi, progress)
    return panel, lo, hi


def check(path: Path, root: Path = PROJECT_ROOT, data_dir: Path | None = None, now_ms: int | None = None,
          progress=None) -> tuple[Path, dict]:
    """Diagnostics of a combination-family hypothesis on its explore window; writes reports/ml/<name>.md and logs
    one `ml_check` row (name `ml:<name>`) in the hypothesis ledger."""
    from types import SimpleNamespace

    from .screen import HypothesisLedger, load_hypothesis

    hyp = load_hypothesis(Path(path), root)
    mod = hyp.module
    if mod.FAMILY != combo.COMBO_FAMILY:
        raise ValueError(f"ml check is for FAMILY = '{combo.COMBO_FAMILY}' hypotheses")
    cfg: MLConfig | None = getattr(mod, "ML_CONFIG", None)
    members = getattr(mod, "MEMBERS", None) or (cfg.members if cfg else None) or {}
    t0 = time.time()
    out: dict = {"name": hyp.name, "version": hyp.version}
    rule = getattr(mod, "MEMBER_RULE", None)
    out["pin_problems"] = (combo.pin_problems(members, rule["cutoff"], float(rule["t_min"]), root)
                           if rule and members else ["no MEMBER_RULE"] if members else [])
    panel, lo, hi = _explore_panel(hyp, root, data_dir, now_ms, progress)
    h = int(mod.CONFIRM["horizon"])
    base = MLConfig(horizon_min=h, train_end_ms=int(cfg.train_end_ms if cfg else hi), features=(),
                    members=members or None)
    if cfg is not None and cfg.train_end_ms > hi:
        out["train_end_problem"] = f"TRAIN_END {cfg.train_end_ms} is after the explore end {hi}"
    d = design(panel, cfg or base, root)
    in_win = (d.t_close >= lo) & (d.label_end <= min(hi, (cfg or base).train_end_ms))
    step = max(1, h // 1440)
    perf = {}
    mranks = combo.member_ranks(panel, members, root, rows=d.rows) if members else {}
    for n, r in mranks.items():
        perf[f"member:{n}"] = daily_ic(r.to_numpy(), d.Y, d.U)
    if members:
        perf["composite"] = daily_ic(combo.composite(panel, members, root).to_numpy()[d.rows], d.Y, d.U)
    if cfg is not None:
        perf["ml"] = daily_ic(walk_forward(d, cfg), d.Y, d.U)
        out["cv"] = purged_cv(d, cfg)
        model, _ = final_model(panel, cfg, root)
        frozen = pinned(cfg, root)
        if frozen is not None and model is not None:
            j = np.where(d.U.any(axis=1))[0][-5:]
            same = all(np.allclose(frozen.predict(d.X[i][d.U[i]]), model.predict(d.X[i][d.U[i]])) for i in j)
            out["pinned_model"] = "matches the final model" if same else "DIFFERS from the final model"
        if model is not None:
            gain = model.feature_importance("gain")
            out["importance"] = sorted(zip(d.names, (gain / max(gain.sum(), 1e-12)).round(4).tolist()),
                                       key=lambda x: -x[1])
    pf = pd.DataFrame({k: v[in_win] for k, v in perf.items()})
    out["ic"] = {k: {"mean": float(np.nanmean(v)) if np.isfinite(v).any() else float("nan"), "t": _t(v, step),
                     "days": int(np.isfinite(v).sum())} for k, v in pf.items()}
    out["pbo"] = pbo(pf)
    out["window"] = [lo, hi]
    out["seconds"] = round(time.time() - t0, 1)
    rep = _write_check(out, hyp, root)
    HypothesisLedger().log_screen(SimpleNamespace(name=f"ml:{hyp.name}", version=hyp.version, module=mod), "ml_check",
                                  lo, hi, int(in_win.sum()), out, str(rep))
    return rep, out


def _day(ms) -> str:
    return pd.Timestamp(int(ms), unit="ms", tz="UTC").strftime("%Y-%m-%d")


def _write_check(out: dict, hyp, root: Path) -> Path:
    L = [f"# ML / composite check: {hyp.name}", "",
         f"- version `{hyp.version}`, explore window {_day(out['window'][0])} .. {_day(out['window'][1])}, "
         f"{out['seconds']} s",
         "- diagnostics only (explore data): the screen decides the net result after costs; the one confirmation on "
         "the hidden newest year decides the evidence.", ""]
    if out.get("pin_problems"):
        L += ["**Member pin problems (fix before exploring):**", ""] + [f"- {p}" for p in out["pin_problems"]] + [""]
    if out.get("train_end_problem"):
        L += [f"**{out['train_end_problem']}**", ""]
    if out.get("pinned_model"):
        L += [f"- pinned frozen model: {out['pinned_model']}", ""]
    L += ["## Daily rank IC at the pre-registered horizon (t on non-overlapping days)", "",
          "| candidate | mean IC | t | days |", "|---|---|---|---|"]
    L += [f"| {k} | {v['mean']:+.4f} | {v['t']:+.2f} | {v['days']} |" for k, v in out["ic"].items()]
    p = out["pbo"]
    L += ["", f"PBO (CSCV, {p.get('splits', 0)} splits over {p.get('candidates', 0)} candidates): "
          f"**{p['pbo']:.2f}**" + (f" (best in-sample overall: {p['best_is']})" if p.get("best_is") else ""),
          "(near 0.5 or above: choosing among these on explore data is no better than chance)", ""]
    if out.get("cv"):
        L += ["## Purged / embargoed 5-fold CV of the ML model", "", "| fold | test | mean IC | t | days | train rows |",
              "|---|---|---|---|---|---|"]
        L += [f"| {c['fold']} | {_day(c['start'])} .. {_day(c['end'])} | {c['ic']:+.4f} | {c['t']:+.2f} | {c['n']} | "
              f"{c.get('train_rows', 0)} |" for c in out["cv"]]
        L.append("")
    if out.get("importance"):
        L += ["## Feature importance (gain share, frozen model)", ""]
        L += [f"- {n}: {g:.3f}" for n, g in out["importance"]]
    p = root / "reports" / "ml" / f"{hyp.name}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(L) + "\n", encoding="utf-8")
    return p


def train(path: Path, root: Path = PROJECT_ROOT, data_dir: Path | None = None, now_ms: int | None = None,
          progress=None) -> dict:
    """Write the frozen model of an ML hypothesis to strategies/models/<name>.lgb.txt (+ .json) and return its
    SHA256 (pin it in the strategy file)."""
    from .screen import load_hypothesis

    hyp = load_hypothesis(Path(path), root)
    cfg: MLConfig | None = getattr(hyp.module, "ML_CONFIG", None)
    if cfg is None:
        raise ValueError("ml train needs ML_CONFIG in the hypothesis file")
    panel, lo, hi = _explore_panel(hyp, root, data_dir, now_ms, progress)
    if cfg.train_end_ms > hi:
        raise ValueError(f"TRAIN_END is after the explore end ({_day(hi)}): it would train on the hidden year")
    model, d = final_model(panel, cfg, root)
    if model is None:
        raise ValueError("not enough training rows")
    txt = model.model_to_string()
    d_models = root / "strategies" / "models"
    d_models.mkdir(parents=True, exist_ok=True)
    f = d_models / f"{hyp.name}.lgb.txt"
    f.write_text(txt, encoding="utf-8", newline="\n")
    sha = hashlib.sha256(f.read_bytes()).hexdigest()
    meta = {"hypothesis": hyp.name, "version": hyp.version, "sha256": sha, "train_end_ms": cfg.train_end_ms,
            "horizon_min": cfg.horizon_min, "features": d.names, "written": time.time()}
    (d_models / f"{hyp.name}.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return {"path": str(f), **meta}
