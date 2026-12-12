"""Human paper-only exceptions (2026-12-12): a rejected strategy runs in paper while its code matches the pin."""
from __future__ import annotations

from botterter.ops import signals
from botterter.pipeline.registry import Registry


class _S:
    def __init__(self, raw):
        self.raw = raw

    def get(self, dotted, default=None):
        cur = self.raw
        for part in dotted.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur


def _reg(tmp_path, monkeypatch, rows):
    reg = Registry(tmp_path / "r.sqlite")
    for name, status in rows:
        reg.db.execute("insert into strategies (name, family, path, status, params_json, created, updated, "
                       "last_report) values (?, 'other', ?, ?, '{}', 0, 0, '')", (name, f"strategies/{name}.py", status))
    reg.db.commit()
    monkeypatch.setattr(signals, "Registry", lambda: Registry(tmp_path / "r.sqlite"))


def test_only_pinned_rejected_strategies_join_paper(tmp_path, monkeypatch):
    _reg(tmp_path, monkeypatch, [("a", "paper"), ("b", "rejected"), ("c", "rejected"), ("d", "live")])
    s = _S({"paper": {"human_paper_only": {"b": {"code_hash": "abc"}, "c": {"reason": "no hash"},
                                           "d": {"code_hash": "x"}}}})
    assert signals.paper_only(s) == {"b": "abc", "d": "x"}
    assert sorted(r["name"] for r in signals.paper_rows(s)) == ["a", "b"]     # live d is not paper; c has no pin


def test_signal_refuses_code_that_differs_from_the_pin(tmp_path, monkeypatch):
    _reg(tmp_path, monkeypatch, [("b", "rejected")])
    s = _S({"paper": {"human_paper_only": {"b": {"code_hash": "pinned"}}}})
    s.data_dir = tmp_path
    written = {}
    monkeypatch.setattr("botterter.ops.paper.aggregate_1h_from_1m", lambda d, h: [])
    monkeypatch.setattr(signals, "compute_weights", lambda *a, **k: (None, None, "other"))
    monkeypatch.setattr(signals, "write_signal", lambda name, h, path, params, res, error=None: written.update(
        {name: (res, error)}))
    out = signals.run_signals_once(s, 0)
    assert out["b"] == "error: pin mismatch" and written["b"][0] is None and "pin" in written["b"][1]
