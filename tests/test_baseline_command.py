"""Baseline, design ruling 9 and decisions "Batch 3, A10" point 5: headrace baseline writes .headrace/baseline.json (one
finding per line), leaves an existing one unchanged, replaces it with --force, ratchets it with --update (removes the
fixed findings, lowers measures and severities, never adds), and with --only touches only the entries of the files
under the paths given."""
import json
import sys

import pytest

from _size_limits import FUNCTION, limit, over
from headrace import cli
from headrace.guard import Headrace

# three lines past the range of Python's function limit (design A: asked of the product), a warning that stays one
# when two lines go
MEASURE = over("python", FUNCTION) + 2
LONG = "def long_one():\n" + "\n".join(f"    x{i} = {i}" for i in range(MEASURE - 1)) + "\n"
BAD_NAME = "\n\ndef badName():\n    return 1\n"
BASELINE = ".headrace/baseline.json"


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "p"
    root.mkdir()
    (root / "a.py").write_text(LONG + BAD_NAME, encoding="utf-8")
    (root / "b.py").write_text("def otherName():\n    return 2\n", encoding="utf-8")
    monkeypatch.chdir(root)
    return root


def _entries(root, name=BASELINE):
    return json.loads((root / name).read_text(encoding="utf-8"))["findings"]


def test_baseline_writes_every_finding_one_per_line(project, monkeypatch, capsys):
    code, out, _ = _run(monkeypatch, capsys, "baseline")
    assert code == 0 and out == "created .headrace/baseline.json: 5 findings in 2 files\n"
    text = (project / BASELINE).read_text(encoding="utf-8")
    data = json.loads(text)
    assert data["headrace_baseline"] == 4 and data["created"].endswith("Z")  # format 4 (the identities design)
    assert data["thresholds"]["max_function_lines"] == limit("python", FUNCTION)
    lines = text.splitlines()
    assert len(lines) == 1 + 2 + 1 + 5 + 1 and lines[-1] == "]}"  # the head, the two files lines, their end, the findings
    assert set(data["files"]) == {"a.py", "b.py"}
    assert {"file": "a.py", "type": "size", "subject": "function 'long_one'", "measure": MEASURE,
            "severity": "warning"} in data["findings"]
    result = Headrace(str(project)).check_file("a.py")
    assert result.risk_score == 0 and {v.baseline for v in result.violations} == {"known"}


def test_an_existing_baseline_is_left_unchanged(project, monkeypatch, capsys):
    _run(monkeypatch, capsys, "baseline")
    before = (project / BASELINE).read_bytes()
    (project / "c.py").write_text("def thirdName():\n    return 3\n", encoding="utf-8")
    code, out, _ = _run(monkeypatch, capsys, "baseline")
    assert code == 0 and out == ".headrace/baseline.json already exists, left unchanged (use --update or --force)\n"
    assert (project / BASELINE).read_bytes() == before
    code, out, _ = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 0 and out == "replaced .headrace/baseline.json: 7 findings in 3 files\n"  # ruling 3 on cluster R


def test_update_removes_fixed_lowers_and_never_adds(project, monkeypatch, capsys):
    _run(monkeypatch, capsys, "baseline")
    shorter = LONG.replace("    x1 = 1\n    x2 = 2\n", "")  # two lines fewer: lowered
    (project / "a.py").write_text(shorter + "\n\ndef good_name():\n    return 1\n", encoding="utf-8")  # badName fixed
    (project / "b.py").write_text("def otherName():\n    return 2\n\n\ndef moreName():\n    return 3\n",
                                  encoding="utf-8")  # one new finding
    code, out, _ = _run(monkeypatch, capsys, "baseline", "--update")
    assert code == 0
    assert out == ("updated .headrace/baseline.json: removed 1 fixed, lowered 1; 1 new and 0 worsened findings were "
                   "not added (use --force to include them)\n")
    entries = _entries(project)
    assert {"file": "a.py", "type": "size", "subject": "function 'long_one'", "measure": MEASURE - 2,
            "severity": "warning"} in entries
    assert not any("badName" in e["subject"] or "moreName" in e["subject"] for e in entries)


