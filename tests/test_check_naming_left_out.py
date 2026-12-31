"""check_naming has no second opinion on what the project checks (queue row AZL-30).

For a path that check_new_code does not name-check because the project leaves the file out (exempt from the naming
check or from every check, outside scope, ignored by .gitignore, matched by ignore_patterns, under a directory the scan
skips, minified), the MCP tool answers no violations and the reason in skipped_checks, in the words check_new_code
gives for the same path; Headrace.check_naming keeps its return type (an empty list) and Headrace.naming_skips gives the
reason. An exemption that names only other checks leaves naming checked. (Exemptions are set in the shared rules only:
written in a family's rules file they refuse that file, whatever their value, the designer's letter 3 (b) of 2026-12-23,
held by tests/test_shared_key_in_family_rules.py, so this project writes none there.) A checked path and no path
answer as before. Since Q6 (rulings 2 and 5 of 2026-11-25) the tool's answer carries the
not-checked mark (summary, risk_level "not_checked") whenever no naming check ran, and a path that cannot be a project
path is a language name: its extension chooses the language and the names are checked."""
import json
from pathlib import Path

import pytest

from conformance.tool_calls import call
from headrace import Headrace
from headrace.skip_notes import MINIFIED_FILE_SKIP

BAD_PY = "def BadName():\n    return 1\n"
BAD_JS = "function Bad_Name() { return 1; }\n"
RULES = """scope: ["src/**"]
exemptions:
  - pattern: "src/legacy/**"
    reason: kept as is
  - pattern: "src/names/**"
    reason: names of the vendor API
    checks: [naming]
  - pattern: "src/cov/**"
    reason: no tests here
    checks: [test_presence]
  - pattern: "src/ws/**"
    reason: "multi\n  line   reason"
    checks: [naming]
"""
# path -> the note check_new_code gives for it (and so check_naming), in the Python project below
LEFT_OUT = {
    "src/legacy/x.py": "file exempt: kept as is",
    "src/names/x.py": "naming (file exempt from this check: names of the vendor API)",
    "outside_scope/x.py": "file outside scope",
    "src/skip/x.py": "file exempted by ignore_patterns",
    "src/ignored/x.py": "file ignored by .gitignore",
    "src/a.gen.py": "file ignored by .gitignore",
    "src/node_modules/x.py": "file under a directory the scan skips (node_modules)",
    "src/ws/x.py": "naming (file exempt from this check: multi line reason)",  # the reason on one line
    "outside_both/x.py": "file outside scope",  # outside scope and matched by ignore_patterns: scope comes first
    "src/skip/a.min.js": "file exempted by ignore_patterns",  # also minified: ignore_patterns comes first (AZL-43)
}
CHECKED = ("src/new.py", "src/cov/x.py")


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    root = tmp_path_factory.mktemp("left_out") / "project"
    return Headrace(str(_write(root, {
        "pyproject.toml": "[project]\nname = 'app'\n", "src/app.py": "VALUE = 1\n",
        ".headrace/rules.yaml": RULES,
        ".headrace/enforcement.json": json.dumps({"enforcement": {"ignore_patterns": ["src/skip/**", "outside_both/**"]}}),
        ".gitignore": "src/ignored/\n*.gen.py\n", "src/legacy/old.py": "VALUE = 1\n"})))


@pytest.fixture(scope="module")
def js_project(tmp_path_factory):
    root = tmp_path_factory.mktemp("left_out_js") / "project"
    return Headrace(str(_write(root, {"package.json": '{"name": "app"}\n', "src/app.js": "const value = 1;\n"})))


def tool(guard, code: str, path=None) -> dict:
    """The MCP tool's answer, called as the server calls it (and directly: nothing escapes)"""
    args = {"code": code} if path is None else {"code": code, "file_path": path}
    response, escaped = call(guard, "check_naming", args)
    assert escaped is None and not response["result"]["isError"], response
    return json.loads(response["result"]["content"][0]["text"])


