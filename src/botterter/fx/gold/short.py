"""The short lane of the GOLD forward demo (human decision 2026-12-29, 「短期枠」): modules made for the market of now, on
the demo only, out again after 13 weeks at the latest.

Tests on the past could not show that quick releases earn anything (wiki/fx_gold/prereg_20261229_quick_rotation.md), so
this lane measures it with new trades and without money. A module (strategies/gold_short/, header SHORT: yes) may come
from the newest market, which the daily research never sees; it says in advance why it works now (WHY_NOW) and what
ends it (ENDS_WHEN, and ENDS_ON where that is a day). `add` runs it once in MT5's tester over the last `test_weeks`
weeks at its defaults and lets it in when it is above 0 there, also with one more spread a trade, and makes trades of
its own. The worker builds it into the forward host, looks at it every `look_every_days` business days and takes it out
when its R since it entered is below 0, when its day has come or after `max_days`. Whether ENDS_WHEN has happened is
for a human or an interactive session to say (`end`).

`pool_weeks` weeks after the first module entered, the trades of all of them are judged once, as one: is the mean R
above 0 with t >= `pool_min_t`? A single module has far too few trades to tell. Until then only their number is shown,
and nothing new enters afterwards before the human has decided how it goes on.

Nothing leads from here to the real account: these versions have no gate result, so GoldRegistry.status never calls them
a candidate, and their records in forward_events have names of their own:

  short_checked   the one check of a version, passed or not   short_entered   built into the forward host
  short_looked    it stays after a look                       short_ended     it is over, the next build drops it
  short_pool      the one judgement of all (under POOL)
"""
from __future__ import annotations

import json
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from ..servertime import utc_to_server_ms
from .excluded import excluded_positions, without
from .gate import GoldRefused, _net_r, research_lock_held, research_session, today
from .mql import LintError, load_module, load_pinned, pin_module
from .registry import GoldRegistry
from .renewal import look_days
from .settings import paths
from .tester import RunResult, RunSpec, Tester, TesterBusy, TesterUnavailable, read_trades, weekdays

CHECKED, ENTERED, LOOKED, ENDED, JUDGED = ("short_checked", "short_entered", "short_looked", "short_ended",
                                           "short_pool")
POOL = ("gold_short_pool", "1")          # name and version of the records about all of them
STATE_JA = {"waiting": "組み込み待ち", "running": "稼働中", "ended": "終了", "refused": "検査で不合格"}


# ------------------------------------------------------------------ what the records say
def _of(events: list, event: str) -> dict | None:
    """The detail of the newest record of that kind, with its time (ts)."""
    return next(({**json.loads(e["detail_json"] or "{}"), "ts": float(e["ts"])}
                 for e in reversed(events) if e["event"] == event), None)


def state(events: list) -> str | None:
    """waiting (checked, not in the host yet) | running | ended | refused (by its check) | None: not of this lane."""
    kinds = {e["event"] for e in events}
    if ENDED in kinds:
        return "ended"
    if ENTERED in kinds:
        return "running"
    checked = _of(events, CHECKED)
    return None if checked is None else "waiting" if checked["passed"] else "refused"


def versions(reg: GoldRegistry) -> dict[tuple[str, str], str]:
    """Every version that was checked, in that order -> its state."""
    names = dict.fromkeys((e["name"], e["version"]) for e in reg.forward_events() if e["event"] == CHECKED)
    return {nv: state(reg.forward_events(*nv)) for nv in names}


def judged(reg: GoldRegistry) -> dict | None:
    return _of(reg.forward_events(*POOL), JUDGED)


def _server(ts: float, g: dict) -> pd.Timestamp:
    ms = utc_to_server_ms(np.array([int(ts * 1000)], dtype="int64"), g["server_time"])[0]
    return pd.Timestamp(int(ms), unit="ms")


# ------------------------------------------------------------------ the check before a module enters
Spans = list[tuple[pd.Timestamp, pd.Timestamp]]


