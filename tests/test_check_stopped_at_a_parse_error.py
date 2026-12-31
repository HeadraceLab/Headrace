"""A check that stops at a parse_error says, among its skipped_checks, that the checks that need the code's syntax were not
made: one line, made where the check stops, in every form of output (the lead's ruling P2 (y) of 2026-12-25 on the design of
the list that asks the check; the designer's rule of 2026-12-12: what is not used is "named in the result"). It is a line and
no finding: no score, go-ahead or exit status moves."""
import json

import pytest

import _lines_of_skipped_checks as table
from conformance.entry_calls import cli
from conformance.result_calls import DIRECTORY, ONE_FILE
from headrace import Headrace
from headrace.checkers.base import Unmeasured
from headrace.core_result_fields import BY_NAME, FILE, VERDICT

LINE = "all checks that need the code's syntax (not made: the code has a parse_error)"
BROKEN = "def (\n"
GO_MOD = {"go.mod": "module m\n"}
STOPPED = {
    "a syntax error": ("python", "src/a.py", BROKEN), "a heavy import": ("python", "src/a.py", "import " + ".".join("a" * 300) + "\n"),
    "a NUL": ("go", "a/a.go", table.GO_NUL), "a heavy import of Go": ("go", "a/a.go", table.HEAVY_GO),
    **{f"a heavy name, {name}": given for name, given in table.HEAVY.items()},
}


def _project(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    return root


@pytest.mark.parametrize("name", STOPPED)
def test_the_check_and_the_list_say_it_once(tmp_path, name):
    language, rel, code = STOPPED[name]
    root = _project(tmp_path, {rel: code})
    asked = lambda: Headrace(str(root), language=language)  # noqa: E731
    for result in (asked().check_file(rel), asked().check_new_code(rel.replace("/", "/new_", 1), code)):
        assert [v.type for v in result.violations][:1] == ["parse_error"] and result.go_ahead is False
        assert result.skipped_checks.count(LINE) == 1
        assert isinstance(next(note for note in result.skipped_checks if note == LINE), Unmeasured)
    assert asked().skipped_checks(rel, code).count(LINE) == 1


def test_bytes_that_do_not_decode_say_it(tmp_path):
    root = _project(tmp_path, {**GO_MOD, "a/a.go": b"package a\n\nvar A\xff = 1\n", "src/a.py": b"x = '\xff'\n"})
    guard = Headrace(str(root), language="go,python")
    for rel in ("a/a.go", "src/a.py"):
        result = guard.check_file(rel)
        assert result.violations[0].type == "parse_error" and result.skipped_checks.count(LINE) == 1, rel


@pytest.mark.parametrize("files, rel, code", [
    ({}, "src/a.py", "x = 1\n"),
    ({table.RULES: "exemptions:\n  - pattern: src/a.py\n    reason: why\n"}, "src/a.py", BROKEN),
    ({}, "a.md", BROKEN)], ids=["code that parses", "a file left out", "no language"])
def test_a_check_that_does_not_stop_there_has_no_such_line(tmp_path, files, rel, code):
    result = Headrace(str(_project(tmp_path, files)), language="python").check_new_code(rel, code)
    assert LINE not in result.skipped_checks


def test_a_file_over_the_cap_keeps_its_line_for_each_check(tmp_path, monkeypatch):
    table.STAND_INS[table.CAP](monkeypatch)
    result = Headrace(str(tmp_path), language="python").check_new_code("src/a.py", "def (\n" * 20)
    assert result.violations[0].type == "parse_error" and LINE not in result.skipped_checks
    assert len([note for note in result.skipped_checks if "over the cap of" in note]) > 5


def test_it_stands_after_the_language_s_notes_and_before_the_settings_not_read(tmp_path):
    root = _project(tmp_path, {table.RULES: "layers: []\nsizes: {}\n"})
    notes = Headrace(str(root), language="python").check_new_code("src/a.py", BROKEN).skipped_checks
    at = notes.index(LINE)
    assert notes[0] == "layer dependencies (no layers configured)" and 0 < at < len(notes) - 1
    assert "unknown top-level key 'sizes'" in notes[-1]


def test_neither_the_points_nor_the_words_of_the_verdict_have_it(tmp_path):
    result = Headrace(str(tmp_path), language="python").check_new_code("src/a.py", BROKEN)
    assert result.go_ahead is False and result.score_points["parse_error"] == 30
    assert result.risk_score == sum(result.score_points.values())
    assert LINE not in (result.block_reason or "") and LINE not in result.summary


@pytest.mark.parametrize("entry", [name for name in ONE_FILE if BY_NAME[(FILE, name)].kind == VERDICT])
def test_every_output_of_one_file_says_it(entry, tmp_path):
    root = _project(tmp_path, {table.RULES: "size: {}\n", "src/fine.py": BROKEN})
    output = ONE_FILE[entry](root, "src/fine.py", BROKEN)
    text = output if isinstance(output, str) else json.dumps(output, default=str)
    said = LINE  # pre-commit gives the notes of what could not be measured as a directory does
    if entry.startswith("cli.pre-commit"):
        said = "all checks that need the code's syntax (not made for 1 file with a parse_error: src/fine.py)"
    assert said in text.replace("&#x27;", "'").replace("&#39;", "'"), text[:2000]


@pytest.mark.parametrize("entry", list(DIRECTORY))
def test_a_directory_counts_and_names_the_files(entry, tmp_path):
    """One note for the directory, as for the code whose brackets do not close; each file's own entry keeps its line"""
    root = _project(tmp_path, {"src/a.py": BROKEN, "src/b.py": BROKEN, "src/c.py": "x = 1\n"})
    output = DIRECTORY[entry](root)
    if entry.startswith("mcp."):
        output = output["skipped_checks"]  # the top of the answer, not the line of a file's own entry
    text = output if isinstance(output, str) else json.dumps(output, default=str)
    text = text.replace("&#x27;", "'").replace("&#39;", "'")
    counted = "all checks that need the code's syntax (not made for 2 files with a parse_error: src/a.py, src/b.py)"
    assert counted in text, text[:3000]


def test_the_baseline_is_written_as_before_and_says_it(tmp_path):
    root = _project(tmp_path, {"src/a.py": BROKEN})
    code, out = cli(root, "baseline")
    assert "all checks that need the code's syntax (not made for 1 file with a parse_error: src/a.py)" in out, (code, out)
