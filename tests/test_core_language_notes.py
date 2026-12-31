"""The notes of checks not made for a file's language and of the shapes of function the function length check does
not measure (ruling Q10 of the designer's reply of 2026-11-24, S0 facts B-9 and B-10).

(a) A result of a file whose language a check is not made for (unused imports for every language but Python, and
methods per class for Go, Rust and R) carries "methods per class and unused imports: not made for this language" (Go,
Rust, R) or "unused imports: not made for this language" (the seven languages of the class walk) in skipped_checks;
a directory result carries one entry per language with the count of its files. (b) A file that holds a JavaScript or
TypeScript class method, or a Swift computed property or operator function, carries a function length note naming
what it holds, and a file without one does not. The notes are generated from the table of languages
(language_checks), and the score, go-ahead, risk level, summary and exit code stay main's
(conformance/language_note_values.json)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from conformance.function_shapes import SHAPES
from conformance.language_note_projects import (DIRECTORIES, DIRECTORY_FILES, main_values, sample_project,
                                                shape_project, verdict, write)
from conformance.result_calls import ONE_FILE
from headrace import Headrace, tree_sitter_parser
from headrace.language_checks import CELLS, CHECK_NAMES, UNMEASURED_SHAPES
from headrace.language_table import ROW
from headrace.languages import LANGUAGE_NAMES
from headrace.skip_notes import FUNCTION_LENGTH_LABELS

SRC = Path(__file__).resolve().parent.parent / "src"
ENVIRONMENT = "tree-sitter" if tree_sitter_parser.get_tree_sitter_parser().is_available() else "no tree-sitter"
MAIN = main_values()[ENVIRONMENT]
# The ruling's words for every language but Python
RULING_WORDS = "methods per class and unused imports: not made for this language"
# The seven languages of the class walk, whose methods per class runs off by default (the stream class-methods-check)
SEVEN_WORDS = "unused imports: not made for this language"


def not_made(language: str) -> tuple:
    """The checks the table says are not made for the language, in the order of the checks"""
    return tuple(check for check in CHECK_NAMES if CELLS[(language, check)].engine is None)


def file_note(language: str) -> str:
    checks = not_made(language)
    return f"{' and '.join(checks)}: not made for this language" if checks else ""


def directory_note(language: str, files: int) -> str:
    return (f"{' and '.join(not_made(language))}: not made for {ROW[language].title} "
            f"({files} {'file' if files == 1 else 'files'})")


def shapes_note(language: str, shapes, files: int = 0) -> str:
    """The function length note of the shapes (in the order of the table) a file of the language holds; with files,
    the directory's note of that many files"""
    words = " and ".join(UNMEASURED_SHAPES[language][shape] for shape in UNMEASURED_SHAPES[language] if shape in shapes)
    where = f" in {files} {'file' if files == 1 else 'files'}" if files else ""
    return f"function length for {FUNCTION_LENGTH_LABELS[language]} ({words} are not measured{where})"


def _not_made_notes(notes) -> list:
    return [note for note in notes if ": not made for " in str(note)]


def _shape_notes(notes) -> list:
    return [note for note in notes if "are not measured" in str(note)]


# ---------- (a) the checks not made for a language ----------

def test_the_note_is_the_ruling_s_words_for_every_language_but_python():
    assert file_note("python") == ""
    assert {language: file_note(language) for language in LANGUAGE_NAMES if language != "python"} == {
        language: RULING_WORDS if language in ("go", "rust", "r") else SEVEN_WORDS
        for language in LANGUAGE_NAMES if language != "python"}


@pytest.fixture(scope="module")
def sample_results(tmp_path_factory):
    results = {}
    for language in LANGUAGE_NAMES:
        root, subject = sample_project(tmp_path_factory.mktemp(f"sample-{language}"), language)
        guard = Headrace(str(root))
        code = (root / subject).read_text(encoding="utf-8")
        results[language] = (guard.check_file(subject), guard.skipped_checks(subject, code))
    return results


@pytest.mark.parametrize("language", LANGUAGE_NAMES)
def test_a_file_of_each_language_carries_the_note_of_the_checks_not_made_for_it(language, sample_results):
    result, worked_out = sample_results[language]
    expected = [file_note(language)] if file_note(language) else []
    assert _not_made_notes(result.skipped_checks) == expected
    assert _not_made_notes(worked_out) == expected  # Headrace.skipped_checks, which safe_write gives
    assert verdict(result) == MAIN["samples"][language]


