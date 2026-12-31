"""A name the file system refuses is one more unusable case of the path arguments (queue row AZL-34).

Generated from the table of tool arguments (headrace.tools.argument_rows): every path argument of every tool, through
the server and as a direct call, with names the file system refuses for the name alone (on macOS and Linux:
ENAMETOOLONG, a component or the whole path longer than the file system takes; which name is refused is the file
system's own verdict, asked by os.lstat of the whole path and of each component in the project root, so the case of
two-byte characters is refused on Linux and taken on macOS).
No exception leaves a tool and no answer shows the absolute path of the project's parent; each argument answers the
case in the form its row states for it (Q6 of 2026-11-25: by the kind of the tool and of the argument): the data
tools with a tool error "invalid path: <reason>" with the reason error_reason gives, the verdict tools inside their
result with the path violation "invalid path: <reason>" (check_file too, as Headrace.check_file gives it: the designer's
answer Q12 of 2026-11-27, which replaced its file finding "cannot read file: <path> (<reason>)"), safe_write in its
refusal form, and check_naming, whose path is a language name, not at all (its names are checked)."""
import errno
import json
import os
import posixpath
from pathlib import Path

import pytest

from conformance import tool_arguments as listed
from conformance.tool_calls import TOOLS, call
from headrace import Headrace
from headrace.tools import argument_kinds

PATH_ROWS = [row for row in listed.ROWS if row.kind in listed.PATH_KINDS]
REFUSED = {
    "a component longer than the limit": "src/" + "x" * 300 + ".py",
    "a component longer than the limit under a directory that does not exist": "nosuchdir/" + "x" * 300 + ".py",
    "a path longer than the limit": "/".join(["d" * 200] * 25) + "/x.py",
    "a component of 200 two-byte characters": "src/" + "é" * 200 + ".py",
}
TOO_LONG = "invalid path: " + os.strerror(errno.ENAMETOOLONG)


@pytest.fixture(scope="module")
def trial(tmp_path_factory):
    base = tmp_path_factory.mktemp("refused")
    for rel, text in listed.PROJECT.items():
        path = base / "project" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Headrace(str(base / "project"))


def _refused_here(guard, value: str) -> bool:
    """Whether this file system refuses the name of the path value gives inside the project (normalised): the whole
    path, or one of its components as a name in the project root (a lookup stops at a component that does not exist
    before it judges a later one)"""
    rel = posixpath.normpath(value)
    for candidate in [rel] + [part for part in rel.split("/") if part not in ("", ".", "..")]:
        try:
            os.lstat(os.path.join(guard.project_path, candidate))
        except OSError as error:
            if error.errno == errno.ENAMETOOLONG:
                return True
    return False


def _args(row, value) -> dict:
    required = {r.name: listed.good(row.tool, r.name) for r in listed.ROWS if r.tool == row.tool and r.required}
    return {**required, row.name: value}


def _form(response) -> str:
    result = response["result"]
    answer = json.loads(result["content"][0]["text"])
    if result["isError"]:
        return listed.TOOL_ERROR
    if any(v.get("type") == "path" for v in answer.get("violations") or []):
        return listed.PATH_VIOLATION  # the verdict form (check_file's too, Q12 of 2026-11-27)
    return listed.ACCEPTED


CASES = [pytest.param(row, label, id=f"{row.key}-{label}") for row in PATH_ROWS for label in REFUSED]


@pytest.mark.parametrize("row,label", CASES)
def test_a_refused_name_is_answered_in_the_form_the_row_states_for_nul(row, label, trial):
    value = REFUSED[label]
    if not _refused_here(trial, value):
        pytest.skip("this file system takes the name")
    response, escaped = call(trial, row.tool, _args(row, value))
    assert "error" not in response and escaped is None, (response, escaped)
    cell = row.answer(argument_kinds.REFUSED_NAME)
    assert cell.form == row.answer(listed.NUL).form
    assert _form(response) == cell.form, response
    answer = json.loads(response["result"]["content"][0]["text"])
    if cell.form == listed.TOOL_ERROR:
        assert answer["error"] == TOO_LONG, answer
    elif cell.form == listed.ACCEPTED:  # a language name: its names are checked (Q6 ruling 2)
        assert answer["skipped_checks"] == [] and not any(v["type"] == "path" for v in answer["violations"])
    elif row.tool == "check_file":  # the API's path finding (Q12 of 2026-11-27), also under a missing directory
        api = [(v.type, v.message) for v in trial.check_file(value).violations]
        assert [(v["type"], v["message"]) for v in answer["violations"]] == api and api[0][0] == "path", answer
        assert api[0][1].startswith("invalid path: "), api
    else:
        assert any(v["type"] == "path" and v["message"].startswith("invalid path: ") for v in answer["violations"])


@pytest.mark.parametrize("row,label", CASES)
def test_no_answer_shows_the_project_s_parent_and_a_direct_call_answers_alike(row, label, trial):
    value = REFUSED[label]
    if not _refused_here(trial, value):
        pytest.skip("this file system takes the name")
    response, _ = call(trial, row.tool, _args(row, value))
    text = response["result"]["content"][0]["text"]
    parent = Path(trial.project_path).parent
    assert str(parent) not in text and str(parent.resolve()) not in text
    direct = TOOLS[row.tool].execute(trial, _args(row, value))
    assert json.loads(json.dumps(direct)) == json.loads(text)


