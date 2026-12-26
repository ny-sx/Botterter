"""What the GOLD app's screens get (ops/gold_app/views.py, 2026-12-25), on the made-up lane of gold_app_sample.py: the
same figures as the Discord posts, and JSON for every state of the lane, also an empty one."""
from __future__ import annotations

import inspect
import json
import re
from datetime import datetime, timezone

import pytest
from gold_app_sample import IDEA, MODULES, NOW, build, write_status
from gold_helpers import gold_cfg, make_root

from botterter.agent.report import daily_report_path
from botterter.fx.gold import control as C
from botterter.fx.gold import live as L
from botterter.fx.gold import rehearse as RH
from botterter.fx.gold.registry import GoldRegistry
from botterter.ops import gold_live_report as LR
from botterter.ops import gold_panel as P
from botterter.ops.gold_app.server import clean
from botterter.ops.gold_app.views import LEVEL, Views, lead


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    return build(tmp_path_factory.mktemp("gold_app"))


@pytest.fixture
def v(world):
    return Views(**world.views)


@pytest.fixture(autouse=True)
def somebody_is_logged_on(monkeypatch):
    monkeypatch.setattr("botterter.ops.pc_state.user_logged_on", lambda: True)
    monkeypatch.setattr("botterter.ops.pc_state.boot_time", lambda now_s=None: None)


def _json(x):
    """As the server sends it: neither NaN nor numpy in it."""
    return json.loads(json.dumps(clean(x), allow_nan=False))


# ---------------------------------------------------------------- 本番
def test_the_live_screen_says_what_the_panel_on_discord_says(world, v):
    d = _json(v.live())
    snap = P.snapshot(world.cfg, world.g, world.root, NOW)
    panel = P.panel_text(snap)
    a = d["account"]
    assert f"残高 **{a['balance']:,.0f} 円**（含み損益 {a['equity'] - a['balance']:+,.0f} 円）" in panel
    assert set(a["nets"]) == {"今日", "今週", "今月"}
    for r in a["room"]:
        assert f"{r['left']:,.0f} 円" in panel, r["name"]
        assert 0 < r["left"] and r["whole"] > 0
    assert {m["name"] for m in d["modules"]} == {"gold_sample_trend", "gold_sample_level"}
    for m in d["modules"]:
        assert f"`{m['name']}` 通算 {m['r']:+.1f}R（{m['trades']} 回、{m['net']:+,.0f} 円）" in panel
        assert f"外す基準まで {m['left_r']:.1f}R" in panel
    trend, level = d["modules"]
    assert level["trial"] == [12, 30] and (level["trial_left"], level["trial_limit"]) == (32310.0, 30000.0)
    assert "試用の損失の枠まで あと 32,310 円（12/30 回）、外す基準まで" in panel
    assert trend["trial"] is trend["trial_left"] is trend["trial_limit"] is None
    assert d["removal"] and all(isinstance(x, str) for x in d["removal"])
    p, = d["positions"]
    assert (p["name"], p["side"], p["profit"]) == ("gold_sample_trend", "buy", 1240.0)
    assert (p["version"], p["tag"]) == (world.versions["gold_sample_trend"], "") and trend["tag"] == level["tag"] == ""
    assert NOW - p["time"] == pytest.approx(2400, abs=60)                # utc, not the server's clock
    assert d["position_count"] == 1 and d["calendar"] and set(d["health"].values()) == {"OK"}
    assert "FRB 政策金利" in {x["name"] for x in d["agenda"]} and [x["name"] for x in d["rests"]] == ["FRB 議長の講演"]
    assert all(x["from"] < x["ts"] < x["to"] for x in d["agenda"]) and d["states"] == [] and d["age_min"] < 1
    rest, = d["rests"]                                                  # what the buttons need
    assert re.fullmatch(r"\d+-\d+", rest["key"]) and not rest["on"] and not d["paused"] and not d["held"]
    assert {m["key"] for m in d["removable"]} == {f"{m['name']}@{m['version']}" for m in d["modules"]}
    assert d["next_day"] > NOW and d["day_until"] is None
    assert not d["stopped"] and not d["closed"] and d["opens"] is d["why"] is None and not d["restart"]
    assert d["lanes"] == [{"name": n, "word": "OK", "text": ""} for n in ("フォワードの EA", "自動処理")]


