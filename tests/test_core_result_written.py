"""The answer of a write that took place and carries the findings only a pre-write check makes (core_result_written;
the review of the dependency_cycle finding, finding 1, and the lead's rulings on its second and third looks)"""
import json

import pytest

from cycle_projects import project, source


# ---------- a write that took place carries the findings only the check before it can make (review, finding 1) ----


def _closing_project(tmp_path, level):
    rules = f"dependency_cycles:\n  severity: {level}\n" if level else ""
    return project(tmp_path, "python", {"alpha": [], "beta": ["alpha"]}, rules)


def _written_answer_agrees(answer, level):
    cycles = [v for v in answer["violations"] if v["type"] == "dependency_cycle"]
    assert answer["action"] == "written" and [v["severity"] for v in cycles] == [level]
    assert answer["score_points"]["dependency_cycle"] == {"error": 30, "warning": 10, "info": 5}[level]
    assert answer["risk_score"] == min(100, sum(answer["score_points"].values()))


@pytest.mark.parametrize("level", ["warning", "info"])
def test_a_write_that_goes_through_at_a_lower_level_carries_the_finding(tmp_path, level):
    from headrace.enforcement import EnforcementLayer, safe_write_file
    from conformance.entry_calls import tool
    code = source("python", "alpha", ["beta"])
    for number, write in enumerate((lambda root: EnforcementLayer(str(root)).safe_write("app/alpha.py", code),
                                    lambda root: safe_write_file("app/alpha.py", code, str(root)),
                                    lambda root: tool(root, "safe_write", {"file_path": "app/alpha.py",
                                                                           "content": code}))):
        root = _closing_project(tmp_path / str(number), level)
        _written_answer_agrees(write(root), level)
        assert (root / "app" / "alpha.py").read_text(encoding="utf-8") == code


def _forced_write(root, code, monkeypatch, step):
    """(answer, events, trend file, files on disk) of a forced write of code to the new file app/gamma.py, with the cycle step or
    without it (the program without the finding)"""
    from headrace.core_cycles import _CoreCycles
    from headrace.enforcement import EnforcementLayer
    with monkeypatch.context() as patched:
        if not step:
            patched.setattr(_CoreCycles, "_check_cycles", lambda self, *args, **kwargs: [])
        layer, events = EnforcementLayer(str(root)), []
        for event in ("before_write", "after_write", "on_block", "on_warn"):
            layer.register_callback(event, lambda data, event=event: events.append(event))
        answer = layer.safe_write("app/gamma.py", code, force=True)
    history = root / ".headrace" / "cache" / "history.jsonl"
    trend = [{key: value for key, value in json.loads(line).items() if key != "timestamp"}
             for line in (history.read_text(encoding="utf-8").splitlines() if history.exists() else [])]
    files = sorted(str(path.relative_to(root)) for path in root.rglob("*") if path.is_file() and "cache" not in path.parts)
    return answer, events, trend, files, (root / "app" / "gamma.py").read_text(encoding="utf-8")


@pytest.mark.parametrize("deps", [["beta"], []], ids=["cycle", "plain"])
def test_a_forced_write_is_not_checked_for_new_cycles(tmp_path, monkeypatch, deps):
    """The lead's ruling on the second look: a forced write runs no pre-write check, and makes no cycle finding; its
    answer, events, trend file and files equal those of the program without the finding"""
    code = source("python", "gamma", deps)  # beta imports alpha and gamma: gamma importing beta closes a cycle
    projects = [project(tmp_path / name, "python", {"alpha": [], "beta": ["alpha", "gamma"]}) for name in ("a", "b")]
    with_step = _forced_write(projects[0], code, monkeypatch, True)
    without = _forced_write(projects[1], code, monkeypatch, False)
    assert with_step == without
    assert with_step[0]["action"] == "written" and "violations" not in with_step[0]
    # no check ran before the write: the first scan, and its trend snapshot, are of the files after it
    assert with_step[2] and with_step[2][0]["files"] == 4  # __init__, alpha, beta, gamma


def test_an_error_level_write_is_blocked(tmp_path):
    from headrace.enforcement import EnforcementLayer
    root = _closing_project(tmp_path, None)
    answer = EnforcementLayer(str(root)).safe_write("app/alpha.py", source("python", "alpha", ["beta"]))
    assert answer["action"] == "blocked" and "dependency_cycle" in json.dumps(answer["violations"])


