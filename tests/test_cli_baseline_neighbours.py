"""Rule 2.3 of the design "what the baseline takes a finding to be" and ruling 6: an entry is fixed only when
everything its finding depends on was read. The findings of the kinds that exist by what other files hold
(core_findings.ACROSS_FILES: duplicate names, duplicate bodies, R's implicit globals) are not dropped by `--update`
or `--force` while a file of the same language family was not fully checked in the run; the entry stays and the
command names the files. At the gates (ruling 6) a result that was not fully checked counts none of its entries as
fixed, and the directory check applies the rule to the neighbours; a single-file check's fixed counts what that
check did not find. The oracle: a neighbour unreadable in each way the table of languages knows, per family."""
import json

import pytest

from headrace.guard import Headrace

from _baseline_oracle import (FAMILIES, LANGUAGES, check_json, counts, entries, not_known, run,
                              take_baseline, unreadable, write_file, write_project)

KEPT = ("kept {entries} of {files} as {were}: a file their findings are compared with was not fully checked in "
        "this run ({broken}): {listed}")
FILES = {"alpha": [("alpha_one", 0)], "beta": [("beta_one", 0)], "gamma": [("gamma_one", 1)]}
WAYS = ("a parse error", "code that does not close", "a file that cannot be read")


def _break(root, language, way):
    """Make beta unreadable: the way, or the reason it cannot be done here"""
    family = FAMILIES[language]
    path = root / family.path("beta")
    if way == "a parse error":
        if language != "python":
            return "only Python has a parse error"
        path.write_text("def broken(:\n" + path.read_text(encoding="utf-8"), encoding="utf-8")
    elif way == "code that does not close":
        path.write_text(family.head + family.unclosed + path.read_text(encoding="utf-8")[len(family.head):],
                        encoding="utf-8")
    else:
        return unreadable(path)
    return None


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("way", WAYS)
def test_an_entry_whose_partner_lies_in_an_unread_neighbour_survives_an_update(language, way, tmp_path, monkeypatch,
                                                                              capsys):
    """Baseline; the neighbour made unreadable; --update; the neighbour repaired; check reports nothing new.
    Mutant: the rule applied to every kind (the test note of gamma would be kept too: held by the counts); the
    rule skipped for --force (held below)"""
    family = FAMILIES[language]
    root = write_project(tmp_path / "p", language, FILES)
    take_baseline(monkeypatch, capsys, root)
    before = entries(root)
    beta = (root / family.path("beta")).read_text(encoding="utf-8")
    reason = _break(root, language, way)
    if reason:
        pytest.skip(reason)
    code, out, _ = run(monkeypatch, capsys, root, "baseline", "--update")
    assert code == 0, out
    if way == "a file that cannot be read":
        (root / family.path("beta")).chmod(0o644)
    (root / family.path("beta")).write_text(beta, encoding="utf-8")
    assert not_known(check_json(monkeypatch, capsys, root)) == []
    across = [e for e in before if e["type"] in ("duplication", "duplicate_content") and "/alpha." in e["file"]]
    if across:  # the entries of alpha that exist by what beta holds were kept, and the command said so when beta's
        # part was unread (a reader that still reads the function after the unclosed line has nothing to keep)
        kept = [e for e in entries(root) if e["type"] in ("duplication", "duplicate_content") and "/alpha." in e["file"]]
        assert kept == across
        noun = "entry" if len(across) == 1 else "entries"
        line = KEPT.format(entries=f"{len(across)} {noun}", files="1 file", broken=family.path("beta"),
                           listed=family.path("alpha"), were="it was" if len(across) == 1 else "they were")
        assert line in out.splitlines() or "removed 0 fixed" in out
    assert not out.startswith("kept") and ("\nkept" not in out or across)  # no line without such an entry


def test_force_keeps_the_entries_too_and_removes_them_once_every_file_is_read(tmp_path, monkeypatch, capsys):
    root = write_project(tmp_path / "p", "python", FILES)
    take_baseline(monkeypatch, capsys, root)
    held = [e for e in entries(root) if e["type"] == "duplicate_content" and e["file"] == "src/alpha.py"]
    assert len(held) == 1
    (root / "src" / "beta.py").write_text("def broken(:\n", encoding="utf-8")
    code, out, _ = run(monkeypatch, capsys, root, "baseline", "--force")
    assert code == 0 and [e for e in entries(root) if e["type"] == "duplicate_content" and "alpha" in e["file"]] == held
    assert KEPT.format(entries="1 entry", files="1 file", broken="src/beta.py", listed="src/alpha.py",
                       were="it was") in out.splitlines()
    (root / "src" / "beta.py").write_text("def beta_two():\n    return 2\n", encoding="utf-8")  # the body is gone
    code, out, _ = run(monkeypatch, capsys, root, "baseline", "--update")
    assert code == 0 and "removed 2 fixed" in out and "kept" not in out  # alpha's body, and beta's own (kept so far)
    assert [e for e in entries(root) if e["type"] == "duplicate_content"] == []


