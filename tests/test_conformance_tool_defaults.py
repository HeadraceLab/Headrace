"""The columns of the table of tool arguments that the answers depend on, each held to a run (stage S3, review
finding 2): the bytes of tools/list, the default of each row, the meaning of an empty string per path row, a call whose
arguments are no mapping, the defaults the descriptions name, the sentences of the export location rule (a direct call
with a wrong argument answers as the server: tests/test_tool_arguments_one_answer.py, A-6d)."""
import json
import re
from pathlib import Path

import pytest

from conformance import tool_arguments as listed
from conformance.tool_calls import TOOLS, call
from conformance.tools_list import FILE, REGENERATE, answer
from headrace import Headrace
from headrace.tools import argument_kinds as kinds
from headrace.tools.argument_kinds import (EMPTY_PATH, EXPORT_BASELINE, EXPORT_CACHE, EXPORT_ENFORCEMENT, EXPORT_EXTERNAL,
                                         EXPORT_JSON, EXPORT_UNDER, FALSY_ABSENT, FILE as FILE_KIND, NO_DEFAULT, PATH)
from headrace.tools.argument_resolver import argument_error, input_schema
from headrace.tools.argument_rows import BY_TOOL, ROWS, TOOL_BY_NAME
from headrace.tools.base import validate_arguments


def test_tools_list_is_the_committed_answer_byte_for_byte():
    assert answer() == FILE.read_text(encoding="utf-8"), f"tools/list changed; if on purpose, regenerate: {REGENERATE}"


def test_every_answer_to_an_unusable_value_is_the_committed_one(tmp_path):
    """The answers the cells state (each case, each unknown argument) are the committed ones, so a
    sentence the table states cannot change unnoticed"""
    from conformance import tool_answers
    found, committed = json.loads(tool_answers.serialised(tmp_path)), json.loads(
        tool_answers.FILE.read_text(encoding="utf-8"))
    changed = sorted(key for key in set(found) | set(committed) if found.get(key) != committed.get(key))
    assert changed == [], f"answers changed: {changed}; if on purpose, regenerate: {tool_answers.REGENERATE}"


def _project(base: Path) -> Headrace:
    for rel, text in listed.PROJECT.items():
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text, encoding="utf-8")
    return Headrace(str(base))


def _required(tool: str, but: str = "") -> dict:
    return {row.name: listed.good(tool, row.name) for row in BY_TOOL[tool] if row.required and row.name != but}


_TIMED = re.compile(r"time|_ms$|per_second|memory|summary$")


