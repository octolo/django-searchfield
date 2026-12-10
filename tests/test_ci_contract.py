"""CI must run the suite and fail when it is missing."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_ci_fails_closed_when_tests_are_absent_and_installs_wheels():
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "Expected automated tests are absent." in workflow
    assert "python -m pytest" in workflow
    assert "No automated tests are currently present" not in workflow
    install = workflow.split("install-wheels:", 1)[1].split("\n  maintainability:", 1)[0]
    assert "continue-on-error" not in install
