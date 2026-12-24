"""One Japanese line per GOLD module for the Discord posts (human request 2026-12-24): strategies/gold/summaries_ja.yaml,
written by the research runs with each new module. Not in the .mqh header: a changed module file is a new version, and
the gated ones must stay as they are."""
from __future__ import annotations

import logging
from pathlib import Path

import yaml

from .settings import paths

log = logging.getLogger(__name__)
FILE = "summaries_ja.yaml"
MAX_LEN = 120
FAMILY_JA = {"gold_breakout": "ブレイクアウト", "gold_reversion": "逆張り", "gold_session": "時間帯", "gold_trend": "順張り",
             "gold_pattern": "値動きの形", "gold_other": "その他"}


def written_summary(name: str, root: Path | None = None) -> str | None:
    """The line of the file, or None. A broken file must not stop a post."""
    try:
        d = yaml.safe_load((paths(root).strategies / FILE).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as e:
        log.warning("%s cannot be read: %s", FILE, e)
        return None
    s = d.get(name) if isinstance(d, dict) else None
    s = " ".join(str(s).split()) if s else ""
    return (s if len(s) <= MAX_LEN else s[:MAX_LEN - 1] + "…") or None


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
