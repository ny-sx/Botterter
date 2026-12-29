"""botterter command line.

  botterter collect            run all collectors (long-running; Ctrl+C to stop)
  botterter status             show collector health from data/_status.json
  botterter gaps [--hours 24]  report missing 1m bars per exchange/symbol
  botterter compact [--today]  merge part files of finished days
  botterter sql "<query>"      run DuckDB SQL over views: candles, market_ctx, trades, l2
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from .config import load_settings
from .logging_setup import setup_logging

# Resident processes (2026-12-20, operating-PC memory work): numpy's OpenBLAS reserves ~27 MB of commit per CPU thread
# in every process that imports numpy (807 -> 67 MB with pandas, pyarrow and duckdb on a 28-thread PC), and DuckDB keeps
# buffers per thread. These commands run all day (scan every 15 minutes), so they get one BLAS thread and four DuckDB
# threads (data/query.duck). Set before numpy is imported (importing this module imports none of numpy, pandas,
# duckdb); children inherit them (child.py). setdefault: a value set for the service by hand wins. Results do not
# change: lightgbm keeps its own threads, and BLAS / DuckDB thread counts only move float sums in the last digit, as the
# PC's core count already does.
RESIDENT = {"collect", "signals", "ops", "scan"}
FX_RESIDENT = {"bridge", "collect", "engine"}
RESIDENT_ENV = {"OPENBLAS_NUM_THREADS": "1", "BOTTERTER_DUCKDB_THREADS": "4"}


def is_resident(args) -> bool:
    return args.cmd in RESIDENT or (args.cmd == "fx" and getattr(args, "action", None) in FX_RESIDENT)


def _resident_env(args) -> None:
    if is_resident(args):
        for k, v in RESIDENT_ENV.items():
            os.environ.setdefault(k, v)


def _log_name(args) -> str:
    parts = [args.cmd, getattr(args, "action", None), getattr(args, "arg", None)]
    if getattr(args, "lane", "main") == "lab":
        parts.append("lab")
    return "_".join(str(x) for x in parts if x)


def _windowless_stdio(args) -> None:
    """Started without a console (`botterterw.exe`, pythonw: the FX tasks since 2026-12-20) there is no stdout /
    stderr; an uncaught exception would leave no trace. Both then go to logs/<command>.err.log (appended)."""
    if sys.stderr is not None and sys.stdout is not None:
        return
    try:
        d = load_settings().log_dir
        d.mkdir(parents=True, exist_ok=True)
        f = open(d / f"{_log_name(args)}.err.log", "a", encoding="utf-8", errors="replace", buffering=1)
    except OSError:
        return
    if sys.stderr is None:
        sys.stderr = f
    if sys.stdout is None:
        sys.stdout = f
    from . import logging_setup

    logging_setup.CONSOLE = False      # the log file already has every log line


def runs_hidden(args) -> bool:
    """Scheduled commands that start console programs (git, powershell, claude): child.run_hidden."""
    action = getattr(args, "action", None)
    return (args.cmd in ("agent", "aitrader") and action == "run") or (args.cmd == "fx" and action == "gold")


def _run_hidden(args, argv: list[str]) -> int:
    """Started without a console (botterterw.exe): the command runs in a hidden console (2026-12-24, no windows on
    the desktop). Output: logs/<command>.console.log; after a failure its end also goes to logs/<command>.err.log."""
    from .child import _tail, run_hidden

    out = load_settings().log_dir / f"{_log_name(args)}.console.log"
    rc = run_hidden(argv, out)
    if rc:
        print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} exit code {rc}:\n{_tail(out)}", file=sys.stderr)
    return rc


def _event_loop_policy() -> None:
    # aiohttp/ccxt are most reliable on the selector loop on Windows (deprecated & unnecessary on 3.14+)
    if sys.platform == "win32" and sys.version_info < (3, 14):
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def cmd_collect(args) -> None:
    from .collectors.runner import CollectorApp

    s = load_settings()
    setup_logging(s.log_dir, "collector")
    _event_loop_policy()
    try:
        asyncio.run(CollectorApp(s).run())
    except KeyboardInterrupt:
        pass


def cmd_backfill(args) -> None:
    """One-shot history load (1h candles + funding). Safe to run while the collector service runs:
    it uses a smaller Hyperliquid weight budget so both stay under the per-IP limit."""
    from .collectors.runner import CollectorApp

    s = load_settings()
    setup_logging(s.log_dir, "backfill")
    _event_loop_policy()
    app = CollectorApp(s, hl_weight_per_minute=args.hl_weight, status_file="_status_backfill.json")
    try:
        asyncio.run(app.backfill())
    except KeyboardInterrupt:
        pass


def cmd_backfill_long(args) -> None:
    """One-shot: years of 1h candles + funding from a reference venue, for the gate's long-history check."""
    from .collectors.runner import CollectorApp

    s = load_settings()
    setup_logging(s.log_dir, "backfill_long")
    _event_loop_policy()
    app = CollectorApp(s, hl_weight_per_minute=200, status_file="_status_backfill.json")
    totals = asyncio.run(app.backfill_long(args.exchange, args.days, concurrency=args.concurrency))
    print(f"backfill-long {args.exchange} {args.days}d: {totals}")


