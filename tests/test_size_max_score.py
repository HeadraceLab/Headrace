"""size.max_score (design "what the baseline takes a finding to be", section 4; ruling 8): the most points the size
findings of one file add to its risk score together, an integer from 0 to 100 read from the shared rules only, default
100, which is the score of before; a second capped kind in the table of kinds beside duplication.max_score."""
import json

import pytest

from headrace import Headrace, core_findings as table
from headrace.cli_commands import lint_rules
from headrace.config import ConfigManager
from headrace.core import (DUPLICATION_MAX_SCORE, SIZE_MAX_SCORE, Violation, block_reason, decide, risk_score_of,
                         score_points)
from headrace.config_keys import row
from headrace.mcp_sections import weights_sentence

from _size_limits import FUNCTION, over

# seven functions each one line past the end of the range above Python's function limit: seven warnings (design A)
LONG = "".join(f"def long_{n}():\n" + "\n".join(f"    x{i} = {i}" for i in range(over("python", FUNCTION) - 1))
               + "\n\n\n" for n in range(7))


def _v(kind, severity="warning"):
    return Violation(type=kind, severity=severity, message=kind)


def test_the_default_is_100_which_is_the_score_of_before():
    assert SIZE_MAX_SCORE == 100 and row("size.max_score").default == 100
    sizes = [_v("size")] * 7
    assert risk_score_of(sizes) == 70 and score_points(sizes) == {"size": 70}
    assert risk_score_of(sizes * 3) == 100 and score_points(sizes * 3) == {"size": 210}


@pytest.mark.parametrize("cap, expected", [(0, 0), (5, 5), (20, 20), (60, 60), (100, 70)])
def test_the_cap_is_a_parameter_of_the_score_functions(cap, expected):
    sizes = [_v("size")] * 7
    assert risk_score_of(sizes, size_max_score=cap) == expected
    assert score_points(sizes, size_max_score=cap) == ({"size": expected} if expected else {})
    assert decide(sizes, 60, size_max_score=cap)[0] == expected
    others = [_v("naming"), _v("test_presence", "info")]
    assert risk_score_of(sizes + others, DUPLICATION_MAX_SCORE, cap) == expected + 15


def test_the_two_caps_are_independent():
    found = [_v("size")] * 7 + [_v("duplication")] * 9
    assert score_points(found) == {"size": 70, "duplication": 20}
    assert score_points(found, 50, 30) == {"duplication": 50, "size": 30}
    assert block_reason(found, 60, size_max_score=30) == "risk score reached threshold 60: size 30 (capped) + duplication 20 (capped) = 50"
    assert block_reason([_v("size")] * 7, 60, size_max_score=70) == "risk score reached threshold 60: size 70"


def test_the_table_holds_two_capped_kinds_read_by_their_keys():
    assert table.capped() == (("size", "size.max_score"), ("duplication", "duplication.max_score"))
    assert table.CAPPED_TYPES == ("size", "duplication")
    assert table.cap_setting({"size": {"max_score": 7}}, 100, "size.max_score") == 7
    assert table.cap_setting({"size": {}}, 100, "size.max_score") == 100
    assert table.cap_setting({"duplication": {"max_score": 7}}, 20) == 7  # the duplication key, as before
    assert table.cap_settings({"size": {"max_score": 7}}) == {"size.max_score": 7, "duplication.max_score": 20}
    assert table.cap_settings({}) == {"size.max_score": 100, "duplication.max_score": 20}


def test_the_key_is_shared_only_for_every_family_and_of_kind_score():
    key = row("size.max_score")
    assert (key.kind, key.default, key.scope, key.families) == ("score", 100, "shared", row("duplication.max_score").families)
    schema = json.loads((__import__("pathlib").Path(__file__).resolve().parents[1] / "schemas"
                         / "rules.schema.v1.json").read_text(encoding="utf-8"))
    node = schema["properties"]["size"]["properties"]["max_score"]
    assert node["type"] == "integer" and node["minimum"] == 0 and node["maximum"] == 100
    for family in ("python", "jvm"):
        family_schema = json.loads((__import__("pathlib").Path(__file__).resolve().parents[1] / "schemas"
                                    / f"rules.{family}.schema.v1.json").read_text(encoding="utf-8"))
        assert "max_score" not in family_schema["properties"]["size"]["properties"]


@pytest.fixture
def project(tmp_path):
    (tmp_path / "a.py").write_text(LONG, encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    return tmp_path


def _rules(project, text):
    (project / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")


def test_a_file_of_seven_long_functions_fails_by_default_and_passes_under_a_cap(project, monkeypatch, capsys):
    """Trial t4 of the design: risk 75, size 70 + test_presence 5, does not pass; with size.max_score 20 the size
    points are 20 and the file passes. Mutant: the cap read from the duplication section (killed); the cap applied
    to duplicate names as well (held by the points)"""
    plain = Headrace(str(project)).check_file("a.py")
    assert (plain.risk_score, plain.go_ahead, plain.score_points) == (75, False, {"size": 70, "test_presence": 5})
    _rules(project, "size:\n  max_score: 20\n")
    capped = Headrace(str(project)).check_file("a.py")
    assert (capped.risk_score, capped.go_ahead, capped.score_points) == (25, True, {"size": 20, "test_presence": 5})
    assert len(capped.violations) == len(plain.violations)  # every finding is still listed
    import sys
    from headrace import cli
    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "a.py"])
    cli.main()
    out = capsys.readouterr().out
    assert "Risk score: 25/100" in out and "Points: size 20, test_presence 5" in out
    _rules(project, "size:\n  max_score: 0\n")
    assert Headrace(str(project)).check_file("a.py").score_points == {"test_presence": 5}


