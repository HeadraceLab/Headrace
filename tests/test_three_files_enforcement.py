"""An enforcement file that exists and cannot be loaded is treated as the rules file that cannot be loaded (the designer's
answer Q3 C of 2026-11-30, stream three-files, milestone 1): no permission, a symbolic link that leads nowhere, to
itself or in a loop, not valid JSON, not an object, over 1 MB, a directory or a pipe in its place, not UTF-8. Every
check result carries one error-level finding of the kind rules_file that names `.headrace/enforcement.json` and the
reason; no file passes. A link that leads nowhere no longer falls silently to the rules file's enforcement section. A
bad value inside a readable file keeps its per-key behaviour."""
import errno
import json
import os
import subprocess
import sys

import pytest

from conformance.entry_calls import cli, inside, quiet, tool
from headrace import Headrace
from headrace.enforcement import EnforcementLayer

# The rules file's enforcement section is stricter than the defaults (threshold 10): lib.py's naming warning (10
# points) does not pass under it, and passes under the defaults (60)
RULES = ("size:\n  max_file_lines: 400\nenforcement:\n  rules:\n    - name: strict\n      check_type: pre-write\n"
         "      threshold: 10\n      blocking: true\n")
STRICT = {"enforcement": {"rules": [{"name": "strict", "check_type": "pre-write", "threshold": 10, "blocking": True}]}}
CODE = "def other():\n    return 2\n"
CAUSES = ("permission", "dangling", "self_link", "loop2", "invalid_json", "not_object", "too_large", "directory",
          "pipe", "not_utf8")
REASONS = {"permission": os.strerror(errno.EACCES), "dangling": os.strerror(errno.ENOENT),
           "self_link": os.strerror(errno.ELOOP), "loop2": os.strerror(errno.ELOOP),
           "invalid_json": "Expecting property name enclosed in double quotes", "not_object": "top level should be a mapping",
           "too_large": "file exceeds 1048576 bytes", "directory": "not a regular file", "pipe": "not a regular file",
           "not_utf8": "'utf-8' codec can't decode byte 0xff"}
WORDS = "the enforcement file .headrace/enforcement.json cannot be loaded ("

pytestmark = pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0,
                                reason="symbolic links and a mode that keeps the owner out (POSIX, not root)")


def make_enforcement(path, cause):
    """The enforcement file at path in the state cause"""
    if cause == "permission":
        path.write_text(json.dumps(STRICT), encoding="utf-8")
        path.chmod(0)
    elif cause == "dangling":
        os.symlink("missing.json", path)
    elif cause == "self_link":
        os.symlink(path.name, path)
    elif cause == "loop2":
        os.symlink("other.json", path)
        os.symlink(path.name, path.parent / "other.json")
    elif cause == "invalid_json":
        path.write_text('{"enforcement": {', encoding="utf-8")
    elif cause == "not_object":
        path.write_text("[1, 2]", encoding="utf-8")
    elif cause == "too_large":
        path.write_text(json.dumps({"pad": "x" * (1024 * 1024 + 10)}), encoding="utf-8")
    elif cause == "directory":
        path.mkdir()
    elif cause == "pipe":
        os.mkfifo(path)
    elif cause == "not_utf8":
        path.write_bytes(b'{"a": "\xff"}')
    else:
        path.write_text(cause, encoding="utf-8")  # the text itself


