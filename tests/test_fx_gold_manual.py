"""The manual of the GOLD channels on Discord (2026-12-24, ops/gold_manual.py): it names every channel, button and
command that exists, and its messages are posted once and then edited."""
from __future__ import annotations

import asyncio
import json
import re
from types import SimpleNamespace

import discord
import pytest

from gold_helpers import ROOT

from botterter.ops import discord_bot as D
from botterter.ops import gold_manual as M
from botterter.ops import gold_panel as P

IDS = {key: 10**19 + i for i, key in enumerate([*M.CHANNELS, "gold_manual"])}       # ids as long as they get
TEMPLATE = (ROOT / "scripts" / "setup_secrets.ps1").read_text(encoding="utf-8")


# ---------------------------------------------------------------- the text and the code
def test_every_gold_channel_is_described():
    in_secrets = {k.lower() for k in re.findall(r"^DISCORD_CHANNEL_(GOLD\w*)=", TEMPLATE, re.M)}
    assert in_secrets == set(IDS)
    first, *rest = M.pages(IDS)
    for key in M.CHANNELS:
        assert f"<#{IDS[key]}>" in first and re.search(rf"^##.* <#{IDS[key]}>$", "\n".join(rest), re.M)


def test_every_page_fits_in_one_message():
    for ids in (IDS, {}, {"gold": IDS["gold"]}):
        for p in M.pages(ids):
            assert p == p.strip() and 0 < len(p.encode("utf-16-le")) // 2 <= D.MAX_MSG and "{" not in p


def test_a_channel_that_is_not_set_says_where_its_posts_go():
    text = "\n".join(M.pages({"gold": 5}))
    assert "承認（専用チャンネルは未設定。<#5> に届きます）" in text
    assert "バックテスト（専用チャンネルは未設定。投稿されません）" in text
    assert "研究（専用チャンネルは未設定。投稿されません）" in M.pages({})[0]


def test_every_button_is_explained(monkeypatch):
    from botterter.agent import fixer

    monkeypatch.setattr(fixer, "load_decisions", lambda path=None: {"items": {}})

    async def words():
        out = [label for label, _ in P.REST.values()] + ["再開する"]                   # the question under 再開
        for view in (P.GoldPanelView(None), D.GoldView(None, "gold_x@1"), D.GoldLiveView(None, "halt"),
                     D.GoldLiveView(None, "module", "gold_x@1"), D.AutofixView(None, "x", "autofix"),
                     D.AutofixView(None, "x", "decision")):
            out += [c.label if isinstance(c, discord.ui.Button) else c.placeholder for c in view.children]
        return out
    text = "\n".join(M.pages(IDS))
    found = asyncio.run(words())
    assert len(found) >= 20 and [w for w in found if w not in text] == []


def test_the_commands_are_the_ones_that_exist():
    async def names():
        bot = D.OpsBot({"DISCORD_GUILD_ID": "1", "DISCORD_CHANNEL_ALERTS": "2", "DISCORD_CHANNEL_APPROVALS": "3",
                        "DISCORD_CHANNEL_DAILY": "4", "DISCORD_CHANNEL_GOLD_MANUAL": "6"}, asyncio.Queue())
        try:
            return {c.name for c in bot.tree.get_commands(guild=bot.guild)}, bot.ch_ids["gold_manual"]
        finally:
            await bot.close()
    have, channel = asyncio.run(names())
    told = set(re.findall(r"`/(\w+)`", "\n".join(M.pages(IDS))))
    assert channel == 6 and told <= have and {n for n in have if n.startswith("gold")} <= told


def test_the_research_times_are_the_scheduled_ones():
    script = (ROOT / "scripts" / "install_agent_task.ps1").read_text(encoding="utf-8")
    times = re.findall(r'"(\d\d):00"', re.search(r'"gold" = @\(([^)]*)\)', script)[1])
    assert "・".join(f"{int(t)} 時" for t in times) in "\n".join(M.pages(IDS))


# ---------------------------------------------------------------- the messages
class Message:
    def __init__(self, ch, id_, content):
        self.ch, self.id, self.content = ch, id_, content

    async def edit(self, content):
        self.ch.log.append(("edit", self.id))
        self.content = content

    async def delete(self):
        self.ch.log.append(("delete", self.id))
        del self.ch.messages[self.id]


class Channel:
    def __init__(self):
        self.log, self.messages, self.n, self.fail_at = [], {}, 100, None

    async def fetch_message(self, i):
        if i not in self.messages:
            raise discord.NotFound(SimpleNamespace(status=404, reason="x"), "Unknown Message")
        return self.messages[i]

    async def send(self, text, silent=False):
        assert silent                                                   # a manual never rings
        if len(self.messages) == self.fail_at:
            raise discord.Forbidden(SimpleNamespace(status=403, reason="x"), "Missing Permissions")
        self.n += 1
        m = Message(self, self.n, text)
        self.log.append(("send", m.id))
        self.messages[m.id] = m
        return m

    def texts(self):
        return [m.content for _, m in sorted(self.messages.items())]


@pytest.fixture
def bot(tmp_path):
    ch, events = Channel(), asyncio.Queue()

    async def ready():
        return None
    return SimpleNamespace(ch=ch, events=events, ch_ids={"gold": 5, "gold_manual": 6}, wait_until_ready=ready,
                           get_channel=lambda i: ch if i == 6 else None, path=tmp_path / "gold_manual.json")


def _show(bot, pages, monkeypatch):
    monkeypatch.setattr(M, "pages", lambda ch_ids: pages)
    bot.ch.log.clear()
    asyncio.run(M.show(bot, bot.path))
    assert bot.ch.texts() == pages                                      # in order, nothing twice
    assert json.loads(bot.path.read_text(encoding="utf-8"))["messages"] == sorted(bot.ch.messages)
    return [what for what, _ in bot.ch.log]


def test_the_messages_are_posted_once_and_then_edited(bot, monkeypatch):
    assert _show(bot, ["a", "b", "c"], monkeypatch) == ["send"] * 3
    assert _show(bot, ["a", "b", "c"], monkeypatch) == []               # the next start of ops: nothing new
    assert _show(bot, ["a", "B", "c"], monkeypatch) == ["edit"]
    assert _show(bot, ["a", "B", "c", "d"], monkeypatch) == ["send"]
    assert _show(bot, ["a", "B"], monkeypatch) == ["delete"] * 2


def test_a_deleted_message_is_made_up_for_in_order(bot, monkeypatch):
    _show(bot, ["a", "b", "c"], monkeypatch)
    del bot.ch.messages[min(bot.ch.messages)]
    assert _show(bot, ["a", "b", "c"], monkeypatch) == ["edit", "edit", "send"]


def test_a_fault_is_told_and_the_next_start_goes_on_from_there(bot, monkeypatch):
    monkeypatch.setattr(M, "pages", lambda ch_ids: ["a", "b", "c"])
    monkeypatch.setattr(M.show, "__defaults__", (bot.path,))
    bot.ch.fail_at = 1
    asyncio.run(M.keep(bot))
    ev = bot.events.get_nowait()
    assert D.route(ev, bot.ch_ids) == "gold" and "<#6>" in ev["text"] and "403" in ev["text"] and bot.events.empty()
    bot.ch.fail_at = None
    assert _show(bot, ["a", "b", "c"], monkeypatch) == ["send"] * 2     # the first page is not posted again
    asyncio.run(M.keep(bot))
    assert bot.events.empty()
