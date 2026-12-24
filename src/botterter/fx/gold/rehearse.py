"""A rehearsal of the real account (human decision 2026-12-24): before money is deposited, the live lane runs on a demo
account, with open positions.

`botterter fx gold live --rehearse` (a human, on the PC, with the live MT5 logged in to a demo account of its own)
builds every version of the forward demo into the live terminal, with the live code and BOTTERTER_GOLD_REHEARSE
(Framework.mqh): on a real account, or on the forward demo's, that build does nothing. While it is on, the live lane
(live.py, the Discord panel, the watch, the results) works from books of its own in state/fx/gold/rehearsal: a copy of
the registry in which these versions are approved, with its own approvals journal, live build and daily records. The
real registry is only read.

`--rehearse --off` ends it, once the terminal is logged in to the real account again: the demo account's files and what
was set on Discord are cleared, and the real live host is built again.
"""
from __future__ import annotations

import hashlib
import json
import logging
import shutil
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from ...fsutil import read_json, write_json
from .forward import ACTIVE
from .gate import GoldRefused, research_lock_held, research_session
from .mql import load_pinned
from .registry import GoldRegistry
from .settings import LIMIT_KEYS, limits_hash, load_gold_limits, paths
from .tester import TesterLock

log = logging.getLogger(__name__)
MARK = "on.json"                 # {started, events_from, modules, limits}: the rehearsal is on while it exists
BUILD_MAX_S = 900                # a build and a restart take less: an older lock is a leftover
BUSY_WAIT_S = 300


# ------------------------------------------------------------------ whose books
def folder(root: Path | None = None) -> Path:
    """A project root of its own: state/ and the approvals journal below it."""
    return paths(root).state / "rehearsal"


def running(root: Path | None = None) -> dict | None:
    return read_json(folder(root) / MARK) or None


def books(root: Path | None = None) -> Path | None:
    """The root whose registry, live build and daily records the live lane uses now."""
    return folder(root) if running(root) else root


def prefix(root: Path | None = None) -> str:
    """How the ids of the live host's builds start (its trades and skips carry them)."""
    return "rehearse-" if running(root) else "live-"


def limits(root: Path | None = None) -> tuple[dict, str]:
    """The live host's money rules and their hash: the yaml's, in a rehearsal with the ones it tries out."""
    lim, h = load_gold_limits(root), limits_hash(root)
    over = (running(root) or {}).get("limits")
    if not over:
        return lim, h
    return {**lim, **over}, hashlib.sha256((h + json.dumps(over, sort_keys=True)).encode()).hexdigest()[:12]


@contextmanager
def alone(root: Path | None = None, wait_s: float = 5.0) -> Iterator[bool]:
    """One process at a time builds the live host, writes its records or changes the books. False: another one does."""
    lock = TesterLock(paths(root).state / "live.lock", BUILD_MAX_S)
    got = lock.acquire(wait_s, poll_s=1.0)
    try:
        yield got
    finally:
        lock.release()


# ------------------------------------------------------------------ start and end (a human, on the PC)
def check_limits(raw: dict | None) -> dict:
    """The live_* rules a rehearsal tries out with other values, e.g. a small weekly loss to see the halt."""
    out = {}
    for k, v in (raw or {}).items():
        if k not in LIMIT_KEYS or not k.startswith("live_"):
            raise GoldRefused(f"リハーサルで変えられるのは live_ で始まる上限だけです: {k}")
        lo, hi, integer = LIMIT_KEYS[k]
        if not lo <= float(v) <= hi:
            raise GoldRefused(f"{k} は {lo:g}〜{hi:g} にしてください")
        out[k] = int(v) if integer else float(v)
    return out


def _open_books(root: Path | None) -> dict:
    d = folder(root)
    if d.exists():
        shutil.rmtree(d)                     # the last rehearsal's
    with GoldRegistry(root=root) as real:
        names = [nv for nv in real.slots().values() if real.status(*nv) in ACTIVE]
        if not names:
            raise GoldRefused("フォワードのデモで動いているモジュールがありません")
        paths(d).state.mkdir(parents=True)
        copy = sqlite3.connect(paths(d).registry)
        try:
            real.db.backup(copy)
        finally:
            copy.close()
    with GoldRegistry(root=d) as reg:
        for name, version in names:
            reg.approve(name, version, "approve", "rehearsal", load_pinned(name, version, root).sha256)
        return {"started": time.time(), "events_from": reg.max_id("forward_events"), "modules": len(names)}