def test_the_rules_of_a_rehearsal_are_not_those_of_the_real_account(tmp_path, monkeypatch):
    v = Views(**build(tmp_path).views)
    assert "ゲートからやり直し" in v.live()["removal"][-1]
    monkeypatch.setattr(RH, "running", lambda root=None: {"modules": 2})
    assert "リハーサルの中だけ" in v.live()["removal"][-1]


def test_stopped_is_what_only_a_human_lifts(tmp_path, monkeypatch):
    """(2026-12-25) held is also true in a rest and with paused entries: the pages said 停止中 for them."""
    w = build(tmp_path)
    monkeypatch.setattr("time.time", lambda: NOW)
    live = lambda: Views(**w.views).live()                                                        # noqa: E731
    C.set_pause(w.g, True)
    C.add_window(w.g, NOW - 60, NOW + 600, "x")
    d = live()
    assert d["held"] and d["paused"] and d["stopped"] is False
    L.kill_live(w.g, True, "app:1")
    assert live()["stopped"] is True
    L.kill_live(w.g, False)
    for p in (L.common_files(w.g) / C.KILL_ALL_FILE, L.host_dir(w.g) / "halt_123456.txt"):
        p.write_text("week_loss: x\t1\n", encoding="utf-8")
        assert live()["stopped"] is True
        p.unlink()
    assert live()["stopped"] is False


def test_the_live_screen_knows_when_the_market_opens(tmp_path):
    w = build(tmp_path)

    def live(now, **status):
        write_status(w.g, now, 250000.0, 0.0, 0.0, **status)
        return _json(Views(**{**w.views, "clock": lambda: now}).live())
    late = datetime(2026, 12, 16, 22, 10, tzinfo=timezone.utc).timestamp()                     # 07:10 in Japan
    d = live(late)
    assert d["closed"] and d["opens"] == datetime(2026, 12, 16, 23, 5, tzinfo=timezone.utc).timestamp()
    assert d["states"] == []                                         # the 7:00 report would copy a line of its own
    holiday = datetime(2026, 12, 25, 12, tzinfo=timezone.utc).timestamp()
    d = live(holiday, server_time=C.server_now(w.g, holiday) - 50000)
    assert d["closed"] and d["opens"] is None
    assert live(NOW, day_halted="1")["day_until"] == C.next_day_utc_s(w.g, NOW)     # what a rest does not end
    for status in ({"connected": "0"}, {"ts_utc": int(late) - 1200}):                          # it says nothing of now
        d = live(late, **status)
        assert d["closed"] is False and d["opens"] is None and d["states"]


def test_a_silent_ea_is_explained_on_the_live_screen(tmp_path, monkeypatch):
    w = build(tmp_path)
    write_status(w.g, NOW - 1200, 250000.0, 0.0, 0.0)
    d = _json(Views(**w.views).live())
    assert set(d["health"].values()) == {"不明"} and d["restart"] and "XM のサーバー" in d["why"] and not d["closed"]
    monkeypatch.setattr("botterter.ops.pc_state.user_logged_on", lambda: False)
    d = _json(Views(**w.views).live())
    assert "誰もログオンしていません" in d["why"] and not d["restart"]


def test_the_lanes_nobody_looks_at_are_on_their_screens(tmp_path):
    w = build(tmp_path)
    (w.root / "state" / "gold_watch.json").write_text(json.dumps({"alerted": {"fwd_stale": 1.0}}), encoding="utf-8")
    v = Views(**w.views)
    demo, worker = _json(v.live())["lanes"]
    assert (demo["name"], demo["word"], worker["word"]) == ("フォワードの EA", "NG", "OK")
    assert "応答がありません" in demo["text"]
    assert _json(v.forward())["host"] == demo


def test_a_stopped_account_is_told_by_its_level_not_by_a_picture(tmp_path):
    w = build(tmp_path)
    write_status(w.g, w.now, 250000.0, 0.0, 0.0, terminal_trade_allowed="0")
    L.kill_live(w.g, True, "app:1")
    C.set_pause(w.g, True)
    d = _json(Views(**w.views).live())
    assert [x["level"] for x in d["states"]] == ["stop", "fault", "fault", "hold"] and d["paused"] and d["held"]
    assert d["states"][0]["text"].startswith("**全停止中**")


