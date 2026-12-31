"""Go end to end: the checks for Go work together on one project laid out the usual way (go.mod, cmd/, internal/,
pkg/), through the Python API, the scan, `headrace init`, `headrace report`, and `headrace pre-commit --staged`.

- Every check runs for the .go files of a Go project: with the tree-sitter extra, check_file lists no skipped check;
  without it, only the Go function length check is listed, with the same install hint as for JS/TS.
- `_test.go` files are neither required to have a test file nor used as the source of a duplicate function name,
  and neither are the .go files under `testdata/`; a duplicate between two package files is still reported.
- generate_rules and `headrace init` write the Go naming defaults.
- The scan counts the Go files in `languages` and records the modules of go.mod in `go_modules`.
- The report is generated in all three formats for a Go project.
- The pre-commit hook path checks staged .go files and blocks a layer violation.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from headrace import Headrace, cli, tree_sitter_parser
from headrace.checkers.base import is_code_file

# The note of the checks not made for a file's language, last among its notes (ruling Q10 (a))
NOT_MADE = "methods per class and unused imports: not made for this language"
# The general line of the custom patterns in use (ledger row N-23): the rules hold one custom pattern
ONE_CUSTOM_PATTERN = ("forbidden_patterns.custom: 1 custom pattern passed the test for backtracking; it runs without a "
                      "time limit (see the list of parts known not to be linear in docs/GUIDE.md's Known limitations)")

GO_FUNCTION_LENGTH_NOTE = ("function length for Go "
                           "(install the tree-sitter extra: '/path/to/headrace[tree-sitter]' "
                           "with pip install, pipx install --force or uv tool install)")

RULES = """\
layers:
  - name: cmd
    pattern: "cmd/**"
  - name: internal
    pattern: "internal/**"
    forbidden_dependencies: [cmd]
  - name: pkg
    pattern: "pkg/**"
    forbidden_dependencies: [cmd, internal]
test_presence:
  enabled: true
forbidden_patterns:
  custom:
    - id: no-panic
      regex: '\\bpanic\\('
      languages: [go]