def test_with_a_subdirectory_as_path_the_family_s_other_files_are_checked_for_this_question_alone(tmp_path,
                                                                                                   monkeypatch, capsys):
    """The run checks src only; alpha's body entry is about to go (its partner lies in lib/beta.py, broken), so the
    command checks lib/beta.py too and keeps the entry; a broken file outside the target of another family does not
    count. Mutant: the other files not checked (the entry removed, then new after the repair)"""
    root = write_project(tmp_path / "p", "python", {"alpha": [("alpha_one", 0)]})
    write_file(root, "python", "../lib/beta", [("beta_one", 0)])
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    take_baseline(monkeypatch, capsys, root)
    held = [e for e in entries(root) if e["type"] == "duplicate_content"]
    assert sorted(e["file"] for e in held) == ["lib/beta.py", "src/alpha.py"]
    (root / "lib" / "beta.py").write_text("def broken(:\n", encoding="utf-8")
    code, out, _ = run(monkeypatch, capsys, root, "baseline", "--update", "src")
    assert code == 0 and KEPT.format(entries="1 entry", files="1 file", broken="lib/beta.py",
                                     listed="src/alpha.py", were="it was") in out.splitlines()
    assert [e for e in entries(root) if e["type"] == "duplicate_content"] == held
    write_file(root, "python", "../lib/beta", [("beta_one", 0)])
    assert not_known(check_json(monkeypatch, capsys, root)) == []


def test_with_a_file_as_path_the_family_s_other_files_are_checked_too(tmp_path, monkeypatch, capsys):
    """Review M1: with a file as the target the run checks that file only, so the neighbours are asked the same way
    as for a subdirectory (any target but the project root, the target itself skipped); AZL-36 closed on this path"""
    root = write_project(tmp_path / "p", "python", {"alpha": [("alpha_one", 0)]})
    write_file(root, "python", "../lib/beta", [("beta_one", 0)])
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    take_baseline(monkeypatch, capsys, root)
    held = [e for e in entries(root) if e["type"] == "duplicate_content"]
    (root / "lib" / "beta.py").write_text("def broken(:\n", encoding="utf-8")
    code, out, _ = run(monkeypatch, capsys, root, "baseline", "--update", "src/alpha.py")
    assert code == 0 and KEPT.format(entries="1 entry", files="1 file", broken="lib/beta.py",
                                     listed="src/alpha.py", were="it was") in out.splitlines()
    assert [e for e in entries(root) if e["type"] == "duplicate_content"] == held
    write_file(root, "python", "../lib/beta", [("beta_one", 0)])
    assert not_known(check_json(monkeypatch, capsys, root)) == []


# ---------- Ruling 6: the fixed count at the gates ----------

