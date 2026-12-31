"""The conformance tests of the tool arguments (stage S0, brief b), generated from the program's table of tool
arguments (headrace.tools.argument_rows, read through tests/conformance/tool_arguments.py; stage S3).

Demands (the plan's conformance suite, "for each tool argument"), stated by kind since Q6 (the designer's answer of
2026-11-24, the lead's rulings of 2026-11-25): an unusable value gets an answer in the tool's own form, never a
traceback or a protocol error (each case of each row, called through the server, mcp_server._handle_tool_call, and
directly, Tool.execute, to see that no exception escapes): a value the schema rules out is refused, and a path by the
kind of its tool and of the argument (demanded): a verdict tool answers in its own result with the path violation, a
data tool with a tool error, each with one sentence per kind of error ("path is outside the project directory:
<path>", "invalid path: <reason>" for a NUL character and a name the file system refuses, "path is a directory, not a
file: <path>"); a language name is never refused; a path no project language reads reads as not checked, never as a
pass. The input schema a tool declares agrees with what the tool accepts (each declared argument is read, each read
argument is declared, the choices are those the program takes). Each case is answered in the form and with the
sentence its cell states. tests/test_tool_path_nul.py is the sweep this list extends: its seventeen path parameters
are the rows of kinds project path, project file and name or path.
Where today's program does not do what a demand says, the case is a named exception (EXCEPTIONS), derived from the
row's cell, with the cell's fact as the reason: since Q6 the eight cells of 7.1-3 (check_file's two file findings,
safe_write's refusal form, check_dependency.target's NUL sentence); nothing is repaired here."""
import ast
import io
import json
import re
import sys
from pathlib import Path

import pytest

from conformance import tool_arguments as listed
from conformance.tool_calls import TOOLS, call
from headrace import Headrace, mcp_server
from headrace.tools import get_all_tools

OUTSIDE_MESSAGE = "path is outside the project directory: "

# ---------- The demands by kind, and the named exceptions derived from the cells ----------

_CONFINING = (listed.OUTSIDE_RELATIVE, listed.OUTSIDE_ABSOLUTE, listed.NUL, listed.REFUSED_NAME)
_INVALID = (listed.NUL, listed.REFUSED_NAME)  # the cases answered "invalid path: <reason>"
_PATH_CASES = _CONFINING + (listed.DIRECTORY, listed.NO_LANGUAGE)


def demanded(row, case):
    """(the forms the demands take, the sentence they ask or None) for a case of a row"""
    if row.kind not in listed.PATH_KINDS or case not in _PATH_CASES:
        return listed.REFUSALS, None
    if case == listed.NO_LANGUAGE:  # never a pass: not checked, or refused
        return (listed.NOT_CHECKED,) + listed.REFUSALS, None
    if row.path_kind == listed.LANGUAGE_NAME:  # a name, never refused
        return ((listed.NOT_CHECKED,) if case == listed.DIRECTORY else (listed.ACCEPTED,)), None
    verdict = listed.TOOL_BY_NAME[row.tool].kind == listed.VERDICT
    forms = (listed.PATH_VIOLATION,) if verdict else (listed.TOOL_ERROR,)
    if case == listed.DIRECTORY:  # a data file's reader says it in its own words
        return forms, None if row.path_kind == listed.DATA_FILE else listed.A_DIRECTORY
    return forms, listed.INVALID_PATH if case in _INVALID else listed.OUTSIDE


def _exceptions() -> dict:
    found = {}
    for row in listed.ROWS:
        for case in row.cases:
            cell, (forms, sentence) = row.answer(case), demanded(row, case)
            if cell.form not in forms:
                found[("form", row.key, case)] = cell.fact
            if sentence is not None and cell.sentence != sentence:
                found[("sentence", row.key, case)] = cell.fact
    return found


# EXCEPTIONS derives its strict expected failures from the facts of the cells of src/headrace/tools/argument_rows.py
# (ROWS) that are not answered as demanded; an entry is added only by the lead, with a reason, seen by an independent
# look (L2), and is written there.
EXCEPTIONS = _exceptions()


def _param(key, *values, id=None):
    marks = [pytest.mark.xfail(strict=True, reason=EXCEPTIONS[key])] if key in EXCEPTIONS else []
    return pytest.param(*values, id=id, marks=marks)


# ---------- Calling a tool ----------