def cmd_bulk(args) -> None:
    """Binance USD-M bulk history (data.binance.vision) for coins we trade on HL. Idempotent and resumable."""
    import sys

    from .data.bulk import Manifest, extra_coins, sync, sync_extra

    s = load_settings()
    setup_logging(s.log_dir, "bulk")
    if args.status:
        print(Manifest().summary().to_string(index=False))
        return
    cfg = s.get("bulk", {}) or {}
    datasets = args.datasets.split(",") if args.datasets else list(cfg.get("datasets", ["bn_klines", "bn_metrics"]))
    days = {ds: int(args.days or (cfg.get("days", {}) or {}).get(ds, 1095)) for ds in datasets}
    _event_loop_policy()

    def progress(done, total, requests):
        if done % 50 == 0 or done == total:
            sys.stdout.write(f"\r  {done}/{total} coin-months, {requests} requests")
            sys.stdout.flush()

    t0 = time.time()
    if args.upbit:      # only Upbit KRW history (kimchi premium)
        print(f"upbit: {_sync_upbit(s.data_dir, verbose=True)} in {(time.time() - t0) / 60:.1f} min")
        return
    if args.extra:      # only the extended universe (every Binance USDT perpetual, klines only)
        stats = asyncio.run(sync_extra(s.data_dir, int(args.days or (cfg.get("days", {}) or {}).get("bn_klines", 1095)),
                                       args.concurrency or int(cfg.get("concurrency", 8)), progress))
        print(f"\nbulk extended universe: {stats} in {(time.time() - t0) / 60:.1f} min")
        return
    stats = asyncio.run(sync(s.data_dir, datasets, days, args.coins.split(",") if args.coins else None,
                             args.concurrency or int(cfg.get("concurrency", 8)), progress))
    print(f"\nbulk {datasets} {days}: {stats} in {(time.time() - t0) / 60:.1f} min")
    try:
        from .data.listings import refresh

        syms = {**{c: m["symbol"] for c, m in extra_coins(s.data_dir).items()}, **Manifest().symbols()}
        print(f"listings: {refresh(s.data_dir, syms)} coins -> data/listings.parquet")
    except Exception as e:      # the listing calendar is optional; never fail the bulk update for it
        print(f"listings: not refreshed ({type(e).__name__}: {e})")
    try:
        print(f"announcements: {_refresh_announcements(s.data_dir)} notices -> data/announcements.parquet")
    except Exception as e:      # optional too
        print(f"announcements: not refreshed ({type(e).__name__}: {e})")
    if not args.coins and not args.datasets:   # daily full update: extended universe, then the factor sweep
        if extra_coins(s.data_dir):            # only once the extended universe was downloaded (bulk --extra)
            try:
                st = asyncio.run(sync_extra(s.data_dir, int((cfg.get("days", {}) or {}).get("bn_klines", 1095)),
                                            int(cfg.get("concurrency", 8))))
                print(f"bulk extended universe: {st}")
            except Exception as e:
                print(f"bulk extended universe: not updated ({type(e).__name__}: {e})")
        try:                                   # before the factor sweep, which uses the kimchi premium
            print(f"upbit: {_sync_upbit(s.data_dir)}")
        except Exception as e:
            print(f"upbit: not updated ({type(e).__name__}: {e})")
        builders = s.get("builder_fills.builders", {}) or {}
        # survey #4: only once a human configured builder addresses; daily sync off since 2026-12-20 (human
        # decision: no live user of the data), `botterter builder-fills` still syncs by hand
        if builders and s.get("builder_fills.sync", True):
            try:
                from .data.builder_fills import sync as sync_builders

                print(f"builder fills: {sync_builders(s.data_dir, builders, int(s.get('builder_fills.days', 30)))}")
            except Exception as e:
                print(f"builder fills: not updated ({type(e).__name__}: {e})")
        try:
            from .discovery.factors import run as run_factors

            out = run_factors()
            print(f"factors: {out['cells']} cells, {sum(r['candidate'] for r in out['rows'])} candidates "
                  f"-> reports/factors.md")
        except Exception as e:
            print(f"factors: not refreshed ({type(e).__name__}: {e})")
        try:                                   # forward watch of the sweep's tests on HL data (2026-12-17)
            from .discovery.factor_watch import run as run_factor_watch

            fw = run_factor_watch()
            print(f"factor watch: {fw} -> reports/factor_leads.md")
        except Exception as e:
            print(f"factor watch: not updated ({type(e).__name__}: {e})")
        try:
            from .discovery.new_listings import run as run_new_listings

            nl = run_new_listings()
            print(f"new listings: {nl['symbol'].nunique() if len(nl) else 0} -> reports/new_listings.md")
        except Exception as e:
            print(f"new listings: not refreshed ({type(e).__name__}: {e})")


def _sync_upbit(data_dir: Path, verbose: bool = False) -> dict:
    """Upbit KRW 1h history of the HL coins + USD/KRW (data/upbit.py). Incremental after the first run."""
    import sys

    from .data.bulk import Manifest
    from .data.upbit import sync as upbit_sync

    def progress(done, total):
        if verbose:
            sys.stdout.write(f"\r  upbit {done}/{total} coins")
            sys.stdout.flush()

    return upbit_sync(data_dir, Manifest().symbols(), progress)


def _refresh_announcements(data_dir: Path, full: bool = False) -> int:
    from .data.announcements import refresh_known

    return refresh_known(data_dir, full=full)


def cmd_announcements(args) -> None:
    """Binance / Upbit listing, delisting and warning notices -> data/announcements.parquet."""
    import pandas as pd

    from .data.announcements import load

    s = load_settings()
    setup_logging(s.log_dir, "announcements")
    n = _refresh_announcements(s.data_dir, full=args.full)
    df = load(s.data_dir)
    print(f"announcements: {n} notices, {int(df['symbol'].notna().sum())} rows on known coins")
    g = df.groupby(["source", "kind"]).agg(notices=("id", "nunique"), on_known_coins=("symbol", "count"),
                                           first=("ts", "min"))
    g["first"] = pd.to_datetime(g["first"], unit="ms").dt.date
    print(g.to_string())


def _pending_hypotheses(root: Path) -> list[Path]:
    """Hypothesis files whose current version has never been explored (or refused)."""
    from .discovery.screen import HypothesisLedger, load_hypothesis

    led = HypothesisLedger()
    done = set(led.db.execute("select name, version from screens where mode in ('explore', 'refused')").fetchall())
    out = []
    for f in sorted((root / "hypotheses").glob("*.py")):
        if f.name.startswith("_"):
            continue
        try:
            h = load_hypothesis(f, root)
        except Exception as e:
            print(f"  {f.name}: cannot load ({e})")
            continue
        if (h.name, h.version) not in done:
            out.append(f)
    return out


