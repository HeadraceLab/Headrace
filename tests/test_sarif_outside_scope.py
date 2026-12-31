"""The SARIF log lists no entry for a file outside the scope (the designer's note on reading 2 of 2026-11-30): a code
host needs findings, and an entry per file left out made 3.0 MB for a project that scopes to three files. The count
stays in the run's invocation properties (`files_not_checked`, with `outside the scope` among its kinds), beside the
other fields of the answer; `check --format json` keeps the entries, and `check_project` at `detail: summary` lists
none of them and gives the count."""
import json

from conformance.entry_calls import tool
from test_scope_empty import run

CLEAN = "def clean():\n    return 1\n"
RULES = ('scope: ["src/**"]\ntest_presence:\n  enabled: false\n'
         "exemptions:\n  - pattern: src/gen/**\n    reason: generated\n")
OUTSIDE = ("other/a.py", "other/b.py", "tools/c.py")


def _project(root):
    files = {"pyproject.toml": "", ".headrace/rules.yaml": RULES, "src/m.py": CLEAN, "src/gen/g.py": CLEAN,
             **dict.fromkeys(OUTSIDE, CLEAN)}
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _named(log):
    """every path the log names: the notifications' locations and the entries of the properties' files"""
    invocation = log["runs"][0]["invocations"][0]
    located = [location["physicalLocation"]["artifactLocation"]["uri"]
               for note in invocation["toolExecutionNotifications"] for location in note.get("locations", ())]
    return located, [entry["file"] for entry in invocation["properties"].get("files", ())]


def test_the_sarif_log_lists_no_file_outside_the_scope_and_keeps_the_count(tmp_path):
    root = _project(tmp_path / "p")
    code, out, _ = run(root, "check", ".", "--format", "sarif")
    log = json.loads(out)
    located, entries = _named(log)
    assert not set(OUTSIDE) & (set(located) | set(entries)), (located, entries)
    assert "src/gen/g.py" in located and sorted(entries) == ["src/gen/g.py", "src/m.py"], (located, entries)
    properties = log["runs"][0]["invocations"][0]["properties"]
    assert properties["files_not_checked"] == {"total": 4, "by_kind": {"exempt": 1, "outside the scope": 3}}
    assert code == 0 and properties["go_ahead"] is True


def test_check_json_keeps_the_entries(tmp_path):
    root = _project(tmp_path / "p")
    answer = json.loads(run(root, "check", ".", "--format", "json")[1])
    assert set(OUTSIDE) <= {entry["file"] for entry in answer["files"]}
    assert answer["files_not_checked"]["by_kind"]["outside the scope"] == 3


def test_check_project_s_summary_lists_none_and_gives_the_count(tmp_path):
    root = _project(tmp_path / "p")
    summary = tool(root, "check_project", {"path": ".", "detail": "summary"})
    assert not set(OUTSIDE) & {entry["file"] for entry in summary.get("files", ())}, summary
    assert summary["files_not_checked"]["by_kind"]["outside the scope"] == 3, summary
    full = tool(root, "check_project", {"path": ".", "detail": "full"})
    assert set(OUTSIDE) <= {entry["file"] for entry in full["files"]}


def test_a_project_without_scope_keeps_its_log(tmp_path):
    """an exempt file keeps its notification and its entry (nothing else of the log changes: the comparison with main)"""
    root = _project(tmp_path / "p")
    (root / ".headrace" / "rules.yaml").write_text(RULES.replace('scope: ["src/**"]\n', ""), encoding="utf-8")
    located, entries = _named(json.loads(run(root, "check", ".", "--format", "sarif")[1]))
    assert located == ["src/gen/g.py"] and "src/gen/g.py" in entries and set(OUTSIDE) <= set(entries)


def test_the_readme_and_the_changelog_say_it():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    readme = " ".join((root / "docs/GUIDE.md").read_text(encoding="utf-8").split())
    assert "A file outside `scope` has neither a notification nor an entry of `files` there" in readme
    changelog = " ".join((root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8").split())
    assert "nearly a kilobyte of SARIF" not in changelog
    assert "it names no file outside the scope, in neither a notification nor an entry of its invocation's `files`, " \
        "and counts them in `files_not_checked` of the invocation's properties under `outside the scope`" in changelog
