"""`botterter eq <action>`: status | update | universe | probe | fundamentals | screen | backtest | registry."""
from __future__ import annotations

import logging

from ..config import load_settings
from ..logging_setup import setup_logging
from .settings import load_moomoo_limits, load_moomoo_settings


NEEDS_OPEND = ("status", "update", "universe", "probe", "readjust")    # research actions read the lake only
# broker-check opens its own trade connection (read-only queries)


def run(args) -> None:
    from . import update

    mcfg = load_moomoo_settings()
    limits = load_moomoo_limits()
    s = load_settings()
    data_dir = s.data_dir
    log = logging.getLogger("botterter.equity")
    if args.action in ("update", "universe"):        # the daily task (scripts/install_eq_task.ps1) logs to logs/eq.log
        setup_logging(s.log_dir, "eq")
    client = None
    try:
        from .client import MoomooError, MoomooQuote
        try:
            client = MoomooQuote(mcfg["opend"]["host"], mcfg["opend"]["port"]) if args.action in NEEDS_OPEND else None
        except MoomooError as e:
            if args.action != "status":
                log.error("%s", e)
                raise SystemExit(str(e))
            print(f"(OpenD unavailable: {e})")
        if args.action == "status":
            print(update.status_text(data_dir, mcfg, limits, client))
        elif args.action in ("update", "universe"):
            syms = [s.strip() for s in args.symbols.split(",")] if args.symbols else None
            kts = [k.strip() for k in args.ktype.split(",")] if args.ktype else None
            if args.action == "universe":
                res = update.run_update(client, data_dir, mcfg, symbols=[], refresh_universe=True)
            else:
                res = update.run_update(client, data_dir, mcfg, symbols=syms, ktypes=kts)
            log.info("eq %s: symbols %d, rows %s, errors %d", args.action, res["symbols"], res["rows"],
                     len(res["errors"]))
            for e in res["errors"][:20]:
                log.warning("eq %s: %s", args.action, e)
            n_k = max(1, len(res["rows"]))
            if res["symbols"] and len(res["errors"]) >= res["symbols"] * n_k:
                raise SystemExit(2)                     # every request failed (OpenD logged out?): mark the task failed
        elif args.action == "readjust":              # refetch corporate actions, recompute every stored factor
            from . import adjust, universe as uni
            sel = uni.load_selected(data_dir)
            codes = ([c.strip() for c in args.symbols.split(",")] if args.symbols
                     else sorted(c for c, v in sel.items() if v.get("active", True)))
            changed, errs = adjust.refresh(client, data_dir, codes)
            res = adjust.readjust(data_dir, codes)
            print(f"readjust: events of {len(codes)} symbols fetched ({len(changed)} changed, {len(errs)} errors); "
                  f"factors recomputed for {res['symbols']}, {res['intraday_files']} intraday files rewritten, "
                  f"skipped {res['skipped'][:10]}")
            for e in errs[:10]:
                print("  ", e)
        elif args.action == "fundamentals":           # SEC EDGAR only: no OpenD needed
            from . import fundamentals, universe as uni
            sel = uni.load_selected(data_dir)
            codes = ([c.strip() for c in args.symbols.split(",")] if args.symbols
                     else sorted(c for c, v in sel.items() if v.get("active", True)))
            res = fundamentals.update(data_dir, codes, mcfg.get("fundamentals") or {})
            print(f"fundamentals: {res['symbols']} US symbols, {res['facts_fetched']} fact files fetched, "
                  f"{len(res['errors'])} errors")
            for e in res["errors"][:10]:
                print("  ", e)
            from . import guidance
            try:
                print(f"guidance: {guidance.daily(data_dir, mcfg.get('guidance') or {})}")
            except Exception as e:  # noqa: BLE001 - text data must not fail the fundamentals task
                print(f"guidance: failed: {e!r}")
        elif args.action == "broker-check":          # read-only: accounts, balances, max quantities; no orders
            from .broker import MoomooBroker
            code = args.code or "US.SPY"
            for env in ("SIMULATE", "REAL"):
                try:
                    b = MoomooBroker(env, mcfg["opend"]["host"], mcfg["opend"]["port"], jp_acc_type=limits.jp_acc_type,
                                     read_only=True, remark_prefix=limits.order_remark_prefix)
                except Exception as e:  # noqa: BLE001
                    print(f"{env}: {e}")
                    continue
                try:
                    info = b.account_info()
                    print(f"{env} account ...{str(b.acc_id)[-4:]}: power {info['power']}, short power "
                          f"{info['max_power_short']}, assets {info['total_assets']}, cash {info['cash']}, "
                          f"risk {info['risk_status']}")
                    print(f"  positions: {b.net_positions() or 'none'}")
                    from .client import MoomooQuote
                    q = MoomooQuote(mcfg["opend"]["host"], mcfg["opend"]["port"])
                    px = float(q.snapshots([code])["last_price"].iloc[0])
                    q.close()
                    print(f"  {code} @ {px}: {b.max_qty(code, px)}")
                finally:
                    b.close()
        elif args.action == "sim-test":              # SIMULATE (play money) only: buy 1 share, then sell it
            import time as _t
            from .broker import MoomooBroker
            from .client import MoomooQuote
            from .execution import limit_price
            code = args.code or "US.SPY"
            b = MoomooBroker("SIMULATE", mcfg["opend"]["host"], mcfg["opend"]["port"],
                             remark_prefix=limits.order_remark_prefix)
            q = MoomooQuote(mcfg["opend"]["host"], mcfg["opend"]["port"])
            try:
                session = "ETH" if getattr(args, "ext", False) else "RTH"
                for side in ("BUY", "SELL"):
                    s = q.snapshots([code]).iloc[0]
                    quote = {"bid": s["bid_price"], "ask": s["ask_price"], "last": s["last_price"]}
                    if session == "ETH":        # extended hours: the session's last trade (pre or after)
                        last = next((float(s[k]) for k in ("pre_price", "after_price") if s.get(k) and s[k] > 0), None)
                        if last:
                            quote = {"bid": 0, "ask": 0, "last": last}
                    px = limit_price(side, quote, 50 if session == "ETH" else 20)
                    oid = b.place(code, side, 1, px, f"{limits.order_remark_prefix}:simtest", session=session)
                    for _ in range(12):
                        st = b.order(oid)
                        if st.done:
                            break
                        _t.sleep(5)
                    if not st.done:
                        b.cancel(oid)
                        st = b.order(oid)
                    print(f"SIMULATE {side} {code} x1 @ {px} ({session}): {st.status}, dealt {st.dealt_qty} @ "
                          f"{st.dealt_avg_price}")
                    if not st.dealt_qty:
                        print("not filled (market closed?): stopping")
                        break
                print(f"SIMULATE positions now: {b.net_positions() or 'none'}")
            finally:
                q.close()
                b.close()
        elif args.action == "factors":               # the factor sweep on explore data (reports/eq_factors.md)
            from . import sweep
            res = sweep.run(mcfg)
            p = sweep.write(res)
            n = sum(1 for r in res["rows"] if sweep.is_candidate(r))
            print(f"{res['tests']} tests on {res['window'][0]} .. {res['window'][1]} in {res['seconds']} s: "
                  f"{n} candidates -> {p}")
        elif args.action == "signals":               # what the running equity strategies want now (prints only)
            from .data import EqMarketData
            from .gate import registry
            from .signals import RUN_STATUSES, compute
            md = EqMarketData.load(respect_cutoff=False)
            dv = float((mcfg.get("gate") or {}).get("min_day_dollar_volume", 2e7))
            rows = [r for r in registry().list() if r["status"] in RUN_STATUSES]
            if not rows:
                print("no equity strategy is in paper / live")
            for r in rows:
                import json as _json
                day, w, h, point, exit_ = compute(r["path"], _json.loads(r["params_json"] or "{}"), md, dv)
                print(f"{r['name']} ({r['status']}, code {h}, execution {point}) asof {day}: {w}")
        elif args.action == "paper":                 # the paper (SIMULATE) ledger
            from ..config import PROJECT_ROOT
            from .ledger import EqLedger
            p = PROJECT_ROOT / "state" / "eq_paper.sqlite"
            if not p.exists():
                print("no equity paper ledger yet")
            else:
                led = EqLedger(p)
                for n in led.strategies():
                    d = led.days(n)
                    print(f"{n}: {len(d)} days, positions {led.positions(n)}"
                          + (f", last {d[-1]['day']} equity {d[-1]['equity_usd']:.2f} USD pnl {d[-1]['pnl_usd']:+.2f}"
                             if d else ""))
        elif args.action == "backtest":
            if not args.code:
                raise SystemExit("usage: botterter eq backtest strategies/eq/<name>.py [--dry-run]")
            from .gate import run_backtest_cli
            print(run_backtest_cli(args.code, args.dry_run, mcfg, limits))
        elif args.action == "screen":
            from . import screen
            if args.status or not args.code:
                print(screen.status_text())
            elif args.confirm:
                print(screen.confirm(args.code, mcfg)[0])
            else:
                print(screen.explore(args.code, mcfg)[0])
        elif args.action == "registry":
            from .gate import registry
            reg = registry()
            for r in reg.list():
                print(f"{r['name']:<32} {r['family']:<18} {r['status']:<10} {r['last_report'] or ''}"
                      + ("  NOT JUDGED: the re-validation ended in an error, run the gate again"
                         if reg.not_judged(r["name"]) else ""))
        elif args.action == "probe":
            if not args.code:
                raise SystemExit("usage: botterter eq probe <JP.xxxx|US.XXX> [--ktype 60m]")
            print(update.probe_text(client, args.code, args.ktype or "60m", mcfg.get("intraday_time_key", "end")))
    finally:
        if client is not None:
            client.close()
