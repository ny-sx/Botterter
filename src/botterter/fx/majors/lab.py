"""The one judge of the major currencies lane: an idea file -> trades of the whole group -> a verdict on fixed bars.

An idea (strategies/majors/mj_<name>.py) is one rule with the same numbers on every pair its reason covers; which pairs
is written in the file before anything is measured. It is judged on the group's result per day: five trades of one day
move together and are one piece of evidence. Costs, fills and pass lines are here. Fills are the Nikkei lane's
(fx/jp225/lab.py `trade`): pessimistic where M1 bars cannot tell, the stop before the target.

test_idea (research eras) and seal_idea (the sealed years, once per idea) never see the newest hidden days.
"""
from __future__ import annotations

import hashlib
import io
from collections.abc import Callable
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..jp225.lab import ENTRY_WITHIN_MS, MIN_STOP_COSTS, IdeaError, Tape, daily_t, lint, trade
from . import market as mk

SEEN_KINDS = ("fixing", "seen_h1")          # looked at on hourly bars since 2021-12: only 2015-2016 is unseen for them
KINDS = ("residual", "spillover", *SEEN_KINDS, "other")
COLUMNS = ["pair", "ts", "dir", "stop_bps", "target_bps", "hold_min"]
LEAK_POINTS = 12                 # moments per era at which the signals are computed again without the future
PLACEBO_DAYS = 20                # other days for every day with trades
PLACEBO_DRAWS = 1000
CHAIN_DAYS = 14                  # calendar days after which trades that never stop overlapping begin a new bet
BASKETS = ("USD", "JPY")


@dataclass(frozen=True)
class Idea:
    name: str
    kind: str
    reason: str
    pairs: tuple[str, ...]
    material: tuple[str, ...]
    version: str
    signals: Callable[[mk.Market], pd.DataFrame]


# ------------------------------------------------------------------ the file
def load_idea(path: Path, j: dict[str, Any]) -> Idea:
    path = Path(path)
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    source = raw.decode("utf-8")
    try:
        lint(source)
        ns: dict[str, Any] = {"__name__": f"majors_idea_{path.stem}"}
        exec(compile(source, str(path), "exec"), ns)  # noqa: S102 - linted above: no imports or files
    except IdeaError:
        raise
    except Exception as e:  # noqa: BLE001 - whatever the file does wrong is the author's to read
        raise IdeaError(f"{path.name}: {type(e).__name__}: {e}") from e
    if ns.get("NAME") != path.stem or not path.stem.startswith("mj_"):
        raise IdeaError(f"NAME must be the file name mj_<idea>, got {ns.get('NAME')!r}")
    if ns.get("KIND") not in KINDS:
        raise IdeaError(f"KIND must be one of {KINDS}")
    if len(str(ns.get("REASON") or "")) < 40:
        raise IdeaError("REASON: say in a sentence who must trade then and why the price should move")
    pairs, material = tuple(ns.get("PAIRS") or ()), tuple(ns.get("MATERIAL") or ())
    if not pairs or len(set(pairs)) != len(pairs) or not set(pairs) <= set(j["pairs"]):
        raise IdeaError(f"PAIRS: every pair the reason covers, of {j['pairs']}")
    if not set(material) <= set(j["material"]):
        raise IdeaError(f"MATERIAL: pairs to look at only, of {j['material']}")
    if not callable(ns.get("signals")):
        raise IdeaError("signals(m) is missing")
    return Idea(path.stem, ns["KIND"], str(ns["REASON"]), pairs, material, hashlib.sha256(raw).hexdigest()[:12],
                ns["signals"])


