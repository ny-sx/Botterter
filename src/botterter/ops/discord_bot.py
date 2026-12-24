"""Discord: alerts, daily reports, approval buttons, kill switch. Runs inside the ops service."""
from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path

import discord
from discord import app_commands

from ..config import PROJECT_ROOT, load_settings
from ..pipeline.registry import Registry
from .alerts import Throttle, is_transient
from .protected import KillSwitch, record_approval


def approval_blockers(strategy: str, path: str) -> str | list[str]:
    """The code hash to pin if the strategy may be approved, else the reasons it may not.
    Reads the file's bytes only (never executes it). The file must be the exact version that passed the gate,
    and the latest independent review must not be a reject."""
    from ..agent.review import latest_review
    from ..strategy import file_hash, strategy_file
    from .live import strategy_gate_oos

    why = []
    try:
        code_hash = file_hash(strategy_file(path).read_bytes())
    except (OSError, PermissionError) as e:
        return [f"strategy file: {e}"]
    oos = strategy_gate_oos(strategy) or {}
    if not oos:
        why.append("no passing gate run")
    elif oos.get("code_hash") and oos["code_hash"] != code_hash:
        why.append(f"file changed since the passing gate run ({oos['code_hash']} -> {code_hash})")
    elif not oos.get("code_hash"):
        why.append("passing gate run has no code hash (before 2026-12-07): re-run the gate")
    rv = latest_review(strategy)
    if rv is not None and rv.get("verdict") == "reject":
        why.append("latest independent review is reject")
    return why or code_hash

log = logging.getLogger(__name__)
MAX_MSG = 1900


def chunks(text: str, n: int = MAX_MSG) -> list[str]:
    out, cur = [], ""
    for line in text.splitlines(keepends=True):
        if len(cur) + len(line) > n:
            out.append(cur)
            cur = ""
        cur += line[:n]
    if cur.strip():
        out.append(cur)
    return out or [""]


class ApprovalView(discord.ui.View):
    """Persistent buttons (survive restarts thanks to fixed custom_ids)."""

    def __init__(self, bot: OpsBot, strategy: str):
        super().__init__(timeout=None)
        self.bot = bot
        approve = discord.ui.Button(label=f"Approve {strategy} → live_small", style=discord.ButtonStyle.success,
                                    custom_id=f"approve:{strategy}")
        reject = discord.ui.Button(label="Reject", style=discord.ButtonStyle.danger, custom_id=f"reject:{strategy}")
        approve.callback = self._cb
        reject.callback = self._cb
        self.add_item(approve)
        self.add_item(reject)

    async def _cb(self, interaction: discord.Interaction) -> None:
        await self.bot.handle_button(interaction)


class PilotView(discord.ui.View):
    """Start a pilot (live at a small size in parallel with paper) or skip it."""

    def __init__(self, bot: OpsBot, strategy: str):
        super().__init__(timeout=None)
        self.bot = bot
        go = discord.ui.Button(label=f"Start pilot {strategy}", style=discord.ButtonStyle.success,
                               custom_id=f"pilot:{strategy}")
        skip = discord.ui.Button(label="Skip (paper only)", style=discord.ButtonStyle.secondary,
                                 custom_id=f"pilotskip:{strategy}")
        go.callback = self._cb
        skip.callback = self._cb
        self.add_item(go)
        self.add_item(skip)

    async def _cb(self, interaction: discord.Interaction) -> None:
        await self.bot.handle_button(interaction)


class PilotStopView(discord.ui.View):
    def __init__(self, bot: OpsBot, strategy: str):
        super().__init__(timeout=None)
        self.bot = bot
        stop = discord.ui.Button(label=f"Stop pilot {strategy}", style=discord.ButtonStyle.danger,
                                 custom_id=f"pilotstop:{strategy}")
        stop.callback = self._cb
        self.add_item(stop)

    async def _cb(self, interaction: discord.Interaction) -> None:
        await self.bot.handle_button(interaction)


class FastLaneView(discord.ui.View):
    """Fast lane (ops/fastlane.py): start a fast bot (live, small, under the lane's loss budget) or decline."""

    def __init__(self, bot: OpsBot, name: str):
        super().__init__(timeout=None)
        self.bot = bot
        go = discord.ui.Button(label=f"Start fast lane {name}", style=discord.ButtonStyle.success,
                               custom_id=f"fastgo:{name}")
        no = discord.ui.Button(label="Decline", style=discord.ButtonStyle.secondary, custom_id=f"fastno:{name}")
        go.callback = self._cb
        no.callback = self._cb
        self.add_item(go)
        self.add_item(no)

    async def _cb(self, interaction: discord.Interaction) -> None:
        await self.bot.handle_button(interaction)


class FastStopView(discord.ui.View):
    def __init__(self, bot: OpsBot, name: str):
        super().__init__(timeout=None)
        self.bot = bot
        stop = discord.ui.Button(label=f"Stop fast lane {name}", style=discord.ButtonStyle.danger,
                                 custom_id=f"faststop:{name}")
        stop.callback = self._cb
        self.add_item(stop)

    async def _cb(self, interaction: discord.Interaction) -> None:
        await self.bot.handle_button(interaction)


class ReviewView(discord.ui.View):
    """Continue / retire buttons for a live strategy that failed its weekly re-validation."""

    def __init__(self, bot: OpsBot, strategy: str):
        super().__init__(timeout=None)
        self.bot = bot
        keep = discord.ui.Button(label=f"Continue {strategy}", style=discord.ButtonStyle.secondary,
                                 custom_id=f"keep:{strategy}")
        retire = discord.ui.Button(label="Retire (flatten)", style=discord.ButtonStyle.danger,
                                   custom_id=f"retire:{strategy}")
        keep.callback = self._cb
        retire.callback = self._cb
        self.add_item(keep)
        self.add_item(retire)

    async def _cb(self, interaction: discord.Interaction) -> None:
        await self.bot.handle_button(interaction)