def cmd_screen(args) -> None:
    """Event study of a hypothesis file on Binance bulk history: explore (logged) or confirm (once, hidden year)."""
    from .discovery.screen import HypothesisLedger, run_screen

    s = load_settings()
    setup_logging(s.log_dir, "screen")
    if args.status:
        led = HypothesisLedger()
        from .discovery.screen import confirm_fixed_e, pilot_confirm_e

        fx = confirm_fixed_e()
        i, thr = led.next_threshold(float(s.get("discovery.screen_alpha", 0.10)), fx)
        print(f"explorations: {led.explore_count()}; next confirmation #{i} needs e >= {thr:.3g} "
              + ("(fixed bar, independent of other attempts)" if fx else f"(pilot lane: e >= {pilot_confirm_e():.3g})"))
        for h in led.overview():
            b = h["best"]
            best = (f"best {b['side']} @ {b['horizon']}m: net {b['mean_net']:+.1f} bps, t_day {b['t_day']:+.2f}, "
                    f"years+ {b['years_pos']}" if b else "no events")
            conf = "; ".join(f"#{c['seq']} {c['side']}@{c['horizon']}m e={c['e']:.3g}/{c['threshold']:.3g} "
                             f"{ {'strict': 'PASSED', 'pilot': 'PASSED(pilot lane)', 'fixed': 'PASSED(fixed bar)'}.get(c.get('tier'), 'failed') }"
                             for c in h["confirmations"]) or "-"
            print(f"  {h['name']} [{h['family']}] x{h['explorations']}: {best} | confirm: {conf}")
        return
    if args.queue or args.confirm_next:
        from .config import PROJECT_ROOT
        from .discovery.queue import write_queue

        items, out = write_queue(PROJECT_ROOT)
        ok = [i for i in items if i.eligible]
        print(f"confirmation queue: {len(ok)} eligible of {len(items)} | {out}")
        for k, i in enumerate(items[:args.top], 1):
            hs = f"{i.horizon}m {i.side}{' (post hoc)' if i.post_hoc and i.horizon else ''}" if i.horizon else "-"
            print(f"  {k}. {i.name} [{i.status}] {hs} e={i.e:.3g} t={'' if i.t == float('-inf') else f'{i.t:+.2f}'}"
                  f"{'' if i.eligible else ' | ' + '; '.join(i.reasons)[:160]}")
        if args.confirm_next:
            if not ok:
                print("nothing eligible: no confirmation spent")
                return
            args.file, args.confirm = str(PROJECT_ROOT / "hypotheses" / f"{ok[0].name}.py"), True
            print(f"confirming the top eligible entry: {ok[0].name}")
        else:
            return
    if args.pending:
        from .config import PROJECT_ROOT

        todo = _pending_hypotheses(PROJECT_ROOT)
        # review round 2: one extended-universe file ran past the agent's 20-minute tool timeout and the whole
        # batch was lost. Extended-universe files go last, each runs in its own process with the remaining time
        # budget, and files not started within the budget are listed to run individually.
        def _extended(f: Path) -> bool:
            return bool(re.search(r'^UNIVERSE\s*=\s*["\']all["\']', f.read_text(encoding="utf-8"), re.M))
        todo.sort(key=_extended)
        budget = float(args.budget_min) * 60
        t0 = time.monotonic()
        print(f"pending hypotheses: {len(todo)} (time budget {args.budget_min:g} min)")
        for k, f in enumerate(todo):
            left = budget - (time.monotonic() - t0)
            if left < 30:
                rest = ", ".join(x.stem for x in todo[k:])
                print(f"  time budget used up; not started (run each with `botterter screen <file>`): {rest}")
                break
            if _extended(f):
                try:
                    p = subprocess.run([sys.executable, "-m", "botterter.cli", "screen", str(f)], timeout=left,
                                       capture_output=True, text=True, encoding="utf-8", errors="replace")
                    tail = [ln for ln in (p.stdout or "").splitlines() if ln.strip()][-3:]
                    print(f"  {f.stem} (extended universe): " + (" | ".join(tail) or f"exit {p.returncode}"))
                except subprocess.TimeoutExpired:
                    print(f"  {f.stem} (extended universe): TIMEOUT after {left / 60:.0f} min, not logged; "
                          f"run it alone with `botterter screen {f.relative_to(PROJECT_ROOT)}`")
                continue
            try:
                r = run_screen(f)
            except Exception as e:
                print(f"  {f.stem}: ERROR {type(e).__name__}: {e}")
                continue
            if r.violations:
                print(f"  {f.stem}: REFUSED (look-ahead): {'; '.join(r.violations)[:200]}")
                continue
            tb = r.table
            if tb.empty or tb["t_day"].notna().sum() == 0:
                print(f"  {f.stem}: no events")
                continue
            b = tb.loc[tb["t_day"].fillna(-99).idxmax()]
            print(f"  {f.stem}: {r.n_events} events; best {b['side']} @ {int(b['horizon'])}m net "
                  f"{b['mean_net']:+.1f} bps, t_day {b['t_day']:+.2f}, years+ {b['years_pos']} | {r.report}")
        return
    if not args.file:
        raise SystemExit("usage: botterter screen hypotheses/<name>.py [--confirm] | --pending | --status | --queue "
                         "| --confirm-next")

    def progress(done, total):
        sys.stdout.write(f"\r  {done}/{total} coins")
        sys.stdout.flush()

    res = run_screen(Path(args.file), confirm=args.confirm, coins=args.coins.split(",") if args.coins else None,
                     progress=progress)
    print()
    if res.violations:
        raise SystemExit("REFUSED (look-ahead): " + "; ".join(res.violations))
    import pandas as pd

    if not res.hidden:
        with pd.option_context("display.width", 200, "display.max_columns", 20):
            tb = res.table.drop(columns=["by_year"], errors="ignore")
            print(tb.round(3).to_string(index=False) if not tb.empty else "no events")
    if res.confirm:
        c = res.confirm
        from .discovery.screen import VERDICT

        verdict = VERDICT.get(c.get("tier"), "FAILED")
        print(f"CONFIRMATION #{c['seq']} {verdict}: e={c['e_value']:.3g} (needs {c['threshold']:.3g}), "
              f"net {c['mean_net_bps']:+.1f} bps")
    print(f"report: {res.report}")


def cmd_factors(args) -> None:
    """Textbook cross-sectional factors on the explore window, no LLM: writes reports/factors.md."""
    from .discovery.factors import run

    s = load_settings()
    setup_logging(s.log_dir, "factors")
    out = run(progress=lambda d, t: (sys.stdout.write(f"\r  panel {d}/{t} coins"), sys.stdout.flush()))
    cands = [r for r in out["rows"] if r["candidate"]]
    print(f"\nfactors: {out['cells']} cells in {out['seconds']} s, candidates: {len(cands)} -> reports/factors.md")
    for r in cands:
        where = r.get("condition") or r.get("asset") or ""
        print(f"  [{r.get('kind', 'single')}] {r['factor']} {where} {r['side']} @ {r['horizon'] // 1440}d: net "
              f"{r['mean_net']:+.1f} bps, Sharpe {r['sharpe']:+.2f}, t {r['t_day']:+.2f}, q {r.get('q', float('nan')):.3f}, "
              f"years {r['years_pos']}")


def cmd_factor_watch(args) -> None:
    """Forward watch of the factor sweep's tests on HL data (also run by the daily bulk update)."""
    from .discovery.factor_watch import run

    s = load_settings()
    setup_logging(s.log_dir, "factor_watch")
    print(f"factor watch: {run(s)} -> reports/factor_leads.md")


def cmd_tca(args) -> None:
    """Measured paper / live fills vs the cost model (ops/tca.py): writes reports/tca.md (HL) and reports/eq_tca.md
    (equity, since 2026-12-17)."""
    from .ops.tca import run, run_eq

    print(run()[1])
    print(run_eq()[1])


def cmd_builder_fills(args) -> None:
    """HL builder-code fills (data/builder_fills.py): --probe <address> checks the format; otherwise downloads the
    last --days days of every builder in builder_fills.builders (config/settings.yaml)."""
    from .config import PROJECT_ROOT
    from .data import builder_fills as bf

    s = load_settings()
    if args.probe:
        print(bf.probe(args.probe, PROJECT_ROOT / "state" / "builder_fills_probe.md").read_text(encoding="utf-8"))
        return
    builders = s.get("builder_fills.builders", {}) or {}
    if not builders:
        print("no builders configured (builder_fills.builders in config/settings.yaml: {label: 0x-address})")
        return
    out = bf.sync(s.data_dir, builders, int(args.days or s.get("builder_fills.days", 30)))
    print(f"builder fills: {out}")


def cmd_ml(args) -> None:
    """Combination family (composites / ML combiners, wiki/methods/ml_discovery.md): check = explore-window
    diagnostics (purged CV, PBO, IC, importance) -> reports/ml/<name>.md; train = the frozen model for a strategy."""
    from .discovery import ml

    s = load_settings()
    setup_logging(s.log_dir, "ml")
    prog = lambda d, t: (sys.stdout.write(f"\r  panel {d}/{t} coins"), sys.stdout.flush())  # noqa: E731
    if args.action == "check":
        rep, out = ml.check(Path(args.file), progress=prog)
        print(f"\n-> {rep}")
        for p in out.get("pin_problems") or []:
            print(f"  PIN PROBLEM: {p}")
        for k, v in out["ic"].items():
            print(f"  {k}: IC {v['mean']:+.4f} (t {v['t']:+.2f}, {v['days']} days)")
        print(f"  PBO {out['pbo']['pbo']:.2f}")
    else:
        out = ml.train(Path(args.file), progress=prog)
        print(f"\nmodel -> {out['path']}\n  sha256 {out['sha256']}\n  pin it in the strategy: MODEL_SHA256 = "
              f"\"{out['sha256']}\", TRAINED_UNTIL_MS = {out['train_end_ms']}")


def cmd_funnel(args) -> None:
    """Discovery funnel per week (counts only): writes reports/funnel.md."""
    from .discovery.funnel import write_funnel

    p = write_funnel()
    print(p.read_text(encoding="utf-8"))


