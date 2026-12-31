"""The C++ declaration walk (cpp_walk.py), pinned before its long functions were cut (self-compliance design A-cpp,
section 6.2): six behaviours that no other test pinned, then the steps the driver hands each statement to (statement),
and the rule that keeps the state in one place (section 6.3, point 5). Each docstring names the planted change its
test fails on. Every input of the six is followed by a function at the outer level that must still be recorded. Then a
file cut short: read as far as it goes, by the walk and by `headrace check`, and no prefix of varied C++ raising."""
import ast
import importlib
import sys
from pathlib import Path

import pytest

from headrace import cli
from headrace.cpp_symbols import cpp_symbols
from headrace.cpp_walk_state import _State

from test_cpp_walk_directives import _fresh

AFTER = "\nvoid after() {}\n"


def _functions(code: str):
    return {function.name: function for function in cpp_symbols(code + AFTER).functions}


def test_template_with_no_parameters_marks_a_specialization():
    """Planted change: `explicit_specialization = template == 0` in head becomes `= False`"""
    functions = _functions("template <> void f(int) {}")
    assert functions["f"].specialization is True
    assert functions["f"].template == 0
    assert "after" in functions


def test_an_unclosed_template_ends_the_statement():
    """Planted change: the return after an unclosed `template <` in head becomes `j = ...; continue`"""
    functions = _functions("template < a ;\nTEST(S, N) { }")
    assert sorted(functions) == ["S.N", "after"]
    assert functions["S.N"].kind == "test"


def test_an_unclosed_template_ends_the_statement_in_a_class_body():
    """Planted change: the same as above; the class body goes on at its access label"""
    functions = _functions("class C {\ntemplate < b ;\npublic:\nvoid run();\n};")
    assert sorted(functions) == ["after", "run"]
    assert (functions["run"].kind, functions["run"].container, functions["run"].access) == ("method", "C", "public")


def test_an_equals_sign_ends_a_function_tail_without_a_body():
    """Planted change: `=` not one of the stops of function_tail"""
    functions = _functions("int f(int) = {1};")
    assert functions["f"].has_body is False
    assert functions["after"].has_body is True


def test_a_closing_parenthesis_in_a_function_tail_records_no_function():
    """Planted change: only `,` ends the tail without a record (the `)` test dropped)"""
    assert sorted(_functions("int f(int));")) == ["after"]


def test_the_declarator_starts_after_a_macro_specifier():
    """Planted change: `first = k` after a macro specifier in declaration deleted"""
    symbols = cpp_symbols("_Success_(return != 0) static const int kLimit = 3;" + AFTER)
    assert [(constant.name, constant.kind) for constant in symbols.constants] == [("kLimit", "const")]
    assert [function.name for function in symbols.functions] == ["after"]


def test_an_unclosed_angle_bracket_in_a_type_name_makes_no_type():
    """Planted change: the `return None` of type_head after an unclosed `<` in the name skipped (`if False:`)"""
    symbols = cpp_symbols("struct A<B ;\n{ int x; }" + AFTER)
    assert symbols.types == []
    assert [function.name for function in symbols.functions] == ["after"]


def test_a_statement_gives_each_if_opened_in_its_head_the_body_the_head_opened():
    """statement (the driver's last step for each statement): the #if opened inside the head holds the body the head
    opened, or None when it opened none, and the head's bookkeeping is reset. Planted changes: the holder left
    pending; the list of #ifs opened in the head kept after it"""
    walk = _fresh("void f()\n#if A\n{\n#else\n{\n#endif\n}\n")
    assert walk.statement(0) == 6
    assert walk.frames.kind == "block" and walk.gates[-1][9] is walk.frames
    assert (walk.head_opened, walk.head_ifs) == (None, 0)
    walk = _fresh("int x\n#if A\n;\n#endif\n")
    assert walk.statement(0) == 4
    assert walk.frames.kind == "file" and walk.gates[-1][9] is None


# ---------- a file cut short: read as far as it goes ----------

CUT_AFTER_CONCEPT = "template <class T> concept Small = sizeof(T) < 8;\nvoid kept() {}\ntemplate <class T> concept"
CUT_IN_BASE_LIST = '#include <vector>\nvoid kept() {}\nclass W : public Base\n#include "x.h"\n'


def test_a_file_that_ends_in_template_concept_keeps_what_came_before():
    """The keyword concept as the last token: by_keyword read the token after it past the end (IndexError)"""
    symbols = cpp_symbols(CUT_AFTER_CONCEPT)
    assert [(cpp_type.name, cpp_type.kind) for cpp_type in symbols.types] == [("Small", "concept")]
    assert [function.name for function in symbols.functions] == ["kept"]


def test_a_base_list_that_a_directive_ends_keeps_what_came_before():
    """A base list with no body whose last token is a directive: base_list read the token after the directive past
    the end (IndexError); the directive itself is still read"""
    symbols = cpp_symbols(CUT_IN_BASE_LIST)
    assert symbols.types == []
    assert [function.name for function in symbols.functions] == ["kept"]
    assert [include.written for include in symbols.includes] == ["<vector>", '"x.h"']
    assert [cpp_type.name for cpp_type in cpp_symbols("void kept() {}\nstruct A : B\n#endif\n").types] == []