def _others(reg: GoldRegistry, g: dict, root: Path | None) -> dict[tuple[str, str], tuple[pd.DataFrame, Spans]]:
    """(trades, the days they cover) of every version that the forward host runs, or will: the tester's of its gate run
    or of its check, and after those the ones it made on the demo. The tester's alone grow old: a version may stay 364
    days, and the check of a new module looks at the last 26 weeks only."""
    from .forward import ACTIVE, host_trades

    runs: dict[tuple[str, str], str] = {}
    for r in reg.gate_results(passed=True):
        if reg.status(r["name"], r["version"]) in ACTIVE:
            ids = json.loads(reg.job(int(r["job_id"]))["state_json"])["run_ids"]
            runs[r["name"], r["version"]] = ids[json.loads(r["summary_json"])["chosen"]]
    for nv, st in versions(reg).items():
        if st in ("waiting", "running"):
            runs[nv] = _of(reg.forward_events(*nv), CHECKED)["run_id"]
    out, demo = {}, host_trades(g)
    magics = {nv: magic for magic, nv in reg.slots().items()}
    tested = {r["run_id"]: r for r in reg.runs()}
    for nv, run_id in runs.items():
        p = paths(root).runs / run_id / f"{run_id}.csv"
        if not p.exists():
            raise GoldRefused(f"the trades of {nv[0]} v{nv[1]} are not there ({p}): what the new module shares with it "
                              "cannot be measured")
        t = read_trades(p)
        r = tested.get(run_id)
        spans = [(pd.Timestamp(r["from_date"]), pd.Timestamp(r["to_date"]))] if r is not None else \
            [(t["open_time"].min().normalize(), t["open_time"].max().normalize() + pd.Timedelta(days=1))] if len(t) else []
        since = [_server(float(e["ts"]), g) for e in reg.forward_events(*nv) if e["event"] in ("entered", ENTERED)]
        if since:
            on = max([since[0], *(end for _, end in spans)])
            spans.append((on, _server(time.time(), g)))
            if len(demo) and nv in magics:
                t = pd.concat([t, demo[(demo["magic"].astype("int64") == magics[nv]) & (demo["open_time"] >= on)]])
        out[nv] = t, spans
    return out


def overlaps(mine: pd.DataFrame, others: dict[tuple[str, str], tuple[pd.DataFrame, Spans]]) -> tuple[list[dict], list[str]]:
    """([{name, version, share}] of the trades made together with each of the others (forward.same_trades), the largest
    share first; the others that cover the days of fewer than SAME_TRADES_MIN_N of the module's trades: unknown)."""
    from .forward import SAME_TRADES_MIN_N, same_trades

    out, unknown = [], []
    if not len(mine):
        return out, unknown
    a, b = mine["open_time"].min().normalize(), mine["open_time"].max().normalize() + pd.Timedelta(days=1)
    for (name, version), (t, spans) in others.items():
        covered = np.zeros(len(mine), bool)
        for start, end in spans:
            covered |= ((mine["open_time"] >= start) & (mine["open_time"] < end)).to_numpy()
        if covered.sum() < SAME_TRADES_MIN_N:
            unknown.append(f"{name} v{version}")
            continue
        theirs = t[(t["open_time"] >= a) & (t["open_time"] < b)] if len(t) else t
        share = same_trades(pd.concat([mine[covered].assign(magic=1), theirs.assign(magic=2)]), 1, 2)
        out.append({"name": name, "version": version, "share": share})
    return sorted(out, key=lambda x: -x["share"]), unknown


def checks(res: RunResult, shared: list[dict], g: dict) -> list[tuple[str, bool, str]]:
    """(what, passed, the figures) of a finished tester run."""
    sh, t = g["short"], res.trades
    net = float(t["net"].sum()) if len(t) else 0.0
    more = net - (float(t["spread_cost"].fillna(0.0).sum()) if len(t) else 0.0)
    (r, r_more), n = _net_r(t), len(t)
    top = shared[0] if shared else {"share": 0.0, "name": "-"}
    need = float(g["gate"]["min_tick_quality"])
    bad_reads = res.summary.get("violations", "0") or "0"
    return [
        ("trades", n >= int(sh["min_trades"]), f"{n} (at least {sh['min_trades']})"),
        ("above 0", net > 0 and r > 0, f"{net:+,.0f} JPY, {r:+.1f} R"),
        ("above 0 with one more spread a trade", more > 0 and r_more > 0, f"{more:+,.0f} JPY, {r_more:+.1f} R"),
        ("trades of its own", top["share"] <= float(sh["max_overlap"]),
         f"at most {top['share']:.0%} shared ({top['name']}; limit {float(sh['max_overlap']):.0%})"),
        ("real ticks", (res.quality or 0.0) >= need, f"{res.quality or 0.0:.0%} of the days (at least {need:.0%})"),
        ("reads closed bars only", bad_reads == "0", f"{bad_reads} reads of an unclosed bar")]


def _no_run(root: Path | None) -> None:
    if research_session():
        raise GoldRefused("the short lane is not for research runs: they do not see the newest 90 days")
    if research_lock_held(root):
        raise GoldRefused("a gold research run is going on and its end would remove the record: try again after it")


