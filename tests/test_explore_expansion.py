"""2026-12-09 exploration expansion: pilot-lane confirmations, announcements, extended universe, usage limits,
capital needed for wide baskets, funnel counts."""
import json
import sqlite3
import time
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from botterter.data import announcements as A
from botterter.data.bulk import plan_extra
from botterter.discovery import screen as S
from botterter.ops.live import RiskLimits, capital_needed

LIM = RiskLimits(capital_usd=500, max_drawdown_pct=20, daily_loss_pct=5, per_bot_alloc_pct_max=5,
                 max_leverage=3, max_concurrent_bots=15, round_up_ratio=0.8, per_bot_loss_budget_pct=10,
                 pilot_loss_budget_pct=2.5)


def _hyp(name="h1", version="v1"):
    return SimpleNamespace(name=name, version=version)


# ------------------------------------------------------------------------------------------- pilot lane
def test_pilot_lane_tier_does_not_count_as_a_discovery(tmp_path):
    led = S.HypothesisLedger(tmp_path / "h.sqlite")
    i, strict = led.next_threshold(0.10)
    assert i == 1 and strict == pytest.approx(36.1, rel=0.01)
    passed, thr, seq, tier = led.record_confirmation(_hyp("a"), 60, "fade", 12.0, 0.10, 100, 5.0, pilot_e=10)
    assert (passed, tier) == (False, "pilot")
    passed, _, _, tier = led.record_confirmation(_hyp("b"), 60, "fade", 3.0, 0.10, 100, 5.0, pilot_e=10)
    assert (passed, tier) == (False, "fail")
    assert led.confirmed() == []                                     # strict only: ledger tracking of strict
    assert [c["name"] for c in led.confirmed(include_pilot=True)] == ["a"]
    # a pilot-lane pass is not an e-LOND discovery: the next strict bar is the no-discovery bar for attempt #3
    _, thr3 = led.next_threshold(0.10)
    assert thr3 == pytest.approx(1 / (0.10 * S.elond_gamma(3)))
    passed, _, _, tier = led.record_confirmation(_hyp("c"), 60, "fade", 1e6, 0.10, 100, 5.0, pilot_e=10)
    assert (passed, tier) == (True, "strict")


def test_old_confirmations_table_is_migrated(tmp_path):
    p = tmp_path / "h.sqlite"
    con = sqlite3.connect(p)
    con.executescript("""create table confirmations (seq integer primary key, ts real, name text, version text,
        horizon integer, side text, e_value real, threshold real, passed integer, n_events integer,
        mean_net_bps real);
        insert into confirmations values (1, 0, 'x', 'v', 60, 'fade', 50, 36, 1, 10, 3.0);""")
    con.commit()
    con.close()
    led = S.HypothesisLedger(p)
    assert led.confirmed()[0]["tier"] == "strict"


# ------------------------------------------------------------------------------------------- announcements
@pytest.mark.parametrize("source,catalog,title,kind", [
    ("binance", "listing", "Binance Will List Pudgy Penguins (PENGU) with Seed Tag Applied", "binance_spot_listing"),
    ("binance", "listing", "Binance Futures Will Launch USDⓈ-Margined 1000XYZUSDT Perpetual Contract",
     "binance_futures_launch"),
    ("binance", "delisting", "Binance Will Delist GLMR, GNS, HEI, MOVR on 2026-12-22", "binance_delist"),
    ("binance", "delisting", "Binance Margin And Loans Will Delist GLMR, PORTO on 2026-12-11", "binance_delist_other"),
    ("upbit", "trade", "스타크넷(STRK) KRW 마켓 디지털 자산 추가", "upbit_krw_listing"),
    ("upbit", "trade", "아하토큰(AHT) 거래 유의 종목 지정 안내", "upbit_caution"),
    ("upbit", "trade", "아하토큰(AHT) 거래 유의 종목 지정 해제 안내", "upbit_caution_lifted"),
    ("upbit", "trade", "에이프코인(APE) 거래지원 종료 안내", "upbit_delist"),
])
def test_labels(source, catalog, title, kind):
    assert A.label(source, catalog, title) == kind