def cmd_hl_archive(args) -> None:
    """HL public S3 archives (requester pays). Needs secrets/aws.env: run from an elevated shell or as SYSTEM."""
    from .data.hl_archive import CredentialsUnavailable, probe

    try:
        p = probe()
    except CredentialsUnavailable as e:
        raise SystemExit(f"hl-archive: {e}")
    print(p.read_text(encoding="utf-8"))
    print(f"written: {p}")


def cmd_backtest(args) -> None:
    """Run the validation gate on a strategy file, write a report, update the registry."""
    import logging

    from .backtest.data import MarketData, gate_start_ms
    from .backtest.gate import dev_check, evaluate, load_gate_config
    from .data.query import connect
    from .backtest.metrics import fmt_metrics
    from .backtest.report import is_reference, write_report
    from .config import PROJECT_ROOT
    from .pipeline.registry import Registry
    from .strategy import load_strategy

    s = load_settings()
    setup_logging(s.log_dir, "backtest", level=logging.INFO if args.verbose else logging.WARNING)
    cls = load_strategy(args.path)
    end = int(time.time() * 1000)
    # the recorded run is the gate: it sees the holdout days that the research agent's data view hides
    # (respect_cutoff=False); a dry run stays inside that view. Inverted from 2026-12-07 to 2026-12-19: the agent's
    # recorded runs ended `holdout_days` before now, so their "holdout" was data the agent had already seen.
    respect = bool(args.dry_run)
    # window: --days, else gate.yaml history_days (0 = every HL 1h bar; human decision 2026-12-19, design review B1)
    days = args.days if args.days is not None else float(load_gate_config().get("history_days") or 0)
    con = None if days else connect(respect_cutoff=respect)
    start = gate_start_ms(end, days, con)
    md = MarketData(cls.TIMEFRAME, start, end, con=con, respect_cutoff=respect)
    print(f"{cls.NAME}: {len(cls.grid())} param sets, {cls.TIMEFRAME} bars, {(end - start) / 86_400_000:.0f}d ...")
    if args.dry_run:
        # debugging view only: the development window (training data of every fold) + causality.
        # Out-of-sample results are never shown here, so iterating on a dry run cannot fit the OOS.
        d = dev_check(cls, md)
        print(f"DRY RUN - development window only {d['window'][0][:16]} -> {d['window'][1][:16]} "
              f"(out-of-sample results are hidden until the recorded run)")
        ok, msg = d["causality"]
        print(f"  [{'PASS' if ok else 'FAIL'}] causality (dev window): {msg}")
        for r in d["params"]:
            print(f"  {json.dumps(r['params'])}: trades={r['trades']} return={r['total_return']:+.2%} "
                  f"sharpe={r['sharpe']:.2f} avg_trade_bps={r['avg_trade_bps'] if r['avg_trade_bps'] is None else round(r['avg_trade_bps'], 2)} "
                  f"avg_gross={r['avg_gross']:.2f} active={r['active']:.0%}")
        print("No report written; registry untouched. The recorded run (without --dry-run) shows everything and counts as a trial.")
        return
    prior = Registry().prior_family_trials(cls.NAME, cls.FAMILY)
    rep = evaluate(cls, md, prior_trials=prior, mode="record")
    try:
        rel = str(Path(args.path).resolve().relative_to(PROJECT_ROOT))
    except ValueError:
        rel = str(Path(args.path).resolve())
    report = write_report(rep, rel)
    status = Registry().record_gate(rep, rel, str(report.relative_to(PROJECT_ROOT)))
    print(f"symbols={rep.n_symbols} period={rep.period[0][:16]} -> {rep.period[1][:16]}")
    for k, (ok, msg) in rep.checks.items():
        print(f"  [{'REF' if is_reference(msg) else 'PASS' if ok else 'FAIL'}] {k}: {msg}")
    print(f"OOS: {fmt_metrics(rep.oos)}")
    print(f"=> {'PASSED' if rep.passed else 'REJECTED'}; status: {status}; report: {report}")


def cmd_registry(args) -> None:
    from .pipeline.registry import Registry

    reg = Registry()
    rows = reg.list()
    if not rows:
        print("registry empty")
        return
    for r in rows:
        print(f"{r['name']:28} {r['status']:11} {r['family']:14} {r['params_json']}  ({r['last_report']})"
              + ("  NOT JUDGED: the re-validation ended in an error, run the gate again" if reg.not_judged(r["name"]) else ""))


def cmd_scan(args) -> None:
    """Run scanners once; store new candidates and rewrite state/candidates/latest.md."""
    import logging

    from .scanners.runner import scan_and_store

    s = load_settings()
    setup_logging(s.log_dir, "scan", level=logging.INFO if args.verbose else logging.WARNING)
    found, added, report = scan_and_store(args.only.split(",") if args.only else None, dry_run=args.dry_run)
    for name, r in report.items():
        if name.startswith("_"):
            continue
        info = f"found={r['found']}" if r["ok"] else f"ERROR {r['error']}"
        print(f"  {name:20} {r['seconds']:6.1f}s  {info}")
    if report.get("_announcements"):
        print(f"  announcements: {report['_announcements']}")
    if report.get("_ledger"):
        print(f"  ledger: {report['_ledger']}")
    shown = found if args.dry_run else added
    label = "found (dry run)" if args.dry_run else f"new (of {len(found)} found; rest in cooldown)"
    print(f"{len(shown)} {label}")
    for c in sorted(shown, key=lambda c: -abs(c.score))[: args.show]:
        print(f"  [{c.scanner}] {c.symbol}: {c.headline}")


def cmd_ledger(args) -> None:
    """Forward signal ledger (botterter.discovery.ledger): every scanner hit, outcomes measured forward."""
    import math

    from .data.query import research_cutoff_ms
    from .discovery.ledger import SignalLedger, refresh

    s = load_settings()
    setup_logging(s.log_dir, "ledger")
    led = SignalLedger()
    research = research_cutoff_ms() is not None
    if (args.seed or args.update) and research:
        raise SystemExit("research sessions must not write the ledger (BOTTERTER_RESEARCH_CUTOFF_MS is set)")
    if args.seed:
        print(f"seeded {led.seed_from_candidates()} events from the candidate inbox history")
    if args.update or args.seed:
        summary, res = refresh(led, s.data_dir)
        print(summary)
    else:
        res = led.evaluate()
    if research:
        # the unattended agent sees only FDR-controlled promotions (state/discovery/leads.md), never the rest
        print("research session: full ledger hidden; read state/discovery/leads.md")
        return

    def f(x, fmt):
        return "-" if x is None or (isinstance(x, float) and math.isnan(x)) else format(x, fmt)

    print(f"{'hypothesis':28} {'status':12} {'side':6} {'e':>9} {'e_loo':>8} {'ev':>5} {'bat':>4} {'pend':>5} "
          f"{'gross':>7} {'cost':>6} {'net':>7} {'med':>7} {'hit':>5} {'t':>6}")
    for h in sorted(res.hypotheses, key=lambda x: -x.e_value)[: args.limit]:
        print(f"{h.key:28} {h.status:12} {h.side:6} {f(h.e_value, '9.2f')} {f(h.e_loo, '8.2f')} {h.n_events:5d} "
              f"{h.n_batches:4d} {h.n_pending_events:5d} {f(h.mean_gross_bps, '+7.1f')} {f(h.mean_cost_bps, '6.1f')} "
              f"{f(h.mean_net_bps, '+7.1f')} {f(h.median_net_bps, '+7.1f')} {f(h.hit_rate, '5.0%')} {f(h.t_naive, '+6.2f')}")
    print(f"e-BH alpha {res.alpha:.0%} over {len(res.hypotheses)} hypotheses; promoted: "
          f"{', '.join(h.key for h in res.promoted) or 'none'}")


