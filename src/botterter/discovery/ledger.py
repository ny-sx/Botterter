"""Forward signal ledger: every scanner hit is a pre-registered event whose outcome is measured later.

Why: the gate needs months of data per idea, and most scanner hits used to be dismissed as "not enough data".
The ledger tests every directional hit automatically, from the moment it fires, on data nobody has seen yet.

1. record()           scanner hits -> events. One per (scanner, symbol, direction) per refractory window, so a
                      condition that persists for hours counts once. Recorded before its outcome exists.
2. update_markouts()  once a horizon has elapsed: the HL mid-price move from entry (first quote at or after
                      decision + delay) to entry + horizon, minus BTC's move over the same span (hedged), minus
                      the funding a holder pays at the rate known at decision time. The round-trip taker cost
                      (gate.yaml fee + liquidity-tier slippage) is stored next to it.
3. evaluate()         per hypothesis (scanner x horizon): anytime-valid e-values for follow and fade on batch
                      means (estats), then e-BH across ALL hypotheses (FDR alpha under any dependence).
4. write_leads()      state/discovery/leads.md|json: PROMOTED hypotheses with their stats, the rest only as counts.
                      The ledger covers the gate's holdout window, so the research agent sees only what passed the
                      FDR-controlled promotion and cannot cherry-pick among unconfirmed hypotheses.

Simplifications (documented in wiki/methods/discovery.md): the BTC hedge leg is not charged costs or funding;
taker costs are charged on both sides (maker execution would be cheaper); quotes are sampled every 60 s.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import logging
import math
import sqlite3
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import yaml

from ..fsutil import replace_atomic
from ..config import PROJECT_ROOT, load_settings
from ..data.query import range_sql, research_cutoff_ms
from . import estats

log = logging.getLogger(__name__)

MIN = 60_000
HOUR = 3_600_000
LEDGER_PATH = PROJECT_ROOT / "state" / "discovery.sqlite"
LEADS_DIR = PROJECT_ROOT / "state" / "discovery"

DEFAULTS: dict = {
    "horizons_minutes": [5, 15, 60, 240, 1440],
    "entry_delay_seconds": 60,       # decision -> order: the entry quote is the first one at or after this
    "mid_stale_seconds": 180,        # a market_ctx mid counts only this long after the target time
    "candle_stale_seconds": 600,     # fallback: first 1m bar that opened at or after the target time
    "give_up_hours": 72,             # still no quote this long after the target time -> missing
    "alpha": 0.10,                   # e-BH false discovery rate across all hypotheses
    "tau": 0.5,                      # e-value mixture scale (effect per batch, in batch SDs)
    "min_prior_batches": 5,          # batches that only calibrate the scale before evidence counts
    "scale_floor_bps": 2.0,
    "overlap_inflation": 1.15,       # neighbouring batches' markout windows overlap a little
    "clip": 3.0,                     # cap on one batch's favourable standardised increment (lucky outliers)
    "min_batches_promote": 20,       # promotion also needs this many batches (rare tails must have had a chance)
    "fallback_sigma_1m_bps": 50.0,   # per-minute volatility assumed when a coin's history is too short (high)
    "wallet_follow_days": 3,         # follow a flagged wallet's trades this long after each flag (wallets.py)
    "wallet_trade_lag_seconds": 120,
    "wallet_max_events_per_update": 3000,
    "refractory_hours": {"default": 6},
}

SCHEMA = """
create table if not exists events (
    id integer primary key autoincrement,
    ts integer not null,              -- ms, decision time (when the scanner fired)
    scanner text not null, family text, symbol text not null, direction integer not null,
    score real, headline text, metrics_json text, version text, source text default 'live',
    dedup_key text);                  -- set by generators without a refractory window (wallet_follow)
create index if not exists ix_ev_key on events (scanner, symbol, direction, ts);
create table if not exists markouts (
    event_id integer not null, horizon integer not null,   -- minutes
    status text not null,                                  -- done | missing
    entry_ts integer, exit_ts integer, entry_px real, exit_px real,
    raw_bps real, btc_bps real, hedged_bps real, funding_bps real, cost_bps real, follow_bps real,
    computed_at integer, sigma_bps real,                   -- predicted SD of the hedged markout (pre-event vol)
    primary key (event_id, horizon));
create table if not exists lead_log (
    ts integer not null, hypothesis text not null, change text not null, side text, e_value real);