class EqView(discord.ui.View):
    """Equity approval / stop buttons (ops/eq_discord.py decides what they do). Persistent like the HL views."""

    def __init__(self, bot: OpsBot, strategy: str, kind: str):
        from .eq_discord import BUTTONS

        super().__init__(timeout=None)
        self.bot = bot
        for label, action, style in BUTTONS[kind]:
            b = discord.ui.Button(label=f"{label} ({strategy})"[:80], style=getattr(discord.ButtonStyle, style),
                                  custom_id=f"{action}:{strategy}")
            b.callback = self._cb
            self.add_item(b)

    async def _cb(self, interaction: discord.Interaction) -> None:
        await self.bot.handle_button(interaction)


def decision_buttons(key: str) -> list[tuple[str, str, str]]:
    """(label, custom_id, style) for a decision-queue item: one button per option, then その他 (free text) and 不要;
    解決済み in place of the options when the question has none (2026-12-20, human request: the choice was lost when
    every question had only 解決済み / 不要). Indices refer to the item's stored options, so they survive restarts."""
    from ..agent import fixer

    item = fixer.load_decisions()["items"].get(key) or {}
    opts = fixer.decision_options(item)
    out = [(fixer.option_label(i, o)[:80], f"decpick:{key}:{i}", "primary") for i, o in enumerate(opts)]
    if not opts:
        out.append(("解決済み", f"decdone:{key}", "success"))
    out += [("その他（答えを書く）", f"decother:{key}", "secondary"), ("不要", f"decdrop:{key}", "secondary")]
    return out


class DecisionAnswerModal(discord.ui.Modal):
    """その他: the human writes the answer; it closes the item as resolved with those words (2026-12-20)."""

    def __init__(self, key: str):
        super().__init__(title="判断の答え"[:45], timeout=600)
        self.key = key
        self.answer = discord.ui.TextInput(label=f"{key} の答え"[:45], style=discord.TextStyle.paragraph,
                                           max_length=1000, required=True)
        self.add_item(self.answer)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        from . import autofix_watch as af

        try:
            text = af.close_decision(self.key, "resolved", interaction.user.id, answer=str(self.answer.value))
        except Exception as e:
            log.exception("decision answer %s failed", self.key)
            text = f"失敗しました: {type(e).__name__}: {e}"
        await interaction.response.send_message(text[:MAX_MSG])


class AutofixView(discord.ui.View):
    """Merge / Discard for an auto-fix branch, or the option buttons of a decision-queue item (2026-12-19, options
    2026-12-20)."""

    def __init__(self, bot: OpsBot, key: str, kind: str):
        super().__init__(timeout=None)
        self.bot = bot
        buttons = ([("Merge", f"afmerge:{key}", "success"), ("Discard", f"afdrop:{key}", "secondary")]
                   if kind == "autofix" else decision_buttons(key))
        for label, cid, style in buttons:
            b = discord.ui.Button(label=label, style=getattr(discord.ButtonStyle, style), custom_id=cid[:100])
            b.callback = self._cb
            self.add_item(b)

    async def _cb(self, interaction: discord.Interaction) -> None:
        await self.bot.handle_button(interaction)


class GoldView(discord.ui.View):
    """本番に昇格 / 見送り for a GOLD EA version whose forward met the live-candidate rule (2026-12-20; since
    2026-12-22 an approval goes into the live host automatically, fx/gold/live.py)."""

    def __init__(self, bot: OpsBot, key: str):
        super().__init__(timeout=None)
        self.bot = bot
        for label, action, style in (("本番に昇格", "goldcand", "success"), ("見送り", "goldskip", "secondary")):
            b = discord.ui.Button(label=label, style=getattr(discord.ButtonStyle, style),
                                  custom_id=f"{action}:{key}"[:100])
            b.callback = self._cb
            self.add_item(b)

    async def _cb(self, interaction: discord.Interaction) -> None:
        await self.bot.handle_button(interaction)


class GoldLiveView(discord.ui.View):
    """The buttons under the GOLD live account's posts (2026-12-22): "halt" 再開; "module" このモジュールを外す + 本番を全停止
    (key = name@version). Fixed custom ids, re-attached at every start. The operations panel: gold_panel.py."""

    def __init__(self, bot: OpsBot, which: str, key: str | None = None):
        super().__init__(timeout=None)
        self.bot = bot
        items = {"halt": [("再開", "goldresume", "live", "success")],
                 "module": [("このモジュールを外す", "goldretire", key, "secondary"),
                            ("本番を全停止", "goldkill", "live", "danger")]}
        for label, action, k, style in items[which]:
            if not k:
                continue
            b = discord.ui.Button(label=label, style=getattr(discord.ButtonStyle, style), custom_id=f"{action}:{k}"[:100])
            b.callback = self._cb
            self.add_item(b)

    async def _cb(self, interaction: discord.Interaction) -> None:
        await self.bot.handle_button(interaction)


GOLD_ACTIONS = ("goldcand", "goldskip", "goldkill", "goldresume", "goldresumeyes", "goldpause", "goldunpause",
                "goldevent", "goldrestart", "goldrest", "goldpick", "goldretire", "goldretireyes", "goldcancel")


HL_ROUTES = {"alert": "alerts", "paper": "trade", "daily": "daily", "approval": "approvals",
             "review": "approvals", "pilot": "approvals", "fast": "approvals", "strategy": "strategy",
             "autofix": "approvals", "decision": "approvals"}


