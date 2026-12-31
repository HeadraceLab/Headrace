"""A record of the scan's map stands once at the top of an MCP answer (the designer's answer 9 (c) of 2026-12-22, with
his conditions; design K6, section 2.2, and the lead's ruling of its section 8, points 7 and 8).

In the MCP tool check_project (both forms), each entry of files gives its file's own records of cuts and their lines
(result_notes.of_the_file, the one judge), with skips_count, the number of every record of its file's result as on
main (the designer's condition on 10 (c): "the count tag is added first and kept"), skips_own_count, the number of its
own, and skips_at_top_count, the number of the
records of its result that stand at the top of the answer instead (a record of the scan's map: a use tree cut in
another file, a manifest refused); the top level gives every record once, with its file and its line, and its count.
The command line's JSON and SARIF, and an answer of one file, stay complete: every entry, every record ("leave the CLI
JSON complete"; rule 4 of 2026-12-12)."""
import json
import sys

import pytest

from headrace.budgets import over_budget_words
from headrace.result_notes import Cut
from headrace.visible import visible

IMPORTS = ["dependency", "dependency_cycle"]
_TREE = "::".join(f"segment_{i:03d}" for i in range(18)) + "::{" + ", ".join(f"leaf{i}" for i in range(150)) + "}"
CARGO = '[package]\nname = "a"\nversion = "0.1.0"\n'
RUST = {"Cargo.toml": CARGO, "src/lib.rs": f"pub fn f() {{}}\n\nuse {_TREE};\n", "src/other.rs": "pub fn g() {}\n"}
USE_TREE = Cut(cause="budget", rule="rust use trees", words=over_budget_words("rust use trees", at=3),
               consequence="it records no import, as a statement longer than that limit does", checks=tuple(IMPORTS),
               file="src/lib.rs", at=3, limit=20000)
# other.rs fails (an error of a custom pattern), so that the summary of check_project lists its entry
FAILING = ".headrace/rules.yaml", "forbidden_patterns:\n  custom:\n    - id: no-g\n      regex: 'fn g'\n      severity: error\n"


def _object(cut: Cut) -> dict:
    return {"cause": cut.cause, "rule": cut.rule, "words": cut.words, "consequence": cut.consequence,
            "checks": list(cut.checks), "file": cut.file, "source": cut.source, "covers": cut.covers, "at": cut.at,
            "limit": cut.limit, "measure": cut.measure, "note": visible(cut.note())}