create table if not exists meta (key text primary key, value text);
"""


# ---------------------------------------------------------------------------------------------------- config
def discovery_config(settings=None) -> dict:
    s = settings or load_settings()
    cfg = json.loads(json.dumps(DEFAULTS))
    for k, v in (s.get("discovery", {}) or {}).items():
        if k == "refractory_hours":
            cfg[k].update(v or {})
        else:
            cfg[k] = v
    return cfg


def load_costs(root: Path = PROJECT_ROOT) -> tuple[float, list, float]:
    """(taker fee bps, slippage tiers [[min_daily_usd, bps], ...] descending, default slippage) from gate.yaml."""
    g = yaml.safe_load((root / "config" / "gate.yaml").read_text(encoding="utf-8"))
    tiers = sorted(g.get("slippage_tiers_bps") or [], key=lambda t: -t[0])
    return float(g["fee_bps"]), tiers, float(g.get("default_slippage_bps", 5))


def round_trip_cost_bps(day_volume_usd: float | None, fee: float, tiers: list, default: float) -> float:
    """Taker in and out: 2 x (fee + slippage tier of the coin's 24h volume; unknown volume = worst tier)."""
    v = float("nan") if day_volume_usd is None else float(day_volume_usd)
    if tiers:
        slip = (next((float(b) for lo, b in tiers if v >= lo), float(tiers[-1][1])) if np.isfinite(v)
                else float(tiers[-1][1]))
    else:
        slip = default
    return 2.0 * (fee + slip)


def scanner_versions(scanner_cfg: dict) -> dict[str, str]:
    """Version of each scanner = hash of its class source + its thresholds. Evidence is pooled across versions
    (valid under the composite null "no version of this scanner has an edge"); the report counts versions."""
    from ..scanners.runner import ALL_SCANNERS

    out = {}
    for cls in ALL_SCANNERS:
        try:
            src = inspect.getsource(cls)
        except (OSError, TypeError):
            src = cls.__qualname__
        blob = src + json.dumps(scanner_cfg.get(cls.NAME, {}), sort_keys=True, default=str)
        out[cls.NAME] = hashlib.sha256(blob.encode("utf-8")).hexdigest()[:10]
    return out


# hypotheses generated outside the scanners (discovery/wallets.py)
EXTRA_SOURCES = ["wallet_follow"]
WATCH_PREFIX = "watch:"          # forward.update_watch: evidence-only, excluded from promotion


def directional_scanners() -> list[str]:
    from ..scanners.runner import ALL_SCANNERS

    return [c.NAME for c in ALL_SCANNERS if c.DIRECTIONAL]


# ---------------------------------------------------------------------------------------------------- prices
class PricePanel:
    """Quote lookups on HL. Primary: market_ctx mid (sampled every ~60 s); fallback: 1m candle closes."""

    def __init__(self, data_dir: Path, symbols: set[str], lo_ms: int, hi_ms: int, mid_stale_ms: int,
                 candle_stale_ms: int):
        self.mid_stale, self.candle_stale = mid_stale_ms, candle_stale_ms
        self.mid: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        self.ctx: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
        self.close: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        self.ctx_wm = self.candle_wm = 0
        syms = ", ".join("'" + s.replace("'", "''") + "'" for s in sorted(symbols))
        if not syms:
            return
        con = duckdb.connect()
        try:
            src = range_sql(data_dir, "market_ctx", lo_ms, hi_ms, "hyperliquid")
            if src is not None:
                self.ctx_wm = int(con.execute(f"select coalesce(max(ts), 0) from {src} t").fetchone()[0])
                df = con.execute(f"""select symbol, ts, coalesce(nullif(mid, 0), mark) as px,
                        funding_rate / coalesce(nullif(funding_interval_h, 0), 1) as rate_h, day_volume_usd
                        from {src} t where symbol in ({syms}) order by symbol, ts""").df()
                for sym, g in df.groupby("symbol", sort=False):
                    ts = g["ts"].to_numpy(dtype=np.int64)
                    px = g["px"].to_numpy(dtype=float)
                    ok = np.isfinite(px) & (px > 0)
                    self.mid[sym] = (ts[ok], px[ok])
                    self.ctx[sym] = (ts, g["rate_h"].to_numpy(dtype=float), g["day_volume_usd"].to_numpy(dtype=float))
            csrc = range_sql(data_dir, "candles", lo_ms - 2 * MIN, hi_ms, "hyperliquid")
            if csrc is not None:
                self.candle_wm = int(con.execute(f"select coalesce(max(ts), 0) + {MIN} from {csrc} t").fetchone()[0])
                df = con.execute(f"select symbol, ts, close from {csrc} t where symbol in ({syms}) "
                                 f"and close > 0 order by symbol, ts").df()
                for sym, g in df.groupby("symbol", sort=False):
                    self.close[sym] = (g["ts"].to_numpy(dtype=np.int64), g["close"].to_numpy(dtype=float))
        finally:
            con.close()

    def fwd(self, sym: str, t: int) -> tuple[int, float] | None:
        """First quote at or after t: (observation time, price). Never a price from before t."""
        m = self.mid.get(sym)
        if m is not None and len(m[0]):
            i = int(np.searchsorted(m[0], t, "left"))
            if i < len(m[0]) and m[0][i] - t <= self.mid_stale:
                return int(m[0][i]), float(m[1][i])
        c = self.close.get(sym)
        if c is not None and len(c[0]):
            i = int(np.searchsorted(c[0], t, "left"))          # bar OPENED at or after t; its close is at +1m
            if i < len(c[0]) and c[0][i] - t <= self.candle_stale:
                return int(c[0][i]) + MIN, float(c[1][i])
        return None

    def resolvable(self, t: int) -> bool:
        """True once every available source has data past t + its stale window (a missing quote is really
        missing, not just not collected yet). A source with no data at all does not hold the decision up."""
        if not (self.ctx_wm or self.candle_wm):
            return False
        ok_ctx = not self.ctx_wm or self.ctx_wm >= t + self.mid_stale
        ok_candles = not self.candle_wm or self.candle_wm >= t + MIN + self.candle_stale
        return ok_ctx and ok_candles

    def sigma_1m(self, sym: str, t: int) -> float:
        """Per-minute SD (bps) of the coin's BTC-hedged mid log-returns BEFORE t: the larger of the last 24 h and
        the last 1 h (events tend to come in volatile moments). NaN if fewer than 30 returns."""
        a = self.mid.get(sym)
        if a is None:
            return float("nan")
        i0, i1 = int(np.searchsorted(a[0], t - 24 * HOUR, "left")), int(np.searchsorted(a[0], t, "right"))
        ts, lp = a[0][i0:i1], np.log(a[1][i0:i1])
        if sym != "BTC":
            b = self.mid.get("BTC")
            if b is None:
                return float("nan")
            common, ia, ib = np.intersect1d(ts, b[0], return_indices=True)
            ts, lp = common, lp[ia] - np.log(b[1][ib])
        if len(ts) < 31:
            return float("nan")
        dt = np.diff(ts) / MIN
        r = np.diff(lp)
        ok = (dt > 0) & (dt <= 5)
        z = r[ok] / np.sqrt(dt[ok])
        if len(z) < 30:
            return float("nan")
        return 1e4 * max(float(np.std(z, ddof=1)), float(np.std(z[-60:], ddof=1)))

    def ctx_at(self, sym: str, t: int) -> tuple[float, float]:
        """(funding rate per hour, 24h volume USD) from the last market_ctx row at or before t (known at t)."""
        c = self.ctx.get(sym)
        if c is None or not len(c[0]):
            return 0.0, float("nan")
        i = int(np.searchsorted(c[0], t, "right")) - 1
        if i < 0 or t - c[0][i] > HOUR:
            return 0.0, float("nan")
        r = float(c[1][i])
        return (r if np.isfinite(r) else 0.0), float(c[2][i])


# ---------------------------------------------------------------------------------------------------- evidence
@dataclass
class HypothesisResult:
    key: str                          # "<scanner>@<horizon>m"
    scanner: str
    horizon: int
    n_events: int = 0                 # resolved 'done' markouts in closed batches
    n_missing: int = 0
    n_batches: int = 0
    n_pending_events: int = 0         # recorded, not yet in a closed batch
    versions: int = 0
    mean_gross_bps: float = float("nan")   # follow side, before costs
    mean_cost_bps: float = float("nan")
    side: str = "follow"
    mean_net_bps: float = float("nan")     # best side, after costs
    median_net_bps: float = float("nan")
    hit_rate: float = float("nan")         # share of events with net > 0 on the best side
    t_naive: float = float("nan")          # batch t-stat of the best side's net (display only)
    e_follow: float = 1.0
    e_fade: float = 1.0
    e_value: float = 1.0                   # two-sided: mean of follow and fade
    e_loo: float = 1.0                     # e-value without the single most favourable batch
    status: str = "accumulating"           # promoted | fragile | watch | accumulating
    first_event: int | None = None


@dataclass
class LedgerResult:
    updated: int
    alpha: float
    hypotheses: list[HypothesisResult] = field(default_factory=list)

    @property
    def promoted(self) -> list[HypothesisResult]:
        return [h for h in self.hypotheses if h.status == "promoted"]


def closed_batches(ev_ts: np.ndarray, marks: pd.DataFrame, horizon_min: int, now_ms: int) -> pd.DataFrame:
    """Batch = the events whose decision time falls in one block of length max(2 x horizon, 1 h).

    Events in a block share market moves, so the batch mean (not the event) is the unit of evidence. A block is
    used once it has ended (no event can join any more) and every event in it has a resolved markout, so the batch
    sequence only ever grows and the e-process stays sequential. ev_ts: decision times of ALL directional events
    of the scanner; marks: resolved markouts for this horizon (ts, status, follow_bps, cost_bps, sigma_bps).
    se = sqrt(sum of the events' predicted variances) / n: the batch mean's SD if events were independent."""
    L = max(2 * horizon_min, 60) * MIN
    if not len(ev_ts):
        return pd.DataFrame(columns=["block", "gross", "cost", "n", "se"])
    blocks = pd.Series(np.asarray(ev_ts, dtype=np.int64) // L).value_counts()
    m = marks.assign(block=marks["ts"].to_numpy(dtype=np.int64) // L)
    resolved = m["block"].value_counts()
    ended = blocks.index[(blocks.index + 1) * L <= now_ms]
    complete = [b for b in ended if resolved.get(b, 0) >= blocks[b]]
    d = m[m["block"].isin(complete) & (m["status"] == "done")]
    if d.empty:
        return pd.DataFrame(columns=["block", "gross", "cost", "n", "se"])
    d = d.assign(var=d["sigma_bps"].astype(float) ** 2)
    out = d.groupby("block").agg(gross=("follow_bps", "mean"), cost=("cost_bps", "mean"), n=("follow_bps", "size"),
                                 var=("var", "sum"))
    out["se"] = np.sqrt(out["var"]) / out["n"]
    return out.drop(columns="var").reset_index().sort_values("block").reset_index(drop=True)


def _hyp_horizon(metrics_json) -> int | None:
    """The confirmed horizon (minutes) stored with a forward-tracked hypothesis event (discovery/forward.py), so a
    hypothesis confirmed at e.g. 3 or 7 days is also measured there, not only at the standard horizons."""
    try:
        h = json.loads(metrics_json or "{}").get("horizon")
        return int(h) if h else None
    except (ValueError, TypeError, AttributeError):
        return None


def _loo(b: pd.DataFrame, side: str, cfg: dict) -> float:
    """Two-sided e-value with the batch that helps the winning side most removed (outlier dependence)."""
    if len(b) < 2:
        return 1.0
    edge = (b["gross"] - b["cost"]) if side == "follow" else (-b["gross"] - b["cost"])
    rest = b.drop(index=edge.idxmax())
    ev = _evidence(rest, cfg)
    return ev.e_two


def _evidence(b: pd.DataFrame, cfg: dict) -> estats.Evidence:
    return estats.batch_evidence(b["gross"].to_numpy(), b["cost"].to_numpy(), b["se"].to_numpy(),
                                 tau=float(cfg["tau"]), min_prior=int(cfg["min_prior_batches"]),
                                 floor=float(cfg["scale_floor_bps"]), inflation=float(cfg["overlap_inflation"]),
                                 clip=float(cfg["clip"]))


# ---------------------------------------------------------------------------------------------------- ledger
class SignalLedger:
    def __init__(self, path: Path | None = None, cfg: dict | None = None, root: Path = PROJECT_ROOT):
        self.path = Path(path or LEDGER_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=60)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        cols = {r[1] for r in self.db.execute("pragma table_info(markouts)")}
        if "sigma_bps" not in cols:     # 2026-12-07 schema change: recompute markouts (data are unchanged)
            self.db.execute("alter table markouts add column sigma_bps real")
            self.db.execute("delete from markouts")
            self.db.commit()
        if "dedup_key" not in {r[1] for r in self.db.execute("pragma table_info(events)")}:
            self.db.execute("alter table events add column dedup_key text")
        self.db.execute("create unique index if not exists ix_ev_dedup on events (dedup_key)")
        self.db.commit()
        self.cfg = cfg or discovery_config()
        self.root = root

    def close(self) -> None:
        self.db.close()

    # --- 1. events ------------------------------------------------------------------------------------------
    def record(self, cands, versions: dict[str, str] | None = None, source: str = "live") -> list[int]:
        """Insert hits not seen within the scanner's refractory window (same scanner, symbol, direction).
        Non-directional hits (lead_lag, wallets) are kept too: they are counted, not tested."""
        ref = self.cfg["refractory_hours"]
        versions = versions or {}
        ids = []
        for c in cands:
            ts = int(round(float(c.ts) * 1000))
            hours = float(ref.get(c.scanner, ref.get("default", 6)))
            if self.db.execute("select 1 from events where scanner = ? and symbol = ? and direction = ? "
                               "and ts > ? and ts <= ? limit 1",
                               (c.scanner, c.symbol, int(c.direction), ts - int(hours * HOUR), ts)).fetchone():
                continue
            cur = self.db.execute(
                "insert into events (ts, scanner, family, symbol, direction, score, headline, metrics_json, version, "
                "source) values (?,?,?,?,?,?,?,?,?,?)",
                (ts, c.scanner, c.family, c.symbol, int(c.direction), float(c.score), c.headline,
                 json.dumps(c.metrics, default=str), versions.get(c.scanner), source))
            ids.append(int(cur.lastrowid))
        self.db.commit()
        return ids

    def seed_from_candidates(self, path: Path | None = None) -> int:
        """One-off: import the candidate inbox's history (hits recorded before the ledger existed; each was
        stored when it fired, before its outcome). Only hits older than the first live event are imported, so
        batches that may already have been evaluated never change."""
        from ..scanners.base import Candidate
        from ..scanners.runner import ALL_SCANNERS

        if self.db.execute("select count(*) from events where source = 'seed'").fetchone()[0]:
            return 0   # already seeded
        first_live = self.db.execute("select min(ts) from events where source = 'live'").fetchone()[0]
        cutoff = (first_live / 1000.0) if first_live else float("inf")
        by_name = {c.NAME: c for c in ALL_SCANNERS}
        src = sqlite3.connect(path or PROJECT_ROOT / "state" / "candidates.sqlite")
        src.row_factory = sqlite3.Row
        cands = []
        for r in src.execute("select * from candidates order by ts"):
            cls = by_name.get(r["scanner"])
            if cls is None or r["ts"] >= cutoff:
                continue
            metrics = json.loads(r["metrics_json"] or "{}")
            cands.append(Candidate(r["scanner"], r["family"], r["symbol"], float(r["score"]), r["headline"],
                                   metrics, float(r["ts"]), cls.direction_of(metrics)))
        src.close()
        return len(self.record(cands, source="seed"))

    # --- 2. markouts ----------------------------------------------------------------------------------------
    def update_markouts(self, data_dir: Path, now_ms: int | None = None) -> dict:
        now = int(now_ms or time.time() * 1000)
        cfg = self.cfg
        H = sorted(int(h) for h in cfg["horizons_minutes"])
        delay = int(float(cfg["entry_delay_seconds"]) * 1000)
        give_up = int(float(cfg["give_up_hours"]) * HOUR)
        rows = self.db.execute("""
            select e.id, e.ts, e.symbol, e.direction, e.scanner, e.metrics_json, group_concat(m.horizon) as have
            from events e left join markouts m on m.event_id = e.id
            where e.direction != 0 and e.ts <= ?
            group by e.id having count(m.horizon) < ? or e.scanner like 'hyp:%'""", (now, len(H))).fetchall()
        todo = []
        for r in rows:
            have = {int(x) for x in (r["have"] or "").split(",") if x}
            hs = sorted(set(H) | ({_hyp_horizon(r["metrics_json"])} - {None}
                                  if str(r["scanner"]).startswith("hyp:") else set()))
            due = [h for h in hs if h not in have and r["ts"] + delay + h * MIN <= now]
            if due:
                todo.append((r, due))
        if not todo:
            return {"markouts_done": 0, "markouts_missing": 0}
        lo = min(r["ts"] for r, _ in todo) - 24 * HOUR - 5 * MIN     # 24 h before the oldest event: volatility
        panel = PricePanel(data_dir, {r["symbol"] for r, _ in todo} | {"BTC"}, lo, now,
                           int(float(cfg["mid_stale_seconds"]) * 1000), int(float(cfg["candle_stale_seconds"]) * 1000))
        fee, tiers, default_slip = load_costs(self.root)
        fallback_sigma = float(cfg["fallback_sigma_1m_bps"])
        n_done = n_missing = 0
        out = []
        for r, due in todo:
            sym, d, ts = r["symbol"], int(r["direction"]), int(r["ts"])
            entry = panel.fwd(sym, ts + delay)
            if entry is None:
                if panel.resolvable(ts + delay) or now - (ts + delay) > give_up:
                    out += [(r["id"], h, "missing") + (None,) * 10 + (now, None) for h in due]
                    n_missing += len(due)
                continue
            t0, p0 = entry
            s1 = panel.sigma_1m(sym, ts)
            s1 = s1 if np.isfinite(s1) and s1 > 0 else fallback_sigma
            b0 = panel.fwd("BTC", t0) if sym != "BTC" else (t0, 1.0)
            rate_h, vol = panel.ctx_at(sym, ts)
            cost = round_trip_cost_bps(vol, fee, tiers, default_slip)
            for h in due:
                target = t0 + h * MIN
                if target > now:
                    continue
                q1 = panel.fwd(sym, target)
                b1 = panel.fwd("BTC", target) if sym != "BTC" else (target, 1.0)
                if q1 is None or b0 is None or b1 is None:
                    if panel.resolvable(target) or now - target > give_up:
                        out.append((r["id"], h, "missing") + (None,) * 10 + (now, None))
                        n_missing += 1
                    continue
                raw = 1e4 * math.log(q1[1] / p0)
                btc = 1e4 * math.log(b1[1] / b0[1]) if sym != "BTC" else 0.0
                hedged = raw - btc
                funding = rate_h * 1e4 * h / 60.0            # paid by a long over the horizon
                follow = d * (hedged - funding)
                out.append((r["id"], h, "done", t0, q1[0], p0, q1[1], raw, btc, hedged, funding, cost, follow, now,
                            s1 * math.sqrt(h)))
                n_done += 1
        self.db.executemany("insert or replace into markouts (event_id, horizon, status, entry_ts, exit_ts, entry_px, "
                            "exit_px, raw_bps, btc_bps, hedged_bps, funding_bps, cost_bps, follow_bps, computed_at, "
                            "sigma_bps) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", out)
        self.db.commit()
        return {"markouts_done": n_done, "markouts_missing": n_missing}

    # --- 3. evidence ----------------------------------------------------------------------------------------
    def evaluate(self, now_ms: int | None = None) -> LedgerResult:
        now = int(now_ms or time.time() * 1000)
        cfg = self.cfg
        alpha = float(cfg["alpha"])
        H = sorted(int(h) for h in cfg["horizons_minutes"])
        ev = pd.read_sql_query("select id, ts, scanner, version, metrics_json from events where direction != 0",
                               self.db)
        mk = pd.read_sql_query("""select e.scanner, e.ts, m.horizon, m.status, m.follow_bps, m.cost_bps, m.sigma_bps
                                  from markouts m join events e on e.id = m.event_id where e.direction != 0""", self.db)
        names = sorted(set(directional_scanners()) | set(EXTRA_SOURCES) | set(ev["scanner"]))
        res = LedgerResult(updated=now, alpha=alpha)
        for sc in names:
            e_sc = ev[ev["scanner"] == sc]
            extra = (({_hyp_horizon(j) for j in e_sc["metrics_json"]} - {None})
                     if sc.startswith(("hyp:", WATCH_PREFIX)) else set())
            for h in sorted(set(H) | extra):
                hr = HypothesisResult(key=f"{sc}@{h}m", scanner=sc, horizon=h,
                                      versions=int(e_sc["version"].nunique()),
                                      first_event=int(e_sc["ts"].min()) if len(e_sc) else None)
                m = mk[(mk["scanner"] == sc) & (mk["horizon"] == h)]
                b = closed_batches(e_sc["ts"].to_numpy(), m, h, now)
                L = max(2 * h, 60) * MIN
                used = m[(m["ts"] // L).isin(b["block"])] if len(b) else m.iloc[0:0]
                done = used[used["status"] == "done"]
                hr.n_events, hr.n_missing, hr.n_batches = len(done), int((used["status"] == "missing").sum()), len(b)
                hr.n_pending_events = int(len(e_sc) - len(used))
                if len(b):
                    e = _evidence(b, cfg)
                    hr.e_follow, hr.e_fade, hr.e_value, hr.side = e.e_follow, e.e_fade, e.e_two, e.side
                    sgn = 1.0 if e.side == "follow" else -1.0
                    net = sgn * done["follow_bps"] - done["cost_bps"]
                    hr.mean_gross_bps = float(done["follow_bps"].mean())
                    hr.mean_cost_bps = float(done["cost_bps"].mean())
                    hr.mean_net_bps, hr.median_net_bps = float(net.mean()), float(net.median())
                    hr.hit_rate = float((net > 0).mean())
                    hr.t_naive = estats.naive_t(sgn * b["gross"] - b["cost"])
                    hr.e_loo = _loo(b, e.side, cfg)
                res.hypotheses.append(hr)
        # watch:<name> = unconfirmed hypotheses tracked for evidence only (2026-12-09): never in e-BH, never
        # promoted, so forward data cannot stand in for a confirmation (that would be a second FDR budget)
        pool = [h for h in res.hypotheses if not h.scanner.startswith(WATCH_PREFIX)]
        sel = estats.e_bh([h.e_value for h in pool], alpha)
        min_b = int(cfg["min_batches_promote"])
        for h, s in zip(pool, sel):
            if s:
                h.status = "promoted" if (h.e_loo >= 1.0 / alpha and h.n_batches >= min_b) else "fragile"
            elif h.e_value >= 1.0 / alpha:
                h.status = "watch"
        for h in res.hypotheses:
            if h.scanner.startswith(WATCH_PREFIX):
                h.status = "evidence-only"
        self._log_changes(res)
        return res

    def _log_changes(self, res: LedgerResult) -> None:
        row = self.db.execute("select value from meta where key = 'promoted'").fetchone()
        before = set(json.loads(row[0])) if row else set()
        now_set = {h.key for h in res.promoted}
        by_key = {h.key: h for h in res.hypotheses}
        for k in sorted(now_set - before):
            self.db.execute("insert into lead_log values (?,?,?,?,?)", (res.updated, k, "promoted", by_key[k].side,
                                                                        by_key[k].e_value))
        for k in sorted(before - now_set):
            h = by_key.get(k)
            self.db.execute("insert into lead_log values (?,?,?,?,?)",
                            (res.updated, k, "faded", h.side if h else None, h.e_value if h else None))
        self.db.execute("insert or replace into meta values ('promoted', ?)", (json.dumps(sorted(now_set)),))
        self.db.commit()

    def ever_promoted(self) -> set[str]:
        return {r[0] for r in self.db.execute("select distinct hypothesis from lead_log where change = 'promoted'")}

    def counts(self) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for r in self.db.execute("""select e.scanner, count(distinct e.id) as events,
                                           count(distinct case when m.status = 'done' then e.id end) as resolved,
                                           count(distinct case when e.direction > 0 then e.id end) as longs,
                                           count(distinct case when e.direction < 0 then e.id end) as shorts,
                                           count(distinct e.symbol) as coins, max(e.ts) as last_ts
                                    from events e left join markouts m on m.event_id = e.id group by 1"""):
            out[r["scanner"]] = {"events": r["events"], "with_markouts": r["resolved"], "long": r["longs"],
                                 "short": r["shorts"], "coins": r["coins"], "last_ts": r["last_ts"]}
        return out

    # --- 4. output ------------------------------------------------------------------------------------------
    def write_leads(self, res: LedgerResult, out_dir: Path | None = None) -> Path:
        """Agent-facing digest: promoted hypotheses with stats; everything else only as counts."""
        out_dir = Path(out_dir or LEADS_DIR)
        out_dir.mkdir(parents=True, exist_ok=True)
        promoted = res.promoted
        faded = sorted(self.ever_promoted() - {h.key for h in promoted})
        counts = self.counts()
        payload = {"updated": res.updated, "alpha": res.alpha, "hypotheses": len(res.hypotheses),
                   "promoted": [_public(h) for h in promoted], "faded": faded, "events_by_scanner": counts}
        _atomic_write(out_dir / "leads.json", json.dumps(payload, indent=1))
        now = datetime.fromtimestamp(res.updated / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        lines = [f"# Discovery leads ({now})", "",
                 f"Forward ledger: every directional scanner hit since it fired, BTC-hedged markouts after taker costs, "
                 f"anytime-valid e-values, e-BH at FDR {res.alpha:.0%} over {len(res.hypotheses)} hypotheses "
                 f"(scanner x horizon). Method: wiki/methods/discovery.md.", "",
                 "## Promoted (confirmed on forward data — build a strategy from these first)", ""]
        if promoted:
            lines += ["| hypothesis | side | e-value | e w/o best batch | events | batches | net bps (mean / median) "
                      "| hit rate | cost bps |", "|---|---|---|---|---|---|---|---|---|"]
            for h in sorted(promoted, key=lambda x: -x.e_value):
                lines.append(f"| {h.key} | {h.side} | {h.e_value:.0f} | {h.e_loo:.0f} | {h.n_events} | {h.n_batches} | "
                             f"{h.mean_net_bps:+.1f} / {h.median_net_bps:+.1f} | {h.hit_rate:.0%} | {h.mean_cost_bps:.1f} |")
        else:
            lines.append("_(none yet — evidence is accumulating)_")
        if faded:
            lines += ["", "## Previously promoted, evidence has since faded", "", ", ".join(faded)]
        lines += ["", "## Events recorded (outcomes of unpromoted hypotheses are not shown on purpose)", "",
                  "Counts only (no outcomes): how often each source fires, in which direction, on how many coins.", "",
                  "| scanner | events | long / short | coins | with markouts | last event |", "|---|---|---|---|---|---|"]
        for sc, c in sorted(counts.items()):
            last = (datetime.fromtimestamp(c["last_ts"] / 1000, tz=timezone.utc).strftime("%m-%d %H:%M")
                    if c.get("last_ts") else "-")
            lines.append(f"| {sc} | {c['events']} | {c['long']} / {c['short']} | {c['coins']} | {c['with_markouts']} "
                         f"| {last} |")
        p = out_dir / "leads.md"
        _atomic_write(p, "\n".join(lines) + "\n")
        return p


def _public(h: HypothesisResult) -> dict:
    """JSON-safe dict (NaN -> None)."""
    out = {}
    for k, v in asdict(h).items():
        if isinstance(v, float):
            v = round(v, 3) if np.isfinite(v) else None
        out[k] = v
    return out


def _atomic_write(p: Path, text: str) -> None:
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    replace_atomic(tmp, p)


def refresh(led: SignalLedger, data_dir: Path, found=None, scanner_cfg: dict | None = None) -> tuple[dict, LedgerResult]:
    """record hits -> wallet-follow events -> due markouts -> evidence -> leads files."""
    from .wallets import update_wallet_follow

    from .forward import update_confirmed, update_watch

    added = led.record(found, scanner_versions(scanner_cfg or {})) if found else []
    now = int(time.time() * 1000)
    extra = {}
    for name, fn in (("wallet_follow", update_wallet_follow), ("confirmed_hypotheses", update_confirmed),
                     ("watch_hypotheses", update_watch)):
        try:
            extra[name] = fn(led, data_dir, now)
        except Exception:
            log.exception("%s update failed", name)
            extra[name] = None
    upd = led.update_markouts(data_dir)
    res = led.evaluate()
    led.write_leads(res)
    return {"recorded": len(added), **extra, **upd, "promoted": len(res.promoted)}, res


def on_scan(found, scanner_cfg: dict, data_dir: Path | None = None) -> dict | None:
    """Called by `botterter scan` after the scanners ran. Never raises: the inbox must not depend on the ledger.
    Research sessions (BOTTERTER_RESEARCH_CUTOFF_MS set) see a truncated lake and must not write the ledger."""
    if research_cutoff_ms() is not None:
        return None
    led = None
    try:
        led = SignalLedger()
        summary, _ = refresh(led, data_dir or load_settings().data_dir, found, scanner_cfg)
        return summary
    except Exception:
        log.exception("discovery ledger update failed")
        return None
    finally:
        if led is not None:
            led.close()