def test_update_keeps_a_worsened_entry_as_it_was(project, monkeypatch, capsys):
    _run(monkeypatch, capsys, "baseline")
    (project / "a.py").write_text(LONG.replace("    x0 = 0\n", "    x0 = 0\n" + "    y = 1\n" * 8) + BAD_NAME,
                                  encoding="utf-8")
    code, out, _ = _run(monkeypatch, capsys, "baseline", "--update")
    assert "removed 0 fixed, lowered 0; 0 new and 1 worsened findings were not added" in out
    assert {"file": "a.py", "type": "size", "subject": "function 'long_one'", "measure": MEASURE,
            "severity": "warning"} in _entries(project)


def test_only_touches_the_entries_under_the_paths_given(project, monkeypatch, capsys):
    _run(monkeypatch, capsys, "baseline")
    (project / "a.py").rename(project / "c.py")  # a moved file: the command moves its entries (the identities design)
    code, out, _ = _run(monkeypatch, capsys, "baseline", "--force", "--only", "c.py")
    # Follow-up tail T4: a part of an existing baseline is said to be replaced, never "created"
    assert code == 0 and out == ("moved the entries of 1 file: a.py -> c.py (same content)\n"
                                 "updated .headrace/baseline.json: replaced the entries of 1 file under c.py; "
                                 "5 findings in 2 files\n")
    files = sorted({e["file"] for e in _entries(project)})
    assert files == ["b.py", "c.py"]
    (project / "b.py").unlink()
    code, out, _ = _run(monkeypatch, capsys, "baseline", "--update", "--only", "b.py", "--only", "c.py")
    assert out.startswith("updated .headrace/baseline.json, the entries under b.py and c.py: removed 2 fixed, "
                          "lowered 0;")
    assert sorted({e["file"] for e in _entries(project)}) == ["c.py"]


def test_force_only_counts_the_files_whose_entries_it_replaced(project, monkeypatch, capsys):
    """Follow-up tail T4: the files under the paths given whose entries were replaced, those that had entries and
    those that have findings now; the whole file's counts after them"""
    (project / "sub").mkdir()
    (project / "sub" / "d.py").write_text("def fourthName():\n    return 4\n", encoding="utf-8")
    _run(monkeypatch, capsys, "baseline")
    (project / "sub" / "e.py").write_text("def fifthName():\n    return 5\n", encoding="utf-8")
    code, out, _ = _run(monkeypatch, capsys, "baseline", "--force", "--only", "sub")
    assert code == 0 and out == ("updated .headrace/baseline.json: replaced the entries of 2 files under sub; "
                                 "9 findings in 4 files\n")


