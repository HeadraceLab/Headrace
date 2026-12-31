"""A Rust statement longer than the limit of a statement is a cut, recorded and said (the designer's "a row to close
while here" under his answer 9 (c) of 2026-12-22: "A cut that leaves no record and says nothing is the silence :10
names; give it the same note form as the tree-expansion cut, even where no record is kept").

A use or extern crate statement whose text runs past 20,000 characters before its ; records nothing, as before; now the
reader keeps the record of its cut on the scan entry, as it keeps a use tree's past its budget (the row "rust
statements" of budgets.TABLE, with the one number of the row "rust use trees"), so the file's result and every result
that reads the scan's map name it, and the MCP tool check_project gives it once at the top of its answer."""
import pytest

from headrace import budgets
from headrace.budgets import over_budget_words
from headrace.result_notes import Cut
from headrace.visible import visible

CARGO = '[package]\nname = "probe"\nversion = "0.1.0"\n'
NAMES = ", ".join(f"helper_with_a_long_name_{index:05d}" for index in range(700))  # 21,698 characters


def _long() -> Cut:
    """The record of the cut (built when a test asks it: on a program without the row, the tests are red by what
    they assert, not at collection)"""
    return Cut(cause="budget", rule="rust statements", words=over_budget_words("rust statements", at=1),
               consequence="it records no import", checks=("dependency", "dependency_cycle"), file="src/m0.rs", at=1,
               limit=20000)


NOTE = "src/m0.rs: the statement at line 1 is longer than 20000 characters, the limit of a statement; it records no import"


def _project(root, statement):
    files = {"Cargo.toml": CARGO, "src/lib.rs": "pub mod m0;\npub mod m1;\n", "src/m0.rs": f"{statement}\npub fn f() {{}}\n",
             "src/m1.rs": "pub fn helper_with_a_long_name_00000() {}\n"}
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _guard(root):
    from headrace import Headrace
    return Headrace(str(root), language="rust")


def test_the_two_rows_have_one_number():
    assert budgets.limit("rust statements") == budgets.limit("rust use trees") == 20000


def test_a_use_statement_longer_than_the_limit_is_recorded_and_said(tmp_path):
    statement = f"use crate::m1::{{{NAMES}}};"
    assert len(statement) > 20000
    result = _guard(_project(tmp_path / "p", statement)).check_file("src/m0.rs")
    assert result.skipped_checks.count(NOTE) == 1, result.skipped_checks  # the silence, said
    assert result.skips == [_long()] and visible(_long().note()) == NOTE


def test_a_use_statement_within_the_limit_records_its_import_and_no_cut(tmp_path):
    """The twin: a statement of about 19,950 characters (blanks before its path, so that its tree expands to little)
    is read; no record, no line"""
    statement = "use" + " " * 19900 + "crate::m1::helper_with_a_long_name_00000;"
    guard = _guard(_project(tmp_path / "p", statement))
    result = guard.check_file("src/m0.rs")
    assert result.skips == [] and not any("the limit of a statement" in note for note in result.skipped_checks)
    assert any("helper_with_a_long_name_00000" in path for path in guard.project_map["imports"]["src/m0.rs"])


def test_the_same_statement_past_the_limit_is_recorded_whatever_its_tree(tmp_path):
    """Its tree would expand to little: the statement's own length is the cut, said in its own words"""
    statement = "use" + " " * 20100 + "crate::m1::helper_with_a_long_name_00000;"
    guard = _guard(_project(tmp_path / "p", statement))
    assert guard.check_file("src/m0.rs").skips == [_long()]
    assert not guard.project_map["imports"].get("src/m0.rs")


def test_an_extern_crate_statement_longer_than_the_limit_is_recorded(tmp_path):
    statement = "extern crate " + "a" * 20001 + ";"
    result = _guard(_project(tmp_path / "p", statement)).check_file("src/m0.rs")
    assert [(record.rule, record.file, record.at) for record in result.skips] == [("rust statements", "src/m0.rs", 1)]


def test_the_record_reaches_another_file_s_result_and_stands_once_at_the_top_of_check_project(tmp_path):
    from headrace.tools import get_all_tools
    root = _project(tmp_path / "p", f"use crate::m1::{{{NAMES}}};")
    assert _long() in _guard(root).check_file("src/m1.rs").skips  # the scan's map hands it to every check
    tool = next(tool for tool in get_all_tools() if tool.get_name() == "check_project")
    answer = tool.execute_tool(_guard(root), {"detail": "full"})
    assert [(record["rule"], record["file"], record["at"]) for record in answer["skips"]] == [
        ("rust statements", "src/m0.rs", 1)]
    entries = {entry["file"]: entry for entry in answer["files"]}
    assert [record["rule"] for record in entries["src/m0.rs"]["skips"]] == ["rust statements"]
    assert entries["src/m1.rs"]["skips"] == [] and entries["src/m1.rs"]["skips_at_top_count"] == 1


@pytest.mark.parametrize("statement", ["use crate::m1::{" + NAMES, "extern crate " + "a" * 20001])
def test_a_statement_that_never_ends_records_nothing_and_no_cut_as_before(tmp_path, statement):
    """No ; ends it: the reader records nothing, as before (no limit was reached: the statement is not one)"""
    result = _guard(_project(tmp_path / "p", statement)).check_file("src/m0.rs")
    assert not any(record.rule == "rust statements" for record in result.skips)
