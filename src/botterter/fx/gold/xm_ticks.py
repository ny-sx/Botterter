"""Keep XM's own GOLD real ticks (human decision 2026-12-20).

XM's server holds only about five months of real ticks for GOLD# (KIWAMI and Standard alike: both began on
2026-07-13 when checked on 2026-12-20), so older months will most likely disappear from it. The tester terminal
caches what it downloaded in `Bases/<server>/ticks/<symbol>/YYYYMM.tkc`. This step copies those files to
`data/fx_gold_ticks/xm_kiwami/` (with SHA256SUMS) so XM's own history keeps growing on this PC:

- a file is copied when the backup is missing or the terminal's file is larger (a month still being filled, or
  downloaded further). A backup is never replaced by a smaller file and never deleted. The current month is
  copied again at most once a week.
- once a month, when the previous calendar month is in neither place, one ProbeOnly tester run over that month
  makes the terminal download it (at most one try a day).

Nothing here reads the files back: the backups are a record for later (for example a custom symbol of XM's own
older ticks, a human decision when it is needed).
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import time
from datetime import date, timedelta
from pathlib import Path

from .settings import paths

log = logging.getLogger(__name__)

SETTLE_S = 600                  # a file changed in the last 10 minutes may still be written by the terminal
CURRENT_MONTH_EVERY_S = 7 * 86400
FETCH_RETRY_S = 86400
SUMS = "SHA256SUMS"


def backup_dir(root: Path | None = None) -> Path:
    return paths(root).root / "data" / "fx_gold_ticks" / "xm_kiwami"


def source_dirs(g: dict) -> list[Path]:
    from .tester import terminal_dir

    return sorted(d for d in (terminal_dir(g) / "Bases").glob(f"*/ticks/{g['symbol']}") if d.is_dir())


def _state_path(root: Path | None) -> Path:
    return paths(root).state / "xm_ticks.json"


def _state(root: Path | None) -> dict:
    p = _state_path(root)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_state(root: Path | None, st: dict) -> None:
    p = _state_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st, indent=1), encoding="utf-8")


def read_sums(d: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    p = d / SUMS
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if " *" in line:
                h, name = line.split(" *", 1)
                out[name.strip()] = h.strip()
    return out


def _write_sums(d: Path, sums: dict[str, str]) -> None:
    (d / SUMS).write_text("".join(f"{h} *{n}\n" for n, h in sorted(sums.items())), encoding="utf-8")


def _sha(p: Path) -> str:
    import hashlib

    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _month_of(name: str) -> str | None:
    stem = name[:-4] if name.lower().endswith(".tkc") else ""
    return stem if len(stem) == 6 and stem.isdigit() else None


def backup(g: dict, root: Path | None = None, now: float | None = None) -> str:
    now = time.time() if now is None else now
    dst_dir = backup_dir(root)
    dst_dir.mkdir(parents=True, exist_ok=True)
    sums = read_sums(dst_dir)
    this_month = time.strftime("%Y%m", time.localtime(now))
    copied: list[str] = []
    for src_dir in source_dirs(g):
        for src in sorted(src_dir.glob("*.tkc")):
            month = _month_of(src.name)
            if month is None:
                continue
            st = src.stat()
            if now - st.st_mtime < SETTLE_S:
                continue
            dst = dst_dir / src.name
            if dst.exists():
                if st.st_size <= dst.stat().st_size:
                    continue                                  # never replace a backup with a smaller file
                if month >= this_month and now - dst.stat().st_mtime < CURRENT_MONTH_EVERY_S:
                    continue
            tmp = dst.with_suffix(".tkc.part")
            shutil.copyfile(src, tmp)
            h = _sha(tmp)
            if h != _sha(src):
                tmp.unlink(missing_ok=True)
                log.warning("xm ticks: copy of %s changed while copying; next run", src)
                continue
            os.replace(tmp, dst)
            sums[src.name] = h
            copied.append(src.name)
    if copied:
        _write_sums(dst_dir, sums)
    have = sorted(n for n in sums)
    span = f"{have[0][:6]} .. {have[-1][:6]}" if have else "none"
    return (f"XM {g['symbol']} ticks kept: {len(have)} month(s) ({span})"
            + (f"; copied {', '.join(copied)}" if copied else ""))


def previous_month(today: date) -> tuple[date, date]:
    last = today.replace(day=1) - timedelta(days=1)
    return last.replace(day=1), last


def month_to_fetch(g: dict, root: Path | None, today: date) -> tuple[date, date] | None:
    """The previous calendar month when neither the terminal nor the backup holds its file."""
    first, last = previous_month(today)
    real_from = (g.get("history") or {}).get("xm_real_from")
    if real_from and last < date.fromisoformat(str(real_from)):
        return None
    name = f"{first:%Y%m}.tkc"
    if (backup_dir(root) / name).exists() or any((d / name).exists() for d in source_dirs(g)):
        return None
    return first, last


def fetch_month(cfg: dict, g: dict, root: Path | None, first: date, last: date, launcher=None) -> str:
    """One ProbeOnly run of the template over the month, so the tester terminal downloads its real ticks."""
    from .mql import load_module
    from .registry import GoldRegistry
    from .tester import RunSpec, Tester

    m = load_module(paths(root).strategies / "_template.mqh", root, allow_template=True)
    spec = RunSpec("probe", m, m.defaults(), first, last + timedelta(days=1), symbol=str(g["symbol"]))
    res = Tester(cfg, g, root, launcher=launcher).run(spec)
    rec = res.record()
    rec["started"] = time.time()
    with GoldRegistry(root=root) as reg:
        reg.record_run(rec)
    return f"fetched {first:%Y-%m} through probe {spec.run_id}: {res.status} {res.message}".rstrip()


def worker_step(cfg: dict, g: dict, root: Path | None = None, launcher=None, today: date | None = None,
                now: float | None = None) -> list[str]:
    from .tester import TesterBusy, TesterUnavailable

    now = time.time() if now is None else now
    today = today or date.today()
    out: list[str] = []
    if not source_dirs(g) and not Path(g["tester"]["terminal"]).exists():
        return ["no tester terminal here"]
    want = month_to_fetch(g, root, today)
    st = _state(root)
    if want and now - float(st.get("fetch_tried", 0)) >= FETCH_RETRY_S:
        st["fetch_tried"] = now
        _save_state(root, st)
        try:
            out.append(fetch_month(cfg, g, root, *want, launcher=launcher))
        except (TesterBusy, TesterUnavailable) as e:
            st["fetch_tried"] = 0                         # not a real try: again next run
            _save_state(root, st)
            out.append(f"{want[0]:%Y-%m} fetch waits ({e})")
    out.append(backup(g, root, now=now))
    return out
