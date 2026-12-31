"""The limits of the PHP, C++ and Swift readers are asked of budgets.TABLE (work order K16, item 2, its test 5; ledger
rows N-37 and N-89, line K16 Qt).

N-37: PHP's limit of one statement, 20000 characters, was written twice, as two constants in two modules
(php_walk._STATEMENT_LIMIT and scan_entries/php._STATEMENT_LIMIT, the second read only by a reader no module calls).
Now it is the row "php statements" of the one table, which php_walk asks once, and the dead twin is gone with the
reader that read it. N-89: the 64s of the C++ and Swift readers (the depth of #if nesting, the frame that marks a
stack cut there, the segments of a C++ qualified path, the nesting of an Xcode project file) were literals at their
sites; each is asked of its row, but the depth of an Xcode project file, which waits (see _WAITS). The names the tests import stay, as aliases of what the table gives.

What is held here are the N-89 names only, in every module that holds one; the other literal 64s of these modules
(php_walk._MEMBER_GAP, swift_records._MAX_RUN, the window of scan_entries/php) are ledger row N-88's and stay."""
import ast
import importlib
from pathlib import Path

import pytest

from headrace import budgets

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
# The row "pbxproj depth" waits: its cut needs lines in swift_xcode.read_pbxproj and two call sites in
# swift_package_files, which come as a commit of their own on the lead's word (his ruling 3 of 2026-12-23 on line K16
# Qt); until then its site keeps the literal, and its cases are strict xfails that turn red when built
_WAITS = pytest.mark.xfail(strict=True, reason="waits for the lead's word: its cut needs swift_xcode and "
                                               "swift_package_files (K16 Qt, his ruling 3)")

# (the module, the name, the row, its kind): every name of N-89 and N-37 that a reader stops at
NAMED = [
    ("php_walk", "_STATEMENT_LIMIT", "php statements", ""),
    ("cpp_walk_directives", "MAX_IF_DEPTH", "#if depth", "cpp"),
    ("swift_records", "MAX_IF_DEPTH", "#if depth", "swift"),
    ("cpp_walk_types", "MAX_NESTING_DEPTH", "qualified segments", "cpp"),
    pytest.param("swift_pbxproj", "_MAX_PBXPROJ_DEPTH", "pbxproj depth", "", marks=_WAITS),
]
# (the module, the name of its frame that marks an #if stack cut at the row "#if depth", the kind)
ROWS = {row.name for row in budgets.TABLE}
FRAMES = [("cpp_gates", "GATES_TRUNCATED", "cpp"), ("swift_records", "GATES_TRUNCATED", "swift")]


