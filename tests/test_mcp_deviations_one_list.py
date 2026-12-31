"""One list of deviations (queue ID-1 and AZ13-5; the lead's rulings of 2026-12-04 on mcp-13).

- The MCP instructions and enforcement_status read ONE list, config_deviations.key_deviations: the items the
  instructions state are entries of the status's list, and "and N more: ask enforcement_status" counts the entries
  the instructions own (mcp_deviations.owned: the key table's column decides, never a second computation) minus the
  items stated. A line of main's left out at its default is no deviation and is not counted.
- The pointer, where a line was left out (a deviation or a line or piece of main's): the long form where it fits after
  the lines, else the short one, else nothing; never otherwise, and it never costs a line or a piece.
- "and N more" never follows a colon with nothing listed.
- The project's path counts at a fixed width of 120 characters inside the budget and is shown as it is (the
  designer's answer 5 B of 2026-12-03): the same rules give the same instructions at every path.

Milestone 0: the smallest project that showed the wrong count (eleven files, one per family, no rules file, the
roots case): "Changed from the built-in defaults: and 1 more: ask enforcement_status." while the status listed
nothing."""
import ast
import re
from pathlib import Path

import pytest

from headrace import Headrace, mcp_deviations, mcp_sections, mcp_server
from headrace.config_deviations import deviations_key
from _instructions_budget import budgeted_length
from _instructions_fitting import ALONE, GATE_OFF_WORDS, said, sent_in
from test_mcp_deviations import PYTHON, R, _everything, _named_here, _write

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
# One file per family, no rules file (milestone 0)
EVERY_FAMILY = {name: "x = 1\n" for name in ("a.py", "b.ts", "c.go", "d.rs", "E.java", "F.kt", "G.cs", "H.swift",
                                             "i.php", "j.cpp", "k.R")}
def _main_lines(text: str):
    return [line for line in text.splitlines() if not line.startswith(mcp_deviations.HEAD)
            and line not in (mcp_deviations.POINTER, mcp_deviations.SHORT_POINTER) and not ALONE.fullmatch(line)]


def _holds(guard, text: str) -> None:
    """The count the instructions say is the status's list (the entries the instructions own) minus the items stated;
    each item stated is the words of an entry of that list; never "and N more" after a colon. The entries owned come
    from the status tool's own answer and the sentences sent (owned_by_text), never from mcp_deviations.owned, the
    code under test (the review of mcp-13, M3: a grid that compared with owned() was circular)"""
    from conformance.entry_calls import tool
    listed = tool(Path(guard.project_path), "enforcement_status", {}).get("deviations", [])
    assert listed == deviations_key(guard).get("deviations", [])
    expected = owned_by_text(listed, _main_lines(text))
    items, rest = said(text)
    keys = [_item_key(item, expected) for item in items]
    assert all(keys.count(key) <= expected.count(key) for key in keys), (items, expected)
    assert len(items) + rest == len(expected), (text, expected)
    assert not re.search(r":\s*and \d+ more", text), text


# ---------- the oracle: what the instructions own, read from the status's answer and the text sent ----------

# The sentences of the summary that state a key, by the words a reader sees in the text (this test's own reading,
# independent of mcp_deviations): the cycles sentence, the weights, the families' sentence or its pointer
_STATED_BY = {"dependency_cycles.enabled": ("(dependency_cycles.enabled)",),
              "dependency_cycles.severity": ("(dependency_cycles.enabled)",),
              "dependency_cycles.layers": ("(dependency_cycles.enabled)",),
              "duplication.max_score": ("Risk score: ",), "size.max_score": ("size findings at most ",),
              "languages": ("Rules per language (", "Family rules apply ("),
              # the file of the baseline: the sentence of a usable baseline names one that is not the default; where
              # that sentence is not sent the key is the instructions' own, named or counted with the changed settings
              # (the designer's answer 2 of 2026-12-12, "A non-default file is a deviation and may be named"; the
              # lead's ruling of 2026-12-17 on the independent look's L3). Before, the key was counted nowhere
              "baseline.file": ("A baseline (",),
              # the gate off, which the sentence of an unloadable rules file and a required opinion's say (M2)
              "enforcement.enabled": GATE_OFF_WORDS}