def route(ev: dict, ch_ids: dict) -> str | None:
    """Channel key for an event. Equity events (domain "moomoo") go to the equity channel and nowhere else: None
    (drop) when it is not configured, never an HL channel (human decision 2026-12-15). HL events never go there.
    Strategy status reports (kind "strategy", 2026-12-16) go to each domain's strategy channel when it is set.
    MT5 / XM events (domain "mt5", 2026-12-18) the same way: the FX channel (DISCORD_CHANNEL_FX) and its strategy
    channel (DISCORD_CHANNEL_FX_STRATEGY), dropped when not configured, never an HL or equity channel."""
    if ev.get("domain") == "moomoo":
        if ev.get("kind") == "strategy" and "eq_strategy" in ch_ids:
            return "eq_strategy"
        return "equity" if "equity" in ch_ids else None
    if ev.get("domain") == "mt5":
        if ev.get("kind") == "strategy" and "fx_strategy" in ch_ids:
            return "fx_strategy"
        return "fx" if "fx" in ch_ids else None
    if ev.get("domain") == "gold":       # GOLD EA lane (2026-12-20): its own channels, nowhere else
        # (2026-12-22) promotion questions: the GOLD approvals channel when it is set. (2026-12-24, human request)
        # nothing else goes there: the live account's alerts and results have their own channels, else the GOLD channel
        own = {"gold_candidate": "gold_approvals", "gold_live": "gold_ops",
               "gold_result": "gold_results"}.get(ev.get("kind"))
        if own in ch_ids:
            return own
        if ev.get("kind") == "strategy" and "gold_strategy" in ch_ids:
            return "gold_strategy"
        if ev.get("kind") == "backtest":   # research tester runs (human request 2026-12-20): their channel or nowhere
            return "gold_backtest" if "gold_backtest" in ch_ids else None
        if ev.get("kind") == "forward":    # the forward demo after each 日報 (human request 2026-12-23): the same way
            return "gold_forward" if "gold_forward" in ch_ids else None
        if ev.get("kind") == "gate" and "gold_gate" in ch_ids:   # gate results / manual gate jobs (2026-12-23)
            return "gold_gate"
        return "gold" if "gold" in ch_ids else None
    return HL_ROUTES.get(ev["kind"], "alerts")


DROP_NEED = {"mt5": "DISCORD_CHANNEL_FX", "gold": "DISCORD_CHANNEL_GOLD", "moomoo": "DISCORD_CHANNEL_EQUITY"}


def gold_intents(secrets: dict[str, str], comments: bool = True) -> discord.Intents:
    """Message content is read only when the GOLD channel is set (the human's comments there, 2026-12-20): a
    privileged intent that must be switched on in the Developer Portal."""
    intents = discord.Intents.default()
    if comments and secrets.get("DISCORD_CHANNEL_GOLD"):
        intents.message_content = True
    return intents


POST_RETRY_S = (5, 15, 60, 300)     # waits after a network fault, the last one repeated until the post goes through


