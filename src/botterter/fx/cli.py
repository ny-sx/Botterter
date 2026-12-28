"""`botterter fx <action>`: the MT5 domain (XM), stage 1 = data only plus order-path tests on DEMO accounts.

bridge <name>   run the bridge of one terminal (blocking; scheduled task at logon, scripts/install_fx_tasks.ps1)
collect         run the collector (blocking; same task set)
backfill        history from the terminals (re-runnable)
status          bridges, collector, lake
check           terminal state, server clock vs config, instrument leverage, Dukascopy price scales
symbols         reports/fx_symbols.md: instruments, leverage, swaps and measured spreads (Standard vs KIWAMI)
demo-test       DEMO only: open the minimum volume with a stop loss, close it, report fill vs quote
duka            Dukascopy history (resumable; daily task)
engine          the multi-strategy engine on one DEMO account (blocking; stage 3, fx/engine.py); --once, --resume;
                --lane lab = the demo lab's engine on its own account (fx/lab.py)
engine-status   the engine's account, strategies, targets and recent errors (state/fx/engine_status.json; --lane lab)
backtest <file> the FX gate (stage 2, fx/gate.py): walk-forward on Dukascopy history with XM-like costs; --dry-run
                shows the development window only
xm-history      data/fx_xm_hist: XM's H1 / D1 bars per symbol, the history where Dukascopy has none (also after
                every `duka`; --symbols adds symbols)
sweep           reports/fx_factors.md: technical rules, patterns, ranges, time of day and pairs x instruments x
                horizons on history older than the gate's holdout (fx/sweep.py; leads, not evidence); then the lab's
                sweep_* strategies (fx/lab.py sync_sweep)
lab             the demo lab's evaluation: every strategy version's forward record, e-value, alarms (research
                sessions: counts and alarms only)
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from ..config import PROJECT_ROOT, load_settings
from ..logging_setup import setup_logging
from .settings import load_fx_settings

log = logging.getLogger("botterter.fx")
STATE_DIR = PROJECT_ROOT / "state" / "fx"
DEMO_MAGIC = 990001
RETCODE_DONE = 10009


def _ago(ms: int | None) -> str:
    if not ms:
        return "never"
    s = max(0, time.time() - ms / 1000)
    return f"{s:.0f} s ago" if s < 120 else f"{s / 60:.0f} min ago" if s < 7200 else f"{s / 3600:.1f} h ago"


def _bridges(cfg: dict, only: str | None) -> list[str]:
    names = list(cfg["bridges"])
    if only:
        if only not in names:
            raise SystemExit(f"unknown bridge {only!r}; config/fx.yaml has {names}")
        return [only]
    return names


def _health_line(br) -> str:
    from .client import FxBridgeError
    try:
        h = br.health()
    except FxBridgeError as e:
        return f"{br.name} (port {br.port}): DOWN - {e}"
    return (f"{br.name} (port {br.port}): {'DEMO' if h['demo'] else 'REAL'} account ...{h['login_tail']} on "
            f"{h['server']} ({h['company']}), {h['currency']} 1:{h['leverage']}, terminal "
            f"{'connected' if h['connected'] else 'NOT connected'}, algo trading "
            f"{'on' if h['trade_allowed'] else 'OFF (Tools > Options > Expert Advisors)'}, build {h['build']}")


def status_text(cfg: dict, data_dir: Path) -> str:
    from .client import FxBridge
    lines = ["# MT5 domain (fx) status"]
    st = {}
    p = STATE_DIR / "collect_status.json"
    if p.exists():
        st = json.loads(p.read_text(encoding="utf-8"))
    for name in cfg["bridges"]:
        lines.append(_health_line(FxBridge.from_cfg(cfg, name)))
        b = (st.get("bridges") or {}).get(name)
        if b:
            clock = (f", server clock {b.get('offset_measured')} (config {b.get('offset_rule')}: "
                     f"{'ok' if b.get('offset_ok') else 'MISMATCH, fix server_time'})" if b.get("offset_rule") else "")
            lines.append(f"  collector: {'ok' if b.get('ok') else 'ERROR ' + str(b.get('error'))}, "
                         f"{b.get('symbols', 0)} symbols, quotes {_ago(b.get('quotes_ms'))}, bars {_ago(b.get('bars_ms'))}, "
                         f"specs {_ago(b.get('specs_ms'))}{clock}")
    if st:
        lines.append(f"collector status written {_ago(st.get('ts'))}; rows since its start: "
                     f"{st.get('rows_written') or 'none'}")
    else:
        lines.append("collector: no status yet (`botterter fx collect` not started)")
    lines += _lake_lines(data_dir)
    return "\n".join(lines)


def _lake_lines(data_dir: Path) -> list[str]:
    from ..data.query import connect
    con = connect(data_dir, respect_cutoff=False)
    have = {r[0] for r in con.execute("select table_name from information_schema.tables").fetchall()}
    out = []
    for ds in ("fx_quotes", "fx_bars", "fx_symbols"):
        if ds in have:
            for ex, n, mx in con.execute(f"select exchange, count(*), max(ts) from {ds} group by 1 order by 1").fetchall():
                out.append(f"lake {ds}/{ex}: {n:,} rows, newest {_ago(mx)}")
    if "fx_duka" in have:
        for tf, k, n in con.execute("select tf, count(distinct symbol), count(*) from fx_duka group by 1").fetchall():
            out.append(f"lake fx_duka {tf}: {k} instruments, {n:,} rows")
    return out or ["lake: no fx data yet"]


def duka_passes(cfg: dict, tfs: list[str], insts: list[str] | None) -> list[tuple[str, list[str] | None]]:
    """The (tf, instruments) passes of `fx duka`, in order. Without --instruments the head of dukascopy.m1 (XAUUSD,
    human decision 2026-12-20: "downloaded before the others") comes first, M1 then H1, and the other instruments
    follow. 2026-12-20 auto-fix: the run used to fetch every instrument's H1 since 2015 before any M1, and stops at
    the first refusal, so XAUUSD M1 (the GOLD lane's research data) waited behind ~50 instruments' H1 history."""
    if insts is not None:
        return [(tf, insts) for tf in tfs]
    dc = cfg["dukascopy"]
    head = list(dc.get("m1") or [])[:1]
    if not head:
        return [(tf, None) for tf in tfs]
    first = [(tf, head) for tf in sorted(tfs, key=lambda t: t != "M1")]
    rest = []
    for tf in tfs:
        names = [n for n in (list(dc["instruments"]) if tf == "H1" else list(dc["m1"])) if n not in head]
        if names:
            rest.append((tf, names))
    return first + rest


def check_text(cfg: dict, data_dir: Path, only: str | None) -> str:
    from .client import FxBridge, FxBridgeError
    from .servertime import fmt_offset, measured_offset_s, offset_s
    from .symbols import symbol_map
    lines = []
    for name in _bridges(cfg, only):
        br = FxBridge.from_cfg(cfg, name)
        lines.append(_health_line(br))
        try:
            syms = br.symbols()
        except FxBridgeError:
            continue
        smap = symbol_map(syms, cfg["symbols"]["suffixes"])
        liquid = [smap[k] for k in ("EURUSD", "USDJPY", "GBPUSD", "GOLD", "XAUUSD", "BTCUSD") if k in smap]
        qs = br.quotes(liquid) if liquid else []
        now = int(time.time() * 1000)
        if qs:
            meas = measured_offset_s(max(q["time_msc"] for q in qs), now)
            rule = offset_s(cfg["server_time"], now)
            lines.append(f"  {len(syms)} symbols; server clock from the newest tick of {liquid}: {fmt_offset(meas)}; "
                         f"config server_time {cfg['server_time']} gives {fmt_offset(rule)} -> "
                         f"{'ok' if meas == rule else 'MISMATCH (or the market is closed: check again on a weekday)'}")
    lines += _leverage_lines(data_dir)
    lines += _duka_scale_lines(cfg, data_dir)
    return "\n".join(lines)


def _leverage_lines(data_dir: Path) -> list[str]:
    from ..data.query import connect
    con = connect(data_dir, respect_cutoff=False)
    have = {r[0] for r in con.execute("select table_name from information_schema.tables").fetchall()}
    if "fx_symbols" not in have:
        return ["  (no fx_symbols yet: instrument leverage appears after the collector's first specs refresh)"]
    rows = con.execute("""
        select exchange, asset_class, count(*), median(leverage), min(leverage), max(leverage),
               median(spread_points * point / nullif(price, 0) * 1e4)
        from (select * from fx_symbols qualify ts = max(ts) over (partition by exchange))
        group by all order by 1, 2""").fetchall()
    out = ["  instrument leverage (notional / margin of 1 lot) and quoted spread by class, latest specs:"]
    for ex, cls, n, med, lo, hi, spr in rows:
        out.append(f"    {ex:<16} {cls:<9} {n:>5} symbols  leverage median 1:{med or 0:,.0f} (1:{lo or 0:,.0f} .. "
                   f"1:{hi or 0:,.0f})  spread median {spr or 0:.1f} bps")
    return out


def _xm_history(cfg: dict, data_dir: Path, symbols: list[str] | None) -> None:
    from . import xm_history
    bridge = str(cfg["dukascopy"].get("xm_bridge") or "xm_std_demo")
    try:
        res = xm_history.build(data_dir, bridge, symbols or xm_history.default_symbols(cfg))
    except Exception as e:  # noqa: BLE001 - the Dukascopy step's result stands
        log.exception("fx_xm_hist failed")
        res = {"error": repr(e)}
    log.info("fx_xm_hist: %s", res)
    print(f"fx_xm_hist: {res}")


def _duka_scale_lines(cfg: dict, data_dir: Path) -> list[str]:
    """Dukascopy H1 bid close vs XM's H1 close at the same hours: the ratio must be ~1 (else the scale is wrong)."""
    from ..data.query import connect
    con = connect(data_dir, respect_cutoff=False)
    have = {r[0] for r in con.execute("select table_name from information_schema.tables").fetchall()}
    if not {"fx_duka", "fx_bars"} <= have:
        return ["  (Dukascopy scale check needs both fx_duka and fx_bars H1)"]
    m = {v: k for k, v in (cfg["dukascopy"].get("xm_map") or {}).items()}
    out = ["  Dukascopy price scale vs XM (median ratio of H1 closes; ok = 0.98 .. 1.02):"]
    for inst in cfg["dukascopy"]["instruments"]:
        xm = m.get(inst, inst)
        r = con.execute("""
            select median(b.close / d.bid_close), count(*) from fx_duka d join fx_bars b
              on b.ts = d.ts and b.tf = 'H1' and d.tf = 'H1' and b.symbol = ? and d.symbol = ?""", [xm, inst]).fetchone()
        if r and r[1]:
            ok = 0.98 <= r[0] <= 1.02
            out.append(f"    {inst:<14} vs {xm:<12} ratio {r[0]:.4f} over {r[1]} hours"
                       + ("" if ok else "  <- WRONG SCALE (or a different contract): fix dukascopy.instruments"))
    return out


def symbols_report(cfg: dict, data_dir: Path) -> Path:
    from ..data.query import connect
    con = connect(data_dir, respect_cutoff=False)
    have = {r[0] for r in con.execute("select table_name from information_schema.tables").fetchall()}
    if "fx_symbols" not in have:
        raise SystemExit("no fx_symbols in the lake yet: start `botterter fx collect` first")
    spec = con.execute("""
        select exchange, symbol, asset_class, leverage, spread_points * point / nullif(price, 0) * 1e4 as spr_q,
               swap_long, swap_short, swap_mode, swap_3day, volume_min, contract_size, account_currency
        from fx_symbols qualify ts = max(ts) over (partition by exchange) order by asset_class, symbol, exchange
    """).df()
    spreads = None
    if "fx_quotes" in have:
        since = int(time.time() * 1000) - 7 * 86_400_000
        spreads = con.execute(f"""
            select exchange, symbol, median((ask - bid) / ((ask + bid) / 2) * 1e4) as med,
                   quantile_cont((ask - bid) / ((ask + bid) / 2) * 1e4, 0.9) as p90, count(*) as n
            from fx_quotes where ts >= {since} and ask > bid group by 1, 2""").df()
    ex = sorted(spec["exchange"].unique())
    lines = ["# MT5 instruments (fx)", "",
             f"Written {time.strftime('%Y-%m-%d %H:%M')} by `botterter fx symbols` from the latest fx_symbols snapshot "
             "of each account and 7 days of fx_quotes. Leverage = notional / margin of 1 lot (the account's maximum "
             "for that instrument). Spreads in bps of the mid: measured = median of recorded quotes, quoted = the "
             "spec snapshot's spread.", ""]
    lines += ["## By asset class", "", "| account | class | symbols | median leverage | median measured spread bps |",
              "|---|---|---:|---:|---:|"]
    for e in ex:
        s = spec[spec["exchange"] == e]
        for cls, g in s.groupby("asset_class"):
            med = None
            if spreads is not None and len(spreads):
                sp = spreads[(spreads["exchange"] == e) & spreads["symbol"].isin(g["symbol"])]
                med = sp["med"].median() if len(sp) else None
            lines.append(f"| {e} | {cls} | {len(g)} | 1:{g['leverage'].median():,.0f} | "
                         f"{'' if med is None else f'{med:.2f}'} |")
    if spreads is not None and len(ex) >= 2 and len(spreads):
        piv = spreads.pivot_table(index="symbol", columns="exchange", values="med")
        if len(piv.columns) >= 2:
            a, b = piv.columns[:2]
            piv = piv.dropna()
            lines += ["", f"## Measured spread, {a} vs {b} (median bps, 7 days)", "",
                      f"{b} is cheaper on {int((piv[b] < piv[a]).sum())} of {len(piv)} common symbols; median ratio "
                      f"{(piv[b] / piv[a]).median():.2f}.", "", f"| symbol | {a} | {b} |", "|---|---:|---:|"]
            for sym, r in piv.sort_index().iterrows():
                lines.append(f"| {sym} | {r[a]:.2f} | {r[b]:.2f} |")
    lines += ["", "## Instruments", "",
              "| account | symbol | class | leverage | quoted spread bps | swap long | swap short | 3-day swap | min lot | contract |",
              "|---|---|---|---:|---:|---:|---:|---|---:|---:|"]
    days = {0: "Sun", 1: "Mon", 2: "Tue", 3: "Wed", 4: "Thu", 5: "Fri", 6: "Sat"}
    for _, r in spec.iterrows():
        lev = f"1:{r['leverage']:,.0f}" if r["leverage"] == r["leverage"] and r["leverage"] else ""
        spr = f"{r['spr_q']:.2f}" if r["spr_q"] == r["spr_q"] and r["spr_q"] is not None else ""
        lines.append(f"| {r['exchange']} | {r['symbol']} | {r['asset_class']} | {lev} | {spr} | {r['swap_long']} | "
                     f"{r['swap_short']} | {days.get(r['swap_3day'], '')} | {r['volume_min']} | {r['contract_size']} |")
    out = PROJECT_ROOT / "reports" / "fx_symbols.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def demo_test(cfg: dict, bridge: str, symbol: str) -> str:
    """Open the minimum volume with a 1 % stop loss on a DEMO account, close it 5 s later, report fills vs quotes."""
    from .client import FxBridge
    from .symbols import canonical, symbol_map
    br = FxBridge.from_cfg(cfg, bridge)
    h = br.health()
    if not h["demo"]:
        raise SystemExit(f"{bridge} is not a DEMO account: refusing (the bridge would refuse too)")
    smap = symbol_map(br.symbols(), cfg["symbols"]["suffixes"])
    # either name resolves to the account's tradable one (EURUSD or EURUSD# -> EURUSD# on KIWAMI)
    name = smap.get(canonical(symbol, cfg["symbols"]["suffixes"]))
    if not name:
        raise SystemExit(f"{symbol} not found on {bridge}")
    sp = br.specs([name])[0]
    q = br.quotes([name])[0]
    vol, digits, point = float(sp["volume_min"]), int(sp["digits"]), float(sp["point"])
    comment = f"{cfg.get('comment_prefix', 'botterter')}:demotest"
    t0 = time.monotonic()
    r = br.order(symbol=name, side="buy", volume=vol, sl=round(q["bid"] * 0.99, digits), magic=DEMO_MAGIC,
                 comment=comment, deviation=20)
    ms_open = (time.monotonic() - t0) * 1000
    res = r["result"]
    lines = [f"{bridge} ({h['currency']} 1:{h['leverage']}): BUY {vol} {name} -> retcode {res.get('retcode')} "
             f"{res.get('comment')!r}, filled {res.get('volume')} @ {res.get('price')} vs ask {r['quote']['ask']} "
             f"({((res.get('price') or 0) - r['quote']['ask']) / point:+.1f} points), {ms_open:.0f} ms, filling "
             f"{r['request'].get('type_filling')}"]
    if res.get("retcode") != RETCODE_DONE:
        return "\n".join(lines + ["not filled: nothing to close"])
    time.sleep(5)
    pos = [p for p in br.positions() if p["magic"] == DEMO_MAGIC and p["symbol"] == name]
    if not pos:
        return "\n".join(lines + ["position not found (closed by the stop?)"])
    ticket = max(pos, key=lambda p: p["time_msc"])["ticket"]
    t0 = time.monotonic()
    c = br.order(close_ticket=ticket, magic=DEMO_MAGIC, comment=comment, deviation=20)
    cr = c["result"]
    lines.append(f"close ticket {ticket} -> retcode {cr.get('retcode')} {cr.get('comment')!r}, @ {cr.get('price')} vs "
                 f"bid {c['quote']['bid']} ({(c['quote']['bid'] - (cr.get('price') or 0)) / point:+.1f} points worse), "
                 f"{(time.monotonic() - t0) * 1000:.0f} ms")
    left = [p for p in br.positions() if p["magic"] == DEMO_MAGIC]
    lines.append(f"demo-test positions left: {len(left)}")
    return "\n".join(lines)


def run(args) -> None:
    cfg = load_fx_settings()
    s = load_settings()
    data_dir = s.data_dir
    a = args.action
    if a == "bridge":
        if not args.arg:
            raise SystemExit("usage: botterter fx bridge <name>  (names in config/fx.yaml bridges)")
        _bridges(cfg, args.arg)
        setup_logging(s.log_dir, f"fx_bridge_{args.arg}")
        from .bridge import run_bridge
        run_bridge(args.arg, cfg)
    elif a == "collect":
        setup_logging(s.log_dir, "fx_collect")
        from .collect import Collector
        Collector(cfg, data_dir, STATE_DIR).run_forever()
    elif a == "backfill":
        from .client import FxBridge
        from .collect import Collector
        tfs = [t.strip() for t in args.tf.split(",")] if args.tf else list(cfg["bars"]["timeframes"])
        syms = [t.strip() for t in args.symbols.split(",")] if args.symbols else None
        for name in _bridges(cfg, args.bridge):
            # own state dir: the running collector owns state/fx/collect_state.json (overlaps are deduplicated)
            col = Collector(cfg, data_dir, STATE_DIR / "backfill", bridges={name: FxBridge.from_cfg(cfg, name)})
            res = col.backfill(name, tfs, args.days, syms)
            print(f"{name}: {res} bars written")
    elif a == "status":
        print(status_text(cfg, data_dir))
    elif a == "check":
        print(check_text(cfg, data_dir, args.bridge))
    elif a == "symbols":
        print(f"written {symbols_report(cfg, data_dir)}")
    elif a == "demo-test":
        print(demo_test(cfg, args.bridge or next(iter(cfg["bridges"])), args.arg or "EURUSD"))
    elif a == "duka":
        setup_logging(s.log_dir, "fx_duka")
        from . import dukascopy
        insts = [t.strip() for t in args.instruments.split(",")] if args.instruments else None
        t0 = time.monotonic()
        tfs = [t.strip() for t in args.tf.split(",")] if args.tf else ["H1", "M1"]
        for tf, names in duka_passes(cfg, tfs, insts):
            left = args.budget_min - (time.monotonic() - t0) / 60      # one budget for the whole run
            if left <= 0:
                break
            res = dukascopy.update(data_dir, cfg, tf=tf, instruments=names, start=args.start, budget_min=left)
            log.info("dukascopy %s: %s", tf, res)
            print(f"dukascopy {tf}: {res}")
            if res.get("stopped"):
                break
        _xm_history(cfg, data_dir, None)              # XM bars where Dukascopy has none (design review C)
    elif a == "xm-history":
        setup_logging(s.log_dir, "fx_duka")
        syms = [t.strip() for t in args.symbols.split(",")] if getattr(args, "symbols", None) else None
        _xm_history(cfg, data_dir, syms)
    elif a == "engine":
        from .client import FxBridge, FxBridgeError
        from .engine import Engine
        from .settings import load_fx_limits
        lane = args.lane
        name = cfg["lab"]["bridge"] if lane == "lab" else cfg["engine"]["bridge"]
        if not name:
            raise SystemExit("config/fx.yaml " + ("lab.bridge is not set: create the lab's demo account first"
                                                  if lane == "lab" else
                                                  "engine.bridge is not set: name the demo account the engine trades"))
        limits = load_fx_limits()
        setup_logging(s.log_dir, "fx_engine_lab" if lane == "lab" else "fx_engine")
        eng = Engine(cfg, limits, FxBridge.from_cfg(cfg, name), PROJECT_ROOT, lane=lane)
        if args.resume:
            eng.resume()
            print("account stop cleared; the current equity becomes the new start")
        try:
            if args.once:
                if not eng.br.health().get("demo"):
                    raise SystemExit(f"{name} is not on a DEMO account: the engine runs on demo only (stage 3)")
                print(json.dumps(eng.cycle(), default=float))
                print(engine_status_text(lane))
            else:
                eng.run_forever()
        except FxBridgeError as e:
            raise SystemExit(f"engine: {e}") from None
    elif a == "engine-status":
        print(engine_status_text(args.lane))
    elif a == "lab":
        from ..data.query import research_cutoff_ms
        from .lab import evaluate_file, lab_on, report_text
        if not lab_on(cfg):
            raise SystemExit("config/fx.yaml lab.bridge is not set: there is no demo lab")
        print(report_text(evaluate_file(cfg, PROJECT_ROOT), full=research_cutoff_ms() is None), end="")
    elif a == "backtest":
        if not args.arg:
            raise SystemExit("usage: botterter fx backtest strategies/fx/<name>.py [--dry-run]")
        from .gate import run_backtest_cli
        from .settings import load_fx_limits
        print(run_backtest_cli(args.arg, bool(getattr(args, "dry_run", False)), cfg, load_fx_limits(), data_dir))
    elif a == "gold":
        from .gold.cli import run as gold_run
        if args.arg == "worker":
            setup_logging(s.log_dir, "fx_gold_worker")
        gold_run(args, cfg)
    elif a == "jp225":
        from .jp225.cli import run as jp225_run
        jp225_run(args, cfg)
    elif a == "majors":
        from .majors.cli import run as majors_run
        majors_run(args, cfg)
    elif a == "sweep":
        setup_logging(s.log_dir, "fx_sweep")
        from .lab import sync_sweep
        from .sweep import run_sweep
        lab = {}

        def sync(df) -> None:
            try:
                lab.update(sync_sweep(df, cfg, PROJECT_ROOT))
            except Exception as e:  # noqa: BLE001 - the sweep's report is written; the lab's files wait a day
                log.exception("lab sync failed")
                lab["error"] = repr(e)

        p, n, leads = run_sweep(cfg, data_dir, on_cells=sync)
        log.info("fx sweep: %d tests, %d leads -> %s; lab: %s", n, leads, p, lab)
        print(f"{n} tests, {leads} leads -> {p}")
        if lab.get("live") is not None:
            print(f"lab: {lab['live']} sweep strategies live, created {lab['created'] or 'none'}, retired "
                  f"{lab['retired'] or 'none'}, rewritten {lab['rewritten']}")
        elif lab.get("error"):
            print(f"lab sync FAILED (logs/fx_sweep.log): {lab['error']}")


def engine_status_text(lane: str = "main") -> str:
    from ..data.query import research_cutoff_ms
    lab = lane == "lab"
    hide = lab and research_cutoff_ms() is not None     # research sessions: no per-strategy lab results (fx/lab.py)
    p = (STATE_DIR / "lab" if lab else STATE_DIR) / "engine_status.json"
    if not p.exists():
        return f"{'lab ' if lab else ''}engine: no status yet (`botterter fx engine{' --lane lab' if lab else ''}` " \
               "not started)"
    st = json.loads(p.read_text(encoding="utf-8"))
    a = st.get("account") or {}
    ccy = a.get("currency") or ""
    start = st.get("start_equity") or 0
    lines = [f"# FX {'demo lab' if lab else 'engine'} on {st.get('bridge')} (status {_ago(st.get('ts'))})",
             f"equity {a.get('equity', 0):,.0f} {ccy} (start {start:,.0f}; "
             f"{(a.get('equity', 0) / start - 1) * 100 if start else 0:+.1f} %), margin level "
             f"{a.get('margin_level') or 0:,.0f} %, gross target "
             f"{sum(abs(v) for v in (st.get('target_notional') or {}).values()) / (a.get('equity') or 1):.1f}x"
             + (f"  ** ACCOUNT STOP: flat until `botterter fx engine{' --lane lab' if lab else ''} --resume` **"
                if st.get("stopped") else "")]
    lines.append("strategies:")
    for n, b in sorted((st.get("books") or {}).items()):
        if lab:
            size = f"fixed x{b['f']:.2f}"
        else:
            gate = ("FX gate PASS" if b.get("validated") else
                    "FX gate rejected: not traded" if b["status"] == "rejected" else "unvalidated: probe")
            size = f"full Kelly x{b['f']:.2f}"
        lines.append(f"  {n} [{b['tf']}, v{b['version']}] {b['status']}: {size} at vol "
                     f"{b['sigma'] * 100:.1f} %/yr, holding {b.get('conviction', 0):.0%} of it"
                     + ("" if lab else f" (Sharpe used {b['sharpe_used']:.2f}, {gate})")
                     + ("" if hide else f", {b.get('trades') or 0} trades, attributed P&L "
                        f"{b.get('cum_pnl') or 0:,.0f} {ccy}")
                     + (f" - {b['reason']}" if b.get("reason") else ""))
    if hide:
        lines.append("  (research session: the lab's per-strategy results are hidden; reports/fx_lab.md has the "
                     "alarms)")
    tn = st.get("target_notional") or {}
    if tn:
        lines.append("targets: " + ", ".join(f"{k} {st['targets'].get(k, 0):+g} lot ({v / (a.get('equity') or 1):+.1f}x)"
                                             for k, v in sorted(tn.items(), key=lambda kv: -abs(kv[1]))))
    if st.get("paused_after_stop"):
        lines.append(f"paused after a stop-out (flat until the next decision): {sorted(st['paused_after_stop'])}")
    if st.get("mem"):                      # the engine process's memory (memstat.py, 2026-12-20)
        from ..memstat import fmt

        lines.append(f"engine process memory: {fmt(st['mem'])}")
    cal = st.get("calendar") or {}
    if cal:
        if cal.get("state") != "on":
            lines.append(f"economic calendar {cal.get('state')}: the event rule is OFF ({cal.get('file')})")
        else:
            lines.append(f"economic calendar on (written {_ago(cal.get('written_ms'))})")
        if cal.get("hold"):
            lines.append("  release window now, held toward flat: "
                         + ", ".join(f"{s} ({'/'.join(c)})" for s, c in sorted(cal["hold"].items())))
        for r in cal.get("next") or []:
            lines.append(f"  next: {time.strftime('%a %m-%d %H:%M', time.gmtime(r['ts'] / 1000))} UTC {r['currency']} "
                         f"{r['name']} (importance {r['importance']})")
    for e in (st.get("errors") or [])[-5:]:
        lines.append(f"  ! {_ago(e['ts'])}: {e['msg']}")
    return "\n".join(lines)