def test_tickers_effective_date_and_canonical_names():
    assert A.tickers("Binance Will Delist GLMR, GNS, HEI, MOVR on 2026-12-22") == ["GLMR", "GNS", "HEI", "MOVR"]
    assert A.tickers("Binance Futures Will Launch USDⓈ-Margined 1000PEPEUSDT Perpetual") == ["PEPE"]
    assert A.tickers("스타크넷(STRK) KRW 마켓 디지털 자산 추가") == ["STRK"]
    assert A.effective_ms("Binance Will Delist X on 2026-12-22") == pd.Timestamp("2026-12-22", tz="UTC").value / 1e6
    assert np.isnan(A.effective_ms("no date"))
    known = {"kPEPE", "STRK"}
    assert A.canonical("PEPE", known) == "kPEPE" and A.canonical("STRK", known) == "STRK"
    assert A.canonical("NOPE", known) is None
    df = A.build([{"ts": 1, "source": "upbit", "catalog": "trade", "id": "upbit:1",
                   "title": "스타크넷(STRK) KRW 마켓 디지털 자산 추가"},
                  {"ts": 2, "source": "binance", "catalog": "listing", "id": "binance:2", "title": "Maintenance"}],
                 known)
    assert df["symbol"].iloc[0] == "STRK" and pd.isna(df["symbol"].iloc[1]) and list(df["kind"]) == ["upbit_krw_listing", "binance_listing_other"]


def test_announcement_lands_on_the_publication_minute(tmp_path):
    t0 = 1_700_000_040_000 - 1_700_000_040_000 % 60_000
    A.build([], set()).to_parquet(A.path(tmp_path))
    df = pd.DataFrame([{"ts": t0 + 5 * 60_000 + 30_000, "source": "upbit", "catalog": "trade",
                        "kind": "upbit_krw_listing", "symbol": "STRK", "ticker": "STRK", "effective_ms": np.nan,
                        "title": "t", "id": "upbit:1"}], columns=A.COLS)
    df.to_parquet(A.path(tmp_path))
    f = pd.DataFrame({"ts": np.arange(t0, t0 + 10 * 60_000, 60_000)})
    S._announcements(tmp_path, "STRK", f)
    assert f["ann_kind"].notna().sum() == 1 and f.loc[5, "ann_kind"] == "upbit_krw_listing"
    S._announcements(tmp_path, "BTC", f2 := pd.DataFrame({"ts": f["ts"]}))
    assert f2["ann_kind"].isna().all()


# ------------------------------------------------------------------------------------------- extended universe
def test_plan_extra_skips_hl_coins_and_strips_1000():
    info = [{"symbol": "BTCUSDT", "contractType": "PERPETUAL", "quoteAsset": "USDT", "baseAsset": "BTC"},
            {"symbol": "1000SATSUSDT", "contractType": "PERPETUAL", "quoteAsset": "USDT", "baseAsset": "1000SATS",
             "onboardDate": 1, "status": "TRADING"},
            {"symbol": "PEPEUSDC", "contractType": "PERPETUAL", "quoteAsset": "USDC", "baseAsset": "PEPE"},
            {"symbol": "OLDUSDT", "contractType": "PERPETUAL", "quoteAsset": "USDT", "baseAsset": "OLD",
             "deliveryDate": 1_700_000_000_000, "status": "SETTLING"},
            {"symbol": "PEPE2USDT", "contractType": "PERPETUAL", "quoteAsset": "USDT", "baseAsset": "1000PEPE2"},
            {"symbol": "XPEPEUSDT", "contractType": "PERPETUAL", "quoteAsset": "USDT", "baseAsset": "PEPE"}]
    plan = plan_extra(info, {"BTCUSDT"}, {"BTC", "kPEPE"})
    assert set(plan) == {"SATS", "OLD", "PEPE2"}               # PEPE clashes with HL kPEPE
    assert plan["OLD"]["delivery_ms"] == 1_700_000_000_000 and plan["OLD"]["status"] == "SETTLING"


def test_bulk_coins_universe(tmp_path):
    for c in ("BTC", "ETH", "SATS"):
        p = tmp_path / "bn_klines" / "month=2025-01" / f"{c}.parquet"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"")
    (tmp_path / "bulk_extra.json").write_text(json.dumps({"SATS": {"symbol": "1000SATSUSDT"}}), encoding="utf-8")
    assert S.bulk_coins(tmp_path) == ["BTC", "ETH"]
    assert S.bulk_coins(tmp_path, "all") == ["BTC", "ETH", "SATS"]


# ------------------------------------------------------------------------------------------- usage limit
def test_usage_limit_detection_and_cooldown(tmp_path, monkeypatch):
    from botterter.agent import research as R

    assert R.usage_limit_message("Claude AI usage limit reached|1765000000") is not None
    assert R.usage_limit_message("You've hit your limit · resets 3am") is not None
    assert R.usage_limit_message("all fine, 3 hypotheses explored") is None
    err = tmp_path / "err.txt"
    err.write_text("Error: 5-hour limit reached", encoding="utf-8")
    assert R.usage_limit_message("", err) == "Error: 5-hour limit reached"
    monkeypatch.setattr(R, "LIMIT_FILE", tmp_path / "limit.json")
    assert R.limit_cooldown_reason() is None
    (tmp_path / "limit.json").write_text(json.dumps({"at": time.time()}), encoding="utf-8")
    assert "回復待ち" in R.limit_cooldown_reason()
    assert R.limit_cooldown_reason(now=time.time() + 5 * 3600) is None