# ---------- (b) the shapes function length does not measure ----------

@pytest.fixture(scope="module")
def shape_results(tmp_path_factory):
    results = {}
    for language in LANGUAGE_NAMES:
        root = shape_project(tmp_path_factory.mktemp(f"shapes-{language}"), language)
        guard = Headrace(str(root))
        for name, shape in SHAPES[language].items():
            code = (root / shape.path).read_text(encoding="utf-8")
            results[(language, name)] = (guard.check_file(shape.path), guard.skipped_checks(shape.path, code))
    return results


@pytest.mark.parametrize("language,shape", [(language, shape) for language in LANGUAGE_NAMES
                                            for shape in SHAPES[language]])
def test_only_a_file_that_holds_an_unmeasured_shape_carries_its_note(language, shape, shape_results):
    result, worked_out = shape_results[(language, shape)]
    unmeasured = shape in UNMEASURED_SHAPES.get(language, {})
    expected = [shapes_note(language, {shape})] if unmeasured else []
    assert _shape_notes(result.skipped_checks) == expected
    assert _shape_notes(worked_out) == expected
    assert verdict(result) == MAIN["shapes"][language][shape]


def test_a_file_that_holds_both_swift_shapes_names_both(tmp_path):
    files = {"Package.swift": "// swift-tools-version:5.9\n",
             "Sources/App/B.swift": "struct B {\n    var raw: Int\n    var twice: Int {\n        return raw * 2\n    }\n"
                                    "    static func - (left: B, right: B) -> B {\n        return left\n    }\n}\n"}
    result = Headrace(str(write(tmp_path, files))).check_file("Sources/App/B.swift")
    assert _shape_notes(result.skipped_checks) == [
        "function length for Swift (computed properties and operator functions are not measured)"]


# ---------- a directory: one entry per language, the shapes counted ----------

def _cli(root: Path, *argv) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "headrace", *argv, "--no-baseline"], cwd=root, capture_output=True,
                          text=True, env={**os.environ, "PYTHONPATH": str(SRC)})


@pytest.fixture(scope="module")
def directory_runs(tmp_path_factory):
    runs = {}
    for name, files in DIRECTORIES.items():
        root = write(tmp_path_factory.mktemp(f"dir-{name}"), files)
        runs[name] = {"directory": _cli(root, "check", ".", "--format", "json"),
                      "file": _cli(root, "check", DIRECTORY_FILES[name], "--format", "json"),
                      "text": _cli(root, "check", ".")}
    return runs


def _languages_of(data) -> dict:
    """The number of checked files per language of a directory result's files"""
    from headrace.checkers.base import language_for_path
    counts: dict = {}
    for entry in data["files"]:
        language = language_for_path(entry["file"], LANGUAGE_NAMES)
        if language and entry.get("risk_level") != "not_checked":
            counts[language] = counts.get(language, 0) + 1
    return counts


@pytest.mark.parametrize("name", sorted(DIRECTORIES))
def test_a_directory_carries_one_entry_per_language_with_its_file_count(name, directory_runs):
    data = json.loads(directory_runs[name]["directory"].stdout)
    counts = _languages_of(data)
    assert counts and _not_made_notes(data["skipped_checks"]) == [
        directory_note(language, files) for language, files in counts.items()]
    for entry in data["files"]:  # each file keeps its own note
        if entry.get("risk_level") != "not_checked":
            assert len(_not_made_notes(entry["skipped_checks"])) == 1


def test_a_directory_counts_the_files_that_hold_the_shapes_per_language(directory_runs):
    javascript = json.loads(directory_runs["javascript"]["directory"].stdout)
    assert _shape_notes(javascript["skipped_checks"]) == [shapes_note("javascript", {"class method"}, files=1)]
    swift = json.loads(directory_runs["swift"]["directory"].stdout)
    assert _shape_notes(swift["skipped_checks"]) == [
        shapes_note("swift", {"computed property", "operator function"}, files=2)]
    assert "computed properties and operator functions are not measured in 2 files" in directory_runs["swift"]["text"].stdout


