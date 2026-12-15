"""`botterter eq <action>`: status | update | universe | probe | fundamentals | screen | backtest | registry."""
from __future__ import annotations

import logging

from ..config import load_settings
from ..logging_setup import setup_logging
from .settings import load_moomoo_limits, load_moomoo_settings


NEEDS_OPEND = ("status", "update", "universe", "probe")    # research actions read the lake only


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
            for r in registry().list():
                print(f"{r['name']:<32} {r['family']:<18} {r['status']:<10} {r['last_report'] or ''}")
        elif args.action == "probe":
            if not args.code:
                raise SystemExit("usage: botterter eq probe <JP.xxxx|US.XXX> [--ktype 60m]")
            print(update.probe_text(client, args.code, args.ktype or "60m", mcfg.get("intraday_time_key", "end")))
    finally:
        if client is not None:
            client.close()