def owned_by_text(listed, lines) -> list:
    """The keys of the status's entries (listed) that the instructions must name or count, given the summary's lines
    sent (lines, without the deviations line and the pointer): the key table's column says which keys the
    instructions name at all; a key a sentence of lines states is not counted again"""
    from headrace.config_keys import IF_NOT_DEFAULT, STATED_BY_MAIN, row
    text = "\n".join(lines)
    required = any(line.startswith("second_opinion ") for line in lines)
    owned = []
    for entry in listed:
        key, value = entry["key"], entry["value"]
        if entry.get("family") or key in _STATED_BY:
            mine = not any(words in text for words in _STATED_BY["languages" if entry.get("family") else key])
        elif key == "r.implicit_globals":  # the r line states the switch, never the level
            level = row(key).default["severity"]
            mine = value.get("enabled") is True and value.get("severity", level) != level
        elif key.startswith("second_opinion."):  # the opinion's sentence: a line of its own when required
            mine = key == "second_opinion.command" and not required
        else:
            mine = row(key).instructions == IF_NOT_DEFAULT and STATED_BY_MAIN.get(key) != IF_NOT_DEFAULT
        owned += [key] if mine else []
    return owned


def _item_key(item: str, expected: list) -> str:
    """The key of the status's list an item stated names"""
    if item.startswith("second_opinion '"):
        return "second_opinion.command"
    return max((key for key in expected if item.startswith(f"{key} ") or item.startswith(f"{key}.")), key=len,
               default=item)


@pytest.fixture
def path_of(monkeypatch):
    """The shown path of a test, set by its length"""
    def shown(length: int) -> str:
        path = ("/" + "§" * 300)[:length]
        monkeypatch.setattr(mcp_sections, "path_shown", lambda project_path, text=path: text)
        return path
    return shown


# ---------- milestone 0 ----------

def test_milestone_0_no_count_where_the_status_lists_nothing_and_the_pointer_for_the_line_left_out(tmp_path, path_of):
    """The eleven-family project without a rules file, roots, a shown path of 30 characters: the status lists no
    deviation, so the instructions count none; a piece left out for the budget is said by the pointer (the lead's
    addition (a))"""
    path_of(30)
    guard = Headrace(str(_write(tmp_path / "p", None, EVERY_FAMILY)))
    text = mcp_server.server_instructions(guard, True)
    assert deviations_key(guard) == {}
    assert "more: ask enforcement_status" not in text and not text.count(mcp_deviations.HEAD), text
    # a piece of the budget's order left out (the weights or the cycles sentence) is said by the pointer
    left = "Risk score: " not in text or "(dependency_cycles.enabled)" not in text
    pointer = {mcp_deviations.POINTER, mcp_deviations.SHORT_POINTER} & set(text.splitlines())
    counted = budgeted_length(text, guard.project_path)  # the path counts at 120 characters
    assert left and (pointer or counted + 1 + len(mcp_deviations.SHORT_POINTER) > mcp_server.INSTRUCTIONS_MAX_CHARS), text
    assert text.splitlines()[-1].startswith("Workflow: ")


# ---------- the grid: the instructions' count is the status's list ----------

_DOCS = {
    "none": None, "empty": {}, "one-switch": {"duplication": {"enabled": False}},
    "named-here": "named", "everything": "everything",
    "family-read": {"languages": {"python": {"size": {"max_file_lines": 9}}}},
    "family-not-read": {"languages": {"go": {"size": {"max_file_lines": 9}}}},
    "family-at-default": {"languages": {"python": {"size": {"max_file_lines": 500}}}},
    "weights": {"duplication": {"max_score": 30}, "size": {"max_score": 50}},
    "cycles": {"dependency_cycles": {"enabled": False, "layers": True, "commits": False}},
}


def _doc(name):
    doc = _DOCS[name]
    return _named_here() if doc == "named" else _everything() if doc == "everything" else doc