def cmd_candidates(args) -> None:
    from .scanners.store import CandidateStore

    st = CandidateStore()
    if args.set:
        cid, status = args.set
        st.set_status(int(cid), status, args.note or "")
        print(f"candidate {cid} -> {status}")
        return
    for r in st.list(None if args.status == "all" else args.status, args.limit):
        print(f"{r['id']:5} {r['status']:9} {r['scanner']:18} {r['symbol'][:20]:20} {r['score']:7.2f}  {r['headline']}")


def cmd_agent(args) -> None:
    from .agent.research import domain_cfg, run_research

    s = load_settings()
    RUNS_LOG = domain_cfg(args.domain)["runs_log"]
    if args.action == "history":
        if not RUNS_LOG.exists():
            print("no agent runs yet")
            return
        for line in RUNS_LOG.read_text(encoding="utf-8").splitlines()[-args.limit:]:
            r = json.loads(line)
            strat = ", ".join(f"{x['name']}->{x['to']}" for x in r.get("strategies", [])) or "-"
            warn = f"  WARN x{len(r['warnings'])}" if r.get("warnings") else ""
            mins = (r["finished"] - r["started"]) / 60
            print(f"{r['run_id']}  {mins:5.1f}min  turns={r.get('num_turns')}  ${r.get('cost_usd_equiv') or 0:.2f}  {strat}{warn}")
        return
    setup_logging(s.log_dir, "agent")
    if args.action == "review":
        from .agent.review import run_review

        if not args.name:
            raise SystemExit("--name is required for review")
        r = run_review(s, args.name, apply=not args.no_apply, domain=getattr(args, "domain", None) or "hl")
        print(f"review {args.name}: {r['verdict']} ({r['minutes']:.1f} min, ${r.get('cost_usd_equiv') or 0:.2f}) -> {r['file']}")
        for w in r.get("warnings", []):
            print("  WARN", w)
        return
    if args.skip_if_busy and not args.dry_run:
        import time as _time

        from .agent.research import limit_cooldown_reason, wait_until_idle

        scheduled = _time.time()
        reason = limit_cooldown_reason() or wait_until_idle(float((s.get("agent", {}) or {}).get("busy_wait_minutes",
                                                                                                120)))
        if reason:
            import json as _json
            import logging

            from .config import PROJECT_ROOT

            logging.getLogger("botterter.agent").warning("skipped scheduled run: %s", reason)
            sp = domain_cfg(args.domain)["skips_log"]   # the ops service posts it to the domain's Discord channel
            with sp.open("a", encoding="utf-8") as f:
                f.write(_json.dumps({"scheduled": scheduled, "skipped": _time.time(), "reason": reason}) + "\n")
            print(f"skipped: {reason}")
            return
    rec = run_research(s, max_strategies=args.max_strategies, dry_run=args.dry_run, domain=args.domain)
    if rec is None:
        return
    print(f"run {rec.run_id}: {rec.minutes:.1f} min, exit={rec.exit_code}, turns={rec.num_turns}, "
          f"cost≈${rec.cost_usd_equiv or 0:.2f}")
    for st in rec.strategies:
        print(f"  {st['name']}: {st['from']} -> {st['to']}")
    for w in rec.warnings:
        print(f"  WARNING: {w}")


def cmd_ops(args) -> None:
    """Ops service: paper runtime + monitors + Discord (run as the botterter-ops service)."""
    from .ops.app import OpsRestart, run_ops

    s = load_settings()
    setup_logging(s.log_dir, "ops")
    _event_loop_policy()
    try:
        asyncio.run(run_ops(s))
    except KeyboardInterrupt:
        pass
    except OpsRestart:                    # after an auto-fix merge: NSSM (AppExit Restart) starts the new code
        import logging

        from .ops.post_merge import exit_for_restart

        logging.getLogger(__name__).warning("ops exiting for an auto-fix restart")
        exit_for_restart()


def cmd_autofix_push(args) -> None:
    """git push origin main, run by the user's scheduled task botterter-autofix-push after a Discord merge (the ops
    service has no GitHub login). Never forces. Result: state/autofix/push.json."""
    from .ops.post_merge import push_main

    rec = push_main()
    print(("pushed " + str(rec.get("head", "")) if rec.get("ok") else "push FAILED") + "\n" + str(rec.get("out", "")))
    if not rec.get("ok"):
        raise SystemExit(1)


def cmd_signals(args) -> None:
    """Signal worker: the only process that runs strategy code (run as the low-privilege botterter-signals
    service, never as SYSTEM). Writes state/signals/<name>.json each hour and weekly re-validations."""
    import time as _t

    from .ops.signals import HOUR, eq_run_child, revalidate_child, run_signals_once, run_worker

    s = load_settings()
    child = args.revalidate or args.eq_run is not None
    # a child of the worker logs to its own file: two processes must not rotate one log file (Windows)
    setup_logging(s.log_dir, "signals_child" if child else "signals")
    if args.revalidate:        # started by the worker when a weekly re-validation is due (2026-12-20)
        print(json.dumps(revalidate_child(s), default=str))
        return
    if args.eq_run is not None:    # started by the worker when the equity inputs changed (2026-12-20)
        print(json.dumps(eq_run_child(args.eq_run), default=str))
        return
    if args.once:
        hour = (int(_t.time() * 1000) - 11 * 60_000) // HOUR * HOUR - HOUR
        print(json.dumps(run_signals_once(s, hour), indent=1, ensure_ascii=False))
        return
    try:
        run_worker(s)
    except KeyboardInterrupt:
        pass


def cmd_newlistings(args) -> None:
    """New HL listings' first days (conditions only) -> reports/new_listings.md."""
    from .discovery.new_listings import REPORT, run

    df = run()
    print(f"{df['symbol'].nunique() if len(df) else 0} listings, {len(df)} listing-days -> {REPORT}")


def cmd_fastlane(args) -> None:
    """Fast lane (live, small, loss-budgeted; ops/fastlane.py), from state/fast_lane_summary.json (written by ops)."""
    from .config import PROJECT_ROOT

    p = PROJECT_ROOT / "state" / "fast_lane_summary.json"
    if not p.exists():
        print("no fast lane summary yet (fast bots: config events.bots mode fast; limits: risk_limits.yaml fast_lane)")
        return
    d = json.loads(p.read_text(encoding="utf-8"))
    print(f"updated {(time.time() * 1000 - d['updated']) / 1000:.0f}s ago  enabled {d['enabled']}  "
          f"budget ${d['loss_budget_usd']:g}  left ${d['budget_left_usd']:+.2f}  realised ${d['realised_usd']:+.2f}")
    for name, x in sorted(d["bots"].items()):
        f = lambda v, s="+.1f": "-" if v is None else format(v, s)          # noqa: E731
        print(f"  {name:20} approved {str(x['approved']):5}  pending {x['pending']}  open {x['open']}  "
              f"closed {x['closed']:3}  skipped {x['skipped']:3}  mean net {f(x['mean_net_bps'])} bps  "
              f"e for {x['e_for']:.2f} / against {x['e_against']:.2f}  cost/model {f(x['median_cost_ratio'], '.2f')}")
    for t in d.get("recent", []):
        print(f"    {t['id']:40} {t['status']:8} {'' if t['net_bps'] is None else format(t['net_bps'], '+.0f') + ' bps':10}"
              f" {t['note'] or ''}")


