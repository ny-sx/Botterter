"""`botterter eq <action>`: status | update | universe | probe."""
from __future__ import annotations

import logging

from ..config import load_settings
from ..logging_setup import setup_logging
from .settings import load_moomoo_limits, load_moomoo_settings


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
            client = MoomooQuote(mcfg["opend"]["host"], mcfg["opend"]["port"])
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
        elif args.action == "probe":
            if not args.code:
                raise SystemExit("usage: botterter eq probe <JP.xxxx|US.XXX> [--ktype 60m]")
            print(update.probe_text(client, args.code, args.ktype or "60m", mcfg.get("intraday_time_key", "end")))
    finally:
        if client is not None:
            client.close()
