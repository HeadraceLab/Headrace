"""Ledger row C09-20 (design K3, line R4, "Tree-sitter and unclosed"): a file that ends inside a dangerous call whose
reader finds it only by reading the call's arguments (Go, Java, Kotlin, Rust and R: conformance.unclosed_probe.
OPEN_CALLS) loses the call's finding, so the forbidden-pattern check says so in skipped_checks, with the note of code
whose brackets do not close (core_unclosed.AFFECTED), as every other check whose reading that shape affects does, on
every road (a check, the list of skipped_checks, the pre-commit hook). No finding is added and no verdict changes (the
designer's answer 1 of 2026-12-19: "a line in `skipped_checks` or the directory notes ends the silence without
changing a verdict").

Not built here (the lead's ruling 3 after the look): an open call on the LAST line of a file, with no bracket open
before it, gives neither a finding nor a note, since no sentence is given when nothing but comments and whitespace
follows the line the structure is in doubt from (docs/API.md); the cases of Go, Kotlin and R wait for the design,
held as strict expected failures."""
import json
import subprocess
import sys

import pytest

from conformance.unclosed_probe import closed_call, open_call, project
from headrace import Headrace, cli, core_unclosed
from headrace.skip_notes import UNCLOSED_FILES_NOTE, unclosed_note
from headrace.source_closure import BRACKETS, unclosed_structure

LABELS = {"go": "Go", "java": "Java", "kotlin": "Kotlin", "rust": "Rust", "r": "R"}
# The finding of the call of conformance.unclosed_probe.OPEN_CALLS, by the name its message quotes
CALLS = {"go": "exec.Command with a shell", "java": "ProcessBuilder with a shell",
         "kotlin": "ProcessBuilder with a shell", "rust": "Command with a shell", "r": "system"}
FORBIDDEN = "forbidden patterns"


def _found(result, language: str) -> bool:
    return any(f"'{CALLS[language]}'" in str(v.message) for v in result.violations)


def _forbidden_notes_of(notes, language: str) -> list:
    start = f"{FORBIDDEN} for {LABELS[language]} ("
    return [str(note) for note in notes if str(note).startswith(start)]


def _forbidden_notes(result, language: str) -> list:
    return _forbidden_notes_of(result.skipped_checks, language)


@pytest.mark.parametrize("language", list(LABELS))
def test_a_dangerous_call_left_open_is_named_by_the_forbidden_pattern_check(language, tmp_path):
    rel, code = project(tmp_path, language)
    guard = Headrace(str(tmp_path))
    closed = guard.check_new_code(rel, open_call(code, language, closed=True))
    broken = open_call(code, language, closed=False)
    result = guard.check_new_code(rel, broken)
    assert _found(closed, language)  # the twin: the same call closed is found
    assert not _found(result, language)  # left open, its reader does not find it ...
    found = unclosed_structure(broken, language, rel)
    assert found is not None and found.shape == BRACKETS and found.followed
    # ... and the check says so, with the line the structure is in doubt from
    assert _forbidden_notes(result, language) == [unclosed_note(FORBIDDEN, LABELS[language], found.kind, found.line)]
    assert guard.skipped_checks(rel, broken) == result.skipped_checks  # the list is that check's


@pytest.mark.parametrize("language", list(LABELS))
def test_the_same_call_in_a_file_that_closes_is_found_and_gets_no_note(language, tmp_path):
    rel, code = project(tmp_path, language)
    closed = closed_call(code, language)
    assert unclosed_structure(closed, language, rel) is None  # every bracket closes
    result = Headrace(str(tmp_path)).check_new_code(rel, closed)
    assert _found(result, language)  # the call's own finding, by the name its message quotes
    assert _forbidden_notes(result, language) == []


@pytest.mark.parametrize("language", list(LABELS))
def test_the_note_changes_no_finding_and_no_verdict(language, tmp_path, monkeypatch):
    """The same file checked with the forbidden-pattern check taken out of the cell again: the findings, the score,
    the go-ahead and the level are the same; the one note is the only difference"""
    rel, code = project(tmp_path, language)
    broken = open_call(code, language, closed=False)
    after = Headrace(str(tmp_path)).check_new_code(rel, broken)
    cell = core_unclosed.AFFECTED[language][BRACKETS]
    monkeypatch.setitem(core_unclosed.AFFECTED[language], BRACKETS, " ".join(c for c in cell.split() if c != "P"))
    before = Headrace(str(tmp_path)).check_new_code(rel, broken)
    assert [(v.type, v.line, str(v.message)) for v in after.violations] == \
        [(v.type, v.line, str(v.message)) for v in before.violations]
    assert (after.risk_score, after.go_ahead, after.risk_level) == (before.risk_score, before.go_ahead,
                                                                   before.risk_level)
    assert [str(note) for note in after.skipped_checks if note not in before.skipped_checks] == \
        _forbidden_notes(after, language)
    assert len(_forbidden_notes(after, language)) == 1


