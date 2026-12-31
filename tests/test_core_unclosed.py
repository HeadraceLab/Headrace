"""AZL-31: every check that reads the code of a file whose brackets or quoting do not close says so in
skipped_checks, one note per check and language, in every entry point, folded for a directory; no new finding, no
change of a verdict, and nothing for code that reads cleanly. The samples are the conformance suite's (a finding of
every check), with one line of unreadable code before the long function."""
import json
import sys
from pathlib import Path

import pytest

from conformance.language_samples import RULES, SAMPLES
from conformance.tool_calls import call
from headrace import Headrace
from headrace.cli import main
from headrace.cli_baseline import fully_checked
from headrace.skip_notes import Unmeasured, unclosed_note

# The checks a note can name, with the words of the note and the violation types of their findings
CHECK_WORDS = {"naming": ("naming",), "layer dependencies": ("dependency",), "function length": ("size",),
               "duplicate detection": ("duplication",), "duplicate bodies": ("duplicate_content",),
               "forbidden patterns": ("pattern",), "test file check": ("test_presence",)}
LABELS = {"javascript": "JavaScript/TypeScript", "typescript": "JavaScript/TypeScript", "go": "Go", "java": "Java",
          "kotlin": "Kotlin", "rust": "Rust", "php": "PHP", "csharp": "C#", "swift": "Swift", "cpp": "C++", "r": "R"}
UNCLOSED_WORDS = ("do not close", "does not close")


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _broken(code: str, line: str = "(") -> str:
    """The subject with line put right before the long function's declaration"""
    lines = code.split("\n")
    at = next(i for i, text in enumerate(lines) if "unction" in text and ("Bad" in text or "bad_" in text or
                                                                          "BAD" in text))
    return "\n".join(lines[:at] + [line] + lines[at:])


# A dangerous call of each language, put before the custom pattern's line of the long function, with the import it
# needs (the dangerous-call recognizers read the structure; the custom pattern is a regex on the masked text)
DANGEROUS = {"javascript": ("eval(code);", None), "typescript": ("eval(code);", None),
             "go": ('exec.Command("sh", "-c", "x")', ('\t"fmt"\n', '\t"fmt"\n\t"os/exec"\n')),
             "java": ('Runtime.getRuntime().exec("ls");', None), "kotlin": ('Runtime.getRuntime().exec("ls")', None),
             "rust": ("libc::system(cmd);", None), "php": ("eval($code);", None),
             "csharp": ("Assembly.LoadFrom(path);", ("using System.Text;\n",
                                                     "using System.Text;\nusing System.Reflection;\n")),
             "swift": ("dlopen(path, 0)", None), "cpp": ("system(cmd);", None), "r": ("attach(df)", None)}


def _with_dangerous_call(code: str, language: str) -> str:
    call, imported = DANGEROUS[language]
    if imported:
        code = code.replace(imported[0], imported[1], 1)
    lines = code.split("\n")
    at = next(i for i, text in enumerate(lines) if "FORBIDDEN_MARKER" in text)
    indent = lines[at][:len(lines[at]) - len(lines[at].lstrip())]
    return "\n".join(lines[:at] + [indent + call] + lines[at:])


@pytest.fixture(scope="module")
def projects(tmp_path_factory):
    """language -> (guard, subject path, clean code): the conformance sample with dangerous calls on and one in the
    subject"""
    found = {}
    for language, sample in SAMPLES.items():
        if language == "python":
            continue
        rel = sample["subject"]
        code = _with_dangerous_call(sample["files"][rel], language)
        root = _write(tmp_path_factory.mktemp(language), {**sample["files"], rel: code})
        rules = RULES.format(language=language, views=sample["views"], repositories=sample["repositories"])
        _write(root, {".headrace/rules.yaml": rules.replace("forbidden_patterns:\n",
                                                          "forbidden_patterns:\n  dangerous_calls: true\n")})
        found[language] = (Headrace(str(root)), rel, code)
    return found


def _unclosed(notes) -> list:
    return [str(note) for note in notes if any(words in str(note) for words in UNCLOSED_WORDS)]


@pytest.mark.parametrize("language", list(LABELS))
def test_clean_code_gets_no_note(language, projects):
    guard, rel, code = projects[language]
    assert _unclosed(guard.check_new_code(rel, code).skipped_checks) == []
    assert _unclosed(guard.skipped_checks(rel, code)) == []
    # the notes of the rules every result carries: the sample's one custom pattern gives the general line of the
    # custom patterns (ledger row N-23), which naming_skips carries as it carries every such note
    assert guard.naming_skips(code, rel) == list(guard.not_read_notes)
    assert [note for note in guard.not_read_notes if note.startswith("forbidden_patterns.custom: ")] == [
        "forbidden_patterns.custom: 1 custom pattern passed the test for backtracking; it runs without a time limit "
        "(see the list of parts known not to be linear in docs/GUIDE.md's Known limitations)"]  # the look at rd3, its LOW


