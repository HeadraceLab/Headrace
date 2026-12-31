"""duplication.max_score: the duplicate-name warnings of one file add at most max_score points (default 20) to its
risk score; every warning is still listed and counted in the summary (follow-up ruling X2 of 2026-11-13)"""
import pytest

from headrace import Headrace
from headrace.cli_commands import lint_rules
from headrace.config import ConfigManager
from headrace.core import DUPLICATION_MAX_SCORE, Violation, decide, risk_score_of


def _v(kind, severity="warning"):
    return Violation(type=kind, severity=severity, message=kind)


def test_the_default_is_20_points():
    assert DUPLICATION_MAX_SCORE == 20


def test_duplicate_names_add_at_most_20_points_by_default():
    assert risk_score_of([_v("duplication")] * 129) == 20
    assert risk_score_of([_v("duplication")] * 2) == 20
    assert risk_score_of([_v("duplication")]) == 10


def test_the_other_violations_count_in_full_beside_the_cap():
    others = [_v("size"), _v("size"), _v("naming"), _v("test_presence", "info")]
    assert risk_score_of(others + [_v("duplication")] * 129) == 55
    assert risk_score_of(others + [_v("duplicate_content", "info")] + [_v("duplication")] * 129) == 55


def test_duplicate_content_findings_are_not_capped():
    assert risk_score_of([_v("duplicate_content", "warning")] * 5) == 50


@pytest.mark.parametrize("cap, expected", [(0, 0), (5, 5), (20, 20), (60, 60), (100, 100)])
def test_the_cap_is_a_parameter(cap, expected):
    assert risk_score_of([_v("duplication")] * 129, cap) == expected


def test_error_level_names_are_capped_in_points_but_still_withhold_the_pass():
    score, go_ahead, level = decide([_v("duplication", "error")] * 4)
    assert (score, go_ahead, level) == (20, False, "high")


def test_decide_takes_the_cap():
    assert decide([_v("duplication")] * 129)[:2] == (20, True)
    assert decide([_v("duplication")] * 129, 60, 100)[:2] == (100, False)


# ---------- the rules key ----------

def _normalised(section):
    warnings = []
    return ConfigManager._normalize_switches("duplication", section, warnings.append), warnings


@pytest.mark.parametrize("value", [0, 1, 20, 55, 100])
def test_an_integer_from_0_to_100_is_kept(value):
    assert _normalised({"max_score": value}) == ({"max_score": value}, [])


@pytest.mark.parametrize("value", [-1, 101, "20", 2.5, True, False, None, [20]])
def test_any_other_value_falls_back_to_the_default(value):
    section, warnings = _normalised({"max_score": value})
    assert section == {}
    assert warnings == ["duplication.max_score should be an integer from 0 to 100, using the default value"]


def _lint(tmp_path, text):
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")
    (tmp_path / "app.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    return [(f["level"], f["message"]) for f in lint_rules(tmp_path)]


def test_rules_check_knows_the_key(tmp_path):
    findings = _lint(tmp_path, "duplication:\n  max_score: 30\n")
    assert not [message for level, message in findings if level in ("warning", "error")], findings


def test_rules_check_reports_a_value_out_of_range(tmp_path):
    findings = _lint(tmp_path, "duplication:\n  max_score: 150\n")
    assert [message for level, message in findings if level == "error"] == [  # a refusal (design K1, line A1)
        "rules file cannot be loaded, a mistake in it would loosen the gate: .headrace/rules.yaml "
        "(duplication.max_score at line 2 is 150; a right value is an integer from 0 to 100)"], findings


# ---------- end to end: a file beside its copy ----------

_HELPERS = 40


def _project(tmp_path, rules=None):
    body = "".join(f"def helper_{i:03d}(value):\n    return value * {i + 2}\n\n\n" for i in range(_HELPERS))
    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'x'\n", encoding="utf-8")
    (tmp_path / "native").mkdir()
    (tmp_path / "native" / "big.py").write_text(body, encoding="utf-8")
    (tmp_path / "native" / "new.py").write_text(body, encoding="utf-8")
    if rules is not None:
        (tmp_path / ".headrace").mkdir()
        (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return Headrace(str(tmp_path))


def _names(result):
    return [v for v in result.violations if v.type == "duplication"]


def test_a_copied_file_lists_every_name_and_passes(tmp_path):
    result = _project(tmp_path).check_file("native/new.py")
    assert len(_names(result)) == _HELPERS
    others = sum({"error": 30, "warning": 10, "info": 5}[v.severity] for v in result.violations
                 if v.type != "duplication")
    assert result.risk_score == others + 20
    assert result.go_ahead is True
    assert f"{_HELPERS} warnings" in result.summary or f"{_HELPERS + 1} warnings" in result.summary


def test_max_score_100_gives_the_score_of_before(tmp_path):
    result = _project(tmp_path, "duplication:\n  max_score: 100\n").check_file("native/new.py")
    assert len(_names(result)) == _HELPERS
    assert (result.risk_score, result.go_ahead) == (100, False)


def test_max_score_0_leaves_the_names_out_of_the_score(tmp_path):
    result = _project(tmp_path, "duplication:\n  max_score: 0\n").check_file("native/new.py")
    others = sum({"error": 30, "warning": 10, "info": 5}[v.severity] for v in result.violations
                 if v.type != "duplication")
    assert len(_names(result)) == _HELPERS and result.risk_score == others


def test_check_new_code_applies_the_cap(tmp_path):
    guard = _project(tmp_path)
    code = (tmp_path / "native" / "big.py").read_text(encoding="utf-8")
    result = guard.check_new_code("native/third.py", code)
    assert len(_names(result)) == _HELPERS
    assert result.go_ahead is True and result.risk_score < 60
