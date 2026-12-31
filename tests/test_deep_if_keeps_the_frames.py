"""Past the limit of #if nesting the C++ walk still goes back to the frames it had at an #if, at the #else and at the
#endif, as it does within the limit: the limit costs the conditions of a declaration and nothing else, as its words say
("a declaration under any of them is never compared by name for duplicates").

Main's own fault, found by the search the designer asked for (his letter (2) of 2026-12-24, line K16 Qt, shapes B4, C1, D1
and E1 of the account's table): past 64 levels the directives were counted alone, so where two branches each open (or
close) a brace, the walk read both, and one brace stayed open (or one too many was closed) for the rest of the file.
Every later declaration was then recorded in a scope it does not stand in, and the check of ANOTHER file that reads those
records gave a wrong answer and said nothing.

Each shape is asked at 64 levels (the pins: the answers of today, within the limit) and past them; the answers are the
same."""
import pytest

from headrace.cpp_symbols import GATES_TRUNCATED, cpp_symbols

from test_php_statement_and_if_depth_said import _guard, _write

DEPTHS = pytest.mark.parametrize("depth", [64, 65, 67])
OPENS = "#if BRANCH\nnamespace one {\n#else\nnamespace two {\n#endif\n}\n"  # both branches open a brace, one closes them
CLOSES = "#if BRANCH\n}\n#else\n}\n#endif\n"  # both branches close the brace opened before


def _at(depth: int, block: str) -> str:
    """block, whose own #if stands at the level depth"""
    outer = range(depth - 1)
    return "".join(f"#if defined(LEVEL_{level})\n" for level in outer) + block + "#endif\n" * len(outer)


# ---------- the walk ----------

# (each block balances once a branch is chosen; what follows it stands at file level)
SHAPES = {
    "a namespace head in each branch": OPENS,
    "a function head in each branch": "#if BRANCH\nvoid f() {\n#else\nvoid f(int) {\n#endif\n}\n",
    "an #elif between": "#if BRANCH\nstruct A {\n#elif OTHER\nstruct B {\n#else\nstruct C {\n#endif\n};\n",
    "an #if opened inside a head": "void g(\n#if BRANCH\n  int a) {\n#else\n  long a) {\n#endif\n}\n",
    "a later branch below another": "#if BRANCH\n#if INNER\nstruct A {\n#else\nstruct B {\n#endif\n#else\nstruct C {\n#endif\n};\n",
    "whole declarations": "#if BRANCH\nvoid f() { }\n#else\nvoid f(int) { }\n#endif\n",
    "an enum head in each branch": "#if BRANCH\nenum E {\n#else\nenum E : int {\n#endif\n  X };\n",
}


def _read(code: str) -> list:
    """What the walk records of a source but the gates: each type and function with its scope, in order"""
    symbols = cpp_symbols(code)
    return [(record.kind, record.qualified, record.container) for record in symbols.types + symbols.functions]


@pytest.mark.parametrize("depth", [65, 67])
@pytest.mark.parametrize("shape", SHAPES)
def test_the_walk_records_the_same_scopes_past_the_limit_as_within_it(shape, depth):
    after = "class Widget {};\nvoid last() { }\n"
    within = _read(_at(62, SHAPES[shape]) + after)  # every #if of the block within the limit, an inner one too
    assert ("class", "Widget", "") in within and ("function", "last", "") in within  # the walk is back at file level
    assert _read(_at(depth, SHAPES[shape]) + after) == within


@pytest.mark.parametrize("depth", [65, 67])
def test_the_conditions_are_what_the_limit_costs(depth):
    """A declaration past the limit carries the outermost 64 conditions and the mark; one after the block carries none"""
    symbols = cpp_symbols(_at(depth, "#if BRANCH\nclass In {};\n#else\nclass Else {};\n#endif\n") + "class After {};\n")
    gates = {record.name: record.gates for record in symbols.types}
    assert len(gates["In"]) == 65 and gates["In"][-1] == GATES_TRUNCATED
    assert gates["Else"] == gates["In"] and gates["After"] == ()


# ---------- the checks of the deep file itself, and of another file ----------

def _found(root, files, rel, kind, rules=""):
    """The messages of kind in the result of rel"""
    if rules:
        files = dict(files, **{".headrace/rules.yaml": rules})
    result = _guard(_write(root, files), "cpp").check_file(rel)
    return [violation.message for violation in result.violations if violation.type == kind]


@DEPTHS
def test_the_deep_file_s_own_names_after_the_block_are_judged(tmp_path, depth):
    """An enum that stayed open past the limit swallowed the declarations after it, and their names were judged by nobody"""
    text = _at(depth, SHAPES["an enum head in each branch"]) + "class bad_widget {};\nint BadName(int a) { return a; }\n"
    found = _found(tmp_path / "p", {"src/a.cpp": text}, "src/a.cpp", "naming",
                   "naming:\n  class_style: PascalCase\n  function_style: snake_case\n")
    assert sorted(name for name in ("bad_widget", "BadName") if any(name in line for line in found)) == [
        "BadName", "bad_widget"], found