def _tree(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _tool(name):
    from headrace.tools import get_all_tools
    return next(tool for tool in get_all_tools() if tool.get_name() == name)


def _check_project(root, detail):
    from headrace import Headrace
    return _tool("check_project").execute_tool(Headrace(str(root), language="rust"), {"detail": detail})


def _cli(root, monkeypatch, capsys, *args):
    from headrace.cli import main
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    main()
    return json.loads(capsys.readouterr().out)


@pytest.fixture
def rust(tmp_path):
    return _tree(tmp_path / "p", RUST)


def test_check_project_gives_a_record_of_another_file_once_at_the_top(rust):
    answer = _check_project(rust, "full")
    assert answer["skips"] == [_object(USE_TREE)] and answer["skips_count"] == 1
    assert (answer["skips"][0]["file"], answer["skips"][0]["at"]) == ("src/lib.rs", 3)  # the way to find the source
    assert answer["skipped_checks"].count(visible(USE_TREE.note())) == 1
    entries = {entry["file"]: entry for entry in answer["files"]}
    other = entries["src/other.rs"]
    assert other["skips"] == [] and other["skips_count"] == 1  # kept: the number main gives
    assert other["skips_own_count"] == 0 and other["skips_at_top_count"] == 1
    assert visible(USE_TREE.note()) not in other["skipped_checks"]
    assert "skips_omitted" not in other


def test_the_entry_of_the_file_whose_reading_made_the_cut_keeps_its_record(rust):
    """The twin of the test above: an entry keeps its file's own records and their lines"""
    entries = {entry["file"]: entry for entry in _check_project(rust, "full")["files"]}
    own = entries["src/lib.rs"]
    assert own["skips"] == [_object(USE_TREE)] and own["skips_count"] == 1 and own["skips_own_count"] == 1
    assert own["skips_at_top_count"] == 0
    assert own["skipped_checks"].count(visible(USE_TREE.note())) == 1


def test_every_entry_gives_the_count_after_its_own_records(rust):
    """The keys are added after the entry's records, their count and their bound: the records at the top, then the
    entry's own"""
    for entry in _check_project(rust, "full")["files"]:
        keys = list(entry)
        assert keys[keys.index("skips_count") + 1:keys.index("skips_count") + 3] == [
            "skips_at_top_count", "skips_own_count"], keys


def test_the_summary_s_failing_entry_gives_its_own_records_only(tmp_path):
    root = _tree(tmp_path / "p", {**RUST, FAILING[0]: FAILING[1]})
    answer = _check_project(root, "summary")
    assert answer["skips"] == [_object(USE_TREE)] and answer["skips_count"] == 1
    [entry] = answer["files"]
    assert entry["file"] == "src/other.rs" and entry["go_ahead"] is False
    assert entry["skips"] == [] and entry["skips_count"] == 1
    assert entry["skips_own_count"] == 0 and entry["skips_at_top_count"] == 1
    assert visible(USE_TREE.note()) not in entry["skipped_checks"]


def test_the_bound_of_an_entry_counts_its_own_records(tmp_path):
    """23 files, each with a use tree past its budget: every entry gives its one record and leaves 22 to the top, which
    lists the first 20 of 23, counted, with the bound in words"""
    from headrace.core_result_json import SKIPS_SHOWN
    count = SKIPS_SHOWN + 3
    files = {"Cargo.toml": CARGO, "src/lib.rs": "pub fn f() {}\n"}
    files.update({f"src/m{index:02d}.rs": f"pub fn f{index}() {{}}\n\nuse {_TREE};\n" for index in range(count)})
    answer = _check_project(_tree(tmp_path / "many", files), "full")
    assert len(answer["skips"]) == SKIPS_SHOWN and answer["skips_count"] == count and "skips_omitted" in answer
    entries = {entry["file"]: entry for entry in answer["files"]}
    assert (entries["src/lib.rs"]["skips"], entries["src/lib.rs"]["skips_count"], entries["src/lib.rs"]["skips_own_count"],
            entries["src/lib.rs"]["skips_at_top_count"]) == ([], count, 0, count)
    for index in range(count):
        entry = entries[f"src/m{index:02d}.rs"]
        assert [record["file"] for record in entry["skips"]] == [entry["file"]], entry["skips"]
        assert (entry["skips_count"], entry["skips_own_count"], entry["skips_at_top_count"]) == (count, 1, count - 1)
        assert "skips_omitted" not in entry


def test_the_entries_ask_the_one_judge(rust, monkeypatch):
    """Whose a record is, is judged by result_notes.of_the_file alone: each entry of check_project asks it"""
    from headrace import result_notes
    asked = []
    real = result_notes.of_the_file

    def judge(file, *arguments, **keywords):
        asked.append(file)
        return real(file, *arguments, **keywords)
    monkeypatch.setattr(result_notes, "of_the_file", judge)
    _check_project(rust, "full")
    assert {"src/lib.rs", "src/other.rs"} <= set(asked)


def test_the_command_line_s_json_report_and_sarif_stay_complete(rust, monkeypatch, capsys):
    record = _object(USE_TREE)
    check = _cli(rust, monkeypatch, capsys, "check", ".", "--format", "json")
    report = _cli(rust, monkeypatch, capsys, "report", ".", "--format", "json")
    sarif = _cli(rust, monkeypatch, capsys, "check", ".", "--format", "sarif")
    for entries in (check["files"], report["files"], sarif["runs"][0]["invocations"][0]["properties"]["files"]):
        other = {entry["file"]: entry for entry in entries}["src/other.rs"]
        assert other["skips"] == [record] and visible(USE_TREE.note()) in other["skipped_checks"]
        assert not {"skips_at_top_count", "skips_own_count", "skips_count"} & set(other)


@pytest.mark.parametrize("name, arguments", [("check_file", {"file_path": "src/other.rs"}),
                                             ("check_new_code", {"file_path": "src/other.rs",
                                                                 "code": RUST["src/other.rs"]})])
def test_an_answer_of_one_file_keeps_every_record(rust, name, arguments):
    from headrace import Headrace
    answer = _tool(name).execute_tool(Headrace(str(rust), language="rust"), arguments)
    assert answer["skips"] == [_object(USE_TREE)] and answer["skips_count"] == 1
    assert "skips_at_top_count" not in answer and "skips_own_count" not in answer


@pytest.mark.parametrize("detail", ["full", "summary"])
def test_an_entry_s_count_is_the_number_main_gives_and_the_counts_account_for_every_record(tmp_path, detail):
    """The designer's condition on his answer 10 (c): "the count tag is added first and kept".
    Each entry's skips_count is the number of the records of its file's result, the number main 653fe82e gives in that
    entry (by construction: the API's result of the same file); it is its own count plus the count at the top; the
    entry lists its own, at most 20, and the top every record once (counted there)"""
    from headrace import Headrace
    from headrace.core_result_json import SKIPS_SHOWN
    files = {"Cargo.toml": CARGO, "src/lib.rs": "pub fn f() {}\n", FAILING[0]: FAILING[1].replace("fn g", "fn ")}
    files.update({f"src/m{index:02d}.rs": f"pub fn f{index}() {{}}\n\nuse {_TREE};\n" for index in range(3)})
    files["src/m00.rs"] += "".join(f"\nuse {_TREE};\n" for _ in range(SKIPS_SHOWN))  # 21 records of its own
    root = _tree(tmp_path / "count", files)
    answer = _check_project(root, detail)
    assert answer["files"], answer  # every file fails, so the summary lists entries too
    for entry in answer["files"]:
        result = Headrace(str(root), language="rust").check_file(entry["file"])
        assert entry["skips_count"] == len(result.skips) == answer["skips_count"], entry["file"]
        assert entry["skips_count"] == entry["skips_own_count"] + entry["skips_at_top_count"], entry["file"]
        assert len(entry["skips"]) == min(entry["skips_own_count"], SKIPS_SHOWN)
        assert all(record["file"] == entry["file"] for record in entry["skips"])
        assert ("skips_omitted" in entry) == (entry["skips_own_count"] > SKIPS_SHOWN)
    assert {entry["file"]: entry["skips_own_count"] for entry in answer["files"] if entry["file"] != "src/lib.rs"} == {
        "src/m00.rs": SKIPS_SHOWN + 1, "src/m01.rs": 1, "src/m02.rs": 1}