def cmd_events(args) -> None:
    """Event-bot paper results (phase 3a; mirrored by the ops service to state/event_paper_summary.json)."""
    from .config import PROJECT_ROOT

    p = PROJECT_ROOT / "state" / "event_paper_summary.json"
    if not p.exists():
        print("no event paper summary yet (bots in config events.bots; written every 5 min by botterter-ops)")
        return
    d = json.loads(p.read_text(encoding="utf-8"))
    print(f"updated {time.time() - d['updated']:.0f}s ago")
    for name, x in sorted(d["bots"].items()):
        f = lambda v, s="+.1f": "-" if v is None else format(v, s)          # noqa: E731
        print(f"  {name:22} events {x['events']:4}  open {x['open']}  closed {x['closed']:4}  "
              f"net {f(x['mean_net_bps'])} bps  hit {f(x['hit_rate'], '.0%')}  ${x['pnl_usd']:+.3f}  "
              f"slip in/out {f(x['entry_slip_bps'])}/{f(x['exit_slip_bps'])} bps  delay {f(x['entry_delay_s'], '.0f')}s"
              f"  skipped {x['skipped'] or '-'}")
        print(f"  {'':22} cost: realized {f(x.get('cost_bps_median'))} vs ledger model "
              f"{f(x.get('cost_model_bps_median'))} bps (ratio {f(x.get('cost_ratio'), '.2f')}) | ledger "
              f"{x.get('ledger', '?')} | live-ready: {'yes' if x.get('live_ready') else 'no'}"
              f"{'' if x.get('live_ready') else ' (' + '; '.join(x.get('live_ready_why') or []) + ')'}")
        sl = x.get("shadow_limit") or {}
        if sl.get("evaluated"):
            print(f"  {'':22} shadow limit ({sl['evaluated']} decided): fill {f(sl.get('fill_rate'), '.0%')}  "
                  f"markout 60s/5m limit {f(sl.get('lim_mo60_bps'))}/{f(sl.get('lim_mo300_bps'))} vs taker "
                  f"{f(sl.get('taker_mo60_bps'))}/{f(sl.get('taker_mo300_bps'))} bps | net on fills: limit "
                  f"{f(sl.get('limit_net_bps_filled'))} vs taker {f(sl.get('taker_net_bps_filled'))}, taker on "
                  f"unfilled {f(sl.get('taker_net_bps_unfilled'))}, limit per event "
                  f"{f(sl.get('limit_net_bps_per_event'))}")
    print("  (paper outcomes are not evidence of an edge: the forward ledger decides; paper measures cost)")


def cmd_paper(args) -> None:
    """Show the paper summary (mirrored by the ops service to state/paper_summary.json)."""
    from .config import PROJECT_ROOT

    p = PROJECT_ROOT / "state" / "paper_summary.json"
    if not p.exists():
        print("no paper summary yet (is the botterter-ops service running?)")
        return
    d = json.loads(p.read_text(encoding="utf-8"))
    print(f"updated {time.time() - d['updated']:.0f}s ago, capital/strategy ${d['capital_per_strategy']:,.0f}")
    for x in d["strategies"]:
        print(f"  {x['strategy']:26} {x['return']:+7.2%}  DD {x['max_drawdown']:6.1%}  {x['days']:4.1f}d  fills {x['fills']:4}  "
              f"slip {x['avg_slip_bps'] or 0:+.2f} bps  fees ${x['fees']:.2f}  funding ${x['funding_paid']:+.2f}")
    from .config import load_settings
    from .ops.signals import paper_only_cfg, paper_only_deployability

    for name, c in paper_only_cfg(load_settings()).items():
        print(f"  paper-only {name}: re-gate on {c.get('regate_on', '?')}, stop at paper DD "
              f"-{float(c.get('stop_drawdown') or 0):.1%} | {paper_only_deployability(name)}")


def cmd_status(args) -> None:
    s = load_settings()
    p = s.data_dir / "_status.json"
    if not p.exists():
        print("no status yet (is the collector running?)")
        return
    d = json.loads(p.read_text(encoding="utf-8"))
    now = time.time()
    age = now - d["updated"]
    state = "STOPPED" if d.get("stopped") else ("STALE" if age > 300 else "RUNNING")
    print(f"collector: {state}  (status updated {age:.0f}s ago, uptime {(d['updated'] - d['started']) / 3600:.1f}h)")
    print(f"universe v{d.get('universe_version')}  coins={d.get('coins')}")
    if d.get("mem"):                       # process memory (memstat.py, 2026-12-20)
        from .memstat import fmt

        print(f"memory: {fmt(d['mem'])}, buffered rows {d.get('buffered', '?')}")
    print(f"{'component':32} {'last ok':>9} {'rows':>12} {'errors':>7}  info")
    for name, c in d["components"].items():
        ok = f"{now - c['last_ok']:.0f}s" if c.get("last_ok") else "-"
        info = ", ".join(f"{k}={v}" for k, v in c.get("extra", {}).items())
        print(f"{name:32} {ok:>9} {c['rows']:>12} {c['errors']:>7}  {info}")
        if c.get("last_error") and c.get("last_error_at") and now - c["last_error_at"] < 3600:
            print(f"{'':32}   last error ({now - c['last_error_at']:.0f}s ago): {c['last_error'][:150]}")


def cmd_gaps(args) -> None:
    from .data.query import connect

    con = connect()
    end = (int(time.time() * 1000) // 60000) * 60000
    start = end - args.hours * 3600 * 1000
    # count only up to each venue's latest collected bar (polling lag is not a gap) and only for
    # symbols still being collected there (dropped from the universe = not a gap)
    q = f"""
        with c as (select * from candles where ts between {start} and {end}),
        ex_end as (select exchange, max(ts) as end_ts from c group by 1),
        per as (
            select c.exchange, c.symbol, count(distinct c.ts) as bars, max(c.ts) as last_ts,
                   (e.end_ts - {start}) // 60000 + 1 as expected
            from c join ex_end e using (exchange) group by 1, 2, e.end_ts)
        select per.exchange, symbol, bars, expected - bars as missing
        from per join ex_end e using (exchange)
        where last_ts >= e.end_ts - 30 * 60000 and expected - bars > {args.tolerance}
        order by missing desc limit {args.limit}
    """
    df = con.execute(q).df()
    if df.empty:
        print(f"no gaps > {args.tolerance} bars in the last {args.hours}h")
    else:
        print(df.to_string(index=False))


def cmd_compact(args) -> None:
    from .data.compact import compact_all

    s = load_settings()
    setup_logging(s.log_dir, "compact")
    print(f"compacted {compact_all(s.data_dir, include_today=args.today)} partitions")


def cmd_sql(args) -> None:
    import pandas as pd

    from .data.query import connect

    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 30)
    print(connect().execute(args.query).df().to_string(index=False))


def _safe_stdio() -> None:
    """Windows consoles and pipes default to cp932, which cannot encode '—', '×', '↓' in notes and headings
    (2026-12-09: `botterter candidates` crashed in research sessions). Pipes get UTF-8; a console keeps its
    code page but replaces what it cannot show instead of raising."""
    for s in (sys.stdout, sys.stderr):
        try:
            if s.isatty():
                s.reconfigure(errors="replace")
            else:
                s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


