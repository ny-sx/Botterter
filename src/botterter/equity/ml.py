"""ML combination strategies for US equities (human decision 2026-12-15: allowed without a single MECHANISM; the
gate judges each file version once, as one trial, with the newest year as holdout).

MLStrategy learns, walk-forward, how the feature library (equity/features.py) predicts each stock's forward return
rank at the strategy's EXECUTION point over HORIZON days, and holds the top N_LONG names long and the bottom
N_SHORT short (GROSS split evenly), rebalancing every HORIZON days.

Affordability (2026-12-17): the runtime trades whole shares out of a small allotment (100,000 JPY ~ USD 620; the
first live stage is pilot_fraction of it). With AFFORDABLE (default) the universe keeps only stocks of which
MIN_SHARES whole shares fit into one name's slice at that size (md.affordable), in training and in trading, so the
backtest does not hold names the account cannot buy. Fewer names = more stocks affordable.

Causality: a label of row s (the fill-to-fill return from s to s + HORIZON) is known at the close of row
s + HORIZON + 1 at every execution point, so a model used from row t trains on rows s <= t - HORIZON - 1 only.
Features are causal by construction (equity/features.py). Models are cached by a hash of their exact training
data and settings: truncated re-runs (the gate's causality check) reuse a model only when its training data is
bit-identical, so a look-ahead in the inputs still changes the result and is detected.

Subclass it in strategies/eq/<name>.py (template strategies/eq/_template_ml.py). Every change of the file is a new
version (extra trials in the deflated Sharpe): choose the settings once, from the factor sweep and the mechanism
families, not by re-running the gate.
"""
from __future__ import annotations

import hashlib
import json
import logging

import numpy as np
import pandas as pd

from ..strategy import Strategy
from . import features as FT

log = logging.getLogger(__name__)
_CACHE: dict[str, object] = {}
_CACHE_MAX = 400


def label_frame(md, horizon: int) -> pd.DataFrame:
    """Fill-to-fill forward return of each row at md.execution (NaN where unknown); with md.exit (session holding,
    HORIZON 1) the entry-to-exit return, known by the close of row s + 2 at the latest."""
    if getattr(md, "exit", None) is not None:
        e, x = md.round_trip()
        return x / e - 1
    fp = md.fill_prices()
    F = md.close.shift(-1) if fp is None else fp.ffill(limit=2).where(md.close.notna())
    return F.shift(-horizon) / F - 1


def _xrank(frame: pd.DataFrame) -> np.ndarray:
    """Cross-sectional percentile rank - 0.5 per row; missing -> 0 (the median)."""
    r = frame.rank(axis=1, pct=True) - 0.5
    return r.fillna(0.0).to_numpy(dtype=np.float32)