BODY = "    total = 0\n" + "".join(f"    total = total + items[{i}] * {i + 2}\n" for i in range(12)) + "    return total\n"
NESTED = ("def level_one():\n    def level_two():\n        def level_three():\n            def level_four():\n"
          "                def level_five(items):\n" + "".join(f"                    total = items[{i}] * {i}\n"
                                                                for i in range(10))
          + "                    return total\n                return level_five\n            return level_four\n"
          "        return level_three\n    return level_two\n")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "p"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text(f"def f(items):\n{BODY}\n\ndef badName():\n    return 1\n", encoding="utf-8")
    (root / "src" / "b.py").write_text(f"def g(items):\n{BODY}", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text("duplication:\n  content:\n    severity: warning\n", encoding="utf-8")
    return root


def test_a_result_not_fully_checked_counts_none_of_its_entries_as_fixed(project, monkeypatch, capsys):
    """A note that something of the file could not be measured (here the duplicate-body nesting cap) makes the check
    partial: the naming entry that no finding pairs with is not fixed at any gate; with the note gone it is"""
    take_baseline(monkeypatch, capsys, project)
    (project / "src" / "a.py").write_text(f"def f(items):\n{BODY}\n\ndef good_name():\n    return 1\n\n\n{NESTED}",
                                          encoding="utf-8")
    result = Headrace(str(project)).check_file("src/a.py")
    assert any("nested deeper" in note for note in result.skipped_checks)
    assert counts({"baseline": result.baseline}) == {"known": 2, "new": 0, "worsened": 0, "fixed": 0}
    assert check_json(monkeypatch, capsys, project, "src/a.py")["baseline"]["fixed"] == 0
    (project / "src" / "a.py").write_text(f"def f(items):\n{BODY}\n\ndef good_name():\n    return 1\n", encoding="utf-8")
    assert Headrace(str(project)).check_file("src/a.py").baseline["fixed"] == 1


def test_the_directory_check_does_not_count_an_entry_whose_partner_is_unread_but_a_single_file_check_does(
        project, monkeypatch, capsys):
    """b.py broken: a.py's body entry has no finding (its partner is unread) and its naming entry is fixed for good.
    check <dir> counts 1 fixed (the naming entry); check <file> counts 2 (what that check did not find)"""
    take_baseline(monkeypatch, capsys, project)
    (project / "src" / "a.py").write_text(f"def f(items):\n{BODY}\n\ndef good_name():\n    return 1\n", encoding="utf-8")
    (project / "src" / "b.py").write_text("def broken(:\n", encoding="utf-8")
    whole = check_json(monkeypatch, capsys, project)
    assert whole["baseline"]["fixed"] == 1 and whole["baseline"]["new"] == 2  # b's parse error and test note are new
    assert check_json(monkeypatch, capsys, project, "src/a.py")["baseline"]["fixed"] == 2
    assert Headrace(str(project)).check_file("src/a.py").baseline["fixed"] == 2
    (project / "src" / "b.py").write_text(f"def g(items):\n{BODY}", encoding="utf-8")
    assert check_json(monkeypatch, capsys, project)["baseline"]["fixed"] == 1


def test_report_of_a_directory_counts_as_check_does_and_update_removes_a_fixed_entry_of_another_kind(
        project, monkeypatch, capsys):
    """Review M2: under an unread neighbour, report <dir> --format json counts the fixed entries as check <dir> does
    (the naming entry, not the body entry), and --update removes the fixed naming entry while it keeps the body
    entry (rule 2.3 is for the kinds that exist by what other files hold, no other)"""
    take_baseline(monkeypatch, capsys, project)
    (project / "src" / "a.py").write_text(f"def f(items):\n{BODY}\n\ndef good_name():\n    return 1\n", encoding="utf-8")
    (project / "src" / "b.py").write_text("def broken(:\n", encoding="utf-8")
    report = json.loads(run(monkeypatch, capsys, project, "report", "--format", "json")[1])
    assert report["summary"]["baseline"]["fixed"] == 1 == check_json(monkeypatch, capsys, project)["baseline"]["fixed"]
    code, out, _ = run(monkeypatch, capsys, project, "baseline", "--update")
    assert code == 0 and "removed 1 fixed" in out
    assert KEPT.format(entries="1 entry", files="1 file", broken="src/b.py", listed="src/a.py", were="it was") in out.splitlines()
    kept = [(e["type"], e["subject"]) for e in entries(project) if e["file"] == "src/a.py"]
    assert ("duplicate_content", "function 'f'") in kept and not any(kind == "naming" for kind, _ in kept)


def test_a_moved_file_beside_an_unread_neighbour_counts_no_body_entry_as_fixed(project, monkeypatch, capsys):
    """Review L7: the directory check's neighbour rule reads the path the moved file was judged as, so its body
    entry (its partner unread) is not counted; its naming entry still pairs"""
    take_baseline(monkeypatch, capsys, project)
    (project / "src" / "a.py").rename(project / "src" / "c.py")
    (project / "src" / "b.py").write_text("def broken(:\n", encoding="utf-8")
    answer = check_json(monkeypatch, capsys, project)
    assert answer["baseline"]["moved_from"] == {"src/c.py": "src/a.py"}
    assert counts(answer) == {"known": 2, "new": 2, "worsened": 0, "fixed": 0}  # b's parse error and test note new


def test_the_kinds_that_exist_by_other_files_are_the_table_s():
    from headrace import core_findings as table
    assert table.ACROSS_FILES == table.names_where(across_files=True) == ("duplication", "duplicate_content",
                                                                           "implicit_global")
    assert all(not kind.across_files for kind in table.KINDS if kind.name not in table.ACROSS_FILES)


def test_an_r_implicit_global_whose_definer_is_partly_read_survives_an_update(tmp_path, monkeypatch, capsys):
    """Verified for ruling 9: the definitions of defs.R after an unclosed brace are not read, so user.R's implicit
    globals disappear; the entries stay, and are known once the brace is closed"""
    root = tmp_path / "p"
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text("language: r\nr:\n  implicit_globals:\n    enabled: true\n",
                                                 encoding="utf-8")
    (root / "defs.R").write_text("helper_value <- 42\nmake_thing <- function(x) {\n  x + 1\n}\n", encoding="utf-8")
    (root / "user.R").write_text("other <- function() {\n  make_thing(helper_value)\n}\n", encoding="utf-8")
    take_baseline(monkeypatch, capsys, root)
    held = [e for e in entries(root) if e["type"] == "implicit_global"]
    assert len(held) == 2
    (root / "defs.R").write_text("broken <- function(y) {\n  y\nhelper_value <- 42\nmake_thing <- function(x) {\n"
                                 "  x + 1\n}\n", encoding="utf-8")
    code, out, _ = run(monkeypatch, capsys, root, "baseline", "--update")
    assert code == 0 and [e for e in entries(root) if e["type"] == "implicit_global"] == held
    assert KEPT.format(entries="2 entries", files="1 file", broken="defs.R", listed="user.R",
                       were="they were") in out.splitlines()
    (root / "defs.R").write_text("helper_value <- 42\nmake_thing <- function(x) {\n  x + 1\n}\n", encoding="utf-8")
    assert not_known(check_json(monkeypatch, capsys, root)) == []