def cmd_eq(args) -> None:
    from .equity.cli import run

    run(args)


def cmd_fx(args) -> None:
    from .fx.cli import run

    run(args)


def cmd_aitrader(args) -> None:
    from .fx.aitrader.cli import run

    s = load_settings()
    setup_logging(s.log_dir, "aitrader")
    run(args)


def main(argv: list[str] | None = None) -> None:
    _safe_stdio()
    p = argparse.ArgumentParser(prog="botterter")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("collect").set_defaults(fn=cmd_collect)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    bt = sub.add_parser("backtest")
    bt.add_argument("path", help="strategy file, e.g. strategies/funding_carry.py")
    bt.add_argument("--days", type=float, default=None,
                    help="data window in days (default: gate.yaml history_days; 0 there = all HL 1h history)")
    bt.add_argument("--dry-run", action="store_true", help="do not record in the registry")
    bt.add_argument("-v", "--verbose", action="store_true")
    bt.set_defaults(fn=cmd_backtest)
    sub.add_parser("registry").set_defaults(fn=cmd_registry)
    sc = sub.add_parser("scan")
    sc.add_argument("--only", help="comma-separated scanner names")
    sc.add_argument("--dry-run", action="store_true")
    sc.add_argument("--show", type=int, default=20)
    sc.add_argument("-v", "--verbose", action="store_true")
    sc.set_defaults(fn=cmd_scan)
    sub.add_parser("ops").set_defaults(fn=cmd_ops)
    sub.add_parser("autofix-push", help="push main after a Discord merge (the user's task botterter-autofix-push)"
                   ).set_defaults(fn=cmd_autofix_push)
    sg = sub.add_parser("signals")
    sg.add_argument("--once", action="store_true", help="compute this hour's signals once and exit")
    # internal: the worker's child processes (ops/signals.py, child.py)
    sg.add_argument("--revalidate", action="store_true", help=argparse.SUPPRESS)
    sg.add_argument("--eq-run", metavar="STAMP", help=argparse.SUPPRESS)
    sg.set_defaults(fn=cmd_signals)
    sub.add_parser("paper").set_defaults(fn=cmd_paper)
    sub.add_parser("events", help="event-bot paper results (minute-scale runtime, phase 3a)").set_defaults(fn=cmd_events)
    sub.add_parser("fastlane", help="fast lane: live event bots under a loss budget (wiki/methods/fast_lane.md)"
                   ).set_defaults(fn=cmd_fastlane)
    sub.add_parser("newlistings", help="first days of new HL listings: spread, mark-oracle, funding "
                   "(reports/new_listings.md)").set_defaults(fn=cmd_newlistings)
    ai = sub.add_parser("aitrader", help="the AI trader on paper (no orders; wiki/fx_gold/prereg_20261229_ai_trader.md)")
    ai.add_argument("action", choices=["run", "status", "look"], help="run: this hour's slot; look: the verdict, when due")
    ai.add_argument("--trial", action="store_true", help="a trial with records of its own that never count")
    ai.set_defaults(fn=cmd_aitrader)
    ag = sub.add_parser("agent")
    ag.add_argument("action", choices=["run", "history", "review"])
    ag.add_argument("--name", help="review: strategy to review")
    ag.add_argument("--no-apply", action="store_true", help="review: do not change the registry on reject")
    ag.add_argument("--max-strategies", type=int)
    ag.add_argument("--dry-run", action="store_true", help="print the prompt only")
    ag.add_argument("--skip-if-busy", action="store_true",
                    help="scheduled runs: wait (up to agent.busy_wait_minutes) while you use Claude Code, else skip")
    ag.add_argument("--limit", type=int, default=20)
    ag.add_argument("--domain", choices=["hl", "eq", "fx", "gold", "jp225", "majors"], default="hl",
                    help="hl = crypto / Hyperliquid research; eq = moomoo US equities; fx = MT5 / XM; gold = the "
                         "GOLD EA lane of MT5 / XM; jp225 = Nikkei 225, majors = major currencies, both "
                         "research only (each its own prompt, 日報, Discord channel)")
    ag.set_defaults(fn=cmd_agent)
    le = sub.add_parser("ledger", help="forward signal ledger: e-values of every scanner hypothesis")
    le.add_argument("--update", action="store_true", help="compute due markouts, re-evaluate, rewrite leads")
    le.add_argument("--seed", action="store_true", help="one-off: import the candidate inbox history")
    le.add_argument("--limit", type=int, default=60)
    le.set_defaults(fn=cmd_ledger)
    ca = sub.add_parser("candidates")
    ca.add_argument("--status", default="new", help="new|picked|tested|dismissed|expired|all")
    ca.add_argument("--limit", type=int, default=50)
    ca.add_argument("--set", nargs=2, metavar=("ID", "STATUS"))
    ca.add_argument("--note")
    ca.set_defaults(fn=cmd_candidates)
    b = sub.add_parser("backfill")
    b.add_argument("--hl-weight", type=float, default=600)
    b.set_defaults(fn=cmd_backfill)
    bu = sub.add_parser("bulk", help="Binance bulk history (1m klines, 5m OI metrics, 1m premium index)")
    bu.add_argument("--datasets", help="comma-separated: bn_klines,bn_metrics,bn_premium (default: settings bulk.datasets)")
    bu.add_argument("--days", type=int, help="history length in days (default: settings bulk.days)")
    bu.add_argument("--coins", help="comma-separated canonical coins (default: all with Binance 1h history)")
    bu.add_argument("--concurrency", type=int)
    bu.add_argument("--status", action="store_true")
    bu.add_argument("--extra", action="store_true",
                    help="extended universe: 1m klines of every Binance USDT perpetual (incl. delisted) for event studies")
    bu.add_argument("--upbit", action="store_true",
                    help="only Upbit KRW 1h history + USD/KRW (kimchi premium; data/upbit.py)")
    bu.set_defaults(fn=cmd_bulk)
    scr = sub.add_parser("screen", help="event study of hypotheses/<name>.py on Binance bulk history")
    scr.add_argument("file", nargs="?")
    scr.add_argument("--confirm", action="store_true", help="one-shot test of CONFIRM on the hidden newest year")
    scr.add_argument("--coins", help="comma-separated subset (explore only makes sense on all coins)")
    scr.add_argument("--status", action="store_true")
    scr.add_argument("--pending", action="store_true",
                     help="explore every hypothesis file whose current version was never explored (batch)")
    scr.add_argument("--budget-min", type=float, default=15,
                     help="--pending: stop starting files after this many minutes (extended-universe files run "
                          "last, each in its own process, killed at the budget)")
    scr.add_argument("--queue", action="store_true",
                     help="rank hypotheses by the fixed confirmation rule (reports/confirm_queue.md)")
    scr.add_argument("--confirm-next", action="store_true",
                     help="confirm the top eligible queue entry (nothing if none is eligible)")
    scr.add_argument("--top", type=int, default=20, help="queue entries to print")
    scr.set_defaults(fn=cmd_screen)
    an = sub.add_parser("announcements", help="Binance / Upbit listing and delisting notices "
                                              "(data/announcements.parquet)")
    an.add_argument("--full", action="store_true", help="re-read the whole history (default: new notices only)")
    an.set_defaults(fn=cmd_announcements)
    fn = sub.add_parser("funnel", help="discovery funnel per week (writes reports/funnel.md)")
    fn.set_defaults(fn=cmd_funnel)
    fa = sub.add_parser("factors", help="mechanical sweep of textbook cross-sectional factors (reports/factors.md)")
    fa.set_defaults(fn=cmd_factors)
    sub.add_parser("factor-watch", help="forward watch of the factor sweep's tests on HL data: alarms -> paper leads "
                   "(reports/factor_leads.md)").set_defaults(fn=cmd_factor_watch)
    sub.add_parser("tca", help="measured fills vs the cost model (reports/tca.md)").set_defaults(fn=cmd_tca)
    bfp = sub.add_parser("builder-fills", help="HL builder-code fills (retail flow by front-end app)")
    bfp.add_argument("--probe", help="one builder address: write its file format to state/builder_fills_probe.md")
    bfp.add_argument("--days", type=int)
    bfp.set_defaults(fn=cmd_builder_fills)
    ml_p = sub.add_parser("ml", help="combination family: diagnostics (check) or the frozen model (train) of "
                                     "hypotheses/<name>.py with FAMILY = 'ml'")
    ml_p.add_argument("action", choices=["check", "train"])
    ml_p.add_argument("file")
    ml_p.set_defaults(fn=cmd_ml)
    bl = sub.add_parser("backfill-long")
    bl.add_argument("--exchange", default="binanceusdm")
    bl.add_argument("--days", type=float, default=1100)
    bl.add_argument("--concurrency", type=int, default=3)
    bl.set_defaults(fn=cmd_backfill_long)
    g = sub.add_parser("gaps")
    g.add_argument("--hours", type=int, default=24)
    g.add_argument("--tolerance", type=int, default=2)
    g.add_argument("--limit", type=int, default=50)
    g.set_defaults(fn=cmd_gaps)
    c = sub.add_parser("compact")
    c.add_argument("--today", action="store_true")
    c.set_defaults(fn=cmd_compact)
    q = sub.add_parser("sql")
    q.add_argument("query")
    q.set_defaults(fn=cmd_sql)
    eq = sub.add_parser("eq", help="moomoo domain (US equities via OpenD): data, hypothesis screens, gate")
    eq.add_argument("action", choices=["status", "update", "universe", "probe", "fundamentals", "screen", "backtest",
                                       "registry", "broker-check", "sim-test", "signals", "paper", "factors", "readjust"])
    eq.add_argument("code", nargs="?", help="probe: a moomoo code (US.SPY); screen: hypotheses/eq/<name>.py; "
                                            "backtest: strategies/eq/<name>.py")
    eq.add_argument("--dry-run", action="store_true", help="backtest: development window only, nothing recorded")
    eq.add_argument("--ext", action="store_true", help="sim-test: extended hours (pre / post market, session ETH)")
    eq.add_argument("--confirm", action="store_true", help="screen: the one confirmation on the newest year")
    eq.add_argument("--status", action="store_true", help="screen: list explored hypotheses and confirmations")
    eq.add_argument("--symbols", help="update: comma-separated codes (default: the selected universe)")
    eq.add_argument("--ktype", help="update: comma-separated bar types (default: all in config/moomoo.yaml); "
                                    "probe: one bar type (default 60m)")
    eq.set_defaults(fn=cmd_eq)
    fx = sub.add_parser("fx", help="MT5 domain (XM via local bridges, wiki/markets/mt5.md): data, demo order tests, "
                                   "the multi-strategy engine (demo)")
    fx.add_argument("action", choices=["bridge", "collect", "backfill", "status", "check", "symbols", "demo-test",
                                       "duka", "xm-history", "engine", "engine-status", "backtest", "sweep", "lab",
                                       "gold", "jp225", "majors"])
    fx.add_argument("arg", nargs="?", help="bridge: the bridge name; demo-test: the symbol (default EURUSD); "
                                           "backtest: strategies/fx/<name>.py; gold: the GOLD EA lane's action "
                                           "(lint | compile | test | gate | status | worker | import | probe | profile "
                                           "| forward | replace | exclude | live | resume | comments "
                                           "| kill | history | screen | short); jp225, majors: "
                                           "status | bars | test | seal")
    fx.add_argument("arg2", nargs="?", help="gold: strategies/gold/<name>.mqh, the job id for import, "
                                            "<old module>:<new module> for replace, or a "
                                            "spec for screen (default strategies/gold/screen_spec.yaml); jp225: "
                                            "strategies/jp225/jp_<idea>.py; majors: strategies/majors/mj_<idea>.py")
    fx.add_argument("arg3", nargs="?", help="gold short: the module for add, its name for end")
    fx.add_argument("--why", help="gold short end: why it is over (Japanese)")
    fx.add_argument("--params", help="gold test: k=v,k=v (default: the module's defaults); gold live --rehearse: "
                                     "live_* limits to try out")
    fx.add_argument("--from", dest="from_date", help="gold test: first day YYYY-MM-DD (default: 180 days before the end)")
    fx.add_argument("--to", dest="to_date", help="gold test: end day YYYY-MM-DD, exclusive (default: today; research "
                                                 "sessions: the cut)")
    fx.add_argument("--off", action="store_true", help="gold kill: remove the kill switch file; gold live "
                                                       "--rehearse: end the rehearsal")
    fx.add_argument("--live", action="store_true", help="gold kill: only the live host (botterter_gold_kill_live)")
    fx.add_argument("--rehearse", action="store_true", help="gold live: every forward version in the live terminal, on "
                                                            "a demo account (a rehearsal of the real one)")
    fx.add_argument("--force", action="store_true", help="gold forward: evaluate again today; gold live --rehearse "
                                                         "--off: also while the terminal is on the demo account")
    fx.add_argument("--dry-run", action="store_true",
                    help="backtest: the development window only (no out-of-sample result is shown or recorded)")
    fx.add_argument("--bridge", help="backfill / check / demo-test: one bridge (default: all; demo-test: the first)")
    fx.add_argument("--once", action="store_true", help="engine: one cycle, then exit (a check)")
    fx.add_argument("--lane", choices=["main", "lab"], default="main",
                    help="engine / engine-status: the main demo account or the demo lab (config/fx.yaml lab)")
    fx.add_argument("--resume", action="store_true",
                    help="engine: clear the account stop (human only); the current equity becomes the new start")
    fx.add_argument("--tf", help="backfill: M1,H1,D1 (default config bars.timeframes); duka: H1,M1 (default both)")
    fx.add_argument("--days", type=float, help="backfill: days of history (default config bars.backfill_days)")
    fx.add_argument("--symbols", help="backfill / xm-history: comma-separated symbols (default: all selected / the "
                                      "Dukascopy instrument list)")
    fx.add_argument("--instruments", help="duka: comma-separated Dukascopy instruments (default: config)")
    fx.add_argument("--start", help="duka: first month YYYY-MM-DD (default config dukascopy.start / m1_start)")
    fx.add_argument("--budget-min", type=float, default=120, help="duka: stop starting months after this many minutes")
    fx.set_defaults(fn=cmd_fx)
    args = p.parse_args(argv)
    _resident_env(args)
    windowless = sys.stdout is None and sys.stderr is None
    _windowless_stdio(args)
    if windowless and runs_hidden(args):
        sys.exit(_run_hidden(args, list(sys.argv[1:] if argv is None else argv)))
    args.fn(args)


if __name__ == "__main__":
    main()