def test_the_note_names_the_check_the_language_and_the_line(projects):
    guard, rel, code = projects["rust"]
    broken = '"abc\n' + code
    result = guard.check_new_code(rel, broken)
    assert "naming for Rust (the code's quoting does not close after line 1)" in result.skipped_checks
    assert "layer dependencies for Rust (the code's quoting does not close after line 1)" in result.skipped_checks
    assert all(isinstance(note, Unmeasured) for note in result.skipped_checks if note in _unclosed([note]))
    assert unclosed_note("naming", "Rust", "brackets", 3) == \
        "naming for Rust (the code's brackets do not close after line 3)"


@pytest.mark.parametrize("language", list(LABELS))
def test_every_entry_point_says_the_same(language, projects, monkeypatch):
    """check_new_code, check_file (the file on disk), skipped_checks (its list) and the MCP tools give the
    same notes; naming_skips and the check_naming tool give the naming note"""
    guard, rel, code = projects[language]
    broken = _broken(code)
    expected = guard.check_new_code(rel, broken).skipped_checks
    assert guard.skipped_checks(rel, broken) == expected
    naming = [note for note in _unclosed(expected) if note.startswith("naming for ")] + list(guard.not_read_notes)
    assert guard.naming_skips(broken, rel) == naming
    response, _ = call(guard, "check_naming", {"code": broken, "file_path": rel})
    assert json.loads(response["result"]["content"][0]["text"])["skipped_checks"] == naming
    response, _ = call(guard, "check_new_code", {"code": broken, "file_path": rel})
    assert json.loads(response["result"]["content"][0]["text"])["skipped_checks"] == list(expected)
    path = Path(guard.project_path) / rel
    saved = path.read_text(encoding="utf-8")
    try:
        path.write_text(broken, encoding="utf-8")
        assert guard.check_file(rel).skipped_checks == expected
    finally:
        path.write_text(saved, encoding="utf-8")


def test_the_verdict_and_the_findings_do_not_change(projects):
    """The note is the only difference: the findings, the score and the go-ahead are those the checks give"""
    guard, rel, code = projects["rust"]
    result = guard.check_new_code(rel, _broken(code))
    assert {v.type for v in result.violations} <= {t for types in CHECK_WORDS.values() for t in types} | {"size"}
    assert result.risk_score == min(100, sum(result.score_points.values()))
    assert fully_checked(result) is False


def test_an_exempt_or_generated_check_gets_no_note(tmp_path):
    sample = SAMPLES["rust"]
    root = _write(tmp_path / "p", sample["files"])
    rules = RULES.format(language="rust", views=sample["views"], repositories=sample["repositories"])
    rules += "exemptions:\n  - pattern: 'src/views/**'\n    checks: [naming]\n    reason: legacy names\n"
    _write(root, {".headrace/rules.yaml": rules})
    guard, rel = Headrace(str(root)), sample["subject"]
    notes = guard.check_new_code(rel, _broken(sample["files"][rel])).skipped_checks
    assert not any(note.startswith("naming for ") for note in notes)
    assert any(note.startswith("layer dependencies for Rust (") for note in notes)
    generated = "// @generated by a tool. DO NOT EDIT.\n" + _broken(sample["files"][rel])
    notes = guard.check_new_code(rel, generated).skipped_checks
    assert not any(note.startswith(("naming for ", "function length for ", "test file check for "))
                   for note in notes)


def test_a_directory_folds_the_notes_per_check_and_language(tmp_path, monkeypatch, capsys):
    sample = SAMPLES["rust"]
    files = dict(sample["files"])
    files["src/views/bad_view.rs"] = _broken(files["src/views/bad_view.rs"])
    files["src/views/other_view.rs"] = '"abc\n' + files["src/views/other_view.rs"]
    root = _write(tmp_path / "p", files)
    _write(root, {".headrace/rules.yaml": RULES.format(language="rust", views=sample["views"],
                                                     repositories=sample["repositories"])})
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--no-baseline", "--format", "json"])
    main()
    skipped = json.loads(capsys.readouterr().out)["skipped_checks"]
    assert ("naming for Rust (the code's brackets or quoting do not close in 2 files: src/views/bad_view.rs, "
            "src/views/other_view.rs)") in skipped
    assert not any("after line" in note for note in skipped)


def test_no_note_when_nothing_follows_or_a_one_line_cut_leaves_no_function(projects):
    """Laravel's fixture of bad syntax (a closer that closes nothing on its last line) loses nothing: no note; a
    one-line string cut by its line break in a file without functions gives no function length note"""
    guard, _, _ = projects["php"]
    assert _unclosed(guard.check_new_code("src/Views/Fixture.php", "<?php\n\n); // bad syntax\n").skipped_checks) == []
    guard, rel, _ = projects["java"]
    code = 'package com.acme.views;\n\nclass Holder {\n    String s = "abc\n    int x = 1;\n}\n'
    assert not any(note.startswith(("function length for ", "duplicate bodies for "))
                   for note in _unclosed(guard.check_new_code(rel, code).skipped_checks))