def new_code_naming_notes(guard, path: str, code: str):
    """The notes check_new_code gives for the path that say why the names were not checked: its one note when it
    checks nothing, else its naming note; the notes of the rules' settings not read, which every result and
    check_naming's answer end with (Headrace.not_read_notes), are left out here, since they say nothing of why"""
    result = guard.check_new_code(path, code)
    if result.risk_level == "not_checked":
        notes = list(guard.not_read_notes)
        assert not notes or list(result.skipped_checks[-len(notes):]) == notes
        return [note for note in result.skipped_checks if note not in guard.not_read_notes]
    return [note for note in result.skipped_checks if note.startswith("naming (")]


def marked(guard, path: str, note: str) -> dict:
    """The tool's answer for a path no naming check ran on (corrected 7.1-11): no violations, the note, and the mark,
    whose summary is check_new_code's for a file the checks leave out whole, else the not-checked summary"""
    result = guard.check_new_code(path, BAD_PY if path.endswith(".py") else BAD_JS)
    summary = result.summary if result.risk_level == "not_checked" else f"⏭️ not checked, {note}: {path}"
    return {"violations_count": 0, "violations": [], "skipped_checks": [note, *guard.not_read_notes],
            "skipped_checks_count": 1 + len(guard.not_read_notes),  # (design K6, C2c)
            "skips": [], "skips_count": 0, "summary": summary,
            "risk_level": "not_checked"}


def test_the_project_reads_its_rules(project, js_project):
    assert project.languages == ("python",) and js_project.languages[0] in ("javascript", "typescript")
    assert guard_notes(project, "src/new.py") == []


def guard_notes(guard, path):
    return new_code_naming_notes(guard, path, BAD_PY)


@pytest.mark.parametrize("path", sorted(LEFT_OUT))
def test_the_tool_says_why_a_left_out_file_is_not_name_checked(project, path):
    assert tool(project, BAD_PY, path) == marked(project, path, LEFT_OUT[path])


@pytest.mark.parametrize("path", sorted(LEFT_OUT))
def test_the_note_is_the_one_check_new_code_gives_for_the_same_path(project, path):
    assert guard_notes(project, path) == [LEFT_OUT[path]]
    # the tool's list is check_new_code's whole: the reason, then the notes of the settings not read (the lead's ruling
    # of 2026-12-08: check_naming carries them too)
    assert tool(project, BAD_PY, path)["skipped_checks"] == [*guard_notes(project, path), *project.not_read_notes]


@pytest.mark.parametrize("path", sorted(LEFT_OUT))
def test_the_api_keeps_its_list_and_naming_skips_gives_the_reason(project, path):
    """then the notes of the settings not read (the lead's ruling of 2026-12-08 on check_naming)"""
    assert project.check_naming(BAD_PY, path) == []
    assert project.naming_skips(BAD_PY, path) == [LEFT_OUT[path], *project.not_read_notes]


def test_a_minified_file_is_not_name_checked_and_says_so(js_project):
    path = "src/a.min.js"
    assert new_code_naming_notes(js_project, path, BAD_JS) == [MINIFIED_FILE_SKIP]
    assert tool(js_project, BAD_JS, path) == marked(js_project, path, MINIFIED_FILE_SKIP)
    assert js_project.check_naming(BAD_JS, path) == [] and js_project.naming_skips(BAD_JS, path) == [MINIFIED_FILE_SKIP]
    assert [v.type for v in js_project.check_naming(BAD_JS, "src/a.js")] == ["naming"]  # the control


def test_a_file_the_scan_listed_is_not_asked_about_skipped_directories(project):
    """The left-out order hands on whether the scan listed the file (AZL-43; ruling RV9: a listed file is never
    under a directory the scan skips, so it is checked), from check_new_code down to the skipped-directory step"""
    core, path = project._checker, "src/node_modules/x.py"
    unlisted = core.check_new_code(path, BAD_PY, {"files": [{"path": "src/app.py"}]})
    assert unlisted.risk_level == "not_checked"
    assert unlisted.skipped_checks == [LEFT_OUT[path], *project.not_read_notes]  # every result ends with them
    listed = core.check_new_code(path, BAD_PY, {"files": [{"path": "src/app.py"}, {"path": path}]})
    assert listed.risk_level != "not_checked" and "naming" in [v.type for v in listed.violations]
    assert LEFT_OUT[path] not in listed.skipped_checks


