"""The record of a cut on every output (design K3, its third commit; the lead's rulings of section 7 and 10; the
designer's answer 10 (c) of 2026-12-20): `skips`, one object per record (the fields of result_notes.Cut in their
order, checks as a list, and note, the record's line among skipped_checks as visible writes it), in every answer
that has skipped_checks. The list is COMPLETE in the command line's JSON and SARIF and in the API, and BOUNDED in the
MCP answers, with a count added beside it (skips_count) and the bound stated in the answer (skips_omitted) when it
cuts the list. A directory's answer carries the union; each entry of its files in the command line's JSON and SARIF
every record of its file's result, and in the MCP tool check_project its file's own (the designer's answer 9 (c) of
2026-12-22: tests/test_map_records_once_in_mcp.py)."""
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


def _object(cut: Cut) -> dict:
    return {"cause": cut.cause, "rule": cut.rule, "words": cut.words, "consequence": cut.consequence,
            "checks": list(cut.checks), "file": cut.file, "source": cut.source, "covers": cut.covers, "at": cut.at,
            "limit": cut.limit, "measure": cut.measure, "note": visible(cut.note())}


def _tree(root, files):
    for rel, text in files.items():
        path = root / rel
        if text is None:
            path.mkdir(parents=True, exist_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    return root


def _cli(root, monkeypatch, capsys, *args):
    from headrace.cli import main
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    code = main()
    return code, capsys.readouterr().out


def _tool(name):
    from headrace.tools import get_all_tools
    return next(tool for tool in get_all_tools() if tool.get_name() == name)


def _once_each(answer):
    """Each record is in the answer's skipped_checks, by its note, exactly once"""
    for record in answer.get("skips") or ():
        assert answer["skipped_checks"].count(record["note"]) == 1, record["note"]


@pytest.fixture
def rust(tmp_path):
    return _tree(tmp_path / "p", RUST)


def test_the_api_s_result_holds_the_record(rust):
    from headrace import Headrace
    assert Headrace(str(rust), language="rust").check_file("src/lib.rs").skips == [USE_TREE]


def test_check_of_one_file_as_json_gives_the_record_once(rust, monkeypatch, capsys):
    code, out = _cli(rust, monkeypatch, capsys, "check", "src/lib.rs", "--format", "json")
    answer = json.loads(out)
    assert answer.get("skips") == [_object(USE_TREE)]
    _once_each(answer)
    assert "skips_count" not in answer and "skips_omitted" not in answer  # complete: no count, no bound


def test_check_of_the_project_as_json_gives_the_union_and_each_file_its_own(rust, monkeypatch, capsys):
    code, out = _cli(rust, monkeypatch, capsys, "check", ".", "--format", "json")
    answer = json.loads(out)
    assert answer.get("skips") == [_object(USE_TREE)]
    _once_each(answer)
    assert {entry["file"]: entry.get("skips") for entry in answer["files"]} == {
        "src/lib.rs": [_object(USE_TREE)], "src/other.rs": [_object(USE_TREE)]}


def test_report_as_json_gives_the_record(rust, monkeypatch, capsys):
    code, out = _cli(rust, monkeypatch, capsys, "report", "src/lib.rs", "--format", "json")
    assert json.loads(out).get("skips") == [_object(USE_TREE)]
    code, out = _cli(rust, monkeypatch, capsys, "report", ".", "--format", "json")
    answer = json.loads(out)
    assert answer.get("skips") == [_object(USE_TREE)]
    assert {entry["file"]: entry.get("skips") for entry in answer["files"]}["src/other.rs"] == [_object(USE_TREE)]


def test_sarif_carries_the_record_as_the_properties_of_its_notification(rust, monkeypatch, capsys):
    code, out = _cli(rust, monkeypatch, capsys, "check", "src/lib.rs", "--format", "sarif")
    invocation = json.loads(out)["runs"][0]["invocations"][0]
    record = {key: value for key, value in _object(USE_TREE).items() if key != "note"}
    assert [item.get("properties") for item in invocation["toolExecutionNotifications"]
            if item["message"]["text"] == USE_TREE.note()] == [record]
    assert "skips" not in invocation["properties"]  # placed on its notification, not copied into the properties


@pytest.mark.parametrize("name, arguments", [
    ("check_file", {"file_path": "src/lib.rs"}),
    ("check_new_code", {"file_path": "src/lib.rs", "code": RUST["src/lib.rs"]}),
    ("pre_flight_check", {"file_path": "src/lib.rs", "code": RUST["src/lib.rs"]}),
    ("enforcement_check", {"file_path": "src/lib.rs", "content": RUST["src/lib.rs"]}),
])
def test_every_mcp_check_of_one_file_gives_the_record_and_its_count(rust, name, arguments):
    from headrace import Headrace
    answer = _tool(name).execute_tool(Headrace(str(rust), language="rust"), arguments)
    assert answer.get("skips") == [_object(USE_TREE)] and answer.get("skips_count") == 1
    assert "skips_omitted" not in answer
    _once_each(answer)


def test_safe_write_gives_the_record_with_its_count_and_in_its_check(rust):
    from headrace import Headrace
    answer = _tool("safe_write").execute_tool(Headrace(str(rust), language="rust"),
                                              {"file_path": "src/other.rs", "content": "pub fn h() {}\n"})
    assert answer["action"] == "written", answer
    assert answer.get("skips") == [_object(USE_TREE)] and answer.get("skips_count") == 1
    assert answer["check"]["skips"] == [_object(USE_TREE)] and answer["check"]["skips_count"] == 1


def test_the_api_s_enforcement_and_write_answers_give_the_complete_list(rust):
    from headrace import Headrace
    from headrace.enforcement import get_enforcement
    layer = get_enforcement(str(rust), guard=Headrace(str(rust), language="rust"))
    assert layer.check_before_write("src/lib.rs", RUST["src/lib.rs"]).skips == [_object(USE_TREE)]
    written = layer.safe_write("src/other.rs", "pub fn h() {}\n")
    assert written["skips"] == [_object(USE_TREE)] and written["check"]["skips"] == [_object(USE_TREE)]
    assert written["check"]["skips_count"] == 1 and "skips_omitted" not in written["check"]  # complete, counted


@pytest.mark.parametrize("detail", ["full", "summary"])
def test_check_project_gives_the_union_and_its_count(rust, detail):
    from headrace import Headrace
    answer = _tool("check_project").execute_tool(Headrace(str(rust), language="rust"), {"detail": detail})
    assert answer.get("skips") == [_object(USE_TREE)] and answer.get("skips_count") == 1
    _once_each(answer)
    if detail == "full":  # each entry its own record, the other file's left to the top (answer 9 (c) of 2026-12-22)
        found = {entry["file"]: (entry.get("skips"), entry.get("skips_count"), entry.get("skips_own_count"),
                                 entry.get("skips_at_top_count"))
                 for entry in answer["files"] if entry["file"].endswith(".rs")}
        assert found == {"src/lib.rs": ([_object(USE_TREE)], 1, 1, 0), "src/other.rs": ([], 1, 0, 1)}


PLANTED = {"pyproject.toml": "", "src/views/CMakeCache.txt": "", "src/views/page.py": "x = 1\n"}
ROLE_NOTE = ("src/views/CMakeCache.txt: marks src/views as a CMake build tree, a directory the scan does not enter; no "
             "file under it is checked")


def test_check_naming_gives_the_records_of_its_call(tmp_path):
    """A call of the MCP server is a road (core_road): check_naming's answer names what that call's readers cut"""
    from headrace import Headrace
    from headrace.core_road import road
    guard = Headrace(str(_tree(tmp_path / "p", PLANTED)))
    with road():
        answer = _tool("check_naming").execute_tool(guard, {"file_path": "src/views/page.py", "code": "x = 1\n"})
    found = answer.get("skips") or ()
    assert [(record["cause"], record["covers"], record["source"], record["note"]) for record in found] == [
        ("role", "src/views", "src/views/CMakeCache.txt", ROLE_NOTE)]
    assert answer.get("skips_count") == 1
    _once_each(answer)


def test_a_manifest_not_read_is_a_record_of_its_own_with_the_manifest_as_its_source(tmp_path, monkeypatch, capsys):
    """The design's test 3: a file of a named kind not read (sub/Cargo.toml is a directory) is a not_read record"""
    root = _tree(tmp_path / "p", {"Cargo.toml": CARGO, "src/lib.rs": "pub fn f() {}\n", "sub/Cargo.toml": None,
                                  "sub/src/lib.rs": "pub fn g() {}\n"})
    code, out = _cli(root, monkeypatch, capsys, "check", "src/lib.rs", "--format", "json")
    answer = json.loads(out)
    assert len(answer.get("skips") or ()) == 1, answer.get("skips")
    [record] = answer.get("skips")
    assert (record["cause"], record["rule"], record["source"], record["file"], record["checks"]) == (
        "not_read", "cargo_manifest", "sub/Cargo.toml", "", IMPORTS)
    assert record["note"] == ("cannot read sub/Cargo.toml: not a regular file; its crates are not used to resolve Rust "
                              "imports")
    _once_each(answer)


# ---------- the MCP bound (the designer's answer 10 (c)): complete for a program, bounded and counted for an agent ----

def _many(tmp_path, count):
    files = {"Cargo.toml": CARGO, "src/lib.rs": "pub fn f() {}\n"}
    files.update({f"src/m{index:02d}.rs": f"pub fn f{index}() {{}}\n\nuse {_TREE};\n" for index in range(count)})
    return _tree(tmp_path / "many", files)


def test_mcp_answers_bound_the_list_count_every_record_and_state_the_bound(tmp_path, monkeypatch, capsys):
    from headrace import Headrace
    from headrace.core_result_json import SKIPS_SHOWN
    count = SKIPS_SHOWN + 3
    root = _many(tmp_path, count)
    code, out = _cli(root, monkeypatch, capsys, "check", "src/lib.rs", "--format", "json")
    complete = json.loads(out).get("skips") or []
    assert len(complete) == count
    answer = _tool("check_file").execute_tool(Headrace(str(root), language="rust"), {"file_path": "src/lib.rs"})
    assert answer.get("skips") == complete[:SKIPS_SHOWN] and answer.get("skips_count") == count
    assert answer.get("skips_omitted") == (f"skips lists the first {SKIPS_SHOWN} of {count} records and leaves out "
                                           f"the other {count - SKIPS_SHOWN}; check --format json and --format sarif "
                                           "give every one")
    whole = _tool("check_project").execute_tool(Headrace(str(root), language="rust"), {"detail": "summary"})
    assert len(whole.get("skips")) == SKIPS_SHOWN and whole.get("skips_count") == count and "skips_omitted" in whole


# ---------- the tables: every layout that places skipped_checks places skips ----------

def test_every_layout_that_places_skipped_checks_places_skips():
    from headrace.core_result_layouts import LAYOUTS, spliced
    missing = [name for name in LAYOUTS
               if any(slot.partition("@")[0] == "skipped_checks" for slot in spliced(name))
               and not any(slot.partition("@")[0] == "skips" for slot in spliced(name))]
    assert missing == []


# A result of one file with more records of its own than an MCP answer lists: what each layout's slots give of it
_MANY = 23


def _many_records():
    from types import SimpleNamespace
    records = [USE_TREE._replace(file="src/a.rs", at=line) for line in range(1, _MANY + 1)]
    return SimpleNamespace(file="src/a.rs", skipped_checks=[visible(record.note()) for record in records],
                           skips=records)


def test_every_mcp_layout_that_places_skips_bounds_it_and_counts_it():
    """The property, not a name: for a result of 23 records of its own file, each MCP layout's skips lists the first
    SKIPS_SHOWN, its count gives 23 and its bound is stated; the command line's and the API's layouts list all 23
    (but a write's, whose records are those of the check the write made, read from the answer's context)"""
    from headrace.core_result_json import SKIPS_SHOWN, value
    from headrace.core_result_layouts import ANSWERS, LAYOUTS, expanded
    source = _many_records()
    mcp = {layout for (scope, entry), layouts in ANSWERS.items() if entry.startswith("mcp.") for layout in layouts
           if layout.startswith("mcp.")}
    for name in sorted(mcp):
        slots = expanded(name)
        given = [slot for slot in slots if slot.partition("@")[0] == "skips"]
        if given:
            assert len(value(given[0], source, [])) == SKIPS_SHOWN, name
            counts = [slot for slot in slots if slot.partition("@")[0] == "skips_count"]
            assert counts and value(counts[0], source) == _MANY, name
            bounds = [slot for slot in slots if slot.partition("@")[0] == "skips_omitted"]
            assert bounds and str(SKIPS_SHOWN) in str(value(bounds[0], source, "")), name
    from_context = {"skips@write"}  # the records of the check a write made (core_result_layouts.VARIANTS)
    for name in sorted(layout for layout in LAYOUTS if layout.startswith(("cli.", "api."))):
        for slot in expanded(name):
            if slot.partition("@")[0] == "skips" and slot not in from_context:
                assert len(value(slot, source, [])) == _MANY, (name, slot)


@pytest.mark.parametrize("tool", ["check_file", "check_new_code", "pre_flight_check", "enforcement_check",
                                  "safe_write", "check_naming", "check_project"])
def test_the_schema_of_each_mcp_checking_tool_holds_skips_and_its_count(tool):
    from headrace.core_result_schema import result_schema
    properties = result_schema(tool)["properties"]
    assert "skips" in properties and "skips_count" in properties and "skips_omitted" in properties
    item = properties["skips"]["items"]["properties"]
    # an MCP answer leaves files out, the whole list of a record that counts cuts of the edges: a program's key (the
    # designer's letter 22 (c) of 2026-12-22; core_result_json.skips_shown)
    assert set(item) == set(Cut._fields) - {"files"} | {"note"}


def test_the_note_of_a_record_is_its_line_as_visible_writes_it():
    from types import SimpleNamespace
    from headrace.core_result_json import value
    cut = Cut(cause="budget", rule="r", words="a\x1bb", file="x\ny.rs")
    assert value("skips", SimpleNamespace(skips=[cut]))[0]["note"] == visible(cut.note()) != cut.note()


def test_a_data_tool_gives_the_records_of_its_call_bounded_and_counted(tmp_path):
    """The data tools (with_not_read_notes) give skips beside skipped_checks, as the MCP answers do"""
    from headrace import Headrace
    from headrace.core_road import road
    root = _tree(tmp_path / "p", {"Cargo.toml": CARGO, "src/lib.rs": "pub fn f() {}\n", "sub/Cargo.toml": None,
                                  "sub/src/lib.rs": "pub fn g() {}\n"})
    with road():
        answer = _tool("dependency_report").execute_tool(Headrace(str(root), language="rust"), {})
    found = answer.get("skips") or ()
    assert [(record["cause"], record["source"]) for record in found] == [("not_read", "sub/Cargo.toml")]
    assert answer.get("skips_count") == 1 and "skips_omitted" not in answer
    _once_each(answer)


def test_the_commit_time_cycle_step_says_a_cut_as_visible_writes_it(rust, monkeypatch):
    """skipped_checks and skips[].note are the same string for a name with a control character (the lead's ruling
    on point 8)"""
    from headrace import Headrace
    from headrace.cli_cycles import note_cut_edges
    guard = Headrace(str(rust), language="rust")
    result = guard.check_file("src/other.rs")
    monkeypatch.setattr(guard._checker, "cycle_step_runs", lambda families: True)  # the step ran for the file
    cut = Cut(cause="budget", rule="rust glob search", words="1 file (src/a\x1bb.rs)", checks=("dependency_cycle",))
    note_cut_edges(guard, result, [cut])
    assert visible(cut.note()) in result.skipped_checks and cut.note() not in result.skipped_checks
