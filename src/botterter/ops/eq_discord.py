"""Equity (moomoo) approval buttons, posted in the equity Discord channel only (2026-12-15).

Buttons (custom_id = "<action>:<strategy>"):
  eqpilot   paper -> live_small: the human approves trading the strategy for real at pilot size. The approval pins
            the code hash of the file that is running now (strategies/eq/<name>.py) and its params. Refused when
            that file is not the version that passed the gate or the latest independent review is a reject
            (approval_blockers, 2026-12-17).
  eqdecline keep it on paper; it is not asked again (the human can approve later with a new gate run).
  eqfull    live_small -> live (full size), same code and params as the pilot approval.
  eqstop    live_small / live -> retired: the runtime flattens it at the next execution.
The decision logic is here (testable); discord_bot.py only renders the buttons and calls handle().
"""
from __future__ import annotations

import json
from pathlib import Path

from . import protected as P

EQ_ACTIONS = ("eqpilot", "eqdecline", "eqfull", "eqstop")
BUTTONS = {
    "eq_approval": [("本番（少額）で開始", "eqpilot", "success"), ("見送る", "eqdecline", "secondary")],
    "eq_full": [("フルサイズへ", "eqfull", "success"), ("停止して決済", "eqstop", "danger")],
    "eq_live": [("停止して決済", "eqstop", "danger")],
}


def current_hash(path: str, root: Path | None = None) -> str:
    from ..equity.gate import strategy_path
    from ..strategy import file_hash

    return file_hash(strategy_path(path, root).read_bytes())


def approval_blockers(name: str, row, reg, root: Path | None = None) -> list[str]:
    """Why the strategy may not be approved (2026-12-17, the HL rules): the file must be the exact version that passed
    the equity gate, and the latest independent review must not be a reject. Forward-watch leads (eq_lead) have no
    gate run by design; only the review rule applies to them."""
    from ..agent.review import latest_review
    from .eq_monitor import latest_oos

    why = []
    if row["family"] != "eq_lead":
        oos = latest_oos(reg, name)
        h = current_hash(row["path"], root)
        if not oos:
            why.append("合格した gate の記録がありません")
        elif oos.get("code_hash") and oos["code_hash"] != h:
            why.append(f"gate に合格した後でファイルが変わりました（{oos['code_hash']} → {h}）")
        elif not oos.get("code_hash"):
            why.append("合格した gate の記録にコードのハッシュがありません（gate を再実行してください）")
    rv = latest_review(name, "eq", (root / "state" / "reviews.jsonl") if root else None)
    if rv is not None and rv.get("verdict") == "reject":
        why.append("最新の独立レビューが reject です")
    return why


def handle(action: str, name: str, user_id: int, reg, limits, approvals_path: Path | None = None,
           root: Path | None = None) -> tuple[str, str | None]:
    """(reply text, follow-up button set or None)."""
    row = reg.get(name)
    if row is None:
        return f"{name} は株のレジストリにありません", None
    status = row["status"]
    params = json.loads(row["params_json"] or "{}")
    key = P.EQ_PREFIX + name
    if action == "eqpilot":
        if status != "paper":
            return f"{name} は現在 {status} です（paper のときだけ承認できます）", None
        why = approval_blockers(name, row, reg, root)
        if why:
            return f"⛔ {name} は承認できません: {'; '.join(why)}", None
        h = current_hash(row["path"], root)
        P.record_approval(key, "eq_pilot", user_id, h, params, approvals_path)
        reg.transition(name, "live_small", "human", f"pilot approved on Discord by {user_id} (code {h})")
        note = ("" if (limits.trading_enabled and limits.trd_env == "REAL") else
                "\n⚠ まだ発注しません: config/moomoo_risk_limits.yaml を trading_enabled: true / trd_env: REAL "
                "にすると、次の執行から本番口座で動きます。")
        return (f"✅ <@{user_id}> が **{name}** を少額本番で承認しました（コード {h}、"
                f"割当額 x {limits.rt('pilot_fraction'):g}）。{note}", "eq_live")
    if action == "eqdecline":
        P.record_approval(key, "eq_decline", user_id, None, None, approvals_path)
        return f"⏸ <@{user_id}> が **{name}** の本番を見送りました（paper は続けます）", None
    if action == "eqfull":
        if status != "live_small":
            return f"{name} は現在 {status} です（少額本番のときだけフルサイズにできます）", None
        prev = P.eq_approvals(approvals_path).get(name)
        if prev is None:
            return f"{name} の承認記録が見つかりません", None
        P.record_approval(key, "eq_full", user_id, prev.get("code_hash"), prev.get("params"), approvals_path)
        reg.transition(name, "live", "human", f"full size approved on Discord by {user_id}")
        return f"✅ <@{user_id}> が **{name}** をフルサイズにしました", "eq_live"
    if action == "eqstop":
        if status not in ("live_small", "live"):
            return f"{name} は現在 {status} です", None
        P.record_approval(key, "eq_stop", user_id, None, None, approvals_path)
        reg.transition(name, "retired", "monitor", f"stopped on Discord by {user_id}")
        return f"🛑 <@{user_id}> が **{name}** を停止しました。次の執行で決済します", None
    return f"unknown action {action}", None
