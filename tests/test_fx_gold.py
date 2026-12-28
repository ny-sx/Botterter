"""GOLD EA lane (2026-12-20): lint and generation, settings, the tester driver (fake terminal), exploration tests and
their research cut / budgets, the gate's rule and its worker, manual fallback, the journal scan."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest
import yaml

from gold_helpers import (ROOT, FakeLauncher, gold_cfg, make_root, module_text, synthetic_trades, write_ideas,
                          write_module, write_outputs)

from botterter.fx.gold import gate as G
from botterter.fx.gold import tester as T
from botterter.fx.gold.mql import (LintError, load_module, load_pinned, parse_params, pin_module, render_test_wrapper,
                                   set_file_text, strip_code, pinned_dir)
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import (LIMIT_KEYS, load_gold_limits, load_gold_settings, paths, render_limits_mqh)


@pytest.fixture
def root(tmp_path):
    return make_root(tmp_path)


@pytest.fixture(autouse=True)
def no_research_env(monkeypatch):
    for k in ("BOTTERTER_RESEARCH_CUTOFF_MS", "BOTTERTER_BULK_CUTOFF_MS", G.RUN_ENV):
        monkeypatch.delenv(k, raising=False)


# ---------------------------------------------------------------- lint and generation
def test_template_lints_and_renders_a_test_wrapper(root):
    m = load_module(root / "strategies" / "gold" / "_template.mqh", root, allow_template=True)
    assert m.name == "gold_template" and m.timeframe == "M5" and m.class_name == "CGoldTemplate"
    assert len(m.grid()) == 2 and m.defaults()["slow"] == 50
    w = render_test_wrapper(m, 0.1, root)
    assert "{{" not in w and "new CGoldTemplate()" in w and 'SetParam("slow", P_slow)' in w
    assert f'"{m.version}"' in w and "PERIOD_M5" in w and "BG_MAGIC_BASE" in w
    assert "#include <Botterter/Gold/Modules/gold_template_" in w
    s = set_file_text({"slow": 100.0, "fast": 20.0}, "t1", 0.1)
    assert s.splitlines()[:3] == ["RunId=t1", "FixedLots=0.1", "ProbeOnly=false"] and "P_slow=100.0" in s
    assert parse_params("slow=100", m)["slow"] == 100.0
    with pytest.raises(ValueError):
        parse_params("nope=1", m)


def test_a_template_needs_copying_and_names_must_match(root):
    with pytest.raises(LintError, match="template"):
        load_module(root / "strategies" / "gold" / "_template.mqh", root)
    p = root / "strategies" / "gold" / "gold_other_name.mqh"
    p.write_text(module_text("gold_ema_cross"), encoding="utf-8")
    with pytest.raises(LintError, match="must equal the file name"):
        load_module(p, root)
    with pytest.raises(LintError, match="strategies/gold"):
        load_module(root / "research" / "x.mqh", root)


@pytest.mark.parametrize("snippet, why", [
    ('OrderSend(req, res);', "OrderSend"),
    ('int h = FileOpen("x", 0);', "FileOpen"),
    ('int h = iCustom(_Symbol, PERIOD_M5, "x");', "iCustom"),
    ('datetime t = TimeLocal();', "TimeLocal"),
    ("datetime t = D'2024.01.01';", "D'"),
    ('double b = AccountInfoDouble(ACCOUNT_BALANCE);', "AccountInfo"),
    ('long big = 1700000000;', "1700000000"),
    ('MathSrand(1);', "MathSrand"),
    ('GlobalVariableSet("x", 1);', "GlobalVariable"),
    ('WebRequest("GET", "http://x", "", 0, a, b, c);', "WebRequest"),
])
def test_lint_refuses_forbidden_calls(root, snippet, why):
    anchor = "      double f1 = ctx.Buffer(m_h_fast, 0, 1);"
    t = module_text("gold_bad_one").replace(anchor, "      " + snippet + "\n" + anchor, 1)
    assert snippet in t
    p = root / "strategies" / "gold" / "gold_bad_one.mqh"
    p.write_text(t, encoding="utf-8")
    with pytest.raises(LintError) as e:
        load_module(p, root)
    assert any(why in x for x in e.value.problems), e.value.problems


def test_lint_refuses_top_level_code_inputs_and_big_grids(root):
    cases = {
        "input": module_text("gold_bad_two", body_extra="input int X = 1;"),
        "include": module_text("gold_bad_two").replace("#include <Botterter/Gold/Framework.mqh>",
                                                        "#include <Botterter/Gold/Framework.mqh>\n#include <Trade/Trade.mqh>"),
        "grid": module_text("gold_bad_two").replace("fast: {default: 20, grid: [20]}",
                                                     "fast: {default: 20, grid: [10, 20, 30, 40, 50]}"),
        "rationale": module_text("gold_bad_two").replace("Template and plumbing check only", "x").split("RATIONALE")[0]
        + "RATIONALE: short\nPARAMS:\n  fast: {default: 20, grid: [20]}\n  slow: {default: 50, grid: [50]}\n"
          "  atr_sl: {default: 1.5, grid: [1.5]}\n  rr: {default: 1.5, grid: [1.5]}\n*/\n"
        + module_text("gold_bad_two").split("*/", 1)[1],
        "second class": module_text("gold_bad_two") + "\nclass CExtra : public CGoldSignal { };\n",
    }
    for what, text in cases.items():
        p = root / "strategies" / "gold" / "gold_bad_two.mqh"
        p.write_text(text, encoding="utf-8")
        with pytest.raises(LintError):
            load_module(p, root)


def test_strip_code_ignores_comments_and_strings_but_keeps_date_literals():
    s = strip_code('x = 1; // OrderSend(a)\n/* FileOpen */ Print("TimeLocal()"); y = D\'2024.01.01\';')
    assert "OrderSend" not in s and "FileOpen" not in s and "TimeLocal" not in s and "D'" in s
    assert len(s) == len('x = 1; // OrderSend(a)\n/* FileOpen */ Print("TimeLocal()"); y = D\'2024.01.01\';')


def test_pinned_copy_is_the_exact_version(root):
    m = load_module(write_module(root), root)
    pin_module(m, root)
    assert load_pinned(m.name, m.version, root).sha256 == m.sha256
    (root / "strategies" / "gold" / "gold_ema_cross.mqh").write_text(module_text(slow_grid=(60, 120)), encoding="utf-8")
    assert load_pinned(m.name, m.version, root).version == m.version          # the edit does not reach the pin


# ---------------------------------------------------------------- settings
def test_limits_are_strict_and_rendered_with_their_hash(root):
    lim = load_gold_limits(root)
    text = render_limits_mqh(lim, "abc123")
    assert '#define BG_LIMITS_HASH "abc123"' in text
    assert all(f"#define BG_{k.upper()} " in text for k in LIMIT_KEYS)
    p = root / "config" / "fx_gold_risk_limits.yaml"
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    p.write_text(yaml.safe_dump({**raw, "surprise": 1}), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown keys"):
        load_gold_limits(root)
    p.write_text(yaml.safe_dump({**raw, "risk_per_trade_pct": 50}), encoding="utf-8")
    with pytest.raises(ValueError, match="risk_per_trade_pct"):
        load_gold_limits(root)


def test_the_defaults_are_the_values_of_the_config():
    """2026-12-25: a line lost in config/fx.yaml must not bring an old rule back unnoticed: change both together."""
    from botterter.fx.gold.settings import _DEFAULTS

    def flat(d: dict) -> dict:
        return {(k, kk): x for k, v in d.items() for kk, x in (v.items() if isinstance(v, dict) else [("", v)])}
    own = {("tester", "terminal"), ("tester", "metaeditor"), ("tester", "common_files"), ("forward_bridge", ""),
           ("live", "terminal"), ("live", "metaeditor")}                                     # this PC's: no default
    raw = flat(yaml.safe_load((ROOT / "config" / "fx.yaml").read_text(encoding="utf-8"))["gold"])
    ours = {k: v for k, v in flat(_DEFAULTS).items() if k not in own}
    # 2026-12-28: in the config only after ops was restarted with the code that knows them (settings.py); then these go
    late = {k: ours.pop(("forward", k)) for k in ("late_from_days", "late_look_every_days")}
    slow = ours[("forward", "slow")] = dict(ours[("forward", "slow")])
    assert (late, slow.pop("late_from_days")) == ({"late_from_days": 85, "late_look_every_days": 20}, 130)
    assert {k: v for k, v in raw.items() if k not in own} == ours


def test_gold_settings_are_checked(tmp_path, root):
    _cfg, g = gold_cfg(tmp_path, root)
    assert g["gate"]["max_grid"] == 8 and g["tester"]["delay_ms"] == 250 and g["holdout_days"] == 365
    with pytest.raises(ValueError, match="max_grid"):
        gold_cfg(tmp_path, root, gold={"gate": {"max_grid": 9}})
    with pytest.raises(ValueError, match="unknown keys"):
        gold_cfg(tmp_path, root, gold={"tester": {"delay": 1}})
    with pytest.raises(ValueError, match="ea_host"):
        gold_cfg(tmp_path, root, gold={"forward_bridge": "b"}, bridges={"b": {"role": None}})


def test_fx_settings_keep_the_ea_host_bridge_away_from_the_engine(tmp_path):
    from botterter.fx.settings import load_fx_settings

    raw = yaml.safe_load((ROOT / "config" / "fx.yaml").read_text(encoding="utf-8"))
    assert raw["bridges"]["xm_gold_fwd"]["role"] == "ea_host" and raw["bridges"]["xm_gold_fwd"]["collect"] is False
    assert raw["dukascopy"]["xm_map"]["GOLD"] == "XAUUSD"
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    bad = json.loads(json.dumps(raw))
    bad["bridges"]["xm_gold_fwd"]["collect"] = True
    (cfg_dir / "fx.yaml").write_text(yaml.safe_dump(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="ea_host"):
        load_fx_settings(tmp_path)
    bad = json.loads(json.dumps(raw))
    bad["engine"]["bridge"] = "xm_gold_fwd"
    (cfg_dir / "fx.yaml").write_text(yaml.safe_dump(bad), encoding="utf-8")
    with pytest.raises(ValueError):
        load_fx_settings(tmp_path)
    g = load_gold_settings(load_fx_settings())        # the repo's own config is valid
    assert g["forward_bridge"] == "xm_gold_fwd"


def test_fx_history_uses_xm_names_for_xm_symbols():
    from botterter.fx import xm_history
    from botterter.fx.history import FxHistory

    h = FxHistory({"server_time": "ny_close", "dukascopy": {"xm_map": {"GOLD": "XAUUSD"}}}, con=None)
    assert h.xm_symbol("GOLD") == "GOLD" and h.instrument("GOLD") == "XAUUSD"
    assert h.xm_symbol("XAUUSD") == xm_history.xm_name("XAUUSD")
    assert "M1" in __import__("botterter.fx.history", fromlist=["SOURCE"]).SOURCE


# ---------------------------------------------------------------- the tester driver
def test_ini_and_set_files_follow_the_platform_start_keys(tmp_path, root):
    _cfg, g = gold_cfg(tmp_path, root)
    ini = T.ini_text(g, "Botterter\\Gold\\GoldTest_x_0123456789ab.ex5", "botterter_r.set", "M5",
                     date(2024, 1, 2), date(2024, 2, 1), "reports\\gold_r")
    for line in ("Model=4", "ExecutionMode=250", "FromDate=2024.01.02", "ToDate=2024.01.31", "Leverage=1:1000",
                 "Deposit=100000", "Currency=JPY", "UseLocal=1", "UseRemote=0", "UseCloud=0", "ShutdownTerminal=1",
                 "AllowDllImport=0", "ExpertParameters=botterter_r.set", "Symbol=GOLD", "Period=M5", "Optimization=0",
                 "Report=reports\\gold_r"):
        assert line in ini.splitlines(), line
    p = T.write_set(tmp_path / "MQL5", "a.set", "RunId=r\nP_x=1.0\n")
    raw = p.read_bytes()
    assert raw.startswith(b"\xff\xfe") and "RunId=r" in T.read_text_any(p)


def test_compile_log_needs_a_result_line():
    assert T.parse_compile_log("x\nResult: 0 errors, 0 warnings") == (True, [])
    ok, errs = T.parse_compile_log("a.mqh(3,1) : error 123: 'x' - undeclared identifier\nResult: 1 errors, 0 warnings")
    assert ok is False and "undeclared" in errs[0]
    assert T.parse_compile_log("") == (None, [])


def _spec(root, name="gold_ema_cross", f=date(2024, 1, 1), t=date(2024, 3, 1), kind="test"):
    m = load_module(write_module(root, name), root)
    return T.RunSpec(kind, m, m.defaults(), f, t)


def test_a_run_with_the_fake_terminal_is_collected_and_checked(tmp_path, root):
    cfg, g = gold_cfg(tmp_path, root)
    fl = FakeLauncher(root, tmp_path / "common")
    tst = T.Tester(cfg, g, root, launcher=fl)
    spec = _spec(root)
    res = tst.run(spec)
    assert res.status == "done", res.message
    assert res.stats["trades"] == len(T.weekdays(spec.from_date, spec.to_date)) * 2
    assert res.quality == pytest.approx(1.0) and res.mismatch is None
    d = paths(root).runs / spec.run_id
    assert (d / f"{spec.run_id}.csv").exists() and (d / "tester.ini").exists()
    assert not (tmp_path / "common" / "botterter_gold" / f"{spec.run_id}.csv").exists()     # moved, not copied
    assert (tmp_path / "common" / T.NEWS_FILE).exists()
    mql5 = tmp_path / "MT5" / "MQL5"
    assert (mql5 / "Include" / "Botterter" / "Gold" / "GoldRiskLimits.mqh").exists()
    assert (mql5 / "Include" / "Botterter" / "Gold" / "Modules" / f"gold_ema_cross_{spec.module.version}.mqh").exists()
    # the same sources are not compiled again
    tst.run(T.RunSpec("test", spec.module, spec.params, spec.from_date, spec.to_date))
    assert len(fl.compiles) == 1
    rec = res.record()
    assert rec["kind"] == "test" and rec["version"] == spec.module.version and rec["trades"] == res.stats["trades"]


def test_mismatch_timeout_compile_error_and_missing_tester(tmp_path, root, no_retry_pause):
    cfg, g = gold_cfg(tmp_path, root)
    res = T.Tester(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common", tester_net_delta=5000)).run(_spec(root))
    assert res.status == "done" and "by the tester" in res.mismatch
    res = T.Tester(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common", mode="timeout")).run(
        _spec(root, "gold_ema_two"))
    assert res.status == "timeout"
    fl = FakeLauncher(root, tmp_path / "common", compile_out="x.mqh(1,1) : error 1: bad\nResult: 1 errors, 0 warnings")
    res = T.Tester(cfg, g, root, launcher=fl).run(_spec(root, "gold_ema_three"))
    assert res.status == "compile_error" and "bad" in res.message
    fl = FakeLauncher(root, tmp_path / "common", compile_out="nothing")
    with pytest.raises(T.TesterUnavailable, match="wrote no result"):
        T.Tester(cfg, g, root, launcher=fl).run(_spec(root, "gold_ema_four"))
    (tmp_path / "x").mkdir()
    cfg2, g2 = gold_cfg(tmp_path / "x", root, install=False)
    with pytest.raises(T.TesterUnavailable, match="not installed"):
        T.Tester(cfg2, g2, root, launcher=FakeLauncher(root, tmp_path / "common")).run(_spec(root, "gold_ema_five"))


def test_a_summary_of_another_build_fails_the_run(tmp_path, root):
    cfg, g = gold_cfg(tmp_path, root)
    spec = _spec(root)

    class Wrong(FakeLauncher):
        def run_terminal(self, terminal, ini, timeout_s):
            out = super().run_terminal(terminal, ini, timeout_s)
            p = self.common / "botterter_gold" / f"{spec.run_id}_summary.csv"
            p.write_text(p.read_text(encoding="utf-8").replace("limits_hash,", "limits_hash,zz"), encoding="utf-8")
            return out

    res = T.Tester(cfg, g, root, launcher=Wrong(root, tmp_path / "common")).run(spec)
    assert res.status == "failed" and "risk limits" in res.message


def test_the_release_file_uses_each_releases_own_server_time(tmp_path):
    from botterter.fx.servertime import utc_to_server_ms

    data = tmp_path / "data"
    (data / "fx_calendar").mkdir(parents=True)
    winter = int(pd.Timestamp("2024-01-12 13:30", tz="UTC").value // 1_000_000)
    summer = int(pd.Timestamp("2024-07-05 12:30", tz="UTC").value // 1_000_000)
    pd.DataFrame({"ts": [winter, summer, summer], "currency": ["USD", "USD", "EUR"], "importance": [3, 3, 3],
                  "time_mode": [0, 0, 0]}).to_parquet(data / "fx_calendar" / "calendar.parquet")
    n = T.write_news_file(tmp_path / "common", {"server_time": "ny_close", "bridges": {}}, data)
    lines = (tmp_path / "common" / T.NEWS_FILE).read_text(encoding="utf-8").splitlines()
    assert n == 2 and lines[0] == "time_server\tcurrency\timportance\tevent_code"
    srv = [int(x.split("\t")[0]) for x in lines[1:]]
    assert srv[0] - winter // 1000 == 2 * 3600 and srv[1] - summer // 1000 == 3 * 3600
    assert srv == [int(v) // 1000 for v in utc_to_server_ms(pd.Series([winter, summer]).to_numpy(), "ny_close")]


def test_the_release_file_is_in_time_order_with_event_codes(tmp_path):
    """(2026-12-22) News.mqh gives the major releases (their event code) the wider window: the file carries it."""
    data = tmp_path / "data"
    (data / "fx_calendar").mkdir(parents=True)
    a = int(pd.Timestamp("2024-07-05 12:30", tz="UTC").value // 1_000_000)
    b = int(pd.Timestamp("2024-01-12 13:30", tz="UTC").value // 1_000_000)
    pd.DataFrame({"ts": [a, b], "currency": ["USD", "USD"], "importance": [3, 3], "time_mode": [0, 0],
                  "event_code": ["nonfarm-payrolls", None]}).to_parquet(data / "fx_calendar" / "calendar.parquet")
    T.write_news_file(tmp_path / "common", {"server_time": "ny_close", "bridges": {}}, data)
    rows = [x.split("\t") for x in (tmp_path / "common" / T.NEWS_FILE).read_text(encoding="utf-8").splitlines()[1:]]
    assert [r[3] for r in rows] == ["", "nonfarm-payrolls"] and int(rows[0][0]) < int(rows[1][0])


def _anchor_file(path, off_h, code="nonfarm-payrolls", minute=30):
    """A calendar export of six payrolls (08:30 New York) whose times carry one offset of off_h hours over UTC."""
    head = ("value_id\tevent_id\ttime_server\ttime_mode\tcurrency\tcountry\timportance\tsector\tevent_code\tname\t"
            "actual\tforecast\tprev\trevised_prev\tunit\tmultiplier\n")
    utc = [int(pd.Timestamp(f"{d} 08:{minute}", tz="America/New_York").timestamp()) for d in (
        "2026-07-02", "2026-08-07", "2026-09-04", "2026-10-02", "2026-11-06", "2026-12-04")]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(head + "".join(f"{i}\t9\t{int(u + off_h * 3600)}\t0\tUSD\tUS\t3\t4\t{code}\tn\t\t\t\t\t0\t0\n"
                                   for i, u in enumerate(utc)), encoding="utf-8")
    return [u * 1000 for u in utc]


@pytest.mark.parametrize("off_h", [0, 2, 3])
def test_a_calendar_export_is_read_with_its_own_offset(tmp_path, off_h):
    """2026-12-23: an export 3 s after the terminal's start was in UTC and every tester window came 2 h early."""
    from botterter.fx.calendar import anchors_ok, read_tsv

    want = _anchor_file(tmp_path / "h.tsv", off_h)
    cal = read_tsv(tmp_path / "h.tsv", "ny_close")
    assert cal["ts"].tolist() == want and anchors_ok(cal)


