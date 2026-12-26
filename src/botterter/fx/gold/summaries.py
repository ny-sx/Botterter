"""What a GOLD module does, in Japanese, from two files in strategies/gold/ that the research runs go on with each new
module: summaries_ja.yaml, one line for the posts (human request 2026-12-24), and details_ja.yaml, its idea and rules
for its page in the app (human request 2026-12-25). Not in the .mqh header, which is English: a changed module file is a
new version, and the gated ones must stay as they are."""
from __future__ import annotations

import logging
from pathlib import Path

import yaml

from .settings import paths

log = logging.getLogger(__name__)
FILE = "summaries_ja.yaml"
DETAILS = "details_ja.yaml"
PARTS = ("why", "entry", "exit", "weak")
MAX_LEN = 120
FAMILY_JA = {"gold_breakout": "ブレイクアウト", "gold_reversion": "逆張り", "gold_session": "時間帯", "gold_trend": "順張り",
             "gold_pattern": "値動きの形", "gold_other": "その他"}
_KEPT: dict[Path, tuple[tuple[int, int], object]] = {}      # file -> (its time and size, what it says)


def _parsed(p: Path) -> object:
    try:
        return yaml.safe_load(p.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, yaml.YAMLError) as e:
        log.warning("%s cannot be read: %s", p.name, e)
        return None


def _entry(file: str, name: str, root: Path | None) -> object:
    """What a file says about a module, or None. A broken file must stop neither a post nor a page.

    (2026-12-25) Parsed again only when the file changed: a page of the app asks up to 70 times, and each time took 4 ms
    for 40 modules. The pages run in threads: at worst two of them parse the same file."""
    p = paths(root).strategies / file
    try:
        st = p.stat()
        kept = _KEPT.get(p)
        if kept is None or kept[0] != (st.st_mtime_ns, st.st_size):
            kept = _KEPT[p] = (st.st_mtime_ns, st.st_size), _parsed(p)
    except FileNotFoundError:
        return None
    except OSError as e:
        log.warning("%s cannot be read: %s", file, e)
        return None
    return kept[1].get(name) if isinstance(kept[1], dict) else None


def written_summary(name: str, root: Path | None = None) -> str | None:
    """The line of the file, or None."""
    s = _entry(FILE, name, root)
    s = " ".join(str(s).split()) if s else ""
    return (s if len(s) <= MAX_LEN else s[:MAX_LEN - 1] + "…") or None


def written_details(name: str, root: Path | None = None) -> dict[str, str]:
    """{why, entry, exit, weak} as Markdown, as far as they are written; {} when there is nothing."""
    d = _entry(DETAILS, name, root)
    d = d if isinstance(d, dict) else {"why": d}
    return {k: str(d[k]).strip() for k in PARTS if d.get(k)}


def summary_line(name: str, root: Path | None = None) -> str:
    """The line under a module's name: its summary, else what its header says (timeframe and family)."""
    s = written_summary(name, root)
    if s is None:
        from .mql import LintError, parse_header

        try:
            h = parse_header((paths(root).strategies / f"{name}.mqh").read_text(encoding="utf-8"))
            s = f"{h.get('TIMEFRAME')}：{FAMILY_JA.get(h.get('FAMILY'), 'その他')}（概要は未記入）"
        except (OSError, UnicodeDecodeError, LintError):
            s = "（概要は未記入）"
    return f"📝 {s}"