def add(path: str | Path, cfg: dict, g: dict, root: Path | None = None, tester: Tester | None = None) -> str:
    """The one check of a version of the short lane; when it passes, the worker builds it into the forward host."""
    _no_run(root)
    m, sh = load_module(path, root), g["short"]
    if not m.short:
        raise GoldRefused(f"{m.name} is no module of the short lane (strategies/gold_short/, SHORT: yes)")
    if m.ends_on is not None and m.ends_on <= today():
        raise GoldRefused(f"{m.name} ends on {m.ends_on}: that day has come already")
    with GoldRegistry(root=root) as reg:
        have = versions(reg)
        if have.get((m.name, m.version)):
            raise GoldRefused(f"{m.name} v{m.version} had its check already (one per file version)")
        busy = [nv for nv, st in have.items() if st in ("waiting", "running")]
        if any(name == m.name for name, _ in busy):
            raise GoldRefused(f"another version of {m.name} is on the demo: end it first (`fx gold short end`)")
        if judged(reg) or pool_day(reg, g) is not None and today() >= pool_day(reg, g):
            raise GoldRefused(f"the {sh['pool_weeks']} weeks of the short lane are over: the human decides "
                              "how it goes on")
        if len(busy) >= int(sh["slots"]):
            raise GoldRefused(f"all {sh['slots']} slots are taken: " + ", ".join(name for name, _ in busy))
        if why := reg.tainted(m.name, m.version):
            raise GoldRefused(f"{m.name} v{m.version} is tainted: {why}")
        others = _others(reg, g, root)
        end = today()
        spec = RunSpec("short", m, m.defaults(), end - timedelta(weeks=int(sh["test_weeks"])), end,
                       symbol=str(g["symbol"]))
        try:
            res = (tester or Tester(cfg, g, root)).run(spec, lock_wait_s=20 * 60)
        except (TesterBusy, TesterUnavailable) as e:
            raise GoldRefused(f"the tester cannot run now: {e}") from None
        if res.status == "compile_error":
            raise LintError(res.message.splitlines())
        reg.record_run(res.record())                    # or the journal scan would taint the version
        if res.status != "done" or res.mismatch:
            raise GoldRefused(f"no result, the check is not used up: {res.status} {res.mismatch or res.message}")
        shared, unknown = overlaps(res.trades, others)
        if unknown and len(res.trades) >= int(sh["min_trades"]):        # with fewer trades it fails without this
            raise GoldRefused(f"no result, the check is not used up: too few days in common with {', '.join(unknown)}: what "
                              "the new module shares with it cannot be measured")
        found = checks(res, shared, g)
        passed = all(ok for _, ok, _ in found)
        _no_run(root)                                   # one may have begun meanwhile
        pin_module(m, root)
        reg.forward_event(m.name, m.version, CHECKED, {
            "passed": passed, "checks": found, "run_id": spec.run_id, "shared": shared[:3], "why_now": m.why_now,
            "ends_when": m.ends_when, "ends_on": m.ends_on and m.ends_on.isoformat()})
        n = len(versions(reg))
    lines = [f"{m.name} v{m.version}, {spec.from_date} .. {spec.to_date}: " + (
        "PASSED, the worker builds it into the forward demo (every 15 min; the EA loads it once the demo is flat)"
        if passed else "NOT PASSED, this version stays out"), *(f"- {'ok ' if ok else 'NO '} {what}: {text}"
                                                                 for what, ok, text in found), "",
        "add to wiki/fx_gold/hidden_use.md today:",
        f"| {date.today()} | 最新の 90 日 | 短期枠の案 `{m.name}` を作り、直近 {sh['test_weeks']} 週でテストした（検査した版は"
        f"これで {n} 本） | 1 回 |"]
    return "\n".join(lines)


def end(spec: str, why: str, root: Path | None = None) -> str:
    """A human's or a session's word that a module is over (its ENDS_WHEN has happened). spec: <name>[@<version>]."""
    _no_run(root)
    if len(why.strip()) < 5:
        raise GoldRefused("say why it ends (--why, in Japanese: the human reads it)")
    name, _, version = spec.partition("@")
    with GoldRegistry(root=root) as reg:
        hit = [nv for nv, st in versions(reg).items() if nv[0] == name and version in ("", nv[1])
               and st in ("waiting", "running")]
        if len(hit) != 1:
            raise GoldRefused(f"{spec}: no version of it is on the demo or waits for it")
        reg.forward_event(*hit[0], ENDED, {"why": why.strip()})
    return f"{hit[0][0]} v{hit[0][1]} is over: the next worker run builds the forward host without it"