@pytest.fixture(scope="module")
def trial(tmp_path_factory):
    """The trial project and a file outside it (absolute path)"""
    base = tmp_path_factory.mktemp("arguments")
    for rel, text in listed.PROJECT.items():
        path = base / "project" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    outside = base / "outside" / "x.py"
    outside.parent.mkdir()
    outside.write_text("x = 1\n", encoding="utf-8")
    return Headrace(str(base / "project")), str(outside)


def _good_args(tool: str) -> dict:
    schema = TOOLS[tool].get_schema()["inputSchema"]
    return {name: listed.good(tool, name) for name in schema.get("required") or []}


def form(response) -> str:
    """How an answer reads (tool_arguments.ARGUMENT_ERROR, TOOL_ERROR, PATH_VIOLATION, NOT_CHECKED or ACCEPTED)"""
    result = response["result"]
    answer = json.loads(result["content"][0]["text"])
    if result["isError"]:
        return listed.ARGUMENT_ERROR if str(answer.get("error", "")).startswith("invalid arguments:") \
            else listed.TOOL_ERROR
    violations = answer.get("violations") or []
    if any(isinstance(v, dict) and v.get("type") in ("path", "file") for v in violations):
        return listed.PATH_VIOLATION
    return listed.NOT_CHECKED if answer.get("risk_level") == "not_checked" else listed.ACCEPTED


@pytest.fixture(scope="module")
def answers(trial):
    """(row key, case) -> (response, escaped), each case called once"""
    found = {}

    def answer(row, case):
        if (row.key, case) not in found:
            found[(row.key, case)] = call(trial[0], row.tool, _case_args(row, case, trial[1]))
        return found[(row.key, case)]
    return answer


def _case_args(row, case, outside) -> dict:
    args = {**_good_args(row.tool), row.name: listed.good(row.tool, row.name)}
    if case == listed.MISSING:
        del args[row.name]
    else:
        args[row.name] = listed.unusable(row, case, outside)
    return args


# ---------- An unusable value gets an answer in the tool's own error form ----------

CASES = [(row, case) for row in listed.ROWS for case in row.cases]


@pytest.mark.parametrize("row,case", [_param(("form", row.key, case), row, case, id=f"{row.key}-{case}")
                                      for row, case in CASES])
def test_an_unusable_value_is_answered_in_the_form_its_kind_demands(row, case, answers):
    response, escaped = answers(row, case)
    assert "error" not in response, response  # no protocol error
    assert escaped is None, repr(escaped)  # no exception the server would answer as "<Type>: <message>"
    assert form(response) in demanded(row, case)[0]


@pytest.mark.parametrize("row,case", [pytest.param(row, case, id=f"{row.key}-{case}") for row, case in CASES])
def test_the_answer_today_is_the_one_the_list_states(row, case, answers):
    response, _ = answers(row, case)
    assert form(response) == listed.answered_today(row, case)


def _pattern(sentence: str, value=None, name=None) -> str:
    """A cell's sentence as a pattern: {path} the value as given, {name} the argument, any other placeholder any text,
    the rest as written"""
    text = re.escape(sentence)
    if value is not None:
        text = text.replace(re.escape("{path}"), re.escape(str(value)))
    if name is not None:
        text = text.replace(re.escape("{name}"), re.escape(name))
    return re.sub(r"\\\{[a-z]+\\\}", ".+", text)  # an escaped placeholder, \{x\}


@pytest.mark.parametrize("row,case", [pytest.param(row, case, id=f"{row.key}-{case}") for row, case in CASES])
def test_the_sentence_today_is_the_one_the_cell_states(row, case, trial, answers):
    """Each answer reads as its cell says, the template matched whole: the server's argument error for the argument,
    the tool error's sentence, the message of the check's path violation; an accepted answer holds the cell's text"""
    response, _ = answers(row, case)
    cell, value = row.answer(case), listed.unusable(row, case, trial[1])
    answer = json.loads(response["result"]["content"][0]["text"])
    if cell.form == listed.ARGUMENT_ERROR:
        assert re.fullmatch(_pattern(cell.sentence, name=row.name), answer["error"]), (cell, answer)
    elif cell.form == listed.TOOL_ERROR:
        assert re.fullmatch(_pattern(cell.sentence, value), answer["error"]), (cell, answer)
    elif cell.form == listed.PATH_VIOLATION:
        violations = answer["violations"]
        assert any(re.fullmatch(_pattern(cell.sentence, value), v["message"]) for v in violations), (cell, violations)
    else:
        assert cell.sentence in json.dumps(answer, ensure_ascii=False), (cell, answer)


