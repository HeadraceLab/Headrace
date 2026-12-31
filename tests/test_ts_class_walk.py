"""The class walk of the seven languages (the design of methods per class, step 1: W1 and W2; rules M1, M2, T1, T2;
tests G1, G2, T-pin-cpp, T-pin-kotlin): one record per declaration of a type that can hold an implementation, with the
number of functions declared directly in its body, read from the tree-sitter tree. Nothing of methods per class is
visible outside yet: these are the records alone (tests/conformance/class_walk_grid.py holds the grid)."""
from pathlib import Path

import pytest

from conformance.class_walk_grid import EACH_ALONE, GRIDS, PIN_CPP, PIN_KOTLIN, file_text
from headrace import tree_sitter_parser

HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
pytestmark = pytest.mark.skipif(not HAS_TREE_SITTER, reason="the class walk reads the tree-sitter tree")

RECORD_KEYS = {"keyword", "name", "line", "end_line", "members", "bodies", "incomplete"}


def _parse(path: str, code: str):
    from headrace import ts_class_walk
    language = tree_sitter_parser.LANGUAGE_MAP[Path(path).suffix]
    source = code.encode("utf-8")
    hook = tree_sitter_parser._PRE_PARSE.get(language)
    source = hook(source) if hook else source
    tree = tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers[language].parse(source)
    return tree, ts_class_walk.class_records(tree.root_node, language, source, path)


_GRID = [(language, index, n) for language, grid in GRIDS.items() for index in range(len(grid.declarations))
         for n in (20, 21)]


def _id(case):
    language, index, n = case
    declaration = GRIDS[language].declarations[index]
    return f"{language}-{declaration.keyword or 'none'}-{declaration.name or index}-{n}"


@pytest.mark.parametrize("language,index,n", _GRID, ids=[_id(case) for case in _GRID])
def test_grid_g1_each_declaration_counts_the_functions_declared_directly_in_its_body(language, index, n):
    """G1: every kind of declaration (table 4.2) with n counted members of every counted form (table 4.1) and one of
    every form that is not counted: the record of a counted declaration counts exactly those, with and without a body;
    a declaration that is not counted (a TypeScript interface, an ambient class, a .d.ts class, a protocol, a PHP
    interface, a Java annotation type, an enum of C# or C++, a delegate, a forward declaration) gives no record"""
    grid, declaration = GRIDS[language], GRIDS[language].declarations[index]
    text, members, bodies = file_text(language, declaration, n)
    tree, records = _parse(declaration.path or grid.path, text)
    assert not tree.root_node.has_error, text
    if declaration.keyword is None:
        assert records == [], text
        return
    mine = [record for record in records if (record["keyword"], record["name"]) == (declaration.keyword, declaration.name)]
    assert len(mine) == 1, (records, text)
    assert (mine[0]["members"], mine[0]["bodies"], mine[0]["incomplete"]) == (members, bodies, False), text
    assert set(mine[0]) == RECORD_KEYS


@pytest.mark.parametrize("language", sorted(EACH_ALONE))
def test_g2_each_declaration_alone(language):
    """G2 (M2, Q5 to Q9): a C# partial class in two parts, a Swift type and its extension, a Kotlin class and its
    companion object: each declaration is a record of its own, nothing merged"""
    path, code, expected = EACH_ALONE[language]
    tree, records = _parse(path, code)
    assert not tree.root_node.has_error
    assert [(record["keyword"], record["name"], record["members"]) for record in records] == expected


def test_t_one_file_the_same_type_in_two_files_is_counted_in_each():
    """T-one-file (Q9): the walk reads one file: the same partial class in two files gives a record in each"""
    first = _parse("src/A.cs", "partial class P\n{\n    void A() { }\n}\n")[1]
    second = _parse("src/B.cs", "partial class P\n{\n    void B() { }\n    void C() { }\n}\n")[1]
    assert [record["members"] for record in first + second] == [1, 2]