# ------------------------------------------------------------------ signals
def signals(idea: Idea, m: mk.Market, max_hold_min: int) -> pd.DataFrame:
    """The idea's entries, checked: pair, ts (decided at this instant), dir (+1 / -1), stop_bps and target_bps (from the
    entry, in 1/10,000 of the price; no target: NaN), hold_min."""
    try:
        s = idea.signals(m)
    except Exception as e:  # noqa: BLE001 - as in load_idea
        raise IdeaError(f"signals(m): {type(e).__name__}: {e}") from e
    if not isinstance(s, pd.DataFrame) or list(s.columns) != COLUMNS:
        raise IdeaError(f"signals(m) must return a DataFrame with the columns {COLUMNS}")
    try:
        s = s.astype({"pair": str, "ts": "int64", "dir": "int64", "stop_bps": float, "target_bps": float,
                      "hold_min": "int64"})
    except (TypeError, ValueError) as e:
        raise IdeaError(f"signals(m): {e}") from e
    if not set(s["pair"]) <= set(idea.pairs):
        raise IdeaError(f"signals for {sorted(set(s['pair']) - set(idea.pairs))}, which PAIRS does not name")
    if not (s["dir"].isin((-1, 1)).all() and (s["stop_bps"] > 0).all() and (s["hold_min"] > 0).all()
            and (s["target_bps"].isna() | (s["target_bps"] > 0)).all()):
        raise IdeaError("dir must be 1 or -1; stop_bps, hold_min and target_bps (or NaN) above 0")
    if (s["hold_min"] > max_hold_min).any():
        raise IdeaError(f"hold_min: at most {max_hold_min}")
    if s.duplicated(["pair", "ts"]).any():
        raise IdeaError("two signals of one pair at the same instant")
    return s.sort_values(["ts", "pair"]).reset_index(drop=True)