def test_a_cell_has_a_fact_exactly_when_it_is_a_named_exception():
    """The fact of a cell is the reason of its exception: no exception without one, no fact left on a cell that the
    demands accept"""
    with_fact = {(row.key, case) for row in listed.ROWS for case in row.cases if row.answer(case).fact}
    assert with_fact == {(key, case) for _, key, case in EXCEPTIONS}
    assert all(EXCEPTIONS.values())


@pytest.mark.parametrize("tool", listed.TOOL_NAMES)
def test_an_unknown_argument_is_an_argument_error(tool, trial):
    response, escaped = call(trial[0], tool, {**_good_args(tool), "zz_unknown": 1})
    assert escaped is None and form(response) == listed.ARGUMENT_ERROR


# ---------- Every path argument is answered with one sentence per kind of error ----------

PATH_CASES = [(row, case) for row in listed.ROWS for case in row.cases if demanded(row, case)[1] is not None]


@pytest.mark.parametrize("row,case", [_param(("sentence", row.key, case), row, case, id=f"{row.key}-{case}")
                                      for row, case in PATH_CASES])
def test_every_path_argument_says_the_one_sentence_of_its_case(row, case, trial, answers):
    """The tool error's sentence or the path violation's message, whichever form the kind demands"""
    guard, outside = trial
    value = listed.unusable(row, case, outside)
    response, _ = answers(row, case)
    answer = json.loads(response["result"]["content"][0]["text"])
    texts = [str(answer.get("error"))] + [v.get("message") for v in answer.get("violations") or []]
    sentence = demanded(row, case)[1]
    if case in _INVALID:
        assert any(text.startswith("invalid path: ") and str(Path(guard.project_path).parent) not in text
                   for text in texts), texts
    else:
        assert sentence.format(path=value) in texts, texts


@pytest.fixture(scope="module")
def linked(tmp_path_factory):
    """The trial project with a symlink out of it and a symlink loop (POSIX only)"""
    root, _ = listed.make_trial(tmp_path_factory.mktemp("linked"), links=True)
    return Headrace(str(root))


_FURTHER_ROWS = [row for row in listed.ROWS if row.path_kind]


def _further_demand(row, value):
    """The forms the demands take for a further unusable value: blanks are no value where the argument has a default
    and the tool's argument is optional (the answer without it), else refused in the row's own form of a path outside
    the project; a language name is never refused"""
    if row.path_kind == listed.LANGUAGE_NAME:
        return (listed.ACCEPTED, listed.NOT_CHECKED)
    if value == " " and not row.required:
        return None
    if row.key == "safe_write.file_path":  # its refusal form, or blocked by the check (a path under a file)
        return listed.REFUSALS
    return (row.answer(listed.OUTSIDE_RELATIVE).form,)


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks")
@pytest.mark.parametrize("row", _FURTHER_ROWS, ids=[row.key for row in _FURTHER_ROWS])
@pytest.mark.parametrize("value", listed.FURTHER, ids=lambda value: repr(value[:24]))
def test_a_further_unusable_path_is_answered_by_kind_both_ways(row, value, linked):
    """Through the server and as a direct call: no exception, the same answer, in the form the kinds demand"""
    args = {**_good_args(row.tool), row.name: value}
    response, escaped = call(linked, row.tool, args)
    assert escaped is None and "error" not in response, (escaped, response)
    answer = json.loads(response["result"]["content"][0]["text"])
    if row.key != "safe_write.file_path":
        assert json.loads(json.dumps(TOOLS[row.tool].execute(linked, dict(args)))) == answer
    forms = _further_demand(row, value)
    if forms is None:
        without = {name: v for name, v in args.items() if name != row.name}
        assert answer == json.loads(call(linked, row.tool, without)[0]["result"]["content"][0]["text"])
    else:
        assert form(response) in forms, answer


_SEPARATED = [row for row in _FURTHER_ROWS if row.path_kind in listed.BACKSLASHED and row.key != "safe_write.file_path"]