@DEPTHS
def test_the_deep_file_s_own_long_function_after_the_block_is_measured(tmp_path, depth):
    pytest.importorskip("tree_sitter_cpp")
    text = _at(depth, SHAPES["an enum head in each branch"]) + "int long_one(int a) {\n" + "  a += 1;\n" * 80 + "  return a;\n}\n"
    found = _found(tmp_path / "p", {"src/a.cpp": text}, "src/a.cpp", "size")
    assert len(found) == 1 and "'long_one'" in found[0], found


@DEPTHS
def test_a_type_after_a_deep_block_is_paired_with_the_same_type_of_another_file(tmp_path, depth):
    """B4: the class stands after the block, at file level; past the limit it was recorded as one::Widget"""
    files = {"src/a.cpp": _at(depth, OPENS) + "class Widget {};\n", "src/b.cpp": "class Widget {};\n"}
    found = _found(tmp_path / "p", files, "src/b.cpp", "duplication")
    assert len(found) == 1 and "src/a.cpp" in found[0], found


@DEPTHS
def test_a_type_after_a_deep_block_is_not_paired_with_one_of_another_scope(tmp_path, depth):
    """B4, the other way: one::Widget of another file is another class"""
    files = {"src/a.cpp": _at(depth, OPENS) + "class Widget {};\n",
             "src/b.cpp": "namespace one {\nclass Widget {};\n}\n"}
    assert _found(tmp_path / "p", files, "src/b.cpp", "duplication") == []


CALLS = "forbidden_patterns:\n  dangerous_calls: true\n"
CALLER = "void run(const char* cmd) {\n  system(cmd);\n}\n"
OWN = "int system(const char* c) { return 0; }\n"


@DEPTHS
def test_a_function_the_project_defines_after_a_deep_block_is_no_dangerous_call(tmp_path, depth):
    """C1: the project's own system() stands at file level, so a bare call of it runs no shell; past the limit it was
    recorded as one::system, and the call was reported"""
    files = {"src/a.cpp": _at(depth, OPENS) + OWN, "src/b.cpp": CALLER}
    assert _found(tmp_path / "p", files, "src/b.cpp", "pattern", CALLS) == []


@DEPTHS
def test_a_function_of_a_namespace_after_a_deep_block_hides_no_dangerous_call(tmp_path, depth):
    """C1, the other way, a finding lost: m::system is not the system() a bare call reaches; past the limit both
    branches closed a brace, m was closed too, and the function was taken for a global one"""
    text = "namespace m {\nnamespace n {\n" + _at(depth, CLOSES) + OWN + "}\n"
    found = _found(tmp_path / "p", {"src/a.cpp": text, "src/b.cpp": CALLER}, "src/b.cpp", "pattern", CALLS)
    assert len(found) == 1, found


@DEPTHS
def test_a_header_whose_part_has_a_body_after_a_deep_block_needs_a_test(tmp_path, depth):
    """D1: foo.ipp holds the body of foo.h's function; past the limit an enum stayed open and swallowed it, and foo.h
    was taken for a header of declarations alone"""
    part = _at(depth, SHAPES["an enum head in each branch"]) + "int twice(int a) { return a + a; }\n"
    found = _found(tmp_path / "p", {"src/foo.h": "int twice(int a);\n", "src/foo.ipp": part}, "src/foo.h",
                   "test_presence")
    assert len(found) == 1, found


LAYERS = ("layers:\n  - name: core\n    pattern: \"src/core/**\"\n    forbidden_dependencies: [ui]\n"
          "  - name: ui\n    pattern: \"src/ui/**\"\n")


@DEPTHS
def test_a_header_with_test_heads_after_a_deep_block_is_test_code_still(tmp_path, depth):
    """E1: a file that is no test never links to a test file, and helpers.h is one by its test heads; past the limit a
    function body stayed open and swallowed them, and the include was judged by the layer of helpers.h"""
    helpers = _at(depth, SHAPES["a function head in each branch"]) + "TEST(Suite, Name) { }\n"
    files = {"src/ui/helpers.h": helpers, "src/core/b.cpp": '#include "../ui/helpers.h"\nint y = 1;\n'}
    assert _found(tmp_path / "p", files, "src/core/b.cpp", "dependency", LAYERS) == []


def test_the_twin_of_the_test_heads_a_header_without_them_is_judged_by_its_layer(tmp_path):
    files = {"src/ui/helpers.h": "void f();\n", "src/core/b.cpp": '#include "../ui/helpers.h"\nint y = 1;\n'}
    assert len(_found(tmp_path / "p", files, "src/core/b.cpp", "dependency", LAYERS)) == 1