def test_force_on_a_subdirectory_says_it_replaced_the_part(project, monkeypatch, capsys):
    """Wishlist F13, ruling R2 (i): baseline --force <subdir> without --only replaces the entries under the
    subdirectory of an existing baseline and says so, as --only does (never "created"), with this run's counts.
    Mutant: the condition back to --only alone (killed)"""
    (project / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")  # the root, not sub
    (project / "sub").mkdir()
    (project / "sub" / "d.py").write_text("def fourthName():\n    return 4\n", encoding="utf-8")
    _run(monkeypatch, capsys, "baseline")
    (project / "sub" / "e.py").write_text("def fifthName():\n    return 5\n", encoding="utf-8")
    code, out, _ = _run(monkeypatch, capsys, "baseline", "--force", "sub")
    assert code == 0 and out == ("updated .headrace/baseline.json: replaced the entries of 2 files under sub; "
                                 "9 findings in 4 files\n")
    assert sorted({e["file"] for e in _entries(project)}) == ["a.py", "b.py", "sub/d.py", "sub/e.py"]


def test_force_on_a_subdirectory_without_a_baseline_creates_it(project, monkeypatch, capsys):
    """No baseline yet: created, with the counts of the subdirectory's findings (the run's)"""
    (project / "sub").mkdir()
    (project / "sub" / "d.py").write_text("def fourthName():\n    return 4\n", encoding="utf-8")
    (project / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    code, out, _ = _run(monkeypatch, capsys, "baseline", "--force", "sub")
    assert code == 0 and out == "created .headrace/baseline.json: 2 findings in 1 file\n"
    assert {e["file"] for e in _entries(project)} == {"sub/d.py"}


def test_force_only_without_a_baseline_creates_it(project, monkeypatch, capsys):
    code, out, _ = _run(monkeypatch, capsys, "baseline", "--force", "--only", "a.py")
    assert code == 0 and out == "created .headrace/baseline.json: 3 findings in 1 file\n"


def test_only_needs_force_or_update_and_the_two_exclude_each_other(project, monkeypatch, capsys):
    code, _, err = _run(monkeypatch, capsys, "baseline", "--only", "a.py")
    assert code == 2 and "--only needs --force or --update" in err
    assert _run(monkeypatch, capsys, "baseline", "--force", "--update")[0] == 2
    assert not (project / BASELINE).exists()


def test_update_without_a_usable_baseline_fails(project, monkeypatch, capsys):
    code, _, err = _run(monkeypatch, capsys, "baseline", "--update")
    assert code == 1 and err.endswith("\nerror: no baseline to update: .headrace/baseline.json (headrace baseline creates one)\n")
    (project / ".headrace").mkdir()
    (project / BASELINE).write_text("{", encoding="utf-8")
    code, _, err = _run(monkeypatch, capsys, "baseline", "--update")
    assert code == 1 and err.endswith("error: .headrace/baseline.json cannot be used: not valid JSON; "
                                 "headrace baseline --force takes a new one\n")


def test_a_bad_path_and_a_write_failure(project, monkeypatch, capsys):
    assert _run(monkeypatch, capsys, "baseline", "missing")[0] == 2
    assert _run(monkeypatch, capsys, "baseline", "--force", "--only", "../elsewhere")[0] == 2
    (project / ".headrace" / "baseline.json").mkdir(parents=True)
    code, _, err = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 1 and "\nerror: cannot write .headrace/baseline.json (target is a directory)" in err


def test_the_rules_key_names_the_file_written(project, monkeypatch, capsys):
    (project / ".headrace").mkdir()
    (project / ".headrace" / "rules.yaml").write_text("baseline:\n  file: debt/known.json\n", encoding="utf-8")
    code, out, _ = _run(monkeypatch, capsys, "baseline")
    assert code == 0 and out.startswith("created debt/known.json: ")
    assert Headrace(str(project)).check_file("a.py").risk_score == 0


UNTOUCHED = ("left the entries of 1 file as they were: it was not fully checked in this run (a parse error, a file "
             "or path error, or a skipped check): a.py")


def test_update_leaves_a_file_with_a_parse_error_as_it_was(project, monkeypatch, capsys):
    """Rework B3-1 (L1-1): a syntax error during one --update dropped every entry of the file as fixed; they came
    back as new and blocked once the file was repaired"""
    _run(monkeypatch, capsys, "baseline")
    before = _entries(project)
    original = (project / "a.py").read_text(encoding="utf-8")
    (project / "a.py").write_text(original + "\ndef oops(:\n", encoding="utf-8")
    code, out, _ = _run(monkeypatch, capsys, "baseline", "--update")
    assert code == 0 and out.startswith("updated .headrace/baseline.json: removed 0 fixed, lowered 0;")
    assert UNTOUCHED in out
    assert _entries(project) == before
    (project / "a.py").write_text(original, encoding="utf-8")
    result = Headrace(str(project)).check_file("a.py")
    assert result.go_ahead and result.risk_score == 0


def test_update_leaves_a_file_with_a_skipped_check_as_it_was(project, monkeypatch, capsys):
    _run(monkeypatch, capsys, "baseline")
    before = _entries(project)
    from headrace.core import CoreChecker
    original = CoreChecker.make_result

    def partly(self, file_path, violations, *args, **kwargs):
        result = original(self, file_path, violations, *args, **kwargs)
        if file_path == "a.py":
            result.violations = [v for v in result.violations if v.type != "size"]
            from headrace.skip_notes import FUNCTION_LENGTH_LABELS, FUNCTION_LENGTH_SKIPS, function_length_skip
            label = FUNCTION_LENGTH_LABELS["go"]  # a note of the "could not measure" producer (rework B3-9)
            result.skipped_checks.append(function_length_skip(label, next(iter(FUNCTION_LENGTH_SKIPS[label]))))
        return result
    monkeypatch.setattr(CoreChecker, "make_result", partly)
    code, out, _ = _run(monkeypatch, capsys, "baseline", "--update", "--only", "a.py")
    assert out.startswith("updated .headrace/baseline.json, the entries under a.py: removed 0 fixed") and UNTOUCHED in out
    assert _entries(project) == before
    code, out, _ = _run(monkeypatch, capsys, "baseline", "--force", "--only", "a.py")
    assert UNTOUCHED in out and _entries(project) == before
