"""Run all scanners once, store new candidates, refresh the agent's inbox digest."""
from __future__ import annotations

import logging
import time

from . import funding_oi, liquidation, market, pump, wallet
from .base import Candidate, ScanContext, Scanner, load_scanner_config
from .store import CandidateStore

log = logging.getLogger(__name__)

ALL_SCANNERS: list[type[Scanner]] = [*funding_oi.SCANNERS, *market.SCANNERS, *wallet.SCANNERS,
                                     *liquidation.SCANNERS, *pump.SCANNERS]


def run_scanners(only: list[str] | None = None, ctx: ScanContext | None = None,
                 cfg: dict | None = None) -> tuple[list[Candidate], dict[str, dict]]:
    cfg = cfg or load_scanner_config()
    ctx = ctx or ScanContext()
    found: list[Candidate] = []
    report: dict[str, dict] = {}
    for cls in ALL_SCANNERS:
        if only and cls.NAME not in only:
            continue
        t0 = time.time()
        try:
            cands = cls(cfg.get(cls.NAME, {})).scan(ctx)
            report[cls.NAME] = {"ok": True, "found": len(cands), "seconds": round(time.time() - t0, 2)}
            found += cands
        except Exception as e:  # one broken scanner must not stop the others
            log.exception("scanner %s failed", cls.NAME)
            report[cls.NAME] = {"ok": False, "error": f"{type(e).__name__}: {e}"[:300],
                                "seconds": round(time.time() - t0, 2)}
    return found, report


ANNOUNCEMENT_MIN_AGE_S = 600     # at most one refresh per 10 minutes, however often scan runs


def refresh_announcements(data_dir=None) -> dict:
    """Incremental Binance / Upbit announcement refresh before the forward ledger runs (never raises), so confirmed
    announcement hypotheses and announcement strategies see a notice within one scan interval."""
    t0 = time.time()
    try:
        from ..config import load_settings
        from ..data.announcements import refresh_known

        n = refresh_known(data_dir or load_settings().data_dir, min_age_s=ANNOUNCEMENT_MIN_AGE_S)
        return {"ok": True, "notices": n, "skipped": n is None, "seconds": round(time.time() - t0, 2)}
    except Exception as e:
        log.warning("announcement refresh failed: %s", e)
        return {"ok": False, "error": f"{type(e).__name__}: {e}"[:300], "seconds": round(time.time() - t0, 2)}


def scan_and_store(only: list[str] | None = None, dry_run: bool = False) -> tuple[list[Candidate], list[Candidate], dict]:
    cfg = load_scanner_config()
    found, report = run_scanners(only, cfg=cfg)
    if dry_run:
        return found, [], report
    store = CandidateStore()
    added = store.add(found, cfg["cooldown_hours"], cfg["rescore_ratio"])
    store.expire()
    store.write_digest()
    report["_announcements"] = refresh_announcements()
    # forward ledger: every hit (before the inbox cooldown) becomes a pre-registered event (never raises)
    from ..discovery.ledger import on_scan

    report["_ledger"] = on_scan(found, cfg)
    return found, added, report