def test_every_state_of_the_account_has_a_level():
    used = set(re.findall(r'\(f?"(\W)", ', inspect.getsource(P.states)))
    assert used and used <= set(LEVEL), used - set(LEVEL)


def test_the_live_screen_without_an_account(tmp_path):
    root = make_root(tmp_path)
    cfg, g = gold_cfg(tmp_path, root)
    d = _json(Views(root, lambda: (cfg, g), tmp_path / "autofix", lambda: NOW).live())
    assert d["account"] is None and d["positions"] == [] and d["modules"] == [] and d["states"] and d["health"] == {}
    assert not d["restart"] and d["why"] is None and [x["name"] for x in d["lanes"]] == ["自動処理"]


def test_only_the_gold_questions_wait_for_an_answer(world, v):
    d = {x["kind"]: x for x in _json(v.todo())}
    assert len(v.todo()) == 3 and set(d) == {"candidate", "fix", "decision"}
    pool = f"gold_sample_pool@{world.versions['gold_sample_pool']}"
    assert d["candidate"]["key"] == pool and d["candidate"]["ref"] == f"module/{pool}"
    assert d["fix"]["key"] == "gold-20261216-040012" and "tests/test_fx_gold_screen.py" in d["fix"]["text"]
    assert d["decision"]["title"].startswith("金曜の夜の新規を") and len(d["decision"]["options"]) == 3


def test_a_question_can_be_found_by_its_post_also_after_its_answer(world, v, monkeypatch):
    pool = f"module/gold_sample_pool@{world.versions['gold_sample_pool']}"
    assert v.question(pool)["kind"] == "candidate" and "answer" not in v.question(pool)
    key = next(t["key"] for t in v.todo() if t["kind"] == "decision")
    assert v.question(f"decision/{key}")["options"] and "answer" not in v.question(f"decision/{key}")
    items = v.decisions()["items"]
    monkeypatch.setattr(v, "decisions", lambda: {"items": {
        key: {**items[key], "status": "resolved", "answer": "2 時まで"}, "hl": {"question": "?", "domains": ["hl"]}}})
    d = _json(v.question(f"decision/{key}"))
    assert d["answer"] == "2 時まで" and len(d["options"]) == 3 and all(t["kind"] != "decision" for t in v.todo())
    assert v.question("decision/hl") is None and v.question("decision/nope") is None
    assert v.question("module/gold_x@v1") is None and v.question(None) is None


# ---------------------------------------------------------------- 戦略, フォワード, バックテスト
def test_the_strategies_tab_has_every_strategy_once_by_how_far_it_came(world, v):
    d = _json(v.strategies())
    where = {i["name"]: g["key"] for g in d["groups"] for i in g["items"]}
    assert d["count"] == len(where) == sum(len(g["items"]) for g in d["groups"]) == len(MODULES) + 1
    key = {"queued": "next", "failed": "out", "removed": "out"}
    for name, (stage, *_, text) in MODULES.items():
        assert where[name] == key.get(stage, stage) or (stage, where[name]) == ("forward", "out"), name  # it may fail
        i = next(i for g in d["groups"] for i in g["items"] if i["name"] == name)
        assert i["summary"] == text and i["version"] == world.versions[name] and i["status_ja"]
    assert where[IDEA] == "test"
    assert [g["key"] for g in d["groups"]] == [k for k in ("live", "candidate", "forward", "next", "test", "out")
                                               if k in where.values()]
    idea = next(i for g in d["groups"] for i in g["items"] if i["name"] == IDEA)
    assert idea["tests"] == 3 and idea["last"] == {"net": None, "r": None} and idea["demo"] is idea["live"] is None
    live = d["groups"][0]["items"]
    shown = {m["name"]: m for m in _json(v.live())["modules"]}
    assert {i["name"]: i["live"] for i in live} == shown                                # the same figures as 本番
    assert all(i["demo"]["trades"] > 0 for i in live) and not d["rehearsal"]            # and those of the demo beside them
    assert [i["live"]["r"] for i in live] == sorted((i["live"]["r"] for i in live), reverse=True)


