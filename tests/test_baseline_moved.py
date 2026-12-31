"""Rule 2.2 of the design "what the baseline takes a finding to be" (rulings 2 and 3): the same file at another path.
At the gates a checked file whose path has no entry, and whose text has the digest recorded for a path that has
entries and no longer exists, is judged against that path's entries, and the result's baseline counts carry
`moved_from`; a renamed and edited file, and a copy, are new. The command moves the entries of a path that no longer
exists to the new path, from `--moved OLD NEW`, from identical content, or from git's rename detection, and says so.
The oracle: generated, per language family; the entry points on a Python project."""
import json

import pytest

from headrace.guard import Headrace

from _baseline_oracle import (BASELINE, FAMILIES, LANGUAGES, check_json, check_text, counts, document, entries,
                              finds_bodies, git, git_repository, pre_commit_lines, run, take_baseline, write_project)

JUDGED_AS = "baseline: {file} is judged as {old} (same content; headrace baseline --update records the new path)"
UPDATE_HINT = ("baseline: {gone} no longer {exist} and {fresh} without entries {have} new findings; after a rename, "
               "headrace baseline --update moves the entries to the new path (from git, or --moved OLD NEW)")
# Each file holds a body of its own shared with a partner, so every file has entries (a duplicate body and a test
# file note), and the files are told apart by their names
FILES = {"one/alpha": [("alpha_one", 0)], "one/beta": [("beta_one", 0)], "two/gamma": [("gamma_one", 1)],
         "two/delta": [("delta_one", 1)], "two/epsilon": [("eps_one", 2), ("eps_two", 2)],
         "three/same_a": [("same_one", 3)], "three/same_b": [("same_one", 3)], "three/zeta": [("zeta_one", 4)]}


def _rewritten(found, moves):
    return sorted((moves.get(e["file"], e["file"]), e["type"], e["subject"]) for e in found)


@pytest.mark.parametrize("language", LANGUAGES)
def test_moved_files_are_judged_by_their_content_and_the_command_moves_their_entries(language, tmp_path, monkeypatch,
                                                                                    capsys):
    """Files renamed in place, moved to another directory, a directory renamed, two identical files (of different
    names) moved, a file copied: check reports as new and fixed exactly what a fresh baseline of the moved project
    differs in from the old one with its paths rewritten; after --update a second check reports nothing"""
    family = FAMILIES[language]
    root = write_project(tmp_path / "p", language, FILES)
    take_baseline(monkeypatch, capsys, root)
    before = entries(root)
    moves = {}

    def move(stem, new_stem):
        old, new = family.path(stem), family.path(new_stem)
        (root / new).parent.mkdir(parents=True, exist_ok=True)
        (root / old).rename(root / new)
        moves[old] = new
    move("one/alpha", "one/alpha_moved")  # renamed in place
    move("two/gamma", "elsewhere/gamma")  # moved to another directory
    for stem in ("three/same_a", "three/same_b", "three/zeta"):  # the directory renamed, two identical files among them
        move(stem, stem.replace("three/", "four/"))
    copied = family.path("one/beta_copy")  # a copy: the old path still exists
    (root / copied).write_text((root / family.path("one/beta")).read_text(encoding="utf-8"), encoding="utf-8")
    answer = check_json(monkeypatch, capsys, root)
    # The fresh baseline of the moved project against the old one with its paths rewritten
    (root / BASELINE).rename(root / ".headrace" / "old.json")
    take_baseline(monkeypatch, capsys, root)
    fresh, old = _rewritten(entries(root), {}), _rewritten(before, moves)
    (root / ".headrace" / "old.json").rename(root / BASELINE)
    expected_new = [item for item in fresh if item not in old]
    assert sorted(v["file"] for v in answer["violations"] if v["baseline"] != "known") == sorted(f for f, _, _ in expected_new)
    assert copied in {f for f, _, _ in expected_new}  # the copy's findings are new
    # Fixed: what the old baseline loses (a finding whose message names the file); none of a file the environment
    # does not fully check (ruling 6: the languages it does not measure), unless the file no longer exists
    lost = [item for item in old if item not in fresh and (finds_bodies(language) or not (root / item[0]).exists())]
    assert answer["baseline"]["fixed"] == len(lost)
    with_entries = {entry["file"] for entry in before}
    assert answer["baseline"]["moved_from"] == {new: old for old, new in moves.items() if old in with_entries}
    code, out, _ = run(monkeypatch, capsys, root, "baseline", "--update")
    moved = {old: new for old, new in moves.items() if old in with_entries}  # a file without entries has none to move
    assert code == 0 and out.startswith(f"moved the entries of {len(moved)} files: ")
    assert all(f"{old} -> {new} (same content)" in out.splitlines()[0] for old, new in moved.items())
    assert f"removed {len(lost)} fixed" in out  # what the old baseline loses (a finding whose message names the file)
    after = check_json(monkeypatch, capsys, root)
    assert after["baseline"]["fixed"] == 0 and "moved_from" not in after["baseline"]
    assert sorted(v["file"] for v in after["violations"] if v["baseline"] != "known") == sorted(f for f, _, _ in expected_new)
    digests = document(root)["files"]
    assert all(new in digests and old not in digests for old, new in moves.items() if old in with_entries)
    assert digests[family.path("four/same_a")] == digests[family.path("four/same_b")]