def test_the_enforcement_layer_and_the_mcp_tools_apply_the_cap(project):
    from headrace.enforcement import EnforcementLayer
    from headrace.tools.check_tools import CheckNewCodeTool
    _rules(project, "size:\n  max_score: 20\n")
    guard = Headrace(str(project))
    other = LONG.replace("long_", "other_")  # other names: no duplicate name with a.py
    before = EnforcementLayer(str(project), guard=guard).check_before_write("b.py", other)
    assert before.passed and before.risk_score == 25 and before.score_points == {"size": 20, "test_presence": 5}
    answer = CheckNewCodeTool().execute(guard, {"file_path": "b.py", "code": other})
    assert answer["go_ahead"] and answer["risk_score"] == 25


def test_a_wrong_value_falls_back_to_the_default_with_a_warning(project):
    _rules(project, "size:\n  max_score: 120\n")
    config = ConfigManager(str(project)).config
    assert "max_score" not in config["size"]
    assert any(f["message"].endswith("size.max_score should be an integer from 0 to 100, using the default value")
               for f in lint_rules(project))
    assert Headrace(str(project)).check_file("a.py").risk_score == 75


def test_a_family_may_not_set_the_cap(project):
    """A key of the shared rules written in family rules refuses the file that holds it, whatever its value (the
    designer's letter 3 (b) of 2026-12-23): every file fails with the rules_file error"""
    _rules(project, "languages:\n  python:\n    size:\n      max_score: 20\n")
    result = Headrace(str(project)).check_file("a.py")
    assert [v.type for v in result.violations].count("rules_file") == 1 and result.risk_score == 100
    assert any(f["message"].startswith("rules file cannot be loaded: ") and "(languages.python.size.max_score at line "
               in f["message"] for f in lint_rules(project))


def test_the_instructions_name_the_cap_only_below_100(project):
    # The designer's wording A of 2026-12-08 (his answer 3 (i)), word for word
    assert weights_sentence({}) == ("Risk score: error 30, warning 10, info 5 (a duplicate body at info 0, duplicate "
                                    "names at most 20 together), cap 100; score_points: points per type.")
    assert weights_sentence({"size": {"max_score": 40}}) == (
        "Risk score: error 30, warning 10, info 5 (a duplicate body at info 0, size findings at most 40 together, "
        "duplicate names at most 20 together), cap 100; score_points: points per type.")
    # Review H1: duplication.max_score is an existing key, capped at any value and named at any value, as on main; the
    # rule "100 is no cap" is the size row's alone (a flag of the row, not a test of the key's name)
    assert table.weights_clause({"size.max_score": 100, "duplication.max_score": 100}) == (
        "a duplicate body at info 0, duplicate names at most 100 together")
    assert weights_sentence({"duplication": {"max_score": 100}}) == (
        "Risk score: error 30, warning 10, info 5 (a duplicate body at info 0, duplicate names at most 100 together), "
        "cap 100; score_points: points per type.")


def test_the_three_weights_of_the_sentence_are_the_score_s_own(monkeypatch):
    """The weights the sentence names are those the risk score counts (core_score.SEVERITY_SCORES), not typed a
    second time (invariant A): a weight changed in the score's table changes the sentence"""
    from headrace import core_score
    monkeypatch.setitem(core_score.SEVERITY_SCORES, "error", 31)
    monkeypatch.setitem(core_score.SEVERITY_SCORES, "warning", 11)
    monkeypatch.setitem(core_score.SEVERITY_SCORES, "info", 6)
    assert weights_sentence({}).startswith("Risk score: error 31, warning 11, info 6 (")


def test_the_cap_of_the_sentence_is_the_score_s_own(monkeypatch):
    """The cap the sentence names is core_findings.SCORE_CAP, the one place the score's cap of 100 is written, not typed
    a second time (the look's L2 of 2026-12-08; its own name since design K1, line C, beside a kind's NO_CAP)"""
    from headrace import core_findings
    monkeypatch.setattr(core_findings, "SCORE_CAP", 90)
    assert weights_sentence({}).endswith("), cap 90; score_points: points per type.")


def test_a_duplication_cap_of_100_still_caps_as_on_main_and_the_size_row_alone_knows_no_cap_at_100():
    """Review H1 (the reviewer's dup100 case: twelve shared names, duplication.max_score 100): main gives
    `duplication 100 (capped)`; the rule that 100 is no cap holds for size.max_score only, by the row's flag"""
    names = [_v("duplication")] * 12 + [_v("test_presence", "info")]
    assert score_points(names, 100) == {"duplication": 100, "test_presence": 5}
    assert block_reason(names, 60, 100) == ("risk score reached threshold 60: duplication 100 (capped) + test_presence 5 "
                                           "= 105, counted as 100")
    assert score_points([_v("size")] * 12, size_max_score=100) == {"size": 120}
    assert table.BY_NAME["duplication"].capped_at_100 is True and table.BY_NAME["size"].capped_at_100 is False
    assert all(kind.capped_at_100 for kind in table.KINDS if kind.name != "size")
    assert table.cap_applies("duplication", 100) and not table.cap_applies("size", 100) and table.cap_applies("size", 99)
    assert table.weights_clause({"size.max_score": 99, "duplication.max_score": 100}) == (
        "a duplicate body at info 0, size findings at most 99 together, duplicate names at most 100 together")
