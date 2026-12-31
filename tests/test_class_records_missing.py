"""Methods per class where the tree-sitter worker's answer carries no class records (ledger row C05a-7; design K3, line
R1): TSFileResult.from_answer gives None for a field the answer lacks, which a reader "must not take for a file without
classes" (tests/test_ts_class_report.py). The check was switched on, did not run, and said nothing; it now names itself
once, by the check of the file and in the list Headrace.skipped_checks gives, with its record, and the baseline keeps the
file's entries."""
import json
import sys
from types import SimpleNamespace

import pytest

from headrace import cli, tree_sitter_parser, ts_class_report
from headrace.skip_notes import Unmeasured
from headrace.ts_languages import TSFileResult

from class_methods_fixtures import SEVEN
from test_class_methods_check import GENERATED_NOTE, OFF_NOTE, TEST_NOTE, _class_notes, _classes, _path, _project
from test_class_methods_check import needs_tree_sitter

ON = "size:\n  max_class_methods: 20\n"
FILE = _path("typescript")
EXEMPT = ON + "exemptions:\n  - pattern: src/big.ts\n    reason: test\n    checks: [size]\n"


def _answer_with(monkeypatch, records):
    """The reader of the classes meets a worker whose answer holds records (None: does not carry the field); it needs
    no grammar, so these tests run without the extra too"""
    answer = {"language": "typescript"} if records is None else {"language": "typescript", "class_records": records}
    parser = SimpleNamespace(parse_file=lambda path, content: TSFileResult.from_answer(path, answer))
    monkeypatch.setattr(ts_class_report, "tree_sitter_parser", SimpleNamespace(
        get_tree_sitter_parser=lambda: parser, function_lengths_unavailable=lambda *given: None,
        LANGUAGE_MAP=tree_sitter_parser.LANGUAGE_MAP, GRAMMAR_MISSING=tree_sitter_parser.GRAMMAR_MISSING))
    monkeypatch.setattr(ts_class_report, "remembered_classes", lambda *given: None)


def _line(language):
    return (f"{_path(language)}: methods per class for {SEVEN[language][3]} (the tree-sitter worker's answer for this "
            "file names no classes)")


def _said(notes):
    return [str(note) for note in notes if "names no classes" in str(note)]


@pytest.mark.parametrize("language", sorted(SEVEN))
def test_the_check_and_its_preview_name_the_check_that_did_not_run(tmp_path, monkeypatch, language):
    rel, code = _path(language), SEVEN[language][2](25)
    guard = _project(tmp_path, ON, files={rel: code})
    _answer_with(monkeypatch, None)
    result = guard.check_file(rel)
    assert _classes(result) == [] and _said(result.skipped_checks) == [_line(language)]
    assert [(cut.cause, cut.rule, cut.checks, cut.file, cut.note()) for cut in result.skips
            if cut.cause == "step_not_run"] == [("step_not_run", "class records", ("size",), rel, _line(language))]
    assert all(isinstance(note, Unmeasured) for note in result.skipped_checks if "names no classes" in note)
    assert _said(guard.skipped_checks(rel, code)) == [_line(language)]
    assert _said(guard.check_new_code(rel, code + "\n").skipped_checks) == [_line(language)]


def test_a_directory_s_json_holds_the_line_and_the_record_once(tmp_path, monkeypatch, capsys):
    _project(tmp_path, ON, files={FILE: SEVEN["typescript"][2](25)})
    _answer_with(monkeypatch, None)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--format", "json"])
    cli.main()
    answer = json.loads(capsys.readouterr().out)
    [entry] = [entry for entry in answer["files"] if entry["file"] == FILE]
    for part in (answer, entry):
        assert _said(part["skipped_checks"]) == [_line("typescript")]
        assert [record["note"] for record in part["skips"] if record["rule"] == "class records"] == [
            _line("typescript")]


# ---------- the twins ----------

def test_an_answer_that_names_no_class_in_an_empty_list_is_read(tmp_path, monkeypatch):
    guard = _project(tmp_path, ON, files={FILE: "export const a = 1;\n"})
    _answer_with(monkeypatch, [])
    assert _class_notes(guard.check_file(FILE)) == [] and _said(guard.check_file(FILE).skipped_checks) == []


@needs_tree_sitter
def test_records_given_make_the_finding_of_before(tmp_path):
    guard = _project(tmp_path, ON, files={FILE: SEVEN["typescript"][2](25)})
    result = guard.check_file(FILE)
    assert len(_classes(result)) == 1 and _said(result.skipped_checks) == []


@pytest.mark.parametrize("rules, rel, code, note", [
    ("", FILE, SEVEN["typescript"][2](25), OFF_NOTE),
    (ON, "src/big.test.ts", SEVEN["typescript"][2](25), TEST_NOTE),
    (ON, "src/Big.g.cs", SEVEN["csharp"][2](25), GENERATED_NOTE)], ids=["off", "test", "generated"])
def test_a_check_that_was_not_to_run_keeps_its_own_note(tmp_path, monkeypatch, rules, rel, code, note):
    guard = _project(tmp_path, rules, files={rel: code})
    _answer_with(monkeypatch, None)
    for notes in (guard.check_file(rel).skipped_checks, guard.skipped_checks(rel, code)):
        assert _said(notes) == [] and note in notes


def test_a_file_exempt_from_size_names_neither_the_line_nor_the_record(tmp_path, monkeypatch):
    code = SEVEN["typescript"][2](25)
    guard = _project(tmp_path, EXEMPT, files={FILE: code})
    _answer_with(monkeypatch, None)
    result = guard.check_file(FILE)
    assert _said(result.skipped_checks) == [] and not [cut for cut in result.skips if cut.rule == "class records"]
    assert _said(guard.skipped_checks(FILE, code)) == []


@needs_tree_sitter
def test_the_baseline_keeps_the_entries_of_a_file_whose_check_did_not_run(tmp_path, monkeypatch, capsys):
    def command(*argv):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(sys, "argv", ["headrace", *argv])
        assert cli.main() == 0, capsys.readouterr()
        return json.loads((tmp_path / ".headrace" / "baseline.json").read_text(encoding="utf-8"))["findings"]
    _project(tmp_path, ON, files={FILE: SEVEN["typescript"][2](25)})
    before = command("baseline")
    assert [entry["type"] for entry in before if entry["file"] == FILE].count("size") == 1
    _answer_with(monkeypatch, None)
    assert command("baseline", "--update") == before