# ------------------------------------------------------------------ in the forward host (forward.update_host)
def host_entries(reg: GoldRegistry, root: Path | None = None) -> tuple[list[dict], list[dict]]:
    """(the entries of the forward host, those of them that enter now), like forward.plan_host."""
    entries, new = [], []
    for nv, st in versions(reg).items():
        if st in ("waiting", "running"):
            m = load_pinned(*nv, root)
            e = {"name": m.name, "version": m.version, "module": m, "params": m.defaults(), "magic": reg.slot(*nv)}
            entries.append(e)
            new += [e] if st == "waiting" else []
    return entries, new


def entered(reg: GoldRegistry, new: list[dict], build_id: str) -> None:
    """The build that holds them compiled."""
    for e in new:
        reg.forward_event(e["name"], e["version"], ENTERED, {"magic": e["magic"], "build": build_id})


# ------------------------------------------------------------------ on the demo
def _day(ts: float, g: dict) -> date:
    from .forward import server_date

    return server_date(ts, g["server_time"])


def rows(reg: GoldRegistry, demo: pd.DataFrame, today_srv: date, g: dict) -> list[dict]:
    """Every version that passed its check: its state, words, days and result. demo: the forward demo's trades that
    count (excluded.py) and have an R (live.known_risk)."""
    sh, magic = g["short"], {nv: k for k, nv in reg.slots().items()}
    out = []
    for nv, st in versions(reg).items():
        if st == "refused":
            continue
        evs = reg.forward_events(*nv)
        c, e, x = _of(evs, CHECKED), _of(evs, ENTERED), _of(evs, ENDED)
        t = demo[:0]
        if e is not None and len(demo):
            t = demo[(demo["magic"].astype("int64") == magic[nv]) & (demo["close_time"] >= _server(e["ts"], g))]
        row = {"name": nv[0], "version": nv[1], "state": st, "magic": magic.get(nv), "trades": t, "closes": len(t),
               "r": float(t["r"].sum()) if len(t) else 0.0, "why_now": c["why_now"], "ends_when": c["ends_when"],
               "ends_on": c["ends_on"], "entered": None, "look": None, "next": None, "last": None,
               "why": x and x["why"], "ended": x and _day(x["ts"], g).isoformat()}
        if e is not None:
            first = _day(e["ts"], g)
            look, after = look_days(first, today_srv, int(sh["look_every_days"]))
            last = first + timedelta(days=int(sh["max_days"]))
            if c["ends_on"]:
                last = min(last, date.fromisoformat(c["ends_on"]))
            row.update(entered=first.isoformat(), look=look, next=min(after, last).isoformat(), last=last.isoformat(),
                       looked={json.loads(v["detail_json"])["look"] for v in evs if v["event"] == LOOKED})
        out.append(row)
    return out


def verdict(row: dict, demo_read: bool, today_srv: date) -> tuple[str | None, dict]:
    """(what to record about a running version now or None, its detail). A look counts the closes before its day, so it
    does not matter when it is made up for."""
    t, look = row["trades"], row["look"]
    d = {"closes": row["closes"], "r": row["r"]}
    if look is not None and look.isoformat() not in row["looked"] and demo_read:
        t = t[t["close_time"] < pd.Timestamp(look)] if len(t) else t
        d = {"closes": len(t), "r": float(t["r"].sum()) if len(t) else 0.0, "look": look.isoformat()}
        if d["r"] < 0:
            return ENDED, {**d, "why": f"点検で、入ってからの合計が {d['r']:+.1f}R（決済 {d['closes']} 回）でした"}
    if today_srv >= date.fromisoformat(row["last"]):
        why = "先に決めた終わりの日になりました" if row["last"] == row["ends_on"] else "いちばん長い期間が過ぎました"
        return ENDED, {**d, "why": f"{why}（合計 {row['r']:+.1f}R、決済 {row['closes']} 回）"}
    return (LOOKED, {**d, "next": row["next"]}) if "look" in d else (None, {})


def pool_day(reg: GoldRegistry, g: dict) -> date | None:
    """The server day on which all of them are judged; None: none has entered yet."""
    first = min((float(e["ts"]) for e in reg.forward_events() if e["event"] == ENTERED), default=None)
    return None if first is None else _day(first, g) + timedelta(weeks=int(g["short"]["pool_weeks"]))


def clustered_t(t: pd.DataFrame) -> tuple[float, float | None]:
    """(mean R a trade, its t with the trades of one day taken as one draw: they win and lose together)."""
    r = t["r"].to_numpy(dtype=float)
    if not len(r):
        return 0.0, None
    by_day = pd.Series(r - r.mean()).groupby(t["close_time"].dt.normalize().to_numpy()).sum().to_numpy()
    k = len(by_day)
    se = float(np.sqrt((by_day ** 2).sum() * k / (k - 1))) / len(r) if k > 1 else 0.0
    return float(r.mean()), float(r.mean()) / se if se > 0 else None