class MLStrategy(Strategy):
    FAMILY = "eq_ml"
    TIMEFRAME = "1d"
    EXECUTION = "close"
    EXIT: str | None = None                  # session holding (then HORIZON = 1): see strategies/eq/_template.py
    FEATURES: list[str] | None = None        # None = every library feature valid at EXECUTION
    HORIZON = 5                              # label horizon and rebalance period (trading days)
    RETRAIN_EVERY = 63                       # trading days between model refits
    MIN_TRAIN_DAYS = 504                     # first model after this many rows
    TRAIN_EVERY_NTH = 2                      # training dates subsample (labels overlap anyway)
    N_LONG = 5
    N_SHORT = 5
    GROSS = 1.0
    MIN_DOLLAR_VOLUME = 5e7                  # stocks the model may trade (20-day median)
    AFFORDABLE = True                        # only stocks MIN_SHARES whole shares of fit a name's live slice
    MIN_SHARES = 1
    ROUNDS = 200                             # boosting rounds
    MODEL = {"learning_rate": 0.05, "num_leaves": 15, "min_data_in_leaf": 300, "bagging_fraction": 0.8,
             "bagging_freq": 1, "feature_fraction": 0.7, "lambda_l2": 5.0}
    PARAM_GRID: dict = {}

    # ---------------------------------------------------------------------------------------------- pieces
    def feature_names(self, md) -> list[str]:
        names = self.FEATURES or FT.names()
        return [n for n in names if FT.valid_at(n, md.execution)]

    def universe(self, md) -> pd.DataFrame:
        u = md.tradable(self.MIN_DOLLAR_VOLUME)
        etfs = [c for c in u.columns if c in FT.ETFS]
        u[etfs] = False
        if self.AFFORDABLE and hasattr(md, "affordable"):
            n = self.N_LONG + (self.N_SHORT if self.N_SHORT > 0 else 0)
            u &= md.affordable(n, self.GROSS, self.MIN_SHARES).reindex(index=u.index, columns=u.columns,
                                                                       fill_value=False)
        return u

    def _model(self, X: np.ndarray, y: np.ndarray):
        h = hashlib.sha256()
        h.update(json.dumps({"m": self.MODEL, "r": self.ROUNDS, "cls": type(self).__name__}, sort_keys=True).encode())
        h.update(X.tobytes())
        h.update(y.tobytes())
        key = h.hexdigest()
        if key in _CACHE:
            return _CACHE[key]
        import lightgbm as lgb

        params = {"objective": "regression", "seed": 7, "deterministic": True, "force_row_wise": True,
                  "num_threads": 4, "verbose": -1, **self.MODEL}
        m = lgb.train(params, lgb.Dataset(X, label=y, free_raw_data=True), num_boost_round=int(self.ROUNDS))
        if len(_CACHE) >= _CACHE_MAX:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = m
        return m

    def scores(self, md) -> pd.DataFrame:
        """Model score per day and stock (NaN before the first model or outside the universe)."""
        names = self.feature_names(md)
        feats = FT.build(md, names)
        names = [n for n in names if n in feats]
        if not names:
            raise ValueError("no features could be computed")
        uni = self.universe(md)
        U = uni.to_numpy()
        X = np.stack([_xrank(feats[n].where(uni)) for n in names], axis=2)          # T x N x K
        lab = label_frame(md, self.HORIZON).where(uni)
        Y = (lab.rank(axis=1, pct=True) - 0.5).to_numpy(dtype=np.float32)        # T x N, NaN unknown
        T = len(md.index)
        out = np.full((T, len(md.symbols)), np.nan)
        h = int(self.HORIZON)
        for t in range(self.MIN_TRAIN_DAYS, T, self.RETRAIN_EVERY):
            last = t - h - 1
            rows = np.arange(0, last + 1, self.TRAIN_EVERY_NTH)
            if len(rows) < 100:
                continue
            m = U[rows] & ~np.isnan(Y[rows])
            if m.sum() < 1000:
                continue
            Xt = X[rows][m]
            yt = Y[rows][m]
            model = self._model(np.ascontiguousarray(Xt), np.ascontiguousarray(yt))
            stop = min(T, t + self.RETRAIN_EVERY)
            for r in range(t, stop):
                ok = U[r]
                if ok.sum() < self.N_LONG + self.N_SHORT:
                    continue
                pred = np.full(len(md.symbols), np.nan)
                pred[ok] = model.predict(X[r][ok])
                out[r] = pred
        return pd.DataFrame(out, index=md.index, columns=md.symbols)

    def weights(self, md) -> pd.DataFrame:
        if self.EXIT is not None and int(self.HORIZON) != 1:
            raise ValueError(f"{self.NAME}: EXIT (session holding) needs HORIZON = 1")
        s = self.scores(md)
        w = pd.DataFrame(np.nan, index=md.index, columns=md.symbols)
        first = s.notna().any(axis=1)
        if not first.any():
            return w.fillna(0.0)
        start = int(np.argmax(first.to_numpy()))
        short = self.N_SHORT > 0
        for r in range(start, len(md.index), int(self.HORIZON)):
            row = s.iloc[r].dropna()
            if len(row) < self.N_LONG + self.N_SHORT:
                continue
            order = row.sort_values(kind="mergesort")
            book = pd.Series(0.0, index=md.symbols)
            per = self.GROSS / ((self.N_LONG + self.N_SHORT) if short else self.N_LONG)
            book[order.index[-self.N_LONG:]] = per
            if short:
                book[order.index[: self.N_SHORT]] = -per
            w.iloc[r] = book.to_numpy()
        return w.ffill().fillna(0.0)
