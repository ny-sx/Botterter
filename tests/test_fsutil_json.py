"""fsutil.write_json / read_json (2026-12-20 cleanup: one atomic JSON writer instead of eight copies)."""
from botterter.fsutil import read_json, write_json


def test_write_json_is_atomic_and_read_json_tolerates_missing_or_broken(tmp_path):
    p = tmp_path / "a" / "b.json"
    assert read_json(p) == {}
    write_json(p, {"x": 1.5, "s": "株"}, ensure_ascii=False)
    assert read_json(p) == {"x": 1.5, "s": "株"} and not (tmp_path / "a" / "b.json.tmp").exists()
    p.write_text("{broken", encoding="utf-8")
    assert read_json(p) == {}
