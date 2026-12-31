"""Go project detection: go.work marks a Go project as go.mod does, and the Go markers are looked for right after the
Python and JS/TS markers (the order the GUIDE gives: Python, JS/TS, Go, stopping at the first hit).

- A workspace whose root holds only go.work (the modules below it hold the go.mod files) is a Go project, and every
  .go file in it is scanned and checked;
- a root with both go.mod and the marker of a language the public documents do not describe is a Go project;
- the GUIDE language table and the changelog name go.work as a detection basis.
"""
import re
from pathlib import Path

from headrace import Headrace
from headrace.utils import detect_language

import _changelog

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")

WORKSPACE = {
    "go.work": "go 1.22\n\nuse (\n\t./api\n\t./worker\n)\n",
    "api/go.mod": "module example.com/api\n\ngo 1.22\n",
    "api/server.go": "package api\n\nfunc Serve() {}\n",
    "api/server_test.go": 'package api\n\nimport "testing"\n\nfunc TestServe(t *testing.T) { Serve() }\n',
    "worker/go.mod": "module example.com/worker\n\ngo 1.22\n",
    "worker/run.go": "package worker\n\nfunc Run() {}\n",
    "worker/run_test.go": 'package worker\n\nimport "testing"\n\nfunc TestRun(t *testing.T) { Run() }\n',
}
GO_FILES = [rel for rel in WORKSPACE if rel.endswith(".go")]


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def test_go_work_alone_marks_a_go_project(tmp_path):
    root = _write(tmp_path / "ws", WORKSPACE)
    assert detect_language(root, gitignore=None) == "go"


def test_every_go_file_of_a_go_work_workspace_is_scanned_and_checked(tmp_path):
    root = _write(tmp_path / "ws", WORKSPACE)
    guard = Headrace(str(root))
    assert guard.language == "go"
    assert guard.scan_project()["languages"].get("go") == len(GO_FILES)
    for rel in GO_FILES:
        result = guard.check_file(rel)
        assert result.go_ahead, (rel, result.violations)
        # the Go checks ran: no note says the file was left unchecked
        assert not [note for note in result.skipped_checks if "not checked for" in note or "all checks" in note], (
            rel, result.skipped_checks)


def test_go_mod_wins_over_the_markers_of_languages_not_described(tmp_path):
    (tmp_path / "Cargo.toml").write_text("[package]\nname = \"x\"\n", encoding="utf-8")
    (tmp_path / "go.mod").write_text("module example.com/x\n", encoding="utf-8")
    assert detect_language(tmp_path, gitignore=None) == "go"


def test_go_work_wins_over_the_markers_of_languages_not_described(tmp_path):
    (tmp_path / "Cargo.toml").write_text("[package]\nname = \"x\"\n", encoding="utf-8")
    (tmp_path / "go.work").write_text("go 1.22\n", encoding="utf-8")
    assert detect_language(tmp_path, gitignore=None) == "go"


def test_python_and_js_ts_markers_still_win_over_go(tmp_path):
    (tmp_path / "go.work").write_text("go 1.22\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text("[project]\nname = \"x\"\n", encoding="utf-8")
    assert detect_language(tmp_path, gitignore=None) == "python"
    (tmp_path / "pyproject.toml").unlink()
    (tmp_path / "package.json").write_text("{}\n", encoding="utf-8")
    assert detect_language(tmp_path, gitignore=None) == "javascript"


def _go_row():
    section = re.search(r"^## Supported languages\n(.*?)(?=^## )", README, re.S | re.M).group(1)
    return next(line for line in section.splitlines() if line.startswith("| Go |"))


def test_readme_language_table_names_go_work_as_a_detection_basis():
    cells = [cell.strip() for cell in _go_row().strip().strip("|").split("|")]
    assert cells[2] == "`go.mod` or `go.work`", cells[2]


def test_changelog_names_go_work():
    unreleased = _changelog.since("internal 0.1.1")
    entry = next(line for line in unreleased.splitlines() if line.startswith("- Go support:"))
    assert "`go.mod` or `go.work`" in entry