@pytest.mark.parametrize("path,code,line", [
    ("src/C.java", "@Deprecated\npublic class C {\n    void a() {}\n}\n", 2),
    ("src/A.kt", "@Suppress(\"X\")\nclass A {\n    fun a() {}\n}\n", 2),
    ("src/A.swift", "@MainActor\nfinal class A {\n    func a() {}\n}\n", 2),
    ("src/a.ts", "@Component({})\nexport class A {\n  a() {}\n}\n", 2),
    ("src/C.cs", "[Serializable]\npublic class C\n{\n    void A() { }\n}\n", 2),
    ("src/A.php", "<?php\n#[Attr]\nfinal class A\n{\n    public function a() {}\n}\n", 3),
    ("src/c.cpp", "template <class T>\nclass C {\n    void a() {}\n};\n", 2),
])
def test_the_record_is_keyed_on_the_line_of_its_keyword(path, code, line):
    """O1: the line of a record is the declaration's keyword's (as Python's ClassDef.lineno is the line of class),
    not the line of an attribute, an annotation or a template head before it"""
    assert [record["line"] for record in _parse(path, code)[1]] == [line]


def test_every_language_of_the_seven_has_its_table():
    """W1: one table shape for the seven languages (Q3), keyed on tree-sitter's names (JavaScript, TypeScript and
    TSX, Java, Kotlin, C#, Swift, PHP, C++); Go, Rust and Python have none"""
    from headrace.ts_languages import CLASS_RULES, ClassRules
    assert set(CLASS_RULES) == {"javascript", "typescript", "tsx", "java", "kotlin", "c_sharp", "swift", "php", "cpp"}
    assert all(isinstance(rules, ClassRules) for rules in CLASS_RULES.values())


def test_a_language_without_a_table_gives_no_records():
    from headrace import ts_class_walk
    tree = tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers["go"].parse(b"package a\n")
    assert ts_class_walk.class_records(tree.root_node, "go", b"package a\n", "a.go") is None


def test_t_pin_cpp_the_tree_s_count_after_a_macro_it_cannot_read():
    """T-pin-cpp (RD3, the design's F5): a class whose member template ends in macros the grammar cannot read holds 8
    functions; the record is the tree's: marked incomplete (its node holds an error node), with fewer members"""
    path, code, _ = PIN_CPP
    records = _parse(path, code)[1]
    assert [(record["name"], record["incomplete"]) for record in records] == [("G", True)]
    assert records[0]["members"] < 8


@pytest.mark.xfail(strict=True, reason="a known silence (RD3): after a macro tree-sitter-cpp cannot read, the class "
                                       "walk counts what the tree holds; a grammar that reads the form is seen here")
def test_t_pin_cpp_the_true_count():
    path, code, true_count = PIN_CPP
    assert [record["members"] for record in _parse(path, code)[1]] == [true_count]


def test_t_pin_kotlin_a_file_the_grammar_wraps_in_an_error_node():
    """T-pin-kotlin (RD3): a property whose getter carries an annotation on a line of its own makes tree-sitter-kotlin
    wrap the whole file in an error node: the class gets no record"""
    path, code, _ = PIN_KOTLIN
    tree, records = _parse(path, code)
    assert tree.root_node.has_error and records == []


@pytest.mark.xfail(strict=True, reason="a known silence (RD3): tree-sitter-kotlin wraps the file in an error node, so "
                                       "the class has no record; a grammar that reads the form is seen here")
def test_t_pin_kotlin_the_true_count():
    path, code, true_count = PIN_KOTLIN
    assert [(record["name"], record["members"]) for record in _parse(path, code)[1]] == [("Schema", true_count)]


def test_a_cpp_conversion_operator_declared_without_a_body_is_counted():
    """Table 4.1: a conversion operator is a function of the class, with or without a body (the review's mutant 21)"""
    code = "class C {\n    operator bool() const;\n    explicit operator int() const;\n    void f();\n};\n"
    assert [(record["name"], record["members"], record["bodies"]) for record in _parse("src/c.hpp", code)[1]] == [("C", 3, 0)]
