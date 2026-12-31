"""A baseline written before the rename of test_coverage (the designer's answer 32): it holds the old kind name, and
its test-file findings stay known (not new, not fixed) at the first run and after; headrace baseline writes the new
name; a file that holds both names for one file reads as one entry."""
import json
import sys

from headrace import cli
from headrace.baseline import TEST_FILE_SUBJECT

BASELINE = ".headrace/baseline.json"
THRESHOLDS = {"max_file_lines": 500, "max_function_lines": 50, "max_class_methods": 20, "warn_file_lines": None,
              "warn_function_lines": None}


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def _project(root, types):
    """src/a.py and src/b.py with only a test-file finding each, at error, and a baseline of format 4 whose entries
    hold the given kind names (one entry per name per file)"""
    (root / "src").mkdir(parents=True)
    for name in ("a", "b"):
        (root / "src" / f"{name}.py").write_text(f"def run_{name}():\n    return 1\n", encoding="utf-8")
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text("test_presence:\n  severity: error\n", encoding="utf-8")
    entries = [{"file": f"src/{name}.py", "type": kind, "subject": TEST_FILE_SUBJECT, "severity": "error"}
               for name in ("a", "b") for kind in types]
    (root / BASELINE).write_text(json.dumps(
        {"headrace_baseline": 4, "created": "2026-11-28T10:00:00Z", "tree_sitter": True, "thresholds": THRESHOLDS,
         "files": {}, "findings": entries}), encoding="utf-8")


def _counts(monkeypatch, capsys, *target):
    code, out = _run(monkeypatch, capsys, "check", *(target or (".",)), "--format", "json")
    data = json.loads(out)
    return code, {key: data["baseline"][key] for key in ("known", "new", "fixed")}


def _types(root):
    return [entry["type"] for entry in json.loads((root / BASELINE).read_text(encoding="utf-8"))["findings"]]


def test_a_baseline_with_the_old_name_knows_the_findings(tmp_path, monkeypatch, capsys):
    _project(tmp_path, ["test_coverage"])
    monkeypatch.chdir(tmp_path)
    assert _counts(monkeypatch, capsys) == (0, {"known": 2, "new": 0, "fixed": 0})
    code, out = _run(monkeypatch, capsys, "check", "src/a.py", "--format", "json")
    assert code == 0 and json.loads(out)["baseline"]["known"] == 1


def test_they_stay_known_after_an_update_which_writes_the_new_name(tmp_path, monkeypatch, capsys):
    _project(tmp_path, ["test_coverage"])
    monkeypatch.chdir(tmp_path)
    code, out = _run(monkeypatch, capsys, "baseline", "--update")
    assert code == 0 and out.startswith("updated .headrace/baseline.json: removed 0 fixed, lowered 0; 0 new")
    assert _types(tmp_path) == ["test_presence", "test_presence"]
    assert _counts(monkeypatch, capsys) == (0, {"known": 2, "new": 0, "fixed": 0})


def test_a_new_baseline_holds_the_new_name(tmp_path, monkeypatch, capsys):
    _project(tmp_path, ["test_coverage"])
    monkeypatch.chdir(tmp_path)
    assert _run(monkeypatch, capsys, "baseline", "--force")[0] == 0
    assert _types(tmp_path) == ["test_presence", "test_presence"]


def test_a_file_with_both_names_reads_as_one_entry_per_file(tmp_path, monkeypatch, capsys):
    _project(tmp_path, ["test_coverage", "test_presence"])
    monkeypatch.chdir(tmp_path)
    assert _counts(monkeypatch, capsys) == (0, {"known": 2, "new": 0, "fixed": 0})
    code, out = _run(monkeypatch, capsys, "baseline", "--update")
    assert code == 0 and out.startswith("updated .headrace/baseline.json: removed 0 fixed, lowered 0; 0 new")
    assert _types(tmp_path) == ["test_presence", "test_presence"]
