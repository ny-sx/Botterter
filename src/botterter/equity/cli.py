"""`botterter eq <action>`: status | update | universe | probe."""
from __future__ import annotations

from ..config import load_settings
from .settings import load_moomoo_limits, load_moomoo_settings


def run(args) -> None:
    from . import update

    mcfg = load_moomoo_settings()
    limits = load_moomoo_limits()
    data_dir = load_settings().data_dir
    client = None
    try:
        from .client import MoomooError, MoomooQuote
        try:
            client = MoomooQuote(mcfg["opend"]["host"], mcfg["opend"]["port"])
        except MoomooError as e:
            if args.action != "status":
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
            print(f"symbols {res['symbols']}, rows {res['rows']}, errors {len(res['errors'])}")
            for e in res["errors"][:20]:
                print("  !", e)
        elif args.action == "probe":
            if not args.code:
                raise SystemExit("usage: botterter eq probe <JP.xxxx|US.XXX> [--ktype 60m]")
            print(update.probe_text(client, args.code, args.ktype or "60m", mcfg.get("intraday_time_key", "end")))
    finally:
        if client is not None:
            client.close()