@pytest.mark.parametrize("roots", [False, True], ids=["plain", "roots"])
@pytest.mark.parametrize("name", sorted(_DOCS))
def test_the_count_is_the_status_s_list_minus_the_items_stated_at_every_budget(tmp_path, monkeypatch, path_of, name,
                                                                               roots):
    """A grid of rules files, each at budgets from far too small to more than enough: the count said equals the
    entries of the status's list the instructions own minus the items stated. Mutants: a count of a line of main's;
    the languages counted as one key; the count dropped where it does not fit"""
    path_of(10)
    sources = {**PYTHON, **R} if name in ("everything", "named-here") else {**PYTHON, "b.ts": "export const x = 1;\n"}
    guard = Headrace(str(_write(tmp_path / "p", _doc(name), sources)))
    for budget in (1200, 1300, 1400, 1500, 2500):  # from where the lines no budget cuts fit with the count
        monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", budget)
        _holds(guard, mcp_server.server_instructions(guard, roots))


def test_the_count_is_the_status_s_list_in_every_conformance_project(tmp_path):
    """Every project of the state grid (the states, their pairs and the opinions), as the server answers initialize
    and enforcement_status"""
    from conformance.entry_calls import instructions
    from conformance.states import PROJECTS, build_state
    for name in PROJECTS:
        root = build_state(tmp_path / name, name)
        _holds(Headrace(str(root)), instructions(root))


def test_the_count_is_always_said_when_every_setting_is_changed(tmp_path, path_of):
    """Every key away from its default at once (the strict expected failure of test_mcp_deviations until now): the
    lowest line before the workflow gives way to the count (the designer's answer 5, the lead's ruling on ID-1)"""
    path_of(120)
    guard = Headrace(str(_write(tmp_path / "p", _everything(), {**PYTHON, **R})))
    for roots in (False, True):
        text = mcp_server.server_instructions(guard, roots)
        items, rest = said(text)
        assert rest > 0 and len(text) <= mcp_server.INSTRUCTIONS_MAX_CHARS, (items, text)
        _holds(guard, text)


def test_a_family_s_rules_are_counted_key_by_key_as_the_status_lists_them(tmp_path, path_of):
    """Where the families' sentence is not sent, each key a family's rules set is an item of its own, one per entry of
    the status's list (ID-1: languages counted as the status lists it). Mutant: the family counted as one key"""
    path_of(10)
    rules = {"languages": {"python": {"size": {"max_file_lines": 9, "max_function_lines": 7}}}}
    guard = Headrace(str(_write(tmp_path / "p", rules, PYTHON)))
    listed = [entry for entry in deviations_key(guard)["deviations"] if entry.get("family")]
    lines = [line for line in mcp_server.server_instructions(guard).splitlines()
             if not line.startswith(("Rules per language (", "Family rules apply ("))]
    owned = [item for item in mcp_deviations.owned(guard, deviations_key(guard)["deviations"], sent_in(guard, lines)) if item.family]
    assert len(listed) == 2 and [(item.path, item.family) for item in owned] == [
        (entry["key"], entry["family"]) for entry in listed]


# ---------- the pointer ----------

def test_no_pointer_when_nothing_was_left_out(tmp_path, path_of):
    path_of(10)
    text = mcp_server.server_instructions(Headrace(str(_write(tmp_path / "p", {"duplication": {"enabled": False}},
                                                           PYTHON))))
    assert f"{mcp_deviations.HEAD}duplication.enabled false." in text.splitlines()
    assert mcp_deviations.POINTER not in text


def test_the_pointer_when_a_deviation_is_counted(tmp_path, monkeypatch, path_of):
    path_of(10)
    guard = Headrace(str(_write(tmp_path / "p", _named_here(), {**PYTHON, **R})))
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", len(mcp_server.server_instructions(guard)) - 200)
    text = mcp_server.server_instructions(guard)
    pointer = {mcp_deviations.POINTER, mcp_deviations.SHORT_POINTER} & set(text.splitlines())
    room = mcp_server.INSTRUCTIONS_MAX_CHARS - budgeted_length(text, guard.project_path)  # the path at 120
    assert said(text)[1] and (pointer or room < 1 + len(mcp_deviations.SHORT_POINTER)), text