def test_a_calendar_with_an_impossible_offset_is_never_used(tmp_path):
    from botterter.fx.calendar import HISTORY, LAKE_FILE, CalendarOffsetError, ingest, read_tsv
    from botterter.fx.gold.cli import calendar_step

    cfg = {"server_time": "ny_close", "bridges": {"b": {"terminal": str(tmp_path / "t" / "terminal64.exe")}}}
    f = tmp_path / "t" / "MQL5" / "Files" / HISTORY
    _anchor_file(f, 2)
    assert ingest(cfg, tmp_path / "data") == 6 and calendar_step(cfg) == []
    before = (tmp_path / "data" / LAKE_FILE).read_bytes()
    _anchor_file(f, 5)
    with pytest.raises(CalendarOffsetError):
        read_tsv(f, "ny_close")
    assert ingest(cfg, tmp_path / "data") == 0 and (tmp_path / "data" / LAKE_FILE).read_bytes() == before
    with pytest.raises(T.CalendarWrong):
        T.write_news_file(tmp_path / "common", cfg, None)
    assert not (tmp_path / "common" / T.NEWS_FILE).exists() and "FAILED" in calendar_step(cfg)[0]


def test_a_shifted_lake_calendar_stops_the_tester(tmp_path):
    p = tmp_path / "data" / "fx_calendar" / "calendar.parquet"
    p.parent.mkdir(parents=True)
    ts = int(pd.Timestamp("2026-12-04 11:30", tz="UTC").value // 1_000_000)           # 13:30 is right
    pd.DataFrame({"ts": [ts], "currency": ["USD"], "importance": [3], "time_mode": [0],
                  "event_code": ["nonfarm-payrolls"]}).to_parquet(p)
    with pytest.raises(T.TesterBusy):
        T.write_news_file(tmp_path / "common", {"server_time": "ny_close", "bridges": {}}, tmp_path / "data")


def test_the_limits_carry_the_major_releases_and_the_live_halts(root):
    from botterter.fx.gold.settings import load_gold_limits, limits_path, render_limits_mqh

    lim = load_gold_limits(root)
    assert "nonfarm-payrolls" in lim["news_major_codes"] and lim["news_major_after_min"] >= lim["news_after_min"]
    mqh = render_limits_mqh(lim, "h")
    for k in ("BG_LIVE_WEEK_LOSS_PCT", "BG_LIVE_MONTH_LOSS_PCT", "BG_LIVE_PEAK_DD_PCT", "BG_LIVE_ACCOUNT_STOP_PCT",
              "BG_NEWS_MAJOR_BEFORE_MIN", "BG_NEWS_CALENDAR_STALE_MIN"):
        assert f"#define {k} " in mqh
    assert '#define BG_NEWS_MAJOR_CODES "nonfarm-payrolls,' in mqh
    p = limits_path(root)
    p.write_text(p.read_text(encoding="utf-8").replace("news_major_codes: [", "news_major_codes: [Bad Code, "),
                 encoding="utf-8")
    with pytest.raises(ValueError, match="news_major_codes"):
        load_gold_limits(root)


# ---------------------------------------------------------------- exploration tests: research cut and budgets
def test_research_sessions_cut_the_end_and_count_the_budgets(tmp_path, root, monkeypatch):
    cfg, g = gold_cfg(tmp_path, root, gold={"budget": {"tests_per_run": 2, "tests_per_version": 3}})
    cut = pd.Timestamp("2025-06-01", tz="UTC")
    monkeypatch.setenv("BOTTERTER_RESEARCH_CUTOFF_MS", str(int(cut.value // 1_000_000)))
    monkeypatch.setenv("BOTTERTER_BULK_CUTOFF_MS", str(int(cut.value // 1_000_000)))
    monkeypatch.setenv(G.RUN_ENV, "R1")
    p = write_module(root)
    tst = T.Tester(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    res, text = G.run_test(p, None, "2025-03-01", "2026-01-01", cfg, g, root, tester=tst)
    assert "has no line in strategies/gold/summaries_ja.yaml" in text                   # what the research run forgot
    assert "has no entry in strategies/gold/details_ja.yaml" in text
    for f in ("summaries_ja.yaml", "details_ja.yaml"):
        (root / "strategies" / "gold" / f).write_text(f"{res.spec.module.name}: 説明\n", encoding="utf-8")
    assert res.spec.to_date == date(2025, 6, 1) and "cut" in text and res.spec.research_run == "R1"
    assert (root / "reports" / "fx_gold" / "tests").exists()
    res, text = G.run_test(p, "slow=100", None, None, cfg, g, root, tester=tst)
    assert "_ja.yaml" not in text
    assert res.spec.to_date == date(2025, 6, 1) and res.spec.from_date == date(2025, 6, 1) - timedelta(days=180)
    with pytest.raises(G.GoldRefused, match="tests_per_run"):
        G.run_test(p, None, None, None, cfg, g, root, tester=tst)
    monkeypatch.setenv(G.RUN_ENV, "R2")
    G.run_test(p, None, None, None, cfg, g, root, tester=tst)
    with pytest.raises(G.GoldRefused, match="tests_per_version"):
        G.run_test(p, None, None, None, cfg, g, root, tester=tst)
    with GoldRegistry(root=root) as reg:
        assert reg.count_tests(version=load_module(p, root).version) == 3 and len(reg.runs(kind="test")) == 3


def test_the_gate_request_rules(tmp_path, root, monkeypatch):
    cfg, g = gold_cfg(tmp_path, root, gold={"budget": {"gates_per_run": 1}})
    p = write_module(root)
    with pytest.raises(G.GoldRefused, match="test"):
        G.request_gate(p, g, root)
    tst = T.Tester(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    G.run_test(p, None, "2024-01-01", "2024-02-01", cfg, g, root, tester=tst)
    monkeypatch.setenv(G.RUN_ENV, "R1")
    jid = G.request_gate(p, g, root)
    m = load_module(p, root)
    assert jid >= 1 and (paths(root).state / "modules" / f"{m.name}_{m.version}.mqh").exists()
    with pytest.raises(G.GoldRefused, match="already"):
        G.request_gate(p, g, root)
    p2 = write_module(root, "gold_ema_two")
    G.run_test(p2, None, "2024-01-01", "2024-02-01", cfg, g, root, tester=tst)
    with pytest.raises(G.GoldRefused, match="gates_per_run"):
        G.request_gate(p2, g, root)
    with GoldRegistry(root=root) as reg:
        reg.taint("gold_ema_two", load_module(p2, root).version, "journal")
        assert reg.status(m.name, m.version) == "gate queued"
    monkeypatch.delenv(G.RUN_ENV)
    with pytest.raises(G.GoldRefused, match="tainted"):
        G.request_gate(p2, g, root)


# ---------------------------------------------------------------- the gate's rule on synthetic trade lists
def _results(root, trades_by_point, f, t, quality=1.0):
    m = load_module(write_module(root), root)
    out = []
    for i, tr in enumerate(trades_by_point):
        r = T.RunResult(T.RunSpec("gate", m, m.grid()[i], f, t), "done", trades=tr, quality=quality)
        r.stats = T.trade_stats(tr, 100000)
        out.append(r)
    return m, out


F, TO = date(2021, 1, 4), date(2026, 12, 1)
H = TO - timedelta(days=365)


def test_a_real_edge_passes(root, tmp_path):
    _cfg, g = gold_cfg(tmp_path, root)
    m, rs = _results(root, [synthetic_trades(F, TO, 0.25, seed=1), synthetic_trades(F, TO, 0.05, seed=2)], F, TO)
    ok, checks, s = G.evaluate(rs, m.grid(), g, 0, F, TO)
    assert ok, {k: v for k, v in checks.items() if not v[0]}
    assert s["chosen"] == 0 and s["oos_trades"] >= 200 and s["holdout_trades"] >= 50 and s["tester_slippage"] > 0
    assert len(s["folds"]) == 6 and s["params"] == m.grid()[0]


@pytest.mark.parametrize("case, failing", [
    ("no_edge", "oos_net"),
    ("holdout", "holdout"),
    ("costs", "costs_stressed"),
    ("few", "min_trades_oos"),
    ("quality", "history"),
])
def test_the_gate_fails_what_it_should(root, tmp_path, case, failing):
    _cfg, g = gold_cfg(tmp_path, root)
    q = 1.0
    if case == "no_edge":
        pts = [synthetic_trades(F, TO, -0.05, seed=3), synthetic_trades(F, TO, -0.08, seed=4)]
    elif case == "holdout":
        pts = [synthetic_trades(F, TO, 0.25, seed=5, late_edge=-0.6, late_from=H),
               synthetic_trades(F, TO, 0.2, seed=6, late_edge=-0.6, late_from=H)]
    elif case == "costs":       # an edge smaller than one more spread per trade
        pts = [synthetic_trades(F, TO, 0.02, seed=7, sd=0.05, spread_cost=60),
               synthetic_trades(F, TO, 0.015, seed=8, sd=0.05, spread_cost=60)]
    elif case == "few":
        pts = [t.iloc[::25] for t in (synthetic_trades(F, TO, 0.4, seed=9), synthetic_trades(F, TO, 0.4, seed=10))]
    else:
        pts, q = [synthetic_trades(F, TO, 0.25, seed=11), synthetic_trades(F, TO, 0.2, seed=12)], 0.6
    m, rs = _results(root, pts, F, TO, quality=q)
    ok, checks, _s = G.evaluate(rs, m.grid(), g, 0, F, TO)
    assert not ok and not checks[failing][0], checks


def test_more_trials_raise_the_dsr_bar(root, tmp_path):
    _cfg, g = gold_cfg(tmp_path, root)
    pts = [synthetic_trades(F, TO, 0.06, seed=13), synthetic_trades(F, TO, 0.05, seed=14)]
    m, rs = _results(root, pts, F, TO)
    _ok, _c, s0 = G.evaluate(rs, m.grid(), g, 0, F, TO)
    _ok, _c, s1 = G.evaluate(rs, m.grid(), g, 405, F, TO)
    assert s1["dsr"] < s0["dsr"] and s1["n_eff"] == 2 + 400 + 5
    _ok, c2, s2 = G.evaluate(rs, m.grid(), g, 5, F, TO, n_ideas=400)          # an idea weighs as much as a gate trial
    assert (s2["dsr"], s2["n_eff"], s2["n_ideas"], s2["n_prior_lane"]) == (s1["dsr"], s1["n_eff"], 400, 5)
    assert "N=407 = grid 2 + the other gate trials of the GOLD lane 5 + its research ideas 400" in c2["deflated_sharpe"][1]


# ---------------------------------------------------------------- the worker
def _gate_setup(tmp_path, root, launcher_kw=None, gold=None, edge=0.25):
    cfg, g = gold_cfg(tmp_path, root, gold=gold)
    p = write_module(root)
    fl = FakeLauncher(root, tmp_path / "common",
                      trades_fn=lambda prm, f, t: synthetic_trades(f, t, edge if prm["slow"] == 50 else 0.0, seed=int(prm["slow"])),
                      **(launcher_kw or {}))
    tst = T.Tester(cfg, g, root, launcher=fl)
    G.run_test(p, None, "2024-01-01", "2024-02-01", cfg, g, root, tester=tst)
    jid = G.request_gate(p, g, root)
    return cfg, g, tst, fl, load_module(p, root), jid


def test_a_gate_job_runs_every_point_and_records_one_result(tmp_path, root):
    cfg, g, tst, fl, m, jid = _gate_setup(tmp_path, root)
    write_ideas(root, 3)
    out = G.run_gate_jobs(cfg, g, root, tester=tst)
    assert "done" in out[0], out
    with GoldRegistry(root=root) as reg:
        r = reg.gate_result(m.name, m.version)
        assert r is not None and r["passed"] == 1, json.loads(r["checks_json"])
        s = json.loads(r["summary_json"])
        assert (s["n_ideas"], s["n_prior_lane"], s["n_eff"]) == (3, 0, 2 + 3)        # what research tried counts too
        assert reg.status(m.name, m.version) == "waiting"
        assert len(reg.runs(kind="gate", job_id=jid)) == 2
    rep = root / r["report"]
    assert rep.exists() and "PASS" in rep.read_text(encoding="utf-8")
    assert rep.with_suffix(".mqh").read_bytes() == m.path.read_bytes()
    assert len(fl.runs) == 1 + 2            # the exploration test, then the two grid points
    assert G.run_gate_jobs(cfg, g, root, tester=tst) == []


def test_the_worker_waits_while_a_gold_research_run_holds_the_lock(tmp_path, root):
    cfg, g, tst, fl, m, jid = _gate_setup(tmp_path, root)
    lock = paths(root).research_lock
    lock.write_text("run", encoding="utf-8")
    assert "research run is going on" in G.run_gate_jobs(cfg, g, root, tester=tst)[0]
    with GoldRegistry(root=root) as reg:
        assert reg.gate_result(m.name, m.version) is None
    lock.unlink()
    G.run_gate_jobs(cfg, g, root, tester=tst)
    with GoldRegistry(root=root) as reg:
        assert reg.gate_result(m.name, m.version) is not None


@pytest.mark.parametrize("broken", [False, True])
def test_a_verdict_reached_during_a_research_run_is_recorded_after_it(tmp_path, root, broken, monkeypatch):
    """2026-12-24, job 22: a run started during the last point; its wrapper deletes gate_results added meanwhile."""
    cfg, g, tst, fl, m, jid = _gate_setup(tmp_path, root)
    lock, real, n = paths(root).research_lock, tst.run, []

    def run(spec, **kw):
        res = real(spec, **kw)
        n.append(spec.run_id)
        if broken or len(n) == 2:
            lock.write_text("run", encoding="utf-8")      # the research run starts while this point is in the tester
        if broken:
            res.status, res.message = "failed", "bad build"
        return res

    monkeypatch.setattr(tst, "run", run)
    assert "running" in G.run_gate_jobs(cfg, g, root, tester=tst)[0]
    with GoldRegistry(root=root) as reg:
        assert reg.gate_result(m.name, m.version) is None and reg.job(jid)["status"] == "running"
    lock.unlink()
    ran = len(n)
    assert "done" in G.run_gate_jobs(cfg, g, root, tester=tst)[0]
    assert len(n) == ran                                  # evaluated from the kept logs, no point run again
    with GoldRegistry(root=root) as reg:
        r = reg.gate_result(m.name, m.version)
        assert r["passed"] == (0 if broken else 1)
        assert not broken or "bad build" in r["checks_json"]


@pytest.mark.parametrize("what", ["tainted", "lint"])
def test_a_job_refused_during_a_research_run_gets_its_verdict_after_it(tmp_path, root, what):
    cfg, g, tst, fl, m, jid = _gate_setup(tmp_path, root)
    lock = paths(root).research_lock
    lock.write_text("run", encoding="utf-8")                  # it started after run_gate_jobs looked
    with GoldRegistry(root=root) as reg:
        if what == "tainted":
            reg.taint(m.name, m.version, "x")
        else:
            (pinned_dir(root) / f"{m.name}_{m.version}.mqh").unlink()
        assert G.process_job(reg, reg.job(jid), g, root, tst, 1e9) == "running"
        assert reg.gate_result(m.name, m.version) is None and reg.job(jid)["status"] == "queued"
        lock.unlink()
        assert G.process_job(reg, reg.job(jid), g, root, tst, 1e9) == "done"
        assert what in reg.gate_result(m.name, m.version)["checks_json"]


def test_two_timeouts_make_a_manual_job_and_import_finishes_it(tmp_path, root):
    cfg, g, tst, fl, m, jid = _gate_setup(tmp_path, root)
    fl.mode = "timeout"
    assert "running" in G.run_gate_jobs(cfg, g, root, tester=tst)[0]
    assert "manual" in G.run_gate_jobs(cfg, g, root, tester=tst)[0]
    with GoldRegistry(root=root) as reg:
        job = reg.job(jid)
        st = json.loads(job["state_json"])
        assert job["status"] == "manual" and reg.status(m.name, m.version) == "gate manual"
    d = Path(st["manual_dir"])
    readme = (d / "README.md").read_text(encoding="utf-8")
    assert "fx gold import" in readme and all((d / f"botterter_{r}.set").exists() for r in st["run_ids"])
    assert (d / "MQL5" / "Experts" / "Botterter" / "Gold" / f"GoldTest_{m.name}_{m.version}.mq5").exists()
    assert "still missing" in G.import_manual(jid, cfg, g, root, tester=tst)
    # the human runs both points by hand: the framework writes the same logs
    f, t = (date.fromisoformat(x) for x in st["window"])
    for i, rid in enumerate(st["run_ids"]):
        write_outputs(tmp_path / "common", rid, m.version, root, synthetic_trades(f, t, 0.25 if i == 0 else 0.0, seed=i),
                      f, t)
    lock = paths(root).research_lock                           # its end would remove the verdict (2026-12-24)
    lock.write_text("run", encoding="utf-8")
    with pytest.raises(G.GoldRefused, match="research run"):
        G.import_manual(jid, cfg, g, root, tester=tst)
    lock.unlink()
    out = G.import_manual(jid, cfg, g, root, tester=tst)
    assert "PASS" in out or "FAIL" in out
    with GoldRegistry(root=root) as reg:
        assert reg.gate_result(m.name, m.version) is not None and reg.job(jid)["status"] == "done"
        assert any(json.loads(r["result_json"]).get("manual") for r in reg.runs(kind="gate", job_id=jid))


def test_a_missing_tester_sends_the_job_to_manual(tmp_path, root):
    cfg, g, tst, fl, m, jid = _gate_setup(tmp_path, root)
    Path(g["tester"]["metaeditor"]).unlink()
    assert "manual" in G.run_gate_jobs(cfg, g, root, tester=tst)[0]


def test_a_tainted_job_fails_without_running(tmp_path, root):
    cfg, g, tst, fl, m, jid = _gate_setup(tmp_path, root)
    with GoldRegistry(root=root) as reg:
        reg.taint(m.name, m.version, "journal: unrecorded run")
    n = len(fl.runs)
    G.run_gate_jobs(cfg, g, root, tester=tst)
    with GoldRegistry(root=root) as reg:
        r = reg.gate_result(m.name, m.version)
        assert r["passed"] == 0 and "tainted" in json.loads(r["checks_json"])
        assert reg.status(m.name, m.version) == "tainted"
    assert len(fl.runs) == n


def test_the_journal_scan_taints_unrecorded_runs(tmp_path, root):
    cfg, g = gold_cfg(tmp_path, root)
    logs = tmp_path / "MT5" / "Tester" / "logs"
    logs.mkdir(parents=True)
    ver = "0123456789ab"
    text = ("CS\t0\t10:00:00.000\tTester\tGoldTest_gold_peek_" + ver + ",M5 (GOLD): testing of Experts\\Botterter\\Gold\\"
            f"GoldTest_gold_peek_{ver}.ex5 from 2025.01.01 00:00 to 2026.12.01 00:00 started with inputs:\n"
            "CS\t0\t10:00:00.000\tTester\t  RunId=handmade\n"
            "CS\t0\t10:00:00.000\tTester\tGoldTest_gold_ok_" + ver + ",M5 (GOLD): testing of Experts\\Botterter\\Gold\\"
            f"GoldTest_gold_ok_{ver}.ex5 from 2024.01.01 00:00 to 2024.02.01 00:00 started with inputs:\n"
            "CS\t0\t10:00:00.000\tTester\t  RunId=known1\n")
    (logs / "20261220.log").write_bytes(b"\xff\xfe" + text.encode("utf-16-le"))
    with GoldRegistry(root=root) as reg:
        reg.record_run({"run_id": "known1", "kind": "test", "name": "gold_ok", "version": ver})
    out = G.scan_taints(g, root)
    assert len(out) == 1 and "gold_peek" in out[0]
    with GoldRegistry(root=root) as reg:
        assert reg.tainted("gold_peek", ver) and not reg.tainted("gold_ok", ver)
    assert G.scan_taints(g, root) == []          # once


def test_the_worker_journal_scan_waits_while_another_process_holds_the_tester(tmp_path, root):
    # 2026-12-21 auto-fix: a test records its run only after the tester ends; the worker's scan during the run
    # tainted a recorded test (t202612210412478b5d)
    from botterter.fx.gold import cli as gcli

    cfg, g = gold_cfg(tmp_path, root)
    logs = tmp_path / "MT5" / "Tester" / "logs"
    logs.mkdir(parents=True)
    ver = "0123456789ab"
    text = ("CS\t0\t10:00:00.000\tTester\tGoldTest_gold_run_" + ver + ",M5 (GOLD): testing of Experts\\Botterter\\Gold\\"
            f"GoldTest_gold_run_{ver}.ex5 from 2025.01.01 00:00 to 2025.02.01 00:00 started with inputs:\n"
            "CS\t0\t10:00:00.000\tTester\t  RunId=inflight\n")
    (logs / "20261221.log").write_bytes(b"\xff\xfe" + text.encode("utf-16-le"))
    lock = paths(root).tester_lock
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text('{"pid": 1}', encoding="utf-8")
    assert "waits" in gcli.taint_step(g, root)[0]
    with GoldRegistry(root=root) as reg:
        assert not reg.tainted("gold_run", ver)
    research = paths(root).research_lock
    research.write_text("run", encoding="utf-8")
    lock.unlink()
    assert "waits" in gcli.taint_step(g, root)[0]
    research.unlink()
    with GoldRegistry(root=root) as reg:       # the test ends and is recorded: the next scan finds nothing
        reg.record_run({"run_id": "inflight", "kind": "test", "name": "gold_run", "version": ver})
    assert gcli.taint_step(g, root) == []
    with GoldRegistry(root=root) as reg:
        assert not reg.tainted("gold_run", ver)


# ------------------------------------------------------------------ real ticks vs ticks generated from M1 (2026-12-20)
# On the operating PC XM served GOLD# real ticks only from 2026-07-13; before that MT5 replayed ticks it generated from
# M1 bars, ~250k a day, and the old tick-count rule called 2020 .. 2025 "100 % real".
_REAL_JOURNAL = (
    "CS\t0\t17:32:21.425\tTester\tGOLD#,M5 (XMTrading-MT5 3): generating based on real ticks\n"
    "CS\t0\t17:32:21.425\tTester\tGOLD#,M5: testing of Experts\\Botterter\\Gold\\GoldTest_gold_template_2ca166f90d96.ex5"
    " from 2020.01.01 00:00 to 2026.12.19 00:00 started with inputs:\n"
    "CS\t0\t17:32:21.425\tTester\t  RunId=p20261220083144db1c\n"
    "CS\t0\t17:32:30.155\tTicks\tGOLD# : real ticks begin from 2026.07.13 00:00:00\n"
    "CS\t0\t17:32:58.394\tTester\tGOLD#,M5: 296640606 ticks, 493787 bars generated.\n"
    "CS\t0\t17:36:52.082\tTester\tGOLD#,M5: testing of Experts\\Botterter\\Gold\\GoldTest_gold_handoff_check_ba95c06e77eb.ex5"
    " from 2026.10.01 00:00 to 2026.10.31 00:00 started with inputs:\n"
    "CS\t0\t17:36:52.082\tTester\t  RunId=t202612200836472a01\n"
    "CS\t0\t17:36:52.411\tTicks\tGOLD# : real ticks begin from 2026.07.13 00:00:00\n"
    "CS\t0\t17:36:57.864\tTicks\tUSDJPY : real ticks begin from 2026.10.01 00:00:00\n"
    "CS\t0\t17:40:00.000\tTester\tGOLD#,M5: testing of Experts\\Botterter\\Gold\\GoldTest_gold_template_2ca166f90d96.ex5"
    " from 2020.01.01 00:00 to 2020.02.01 00:00 started with inputs:\n"
    "CS\t0\t17:40:00.000\tTester\t  RunId=t_none\n")


def _write_real_journal(term_dir: Path) -> None:
    p = term_dir / "Tester" / "Agent-127.0.0.1-3000" / "logs" / "20261220.log"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"\xff\xfe" + _REAL_JOURNAL.encode("utf-16-le"))
    # the terminal's own journal names the same runs without RunId and says "ticks data begins", not "real ticks"
    t = term_dir / "Tester" / "logs" / "20261220.log"
    t.parent.mkdir(parents=True, exist_ok=True)
    t.write_bytes(b"\xff\xfe" + ("DP\t0\t17:32:19.235\tTester\tGOLD#: ticks data begins from 2026.07.13 00:00\n"
                                 "CN\t0\t17:32:19.965\tTester\tGOLD#,M5 (XMTrading-MT5 3): testing of Experts\\Botterter"
                                 "\\Gold\\GoldTest_gold_template_2ca166f90d96.ex5 from 2020.01.01 00:00 to 2026.12.19 "
                                 "00:00\n").encode("utf-16-le"))


def test_real_tick_start_is_read_per_run_and_symbol_from_the_agent_journal(tmp_path):
    _write_real_journal(tmp_path)
    assert T.real_ticks_from(tmp_path, "p20261220083144db1c", "GOLD#") == date(2026, 7, 13)
    assert T.real_ticks_from(tmp_path, "t202612200836472a01", "GOLD#") == date(2026, 7, 13)
    assert T.real_ticks_from(tmp_path, "t202612200836472a01", "USDJPY") == date(2026, 10, 1)
    assert T.real_ticks_from(tmp_path, "t202612200836472a01", "GOLD") is None        # another symbol name
    assert T.real_ticks_from(tmp_path, "t_none", "GOLD#") is None                     # no line in its block
    assert T.real_ticks_from(tmp_path, "unknown", "GOLD#") is None
    assert T.real_ticks_from(tmp_path / "nowhere", "p20261220083144db1c", "GOLD#") is None


def test_tick_quality_counts_only_days_from_the_first_real_tick():
    f, t = date(2026, 6, 1), date(2026, 9, 1)
    days = T.weekdays(f, t)
    daily = pd.DataFrame({"day": pd.to_datetime(days), "ticks": [250_000] * len(days)})   # generated ones look real
    real = T.weekdays(date(2026, 7, 13), T.ini_to_date(t))
    q = T.tick_quality(daily, f, t, 2000, date(2026, 7, 13))
    assert q == pytest.approx(len(real) / len(T.weekdays(f, T.ini_to_date(t))))
    assert 0.5 < q < 0.75
    assert T.tick_quality(daily, f, t, 2000, None) == 0.0                 # no real ticks reported: nothing counts
    assert T.tick_quality(daily, f, t, 2000, date(2026, 1, 1)) == pytest.approx(1.0)
    assert T.tick_quality(daily, f, t, 300_000, date(2026, 1, 1)) == 0.0   # the count still has to be there


def test_a_run_before_the_brokers_real_ticks_fails_the_quality(tmp_path, root):
    cfg, g = gold_cfg(tmp_path, root)
    spec = _spec(root)                                   # 2024-01-01 .. 2024-03-01
    res = T.Tester(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common", real_from=date(2024, 2, 1))).run(spec)
    assert res.status == "done", res.message
    assert res.real_from == date(2024, 2, 1)
    assert 0.4 < res.quality < 0.6
    assert res.record()["result_json"]["real_ticks_from"] == "2024-02-01"
    assert (paths(root).runs / spec.run_id / T.REAL_FROM_FILE).read_text(encoding="utf-8").strip() == "2024-02-01"
    assert (tmp_path / "MT5" / "reports").is_dir()        # MT5 writes no HTML report into a missing folder
    assert "real ticks begin 2024-02-01" in G.test_text(res, g)
    # reloaded from its files (the gate's resume path) it keeps the same start and quality
    again = G._load_result(T.Tester(cfg, g, root), spec)
    assert again.real_from == date(2024, 2, 1) and again.quality == pytest.approx(res.quality)

    spec2 = _spec(root, "gold_ema_two")
    res2 = T.Tester(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common", real_from=None)).run(spec2)
    assert res2.status == "done" and res2.real_from is None and res2.quality == 0.0
    assert "no real ticks reported" in G.test_text(res2, g)


# ---------------------------------------------------------------- memory pressure (2026-12-20)
@pytest.fixture
def no_retry_pause(monkeypatch):
    monkeypatch.setattr(T, "COMPILE_RETRY_S", 0)
    monkeypatch.setattr(T, "RUN_RETRY_S", 0)


def test_a_run_whose_tester_agent_did_not_start_is_retried_once(tmp_path, root, no_retry_pause):
    cfg, g = gold_cfg(tmp_path, root)
    p = write_module(root)
    fl = FakeLauncher(root, tmp_path / "common", fail_runs=1)
    res, _ = G.run_test(p, None, "2024-01-01", "2024-02-01", cfg, g, root, tester=T.Tester(cfg, g, root, launcher=fl))
    assert res.status == "done" and len(fl.runs) == 2


def test_a_run_that_never_starts_says_why_and_does_not_count(tmp_path, root, no_retry_pause):
    cfg, g = gold_cfg(tmp_path, root)
    p = write_module(root)
    m = load_module(p, root)
    fl = FakeLauncher(root, tmp_path / "common", fail_runs=2)
    res, text = G.run_test(p, None, "2024-01-01", "2024-02-01", cfg, g, root,
                           tester=T.Tester(cfg, g, root, launcher=fl))
    assert res.status == T.NOT_RUN and "authorization error" in res.message and "Not counted" in res.message
    with GoldRegistry(root=root) as reg:
        assert reg.count_tests(version=m.version) == 0 and len(reg.runs(kind="test")) == 1


class _CrashOnce(FakeLauncher):
    """The first tester terminal ends at once without output, like the start crashes of 2026-12-24."""
    def run_terminal(self, terminal, ini, timeout_s):
        if not getattr(self, "_crashed", False):
            self._crashed = True
            self.runs.append(Path(ini))
            self.last_run_s = 4.0
            return "ok"
        self.last_run_s = None
        return super().run_terminal(terminal, ini, timeout_s)


def test_a_tester_terminal_that_crashes_at_start_is_retried_and_not_counted(tmp_path, root, no_retry_pause):
    cfg, g = gold_cfg(tmp_path, root)
    p = write_module(root)
    fl = _CrashOnce(root, tmp_path / "common")
    res, _ = G.run_test(p, None, "2024-01-01", "2024-02-01", cfg, g, root, tester=T.Tester(cfg, g, root, launcher=fl))
    assert res.status == "done" and len(fl.runs) == 2
    spec = T.RunSpec("test", load_module(p, root), {}, date(2024, 1, 1), date(2024, 2, 1))
    fl2 = _CrashOnce(root, tmp_path / "common2")
    res2 = T.Tester(cfg, g, root, launcher=fl2)._execute(spec)
    assert res2.status == T.NOT_RUN and "ended after 4 s" in res2.message and "Not counted" in res2.message
    # an EA that fails to start still logs its test: that quick end is a failed run, not a start crash
    fl3 = _CrashOnce(root, tmp_path / "common3")
    logs = Path(g["tester"]["terminal"]).parent / "Tester" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    from datetime import datetime
    now = datetime.now()
    with open(logs / f"{now:%Y%m%d}.log", "a", encoding="utf-8") as fh:
        fh.write(f"PE\t0\t{now:%H:%M:%S}.964\tCore 01\tGOLD#,M5: testing of Experts\\x.ex5 started\n")
    res3 = T.Tester(cfg, g, root, launcher=fl3)._execute(spec)
    assert res3.status == "failed"


def test_a_run_without_a_summary_is_recorded_but_not_counted(tmp_path, root, monkeypatch):
    """Human decision gold-nosummary-test-budget (a), 2026-12-21."""
    cfg, g = gold_cfg(tmp_path, root)
    p = write_module(root)
    m = load_module(p, root)
    monkeypatch.setenv(G.RUN_ENV, "R9")
    bad = T.Tester(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common", mode="no_output"))
    res, _text = G.run_test(p, None, "2024-01-01", "2024-02-01", cfg, g, root, tester=bad)
    assert res.status == "failed" and T.NO_SUMMARY in res.message and "Not counted" in res.message
    good = T.Tester(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    G.run_test(p, None, "2024-01-01", "2024-02-01", cfg, g, root, tester=good)
    with GoldRegistry(root=root) as reg:
        assert len(reg.runs(kind="test")) == 2
        assert reg.count_tests(version=m.version) == 1 and reg.count_tests(research_run="R9") == 1
        reg.record_run({"run_id": "old1", "kind": "test", "name": m.name, "version": m.version, "status": "failed",
                        "research_run": "R9", "result_json": {"message": "the framework wrote no summary (the EA "
                                                              "did not start, or the tester stopped early)"}})
        reg.record_run({"run_id": "old2", "kind": "test", "name": m.name, "version": m.version, "status": "failed",
                        "research_run": "R9", "result_json": {"message": "trade log does not match"}})
        assert reg.count_tests(research_run="R9") == 2        # a run recorded before the change is left out too


def test_a_gate_point_without_a_summary_is_run_again_instead_of_failing_the_version(tmp_path, root):
    """2026-12-22: jobs 4 and 5 failed on a ~10 s tester stop without the framework's logs, never evaluated."""
    cfg, g, tst, fl, m, jid = _gate_setup(tmp_path, root)
    fl.mode = "no_output"
    out = G.run_gate_jobs(cfg, g, root, tester=tst)
    with GoldRegistry(root=root) as reg:
        st = json.loads(reg.job(jid)["state_json"])
        assert reg.job(jid)["status"] == "running" and st["no_summary"] == 1, out
        assert reg.gate_result(m.name, m.version) is None
        first_ids = list(st["run_ids"])
    fl.mode = "ok"
    out = G.run_gate_jobs(cfg, g, root, tester=tst)
    assert "done" in out[0], out
    with GoldRegistry(root=root) as reg:
        st = json.loads(reg.job(jid)["state_json"])
        stopped = [r["run_id"] for r in reg.runs(kind="gate") if r["status"] == "failed"]
        assert len(stopped) == 1 and stopped[0] not in st["run_ids"] and st["run_ids"] == first_ids
        assert reg.gate_result(m.name, m.version) is not None
        assert not G.scan_taints(g, root)                     # the stopped run is recorded: no taint


def test_a_gate_point_that_keeps_stopping_fails_after_the_retries(tmp_path, root):
    cfg, g, tst, fl, m, jid = _gate_setup(tmp_path, root)
    fl.mode = "no_output"
    for _ in range(G.GATE_NO_SUMMARY_RETRIES):
        G.run_gate_jobs(cfg, g, root, tester=tst)
    G.run_gate_jobs(cfg, g, root, tester=tst)
    with GoldRegistry(root=root) as reg:
        r = reg.gate_result(m.name, m.version)
        assert r is not None and not r["passed"] and "wrote no summary" in r["checks_json"]


def test_a_gate_point_that_never_starts_waits_instead_of_failing(tmp_path, root, no_retry_pause):
    cfg, g, tst, fl, m, jid = _gate_setup(tmp_path, root)
    fl.fail_runs = 2
    assert "running" in G.run_gate_jobs(cfg, g, root, tester=tst)[0]
    with GoldRegistry(root=root) as reg:
        assert reg.gate_result(m.name, m.version) is None and reg.job(jid)["status"] == "running"
    assert "done" in G.run_gate_jobs(cfg, g, root, tester=tst)[0]


def test_metaeditor_writing_nothing_is_retried_then_explained(tmp_path, root, no_retry_pause):
    cfg, g = gold_cfg(tmp_path, root)
    p = write_module(root)
    fl = FakeLauncher(root, tmp_path / "common", compile_outs=[""])
    res, _ = G.run_test(p, None, "2024-01-01", "2024-02-01", cfg, g, root, tester=T.Tester(cfg, g, root, launcher=fl))
    assert res.status == "done" and len(fl.compiles) == 2
    write_module(root, slow_grid=(60, 100))
    fl2 = FakeLauncher(root, tmp_path / "common", compile_outs=["", ""])
    with pytest.raises(G.GoldRefused, match="short of memory, not a compile error"):
        G.run_test(p, None, "2024-01-01", "2024-02-01", cfg, g, root, tester=T.Tester(cfg, g, root, launcher=fl2))