@pytest.mark.parametrize("path", CHECKED)
def test_a_file_the_project_checks_is_name_checked_as_before(project, path):
    """A plain file, and a file whose exemption names only another check: check_new_code name-checks each, and so does
    check_naming"""
    answer = tool(project, BAD_PY, path)
    # no reason; the notes of the settings not read alone (the lead's ruling of 2026-12-08 on check_naming)
    notes = list(project.not_read_notes)
    assert [v["type"] for v in answer["violations"]] == ["naming"] and answer["skipped_checks"] == notes
    assert [v.type for v in project.check_naming(BAD_PY, path)] == ["naming"]
    assert project.naming_skips(BAD_PY, path) == notes
    assert "naming" in [v.type for v in project.check_new_code(path, BAD_PY).violations]


def test_no_path_answers_as_before_and_a_path_that_cannot_be_used_is_a_language_name(project):
    """Ruling 2 of 2026-11-25: check_naming's path is a language name, never refused: the extension chooses the
    language and the names are checked, in the tool and in the API alike"""
    assert [v["type"] for v in tool(project, BAD_PY)["violations"]] == ["naming"]
    for path in ("../x.py", "src/a\x00b.py"):
        answer = tool(project, BAD_PY, path)
        # the names are checked (a NUL character in the file name is one more naming finding)
        assert {v["type"] for v in answer["violations"]} == {"naming"}, answer
        assert answer["skipped_checks"] == list(project.not_read_notes), answer  # those notes alone (2026-12-08)
        assert {v.type for v in project.check_naming(BAD_PY, path)} == {"naming"}


def test_a_directory_keeps_the_answer_of_a_path_where_a_file_is_meant(project):
    """A directory left out by the rules is still answered as a directory (AZL-27: the note of a file without an
    extension), not as a file the rules leave out"""
    note = "all checks (Headrace has no checks for a file without an extension)"
    for path, shown in (("src/legacy", "src/legacy"), ("outside_scope_dir/", "outside_scope_dir")):
        assert tool(project, BAD_PY, path) == {"violations_count": 0, "violations": [],
                                               "skipped_checks": [note, *project.not_read_notes],
                                               "skipped_checks_count": 1 + len(project.not_read_notes),  # (K6, C2c)
                                               "skips": [], "skips_count": 0,
                                               "summary": f"⏭️ not checked, Headrace has no checks for a file without an "
                                                          f"extension: {shown}", "risk_level": "not_checked"}


CYCLE = {"pyproject.toml": "[project]\nname = 'app'\n", "src/app/__init__.py": "",
         "src/app/a.py": "from app import b\n\n\ndef run():\n    return b.value()\n",
         "src/app/b.py": "def value():\n    return 1\n"}
CLOSES = "from app import a\n\n\ndef value():\n    return a.run()\n"  # b importing a closes a <-> b


@pytest.mark.parametrize("rules,note", [
    ("", None),
    ('exemptions:\n  - pattern: "src/app/b.py"\n    reason: kept as is\n', "file exempt: kept as is"),
    ('scope: ["src/app/a.py", "src/app/__init__.py"]\n', "file outside scope"),
], ids=["checked", "exempt", "outside scope"])
def test_a_file_left_out_of_the_checks_gets_no_cycle_step_either(rules, note, tmp_path):
    """The one order of the left-out files (core_skips._left_out) also governs the cycle step of check_new_code: an
    exempt or out-of-scope file gets the left-out note and no dependency_cycle finding; a checked one gets the finding"""
    files = {**CYCLE, **({".headrace/rules.yaml": rules} if rules else {})}
    guard = Headrace(str(_write(tmp_path / "project", files)))
    result = guard.check_new_code("src/app/b.py", CLOSES)
    types = [v.type for v in result.violations]
    if note is None:
        assert "dependency_cycle" in types
    else:
        assert "dependency_cycle" not in types and result.skipped_checks == [note]
        assert guard.naming_skips(CLOSES, "src/app/b.py") == [note]
