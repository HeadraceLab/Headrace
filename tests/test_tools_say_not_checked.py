"""Every tool with a project file or a language name answers a path that no check looks at as not checked, never as a
pass (the designer's S0 B-7 and Part B 9, fact B21; Q6 ruling 5 of 2026-11-25): risk_level "not_checked", a summary
that starts with "⏭️ not checked" (or the left-out summary check_new_code gives) and the reason in skipped_checks.
check_naming carries the two keys whenever no naming check ran (corrected 7.1-11), check_dependency the mark it
gives a source the checks leave out; safe_write refuses to write such a file, as before; check_naming without a path
checks in the project language."""
import json

import pytest

from conformance.tool_calls import call
from headrace import Headrace

CODE = "def BadName():\n    return 1\n"
# A Python project with files no project language reads, and a file .gitignore leaves out
FILES = {"pyproject.toml": "[project]\nname = 'app'\n", "src/app/__init__.py": "", "src/app/a.py": "x = 1\n",
         "notes.txt": "n\n", "src/Makefile": "all:\n", "src/tool.go": "package tool\n", ".gitignore": "src/gen/\ngen/\n",
         "src/gen/g.py": CODE, "gen/notes.txt": "n\n"}
EXISTING = ("notes.txt", "src/Makefile", "src/tool.go")
MISSING = ("missing.txt", "src/Rakefile", "src/new.go")


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    root = tmp_path_factory.mktemp("not-checked") / "project"
    for rel, text in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return Headrace(str(root))


def _served(guard, tool: str, args: dict) -> dict:
    response = call(guard, tool, args)[0]
    assert response["result"]["isError"] is False, response
    return json.loads(response["result"]["content"][0]["text"])


def _note(guard, path: str) -> str:
    """The note check_new_code gives the path (the one statement of why no check ran)"""
    return guard.check_new_code(path, CODE).skipped_checks[0]


def _reads_as_not_checked(answer: dict, note: str, path: str):
    assert answer["risk_level"] == "not_checked", answer
    assert answer["summary"].startswith("⏭️ not checked") and answer["summary"].endswith(": " + path), answer
    assert answer["skipped_checks"] == [note], answer


_FILE_TOOLS = {"check_new_code": {"code": CODE}, "pre_flight_check": {"code": CODE},
               "enforcement_check": {"content": CODE}}


@pytest.mark.parametrize("tool", sorted(_FILE_TOOLS))
@pytest.mark.parametrize("path", EXISTING + MISSING)
def test_the_tools_that_check_a_file_say_not_checked(tool, path, project):
    _reads_as_not_checked(_served(project, tool, {"file_path": path, **_FILE_TOOLS[tool]}), _note(project, path), path)


@pytest.mark.parametrize("path", EXISTING)
def test_check_file_says_not_checked(path, project):
    _reads_as_not_checked(_served(project, "check_file", {"file_path": path}), _note(project, path), path)


@pytest.mark.parametrize("path", EXISTING + MISSING)
def test_check_naming_says_not_checked(path, project):
    answer = _served(project, "check_naming", {"code": CODE, "file_path": path})
    assert answer["violations_count"] == 0 and answer["violations"] == [], answer
    _reads_as_not_checked(answer, _note(project, path), path)


def test_check_naming_says_not_checked_for_a_file_gitignore_leaves_out(project):
    """Corrected 7.1-11: the mark goes with every note of naming_skips, the summary being check_new_code's"""
    answer = _served(project, "check_naming", {"code": CODE, "file_path": "src/gen/g.py"})
    expected = project.check_new_code("src/gen/g.py", CODE)
    assert answer == {"violations_count": 0, "violations": [], "skipped_checks": expected.skipped_checks,
                      "skipped_checks_count": len(expected.skipped_checks),  # their number (design K6, C2c)
                      "skips": [], "skips_count": 0,  # no record of a cut (design K3)
                      "summary": expected.summary, "risk_level": "not_checked"}
    assert answer["summary"] == "⏭️ not checked, ignored by .gitignore: src/gen/g.py"


@pytest.mark.parametrize("path", EXISTING + MISSING)
def test_check_dependency_marks_a_source_no_project_language_reads(path, project):
    answer = _served(project, "check_dependency", {"source": path, "target": "os"})
    _reads_as_not_checked(answer, _note(project, path), path)
    assert answer["is_forbidden"] is False and answer["recommendation"] == answer["summary"]


def test_check_dependency_marks_a_left_out_source_of_no_project_language_as_check_new_code_does(project):
    """Review L2: a source both left out and of no project language carries the left-out note first, the note
    check_new_code gives the same path (ignored by .gitignore, not the .txt note)"""
    answer = _served(project, "check_dependency", {"source": "gen/notes.txt", "target": "os"})
    expected = project.check_new_code("gen/notes.txt", CODE)
    assert expected.skipped_checks == ["file ignored by .gitignore"], expected.skipped_checks
    assert answer["skipped_checks"] == expected.skipped_checks and answer["summary"] == expected.summary, answer


@pytest.mark.parametrize("path", EXISTING + MISSING)
def test_safe_write_refuses_to_write_it(path, project):
    response = call(project, "safe_write", {"file_path": path, "content": CODE})[0]
    answer = json.loads(response["result"]["content"][0]["text"])
    assert response["result"]["isError"] is True and answer["action"] == "rejected", answer
    assert answer["error"].startswith(f"only code files can be written: {path} is not a code file"), answer


def test_check_naming_without_a_path_checks_in_the_project_language(project):
    answer = _served(project, "check_naming", {"code": CODE})
    assert answer["violations_count"] == 1 and answer["skipped_checks"] == [], answer
    assert "summary" not in answer and "risk_level" not in answer


def test_a_checked_file_carries_no_mark(project):
    assert set(_served(project, "check_naming", {"code": CODE, "file_path": "src/app/a.py"})) == {
        "violations_count", "violations", "skipped_checks", "skipped_checks_count", "skips",
        "skips_count"}  # (skips: design K3; skipped_checks_count: design K6, C2c)
    answer = _served(project, "check_dependency", {"source": "src/app/a.py", "target": "os"})
    assert not {"summary", "risk_level", "skipped_checks"} & set(answer), answer