@pytest.mark.parametrize("name", sorted(DIRECTORIES))
def test_the_score_verdict_and_exit_code_of_a_directory_and_a_file_are_main_s(name, directory_runs):
    for kind in ("directory", "file"):
        done = directory_runs[name][kind]
        assert verdict(json.loads(done.stdout)) | {"exit": done.returncode} == MAIN["directories"][name][kind]


# ---------- every entry point that gives skipped_checks ----------

# The layouts of the single table of result fields (stage S1) whose skipped_checks are a file check's: all but
# check_naming's (the naming check's own notes) and check_dependency's (a pair of modules)
# (check_project gives a directory's merged notes, as check <dir> --format json, which tests/test_project_tools.py holds)
_OWN_NOTES = {"mcp.check_naming", "mcp.check_dependency", "cli.report", "mcp.check_project", "mcp.check_project.summary"}
STRUCTURED = ("api.check_file", "api.check_new_code", "api.check_bytes", "api.check_file_incremental", "api.auto_check",
              "api.check_before_write", "api.check_after_write", "api.safe_write", "cli.check.json", "cli.check.sarif", "cli.report.json", "mcp.check_file",
              "mcp.check_new_code", "mcp.pre_flight_check", "mcp.enforcement_check", "mcp.safe_write")
TEXT = ("cli.check.text", "cli.check.markdown")


def test_the_entry_points_are_every_layout_that_gives_a_file_s_skipped_checks():
    from headrace.core_result_layouts import LAYOUTS
    giving = {name.split(":")[0] for name, slots in LAYOUTS.items()
              if any(slot.split("@")[0] == "skipped_checks" for slot in slots)}
    assert giving - _OWN_NOTES <= set(STRUCTURED)


@pytest.mark.parametrize("entry", STRUCTURED + TEXT)
def test_every_entry_point_gives_both_notes(entry, tmp_path):
    files = {"package.json": "{}\n", ".headrace/rules.yaml": "test_presence:\n  enabled: false\n"}
    code = DIRECTORIES["javascript"]["src/holder.js"]
    root = write(tmp_path / "project", files)
    if not entry.endswith(("check_new_code", "pre_flight_check", "enforcement_check", "safe_write",
                           "check_before_write", "auto_check")):
        write(root, {"src/holder.js": code})
    found = ONE_FILE[entry](root, "src/holder.js", code)
    expected = (shapes_note("javascript", {"class method"}), file_note("javascript"))
    if entry in TEXT:
        assert all(note in found for note in expected), found
    else:
        notes = found["skipped_checks"]
        assert [note for note in expected if note in notes] == list(expected), notes


def test_the_notes_survive_a_round_trip_through_pickle():
    """A directory check of several processes carries the results back by pickle: the notes keep what the directory
    folds by"""
    import pickle
    from headrace.core_language_notes import not_made_note, shapes_note as made_shapes_note
    for note in (not_made_note("go"), made_shapes_note(DIRECTORIES["swift"]["Sources/App/P.swift"], "swift")):
        back = pickle.loads(pickle.dumps(note))
        assert back == note and type(back) is type(note) and vars(back) == vars(note)


# ---------- review of Q10: exemptions, generated files, order, the baseline ----------

_SWIFT_COMPUTED = DIRECTORIES["swift"]["Sources/App/P.swift"]
_EXEMPT = 'exemptions:\n  - pattern: "{pattern}"\n    reason: legacy\n    checks: [{checks}]\n'


@pytest.mark.parametrize("rel,code,marker", [
    ("src/holder.js", DIRECTORIES["javascript"]["src/holder.js"], {"package.json": "{}\n"}),
    ("Sources/App/P.swift", _SWIFT_COMPUTED, {"Package.swift": "// swift-tools-version:5.9\n"})])
@pytest.mark.parametrize("checks,expected", [
    ("size", SEVEN_WORDS),
    ("unused_import", None),  # methods per class is made (off by default) for JavaScript and Swift
    ("size, unused_import", None),
    ("naming", SEVEN_WORDS)])
