"""What the GOLD app's screens get (ops/gold_app/views.py, 2026-12-25), on the made-up lane of gold_app_sample.py: the
same figures as the Discord posts, and JSON for every state of the lane, also an empty one."""
from __future__ import annotations

import json

import pytest
from gold_app_sample import IDEA, MODULES, NOW, build
from gold_helpers import gold_cfg, make_root

from botterter.fx.gold import control as C
from botterter.fx.gold.registry import GoldRegistry
from botterter.ops import gold_panel as P
from botterter.ops.gold_app.server import clean
from botterter.ops.gold_app.views import Views, lead


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    return build(tmp_path_factory.mktemp("gold_app"))


@pytest.fixture
def v(world):
    return Views(**world.views)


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
    assert next(m for m in d["modules"] if m["name"].endswith("level"))["trial"] == [12, 30]
    p, = d["positions"]
    assert (p["name"], p["side"], p["profit"]) == ("gold_sample_trend", "buy", 1240.0)
    assert NOW - p["time"] == pytest.approx(2400, abs=60)                # utc, not the server's clock
    assert d["position_count"] == 1 and d["calendar"] and set(d["health"].values()) == {"OK"}
    assert "FRB 政策金利" in {x["name"] for x in d["agenda"]} and [x["name"] for x in d["rests"]] == ["FRB 議長の講演"]
    assert all(x["from"] < x["ts"] < x["to"] for x in d["agenda"]) and d["states"] == [] and d["age_min"] < 1


def test_the_live_screen_without_an_account(tmp_path):
    root = make_root(tmp_path)
    cfg, g = gold_cfg(tmp_path, root)
    d = _json(Views(root, lambda: (cfg, g), tmp_path / "autofix", lambda: NOW).live())
    assert d["account"] is None and d["positions"] == [] and d["modules"] == [] and d["states"] and d["health"] == {}


def test_only_the_gold_questions_wait_for_an_answer(world, v):
    d = {x["kind"]: x for x in _json(v.todo())}
    assert len(v.todo()) == 3 and set(d) == {"candidate", "fix", "decision"}
    pool = f"gold_sample_pool@{world.versions['gold_sample_pool']}"
    assert d["candidate"]["key"] == pool and d["candidate"]["ref"] == f"module/{pool}"
    assert d["fix"]["key"] == "gold-20261216-040012" and "tests/test_fx_gold_screen.py" in d["fix"]["text"]
    assert d["decision"]["title"].startswith("金曜の夜の新規を") and len(d["decision"]["options"]) == 3


# ---------------------------------------------------------------- 戦略
def test_every_module_is_in_one_group_with_its_figures(world, v):
    d = _json(v.modules())
    where = {i["name"]: g["key"] for g in d["groups"] for i in g["items"]}
    assert sorted(where) == sorted([*MODULES, IDEA]) and sum(len(g["items"]) for g in d["groups"]) == len(where)
    for name, (stage, *_, text) in MODULES.items():
        want = {"queued": "gate", "failed": "out", "removed": "out"}.get(stage, stage)
        assert where[name] == want or (stage, where[name]) == ("forward", "out"), name       # no edge: it may fail
        assert next(i for g in d["groups"] for i in g["items"] if i["name"] == name)["summary"] == text
    assert where[IDEA] == "test" and d["evaluated"] == NOW - 9 * 3600 and d["slots"][1] == 30 and d["rules"]
    demo = next(i for g in d["groups"] if g["key"] == "candidate" for i in g["items"])["demo"]
    assert demo["closes"] <= demo["trades"]
    assert (demo["need_closes"], demo["first"]) == (20, False) and demo["days"] < demo["due_days"] <= demo["days"] + 10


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
    item, = _json(v.modules())["groups"][0]["items"]
    assert item["tests"] == 2 and item["last"]["status"] == "aborted" and item["ts"] is None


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


def test_an_empty_lane_gives_empty_screens(tmp_path):
    root = make_root(tmp_path)
    cfg, g = gold_cfg(tmp_path, root)
    GoldRegistry(root=root).close()
    v = Views(root, lambda: (cfg, g), tmp_path / "autofix", lambda: NOW)
    d = _json({"m": v.modules(), "r": v.reports(), "x": v.results(), "t": v.todo()})
    assert d["m"]["groups"] == [] and d["m"]["evaluated"] is None and d["r"] == {"reports": [], "comments": []}
    assert d["x"]["days"] == [] and d["x"]["trades"] == [] and d["t"] == []
    assert v.module("gold_x") is None and v.test(1) is None and v.report("x") is None
    assert C.read_control(g)["windows"] == []                            # nothing was written by looking