# ------------------------------------------------------------------------------------------- capital needed
def test_capital_needed_for_a_wide_basket():
    wide = pd.Series({f"X{i}": (1 if i % 2 else -1) / 24 for i in range(24)})
    # a pilot may trade a subset of the names, so a 24-name book with a 10% DD is pilot-able at $500 already
    assert capital_needed(wide, -0.10, 0.25, LIM, pilot=True) == 500
    # with a $20 base even one name is under the $10 minimum: the answer is the base that would work
    from dataclasses import replace

    tiny = replace(LIM, capital_usd=20)
    need_pilot = capital_needed(wide, -0.10, 0.25, tiny, pilot=True)
    need_full = capital_needed(wide, -0.10, 0.25, tiny, pilot=False)
    assert need_pilot is not None and 20 < need_pilot <= 500
    assert need_full is not None and 20 < need_full <= need_pilot
    two = pd.Series({"BTC": 0.5, "ETH": -0.5})
    assert capital_needed(two, -0.10, 1.0, LIM, pilot=False) == 500   # already tradable: today's base


# ------------------------------------------------------------------------------------------- funnel
def test_funnel_counts_pilot_lane(tmp_path):
    from botterter.discovery.funnel import funnel

    st = tmp_path / "state"
    st.mkdir()
    led = S.HypothesisLedger(st / "hypotheses.sqlite")
    led.record_confirmation(_hyp("a"), 60, "fade", 12.0, 0.10, 100, 5.0, pilot_e=10)
    led.record_confirmation(_hyp("b"), 60, "fade", 1.0, 0.10, 100, 5.0, pilot_e=10)
    (st / "agent_runs.jsonl").write_text(json.dumps({"started": time.time(), "cost_usd_equiv": 1.25}) + "\n",
                                         encoding="utf-8")
    f = funnel(tmp_path)
    assert f["pilot_lane_total"] == 1 and f["pilot_lane_attempts"] == 2 and f["confirmed_total"] == 0
    week = next(iter(f["weeks"].values()))
    assert week["pilot_lane"] == 1 and week["agent_runs"] == 1 and week["agent_cost_c"] == 125


def test_fixed_bar_is_independent_of_other_attempts(tmp_path):
    led = S.HypothesisLedger(tmp_path / "h.sqlite")
    # plan A (2026-12-15): every attempt needs the same e, whatever happened before; no pilot lane
    assert led.next_threshold(0.10, 20) == (1, 20.0)
    assert led.record_confirmation(_hyp("a"), 60, "fade", 15.0, 0.10, 100, 5.0, pilot_e=10, fixed_e=20) \
        == (False, 20.0, 1, "fail")                                  # 15 < 20: fails (no pilot lane at 10)
    assert led.record_confirmation(_hyp("b"), 60, "fade", 1.0, 0.10, 100, 5.0, fixed_e=20)[1] == 20.0
    passed, thr, seq, tier = led.record_confirmation(_hyp("c"), 60, "fade", 25.0, 0.10, 100, 5.0, fixed_e=20)
    assert (passed, thr, seq, tier) == (True, 20.0, 3, "fixed")
    assert led.next_threshold(0.10, 20) == (4, 20.0)                  # a pass does not move the bar either
    assert [c["name"] for c in led.confirmed()] == ["c"] and [c["name"] for c in led.confirmed(True)] == ["c"]
    assert led.next_threshold(0.10)[1] > 20                           # e-LOND would have risen meanwhile


def test_funnel_shows_forward_evidence_counts(tmp_path):
    from botterter.discovery.funnel import funnel, render

    st = tmp_path / "state"
    st.mkdir()
    (st / "paper_summary.json").write_text(json.dumps({"strategies": [
        {"strategy": "s1", "days": 3.24, "rebalances": 4, "return": 0.5}]}), encoding="utf-8")
    (st / "event_paper_summary.json").write_text(json.dumps({"bots": {
        "b1": {"closed": 7, "open": 1, "skipped": {"late": 2}, "mean_net_bps": 99}}}), encoding="utf-8")
    text = render(funnel(tmp_path))
    assert "Forward evidence" in text and "s1 3.2d / 4 rebalances" in text
    assert "b1 closed 7 / open 1 / skipped 2" in text and "99" not in text.split("Forward evidence")[1]
