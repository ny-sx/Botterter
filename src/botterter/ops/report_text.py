"""Japanese trade reports for Discord (2026-12-15, human request): every trade message says
which environment it ran in, the profit or loss, and the balance afterwards, in the same layout."""
from __future__ import annotations

import json

ENV_LABEL = {
    "paper": "📝 ペーパー（計算だけ・実際の注文なし）",
    "testnet": "🧪 テストネット（練習用のお金）",
    "mainnet": "💰 本番（実際のお金）",
}
_STATE = "report_equity.json"       # balance at the previous report, per (environment, name); survives restarts


def usd(x: float, digits: int = 2) -> str:
    return f"{'+' if x >= 0 else '-'}${abs(x):,.{digits}f}"


def env_label(env: str) -> str:
    return ENV_LABEL.get(env, f"❓ 不明な環境（{env}）")


def trade_report(env: str, what: str, pnl: float | None, pnl_note: str, balance: float, start: float | None = None,
                 extra: list[str] | None = None) -> str:
    """env: paper | testnet | mainnet. pnl None = unknown (first report after a restart)."""
    lines = [f"{env_label(env)}｜{what}"]
    lines.append(f"損益: {usd(pnl) if pnl is not None else '—'}" + (f"（{pnl_note}）" if pnl_note else ""))
    bal = f"残高: ${balance:,.2f}"
    if start:
        bal += f"（開始時 ${start:,.0f} から {usd(balance - start)}、{balance / start - 1:+.2%}）"
    lines.append(bal)
    return "\n".join(lines + (extra or []))


def previous_balance(key: str, balance: float) -> float | None:
    """The balance stored at the previous report for `key`, then store `balance` for the next one."""
    from .protected import RUNTIME_DIR

    p = RUNTIME_DIR / _STATE
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):     # missing, or not readable by this account (tests, low privilege)
        d = {}
    prev = d.get(key)
    d[key] = balance
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(d, indent=1), encoding="utf-8")
    except OSError:
        pass
    return float(prev) if prev is not None else None