def check_no_future(idea: Idea, m: mk.Market, full: pd.DataFrame, max_hold_min: int) -> None:
    """The signals up to a moment must be the same when nothing after it exists. Checked at signals and between."""
    if full.empty:
        return
    rng = np.random.default_rng(int(idea.version, 16))
    bars = m.bars[idea.pairs[0]]["ts"].to_numpy()
    n = LEAK_POINTS * 2 // 3
    at = np.concatenate([rng.choice(full["ts"].to_numpy(), n), rng.choice(bars[len(bars) // 10:], LEAK_POINTS - n)])
    for now in sorted({int(x) for x in at}):
        part, want = signals(idea, m.until(now), max_hold_min), full[full["ts"] <= now].reset_index(drop=True)
        part = part[part["ts"] <= now].reset_index(drop=True)
        same = len(part) == len(want) and part["pair"].equals(want["pair"]) and np.allclose(
            part[COLUMNS[1:]].to_numpy(float), want[COLUMNS[1:]].to_numpy(float), rtol=1e-6, equal_nan=True)
        if not same:
            raise IdeaError(f"looks into the future: at {pd.Timestamp(now, unit='ms')} UTC there were {len(part)} "
                            f"signals so far, with the later data {len(want)} (or other stops or targets)")


# ------------------------------------------------------------------ trades
@dataclass(frozen=True)
class Book:
    """What every simulated trade of an era reads, by traded pair: the tape, where entries are allowed, the currency day."""
    tapes: dict[str, Tape]
    allowed: dict[str, np.ndarray]
    day: dict[str, np.ndarray]

    @classmethod
    def of(cls, m: mk.Market, j: dict) -> Book:
        at, (shut, opens), near = mk.releases(m), j["entries"]["closed_ny"], j["entries"]["release_min"] * mk.MIN_MS
        tapes, allowed, day = {}, {}, {}
        for p in j["pairs"]:
            f = m.bars[p]
            ts, ny = f["ts"].to_numpy("int64"), f["ny"].to_numpy()
            spread, slip = mk.spread_and_slippage(p, f, at, j["costs"])
            tapes[p] = Tape(ts, *(f[k].to_numpy(float) for k in ("open", "high", "low", "close")), spread, slip,
                            np.full(len(ts), len(ts) - 1))
            clear = np.searchsorted(at, ts - near, side="right") == np.searchsorted(at, ts + near, side="left")
            allowed[p] = clear & ~((ny >= shut) & (ny < opens))
            day[p] = f["day"].to_numpy("datetime64[D]").astype("int64")
        return cls(tapes, allowed, day)


def entry_bar(t: Tape, ts: int, hold_min: int) -> int:
    """The first bar that opens at or after ts; -1 when there is none soon, or the era ends before the position does."""
    e = int(np.searchsorted(t.ts, ts))
    late = e >= len(t.ts) or t.ts[e] - ts > ENTRY_WITHIN_MS or t.ts[e] + hold_min * mk.MIN_MS > t.ts[-1] + mk.MIN_MS
    return -1 if late else e


def simulate(b: Book, s: pd.DataFrame, cost: float = 1.0) -> pd.DataFrame:
    """One position at a time in each pair, entered at the first bar that opens at or after the signal. r: the result in
    risks (stops) after costs; every trade risks the same."""
    out = []
    for pair, own in s.groupby("pair", sort=False):
        t, free = b.tapes[pair], -1
        for ts, d, stop, target, hold in own[COLUMNS[1:]].itertuples(index=False):
            e = entry_bar(t, ts, hold)
            if e <= free or not b.allowed[pair][e]:           # -1: no bar
                continue
            unit = t.o[e] / 1e4
            if stop * unit < MIN_STOP_COSTS * t.spread[e]:
                continue
            x, points = trade(t, e, int(d), stop * unit, target * unit, int(hold), cost)
            out.append((pair, e, x, t.ts[e], b.day[pair][e], d, stop, target, hold, points / (stop * unit)))
            free = x
    tr = pd.DataFrame(out, columns=["pair", "e", "x", "ts", "day", "dir", "stop_bps", "target_bps", "hold_min", "r"])
    return tr.sort_values(["ts", "pair"]).reset_index(drop=True)


def bets(b: Book, tr: pd.DataFrame) -> np.ndarray:
    """For every trade the first day of its bet. The trades of one day are one bet; a trade entered on a later day while
    one of another pair is still open belongs to the same bet: the dollar or the yen moves both (until 2026-12-30 every
    day counted as a bet of its own, and yen pairs entered on Monday, Tuesday and Wednesday made luck look like skill)."""
    day, out = tr["day"].to_numpy("int64"), np.empty(len(tr), dtype="int64")
    ends = np.array([b.tapes[p].ts[x] for p, x in zip(tr["pair"], tr["x"], strict=True)], dtype="int64")
    first, last, until = None, None, -1
    for i in np.argsort(tr["ts"].to_numpy(), kind="stable"):
        if first is None or day[i] != last and (tr["ts"].iat[i] > until or day[i] - first >= CHAIN_DAYS):
            first = day[i]
        last, until, out[i] = day[i], max(until, ends[i]), first
    return out


def placebo(b: Book, tr: pd.DataFrame, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """(sum of R, number of trades) of PLACEBO_DRAWS sets of trades like these on other days: all trades of a bet move
    together, to the same New York time, with the same direction, stop, target and holding time. Moved one by one, five
    pairs would look like five independent bets. A bet of several days moves to the same weekday, so that no trade of it
    falls on a weekend."""
    rng = np.random.default_rng(seed)
    days = np.unique(np.concatenate(list(b.day.values())))
    day, bet = tr["day"].to_numpy("int64"), bets(b, tr)
    own, code = np.unique(bet, return_inverse=True)
    other = rng.choice(days, (len(own), PLACEBO_DAYS))
    for i in np.unique(code[day != bet]):
        other[i] = rng.choice(days[(days - own[i]) % 7 == 0], PLACEBO_DAYS)
    to = other[code] + (day - bet)[:, None]
    shift = mk.day_start(to.ravel()).reshape(to.shape) - mk.day_start(day)[:, None]
    total, count = np.zeros(other.shape), np.zeros(other.shape)
    for i, (pair, ts, d, stop, target, hold) in enumerate(
            tr[["pair", "ts", "dir", "stop_bps", "target_bps", "hold_min"]].itertuples(index=False)):
        t = b.tapes[pair]
        for k in range(PLACEBO_DAYS):
            e = entry_bar(t, int(ts + shift[i, k]), int(hold))
            if e >= 0:
                unit = t.o[e] / 1e4
                total[code[i], k] += trade(t, e, int(d), stop * unit, target * unit, int(hold))[1] / (stop * unit)
                count[code[i], k] += 1
    pick = rng.integers(0, PLACEBO_DAYS, (PLACEBO_DRAWS, len(own)))
    rows = np.arange(len(own))
    return total[rows, pick].sum(axis=1), count[rows, pick].sum(axis=1)


def baskets(b: Book, tr: pd.DataFrame) -> dict[str, np.ndarray]:
    """For all dollar and all yen: (R before costs of the basket, R of the idea) for every trade in a pair with that
    currency. The basket holds the currency against the others, in the trade's direction, from its entry to its exit, in
    the group's other pairs with it, scaled to the pair's own hourly moves. An idea that earns no more is a bet on the
    dollar or the yen as a whole."""
    grid = np.unique(np.concatenate([t.ts[::60] for t in b.tapes.values()]))
    hourly = {p: np.log(_known(t, grid)) for p, t in b.tapes.items()}
    out = {}
    for cur in BASKETS:
        sign = {p: 1 if p.startswith(cur) else -1 for p in b.tapes if cur in (p[:3], p[3:])}
        parts = []
        for p, g in tr[tr["pair"].isin(sign)].groupby("pair"):
            rest = [q for q in sign if q != p]
            if not rest:
                continue
            both = np.diff(np.mean([sign[q] * hourly[q] for q in rest], axis=0))
            vol = np.nanstd(np.diff(hourly[p])) / max(float(np.nanstd(both)), 1e-12)
            t = b.tapes[p]
            a, z = t.ts[g["e"].to_numpy()], t.ts[g["x"].to_numpy()] + mk.MIN_MS
            move = np.mean([sign[q] * np.log(_known(b.tapes[q], z) / _known(b.tapes[q], a)) for q in rest], axis=0)
            r = g["dir"].to_numpy() * sign[p] * move * vol * 1e4 / g["stop_bps"].to_numpy()
            parts.append(np.column_stack([r, g["r"].to_numpy()]))
        out[cur] = np.vstack(parts) if parts else np.empty((0, 2))
    return out


def _known(t: Tape, at: np.ndarray) -> np.ndarray:
    """The last close known at each instant."""
    return t.c[np.clip(np.searchsorted(t.ts, at - mk.MIN_MS, side="right") - 1, 0, None)]


# ------------------------------------------------------------------ verdicts
def _era(idea: Idea, j: dict, era: str, data_dir: Path | None) -> tuple[Book, pd.DataFrame]:
    m = mk._load(era, j, data_dir, idea.material)
    seen, hold = mk.without_spread(m), int(j["entries"]["max_hold_min"])
    s = signals(idea, seen, hold)
    check_no_future(idea, seen, s, hold)
    return Book.of(m, j), s


def _mean(r: pd.Series) -> float:
    return float(r.mean()) if len(r) else 0.0


def test_idea(idea: Idea, j: dict, data_dir: Path | None = None) -> dict:
    """The research verdict: every figure of both eras and the checks they pass. Raises IdeaError before anything was
    measured."""
    b, seed = j["bars"], int(idea.version, 16) % 2**32
    eras: dict[str, dict] = {}
    all_tr, draws, pairs_of = [], [], {c: [] for c in BASKETS}
    for era in mk.ERAS:
        book, s = _era(idea, j, era, data_dir)
        tr = simulate(book, s)
        tr["bet"] = bets(book, tr)
        eras[era] = {"trades": len(tr), "days": int(tr["day"].nunique()), "mean_r": _mean(tr["r"]),
                     "win": _mean(tr["r"] > 0), "stressed_r": _mean(simulate(book, s, b["cost_stress"])["r"]),
                     "by_year": {int(y): [len(g), round(float(g.mean()), 3)] for y, g in tr["r"].groupby(
                         pd.to_datetime(tr["day"].astype("int64"), unit="D").dt.year)}}
        if tr.empty:
            continue
        all_tr.append(tr)
        draws.append(placebo(book, tr, seed))
        for c, rows in baskets(book, tr).items():
            pairs_of[c].append(rows)
    tr = pd.concat(all_tr, ignore_index=True) if all_tr else simulate_nothing()
    mean = _mean(tr["r"])
    luck = sum(d[0] for d in draws) / np.maximum(sum(d[1] for d in draws), 1) if draws else np.array([])
    by_pair = tr.groupby("pair")["r"].agg(["sum", "count", "mean"])
    best = by_pair["sum"].idxmax() if len(by_pair) else None
    rest = _mean(tr.loc[tr["pair"] != best, "r"])
    basket = {c: [float(x) for x in np.vstack(v).mean(axis=0)] for c, v in pairs_of.items() if sum(map(len, v))}
    res = {"eras": eras, "trades": len(tr), "days": sum(e["days"] for e in eras.values()), "mean_r": mean,
           "t": daily_t(tr["r"], tr["bet"].to_numpy()), "placebo": float((luck < mean).mean()) if len(luck) else 0.0,
           "by_pair": {p: [int(r["count"]), round(float(r["mean"]), 3)] for p, r in by_pair.iterrows()},
           "best_pair": best, "without_best_r": rest, "basket_r": basket}
    ok = eras.values()
    res["checks"] = {
        f"trades on at least {b['min_days_per_era']} days in each era":
            all(e["days"] >= b["min_days_per_era"] for e in ok),
        "above 0 after costs in both eras": all(e["mean_r"] > 0 for e in ok),
        f"above 0 at {b['cost_stress']} times the costs in both eras": all(e["stressed_r"] > 0 for e in ok),
        f"t of the group's days at least {b['min_t']}": res["t"] >= b["min_t"],
        f"better than {b['min_placebo']:.0%} of the same trades on other days": res["placebo"] >= b["min_placebo"]}
    if len(idea.pairs) > 1:
        res["checks"]["above 0 without its best pair"] = rest > 0
    if idea.kind != "fixing":        # a fixing is about the whole dollar or yen by its reason
        res["checks"]["better than holding all dollar or all yen the same way"] = bool(basket) and all(
            own > held for held, own in basket.values())
    res["passed"] = all(res["checks"].values())
    return res


def simulate_nothing() -> pd.DataFrame:
    return simulate(Book({}, {}, {}), pd.DataFrame(columns=COLUMNS)).assign(bet=0)


def seal_idea(idea: Idea, j: dict, data_dir: Path | None = None) -> bool:
    """True when the idea holds on the sealed years: in both stretches, or in 2015-2016 alone when its kind has been
    looked at since 2021-12. No figure leaves this function, and what the idea prints or raises is swallowed."""
    b = j["bars"]
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        parts, hard = [], []
        for era in mk.SEALED[:1] if idea.kind in SEEN_KINDS else mk.SEALED:
            book, s = _era(idea, j, era, data_dir)
            parts.append(simulate(book, s))
            parts[-1]["bet"] = bets(book, parts[-1])
            hard.append(simulate(book, s, b["cost_stress"])["r"])
        tr = pd.concat(parts, ignore_index=True)
        return bool(all(_mean(p["r"]) > 0 for p in parts) and tr["day"].nunique() >= b["seal_min_days"]
                    and _mean(pd.concat(hard)) > 0 and daily_t(tr["r"], tr["bet"].to_numpy()) >= b["seal_min_t"])