"""

FILES = {
    "go.mod": "module example.com/app\n\ngo 1.22\n",
    "cmd/app/main.go": ('package main\n\nimport "example.com/app/internal/store"\n\n'
                        "func main() {\n\tstore.Open()\n}\n"),
    "internal/store/store.go": ('package store\n\nimport "example.com/app/pkg/util"\n\n'
                                "func Open() error {\n\treturn nil\n}\n\n"
                                "func Parse(s string) string {\n\treturn util.Join(s)\n}\n"),
    "internal/store/store_test.go": ('package store\n\nimport "testing"\n\n'
                                     "func TestOpen(t *testing.T) {\n\t_ = Open()\n}\n\n"
                                     "func Fixture() int {\n\treturn 1\n}\n"),
    "pkg/util/util.go": ("package util\n\n"
                         "func Join(s string) string {\n\treturn s\n}\n\n"
                         "func Fixture() int {\n\treturn 2\n}\n\n"
                         "func Parse(s string) string {\n\treturn s\n}\n"),
    "pkg/util/util_test.go": ('package util\n\nimport "testing"\n\n'
                              "func TestJoin(t *testing.T) {\n\t_ = Join(\"a\")\n}\n"),
    "pkg/util/testdata/sample.go": "package sample\n\nfunc Join(s string) string {\n\treturn s\n}\n",
}

PACKAGE_FILES = ["cmd/app/main.go", "internal/store/store.go", "pkg/util/util.go"]


def _go_grammar() -> bool:
    return tree_sitter_parser.get_tree_sitter_parser().supports_file("x.go")


def _project(root: Path, rules: str = RULES) -> Path:
    for rel, text in FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


@pytest.fixture
def go_project(tmp_path):
    return _project(tmp_path / "app")


# ---------- (a) every check runs for Go ----------

@pytest.mark.parametrize("rel", PACKAGE_FILES)
def test_go_file_lists_no_go_skips(go_project, rel):
    result = Headrace(str(go_project), language="go").check_file(rel)
    assert not [note for note in result.skipped_checks if "not checked for go" in note], result.skipped_checks
    # Without the grammar, the duplicate body check's note follows the function length note (CONFIG section 5)
    expected = [] if _go_grammar() else [GO_FUNCTION_LENGTH_NOTE, GO_FUNCTION_LENGTH_NOTE.replace(
        "function length for ", "duplicate bodies for ", 1)]
    assert result.skipped_checks == expected + [NOT_MADE, ONE_CUSTOM_PATTERN]


def test_go_project_is_detected_and_checked_without_language(go_project):
    guard = Headrace(str(go_project))
    assert guard.language == "go"
    result = guard.check_file("pkg/util/util.go")
    assert not [note for note in result.skipped_checks if "not checked for go" in note], result.skipped_checks


def test_layer_violation_in_go_is_reported(go_project):
    (go_project / "pkg/util/bad.go").write_text(
        'package util\n\nimport "example.com/app/internal/store"\n\nfunc Use() {\n\t_ = store.Open()\n}\n',
        encoding="utf-8")
    result = Headrace(str(go_project), language="go").check_file("pkg/util/bad.go")
    dependency = [v for v in result.violations if v.type == "dependency"]
    assert dependency and dependency[0].severity == "error", result.violations
    assert not result.go_ahead


def test_custom_pattern_applies_to_go(go_project):
    (go_project / "pkg/util/boom.go").write_text("package util\n\nfunc Boom() {\n\tpanic(\"x\")\n}\n",
                                                encoding="utf-8")
    result = Headrace(str(go_project), language="go").check_file("pkg/util/boom.go")
    assert [v for v in result.violations if v.type == "pattern" and "no-panic" in v.message], result.violations


# ---------- (b) and (c) test files and testdata ----------

def _duplicate_messages(result):
    return [v.message for v in result.violations if v.type == "duplication"]


def test_test_go_file_needs_no_test_file(go_project):
    for rel in ("internal/store/store_test.go", "pkg/util/util_test.go"):
        result = Headrace(str(go_project), language="go").check_file(rel)
        assert not [v for v in result.violations if v.type == "test_presence"], (rel, result.violations)


def test_go_file_without_test_file_is_reported(go_project):
    result = Headrace(str(go_project), language="go").check_file("cmd/app/main.go")
    # main.go is a program entry point and needs no test file; a package file without one does
    assert not [v for v in result.violations if v.type == "test_presence"], result.violations
    (go_project / "pkg/util/extra.go").write_text("package util\n\nfunc Extra() {}\n", encoding="utf-8")
    result = Headrace(str(go_project), language="go").check_file("pkg/util/extra.go")
    assert [v for v in result.violations if v.type == "test_presence"], result.violations


def test_test_go_and_testdata_are_not_duplicate_sources(go_project):
    guard = Headrace(str(go_project), language="go")
    messages = " ".join(_duplicate_messages(guard.check_file("pkg/util/util.go")))
    assert "store_test.go" not in messages
    assert "testdata" not in messages
    assert "'Fixture'" not in messages and "'Join'" not in messages, messages
    # A duplicate between two package files is reported, so the check does run
    assert "'Parse'" in messages and "internal/store/store.go" in messages, messages


# ---------- (d) generate_rules and headrace init ----------

GO_NAMING = {"files": "snake_case", "classes": "MixedCaps", "functions": "MixedCaps", "constants": "MixedCaps"}


def test_generate_rules_gives_go_naming_defaults(go_project):
    naming = Headrace(str(go_project), language="go").generate_rules()["naming"]
    assert {key: naming.get(key) for key in GO_NAMING} == GO_NAMING


def test_init_writes_go_naming_defaults(tmp_path, monkeypatch, capsys):
    root = tmp_path / "fresh"
    for rel in ("go.mod", "cmd/app/main.go", "pkg/util/util.go"):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(FILES[rel], encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root)])
    assert cli.main() == 0, capsys.readouterr()
    naming = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))["naming"]
    assert {key: naming.get(key) for key in GO_NAMING} == GO_NAMING


# ---------- (e) scan results ----------

def test_scan_counts_go_files_and_records_modules(go_project):
    guard = Headrace(str(go_project), language="go")
    scan = guard.scan_project()
    assert scan["languages"].get("go") == len([rel for rel in FILES if rel.endswith(".go")]), scan["languages"]
    modules = guard.project_map.get("go_modules")
    assert modules, "the project map records the modules of go.mod"
    assert "example.com/app" in json.dumps(modules)


# ---------- (f) report formats ----------

@pytest.mark.parametrize("fmt", ["markdown", "json", "html"])
def test_report_formats_for_go_project(go_project, fmt, monkeypatch, capsys):
    out = go_project / f"report.{fmt}"
    monkeypatch.chdir(go_project)
    monkeypatch.setattr(sys, "argv", ["headrace", "report", ".", "--format", fmt, "--output", str(out)])
    assert cli.main() == 0, capsys.readouterr()
    text = out.read_text(encoding="utf-8")
    if fmt == "json":
        data = json.loads(text)
        files = {entry["file"] for entry in data["files"]}
        assert set(PACKAGE_FILES) <= files, files
        assert data["summary"]["total_violations"] >= 1
    elif fmt == "markdown":
        assert "- **Language**: go" in text
        assert "pkg/util/util.go" in text
    else:
        assert "<strong>Language</strong>: go" in text
        assert "pkg/util/util.go" in text


# ---------- (g) pre-commit --staged ----------

@pytest.fixture
def git_env(tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True)


def test_go_files_are_code_files():
    assert is_code_file("x.go", "go")
    assert is_code_file("pkg/util/util_test.go", "go")


def test_pre_commit_staged_checks_go_files(tmp_path, git_env, monkeypatch, capsys):
    repo = _project(tmp_path / "repo")
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    monkeypatch.chdir(repo)
    monkeypatch.setattr(sys, "argv", ["headrace", "pre-commit", "--staged"])
    assert cli.main() == 0, capsys.readouterr()
    (repo / "pkg/util/bad.go").write_text(
        'package util\n\nimport "example.com/app/internal/store"\n\nfunc Use() {\n\t_ = store.Open()\n}\n',
        encoding="utf-8")
    _git(repo, "add", "pkg/util/bad.go")
    code = cli.main()
    out = capsys.readouterr()
    assert code == 1, out.out + out.err
    assert "pkg/util/bad.go" in out.out + out.err