@pytest.fixture
def project(tmp_path):
    made = []

    def make(cause, name="p"):
        root = tmp_path / name
        (root / ".headrace").mkdir(parents=True)
        (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
        (root / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
        (root / "lib.py").write_text("def BadName():\n    return 2\n", encoding="utf-8")
        make_enforcement(root / ".headrace" / "enforcement.json", cause)
        made.append(root / ".headrace" / "enforcement.json")
        return root
    yield make
    for path in made:  # the mode restored, so that the temporary directory can be removed
        if not path.is_symlink() and path.is_file():
            path.chmod(0o600)


def _found(violations):
    return [v for v in violations if v["type"] == "rules_file"]


@pytest.mark.parametrize("cause", CAUSES)
def test_check_file_fails_with_one_error_that_names_the_enforcement_file_and_the_reason(project, cause):
    code, out = cli(project(cause), "check", "app.py", "--format", "json")
    answer = json.loads(out)
    found = _found(answer["violations"])
    assert (code, answer["go_ahead"], answer["risk_score"]) == (1, False, 100), answer
    assert len(found) == 1 and found[0]["severity"] == "error" and found[0]["file"] == "app.py", answer["violations"]
    assert found[0]["message"].startswith(WORDS + REASONS[cause]), found[0]["message"]
    assert "person" in found[0]["message"] and "rule_id" not in found[0] and "rule_source" not in found[0], found[0]


@pytest.mark.parametrize("cause", ("dangling", "self_link", "loop2"))
def test_a_link_that_leads_nowhere_no_longer_falls_to_the_section_silently(project, cause):
    code, out = cli(project(cause), "rules", "check")
    assert code == 1 and "enforcement layer configuration cannot be read" in out and "enforcement.json" in out, out


@pytest.mark.parametrize("cause", ("permission", "invalid_json", "not_object"))
def test_rules_check_reports_as_before(project, cause):
    code, out = cli(project(cause), "rules", "check")
    errors = [line for line in out.splitlines() if line.startswith("error: enforcement layer configuration")]
    assert code == 1 and len(errors) == 1, out


def test_check_dir_does_not_pass_and_every_file_result_carries_it(project):
    code, out = cli(project("not_object"), "check", ".", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"], answer["risk_score"]) == (1, False, 100), answer["summary"]
    assert sorted(v["file"] for v in _found(answer["violations"])) == ["app.py", "lib.py"]


def test_check_text_exits_1(project):
    code, out = cli(project("permission"), "check", "app.py")
    assert code == 1 and "Verdict: ❌" in out and WORDS in out, out


def test_pre_commit_refuses(project):
    root = project("not_object")
    for argv in (["init", "-q"], ["add", "app.py"]):
        subprocess.run(["git", "-C", str(root), *argv], check=True, capture_output=True)
    code, out = cli(root, "pre-commit", "--staged")
    assert code == 1 and WORDS in out, out


@pytest.mark.parametrize("name, arguments", [
    ("pre_flight_check", {"file_path": "new.py", "code": CODE}),
    ("check_new_code", {"file_path": "new.py", "code": CODE}),
    ("check_file", {"file_path": "app.py"}),
])
def test_the_verdict_tools_carry_it(project, name, arguments):
    answer = tool(project("invalid_json"), name, arguments)
    assert (answer["go_ahead"], answer["risk_score"], len(_found(answer["violations"]))) == (False, 100, 1), answer


def test_enforcement_check_and_safe_write_block(project):
    root = project("dangling")
    checked = tool(root, "enforcement_check", {"file_path": "new.py", "content": CODE})
    written = tool(root, "safe_write", {"file_path": "new.py", "content": CODE})
    assert (checked["passed"], checked["action_taken"]) == (False, "blocked"), checked
    assert written["success"] is False and not (root / "new.py").exists(), written


def test_check_project_does_not_pass(project):
    answer = tool(project("too_large"), "check_project", {"path": "."})
    assert (answer["go_ahead"], answer["risk_score"]) == (False, 100), answer


def test_the_api_carries_it(project):
    root = project("self_link")
    with inside(root):
        result = quiet(quiet(Headrace, str(root)).check_file, "app.py")
        outcome = quiet(EnforcementLayer(str(root)).check_before_write, "new.py", CODE)
    assert (result.go_ahead, [v.type for v in result.violations].count("rules_file")) == (False, 1)
    assert (outcome.passed, outcome.action_taken) == (False, "blocked")


@pytest.mark.parametrize("text", [
    json.dumps({"enforcement": {"enabled": "maybe", **STRICT["enforcement"]}}),
])
def test_a_bad_value_inside_a_readable_file_keeps_its_behaviour(project, text):
    """A blocking switch keeps its strict value: the file loads"""
    code, out = cli(project(text), "check", "app.py", "--format", "json")
    assert not _found(json.loads(out)["violations"]), out


@pytest.mark.parametrize("text", [
    json.dumps({"enforcement": {"rules": [{"name": "odd", "check_type": "pre-write", "threshold": "x"}]}}),
    json.dumps({"enforcement": ["not", "a", "mapping"]}),
])
def test_a_bad_value_that_would_loosen_the_gate_makes_the_file_one_that_cannot_be_loaded(project, text):
    """A wrong threshold or a section of the wrong shape could loosen the gate: a refusal (design K1, line A1)"""
    code, out = cli(project(text), "check", "app.py", "--format", "json")
    found = _found(json.loads(out)["violations"])
    assert code == 1 and len(found) == 1 and "; a right value is " in found[0]["message"], out


def test_a_readable_file_s_strict_threshold_applies(project):
    code, out = cli(project(json.dumps(STRICT)), "check", "lib.py", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"], _found(answer["violations"])) == (1, False, []), answer


def test_baseline_refuses_and_writes_nothing(project):
    root = project("not_object")
    code, out = cli(root, "baseline")
    assert code == 1 and not (root / ".headrace" / "baseline.json").exists(), out


@pytest.mark.parametrize("name, arguments", [("check_naming", {"code": CODE, "file_path": "new.py"}),
                                             ("scan_project", {})])
def test_the_data_tools_carry_its_words_in_notes(project, name, arguments):
    answer = tool(project("invalid_json"), name, arguments)
    assert [note for note in answer.get("notes", []) if note.startswith(WORDS)], answer


def test_a_directory_with_no_file_result_fails_by_a_result_of_its_own(project):
    root = project("pipe")
    for name in ("app.py", "lib.py"):
        (root / name).unlink()
    code, out = cli(root, "check", ".", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"]) == (1, False), answer
    assert [v["file"] for v in _found(answer["violations"])] == [".headrace/enforcement.json"], answer["violations"]