# ---------- no second computation ----------

# The predicates and readers of a deviation's value: only config_deviations computes a deviation
_COMPUTING = {"_written", "_differs", "_deviates", "_default", "_shared_default", "_family_default", "sets_something",
              "cycle_levels", "enforcement_rules"}


# What another module may take of config_deviations: the list, the status's key, the settings it reads, and the one
# comparison of a part of a mapping key with the key table's default (the review of mcp-13, M3)
_SHARED = {"key_deviations", "deviations_key", "_enforcement", "ENVIRONMENT", "part_deviates"}


def _from_config_deviations(path: Path) -> set:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
            and (node.module or "").endswith("config_deviations") for alias in node.names}


def _names(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            yield node.id
        elif isinstance(node, ast.Attribute):
            yield node.attr
        elif isinstance(node, ast.alias):
            yield node.name
        elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            yield node.name


def test_no_module_but_config_deviations_computes_a_deviation():
    """A source guard: the predicates of a deviation are named in config_deviations alone, and the count of the
    instructions has no source of its own (no _main_lines_left_out, no _OPTIONAL feeding a count). Mutant: the
    instructions compare a key with its default again"""
    imported = {path.name: sorted(_from_config_deviations(path) - _SHARED) for path in SRC.rglob("*.py")}
    assert {name: names for name, names in imported.items() if names} == {}
    own = set(_names(SRC / "mcp_deviations.py")) & (_COMPUTING | {"_main_lines_left_out", "_OPTIONAL"})
    assert own == set() and not [path for path in SRC.rglob("*.py") if {"_main_lines_left_out", "_OPTIONAL"} &
                                 set(_names(path))]


def _compared_defaults(path: Path) -> list:
    """The places of path that read or compare a default: an attribute or name holding "default" (the key table's
    column IF_NOT_DEFAULT aside) or a comparison with a value that is a default of the key table (a level, a style)"""
    from headrace.config_keys import ROWS
    values = {value for key in ROWS for value in (key.default.values() if isinstance(key.default, dict)
                                                  else (key.default,))
              if isinstance(value, str) and value}
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        name = node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else None
        if name and "default" in name.lower() and name != "IF_NOT_DEFAULT":
            found.append((node.lineno, name))
        if isinstance(node, ast.Compare):
            found += [(node.lineno, repr(side.value)) for side in (node.left, *node.comparators)
                      if isinstance(side, ast.Constant) and side.value in values]
    return found


def test_no_default_is_compared_outside_the_key_table():
    """A source guard (the review of mcp-13, M3): the module that builds the instructions' count reads no default and
    compares no value with a default's literal; the comparisons live in config_deviations, over the key table. Mutants:
    owned() counts a key whose value differs from row(key).default; the level of implicit globals compared with
    "warning" in mcp_deviations"""
    assert _compared_defaults(SRC / "mcp_deviations.py") == []


def test_the_instructions_read_the_status_s_list():
    """mcp_deviations takes its entries from key_deviations, the function enforcement_status lists"""
    assert "key_deviations" in set(_names(SRC / "mcp_deviations.py"))


# ---------- the path at a fixed width (AZ13-5; the designer's answers 5 B of 2026-12-03 and 9 of 2026-12-05) ----------

def _without(text: str, path: str) -> str:
    assert path in text
    return text.replace(path, "<path>")


def test_the_width_is_one_named_constant():
    """mcp_sections.PATH_WIDTH, which the lead fixes from the measurements (answer 9): every other piece follows it"""
    assert isinstance(mcp_sections.PATH_WIDTH, int) and mcp_sections.PATH_WIDTH > 3
    assert not hasattr(mcp_sections, "_PATH_CHARS") and not hasattr(mcp_sections, "_HELD")


@pytest.mark.parametrize("roots", [False, True], ids=["plain", "roots"])
def test_the_same_rules_give_the_same_instructions_at_every_path(tmp_path, path_of, roots):
    """The eleven-family project near the budget: paths shorter than the width, of the width, one longer and one of 300
    characters give the same text but for the path as shown (whole, or its trailing part), each within the budget
    with the path counted at the width (tests/_instructions_budget.py). Mutant: the budget counted with the path's own length"""
    width = mcp_sections.PATH_WIDTH
    guard = Headrace(str(_write(tmp_path / "p", None, EVERY_FAMILY)))
    texts = {}
    for length in (2, 30, width - 1, width, width + 1, 300):
        path = path_of(length)
        shown = mcp_sections.at_width(path)
        text = mcp_server.server_instructions(guard, roots)
        texts[length] = _without(text, shown)
        assert len(shown) <= width and (shown == path) == (length <= width), (length, shown)
        assert budgeted_length(text, guard.project_path) <= mcp_server.INSTRUCTIONS_MAX_CHARS, (length, len(text))
    assert len(set(texts.values())) == 1, texts


@pytest.mark.parametrize("roots", [False, True], ids=["plain", "roots"])
def test_the_instructions_that_cannot_summarize_the_rules_name_the_directory_once_within_the_budget(
        tmp_path, monkeypatch, path_of, roots):
    """The other form the server gives: when the rules cannot be summarized, one line says so (with the workspace
    sentence before it in the roots case). At a directory of 20, the width's and 400 characters it names the directory
    once as at_width shows it (whole, or its trailing part) and is within the budget with the directory counted at the
    width (the designer's answer 9)"""
    guard = Headrace(str(_write(tmp_path / "p", None, EVERY_FAMILY)))

    def fails(*args, **kwargs):
        raise RuntimeError("a summary that fails")
    monkeypatch.setattr(mcp_server, "_instruction_lines", fails)  # the lines every text is made from
    for length in (20, mcp_sections.PATH_WIDTH, 400):
        path = path_of(length)
        shown = mcp_sections.at_width(path)
        text = mcp_server.server_instructions(guard, roots)
        assert "could not be read for this summary" in text and text.count(shown) == 1, (length, text)
        assert budgeted_length(text, guard.project_path) <= mcp_server.INSTRUCTIONS_MAX_CHARS, (length, len(text))


def test_a_longer_path_is_shown_as_an_ellipsis_and_its_last_whole_components():
    width = mcp_sections.PATH_WIDTH
    long = "/" + "/".join([f"d{n:02d}" + "x" * 26 for n in range(30)])  # components of 29 characters, 900 in all
    shown = mcp_sections.at_width(long)
    assert shown.startswith(".../") and long.endswith(shown[3:]) and len(shown) <= width, shown
    assert len(shown) + 30 > width  # one more whole component would not fit
    assert mcp_sections.at_width("/a/b") == "/a/b"
    windows = "C:\\" + "\\".join(["w" * 20] * 20)
    assert mcp_sections.at_width(windows).startswith("...\\") and windows.endswith(mcp_sections.at_width(windows)[3:])


def test_a_last_component_longer_than_the_width_is_shown_by_its_trailing_characters():
    """Even the last component does not fit: the ellipsis and the last characters of it, the width in all"""
    width = mcp_sections.PATH_WIDTH
    long = "/home/" + "c" * (width + 50)
    assert mcp_sections.at_width(long) == "..." + long[-(width - 3):]


@pytest.mark.parametrize("change", [-1, 0, 1], ids=["one-under", "exact-fit", "one-over"])
def test_the_last_whole_components_at_the_exact_fit_and_one_on_each_side(change):
    """The trailing part keeps every whole last component that fits the width, the ellipsis included: two last
    components that fill the width exactly are both kept (the third look's t03); one character more keeps only the
    last; one character less keeps both"""
    width = mcp_sections.PATH_WIDTH
    last = "c" * 27
    middle = "b" * (width - len("...") - len("/" + last) - 1 + change)  # "/" + middle + "/" + last fills the width
    long = "/home/" + "a" * 20 + "/" + middle + "/" + last
    shown = mcp_sections.at_width(long)
    both = f".../{middle}/{last}"
    assert len(both) == width + change
    assert shown == (f".../{last}" if change > 0 else both), (change, shown)