def _status(g: dict) -> dict | None:
    """The live host's status file, None when the EA does not write it now."""
    from .live import live_status, status_age_min

    s = live_status(g)
    age = status_age_min(s)
    return s if age is not None and age <= float(g["live"]["stale_min"]) else None


def start(cfg: dict, g: dict, root: Path | None = None, raw_limits: dict | None = None, **build) -> str:
    """Begin a rehearsal, or build a running one again with other limits (its books and modules stay)."""
    from .control import position_count
    from .live import build_host, live_state_path, live_terminal

    if research_session():
        raise GoldRefused("the live host is never built in research sessions")
    if live_terminal(g) is None:
        raise GoldRefused("no gold.live.terminal configured")
    if research_lock_held(root):
        raise GoldRefused("GOLD の研究が動いています。終わってから、もう一度実行してください")
    over = check_limits(raw_limits)
    s = _status(g)
    if s is not None and s.get("trade_mode") == "real" and position_count(s):
        raise GoldRefused(f"本番口座に建玉が {position_count(s)} 件あります。先に「本番を全停止」で閉じてください")
    with alone(root, BUSY_WAIT_S) as ok:
        if not ok:
            raise GoldRefused("別の処理が本番ホストを作っています。数分後に、もう一度実行してください")
        mark = running(root) or _open_books(root)
        write_json(folder(root) / MARK, {**mark, "limits": over})
        text = build_host(cfg, g, root, force=True, **build)
        if not live_state_path(root).exists():
            (folder(root) / MARK).unlink()
            raise GoldRefused(f"リハーサルを始められませんでした: {text}")
    where = "" if s is None or s.get("trade_mode") == "demo" else (
        "\n⚠ 本番用 MT5 は、まだデモ口座ではありません。リハーサル用のデモ口座（フォワード用とは別のもの）にログインすると"
        "動き出します。実口座では何もしません。")
    tried = "、".join(f"{k} = {v:g}" for k, v in over.items())
    return (f"リハーサル中です（モジュール {mark['modules']} 本{'、試す上限 ' + tried if tried else ''}）。\n{text}{where}\n"
            "終わるときは、本番用 MT5 を本番口座にログインし直してから `botterter fx gold live --rehearse --off`。")


def _clear_demo(g: dict) -> None:
    """The files of the rehearsal's demo account: its halt, baselines and positions. Its trade log stays."""
    from .live import host_dir, read_statuses

    d = host_dir(g)
    for s in read_statuses(g, "live"):
        login = s.get("login", "")
        if not s.get("build", "").startswith("rehearse-") or s.get("trade_mode") != "demo" or not login.isdigit():
            continue
        files = [d / f"{x}_{login}.txt" for x in ("status", "halt", "peak", "resume")]
        for f in files + [d / f"host_{login}_start.txt", *d.glob(f"pos_{login}_*.txt")]:
            f.unlink(missing_ok=True)


def end(cfg: dict, g: dict, root: Path | None = None, force: bool = False, **build) -> str:
    """End the rehearsal and build the real live host again. force: also while the terminal is on the demo account."""
    from . import control as C
    from .live import build_host, live_state_path

    if research_session():
        raise GoldRefused("the live host is never built in research sessions")
    if running(root) is None:
        raise GoldRefused("リハーサルは動いていません")
    s = _status(g)
    if not force and s is not None and s.get("trade_mode") != "real":
        raise GoldRefused("先に、本番用 MT5 を本番口座にログインし直してください（リハーサルのビルドは、そこでは何もしません）。"
                          "本番のビルドは、ログイン中の口座がデモでも取引するためです")
    with alone(root, BUSY_WAIT_S) as ok:
        if not ok:
            raise GoldRefused("別の処理が本番ホストを作っています。数分後に、もう一度実行してください")
        (folder(root) / MARK).unlink()
        _clear_demo(g)
        C.clear(g)
        sp = live_state_path(root)
        if sp.exists():                      # its .ex5 was replaced: built again, also with the same modules
            write_json(sp, {**read_json(sp), "build_hash": "", "ts": time.time()})
        text = build_host(cfg, g, root, force=True, **build)
    log.warning("gold live: the rehearsal is over: %s", text)
    return ("リハーサルを終えました。Discord で登録した休み・イベントも消しました。\n"
            f"{text}\n「全停止」が入っていれば、そのまま残っています（操作パネルで確認してください）。")