def test_the_table_has_the_case_with_a_cell_per_path_argument_in_the_form_of_its_nul_cell():
    case = getattr(argument_kinds, "REFUSED_NAME", None)
    assert case is not None
    for row in PATH_ROWS:
        assert case in row.cases, row.key
        cell, nul = row.answer(case), row.answer(listed.NUL)
        assert cell.form == nul.form, row.key
        if row.path_kind == argument_kinds.LANGUAGE_NAME:  # never refused (Q6 ruling 2)
            assert cell.form == listed.ACCEPTED, row.key
        else:  # check_file too (Q12 of 2026-11-27): the path violation of every verdict tool
            assert cell.sentence == listed.INVALID_PATH, row.key
        if cell.form == listed.TOOL_ERROR:
            assert cell.made_by == argument_kinds.RESOLVER, row.key
    assert not any(case in row.cases for row in listed.ROWS if row.kind not in listed.PATH_KINDS)


def test_a_name_the_file_system_takes_is_answered_as_before(trial):
    """The rule asks the file system: a long name it takes (255 characters) is no refused name"""
    value = "src/" + "x" * 252 + ".py"
    assert not _refused_here(trial, value)
    response, escaped = call(trial, "check_file", {"file_path": value})
    assert escaped is None and response["result"]["isError"] is False
    assert json.loads(response["result"]["content"][0]["text"])["summary"] == "❌ file does not exist: " + value


WRITERS = ("safe_write", "sync_export")


@pytest.mark.parametrize("row", [pytest.param(row, id=row.key) for row in PATH_ROWS if row.tool not in WRITERS])
def test_a_long_component_that_dotdot_takes_away_names_the_file_it_leads_to(row, trial):
    """The name is judged as the tool resolves it inside the project: <300 x>/../src/app/a.py is src/app/a.py"""
    answers = [call(trial, row.tool, _args(row, value))[0] for value in ("x" * 300 + "/../src/app/a.py", "src/app/a.py")]
    texts = [json.loads(response["result"]["content"][0]["text"]) for response in answers]
    for text in texts:
        text.pop("file", None)
        for violation in text.get("violations") or []:
            violation.pop("file", None)
    assert texts[0] == texts[1]


@pytest.mark.parametrize("row", [pytest.param(row, id=row.key) for row in PATH_ROWS])
def test_a_path_outside_the_project_is_answered_as_outside_even_with_a_refused_name(row, trial, tmp_path):
    """Confinement first: an absolute path outside the project whose last component the file system refuses gets the
    row's answer to a path outside the project"""
    value = str(tmp_path / ("x" * 300 + ".py"))
    response, escaped = call(trial, row.tool, _args(row, value))
    assert escaped is None
    cell = row.answer(listed.OUTSIDE_ABSOLUTE)
    assert _form(response) == cell.form, response
    answer = json.loads(response["result"]["content"][0]["text"])
    if cell.form == listed.TOOL_ERROR:
        assert answer["error"] == listed.OUTSIDE.format(path=value)
    elif cell.form == listed.ACCEPTED:  # a language name: its names are checked (Q6 ruling 2)
        assert not any(v["type"] == "path" for v in answer["violations"])
    else:
        assert any(v["message"] == listed.OUTSIDE.format(path=value) for v in answer["violations"])


@pytest.mark.parametrize("row", [pytest.param(row, id=row.key) for row in PATH_ROWS])
def test_the_refused_answer_has_the_keys_of_the_row_s_answer_to_a_nul_character(row, trial):
    keys = []
    for value in (listed.REFUSED_PATH, listed.NUL_PATH):
        response, _ = call(trial, row.tool, _args(row, value))
        keys.append(list(json.loads(response["result"]["content"][0]["text"])))
    assert keys[0] == keys[1]


# The keys of safe_write's answer to a path it refuses, in their order: the refusal, then each list with its count right
# after it (design K6, C2c)
REFUSED_WRITE = ["success", "error", "message", "risk_score", "violations", "action", "skipped_checks",
                 "skipped_checks_count", "skips", "skips_count"]
# The cases answered before any path is read (no value, or no string): the error alone
NO_PATH = {listed.MISSING, listed.WRONG_TYPE}
SAFE_WRITE_PATH = listed.BY_KEY["safe_write.file_path"]


@pytest.mark.parametrize("case", SAFE_WRITE_PATH.cases)
def test_every_road_that_refuses_a_path_to_safe_write_gives_its_keys_in_one_order(case, trial):
    """Over the cases the table of tool arguments lists for the path, whichever road refuses it (the resolver a name the
    file system refuses, the enforcement layer the others): one maker of the order (core_result_json.merged), so that
    a case added to the table is held too"""
    row = SAFE_WRITE_PATH
    value = listed.unusable(row, case, str(Path(trial.project_path).parent / "outside" / "x.py"))
    args = {key: given for key, given in _args(row, value).items() if case != listed.MISSING or key != row.name}
    answer = json.loads(call(trial, row.tool, args)[0]["result"]["content"][0]["text"])
    assert list(answer) == (["error"] if case in NO_PATH else REFUSED_WRITE), answer
    assert case in NO_PATH or answer["action"] == "rejected", answer


def test_a_bare_long_target_is_a_name_and_the_cell_says_when_it_applies(trial):
    cell = listed.BY_KEY["check_dependency.target"].answer(argument_kinds.REFUSED_NAME)
    assert "read as a path" in cell.applies and "bare name" in cell.applies
    response, escaped = call(trial, "check_dependency", {"source": "src/app/a.py", "target": "x" * 300 + ".py"})
    assert escaped is None and response["result"]["isError"] is False


def test_the_refused_name_violation_names_the_path_as_given(trial):
    """When only the file system's verdict refuses the name, the violation names the path the caller gave, as the
    violation of a NUL character does"""
    error = OSError(errno.ENAMETOOLONG, os.strerror(errno.ENAMETOOLONG))
    violation = trial._checker._unusable_target("src/a.py", refused=error, shown="./src/a.py")
    assert (violation.file, violation.message) == ("./src/a.py", TOO_LONG)