def test_a_strategy_is_listed_with_the_version_that_came_furthest(tmp_path):
    root = make_root(tmp_path)
    cfg, g = gold_cfg(tmp_path, root)
    v = Views(root, lambda: (cfg, g), tmp_path / "autofix", lambda: NOW)
    with GoldRegistry(root=root) as reg:
        for i, version in enumerate(("a" * 12, "b" * 12)):
            reg.record_run({"run_id": f"r{i}", "kind": "test", "name": "gold_two", "version": version, "params_json": {},
                            "from_date": "2026-03-01", "to_date": "2026-09-01", "started": NOW - 7200 + 3600 * i,
                            "ended": NOW - 7000 + 3600 * i, "status": "ok", "net": 100.0 * (i + 1), "net_r": i + 1.0,
                            "result_json": {}})
        group, = _json(v.strategies())["groups"]
        item, = group["items"]
        assert (group["key"], item["version"], item["tests"]) == ("test", "b" * 12, 2)              # the newer one
        assert item["last"] == {"net": 200.0, "r": 2.0}
        real = GoldRegistry.status
        with pytest.MonkeyPatch.context() as m:                         # the older one waits for its gate
            m.setattr(GoldRegistry, "status",
                      lambda reg, n, ver: "gate queued" if ver == "a" * 12 else real(reg, n, ver))
            group, = _json(v.strategies())["groups"]
            assert (group["key"], group["items"][0]["version"]) == ("next", "a" * 12)
            m.setattr(GoldRegistry, "status", lambda reg, n, ver: "something new")
            assert _json(v.strategies())["groups"][0]["key"] == "out"                   # shown in any case


def test_a_rehearsal_shows_its_account_beside_the_demo(world, v, monkeypatch):
    """The figures are those of the rehearsal's account then, and the pages say so."""
    monkeypatch.setattr("botterter.ops.gold_app.views.RH.running", lambda root: {"modules": []})
    assert _json(v.strategies())["rehearsal"] and _json(v.module("gold_sample_level"))["rehearsal"]


def test_the_forward_tab_has_what_the_demo_decides_about_with_its_progress(world, v):
    d = _json(v.forward())
    where = {i["name"]: g["key"] for g in d["groups"] for i in g["items"]}
    assert d["groups"][0]["key"] == "candidate"                                         # what waits for an answer first
    for name, (stage, *_, text) in MODULES.items():
        if stage in ("queued", "failed", "removed", "live"):                # live ones run on the demo too: 戦略 has them
            assert name not in where, name
        else:
            assert where.get(name) == stage or stage == "forward", name             # no edge: it may fail its gate
            assert name not in where or next(i for g in d["groups"] for i in g["items"]
                                             if i["name"] == name)["summary"] == text
    assert d["evaluated"] == NOW - 9 * 3600 and d["slots"][1] == 30 and d["rules"]
    items = [i for g in d["groups"] for i in g["items"]]
    assert d["modules"] == len(items) and d["trades"] == sum(i["demo"]["trades"] for i in items) > 0
    assert d["curve"][-1][1] == pytest.approx(d["net"], abs=1) and d["curve"][-1][2] == pytest.approx(d["r"], abs=0.01)
    assert d["r"] == pytest.approx(sum(i["demo"]["r"] for i in items), abs=0.01)
    demo = d["groups"][0]["items"][0]["demo"]
    assert demo["closes"] <= demo["trades"]
    assert (demo["need_closes"], demo["first"]) == (20, False) and demo["days"] < demo["due_days"] <= demo["days"] + 10