@pytest.mark.parametrize("row", _SEPARATED, ids=[row.key for row in _SEPARATED])
def test_a_backslash_is_a_separator_in_every_path_argument(row, trial):
    """Q6 row c: the path written with backslashes is answered as the path written with / (safe_write is left out:
    it would write into the trial project; tests/test_tool_arguments_one_answer.py holds the data files)"""
    texts = []
    for value in listed.BACKSLASHED[row.path_kind]:
        response, escaped = call(trial[0], row.tool, {**_good_args(row.tool), row.name: value})
        assert escaped is None
        texts.append(response["result"]["content"][0]["text"])
    assert texts[0] == texts[1]


# ---------- The input schema agrees with what the tool accepts ----------

class _Recorder(dict):
    """Arguments that record which names the tool reads"""

    def __init__(self, *args):
        super().__init__(*args)
        self.read = set()

    def get(self, key, default=None):
        self.read.add(key)
        return super().get(key, default)

    def __getitem__(self, key):
        self.read.add(key)
        return super().__getitem__(key)

    def __contains__(self, key):
        self.read.add(key)
        return super().__contains__(key)


@pytest.mark.parametrize("tool", listed.TOOL_NAMES)
def test_each_declared_argument_is_read_and_each_read_one_declared(tool, trial):
    declared = set(TOOLS[tool].get_schema()["inputSchema"].get("properties") or {})
    args = _Recorder({name: listed.good(tool, name) for name in declared})
    TOOLS[tool].execute(trial[0], args)
    assert args.read == declared


_READERS = ("args", "arguments")


def test_every_argument_name_the_tools_read_in_their_source_is_declared():
    """Completeness by the source: each string an args.get(...), args[...], arguments.get(...) or arguments[...] of
    src/headrace/tools reads is a declared argument of some tool (a read after a copy of args escapes the recorder
    above)"""
    declared = {row.name for row in listed.ROWS}
    read = set()
    for path in sorted((Path(mcp_server.__file__).parent / "tools").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get" \
                    and isinstance(node.func.value, ast.Name) and node.func.value.id in _READERS and node.args:
                read.add(node.args[0])
            elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id in _READERS:
                read.add(node.slice)
    names = {node.value for node in read if isinstance(node, ast.Constant)}
    assert names and names <= declared, names - declared


def test_the_rows_are_every_argument_of_every_tool_the_server_lists():
    """Completeness by the server: tools/list answers the 27 tools, whose properties are the rows; every row has a
    kind, and the path rows are the parameters the NUL sweep (tests/test_tool_path_nul.py) goes over"""
    saved, sys.stdout = sys.stdout, io.StringIO()
    try:
        mcp_server._dispatch_method(1, "tools/list", {}, None, {t.get_name(): t for t in get_all_tools()})
        listing = json.loads(sys.stdout.getvalue())["result"]["tools"]
    finally:
        sys.stdout = saved
    assert len(listing) == len(listed.TOOL_NAMES) == 27
    found = {f"{tool['name']}.{name}" for tool in listing for name in tool["inputSchema"].get("properties") or {}}
    assert found == set(listed.BY_KEY) == set(listed.KINDS)


CHOICES = [(row, value) for row in listed.ROWS if row.kind == listed.CHOICE for value in row.schema["enum"]]


@pytest.mark.parametrize("row,value", [pytest.param(row, value, id=f"{row.key}={value}") for row, value in CHOICES])
def test_each_choice_is_taken(row, value, trial):
    """Each value passes the argument layer; a language's standard template of a family the (Python) trial project
    does not have is then refused by the engine (the lead's ruling Q35), never as an argument error"""
    from headrace.rule_ui import template_family
    response, escaped = call(trial[0], row.tool, {**_good_args(row.tool), row.name: value})
    if row.key == "generate_rules.template" and template_family(value) not in (None, "python"):
        answer = json.loads(response["result"]["content"][0]["text"])
        assert escaped is None and answer["error"].startswith(f"the template {value} writes the rules of the family ")
        return
    assert escaped is None and response["result"]["isError"] is False, response


def test_the_choices_are_the_program_s_own_lists():
    from headrace.layer_graph_infer import LAYERS_FROM
    from headrace.rule_ui import RuleUI
    choices = {row.key: row.schema["enum"] for row in listed.ROWS if row.kind == listed.CHOICE}
    assert choices["generate_rules.template"] == [template.name for template in RuleUI.TEMPLATES]
    assert choices["generate_rules.layers_from"] == list(LAYERS_FROM)