def test_a_write_without_such_findings_answers_as_before(tmp_path):
    from headrace.enforcement import EnforcementLayer
    root = _closing_project(tmp_path, None)
    answer = EnforcementLayer(str(root)).safe_write("app/gamma.py", "VALUE = 1\n")
    assert answer["action"] == "written" and "violations" not in answer


_OFF = "enforcement:\n  enabled: false\n"


def _long_functions(count):
    """count functions of five lines each (a size warning each under max_function_lines: 3)"""
    return "".join(f"\n\ndef f{i}():\n    a = 1\n    b = 2\n    c = 3\n    return a + b + c\n" for i in range(count))


def _write_closing(tmp_path, level, long_functions=0, rules=_OFF):
    from headrace.enforcement import EnforcementLayer
    from test_conformance_results_consistency import says_it_does_not_pass, says_it_passes
    root = project(tmp_path, "python", {"alpha": [], "beta": ["alpha"]},
                   f"dependency_cycles:\n  severity: {level}\nsize:\n  max_function_lines: 3\n" + rules)
    code = source("python", "alpha", ["beta"], extra=_long_functions(long_functions))
    answer = EnforcementLayer(str(root)).safe_write("app/alpha.py", code)
    assert answer["action"] == "written"
    assert not (says_it_passes(answer) and says_it_does_not_pass(answer)), answer  # the answer's statements agree
    return answer


_BESIDE = "; beside it, the pre-write check's finding dependency_cycle ({level}), which no recheck can make: "


@pytest.mark.parametrize("level", ["warning", "info"])
def test_the_post_check_names_the_write_time_finding_beside_the_recheck(tmp_path, level):
    answer = _write_closing(tmp_path, level, rules="")
    assert answer["post_check"] == ("post-write recheck of the file on disk: risk 5/100"
                                    + _BESIDE.format(level=level) + f"risk {answer['risk_score']}/100 in all")
    assert "block_reason" not in answer


@pytest.mark.parametrize("functions,passes", [(4, True), (5, False)], ids=["55", "65"])
def test_warnings_alone_at_the_threshold_from_both_sides(tmp_path, functions, passes):
    """4 or 5 function-length warnings (40 or 50 points), the test-file note (5) and a cycle warning (10): 55 passes,
    65 reaches the pass threshold of 60, by the rule of every check result"""
    answer = _write_closing(tmp_path, "warning", functions)
    risk = answer["risk_score"]
    assert risk == 10 * functions + 15
    head = f"post-write recheck of the file on disk: risk {risk - 10}/100" + _BESIDE.format(level="warning")
    if passes:
        assert answer["post_check"] == head + f"risk {risk}/100 in all" and "block_reason" not in answer
    else:
        reason = answer["block_reason"]
        assert reason.startswith("risk score reached threshold 60: ")
        assert answer["post_check"] == head + f"risk {risk}/100 in all, the check does not pass: {reason}"


def test_an_error_level_finding_does_not_pass(tmp_path):
    answer = _write_closing(tmp_path, "error")
    assert answer["block_reason"] == "error-level violations exist"
    assert answer["post_check"].endswith(_BESIDE.format(level="error") + "risk 35/100 in all, the check does not "
                                         "pass: error-level violations exist")


def test_said_once_where_the_recheck_already_says_the_check_does_not_pass(tmp_path):
    """Six warnings on the file on disk (65): AZL-28's sentence says the check does not pass; the clause does not"""
    answer = _write_closing(tmp_path, "warning", 6)
    assert answer["post_check"].startswith("post-write recheck warning: the check does not pass: ")
    assert answer["post_check"].count("does not pass") == 1
    assert answer["post_check"].endswith(f"risk {answer['risk_score']}/100 in all")


def test_without_a_post_write_rule_the_file_is_rechecked_and_the_clause_gives_the_risk_in_all(tmp_path):
    """No post-write rule: the written file is still rechecked (the designer's answer 3 A), so the clause is the one
    after a recheck, with the answer's risk "in all", never "no post-write recheck rules" again"""
    rules = ("enforcement:\n  rules:\n    - name: soft\n      check_type: pre-write\n      threshold: 10\n"
             "      blocking: false\n")
    answer = _write_closing(tmp_path, "info", rules=rules)
    assert answer["post_check"].startswith("post-write recheck of the file on disk: risk ")
    assert answer["post_check"].endswith(_BESIDE.format(level="info") + f"risk {answer['risk_score']}/100 in all")