def test_the_backtest_tab_has_the_tests_and_the_gates_newest_first(world, v):
    d = _json(v.backtests())
    with GoldRegistry(root=world.root) as reg:
        ids = sorted((r["id"] for r in reg.runs(kind="test")), reverse=True)
    assert d["count"] == len(ids) and [t["id"] for t in d["tests"]] == ids
    top = d["tests"][0]
    assert top["name"] == IDEA and top["why"] and top["net"] is None                         # it ran out of time
    done = next(t for t in d["tests"] if t["name"] == "gold_sample_pool")
    assert done["why"] is None and done["summary"] == MODULES["gold_sample_pool"][-1]
    assert done["trades"] > 0 and done["pf"] > 0 and 0 < done["win_rate"] < 1 and done["r"]
    gates = d["gates"]
    assert sorted(i["name"] for i in gates) == sorted(MODULES) and gates[0]["name"] == "gold_sample_next"
    assert gates[0]["gate"] is None and {i["gate"]["passed"] for i in gates[1:]} == {True, False}
    times = [i["gate"]["ts"] for i in gates[1:]]
    assert times == sorted(times, reverse=True)


# ---------------------------------------------------------------- one module, one test
def test_a_module_with_its_whole_history(world, v):
    d = _json(v.module("gold_sample_pool"))
    assert d["version"] == world.versions["gold_sample_pool"] and d["status"] == "candidate"
    assert [s["ts"] for s in d["steps"]] == sorted(s["ts"] for s in d["steps"])
    assert [s["text"] for s in d["steps"]] == ["ゲートに送った", "ゲートに合格", "デモに組み込み", "本番候補の条件を満たした"]
    assert d["steps"][-1]["why"].startswith("22 営業日")
    r = d["result"]
    assert r["passed"] and len(r["folds"]) == 7 and r["folds"][-1]["final"] and sum(f["used"] for f in r["folds"]) == 3
    assert {c["used"] for c in r["checks"]} == {True, False} and all(c["ok"] for c in r["checks"] if c["used"])
    assert r["curve"][-1][1] == pytest.approx(r["stats"]["net"], abs=1) and len(r["grid"]) == 2
    assert sum(g["chosen"] for g in r["grid"]) == 1 and r["stats"]["months"] and r["stats"]["reasons"]
    t = d["demo_trades"]
    assert len(t["trades"]) == d["demo"]["trades"] and t["curve"][-1][2] == pytest.approx(d["demo"]["r"], abs=0.01)
    assert t["trades"][0]["closed"] >= t["trades"][-1]["closed"] and t["trades"][0]["side"] in ("買い", "売り")
    assert d["tests"] and d["timeframe"] == "M15" and d["params"][0]["name"] == "fast"


def test_the_recorded_reasons_are_shown_in_japanese(world, v, monkeypatch):
    """(2026-12-25) Records from before have an English reason: forward.reason_ja knows them."""
    asked = []
    monkeypatch.setattr("botterter.fx.gold.forward.reason_ja", lambda why: asked.append(why) or "理由: " + why)
    steps = _json(v.module("gold_sample_pool"))["steps"]
    assert steps[-1]["why"].startswith("理由: 22 営業日") and all(asked)             # what has none is not asked for
    assert [s.get("why") for s in steps[:-1]] == [None] * 3


def test_the_page_of_a_strategy_says_in_japanese_what_it_is_about(world, v):
    d = _json(v.module("gold_sample_trend"))
    assert list(d["details"]) == ["why", "entry", "exit", "weak"] and d["rationale"] is None
    assert d["live"] == next(m for m in _json(v.live())["modules"] if m["name"] == "gold_sample_trend")
    assert d["live"]["left_r"] > 0 and d["demo"] and not d["rehearsal"]
    assert "weak" not in _json(v.module(IDEA))["details"] and _json(v.module(IDEA))["live"] is None


def test_the_english_original_shows_only_while_nothing_is_written_in_japanese(tmp_path):
    w = build(tmp_path)
    v, f = Views(**w.views), w.root / "strategies" / "gold" / "details_ja.yaml"
    f.write_text("gold_sample_trend: 数日の勢いに乗ります\n", encoding="utf-8")
    d = _json(v.module("gold_sample_trend"))
    assert d["details"] == {"why": "数日の勢いに乗ります"} and d["rationale"] is None
    d = _json(v.module("gold_sample_level"))
    assert d["details"] == {} and d["rationale"]