def test_the_note_names_only_the_checks_the_file_is_not_exempt_from(rel, code, marker, checks, expected, tmp_path):
    """L2 of the review, the lead's choice: an exemption's sentence stands in place of the check's own notes, so the
    note names the checks not made that the file is not exempt from (none: no note); the check and
    Headrace.skipped_checks (what safe_write gives) list the same notes in the same order"""
    root = write(tmp_path, {**marker, rel: code, ".headrace/rules.yaml": _EXEMPT.format(pattern=rel, checks=checks)})
    guard = Headrace(str(root))
    notes = guard.check_file(rel).skipped_checks
    assert notes == guard.skipped_checks(rel, code)
    assert _not_made_notes(notes) == ([expected] if expected else [])


def test_a_directory_folds_the_notes_per_language_and_named_checks(tmp_path):
    """A file exempt from size names unused imports alone: its entry is apart from the files that name both (Go: the
    JavaScript files name unused imports alone since methods per class is made for them)"""
    root = write(tmp_path, {"go.mod": "module x\n", "a.go": "package x\n", "b.go": "package x\n",
                            ".headrace/rules.yaml": _EXEMPT.format(pattern="b.go", checks="size")})
    data = json.loads(_cli(root, "check", ".", "--format", "json").stdout)
    assert _not_made_notes(data["skipped_checks"]) == [
        "methods per class and unused imports: not made for Go (1 file)",
        "unused imports: not made for Go (1 file)"]


def test_a_directory_lists_the_languages_in_the_order_of_their_first_file(tmp_path):
    root = write(tmp_path, {"package.json": "{}\n", "src/a.ts": "let a = 1;\n", "src/b.js": "let b = 1;\n",
                            "src/c.ts": "let c = 1;\n"})
    data = json.loads(_cli(root, "check", ".", "--format", "json").stdout)
    assert [entry["file"] for entry in data["files"]][0] == "src/a.ts"
    assert _not_made_notes(data["skipped_checks"]) == [directory_note("typescript", 2),
                                                       directory_note("javascript", 1)]


def test_a_generated_swift_file_gets_no_shapes_note(tmp_path):
    rel, code = "Sources/App/Model.generated.swift", "// DO NOT EDIT\n" + _SWIFT_COMPUTED
    guard = Headrace(str(write(tmp_path, {"Package.swift": "// swift-tools-version:5.9\n", rel: code})))
    for notes in (guard.check_file(rel).skipped_checks, guard.skipped_checks(rel, code)):
        assert _shape_notes(notes) == [] and _not_made_notes(notes) == [file_note("swift")]


def test_the_notes_do_not_mark_a_file_as_not_fully_checked(tmp_path):
    """The baseline keeps a file's entries only where something of it could not be measured (cli_baseline.
    fully_checked); the notes of this ruling say nothing of the kind"""
    from headrace.cli_baseline import fully_checked
    root = write(tmp_path, {"package.json": "{}\n", "src/holder.js": DIRECTORIES["javascript"]["src/holder.js"]})
    result = Headrace(str(root)).check_file("src/holder.js")
    assert _not_made_notes(result.skipped_checks) and _shape_notes(result.skipped_checks)
    assert fully_checked(result)


def test_no_note_of_unmeasured_shapes_names_no_shape(monkeypatch):
    """Every state the tables of unmeasured shapes can express (the function length and nesting depth rows, each with
    every subset of the languages): every note names at least one shape, none reads "( are not measured)" (the
    second look of engine-matrix, L4). Mutant: the nesting note made with no shape left"""
    from itertools import chain, combinations
    from headrace import core_language_notes as notes
    from headrace.language_checks import UNMEASURED_BY_CHECK
    from test_core_language_matrix_runs import SHAPE_SAMPLES
    languages = sorted(UNMEASURED_SHAPES)
    subsets = list(chain.from_iterable(combinations(languages, size) for size in range(len(languages) + 1)))
    for check in ("function length", "nesting depth"):
        for subset in subsets:
            row = {language: tuple(UNMEASURED_SHAPES[language]) for language in subset}
            monkeypatch.setitem(UNMEASURED_BY_CHECK, check, row)
            for (language, _), (_, _, code) in SHAPE_SAMPLES.items():
                note = notes.shapes_note(code, language)
                made = notes.shape_notes(note, nesting=True) if note else []
                assert all(made_note.shapes and "( are" not in made_note for made_note in made), (check, subset, made)
