"""The records of the AI trader: one append-only, encrypted line (vault.py) per slot, close and lesson. The open position is always worked out
from them and the collected quotes, so a crash or a restart loses nothing and nothing happens twice."""
from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from ...fsutil import read_json, write_json
from . import clock, vault

ANSWERED = ("entry", "pass", "hold", "close", "tighten")
ACTED = {*ANSWERED, "blocked"}      # the slot was used as meant
LOCK_MAX_S = 20 * 60


def read(path: Path) -> list[dict]:
    """Every line; a last line cut off by a power failure is left out, any other broken line is an error."""
    if not path.exists():
        return []
    lines = path.read_bytes().split(b"\n")[:-1]        # what follows the last line end was cut off while writing
    out = []
    for n, line in enumerate(lines):
        try:
            out.append(json.loads(vault.unseal(path.parent, line)))
        except ValueError as e:
            raise ValueError(f"{path}: line {n + 1} is broken ({e})") from None
    return out


def append(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = path.read_bytes() if path.exists() else b""
    if raw and raw[-1:] != b"\n":                      # a power failure cut the last line off: read() never counted it
        with open(path, "r+b") as f:
            f.truncate(raw.rfind(b"\n") + 1)
    line = vault.seal(path.parent, json.dumps(row, ensure_ascii=False), new=not raw)
    with open(path, "ab") as f:
        f.write(line + b"\n")
        f.flush()
        os.fsync(f.fileno())


def read_looks(path: Path) -> dict:
    """The looks taken so far and the verdict; {} before the first one."""
    d = read_json(path)
    return json.loads(vault.unseal(path.parent, d["sealed"].encode("ascii"))) if d else {}


def write_looks(path: Path, looks: dict) -> None:
    """Encrypted like the records: they tell whether gold's buys or sells paid in the newest months."""
    text = json.dumps(looks, ensure_ascii=False, default=float)
    write_json(path, {"sealed": vault.seal(path.parent, text, new=not (path.parent / "events.jsonl").exists()).decode("ascii")})


@contextmanager
def lock(path: Path) -> Iterator[bool]:
    """True for the one run that may work; a lock older than 20 minutes is left over from a crash."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and time.time() - path.stat().st_mtime > LOCK_MAX_S:
        path.unlink(missing_ok=True)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        yield False
        return
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield True
    finally:
        path.unlink(missing_ok=True)


def slots(events: list[dict]) -> list[dict]:
    return [e for e in events if e["type"] == "slot"]


def closed(events: list[dict]) -> list[dict]:
    """In the order of the exits: the order in which the judge counts them."""
    return sorted((e for e in events if e["type"] == "closed"), key=lambda e: (e["exit_ts"], e["id"]))


def open_order(events: list[dict]) -> dict | None:
    """The entry that has neither closed nor turned out void, with what was decided about it since."""
    over = {e["id"] for e in events if e["type"] in ("closed", "void")}
    entry = next((e for e in reversed(slots(events)) if e["outcome"] == "entry" and e["slot"] not in over), None)
    if entry is None:
        return None
    acts = [{"at": e["answered"], "do": e["outcome"], **({"stop": e["answer"]["new_stop"]} if e["outcome"] == "tighten" else {})}
            for e in slots(events) if e["slot"] > entry["slot"] and e["outcome"] in ("close", "tighten")]
    return {"id": entry["slot"], "side": 1 if entry["answer"]["action"] == "buy" else -1, "at": entry["answered"],
            "stop": entry["answer"]["stop"], "target": entry["answer"]["target"], "reason": entry["answer"]["reason"],
            "wrong_if": entry["answer"]["wrong_if"], "atr": entry["atr"], "actions": acts}


def health(events: list[dict], now_ms: int, c: dict, idle_slots: int = 3) -> str | None:
    """Why a human should look, or None: the last `idle_slots` slots passed without the AI trader doing its work."""
    s = slots(events)
    begin = s[0]["slot"] - 1 if s else clock.count_start(c)         # no record at all: from the first counted day
    end = clock.end_of_count([e["exit_ts"] for e in closed(events)], now_ms, c)
    if now_ms >= end:
        return None
    due = clock.slots_between(begin, now_ms - 15 * clock.MIN_MS, c)[-idle_slots:]
    done = {e["slot"]: e for e in s}
    bad = [x for x in due if x not in done or done[x]["outcome"] not in ACTED]
    if len(due) < idle_slots or len(bad) < len(due):
        return None
    last = next((done[x].get("why") for x in reversed(bad) if x in done), None)
    return last or "the scheduled task does not run"


def summary(events: list[dict]) -> dict:
    """Counts only: how the trades went is not shown before a look (wiki/fx_gold/prereg_20261229_ai_trader.md)."""
    out: dict[str, int] = {}
    for e in slots(events):
        out[e["outcome"]] = out.get(e["outcome"], 0) + 1
    return {"slots": len(slots(events)), **dict(sorted(out.items())), "closed_trades": len(closed(events)),
            "void_entries": sum(e["type"] == "void" for e in events), "lessons": sum(e["type"] == "lessons" for e in events),
            "cost_usd": round(sum(e.get("cost") or 0 for e in events), 2)}