def _masked(value):
    """An answer with what a run measures masked (the benchmark's times)"""
    if isinstance(value, dict):
        return {k: "<m>" if _TIMED.search(str(k)) else _masked(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_masked(v) for v in value]
    return value


def _seen(found, base: Path) -> str:
    """An answer as text, masked, its project's path written <project>"""
    text = json.dumps(_masked(found), ensure_ascii=False, default=str)
    return text.replace(str(base.resolve()), "<project>").replace(str(base), "<project>")


def _sendable(value):
    return value.as_posix() if isinstance(value, Path) else value


# A required argument left out is refused in a direct call as through the server (A-6d), so its default is no answer;
# a default None is no value of the argument's type, which a direct call cannot give either (null is refused)
DEFAULTED = [row for row in ROWS if row.default is not NO_DEFAULT and row.default is not None and not row.required]


@pytest.mark.parametrize("row", DEFAULTED, ids=[row.key for row in DEFAULTED])
def test_an_absent_argument_is_answered_as_its_default_stated(row, tmp_path):
    """Without the optional argument and with the row's default given, the same answer: in a direct call, and through
    the server where the schema takes the default"""
    without = TOOLS[row.tool].execute(_project(tmp_path / "a"), _required(row.tool, row.name))
    stated = TOOLS[row.tool].execute(_project(tmp_path / "b"), {**_required(row.tool, row.name),
                                                                row.name: _sendable(row.default)})
    assert _seen(without, tmp_path / "a") == _seen(stated, tmp_path / "b")
    if not row.required:
        texts = [_seen(json.loads(call(_project(tmp_path / name), row.tool, args)[0]["result"]["content"][0]["text"]),
                       tmp_path / name)
                 for name, args in (("c", _required(row.tool)),
                                    ("d", {**_required(row.tool), row.name: _sendable(row.default)}))]
        assert texts[0] == texts[1]


EMPTIED = [row for row in ROWS if row.kind in (PATH, FILE_KIND)]


@pytest.mark.parametrize("row", EMPTIED, ids=[row.key for row in EMPTIED])
def test_an_empty_string_means_what_the_row_states(row, tmp_path):
    """"" is the default where the row takes a falsy value as absent or its default is "" (and the argument may be
    left out); elsewhere it is the empty path, refused as such (a tool error or the check's path violation)"""
    guard = _project(tmp_path)
    empty = json.loads(call(guard, row.tool, {**_required(row.tool), row.name: ""})[0]["result"]["content"][0]["text"])
    if row.absent == FALSY_ABSENT or (row.default == "" and not row.required):
        absent = json.loads(call(_project(tmp_path / "b"), row.tool, _required(row.tool, row.name))[0]["result"]
                            ["content"][0]["text"])
        assert empty == absent
    else:
        messages = [str(empty.get("error"))] + [v.get("message") for v in empty.get("violations") or []]
        assert EMPTY_PATH in messages, empty


def _expected_raise(tool: str, value):
    """What a call whose arguments are no mapping raises: the read of the tool's first row (by subscription for a
    required argument without a default, else with get; the default of a required argument says no more than that)"""
    first = BY_TOOL[tool][0]
    try:
        value[first.name] if first.required and first.default is NO_DEFAULT else value.get(first.name)
    except Exception as error:  # the expected exception
        return type(error), str(error)
    raise AssertionError("the read did not raise")


NOT_MAPPINGS = [(tool, value) for tool in listed.TOOL_NAMES for value in (None, [], "x")]


@pytest.mark.parametrize("tool,value", NOT_MAPPINGS, ids=[f"{tool}-{value!r}" for tool, value in NOT_MAPPINGS])
def test_a_direct_call_whose_arguments_are_no_mapping_answers_as_the_tools_read_them(tool, value, tmp_path):
    """Kept as before A-6d: the four tools whose Tool row says so answer with the argument error, the others raise what
    their first read raises"""
    guard = _project(tmp_path)
    if TOOL_BY_NAME[tool].refuses_no_mapping:
        assert TOOLS[tool].execute(guard, value) == argument_error(validate_arguments(input_schema(tool), value))
    elif not BY_TOOL[tool]:
        assert isinstance(TOOLS[tool].execute(guard, value), dict)
    else:
        kind, message = _expected_raise(tool, value)
        with pytest.raises(kind) as raised:
            TOOLS[tool].execute(guard, value)
        assert str(raised.value) == message


def _shown(value) -> str:
    return value if isinstance(value, str) else _sendable(value) if isinstance(value, Path) else json.dumps(value)


NAMED = [row for row in ROWS if "default" in row.description and row.default is not NO_DEFAULT]


@pytest.mark.parametrize("row", NAMED, ids=[row.key for row in NAMED])
def test_a_description_that_names_the_default_names_the_row_s(row):
    shown = re.escape(_shown(row.default))
    assert re.search(rf"default:? {shown}(\W|$)|\b{shown}\b[ a-z]{{0,8}}\((the )?default", row.description), row.key


def test_every_description_that_says_default_names_it():
    """A row whose description speaks of a default has one (NAMED takes them all)"""
    assert all(row.default is not NO_DEFAULT for row in ROWS if "default" in row.description)
    assert len(NAMED) >= 6


@pytest.mark.parametrize("sentence,value", [
    (EXPORT_BASELINE, ".headrace/baseline.json"), (EXPORT_UNDER, "out.json"), (EXPORT_JSON, ".headrace/x.txt"),
    (EXPORT_ENFORCEMENT, ".headrace/enforcement.json"), (EXPORT_CACHE, ".headrace/cache/x.json"),
    (EXPORT_EXTERNAL, ".headrace/external-graph.json")])
def test_each_sentence_of_the_export_location_rule_is_the_answer(sentence, value, tmp_path):
    response, _ = call(_project(tmp_path), "sync_export", {"output_path": value})
    assert json.loads(response["result"]["content"][0]["text"])["error"] == sentence.format(path=value)


# ---------- Where each answer is made (the column made_by) ----------

def _made_by_resolver(guard, row, value):
    from headrace.tools.argument_resolver import Unusable, resolve
    arguments = resolve(row.tool, guard, {**_required(row.tool, row.name), row.name: value})
    try:
        arguments.confined(row.name, value) if row.kind == "name or path" and "\x00" not in value \
            else arguments[row.name]
    except Unusable as unusable:
        return unusable.answer["error"]
    raise AssertionError("the resolver took the value")


def _made_by_graph_read(guard, row, value):
    from headrace.graph_json import GraphJsonReader
    reader = GraphJsonReader(str(Path(guard.project_path).resolve()))
    assert not reader.load(str(Path(guard.project_path).resolve() / value))
    return "graph.json does not exist" if reader.last_error_kind == "not_found" else "graph.json cannot be parsed"


def _made_by_enforcement(guard, row, value):
    from headrace.enforcement import EnforcementLayer
    return EnforcementLayer(guard.project_path, guard=guard).safe_write(value, "x = 1\n")["error"]


def _made_by_import(guard, row, value):
    from headrace.sync import DataSync
    return DataSync(str(guard.project_path)).import_graph_json(str(Path(guard.project_path).resolve() / value))[1].message


_SOURCES = {
    kinds.RESOLVER: _made_by_resolver,
    kinds.CORE_PATH: lambda guard, row, value: guard.normalize_path(value)[1].message,
    kinds.CORE_DIRECTORY: lambda guard, row, value: next(
        v.message for v in guard.check_new_code(value, "x = 1\n").violations if v.type == "path"),
    kinds.CORE_FILE: lambda guard, row, value: guard.check_file(value).violations[0].message,
    kinds.CORE_REFUSED: lambda guard, row, value: guard._checker._refused_name(
        value, guard.normalize_path(value)[0]).message,
    kinds.NAMING_SKIPS: lambda guard, row, value: guard.naming_skips("x = 1\n", value)[0],
    kinds.NAMING_CHECKED: lambda guard, row, value: '"violations_count": %d' % len(guard.check_naming("x = 1\n", value)),
    kinds.CORE_NOT_CHECKED: lambda guard, row, value: guard.check_new_code(value, "x = 1\n").summary,
    kinds.LEFT_OUT_MARK: lambda guard, row, value: guard._checker.left_out_mark(value)[1],
    kinds.DEPENDENCY_LAYERS: lambda guard, row, value: f'"source_layer": "{guard.dep_checker.layer_of(value)}"',
    kinds.GRAPH_READ: _made_by_graph_read,
    kinds.IMPORT_READ: _made_by_import,
    kinds.ENFORCEMENT: _made_by_enforcement,
}
MADE = [(row, case) for row in ROWS for case in row.cases if row.answer(case).made_by != kinds.SERVER]


def test_every_maker_of_a_cell_can_be_run():
    assert {row.answer(case).made_by for row, case in MADE} <= set(_SOURCES)


@pytest.mark.parametrize("row,case", MADE, ids=[f"{row.key}-{case}" for row, case in MADE])
def test_each_cell_s_answer_is_made_where_the_cell_says(row, case, tmp_path):
    """The code the cell's made_by names, run alone on the case's value, gives the text the tool answers with"""
    guard = _project(tmp_path / "project")
    outside = tmp_path / "outside" / "x.py"
    outside.parent.mkdir()
    outside.write_text("x = 1\n", encoding="utf-8")
    value = listed.unusable(row, case, str(outside))
    made = _SOURCES[row.answer(case).made_by](guard, row, value)
    found = json.loads(call(guard, row.tool, {**_required(row.tool), row.name: value})[0]["result"]["content"][0]["text"])
    assert made in str(found.get("error")) or made in json.dumps(found, ensure_ascii=False), (made, found)