# ---------- The entry points, on a Python project ----------

BODY = "    total = 0\n" + "".join(f"    total = total + items[{i}] * {i + 2}\n" for i in range(12)) + "    return total\n"


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "p"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text(f"def f(items):\n{BODY}\n\ndef badName():\n    return 1\n", encoding="utf-8")
    (root / "src" / "b.py").write_text(f"def g(items):\n{BODY}", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text("duplication:\n  content:\n    severity: warning\n", encoding="utf-8")
    return root


def _moved(project, monkeypatch, capsys):
    take_baseline(monkeypatch, capsys, project)
    (project / "src" / "a.py").rename(project / "src" / "moved.py")
    return (project / "src" / "moved.py").read_text(encoding="utf-8")


def test_the_api_judges_a_moved_file_against_the_old_path_and_says_so(project, monkeypatch, capsys):
    """check_file, check_new_code and check_bytes: the counts carry moved_from, the findings are known, nothing is
    fixed; a copy (the old path still exists) and a renamed and edited file are new. Mutant: the digest lookup
    skipped for new code (killed); the file name preferred over path order (held by the two candidates)"""
    text = _moved(project, monkeypatch, capsys)
    guard = Headrace(str(project))
    for result in (guard.check_file("src/moved.py"), guard.check_new_code("src/moved.py", text),
                   guard.check_bytes("src/moved.py", text.encode("utf-8"))):
        assert result.baseline == {"file": BASELINE, "known": 3, "new": 0, "worsened": 0, "fixed": 0,
                                   "moved_from": "src/a.py"}
        assert {v.baseline for v in result.violations} == {"known"} and result.risk_score == 0
    # New code at a path with entries of its own is judged against those, whatever its content
    own = guard.check_new_code("src/b.py", text)
    assert "moved_from" not in own.baseline and own.baseline["known"] == 1  # the test note pairs, the rest is new
    assert own.baseline["new"] == 4  # f's body, badName, and the two names the code shares with src/moved.py
    # A copy: the old path still exists, so the copy is new debt
    (project / "src" / "a.py").write_text(text, encoding="utf-8")
    copy = Headrace(str(project)).check_file("src/moved.py")
    assert "moved_from" not in copy.baseline and copy.baseline["known"] == 0 and copy.risk_score > 0
    assert copy.baseline["new"] == 5  # f's body, badName, the test note, and the two names it shares with a.py
    (project / "src" / "a.py").unlink()
    # Renamed and edited: new, as today
    (project / "src" / "moved.py").write_text(text + "\n\ndef added_one():\n    return 2\n", encoding="utf-8")
    edited = Headrace(str(project)).check_file("src/moved.py")
    assert "moved_from" not in edited.baseline and edited.baseline["new"] == 3


def test_the_candidate_of_the_same_file_name_is_preferred_else_the_first_in_path_order(project, monkeypatch, capsys):
    text = (project / "src" / "a.py").read_text(encoding="utf-8")
    (project / "lib").mkdir()
    (project / "lib" / "a.py").write_text(text, encoding="utf-8")  # two identical files with entries
    take_baseline(monkeypatch, capsys, project)
    (project / "src" / "a.py").rename(project / "src" / "moved.py")
    (project / "lib" / "a.py").rename(project / "lib" / "moved_too.py")
    first = Headrace(str(project)).check_file("src/moved.py")
    assert first.baseline["moved_from"] == "lib/a.py"  # no candidate of the name moved.py: the first in path order
    (project / "other").mkdir()
    (project / "lib" / "moved_too.py").rename(project / "other" / "a.py")
    same_name = Headrace(str(project)).check_file("other/a.py")
    assert same_name.baseline["moved_from"] == "lib/a.py"  # both candidates are named a.py: the first in path order
    (project / "other" / "a.py").rename(project / "src" / "a.py")
    assert "moved_from" not in Headrace(str(project)).check_file("src/a.py").baseline  # its own entries
    # The name decides against path order: of lib/a.py and src/a.py (both gone), the file named a.py in another
    # directory is judged as the first; a file of the same content named moved.py is judged as src/moved.py... when
    # that path is gone too: lib/a.py sorts first, but the name moved.py prefers src/moved.py
    (project / "src" / "moved.py").write_text(text, encoding="utf-8")
    take_baseline(monkeypatch, capsys, project, "--force")
    (project / "lib").mkdir(exist_ok=True)
    (project / "src" / "a.py").rename(project / "lib" / "a.py")
    (project / "src" / "moved.py").rename(project / "other" / "moved.py")
    assert Headrace(str(project)).check_file("other/moved.py").baseline["moved_from"] == "src/moved.py"
    assert Headrace(str(project)).check_file("lib/a.py").baseline["moved_from"] == "src/a.py"


def test_the_digest_is_asked_only_for_a_file_with_findings_and_no_entry(project, monkeypatch, capsys):
    """A project with a baseline and no moved file pays nothing at the gates"""
    from headrace import baseline_file, core_baseline
    (project / "src" / "clean.py").write_text("def clean_one():\n    return 1\n", encoding="utf-8")
    (project / "tests").mkdir()
    (project / "tests" / "test_clean.py").write_text("def test_clean():\n    assert True\n", encoding="utf-8")
    text = _moved(project, monkeypatch, capsys)
    asked = []
    monkeypatch.setattr(core_baseline, "text_digest", lambda text: asked.append(text) or baseline_file.text_digest(text))
    guard = Headrace(str(project))
    guard.check_file("src/b.py")  # entries of its own
    guard.check_file("src/clean.py")  # no finding
    assert asked == []
    guard.check_file("src/moved.py")
    assert len(asked) == 1 and asked[0] == text
    guard.check_new_code("src/fresh.py", "def freshName():\n    return 1\n")  # findings, no entry, no match
    assert len(asked) == 2


def test_the_mcp_tools_carry_moved_from_and_count_nothing(project, monkeypatch, capsys):
    _moved(project, monkeypatch, capsys)
    for answer in _answers(project):
        assert answer["baseline"]["moved_from"] == "src/a.py" and answer["baseline"]["known"] == 3
        assert answer["violations"] == [] and answer["go_ahead"] and answer["risk_score"] == 0


def _answers(root):
    from headrace.tools.check_tools import CheckFileTool, CheckNewCodeTool, PreFlightCheckTool
    text = (root / "src" / "moved.py").read_text(encoding="utf-8")
    return (CheckFileTool().execute(Headrace(str(root)), {"file_path": "src/moved.py"}),
            CheckNewCodeTool().execute(Headrace(str(root)), {"file_path": "src/moved.py", "code": text}),
            PreFlightCheckTool().execute(Headrace(str(root)), {"file_path": "src/moved.py", "code": text}))


def test_check_json_text_markdown_and_sarif_of_one_file_and_of_the_directory(project, monkeypatch, capsys):
    _moved(project, monkeypatch, capsys)
    one = check_json(monkeypatch, capsys, project, "src/moved.py")
    assert one["baseline"]["moved_from"] == "src/a.py" and counts(one)["new"] == 0
    whole = check_json(monkeypatch, capsys, project)
    assert whole["baseline"] == {"file": BASELINE, "known": 5, "new": 0, "worsened": 0, "fixed": 0,
                                 "moved_from": {"src/moved.py": "src/a.py"}}
    line = JUDGED_AS.format(file="src/moved.py", old="src/a.py")
    text = check_text(monkeypatch, capsys, project, "src/moved.py")
    assert line in text.splitlines() and "[baseline]" in text
    directory = check_text(monkeypatch, capsys, project)
    assert line in directory.splitlines() and "headrace baseline --update moves" not in directory
    markdown = run(monkeypatch, capsys, project, "check", "--format", "markdown", "src/moved.py")[1]
    assert "**Baseline**: 3 known findings from the baseline not counted" in markdown and line in markdown.splitlines()
    sarif = json.loads(run(monkeypatch, capsys, project, "check", "--format", "sarif", "src/moved.py")[1])
    assert {r["baselineState"] for r in sarif["runs"][0]["results"]} == {"unchanged"}
    # Without a moved file the counts are as before
    (project / "src" / "moved.py").rename(project / "src" / "a.py")
    assert "moved_from" not in check_json(monkeypatch, capsys, project)["baseline"]


def test_the_directory_check_names_the_remedy_beside_new_findings_of_files_without_entries(project, monkeypatch,
                                                                                            capsys):
    """Entries of files that no longer exist beside new findings of files without entries: one line names headrace
    baseline --update; neither alone gets the line"""
    text = _moved(project, monkeypatch, capsys)
    (project / "src" / "moved.py").write_text(text + "\n\ndef added_one():\n    return 2\n", encoding="utf-8")
    directory = check_text(monkeypatch, capsys, project)
    hint = UPDATE_HINT.format(gone="1 file with entries", exist="exists", fresh="1 file", have="has")
    assert hint in directory.splitlines()
    markdown = run(monkeypatch, capsys, project, "check", "--format", "markdown", ".")[1]  # review L7
    assert hint in markdown.splitlines()
    answer = check_json(monkeypatch, capsys, project)
    assert counts(answer) == {"known": 2, "new": 3, "worsened": 0, "fixed": 3} and "moved_from" not in answer["baseline"]
    (project / "src" / "moved.py").unlink()  # entries of a gone file alone
    assert "headrace baseline --update" not in check_text(monkeypatch, capsys, project)
    (project / "src" / "a.py").write_text(text, encoding="utf-8")
    (project / "src" / "fresh.py").write_text("def freshName():\n    return 1\n", encoding="utf-8")  # new findings alone
    assert "headrace baseline --update" not in check_text(monkeypatch, capsys, project)
    (project / "src" / "a.py").rename(project / "src" / "moved.py")  # a recognised move beside the new file: no hint
    judged = check_text(monkeypatch, capsys, project)
    assert JUDGED_AS.format(file="src/moved.py", old="src/a.py") in judged.splitlines()
    assert "headrace baseline --update moves" not in judged  # review L7: the path the move took is not a gone path


def test_report_and_pre_commit_say_the_same(project, monkeypatch, capsys, tmp_path):
    _moved(project, monkeypatch, capsys)
    line = JUDGED_AS.format(file="src/moved.py", old="src/a.py")
    report = json.loads(run(monkeypatch, capsys, project, "report", "--format", "json")[1])
    assert report["summary"]["baseline"]["moved_from"] == {"src/moved.py": "src/a.py"}
    assert report["summary"]["baseline"]["fixed"] == 0
    markdown = run(monkeypatch, capsys, project, "report", "--format", "markdown")[1]
    assert line in markdown.splitlines()
    html = run(monkeypatch, capsys, project, "report", "--format", "html")[1]
    assert line in html
    lines = pre_commit_lines(monkeypatch, capsys, tmp_path, project)
    assert f"   ℹ️ {line}" in lines and "   ℹ️ src/moved.py: 3 known findings from the baseline not counted" in lines
    assert not any("does not pass" in item for item in lines)


def test_check_base_judges_the_moved_file_and_counts_no_entry_of_the_path_it_took(project, monkeypatch, capsys,
                                                                                  tmp_path):
    git_repository(monkeypatch, tmp_path, project)
    take_baseline(monkeypatch, capsys, project)
    git(project, "add", "-A")
    git(project, "commit", "-qm", "baseline")
    git(project, "mv", "src/a.py", "src/moved.py")
    answer = check_json(monkeypatch, capsys, project, ".", "--base", "HEAD")
    assert answer["base"]["files"] == 1 and counts(answer) == {"known": 3, "new": 0, "worsened": 0, "fixed": 0}
    assert answer["baseline"]["moved_from"] == {"src/moved.py": "src/a.py"}


# ---------- The command: --moved, identical content, git ----------

def test_update_moves_the_entries_of_an_identical_file_and_says_so(project, monkeypatch, capsys):
    _moved(project, monkeypatch, capsys)
    before = sorted(e["subject"] for e in entries(project) if e["file"] == "src/a.py")
    code, out, _ = run(monkeypatch, capsys, project, "baseline", "--update")
    assert code == 0 and out.splitlines()[:2] == [
        "moved the entries of 1 file: src/a.py -> src/moved.py (same content)",
        "updated .headrace/baseline.json: removed 0 fixed, lowered 0; 0 new and 0 worsened findings were not added "
        "(use --force to include them)"]
    assert sorted(e["subject"] for e in entries(project) if e["file"] == "src/moved.py") == before
    assert not any(e["file"] == "src/a.py" for e in entries(project))
    assert "src/moved.py" in document(project)["files"] and "src/a.py" not in document(project)["files"]
    assert counts(check_json(monkeypatch, capsys, project)) == {"known": 5, "new": 0, "worsened": 0, "fixed": 0}


def test_moved_takes_a_file_or_a_directory_with_update_or_force(project, monkeypatch, capsys):
    text = _moved(project, monkeypatch, capsys)
    (project / "src" / "moved.py").write_text(text + "\n\ndef addedName():\n    return 2\n", encoding="utf-8")
    code, out, _ = run(monkeypatch, capsys, project, "baseline", "--update", "--moved", "src/a.py", "src/moved.py")
    assert code == 0 and out.splitlines()[0] == "moved the entries of 1 file: src/a.py -> src/moved.py (--moved)"
    assert "removed 0 fixed, lowered 0; 1 new" in out  # added_one's own finding is not added
    assert counts(check_json(monkeypatch, capsys, project)) == {"known": 5, "new": 1, "worsened": 0, "fixed": 0}
    # A directory: its files move by prefix
    (project / "lib").mkdir()
    (project / "src").rename(project / "lib" / "src")
    code, out, _ = run(monkeypatch, capsys, project, "baseline", "--update", "--moved", "src", "lib/src")
    assert code == 0 and out.splitlines()[0] == ("moved the entries of 2 files: src/b.py -> lib/src/b.py (--moved), "
                                                 "src/moved.py -> lib/src/moved.py (--moved)")
    assert sorted({e["file"] for e in entries(project)}) == ["lib/src/b.py", "lib/src/moved.py"]
    # With --force the moves are said as well, and the snapshot takes today's findings of the files
    (project / "lib").rename(project / "pkg")
    code, out, _ = run(monkeypatch, capsys, project, "baseline", "--force", "--moved", "lib/src", "pkg/src")
    assert code == 0 and out.splitlines()[0].startswith("moved the entries of 2 files: lib/src/b.py -> pkg/src/b.py (--moved)")
    assert out.splitlines()[1].startswith("replaced .headrace/baseline.json: ")


def test_moved_reads_its_paths_from_the_current_directory_as_only_does(project, monkeypatch, capsys):
    """Review L1: OLD and NEW are resolved from the current directory, normalised, and refused outside the project"""
    import sys
    from headrace import cli
    text = _moved(project, monkeypatch, capsys)
    (project / "src" / "moved.py").write_text(text + "\n\ndef addedName():\n    return 2\n", encoding="utf-8")
    code, _, err = run(monkeypatch, capsys, project, "baseline", "--update", "--moved", "../outside.py", "src/moved.py")
    assert code == 2 and err.rstrip().endswith("error: --moved names a path outside the project: ../outside.py")
    monkeypatch.chdir(project / "src")
    monkeypatch.setattr(sys, "argv", ["headrace", "baseline", "--update", "--moved", "./a.py", "moved.py", ".."])
    code = cli.main()
    out = capsys.readouterr().out
    assert code == 0 and out.splitlines()[0] == "moved the entries of 1 file: src/a.py -> src/moved.py (--moved)"


@pytest.mark.parametrize("argv, message", [
    (("--moved", "src/a.py", "src/moved.py"), "error: --moved needs --force or --update"),
    (("--update", "--moved", "src/none.py", "src/moved.py"),
     "error: --moved src/none.py src/moved.py: src/none.py has no entries in .headrace/baseline.json"),
    (("--update", "--moved", "src/a.py", "src/none.py"), "error: --moved src/a.py src/none.py: src/none.py does not exist"),
    (("--update", "--moved", "src/a.py", "src/b.py"),
     "error: --moved src/a.py src/b.py: src/b.py has entries of its own in .headrace/baseline.json"),
    (("--update", "--moved", "src/b.py", "src/moved.py"),
     "error: --moved src/b.py src/moved.py: src/b.py still exists (a copied file is new debt)"),
])
def test_a_misused_moved_is_refused_with_its_reason(project, monkeypatch, capsys, argv, message):
    _moved(project, monkeypatch, capsys)
    before = (project / BASELINE).read_bytes()
    code, _, err = run(monkeypatch, capsys, project, "baseline", *argv)
    assert code == 2 and err.rstrip().endswith(message) and (project / BASELINE).read_bytes() == before


def test_update_takes_a_rename_git_reports_when_the_new_path_is_in_the_index(project, monkeypatch, capsys, tmp_path):
    """A renamed and edited file: git pairs it (at its default similarity) once the new path is added; the entries
    get the new path and are then paired as usual (what no longer occurs is removed, what is new is not added)"""
    git_repository(monkeypatch, tmp_path, project)
    take_baseline(monkeypatch, capsys, project)
    git(project, "add", "-A")
    git(project, "commit", "-qm", "baseline")  # the commit that last changed the baseline file: a.py at its path
    text = (project / "src" / "a.py").read_text(encoding="utf-8")
    (project / "src" / "a.py").write_text(text + "\n\ndef addedName():\n    return 2\n", encoding="utf-8")
    git(project, "mv", "src/a.py", "src/renamed.py")
    code, out, _ = run(monkeypatch, capsys, project, "baseline", "--update")
    assert code == 0 and out.splitlines()[0] == "moved the entries of 1 file: src/a.py -> src/renamed.py (git)"
    assert "removed 0 fixed, lowered 0; 1 new" in out
    assert sorted({e["file"] for e in entries(project)}) == ["src/b.py", "src/renamed.py"]
    assert counts(check_json(monkeypatch, capsys, project)) == {"known": 5, "new": 1, "worsened": 0, "fixed": 0}


def test_git_is_silent_when_absent_when_the_baseline_file_is_untracked_or_outside_a_repository(project, monkeypatch,
                                                                                                capsys, tmp_path):
    """Without git's pair the old entries are removed as fixed and the new file's findings are not added"""
    def edited_rename():
        text = _moved(project, monkeypatch, capsys)
        (project / "src" / "moved.py").write_text(text + "\n\ndef added_one():\n    return 2\n", encoding="utf-8")
    edited_rename()  # no repository
    code, out, _ = run(monkeypatch, capsys, project, "baseline", "--update")
    assert code == 0 and out.startswith("updated .headrace/baseline.json: removed 3 fixed") and "moved the" not in out
    (project / "src" / "moved.py").rename(project / "src" / "a.py")
    (project / BASELINE).unlink()
    git_repository(monkeypatch, tmp_path, project)
    (project / ".gitignore").write_text(".headrace/baseline.json\n", encoding="utf-8")
    edited_rename()  # the baseline file untracked
    git(project, "add", "-A")
    code, out, _ = run(monkeypatch, capsys, project, "baseline", "--update")
    assert code == 0 and out.startswith("updated .headrace/baseline.json: removed 3 fixed") and "moved the" not in out
    (project / "src" / "moved.py").rename(project / "src" / "a.py")
    (project / BASELINE).unlink()
    (project / ".gitignore").unlink()
    edited_rename()
    git(project, "add", "-A")
    git(project, "commit", "-qm", "tracked")
    empty = tmp_path / "nothing"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))  # git absent
    code, out, err = run(monkeypatch, capsys, project, "baseline", "--update")
    assert code == 0 and out.startswith("updated .headrace/baseline.json: removed 3 fixed") and "moved the" not in out
    assert err == ""


def test_a_wrong_pair_accepts_only_findings_of_equal_type_and_subject(project, monkeypatch, capsys):
    """--moved of a path to a file of other content: the moved entries pair as usual, so only the findings of the new
    file that equal an entry are known; the rest of the entries are removed and the new findings not added"""
    _moved(project, monkeypatch, capsys)
    (project / "src" / "other.py").write_text("def badName():\n    return 1\n\n\ndef otherName():\n    return 2\n",
                                              encoding="utf-8")
    (project / "src" / "moved.py").unlink()
    code, out, _ = run(monkeypatch, capsys, project, "baseline", "--update", "--moved", "src/a.py", "src/other.py")
    # a's body entry goes (other.py has no such function), and so does b's (its partner is gone); otherName is not added
    assert code == 0 and "removed 2 fixed" in out and "1 new" in out
    kept = [e for e in entries(project) if e["file"] == "src/other.py"]
    assert sorted(e["type"] for e in kept) == ["naming", "test_presence"]
