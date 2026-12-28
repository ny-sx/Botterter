"""CLAUDE.md is the shared core; each domain's rules (agents/rules/<domain>.md) reach that domain's research, reviewer
and fixer prompts (2026-12-20 cleanup, human decision)."""
from pathlib import Path

from botterter.agent import research as R

ROOT = Path(__file__).resolve().parents[1]
MARKERS = {"hl": "## Writing a strategy", "eq": "moomoo stage 2", "fx": "Third domain: MT5", "gold": "GOLD EA lane",
           "jp225": "# Nikkei 225 research lane (rules)", "majors": "# Major currencies research lane (rules)"}


def test_each_domain_prompt_carries_only_its_own_rules():
    for dom, marker in MARKERS.items():
        p = R.render_prompt("RID", 1, domain=dom)
        assert marker in p and f"agents/rules/{dom}.md" in p
        assert "{run_id}" not in p
        for other, m in MARKERS.items():
            if other != dom and not (dom == "gold" and other == "fx"):
                assert m not in p, (dom, other)


def test_rules_are_appended_after_placeholders_are_filled(tmp_path):
    (tmp_path / "hl.md").write_text("keep {date} and {run_id} literally", encoding="utf-8")
    out = R.with_domain_rules("prompt", "hl", rules_dir=tmp_path)
    assert out.startswith("prompt") and out.endswith("keep {date} and {run_id} literally")
    assert R.with_domain_rules("prompt", "none", rules_dir=tmp_path) == "prompt"


def test_claude_md_keeps_the_hard_rules_and_points_to_every_domain():
    core = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    assert "## Hard rules (never break)" in core and "Never place real orders" in core
    for dom in MARKERS:
        assert f"agents/rules/{dom}.md" in core and (ROOT / "agents" / "rules" / f"{dom}.md").exists()
    assert "agents/rules/dev.md" in core and (ROOT / "agents" / "rules" / "dev.md").exists()
    assert len(core.split()) < 1500


def test_reviewer_and_fixer_prompts_carry_the_domain_rules(monkeypatch):
    from botterter.agent import fixer as F

    monkeypatch.setattr(F, "open_decisions", lambda: {})
    monkeypatch.setattr(F, "recent_proposals", lambda: [])
    assert MARKERS["eq"] in F.render_prompt("eq", "RID", "- 懸念", 2)
    assert "with_domain_rules(prompt, domain)" in (ROOT / "src" / "botterter" / "agent" / "review.py").read_text("utf-8")