def test_a_failed_and_an_untested_module_and_an_unknown_one(world, v):
    d = _json(v.module("gold_sample_orb"))
    assert not d["result"]["passed"] and any(not c["ok"] for c in d["result"]["checks"]) and d["demo"] is None
    d = _json(v.module("gold_sample_next"))
    assert d["result"] is None and d["gate"] is None and [s["text"] for s in d["steps"]] == ["ゲートに送った"]
    d = _json(v.module(IDEA))
    assert d["steps"] == [] and d["demo_trades"] is None and len(d["tests"]) == 3
    assert v.module("gold_nothing") is None and v.module("gold_sample_orb@nope") is None


def test_one_backtest_and_one_that_ended_without_a_result(world, v):
    with GoldRegistry(root=world.root) as reg:
        rows = {r["run_id"]: r["id"] for r in reg.runs(IDEA)}
    d = _json(v.test(rows["idea-0"]))
    assert d["name"] == IDEA and d["stats"]["trades"] == d["trades"] and d["curve"] and not d["failed"]
    assert d["curve"][-1][1] == pytest.approx(d["net"], abs=1) and d["params"] == "hold=30"
    d = _json(v.test(rows["idea-2"]))
    assert d["stats"] is None and d["curve"] == [] and d["failed"] and v.test(10 ** 6) is None


def test_a_backtest_that_was_cut_off(tmp_path):
    """The PC stopped while it ran: recorded without an end, an older one also without a start."""
    root = make_root(tmp_path)
    cfg, g = gold_cfg(tmp_path, root)
    v = Views(root, lambda: (cfg, g), tmp_path / "autofix", lambda: NOW)
    with GoldRegistry(root=root) as reg:
        ids = [reg.record_run({"run_id": f"cut-{i}", "kind": "test", "name": "gold_cut", "version": "c" * 12,
                               "params_json": {}, "from_date": "2026-03-01", "to_date": "2026-09-01", "started": began,
                               "status": "aborted", "result_json": {"message": "the PC or the process stopped before "
                                                                               "the run was recorded"}})
               for i, began in enumerate((NOW, None))]
    pages = [_json(v.test(i)) for i in ids]
    assert [d["ts"] for d in pages] == [NOW, None] and pages[0]["failed"].startswith("中断: ")
    rows = _json(v.backtests())["tests"]
    assert [r["ts"] for r in rows] == [None, NOW] and all(r["why"] and r["net"] is None for r in rows)


# ---------------------------------------------------------------- 研究
def test_the_reports_with_their_comments(world, v):
    d = _json(v.reports())
    assert [r["run_id"] for r in d["reports"]] == world.runs[::-1]
    top = d["reports"][0]
    assert top["gates"] == ["gold_sample_next"] and top["tests"] == 6 and top["comments"] == 1
    assert top["lead"].startswith("前回送ったゲート") and "**" not in top["lead"] and "`" not in top["lead"]
    assert [(c["id"], len(c["answers"]), c["images"]) for c in d["comments"]] == [(2, 0, 1), (1, 1, 0)]
    r = _json(v.report(world.runs[5]))
    assert r["text"].startswith("# GOLD EA") and "## 今日の流れ" in r["text"]
    assert (r["older"], r["newer"]) == (world.runs[4], world.runs[6]) and [c["id"] for c in r["comments"]] == [1]
    assert _json(v.report(world.runs[0]))["older"] is None and v.report("x") is None


def test_what_went_wrong_in_a_run_is_told_once_and_in_japanese(world, v):
    """Found 2026-12-26: the page had the runner's English at its top, over the same warning in Japanese."""
    run, said = world.runs[3], "wiki のページがありません: wiki/fx_gold/gold_sample_next.md"
    assert [r["warnings"] for r in v.reports()["reports"]].count(1) == 1
    with_file = v.report(run)
    ts = with_file["ts"]
    daily_report_path(ts, world.root / "reports" / "fx_gold" / "daily").unlink()     # the runner could not write it
    without = v.report(run)
    for r in (with_file, without):
        assert "warnings" not in r and r["text"].count(said) == 1 and "## 今日の流れ" in r["text"]
        assert r["text"].index("要確認") < r["text"].index(said) < r["text"].index("詳細（英語）: wiki page missing")
        assert r["text"].count("wiki page missing") == 1
    assert "要確認" not in v.report(world.runs[2])["text"]