def judge_pool(all_rows: list[dict], day: date, g: dict) -> dict:
    """The one judgement of all the trades closed before that day."""
    t = pd.concat([x["trades"] for x in all_rows if len(x["trades"])] or [pd.DataFrame({"r": [], "close_time": []})])
    t = t[pd.to_datetime(t["close_time"]) < pd.Timestamp(day)]
    mean, tt = clustered_t(t)
    return {"day": day.isoformat(), "versions": sum(x["entered"] is not None for x in all_rows), "closes": len(t),
            "mean_r": mean, "t": tt, "passed": tt is not None and mean > 0 and tt >= float(g["short"]["pool_min_t"])}


def _read(reg: GoldRegistry, g: dict) -> pd.DataFrame:
    from .forward import host_trades
    from .live import known_risk

    return known_risk(without(host_trades(g), excluded_positions(reg)))


def step(g: dict, root: Path | None = None, now_s: float | None = None) -> list[str]:
    """Worker step before the forward host is built: the looks, the ends and the judgement of all."""
    out, today_srv = [], _day(time.time() if now_s is None else now_s, g)
    with GoldRegistry(root=root) as reg:
        day = pool_day(reg, g)
        if day is None:
            return []
        if research_lock_held(root):
            return ["a gold research run is going on: the short lane waits"]
        demo = _read(reg, g)
        found = rows(reg, demo, today_srv, g)
        for row in found:
            if row["state"] != "running":
                continue
            event, d = verdict(row, len(demo) > 0, today_srv)
            if event:
                reg.forward_event(row["name"], row["version"], event, d)
                out.append(f"{row['name']} v{row['version']}: {event} {d.get('why') or ''}".rstrip())
        if today_srv >= day and judged(reg) is None and len(demo):
            p = judge_pool(found, day, g)
            reg.forward_event(*POOL, JUDGED, p)
            out.append(f"the short lane is judged: {'passed' if p['passed'] else 'not passed'}")
    return out


def overview(g: dict, root: Path | None = None, now_s: float | None = None) -> dict:
    """What the app and `fx gold short status` show: the versions (newest first), the slots and the judgement. The
    result of all together is no part of it before its day: a look in between would be one more chance to like it."""
    today_srv = _day(time.time() if now_s is None else now_s, g)
    with GoldRegistry(root=root) as reg:
        found = rows(reg, _read(reg, g), today_srv, g)
        day, p = pool_day(reg, g), judged(reg)
    items = [{**{k: v for k, v in x.items() if k not in ("trades", "look", "looked")}, "state_ja": STATE_JA[x["state"]],
              "days": len(weekdays(date.fromisoformat(x["entered"]), today_srv)) if x["entered"] else 0}
             for x in reversed(found)]
    taken = sum(x["state"] in ("waiting", "running") for x in items)
    return {"items": items, "slots": [taken, int(g["short"]["slots"])],
            "closes": sum(x["closes"] for x in items), "judge_on": day and day.isoformat(), "judged": p}


def pool_ja(p: dict) -> str:
    """The judgement of all of them, in words."""
    t = "計算できません" if p["t"] is None else f"{p['t']:.1f}"
    return (f"{p['versions']} 本・決済 {p['closes']} 回、1 回の平均 {p['mean_r']:+.3f}R、確かさ t {t} → "
            + ("**合格**" if p["passed"] else "**合格ではありません**"))


def status_text(g: dict, root: Path | None = None) -> str:
    o = overview(g, root)
    lines = [f"# 短期枠 {o['slots'][0]} / {o['slots'][1]} 本（デモだけ。本番には出ない）", ""]
    for x in o["items"]:
        lines += [f"- {x['name']} v{x['version']}: {x['state_ja']}" + (
            f"、{x['entered']} から、{x['r']:+.1f}R、決済 {x['closes']} 回" if x["entered"] else "") + (
            f"、次の点検 {x['next']}、遅くとも {x['last']} まで" if x["state"] == "running" else "")
            + (f"、{x['why']}" if x["why"] else ""),
            f"  今だけの理由: {x['why_now']}", f"  終わる条件: {x['ends_when']}"]
    if o["judged"]:
        lines += ["", f"まとめての判定（{o['judged']['day']}）: {pool_ja(o['judged'])}"]
    elif o["judge_on"]:
        lines += ["", f"まとめての判定は {o['judge_on']}（ここまで決済 {o['closes']} 回。それまで合計の成績は出さない）"]
    return "\n".join(lines) + "\n"
