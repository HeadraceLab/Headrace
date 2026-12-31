"""A family's rules file that exists and cannot be loaded gives the finding rules_file to the files of that family only
(the designer's answer Q1 B of 2026-11-30, stream three-files, milestone 2): a Go file does not pass while
rules.go.yaml cannot be loaded; files of other families are judged as usual. A languages entry that stands in still
supplies the values, and the finding still blocks; a file named for an unknown or reserved family is not read and
gets no finding; a file for a family the project does not read has no file to block."""
import errno
import json
import os
import subprocess
import sys

import pytest

from conformance.entry_calls import cli, inside, quiet, tool
from headrace import Headrace

RULES = "language: [python, go]\nsize:\n  max_file_lines: 400\n"
GO_RULES = "size:\n  max_function_lines: 5\n"
GO_MAIN = "package main\n\nfunc main() {\n\tx := 1\n\tx++\n\tx++\n\tx++\n\tx++\n\tx++\n\tprintln(x)\n}\n"
CAUSES = ("permission", "dangling", "self_link", "loop2", "invalid_yaml", "not_mapping", "too_large", "directory",
          "not_utf8")
REASONS = {"permission": os.strerror(errno.EACCES), "dangling": os.strerror(errno.ENOENT),
           "self_link": os.strerror(errno.ELOOP), "loop2": os.strerror(errno.ELOOP),
           "invalid_yaml": "while parsing a flow node", "not_mapping": "top level should be a mapping",
           "too_large": "file exceeds 1048576 bytes", "directory": "not a regular file",
           "not_utf8": "'utf-8' codec can't decode byte 0xff"}
WORDS = "the rules file .headrace/rules.go.yaml cannot be loaded ("
FAMILY_WORDS = "no file of the family go passes until a person repairs it"
CODE = "def other():\n    return 2\n"
GO_CODE = "package main\n\nfunc other() int {\n\treturn 2\n}\n"

pytestmark = pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0,
                                reason="symbolic links and a mode that keeps the owner out (POSIX, not root)")


def make_family_file(path, cause):
    if cause == "permission":
        path.write_text(GO_RULES, encoding="utf-8")
        path.chmod(0)
    elif cause == "dangling":
        os.symlink("missing.yaml", path)
    elif cause == "self_link":
        os.symlink(path.name, path)
    elif cause == "loop2":
        os.symlink("other.yaml", path)
        os.symlink(path.name, path.parent / "other.yaml")
    elif cause == "invalid_yaml":
        path.write_text("size: [\n", encoding="utf-8")
    elif cause == "not_mapping":
        path.write_text("- a\n- b\n", encoding="utf-8")
    elif cause == "too_large":
        path.write_text("# " + "x" * (1024 * 1024 + 10) + "\n" + GO_RULES, encoding="utf-8")
    elif cause == "directory":
        path.mkdir()
    elif cause == "not_utf8":
        path.write_bytes(b"size:\n  max_function_lines: 5 \xff\n")
    else:
        path.write_text(cause, encoding="utf-8")


