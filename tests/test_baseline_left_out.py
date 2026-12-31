"""Entries of files this run does not check for a reason of configuration (wishlist F13, ruling R2 iv; the lead's
rulings on the wave 1 review, M3): the entries of files out of the scope or ignored by .gitignore are KEPT by
--update and by --force, as on main, and counted on a line of their own; the entries of exempt files (exemptions,
and enforcement.ignore_patterns, which main handles the same way) go, as on main, on a line that says so and no
longer as "fixed". check goes on ignoring such entries; a configuration that flips back finds the entries again.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import json
import sys

import pytest

from headrace import cli

BAD = "def badName():\n    return 2\n"
BASELINE = ".headrace/baseline.json"
EXEMPT = "removed {n} exempt from checks (exemptions or enforcement.ignore_patterns): {files}\n"
KEPT = "kept {n} as they were: not checked by this run ({reason}): {files}\n"
RULES = ('scope:\n  - "src/**"\n  - "gen/**"\nexemptions:\n  - pattern: "gen/**"\n    reason: generated\n')


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out


@pytest.fixture
def project(tmp_path, monkeypatch, capsys):
    """src/a.py, gen/g.py and legacy/l.py with three findings each in the baseline (src/b.py two); then rules that
    exempt gen/ and leave legacy/ out of the scope"""
    root = tmp_path / "p"
    for rel in ("src/a.py", "gen/g.py", "legacy/l.py", "src/b.py"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(BAD if rel != "src/b.py" else "x = 1\n", encoding="utf-8")
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    monkeypatch.chdir(root)
    assert _run(monkeypatch, capsys, "baseline")[1] == "created .headrace/baseline.json: 11 findings in 4 files\n"
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    return root


def _files(root):
    return sorted({e["file"] for e in json.loads((root / BASELINE).read_text(encoding="utf-8"))["findings"]})


def _check_counts(monkeypatch, capsys):
    data = json.loads(_run(monkeypatch, capsys, "check", ".", "--format", "json")[1])
    return {key: data["baseline"][key] for key in ("known", "fixed")}


def test_update_counts_exempt_and_out_of_scope_files_apart(project, monkeypatch, capsys):
    """gen/g.py (exempt) goes, not as fixed; legacy/l.py (out of scope) stays, not as "not fully checked". Mutant:
    out-of-scope files dropped as in follow-up A (killed). The one fixed entry is the duplicate name of src/a.py,
    whose only partner in the scan, gen/g.py, is exempt and so no partner any more (W19, ruling D5)"""
    code, out = _run(monkeypatch, capsys, "baseline", "--update")
    assert code == 0 and out == (
        "updated .headrace/baseline.json: removed 1 fixed, lowered 0; 0 new and 0 worsened findings were not added "
        "(use --force to include them)\n"
        + EXEMPT.format(n="3 entries of 1 file", files="gen/g.py")
        + KEPT.format(n="3 entries of 1 file", reason="outside the scope", files="legacy/l.py"))
    assert _files(project) == ["legacy/l.py", "src/a.py", "src/b.py"]


def test_update_only_counts_the_files_under_its_paths(project, monkeypatch, capsys):
    code, out = _run(monkeypatch, capsys, "baseline", "--update", "--only", "legacy")
    assert out.endswith(KEPT.format(n="3 entries of 1 file", reason="outside the scope", files="legacy/l.py"))
    assert "gen/g.py" not in out and _files(project) == ["gen/g.py", "legacy/l.py", "src/a.py", "src/b.py"]


def test_a_deleted_left_out_file_is_fixed_as_before(project, monkeypatch, capsys):
    (project / "legacy" / "l.py").unlink()
    code, out = _run(monkeypatch, capsys, "baseline", "--update", "--only", "legacy")
    assert out == ("updated .headrace/baseline.json, the entries under legacy: removed 3 fixed, lowered 0; 0 new and 0 "
                   "worsened findings were not added (use --force to include them)\n")


def test_check_goes_on_ignoring_the_entries_of_left_out_files(project, monkeypatch, capsys):
    """Before and after the update: the known findings of src/ only (four), and no entry of a left-out file fixed;
    the duplicate name of src/a.py is fixed before the update, since its only partner, gen/g.py, is exempt (W19,
    ruling D5), and the update removes it"""
    assert _check_counts(monkeypatch, capsys) == {"known": 4, "fixed": 1}
    _run(monkeypatch, capsys, "baseline", "--update")
    assert _check_counts(monkeypatch, capsys) == {"known": 4, "fixed": 0}


# Each reason of configuration in both writing modes: (file written, its text, kept or removed, the reason shown)
REASONS = {
    "exempt": (".headrace/rules.yaml", 'exemptions:\n  - pattern: "legacy/**"\n    reason: old\n', False, ""),
    "ignore_patterns": (".headrace/enforcement.json", '{"enforcement": {"ignore_patterns": ["legacy/**"]}}\n', False, ""),
    "scope": (".headrace/rules.yaml", 'scope:\n  - "src/**"\n', True, "outside the scope"),
    "gitignore": (".gitignore", "legacy/\n", True, "ignored by .gitignore"),
}


@pytest.fixture
def plain(tmp_path, monkeypatch, capsys):
    """src/a.py and legacy/l.py with two findings each in the baseline (names of their own: no duplicate name across
    them, whose finding would come and go with legacy/), nothing left out yet"""
    root = tmp_path / "q"
    for rel, name in (("src/a.py", "badName"), ("legacy/l.py", "otherName")):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(BAD.replace("badName", name), encoding="utf-8")
    (root / "pyproject.toml").write_text("[project]\nname = 'q'\n", encoding="utf-8")
    monkeypatch.chdir(root)
    assert _run(monkeypatch, capsys, "baseline")[1] == "created .headrace/baseline.json: 4 findings in 2 files\n"
    return root


@pytest.mark.parametrize("mode", ["--update", "--force"])
@pytest.mark.parametrize("reason", sorted(REASONS))
def test_each_reason_in_both_modes(plain, monkeypatch, capsys, reason, mode):
    """Mutant: the gitignore reason classed with the exempt ones (killed: its entries go)"""
    rel, text, kept, why = REASONS[reason]
    (plain / rel).write_text(text, encoding="utf-8")
    code, out = _run(monkeypatch, capsys, "baseline", mode)
    line = (KEPT.format(n="2 entries of 1 file", reason=why, files="legacy/l.py") if kept
            else EXEMPT.format(n="2 entries of 1 file", files="legacy/l.py"))
    assert code == 0 and out.endswith(line) and "not fully checked" not in out
    assert _files(plain) == (["legacy/l.py", "src/a.py"] if kept else ["src/a.py"])
    assert "removed 2 fixed" not in out


@pytest.mark.parametrize("mode", ["--update", "--force"])
@pytest.mark.parametrize("reason", ["scope", "gitignore"])
def test_a_configuration_that_flips_back_finds_the_entries_again(plain, monkeypatch, capsys, reason, mode):
    """The review's cases (M3): legacy/ out of the scope, or ignored by .gitignore, for one run of baseline; then the
    configuration as before, and check gives what it gave before the detour"""
    before = _run(monkeypatch, capsys, "check", ".", "--format", "json")[1]
    rel, text, _, _ = REASONS[reason]
    (plain / rel).write_text(text, encoding="utf-8")
    _run(monkeypatch, capsys, "baseline", mode)
    (plain / rel).unlink()
    assert _run(monkeypatch, capsys, "check", ".", "--format", "json")[1] == before
    assert json.loads(before)["baseline"]["known"] == 4


def test_force_on_a_part_counts_only_the_files_under_it(plain, monkeypatch, capsys):
    (plain / ".gitignore").write_text("legacy/\n", encoding="utf-8")
    code, out = _run(monkeypatch, capsys, "baseline", "--force", "src")
    assert "legacy" not in out and _files(plain) == ["legacy/l.py", "src/a.py"]


# Follow-up B (ruling 3): --force on the whole project over an existing snapshot says that it replaced it
def test_force_on_the_whole_project_says_it_replaced_the_snapshot(plain, monkeypatch, capsys):
    """Mutant: the replaced message dropped (killed: "created" again)"""
    code, out = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 0 and out == "replaced .headrace/baseline.json: 4 findings in 2 files\n"
    (plain / ".headrace" / "baseline.json").unlink()
    assert _run(monkeypatch, capsys, "baseline", "--force")[1] == "created .headrace/baseline.json: 4 findings in 2 files\n"