def test_the_first_line_of_the_work():
    assert lead("# x\n\n## コメントへの回答\nなし\n\n## 今日の流れ\n\n- **新しい** `gold_a` を送った。\n- b") == "新しい gold_a を送った。"
    assert lead("") == "" and lead("# 題\n\n本文") == "本文"


# ---------------------------------------------------------------- 成績
def test_the_results_day_by_day(world, v):
    d = _json(v.results())
    days = d["days"]
    assert [x["day"] for x in days] == sorted({x["day"] for x in days}) and days[-1]["day"] == d["today"]
    assert sum(x["trades"] for x in days) == len(d["trades"]) and days[-1]["balance"] is None
    for x in days:
        assert x["net"] == pytest.approx(x["gain"] + x["loss"], abs=0.01)
    live = v.live()["account"]
    assert days[-1]["net"] == pytest.approx(live["nets"]["今日"], abs=1)
    assert sum(x["net"] for x in days if x["day"] >= "2026-12-14") == pytest.approx(live["nets"]["今週"], abs=1)
    assert {m["name"] for m in d["modules"]} == {"gold_sample_trend", "gold_sample_level"} and d["rehearsal"] is False


def test_only_money_in_or_out_is_no_result(tmp_path):
    """(2026-12-25) A close that reached the log a day late was shown as 入出金."""
    w = build(tmp_path)
    rows = LR.read_days(w.root)
    LR.write_days([{**rows[-1], "other": 50000.0, "late": -900.0}], w.root)
    assert next(d for d in Views(**w.views).results()["days"] if d["day"] == rows[-1]["day"])["other"] == 50000.0


def test_two_versions_of_a_name_have_a_tag_everywhere(tmp_path, monkeypatch):
    w = build(tmp_path)
    name, ours = "gold_sample_trend", w.versions["gold_sample_trend"]
    real, slots = L.judge_live, GoldRegistry.slots
    monkeypatch.setattr(L, "judge_live", lambda *a, **kw: [*real(*a, **kw), {
        **next(r for r in real(*a, **kw) if r["name"] == name), "version": "beef" * 3, "magic": 79999}])
    d = _json(Views(**w.views).live())
    assert {(m["version"], m["tag"]) for m in d["modules"] if m["name"] == name} == {
        (ours, ours[:4]), ("beef" * 3, "beef")}
    assert d["positions"][0]["tag"] == ours[:4] and next(m for m in d["modules"] if m["name"] != name)["tag"] == ""
    assert {m["tag"] for m in _json(Views(**w.views).results())["modules"] if m["name"] == name} == {ours[:4], "beef"}
    monkeypatch.setattr(L, "judge_live", real)
    monkeypatch.setattr(GoldRegistry, "slots", lambda reg: {**slots(reg), 79999: (name, "beef" * 3)})
    status = GoldRegistry.status
    monkeypatch.setattr(GoldRegistry, "status",
                        lambda reg, n, ver: "approved" if ver == "beef" * 3 else status(reg, n, ver))
    d = _json(Views(**w.views).live())
    assert d["waiting"] == [{"name": name, "version": "beef" * 3, "tag": "beef"}]


def test_an_empty_lane_gives_empty_screens(tmp_path):
    root = make_root(tmp_path)
    cfg, g = gold_cfg(tmp_path, root)
    GoldRegistry(root=root).close()
    v = Views(root, lambda: (cfg, g), tmp_path / "autofix", lambda: NOW)
    d = _json({"f": v.forward(), "b": v.backtests(), "r": v.reports(), "x": v.results(), "t": v.todo()})
    assert d["f"]["groups"] == [] and d["f"]["evaluated"] is None and d["f"]["curve"] == [] and d["f"]["host"] is None
    assert d["b"] == {"count": 0, "tests": [], "gates": []} and d["r"] == {"reports": [], "comments": []}
    assert d["x"]["days"] == [] and d["x"]["trades"] == [] and d["t"] == []
    assert _json(v.strategies()) == {"count": 0, "rehearsal": False, "groups": []}
    assert v.module("gold_x") is None and v.test(1) is None and v.report("x") is None
    assert C.read_control(g)["windows"] == []                            # nothing was written by looking