class OpsBot(discord.Client):
    announced = False                   # the start was posted by this process
    throttle = Throttle()               # shared by the clients of this process (a crashed one is replaced)

    def __init__(self, secrets: dict[str, str], events: asyncio.Queue, gold_comments: bool = True):
        intents = gold_intents(secrets, gold_comments)
        super().__init__(intents=intents)
        self.gold_comments = bool(intents.message_content)
        self.secrets = secrets
        self.events = events
        self.tree = app_commands.CommandTree(self)
        self.guild = discord.Object(id=int(secrets["DISCORD_GUILD_ID"]))
        self.admins = {int(x) for x in secrets.get("DISCORD_ADMIN_USER_IDS", "").replace(" ", "").split(",") if x}
        self.ch_ids = {k: int(secrets[f"DISCORD_CHANNEL_{k.upper()}"]) for k in ("alerts", "approvals", "daily")}
        # trade results (paper / live / event-bot fills); falls back to daily until DISCORD_CHANNEL_TRADE is set
        self.ch_ids["trade"] = int(secrets.get("DISCORD_CHANNEL_TRADE") or self.ch_ids["daily"])
        # moomoo / US equities (2026-12-15, human decision: completely separate from HL). Events with
        # domain "moomoo" go here and nowhere else; without DISCORD_CHANNEL_EQUITY they are logged and dropped.
        if secrets.get("DISCORD_CHANNEL_EQUITY"):
            self.ch_ids["equity"] = int(secrets["DISCORD_CHANNEL_EQUITY"])
        # strategy status after each research run (2026-12-16): HL falls back to daily, equity to the equity channel
        self.ch_ids["strategy"] = int(secrets.get("DISCORD_CHANNEL_STRATEGY") or self.ch_ids["daily"])
        if secrets.get("DISCORD_CHANNEL_EQ_STRATEGY"):
            self.ch_ids["eq_strategy"] = int(secrets["DISCORD_CHANNEL_EQ_STRATEGY"])
        # MT5 / XM (2026-12-18): its own channels; events with domain "mt5" are dropped (logged) without them
        if secrets.get("DISCORD_CHANNEL_FX"):
            self.ch_ids["fx"] = int(secrets["DISCORD_CHANNEL_FX"])
        if secrets.get("DISCORD_CHANNEL_FX_STRATEGY"):
            self.ch_ids["fx_strategy"] = int(secrets["DISCORD_CHANNEL_FX_STRATEGY"])
        # GOLD EA lane (2026-12-20): events with domain "gold" are dropped (logged) without DISCORD_CHANNEL_GOLD
        if secrets.get("DISCORD_CHANNEL_GOLD"):
            self.ch_ids["gold"] = int(secrets["DISCORD_CHANNEL_GOLD"])
        if secrets.get("DISCORD_CHANNEL_GOLD_STRATEGY"):
            self.ch_ids["gold_strategy"] = int(secrets["DISCORD_CHANNEL_GOLD_STRATEGY"])
        # every GOLD research tester run (`fx gold test`, human request 2026-12-20): dropped (logged) without it
        if secrets.get("DISCORD_CHANNEL_GOLD_BACKTEST"):
            self.ch_ids["gold_backtest"] = int(secrets["DISCORD_CHANNEL_GOLD_BACKTEST"])
        # each forward version's trades and P&L after every GOLD research run (human request 2026-12-23)
        if secrets.get("DISCORD_CHANNEL_GOLD_FORWARD"):
            self.ch_ids["gold_forward"] = int(secrets["DISCORD_CHANNEL_GOLD_FORWARD"])
        # gate results and manual gate jobs (human request 2026-12-23); without it they go to the GOLD channel
        if secrets.get("DISCORD_CHANNEL_GOLD_GATE"):
            self.ch_ids["gold_gate"] = int(secrets["DISCORD_CHANNEL_GOLD_GATE"])
        # promotion to the real account (human request 2026-12-22); without it they go to the GOLD channel
        if secrets.get("DISCORD_CHANNEL_GOLD_APPROVALS"):
            self.ch_ids["gold_approvals"] = int(secrets["DISCORD_CHANNEL_GOLD_APPROVALS"])
        # (human decision 2026-12-24) the real account: the operations panel with its alerts, and its results. Without
        # them both go to the GOLD channel, never to the approvals channel
        for k in ("gold_ops", "gold_results"):
            if secrets.get(f"DISCORD_CHANNEL_{k.upper()}"):
                self.ch_ids[k] = int(secrets[f"DISCORD_CHANNEL_{k.upper()}"])
        if secrets.get("DISCORD_CHANNEL_GOLD_MANUAL"):      # what the GOLD channels are for (human request 2026-12-24)
            self.ch_ids["gold_manual"] = int(secrets["DISCORD_CHANNEL_GOLD_MANUAL"])
        self.gold_panel = None    # set by setup_hook (gold_panel.PanelPost)
        self.kill = KillSwitch()
        self.live = None          # set by run_ops (LiveRuntime)
        self.eq = None            # set by run_ops (EqRuntime, moomoo)
        self.fast = None          # set by run_ops (FastLane)
        self.state_file = PROJECT_ROOT / "state" / "discord_state.json"
        self._register_commands()

    # ---- setup ------------------------------------------------------------------
    def _register_commands(self) -> None:
        g = self.guild

        @self.tree.command(name="status", description="botterter の稼働状況", guild=g)
        async def status(interaction: discord.Interaction):
            if not self.is_admin(interaction):          # equity, HWM and positions are private (review round 2)
                return await interaction.response.send_message("権限がありません", ephemeral=True)
            await interaction.response.send_message(self.status_text()[:MAX_MSG], ephemeral=True)

        @self.tree.command(name="kill", description="Hyperliquid のみ: 全戦略を停止・フラット化（GOLD は /gold_stop）", guild=g)
        @app_commands.describe(reason="理由")
        async def kill(interaction: discord.Interaction, reason: str = "manual"):
            if not self.is_admin(interaction):
                return await interaction.response.send_message("権限がありません", ephemeral=True)
            self.kill.engage(reason, f"discord:{interaction.user.id}")
            await interaction.response.send_message(f"🛑 Hyperliquid のキルスイッチ ON（{reason}）。新規ポジションは取らず、paper/live は"
                                                    "フラット化します。GOLD 本番は止まりません（止めるときは `/gold_stop`）。")
            await self.post("alerts", f"🛑 <@{interaction.user.id}> がキルスイッチを入れました: {reason}")

        @self.tree.command(name="resume", description="Hyperliquid のみ: キルスイッチ解除（GOLD は操作パネルの「再開」）", guild=g)
        async def resume(interaction: discord.Interaction):
            if not self.is_admin(interaction):
                return await interaction.response.send_message("権限がありません", ephemeral=True)
            self.kill.release(f"discord:{interaction.user.id}")
            await interaction.response.send_message("✅ Hyperliquid のキルスイッチ解除")
            await self.post("alerts", f"✅ <@{interaction.user.id}> がキルスイッチを解除しました")

        @self.tree.command(name="live_test", description="テストネット専用: BTC/ETH を $12 ずつ建て、ストップ置き直しと funding 読取を確認して決済", guild=g)
        async def live_test(interaction: discord.Interaction):
            if not self.is_admin(interaction):
                return await interaction.response.send_message("権限がありません", ephemeral=True)
            if self.live is None:
                return await interaction.response.send_message("live runtime が未接続です", ephemeral=True)
            await interaction.response.defer(thinking=True)
            try:
                text = await self.live.smoke_test()
            except Exception as e:
                text = f"❌ live_test 失敗: {type(e).__name__}: {e}"
            await interaction.followup.send(text[:MAX_MSG])

        @self.tree.command(name="eq_status", description="株（moomoo）の稼働状況", guild=g)
        async def eq_status(interaction: discord.Interaction):
            if not self.is_admin(interaction):
                return await interaction.response.send_message("権限がありません", ephemeral=True)
            text = self.eq.status_text() if self.eq is not None else "株 runtime が未接続です"
            await interaction.response.send_message(text[:MAX_MSG], ephemeral=True)

        @self.tree.command(name="eq_kill", description="株のキルスイッチ: アプリの株ポジションを次の執行で全決済", guild=g)
        @app_commands.describe(reason="理由")
        async def eq_kill(interaction: discord.Interaction, reason: str = "manual"):
            if not self.is_admin(interaction):
                return await interaction.response.send_message("権限がありません", ephemeral=True)
            from .protected import EQ_KILL_FILE

            KillSwitch(EQ_KILL_FILE).engage(reason, f"discord:{interaction.user.id}")
            await interaction.response.send_message(f"🛑 株のキルスイッチ ON（{reason}）。新規の発注を止め、"
                                                    f"次の執行でアプリの株ポジションを決済します。")

        @self.tree.command(name="eq_resume", description="株のキルスイッチ解除", guild=g)
        async def eq_resume(interaction: discord.Interaction):
            if not self.is_admin(interaction):
                return await interaction.response.send_message("権限がありません", ephemeral=True)
            from .protected import EQ_KILL_FILE

            KillSwitch(EQ_KILL_FILE).release(f"discord:{interaction.user.id}")
            await interaction.response.send_message("✅ 株のキルスイッチ解除")

        @self.tree.command(name="gold", description="GOLD 本番の操作パネルを出し直す", guild=g)
        async def gold(interaction: discord.Interaction):
            if not self.is_admin(interaction):
                return await interaction.response.send_message("権限がありません", ephemeral=True)
            await interaction.response.defer(ephemeral=True, thinking=True)
            ch = await self.gold_panel.show(new=True) if self.gold_panel is not None else None
            await interaction.followup.send(f"操作パネルを <#{ch}> に出しました。" if ch else
                                            "GOLD 本番の設定がないか、GOLD のチャンネルが未設定です。", ephemeral=True)

        @self.tree.command(name="gold_stop", description="GOLD 本番を全停止: 全決済して新規も止める（どのチャンネルからでも）", guild=g)
        async def gold_stop(interaction: discord.Interaction):
            if not self.is_admin(interaction):
                return await interaction.response.send_message("権限がありません", ephemeral=True)
            from .gold_panel import handle

            await handle(self, interaction, "goldkill", "live")

        @self.tree.command(name="registry", description="戦略レジストリ", guild=g)
        async def registry(interaction: discord.Interaction):
            if not self.is_admin(interaction):
                return await interaction.response.send_message("権限がありません", ephemeral=True)
            rows = Registry().list()
            text = "\n".join(f"`{r['name']}` **{r['status']}** ({r['family']})" for r in rows) or "empty"
            await interaction.response.send_message(text[:MAX_MSG], ephemeral=True)

    async def setup_hook(self) -> None:
        self.tree.copy_global_to(guild=self.guild)
        await self.tree.sync(guild=self.guild)
        for r in Registry().list():  # re-attach persistent approval buttons
            if r["status"] == "paper":
                self.add_view(ApprovalView(self, r["name"]))
                self.add_view(PilotView(self, r["name"]))
                self.add_view(PilotStopView(self, r["name"]))
            if r["status"] in ("live_small", "live"):
                self.add_view(ReviewView(self, r["name"]))
        from .events import event_bots

        for name in event_bots(load_settings(), "fast"):
            self.add_view(FastLaneView(self, name))
            self.add_view(FastStopView(self, name))
        try:                                        # auto-fix / decision buttons survive restarts too
            from ..agent.fixer import open_decisions
            from .autofix_watch import AutofixStore

            for fid in AutofixStore().pending():
                self.add_view(AutofixView(self, fid, "autofix"))
            for k in open_decisions():
                self.add_view(AutofixView(self, k, "decision"))
        except Exception:
            log.exception("autofix views not attached")
        try:                                        # equity buttons survive restarts too
            from ..equity.gate import registry as eq_registry

            kinds = {"paper": "eq_approval", "live_small": "eq_full", "live": "eq_live"}
            for r in eq_registry().list():
                if r["status"] in kinds:
                    self.add_view(EqView(self, r["name"], kinds[r["status"]]))
        except Exception:
            log.exception("equity views not attached")
        try:                                        # GOLD live-candidate buttons survive restarts too
            from ..fx.gold.registry import GoldRegistry

            with GoldRegistry() as reg:
                for r in reg.forward_events():
                    if r["event"] == "alarm" and reg.status(r["name"], r["version"]) == "candidate":
                        self.add_view(GoldView(self, f"{r['name']}@{r['version']}"))
                    if r["event"] == "live_entered" and reg.status(r["name"], r["version"]) == "live":
                        self.add_view(GoldLiveView(self, "module", f"{r['name']}@{r['version']}"))
        except Exception:
            log.exception("gold views not attached")
        try:                                        # the operations panel; its view also answers for older posts
            from .gold_panel import GoldPanelView, PanelPost

            self.add_view(GoldPanelView(self))
            self.gold_panel = PanelPost(self)
            self.loop.create_task(self.gold_panel.loop())
        except Exception:
            log.exception("gold panel not started")
        if "gold_manual" in self.ch_ids:
            from .gold_manual import keep

            self.loop.create_task(keep(self))
        self.loop.create_task(self._event_pump())

    async def on_ready(self) -> None:
        log.info("discord connected as %s", self.user)
        if OpsBot.announced:            # on_ready comes again after every lost gateway session: one post per process
            return
        OpsBot.announced = True
        await self.post("alerts", f"🟢 botterter ops を起動しました（{time.strftime('%Y-%m-%d %H:%M')}、キルスイッチ "
                                  f"{'**ON**' if self.kill.engaged else 'オフ'}）")

    # ---- helpers ----------------------------------------------------------------
    def is_admin(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id in self.admins

    async def post(self, channel: str, text: str, file: Path | None = None,
                   view: discord.ui.View | None = None, image: Path | None = None) -> list:
        ch = self.get_channel(self.ch_ids[channel]) or await self.fetch_channel(self.ch_ids[channel])
        parts = chunks(text)
        sent = []
        for i, part in enumerate(parts):
            last = i == len(parts) - 1
            files = [discord.File(f) for f in (image, file) if f and last]        # the picture is shown first
            sent.append(await ch.send(part, files=files or None, view=view if last else None))
        return sent

    async def _event_pump(self) -> None:
        await self.wait_until_ready()
        while not self.is_closed():
            ev = await self.events.get()   # {"kind", "text", optional "strategy", optional "file"}
            if self.is_closed():            # this client was replaced while it waited: the event is the new one's
                await self.events.put(ev)
                return
            channel = route(ev, self.ch_ids)
            if channel is None:
                need = DROP_NEED.get(ev.get("domain"), "the channel")
                log.warning("%s event dropped (%s not set): %s", ev.get("domain"), need, ev["text"][:200])
                continue
            text = self.throttle.text(ev)
            if text is None:
                log.info("repeated alert not posted: %s", ev["text"][:200])
                continue
            ev = {**ev, "text": text, "once": True}     # sent again later, it is not a repeat of itself
            await self._deliver(ev, channel)

    async def _deliver(self, ev: dict, channel: str) -> None:
        """Post an event, again after a network fault (until 2026-12-24 one failed post lost it, buttons included).
        Discord answering this post with an error again and again: it goes behind the waiting ones, a stop may be
        among them. While Discord cannot be reached at all the order stays (a recovery never comes before its fault)."""
        n = 0
        while True:
            try:
                return await self._post_event(ev, channel)
            except Exception as e:
                if self.is_closed():            # replaced meanwhile ("Session is closed"): the next client posts it
                    await self.events.put(ev)
                    return
                if not is_transient(e):
                    log.exception("discord post failed, event lost: %s", ev["text"][:300])
                    return
                n += 1
                if n >= len(POST_RETRY_S) and isinstance(e, discord.HTTPException) and not self.events.empty():
                    log.warning("discord post failed %d times (%s), others go first: %s", n, e, ev["text"][:200])
                    await self.events.put(ev)
                    return
                wait = POST_RETRY_S[min(n, len(POST_RETRY_S)) - 1]
                log.warning("discord post failed (%s): again in %d s", type(e).__name__, wait)
            await asyncio.sleep(wait)
            if self.is_closed():
                await self.events.put(ev)
                return

    async def _post_event(self, ev: dict, channel: str) -> None:
        kind = ev["kind"] if channel != "equity" else "info"   # no HL buttons on equity messages
        from .eq_discord import BUTTONS as EQ_BUTTONS

        if ev["kind"] in ("autofix", "decision") and ev.get("strategy"):   # every domain's channel
            await self.post(channel, ev["text"], file=Path(ev["file"]) if ev.get("file") else None,
                            view=AutofixView(self, ev["strategy"], ev["kind"]))
            return

        image = Path(ev["image"]) if ev.get("image") else None       # the chart of a GOLD backtest / gate post
        if channel in ("fx", "fx_strategy", "gold_backtest", "gold_forward", "gold_gate", "gold_results"):  # no buttons
            await self.post(channel, ev["text"], file=Path(ev["file"]) if ev.get("file") else None, image=image)
            return
        if channel in ("gold", "gold_strategy", "gold_approvals", "gold_ops"):   # GOLD: promotion and live buttons only
            view = (GoldView(self, ev["strategy"]) if ev["kind"] == "gold_candidate" and ev.get("strategy")
                    else GoldLiveView(self, ev["view"], ev.get("strategy"))
                    if ev["kind"] == "gold_live" and ev.get("view") in ("halt", "module")
                    else None)
            sent = await self.post(channel, ev["text"], file=Path(ev["file"]) if ev.get("file") else None,
                                   view=view, image=image)
            self._gold_record_posts(sent, ev)
            return
        if channel == "equity":
            view = (EqView(self, ev["strategy"], ev["kind"]) if ev["kind"] in EQ_BUTTONS and ev.get("strategy")
                    else None)
            await self.post(channel, ev["text"], file=Path(ev["file"]) if ev.get("file") else None, view=view)
            return
        view = (ApprovalView(self, ev["strategy"]) if kind == "approval"
                else PilotView(self, ev["strategy"]) if kind == "pilot"
                else FastLaneView(self, ev["strategy"]) if kind == "fast"
                else ReviewView(self, ev["strategy"]) if kind == "review" else None)
        file = Path(ev["file"]) if ev.get("file") else None
        await self.post(channel, ev["text"], file=file, view=view)

    async def handle_button(self, interaction: discord.Interaction) -> None:
        action, strategy = interaction.data["custom_id"].split(":", 1)
        if not self.is_admin(interaction):
            return await interaction.response.send_message("権限がありません", ephemeral=True)
        if action in ("fastgo", "fastno", "faststop"):
            return await self._fast_button(interaction, action, strategy)
        if action in ("afmerge", "afdrop", "decdone", "decdrop", "decpick", "decother"):
            return await self._autofix_button(interaction, action, strategy)
        if action in GOLD_ACTIONS:
            return await self._gold_button(interaction, action, strategy)
        from .eq_discord import EQ_ACTIONS

        if action in EQ_ACTIONS:
            return await self._eq_button(interaction, action, strategy)
        reg = Registry()
        row = reg.get(strategy)
        if action in ("keep", "retire"):
            if row is None or row["status"] not in ("live_small", "live"):
                return await interaction.response.send_message(f"{strategy} は現在 {row['status'] if row else '未登録'} です", ephemeral=True)
            if action == "keep":
                return await interaction.response.send_message(
                    f"▶ <@{interaction.user.id}> が **{strategy}** の続行を選びました（来週また再検証します）")
            await interaction.response.send_message(f"🪦 <@{interaction.user.id}> が **{strategy}** の退役を選びました。決済します。")
            if self.live is not None and self.live.monitor is not None:
                await self.live.monitor.retire(strategy, f"週次再検証で不合格、Discordで {interaction.user.id} が退役を選択")
            else:
                reg.transition(strategy, "retired", "monitor", f"retired on discord by {interaction.user.id}")
                record_approval(strategy, "retire", interaction.user.id)
            return
        if row is None or row["status"] != "paper":
            return await interaction.response.send_message(f"{strategy} は現在 {row['status'] if row else '未登録'} です", ephemeral=True)
        if action in ("pilot", "pilotskip", "pilotstop"):
            return await self._pilot_button(interaction, action, strategy, row)
        code_hash, params = None, json.loads(row["params_json"] or "{}")
        if action == "approve":
            blocked = approval_blockers(strategy, row["path"])
            if isinstance(blocked, list):
                return await interaction.response.send_message(
                    "承認できません:\n" + "\n".join(f"・{b}" for b in blocked), ephemeral=True)
            code_hash = blocked
        record_approval(strategy, action, interaction.user.id, code_hash, params)
        if action == "approve":
            reg.transition(strategy, "live_small", "human", f"approved on discord by {interaction.user.id}")
            msg = f"✅ <@{interaction.user.id}> が **{strategy}** を live_small に承認しました"
        else:
            reg.transition(strategy, "retired", "monitor", f"rejected on discord by {interaction.user.id}")
            msg = f"❌ <@{interaction.user.id}> が **{strategy}** を却下しました（retired）"
        await interaction.response.send_message(msg)

    # ---- GOLD EA lane (2026-12-20) -------------------------------------------------------------------------------
    def _gold_record_posts(self, sent: list, ev: dict) -> None:
        """Remember which research run each GOLD post belongs to: a reply to it is linked to that run."""
        try:
            from ..fx.gold.comments import record_post

            for m in sent:
                record_post(m.id, ev.get("run_id"), ev.get("kind", "daily"))
        except Exception:
            log.exception("gold post ids not recorded")

    async def _gold_button(self, interaction: discord.Interaction, action: str, key: str) -> None:
        from ..fx.gold.mql import load_pinned
        from ..fx.gold.registry import GoldRegistry

        if action not in ("goldcand", "goldskip"):          # the real account: gold_panel.py
            from .gold_panel import handle

            return await handle(self, interaction, action, key)
        name, _, version = key.partition("@")
        uid = interaction.user.id
        with GoldRegistry() as reg:
            st = reg.status(name, version)
            if st != "candidate":
                return await interaction.response.send_message(f"`{name}` v{version} は現在 {st} です", ephemeral=True)
            m = load_pinned(name, version)
            if action == "goldcand":
                # (human decision 2026-12-24) versions that make the same trades run side by side on the demo, but only
                # one of them is live: two would risk twice on every signal
                from ..fx.gold.forward import same_as
                from ..fx.gold.settings import load_gold_settings

                try:
                    same = same_as(reg, load_gold_settings(), name, version)
                except Exception as e:      # noqa: BLE001 - real money: not checked = not promoted
                    log.exception("gold same trades not measured")
                    return await interaction.response.send_message(
                        f"本番の戦略との重なりを確認できなかったので、昇格していません（{e}）", ephemeral=True)
                if same:
                    who = "、".join(f"`{s['name']}` v{s['version']}（{s['share']:.0%}）" for s in same)
                    return await interaction.response.send_message(
                        f"昇格していません。本番の {who} と取引が重なっていて、本番では 1 本だけにする決まりです。`{name}` に"
                        "替えるなら、先に本番のほうの「このモジュールを外す」を押してから、もう一度押してください", ephemeral=True)
            reg.approve(name, version, "approve" if action == "goldcand" else "decline", uid, m.sha256)
        if action == "goldcand":
            msg = (f"✅ <@{uid}> が GOLD `{name}` v{version} を本番に昇格しました。GOLD ワーカー（15 分ごと）が本番ホスト "
                   "EA（GoldHostLive）に組み込みます。本番ホストがポジションを持っている間は、決済されるまで待ちます。"
                   "デモでのフォワードも続けます。")
        else:
            msg = f"⏭ <@{uid}> が GOLD `{name}` v{version} を見送りました（次の再生成でフォワードから外れます）。"
        await interaction.response.send_message(msg)

    async def on_message(self, message: discord.Message) -> None:
        """The human's comments in the GOLD channel: stored for the next GOLD research run (fx/gold/comments.py)."""
        if not self.gold_comments or "gold" not in self.ch_ids or message.author.bot:
            return
        if message.channel.id != self.ch_ids["gold"] or message.author.id not in self.admins:
            return
        try:
            from ..fx.gold.comments import MAX_ATTACHMENT_BYTES, attachment_path, ingest

            saved = []
            for i, a in enumerate(message.attachments):
                p = attachment_path(message.id, i, a.filename)
                if p is None or (a.size or 0) > MAX_ATTACHMENT_BYTES:
                    continue
                p.parent.mkdir(parents=True, exist_ok=True)
                await a.save(p)
                saved.append(p.relative_to(PROJECT_ROOT).as_posix())
            ref = message.reference.message_id if message.reference else None
            cid = ingest(message.id, message.channel.id, message.author.id, str(message.author.display_name),
                         message.content, reply_to=ref, attachments=saved,
                         ts=message.created_at.timestamp() if message.created_at else None)
            if cid is not None:
                await message.add_reaction("✅")
        except Exception:
            log.exception("gold comment not stored")

    async def _pilot_button(self, interaction: discord.Interaction, action: str, strategy: str, row) -> None:
        from .protected import pilots

        uid = interaction.user.id
        if action == "pilotskip":
            record_approval(strategy, "pilot_decline", uid)
            return await interaction.response.send_message(
                f"⏭ <@{uid}> が **{strategy}** のパイロットを見送りました（ペーパー運用は続けます）")
        if action == "pilotstop":
            if strategy not in pilots():
                return await interaction.response.send_message(f"{strategy} のパイロットは動いていません", ephemeral=True)
            await interaction.response.send_message(f"🧪 <@{uid}> が **{strategy}** のパイロットを停止します。決済します。")
            if self.live is not None and self.live.monitor is not None:
                await self.live.monitor.end_pilot(strategy, f"Discordで {uid} が停止")
            else:
                record_approval(strategy, "pilot_stop", uid)
            return
        from .live import RiskLimits

        L = RiskLimits.load()
        if L.pilot_loss_budget_pct <= 0:
            return await interaction.response.send_message("パイロットは無効です（risk_limits.yaml の pilot.enabled）",
                                                           ephemeral=True)
        active = pilots()
        if strategy not in active and len(active) >= L.pilot_max_concurrent:
            return await interaction.response.send_message(
                f"パイロットは同時に {L.pilot_max_concurrent} 本までです（稼働中: {', '.join(active)}）", ephemeral=True)
        blocked = approval_blockers(strategy, row["path"])
        if isinstance(blocked, list):
            return await interaction.response.send_message(
                "パイロットを開始できません:\n" + "\n".join(f"・{b}" for b in blocked), ephemeral=True)
        record_approval(strategy, "pilot", uid, blocked, json.loads(row["params_json"] or "{}"))
        await interaction.response.send_message(
            f"🧪 <@{uid}> が **{strategy}** のパイロットを開始しました。次の毎時の実行から、小さいサイズで本番に出します"
            f"（損失予算 ${L.pilot_budget_usd():,.2f}）。止めるときは下のボタンを押してください。",
            view=PilotStopView(self, strategy))

    async def _autofix_button(self, interaction: discord.Interaction, action: str, key: str) -> None:
        from . import autofix_watch as af

        if action == "decother":              # a modal must be the first response (no defer before it)
            return await interaction.response.send_modal(DecisionAnswerModal(key))
        await interaction.response.defer(thinking=True)
        try:
            if action == "decpick":
                text = af.pick_decision(key, interaction.user.id)
            elif action == "afmerge":
                text = await asyncio.to_thread(af.merge, key, interaction.user.id)
            elif action == "afdrop":
                text = await asyncio.to_thread(af.discard, key, interaction.user.id)
            else:
                text = af.close_decision(key, "resolved" if action == "decdone" else "dismissed", interaction.user.id)
        except Exception as e:
            log.exception("autofix button %s failed", action)
            text = f"失敗しました: {type(e).__name__}: {e}"
        await interaction.followup.send(text[:MAX_MSG])

    async def _eq_button(self, interaction: discord.Interaction, action: str, name: str) -> None:
        from ..equity.gate import registry as eq_registry
        from ..equity.settings import load_moomoo_limits
        from .eq_discord import handle

        try:
            text, follow = handle(action, name, interaction.user.id, eq_registry(), load_moomoo_limits())
        except Exception as e:
            log.exception("equity button %s failed", action)
            return await interaction.response.send_message(f"失敗しました: {type(e).__name__}: {e}", ephemeral=True)
        view = EqView(self, name, follow) if follow else None
        await interaction.response.send_message(text[:MAX_MSG], view=view)

    async def _fast_button(self, interaction: discord.Interaction, action: str, name: str) -> None:
        from .events import event_bots, scanner_fingerprint
        from .fastlane import FastLimits, approval_params
        from .protected import FAST_PREFIX, fast_approvals

        uid = interaction.user.id
        bot = event_bots(load_settings(), "fast").get(name)
        if action == "faststop":
            if name not in fast_approvals():
                return await interaction.response.send_message(f"{name} は動いていません", ephemeral=True)
            record_approval(FAST_PREFIX + name, "fast_stop", uid, params={"reason": "discord"})
            return await interaction.response.send_message(
                f"🛑 <@{uid}> が高速レーン **{name}** を停止しました（新規エントリーなし。建玉は満期で決済、"
                "すぐ閉じるならキルスイッチ）")
        if action == "fastno":
            record_approval(FAST_PREFIX + name, "fast_decline", uid)
            return await interaction.response.send_message(f"⏭ <@{uid}> が高速レーン **{name}** を見送りました")
        if bot is None:
            return await interaction.response.send_message(
                f"{name} は settings.yaml の events.bots に mode: fast でありません", ephemeral=True)
        limits = FastLimits.load()
        fp = scanner_fingerprint(bot["scanner"])
        why = [w for w, bad in (("fast_lane が無効です（risk_limits.yaml）", not limits.enabled),
                                (f"scanner {bot['scanner']} が見つかりません", fp is None)) if bad]
        if self.fast is not None and limits.enabled and self.fast.budget_left(limits) <= 0:
            why.append("レーンの損失予算を使い切っています（risk_limits.yaml の fast_lane.loss_budget_usd）")
        if why:
            return await interaction.response.send_message("開始できません:\n" + "\n".join(f"・{w}" for w in why),
                                                           ephemeral=True)
        record_approval(FAST_PREFIX + name, "fast_approve", uid, fp, approval_params(bot, limits))
        await interaction.response.send_message(
            f"⚡ <@{uid}> が高速レーン **{name}** を開始しました（1件 ${limits.notional_usd:g}、レーンの損失予算 "
            f"${limits.loss_budget_usd:g}、scanner {fp}）。次のイベントから本番で取引します。",
            view=FastStopView(self, name))

    def status_text(self) -> str:
        s = load_settings()
        lines = []
        st = s.data_dir / "_status.json"
        if st.exists():
            d = json.loads(st.read_text(encoding="utf-8"))
            age = time.time() - d["updated"]
            errs = sum(c.get("errors", 0) for c in d["components"].values())
            lines.append(f"collector: {'OK' if age < 300 else 'STALE'} ({age:.0f}s ago, errors {errs}, coins {d.get('coins')})")
        ks = self.kill.state()
        lines.append(f"kill switch: {'🛑 ON — ' + str(ks.get('reason')) if ks.get('engaged') else 'off'}")
        by = {}
        for r in Registry().list():
            by[r["status"]] = by.get(r["status"], 0) + 1
        lines.append("registry: " + (", ".join(f"{k}={v}" for k, v in by.items()) or "empty"))
        from .protected import pilots

        p = pilots()
        lines.append("pilots: " + (", ".join(sorted(p)) if p else "none"))
        from .protected import fast_approvals

        fa = fast_approvals()
        lines.append("fast lane: " + (", ".join(sorted(fa)) if fa else "none"))
        ps = PROJECT_ROOT / "state" / "paper_summary.json"
        if ps.exists():
            for x in json.loads(ps.read_text(encoding="utf-8")).get("strategies", []):
                lines.append(f"paper {x['strategy']}: {x['return']:+.2%} over {x['days']:.1f}d, DD {x['max_drawdown']:.1%}, "
                             f"fills {x['fills']}, slip {x['avg_slip_bps'] or 0:+.2f} bps")
        ls = PROJECT_ROOT / "state" / "live_summary.json"
        if ls.exists():
            x = json.loads(ls.read_text(encoding="utf-8"))
            lines.append(f"live [{x.get('network')}]: equity ${x['equity']:,.2f}, positions {len(x['positions'])}, "
                         f"HWM ${x.get('hwm') or 0:,.2f} ({time.time() - x['updated']:.0f}s ago)")
        runs = PROJECT_ROOT / "state" / "agent_runs.jsonl"
        if runs.exists():
            last = json.loads(runs.read_text(encoding="utf-8").splitlines()[-1])
            lines.append(f"last agent run: {last['run_id']} ({len(last.get('strategies', []))} strategies, "
                         f"{len(last.get('warnings', []))} warnings)")
        return "\n".join(lines)