def _assigned(module: str, name: str) -> ast.expr:
    """The value written for name at the top level of the module's source"""
    tree = ast.parse((SRC / f"{module.replace('.', '/')}.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == name
                                                for target in node.targets):
            return node.value
    raise AssertionError(f"{module} assigns no {name}")


def _literals(value: ast.expr):
    """The constants written in an expression, a formatted string's text included"""
    return [node.value for node in ast.walk(value) if isinstance(node, ast.Constant)]


@pytest.mark.parametrize("module, name, row, kind", NAMED)
def test_every_reader_limit_named_in_n89_is_asked_of_the_table(module, name, row, kind):
    written = _literals(_assigned(module, name))
    assert 64 not in written and 20000 not in written, f"{module}.{name} writes its number: {written}"
    assert getattr(importlib.import_module(f"headrace.{module}"), name) == budgets.limit(row, kind)


@pytest.mark.parametrize("module, name, kind", FRAMES)
def test_the_frame_of_a_cut_stack_is_built_from_the_row(module, name, kind):
    written = _literals(_assigned(module, name))
    assert not any("64" in str(value) for value in written), f"{module}.{name} writes its text: {written}"
    frame = getattr(importlib.import_module(f"headrace.{module}"), name)
    assert frame == budgets.gates_truncated(kind) == (0, -1, f"#if nested deeper than {budgets.limit('#if depth', kind)}")


def test_the_frame_s_text_follows_the_row_s_limit(monkeypatch):
    """One place builds the text: a row with another limit gives another frame (the frame is compared with what the
    records carry, so the text and the limit can never disagree)"""
    assert "#if depth" in ROWS and hasattr(budgets, "gates_truncated")
    row = budgets._row("#if depth")
    monkeypatch.setitem(budgets._NAMED, "#if depth", row._replace(limit={"cpp": 65, "swift": 63}))
    assert budgets.gates_truncated("cpp") == (0, -1, "#if nested deeper than 65")
    assert budgets.gates_truncated("swift") == (0, -1, "#if nested deeper than 63")


def test_the_limit_of_a_php_statement_is_one_row():
    assert "php statements" in ROWS
    assert budgets.limit("php statements") == 20000
    assert budgets.checks_of("php statements") == ("dependency", "dependency_cycle")


def test_the_rows_of_if_depth_name_the_checks_whose_answer_the_cut_can_change():
    """C++: duplicate names (a truncated stack is exclusive with every other) and, where the part cut holds an #include,
    the cycles too (an include under it is exclusive in cpp_cycles); Swift: duplicate names only (the stacks of Swift
    records feed duplicate detection alone). The row holds both sets of C++"""
    assert "#if depth" in ROWS
    assert (budgets.limit("#if depth", "cpp"), budgets.limit("#if depth", "swift")) == (64, 64)
    assert budgets.checks_of("#if depth", "cpp") == ("duplication",)
    assert budgets.checks_of("#if depth", "swift") == ("duplication",)
    assert "holding" in budgets.Budget._fields, "the table holds no checks of a cut whose part cut holds an #include"
    assert budgets.checks_of("#if depth", "cpp", holding="include") == ("duplication", "dependency_cycle")


# (what lies under the 65th #if, what the table is asked for: the part cut holds nothing named, or an #include)
PAST_THE_LIMIT = [("class {name} {{}};", {}), ('#include "{name}.h"', {"holding": "include"})]


def _cpp_cut_checks(body: str):
    """The checks of the one cut the C++ walk keeps of body under 65 nested #if"""
    from headrace.cpp_symbols import cpp_symbols
    cuts = cpp_symbols("#if A\n" * 65 + body + "\n" + "#endif\n" * 65).cuts
    assert [cut.rule for cut in cuts] == ["#if depth"]
    return cuts[0].checks


@pytest.mark.parametrize("body, asked", PAST_THE_LIMIT, ids=["no include", "an include"])
def test_the_checks_of_a_cpp_if_cut_are_those_the_table_gives(body, asked):
    """The table alone decides the checks of the cut, in both its forms: what the walk keeps is what checks_of answers"""
    assert "holding" in budgets.Budget._fields or not asked, "the table holds one set of checks alone"
    assert "#if depth" in ROWS
    assert _cpp_cut_checks(body.format(name="Kept")) == budgets.checks_of("#if depth", "cpp", **asked)


@pytest.mark.parametrize("body, expected", [(PAST_THE_LIMIT[0][0], ("naming",)),
                                            (PAST_THE_LIMIT[1][0], ("naming", "pattern"))],
                         ids=["no include", "an include"])
def test_the_checks_of_a_cpp_if_cut_follow_the_row(monkeypatch, body, expected):
    """A row with other checks gives a cut with other checks: the walk holds no copy of them and takes none away (the
    names in the row here are no truth of the product; a name of its own in the walk would show)"""
    assert "holding" in budgets.Budget._fields, "the table holds one set of checks alone"
    row = budgets._row("#if depth")._replace(checks={"cpp": ("naming",), "swift": ("naming",)},
                                             holding={"cpp": {"include": ("naming", "pattern")}})
    monkeypatch.setitem(budgets._NAMED, "#if depth", row)
    # a name of its own: cpp_symbols keeps the last sources it read, and nothing made here is met by another test
    assert _cpp_cut_checks(body.format(name="OfAnotherRow")) == expected


def test_no_reader_changes_the_checks_of_a_record_it_made():
    """The checks of a cut are given where it is made (budgets.checks_of for a row). What is held here: no module of the
    package but the two listed calls ._replace with a keyword checks; neither of the two gives a budget's cut other
    checks. What is not: another spelling (a Cut made by hand with checks of its own, or checks handed by **) and a
    second such call in a listed module are not seen. For the C++ #if cut the two tests above see any of them, as they
    read the record the walk keeps"""
    listed = {"repository_files.py",  # the kind of a source file the project does not hold (FILE_KINDS, no row here)
              "result_notes.py"}  # the record itself, as it is made: the same checks, as a tuple
    found = set()
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "_replace" \
                    and any(keyword.arg == "checks" for keyword in node.keywords):
                found.add(path.relative_to(SRC).as_posix())
    assert found == listed


def test_the_segments_of_a_qualified_name_are_one_row():
    assert "qualified segments" in ROWS
    assert budgets.limit("qualified segments", "cpp") == 64
    assert budgets.checks_of("qualified segments", "cpp") == ("duplication",)


# ---------- whether a row's record travels with the scan's map is a fact of the row (the designer's letter (2)) ----------

def test_the_rows_whose_records_do_not_travel_with_the_map_are_these():
    """PHP's statements and the #if depth: no step of a plain check of another file can be short by them but the cycle step,
    which names them itself where it runs, and the check of duplicate names, which names the #if it left a comparison out
    for (the search of 2026-12-24, in the line's account). Every other row's record travels, the Rust ones for now"""
    assert "with_the_map" in budgets.Budget._fields, "the table does not say whether a row's record travels"
    assert {row.name for row in budgets.TABLE if not row.with_the_map} == {"php statements", "#if depth"}


def test_a_record_travels_with_the_map_by_its_row_and_a_record_of_no_row_always():
    from headrace.result_notes import Cut
    assert hasattr(budgets, "travels_with_the_map"), "nothing asks the table whether a record travels"

    def made(rule, kind="", **more):
        return budgets.over_budget_cut("src/a", rule, "c", kind, at=3, own=True, **more)
    travels = budgets.travels_with_the_map
    assert travels(made("rust statements")) and travels(made("rust use trees"))
    assert not travels(made("php statements")) and not travels(made("#if depth", "cpp", holding="include"))
    assert not travels(made("#if depth", "cpp"))  # it leaves no edge short: no output that reads the edges names it
    # a file not used (a link not read, a manifest refused): no row of the table; the letter does not reach it
    assert travels(Cut(cause="not_read", rule="source", words="w", checks=("dependency", "dependency_cycle"), source="l"))
    assert not travels(Cut(cause="not_read", rule="source", words="w", checks=("pattern",), source="l"))


def test_the_build_of_the_map_asks_the_row_and_names_no_family(monkeypatch, tmp_path):
    """With the fact of the row turned, the same PHP record stands in the result of every file"""
    from test_php_statement_and_if_depth_said import PADDING, _guard, _php
    assert "with_the_map" in budgets.Budget._fields, "the table does not say whether a row's record travels"
    monkeypatch.setitem(budgets._NAMED, "php statements", budgets._row("php statements")._replace(with_the_map=True))
    guard = _guard(_php(tmp_path / "p", f"use App\\Repositories\\Db {PADDING};"), "php")
    assert [record.rule for record in guard.check_file("src/Db.php").skips] == ["php statements"]


@_WAITS
def test_the_row_that_waits_is_a_row():
    assert budgets.limit("pbxproj depth") == 64


def test_the_dead_twin_and_its_reader_are_gone():
    """scan_entries/php._STATEMENT_LIMIT was read only by scan_entries/php._statements, which no module of the package
    calls (scanner re-exported both); the two go, with their re-exports"""
    from headrace import scanner
    from headrace.scan_entries import php
    for module in (php, scanner):
        assert not hasattr(module, "_STATEMENT_LIMIT") and not hasattr(module, "_statements"), module.__name__