@pytest.fixture
def project(tmp_path):
    made = []

    def make(cause="not_mapping", name="rules.go.yaml", rules=RULES, where=".headrace"):
        root = tmp_path / f"p{len(made)}"
        (root / ".headrace").mkdir(parents=True)
        (root / where).mkdir(parents=True, exist_ok=True)
        if rules is not None:
            (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
        (root / "go.mod").write_text("module example.com/demo\n\ngo 1.21\n", encoding="utf-8")
        (root / "main.go").write_text(GO_MAIN, encoding="utf-8")
        (root / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
        (root / "lib.py").write_text("def BadName():\n    return 2\n", encoding="utf-8")
        make_family_file(root / where / name, cause)
        made.append(root / where / name)
        return root
    yield make
    for path in made:
        if not path.is_symlink() and path.is_file():
            path.chmod(0o600)


def _found(violations):
    return [v for v in violations if v["type"] == "rules_file"]


def _check(root, path, *more):
    code, out = cli(root, "check", path, "--format", "json", *more)
    return code, json.loads(out)


@pytest.mark.parametrize("cause", CAUSES)
def test_a_file_of_the_family_fails_with_one_error_that_names_the_family_file(project, cause):
    code, answer = _check(project(cause), "main.go")
    found = _found(answer["violations"])
    assert (code, answer["go_ahead"], answer["risk_score"]) == (1, False, 100), answer
    assert len(found) == 1 and found[0]["severity"] == "error", answer["violations"]
    assert found[0]["message"].startswith(WORDS + REASONS[cause]) and FAMILY_WORDS in found[0]["message"], found[0]
    assert "rule_id" not in found[0] and "rule_source" not in found[0], found[0]


@pytest.mark.parametrize("cause", ("permission", "not_mapping"))
def test_a_file_of_another_family_is_judged_as_usual(project, cause):
    code, answer = _check(project(cause), "app.py")
    assert (code, answer["go_ahead"], _found(answer["violations"])) == (0, True, []), answer


def test_a_directory_gives_it_to_the_family_s_files_only(project):
    code, answer = _check(project(), ".")
    assert (code, answer["go_ahead"]) == (1, False), answer["summary"]
    assert [v["file"] for v in _found(answer["violations"])] == ["main.go"], answer["violations"]
    assert {entry["file"]: entry["go_ahead"] for entry in answer["files"]} == {"app.py": True, "lib.py": True,
                                                                                "main.go": False}, answer["files"]


def test_a_languages_entry_that_stands_in_supplies_the_values_and_the_finding_still_blocks(project):
    rules = RULES + "languages:\n  go:\n    size:\n      max_file_lines: 5\n"  # measured in every environment
    code, answer = _check(project(rules=rules), "main.go")
    assert (code, answer["go_ahead"]) == (1, False), answer
    assert sorted(v["type"] for v in answer["violations"]) == ["rules_file", "size"], answer["violations"]


@pytest.mark.parametrize("name", ("rules.old.yaml", "rules.java.yaml"))
def test_a_file_named_for_an_unknown_or_reserved_family_is_not_read(project, name):
    root = project(name=name)
    for path in ("main.go", "app.py", "."):
        code, answer = _check(root, path)
        assert not _found(answer["violations"]), (path, answer["violations"])


def test_a_file_for_a_family_the_project_does_not_read_blocks_nothing(project):
    code, answer = _check(project(name="rules.rust.yaml"), ".")
    assert (code, _found(answer["violations"])) == (0, []), answer


def test_without_a_shared_rules_file_the_family_file_still_blocks(project):
    code, answer = _check(project(rules=None), "main.go")
    assert (code, len(_found(answer["violations"]))) == (1, 1), answer


def test_a_family_file_beside_a_named_rules_file_is_named(project):
    root = project(where="cfg")
    (root / "cfg" / "custom.yaml").write_text(RULES, encoding="utf-8")
    code, answer = _check(root, "main.go", "--config", "cfg/custom.yaml")
    found = _found(answer["violations"])
    assert code == 1 and len(found) == 1, answer
    assert found[0]["message"].startswith("the rules file cfg/rules.go.yaml cannot be loaded ("), found[0]


def test_a_family_file_no_check_reads_still_carries_it(project):
    rules = RULES + "enforcement:\n  ignore_patterns: [\"gen/**\"]\n"
    root = project(rules=rules)
    (root / "gen").mkdir()
    (root / "gen" / "x.go").write_text(GO_CODE, encoding="utf-8")
    code, answer = _check(root, "gen/x.go")
    assert (code, answer["go_ahead"], len(_found(answer["violations"]))) == (1, False, 1), answer


def test_the_verdict_tools_block_the_family_only(project):
    root = project("dangling")
    go = tool(root, "pre_flight_check", {"file_path": "new.go", "code": GO_CODE})
    py = tool(root, "pre_flight_check", {"file_path": "new.py", "code": CODE})
    assert (go["go_ahead"], len(_found(go["violations"]))) == (False, 1), go
    assert (py["go_ahead"], _found(py["violations"])) == (True, []), py


def test_safe_write_blocks_a_file_of_the_family_and_writes_another(project):
    root = project()
    go = tool(root, "safe_write", {"file_path": "new.go", "content": GO_CODE})
    py = tool(root, "safe_write", {"file_path": "new.py", "content": CODE})
    assert go["success"] is False and not (root / "new.go").exists(), go
    assert py["success"] is True and (root / "new.py").exists(), py


def test_check_project_counts_the_family_s_files(project):
    answer = tool(project(), "check_project", {"path": "."})
    assert answer["go_ahead"] is False, answer
    assert [entry["file"] for entry in answer["files"] if not entry["go_ahead"]] == ["main.go"], answer["files"]


def test_the_api_carries_it(project):
    root = project("invalid_yaml")
    with inside(root):
        guard = quiet(Headrace, str(root))
        go, py = quiet(guard.check_file, "main.go"), quiet(guard.check_file, "app.py")
    assert (go.go_ahead, [v.type for v in go.violations].count("rules_file")) == (False, 1)
    assert "rules_file" not in [v.type for v in py.violations]


def _staged(root, *names):
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "add", *names], check=True, capture_output=True)


def test_pre_commit_refuses_a_file_of_the_family(project):
    root = project()
    _staged(root, "main.go")
    code, out = cli(root, "pre-commit", "--staged")
    assert code == 1 and WORDS in out, out


def test_pre_commit_lets_another_family_s_file_through(project):
    root = project()
    _staged(root, "app.py")
    code, out = cli(root, "pre-commit", "--staged")
    assert code == 0 and WORDS not in out, out


def test_baseline_refuses(project):
    root = project("self_link")
    code, out = cli(root, "baseline")
    assert code == 1 and not (root / ".headrace" / "baseline.json").exists(), out


def test_the_data_tools_carry_its_words(project):
    answer = tool(project(), "check_naming", {"code": CODE, "file_path": "new.py"})
    assert [note for note in answer.get("notes", []) if note.startswith(WORDS)], answer


def test_a_file_of_a_family_the_project_does_not_read_is_not_held_back(project):
    """A lone Rust file in a project of Python and Go beside a broken rules.rust.yaml: the family is not read, so its
    file holds nothing back (the designer's answer Q1, third edge; the mutation of stream three-files that dropped the
    families' filter survived without it)"""
    root = project(name="rules.rust.yaml")
    (root / "lib.rs").write_text("fn main() {}\n", encoding="utf-8")
    code, answer = _check(root, "lib.rs")
    assert _found(answer["violations"]) == [], answer