@pytest.fixture
def git_env(tmp_path, monkeypatch):
    """git with no configuration of the machine's (as tests/test_csharp_pre_commit.py)"""
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)


def _staged(tmp_path, monkeypatch, language: str, left_open: bool):
    """A git repository of the sample project of language whose subject is staged with its dangerous call left open,
    or as it is: (repository, subject path, the subject's code)"""
    repo = tmp_path / "repo"
    rel, code = project(repo, language)
    code = open_call(code, language, closed=False) if left_open else code
    (repo / rel).write_text(code, encoding="utf-8")
    for args in (["init", "-q"], ["add", "-A"]):
        subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True)
    monkeypatch.chdir(repo)
    return repo, rel, code


def _printed(monkeypatch, capsys, *argv) -> str:
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    cli.main()
    return capsys.readouterr().out


def _unclosed_lines(text: str, language: str) -> list:
    return [line for line in text.splitlines()
            if f"{FORBIDDEN} for {LABELS[language]} (" in line and "close" in line]


@pytest.mark.parametrize("language", list(LABELS))
def test_the_hook_names_a_dangerous_call_left_open_as_check_does(language, tmp_path, git_env, monkeypatch, capsys):
    """The hook's command prints the note folded as a directory folds it, the line `check .` gives, which names the
    check, the language and the file; `check <file>` gives the file's own sentence, with the line the structure is in
    doubt from"""
    repo, rel, code = _staged(tmp_path, monkeypatch, language, left_open=True)
    found = unclosed_structure(code, language, rel)
    folded = UNCLOSED_FILES_NOTE.format(check=FORBIDDEN, label=LABELS[language], files="1 file", shown=rel)
    assert _unclosed_lines(_printed(monkeypatch, capsys, "pre-commit", "--staged"), language) == [f"Skipped: {folded}"]
    directory = json.loads(_printed(monkeypatch, capsys, "check", ".", "--no-baseline", "--format", "json"))
    assert _unclosed_lines("\n".join(directory["skipped_checks"]), language) == [folded]
    single = json.loads(_printed(monkeypatch, capsys, "check", rel, "--no-baseline", "--format", "json"))
    assert _forbidden_notes_of(single["skipped_checks"], language) == [
        unclosed_note(FORBIDDEN, LABELS[language], found.kind, found.line)]


@pytest.mark.parametrize("language", list(LABELS))
def test_the_hook_says_nothing_of_code_that_closes(language, tmp_path, git_env, monkeypatch, capsys):
    _staged(tmp_path, monkeypatch, language, left_open=False)
    assert _unclosed_lines(_printed(monkeypatch, capsys, "pre-commit", "--staged"), language) == []


# An open call on the last line of a file with no bracket open before it, and the same call closed (ledger row C09-20,
# its plainest case; the lead's ruling 3: it waits for the design, as "follows" is counted from the line in doubt)
LAST_LINE = {"go": ("views/run.go", 'package views\n\nimport "os/exec"\n\nvar c = exec.Command("sh", "-c", "x"'),
             "kotlin": ("views/Run.kt", 'package views\n\nval p = ProcessBuilder("sh", "-c", "x"'),
             "r": ("R/run.R", 'value <- "ls"\nsystem(value, intern = TRUE')}


def _last_line(tmp_path, language: str, closed: bool):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(
        f"language: {language}\nforbidden_patterns:\n  dangerous_calls: true\n", encoding="utf-8")
    rel, code = LAST_LINE[language]
    return Headrace(str(tmp_path)).check_new_code(rel, code + (")\n" if closed else "\n"))


@pytest.mark.parametrize("language", list(LAST_LINE))
def test_the_same_call_closed_on_the_last_line_is_found(language, tmp_path):
    assert _found(_last_line(tmp_path, language, closed=True), language)


@pytest.mark.xfail(strict=True, reason="ledger row C09-20: an open call on the last line of a file, with nothing after "
                                       "the line in doubt, is neither found nor noted; parked for the design (the "
                                       "lead's ruling 3 after the look at k3-r4)")
@pytest.mark.parametrize("language", list(LAST_LINE))
def test_an_open_call_on_the_last_line_is_not_silent(language, tmp_path):
    result = _last_line(tmp_path, language, closed=False)
    assert _found(result, language) or _forbidden_notes(result, language) != []