@pytest.mark.parametrize("source", [CUT_AFTER_CONCEPT, CUT_IN_BASE_LIST], ids=["concept", "base-list"])
def test_headrace_check_of_a_project_with_a_cut_file_gives_a_result(tmp_path, monkeypatch, capsys, source):
    """The product: `headrace check .` on a project that holds such a file ended in an internal error (IndexError)"""
    (tmp_path / "CMakeLists.txt").write_text("project(app CXX)\nadd_executable(app src/main.cpp)\n", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "widget.hpp").write_text(source, encoding="utf-8")
    (tmp_path / "src" / "main.cpp").write_text('#include "widget.hpp"\nint main() { return 0; }\n', encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "."])
    code = cli.main()
    output = capsys.readouterr()
    assert "internal error" not in output.out + output.err
    assert code in (0, 1) and "Check result: ." in output.out and "not checked" not in output.out, (code, output)


VARIED = (
    "namespace a::b { inline namespace v1 { int f(int x) { return x; } } }\n",
    "class C : public B, private virtual D<int> {\npublic:\n  explicit C(int);\n  ~C() override;\n};\n",
    "template <typename T>\nrequires std::integral<T> && (sizeof(T) > 1)\nT twice(T x) { return 2 * x; }\n",
    "template <class T> concept Small = sizeof(T) < 8;\n",
    "#if defined(A)\nstruct S : Base\n#else\nstruct S : Other\n#endif\n{ int x; };\n",
    "class W : public Base\n#include \"x.h\"\n",
    "enum class Color : unsigned { Red = 1, Green, Blue };\ntypedef int (*Fn)(int);\nusing Alias = Color;\n",
    'extern "C" {\nint c_api(void);\n}\nstatic const int kLimit = 3;\n',
    "TEST(Suite, Name) {\n  EXPECT_EQ(1, 1);\n}\nTEST_F(Fixture, Other) { }\n",
    "void f() try { g(); } catch (const std::exception& e) { } catch (...) { }\n",
    "export module app.core:part;\nimport std;\nexport int answer() { return 42; }\n",
    "struct Op { bool operator==(const Op&) const = default; operator bool() const; };\nint x = 1, y[3] = {};\n",
)


def test_no_prefix_of_varied_cpp_makes_the_walk_raise():
    """Every prefix of a dozen varied snippets, cut at each character, is walked without an exception"""
    for source in VARIED:
        for cut in range(len(source) + 1):
            cpp_symbols(source[:cut])


LAYERS = ("cpp_walk_state", "cpp_walk_directives", "cpp_walk_scan", "cpp_walk_types", "cpp_walk_functions",
          "cpp_walk_heads", "cpp_walk")


def _assigned_on_self(function: ast.AST) -> set:
    """The attribute names a function assigns on self (=, +=, annotated, and inside tuple targets)"""
    names = set()
    for node in ast.walk(function):
        targets = node.targets if isinstance(node, ast.Assign) else \
            [node.target] if isinstance(node, (ast.AugAssign, ast.AnnAssign)) else []
        for target in targets:
            for item in ast.walk(target):
                if isinstance(item, ast.Attribute) and isinstance(item.value, ast.Name) and item.value.id == "self":
                    names.add(item.attr)
    return names


def test_every_attribute_a_layer_sets_on_the_walk_is_a_field_of_the_state():
    """Every self.<name> = ... in a layer of the walk (_State and every class built on it, in the seven modules)
    assigns a field that _State.__init__ sets, so the state is declared in one place. Planted change: a new field set
    in cpp_walk_heads.specifier"""
    fields, assigned, layers = None, {}, set()
    for module in LAYERS:
        path = Path(importlib.import_module("headrace." + module).__file__)
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if not isinstance(node, ast.ClassDef):
                continue
            if not issubclass(getattr(importlib.import_module("headrace." + module), node.name), _State):
                continue
            layers.add(node.name)
            for item in node.body:
                if not isinstance(item, ast.FunctionDef):
                    continue
                if node.name == "_State" and item.name == "__init__":
                    fields = _assigned_on_self(item)
                else:
                    for name in _assigned_on_self(item):
                        assigned.setdefault(name, []).append(f"{module}.{node.name}.{item.name}")
    assert layers == {"_State", "_Directives", "_Scan", "_Types", "_Functions", "_Heads", "_Walk"}
    # pairs: balanced's memo (14-12); weight: the weight of the qualified names (repair line R-E); cuts: the records
    # of where the walk reached a limit of the table (line K16 Qt)
    assert len(fields) == 25 and "cuts" in fields and "_seen_namespaces" in fields and "pairs" in fields and "weight" in fields
    assert {name: places for name, places in assigned.items() if name not in fields} == {}
