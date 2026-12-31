"""The functions tree-sitter could not read, for a directory check (wish W11, rulings B4-B5): the notes of such
functions carry their number; in the result of a directory the notes of this kind are merged per check and language
into one counted note ("function length for PHP (tree-sitter could not read 3 functions in 2 files)") in place of the
per-file wording, while each file's own result (also inside files) keeps its note; and the JSON result carries
unmeasured_functions {"total", "files", "by_language"}, counting each function once, absent when there is none.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import json
import pickle
import sys
from pathlib import Path

import pytest

from headrace import cli, tree_sitter_parser
from headrace.skip_notes import UnreadNote, content_tree_sitter_skip, function_length_skip

BAD = "    $x = 1 +* 2;\n    $y = 3 +* 4;\n"
TWO = ("<?php\nfunction good() {\n    return 1;\n}\nfunction bad() {\n" + BAD + "}\nfunction worse() {\n" + BAD
       + "}\nfunction after() {\n    return 3;\n}\n")
ONE = "<?php\nfunction good2() {\n    return 1;\n}\nfunction bad2() {\n" + BAD + "}\n"
CLEAN = "<?php\nfunction clean() {\n    return 1;\n}\n"
PROJECT = {"composer.json": "{}\n", "src/Two.php": TWO, "src/One.php": ONE, "src/Clean.php": CLEAN}
LENGTH = "function length for PHP (tree-sitter could not read 3 functions in 2 files)"
BODIES = "duplicate bodies for PHP (tree-sitter could not read 3 functions in 2 files)"


@pytest.fixture
def php_grammar(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_php")
    if "php" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for PHP cannot be loaded")


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def test_the_notes_carry_their_number():
    """Both notes of unreadable functions carry check, language label and number, and stay equal to their text.
    Mutant: the duplicate-bodies note made from the plain text"""
    length = function_length_skip("PHP", tree_sitter_parser.UNREADABLE, 2)
    bodies = content_tree_sitter_skip("PHP", tree_sitter_parser.UNREADABLE, 2)
    assert length == "function length for PHP (tree-sitter could not read 2 functions of this file)"
    assert bodies == "duplicate bodies for PHP (tree-sitter could not read 2 functions of this file)"
    assert (length.check, length.label, length.count) == ("function length", "PHP", 2)
    assert (bodies.check, bodies.label, bodies.count) == ("duplicate bodies", "PHP", 2)
    assert not isinstance(function_length_skip("PHP", tree_sitter_parser.TIMED_OUT), UnreadNote)
    copy = pickle.loads(pickle.dumps(bodies))
    assert copy == bodies and (copy.check, copy.label, copy.count) == ("duplicate bodies", "PHP", 2)


def test_the_directory_merges_the_notes_into_counted_ones(tmp_path, monkeypatch, capsys, php_grammar):
    """One counted note per check and language, in place of the per-file notes, in the order of the first. Mutant:
    the notes listed as before"""
    root = _write(tmp_path, PROJECT)
    _, out = _run(monkeypatch, capsys, "check", str(root))
    skipped = [line for line in out.splitlines() if line.startswith("Skipped: ")]
    assert f"Skipped: {LENGTH}" in skipped and f"Skipped: {BODIES}" in skipped
    assert skipped.index(f"Skipped: {LENGTH}") + 1 == skipped.index(f"Skipped: {BODIES}")
    assert not any("of this file" in line for line in skipped)


def test_the_files_keep_their_own_notes(tmp_path, monkeypatch, capsys, php_grammar):
    """In the JSON output the directory's skipped_checks holds the counted notes, each entry of files its own.
    Mutant: the merged notes put into the files' results as well"""
    root = _write(tmp_path, PROJECT)
    _, out = _run(monkeypatch, capsys, "check", str(root), "--format", "json")
    data = json.loads(out)
    assert LENGTH in data["skipped_checks"] and BODIES in data["skipped_checks"]
    notes = {entry["file"]: entry["skipped_checks"] for entry in data["files"]}
    assert "function length for PHP (tree-sitter could not read 2 functions of this file)" in notes["src/Two.php"]
    assert "duplicate bodies for PHP (tree-sitter could not read 1 function of this file)" in notes["src/One.php"]


def test_a_single_file_keeps_its_note(tmp_path, monkeypatch, capsys, php_grammar):
    """check of one file prints the per-file wording. Mutant: the merge applied to a single file's result"""
    root = _write(tmp_path, PROJECT)
    _, out = _run(monkeypatch, capsys, "check", str(root / "src" / "One.php"))
    assert "Skipped: function length for PHP (tree-sitter could not read 1 function of this file)" in out.splitlines()


def test_one_file_with_one_function_reads_in_the_singular(tmp_path, monkeypatch, capsys, php_grammar):
    """Mutant: the plural always"""
    root = _write(tmp_path, {"composer.json": "{}\n", "src/One.php": ONE, "src/Clean.php": CLEAN})
    _, out = _run(monkeypatch, capsys, "check", str(root))
    assert ("Skipped: function length for PHP (tree-sitter could not read 1 function in 1 file)"
            in out.splitlines())


def test_the_json_counts_each_function_once(tmp_path, monkeypatch, capsys, php_grammar):
    """unmeasured_functions counts the three functions once, although two notes speak of each. Mutant: the numbers
    of both notes added up"""
    root = _write(tmp_path, PROJECT)
    _, out = _run(monkeypatch, capsys, "check", str(root), "--format", "json")
    assert json.loads(out)["unmeasured_functions"] == {"total": 3, "files": 2, "by_language": {"PHP": 3}}


def test_the_count_holds_when_one_note_is_missing(tmp_path, monkeypatch, capsys, php_grammar):
    """With the duplicate-body check off, the function length notes alone give the count. Mutant: only the
    duplicate-bodies notes read"""
    root = _write(tmp_path, {**PROJECT, ".headrace/rules.yaml": "duplication:\n  content:\n    enabled: false\n"})
    _, out = _run(monkeypatch, capsys, "check", str(root), "--format", "json")
    data = json.loads(out)
    assert not any(note.startswith("duplicate bodies") for note in data["skipped_checks"])
    assert data["unmeasured_functions"] == {"total": 3, "files": 2, "by_language": {"PHP": 3}}


def test_no_key_without_unmeasured_functions(tmp_path, monkeypatch, capsys, php_grammar):
    """Mutant: the key always present"""
    root = _write(tmp_path, {"composer.json": "{}\n", "src/Clean.php": CLEAN})
    _, out = _run(monkeypatch, capsys, "check", str(root), "--format", "json")
    assert "unmeasured_functions" not in json.loads(out)


def test_a_second_run_gives_the_same_counts(tmp_path, monkeypatch, capsys, php_grammar):
    """The scan caches of the first run change nothing: no scan entry carries the number. Mutant: none needed (the
    counts come from the checks)"""
    root = _write(tmp_path, PROJECT)
    first = _run(monkeypatch, capsys, "check", str(root), "--format", "json")[1]
    second = _run(monkeypatch, capsys, "check", str(root), "--format", "json")[1]
    assert json.loads(first)["unmeasured_functions"] == json.loads(second)["unmeasured_functions"]
    assert json.loads(first)["skipped_checks"] == json.loads(second)["skipped_checks"]
