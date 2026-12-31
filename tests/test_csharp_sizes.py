"""C# function length with tree-sitter-c-sharp, and the C# lengths of the scan results.

- Tree-sitter records of C# functions (method_declaration, constructor_declaration, destructor_declaration and
  local_function_statement) are keyed on the line of their name, the line csharp_symbols records, and run from there
  to the end of the node (a block body to its closing brace, an expression body to the end of its expression): the
  attributes and the modifiers on the lines before a function are not part of it. A destructor's record is ~ plus
  its name, a verbatim name loses its @, as on the regex side. Operators, conversion operators, accessors, indexers
  and lambdas get no record: lambdas count toward the function that holds them, and the regex rules do not hand
  operators to tree-sitter. Abstract, interface, extern and partial declarations without a body get no record and
  are not declared functions to measure, so they are neither measured nor counted as unread.
- Local functions are read inside method, constructor, destructor and accessor bodies, inside lambdas, and at the top
  level of a file of top-level statements: each is measured on its own and counts toward the function that holds it
  (every C# function is a leaf); one without an enclosing function counts toward no function.
- The C# 14 extension block, which tree-sitter-c-sharp from version 0.24.0 reads as an extension_declaration holding
  its members as methods, and older versions as a constructor named extension holding them as local functions: under
  either, the members are measured at their name lines as the regex rules record them, and nothing else is measured
  (the older versions' constructor record matches no declaration).
- check_file / check_new_code apply max_function_lines and warn_function_lines to C# with tree-sitter; without it,
  for a file larger than HEADRACE_TREE_SITTER_MAX_KB, or when the worker cannot parse it, the check is listed in
  skipped_checks with the Go note's wording and the label C#.
- A C# function the grammar cannot read (an error node inside it that is not confined to one line, or a function
  inside an error node) is not measured, and the file lists "function length for C# (tree-sitter could not read N
  functions of this file)", as for Kotlin, Rust and PHP; an error confined to one line keeps the function's length.
- The Headrace name csharp and the tree-sitter name c_sharp are mapped in one place (tree_sitter_parser
  .tree_sitter_language), which the guard's skipped_checks reads.
"""
import pytest

from headrace import tree_sitter_parser
from headrace.core import CoreChecker
from headrace.scanner import FUNCTION_LENGTH_FAMILIES, ProjectScanner
from headrace.scanning import ProjectScanning

from _csharp_sizes import (CS_FILE, SOURCE, RECORDS, FUNCTIONS, MEASURED, UNMEASURED, PROGRAM, EXTENSION,
                           ONE_LINE_ERROR, MODERN, _project, _entry, _method, _class, _guard, _records)
from _csharp_sizes import no_tree_sitter  # noqa: F401  (a pytest fixture)


@pytest.fixture
def csharp_grammar(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_c_sharp")
    if "c_sharp" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for C# cannot be loaded")


def test_samples_have_the_sizes_they_claim():
    assert len(SOURCE.splitlines()) == 49
    assert len(PROGRAM.splitlines()) == 8
    assert len(EXTENSION.splitlines()) == 11
    assert len(_method("Run", 60).splitlines()) == 60
    assert len(ONE_LINE_ERROR.splitlines()) == 2 + 57 + 2
    assert len(MODERN.splitlines()) == 62


def test_the_project_is_a_csharp_project(tmp_path):
    assert _guard(tmp_path).language == "csharp"


# ---------- 1. The names and the language lists ----------

def test_csharp_joins_the_function_length_families():
    assert "csharp" in FUNCTION_LENGTH_FAMILIES


def test_the_headrace_and_tree_sitter_names_are_mapped_in_one_place():
    """Mutant: a set keyed on csharp (or a helper that returns the Headrace name) makes the parser rule or the guard's
    pre-parse miss C# silently"""
    assert tree_sitter_parser.tree_sitter_language("csharp") == "c_sharp"
    for language in ("java", "kotlin", "rust", "php", "go", "cpp", "javascript"):
        assert tree_sitter_parser.tree_sitter_language(language) == language
    assert tree_sitter_parser.counts_unread_functions("csharp")
    assert not tree_sitter_parser.counts_unread_functions("c_sharp")
    assert all(tree_sitter_parser.counts_unread_functions(language)
               for language in ("go", "java", "kotlin", "rust", "php"))


def test_csharp_reads_names_and_unreadable_functions_as_php_does():
    from headrace.language_table import GRAMMAR_ROW, grammar_row
    assert all(GRAMMAR_ROW[grammar].record_from_name_line for grammar in ("c_sharp", "php"))
    assert all(GRAMMAR_ROW[grammar].error_functions_unread for grammar in ("c_sharp", "php"))
    assert tree_sitter_parser._FUNCTION_BODIES["c_sharp"] == "block"
    # the facts are keyed on the tree-sitter name: csharp, the Headrace name, has no grammar row
    assert grammar_row("csharp") is None


# ---------- 2. Records ----------

def test_csharp_records_are_keyed_on_the_line_of_the_name(csharp_grammar):
    assert _records(SOURCE) == RECORDS


def test_every_csharp_record_matches_a_function_of_the_regex_rules(csharp_grammar):
    from headrace.csharp_symbols import csharp_symbols
    assert [(f.name, f.line) for f in csharp_symbols(SOURCE).functions if f.has_body and f.kind != "operator"] == [
        (name, line) for name, line, _ in RECORDS]


def test_csharp_records_carry_no_nesting(csharp_grammar):
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("a.cs", SOURCE)
    assert all("nested_functions" not in f and "own_lines" not in f for f in result.functions)


def test_a_csharp_name_on_the_line_after_its_modifiers_is_the_key(csharp_grammar):
    assert _records("class C\n{\n    [Obsolete]\n    public static\n    void\n    Split()\n    {\n    }\n}\n") == [
        ("Split", 6, 3)]


def test_a_destructor_record_is_named_with_its_tilde(csharp_grammar):
    """Mutant: the plain name field (Base) matches no declaration (~Base), so the destructor is never measured"""
    assert _records("class Base\n{\n    ~Base()\n    {\n    }\n}\n") == [("~Base", 3, 3)]


def test_a_verbatim_name_loses_its_at_sign(csharp_grammar):
    assert _records("class C\n{\n    void @class()\n    {\n    }\n}\n") == [("class", 3, 3)]


@pytest.mark.parametrize("code", [
    "abstract class B\n{\n    protected abstract int Shape();\n}\n",
    "interface I\n{\n    void Run();\n}\n",
    "partial class P\n{\n    partial void Hook();\n}\n",
    "class N\n{\n    [DllImport(\"x\")]\n    static extern int Native();\n}\n",
    "class L\n{\n    void M()\n    {\n        static extern int Local();\n    }\n}\n",
])
def test_declarations_without_a_body_have_no_record(csharp_grammar, code):
    """Mutant: without bodiless, each would get a record of one line (and Local's holder keeps its own)"""
    assert [name for name, _, _ in _records(code)] in ([], ["M"])


@pytest.mark.parametrize("code", [
    "class C\n{\n    public static C operator +(C a, C b)\n    {\n        return a;\n    }\n}\n",
    "class C\n{\n    public static implicit operator int(C c)\n    {\n        return 1;\n    }\n}\n",
    "class C\n{\n    int this[int i]\n    {\n        get { return i; }\n    }\n}\n",
    "class C\n{\n    int P\n    {\n        get\n        {\n            return 1;\n        }\n    }\n}\n",
    "class C\n{\n    event System.EventHandler E\n    {\n        add { }\n        remove { }\n    }\n}\n",
    "class C\n{\n    System.Func<int> f = () =>\n    {\n        return 1;\n    };\n}\n",
])
def test_operators_accessors_and_lambdas_have_no_record(csharp_grammar, code):
    assert _records(code) == []


def test_local_functions_are_read_in_every_kind_of_body(csharp_grammar):
    """Mutant: reading local_function_statement only where methods are declared misses each of these"""
    code = (
        "class C\n"                                     # 1
        "{\n"                                           # 2
        "    public C()\n"                              # 3
        "    {\n"                                       # 4
        "        int InCtor() => 1;\n"                  # 5
        "    }\n"                                       # 6
        "    ~C()\n"                                    # 7
        "    {\n"                                       # 8
        "        int InDtor() => 1;\n"                  # 9
        "    }\n"                                       # 10
        "    int P\n"                                   # 11
        "    {\n"                                       # 12
        "        set\n"                                 # 13
        "        {\n"                                   # 14
        "            void InSet() { }\n"                # 15
        "        }\n"                                   # 16
        "    }\n"                                       # 17
        "    void M()\n"                                # 18
        "    {\n"                                       # 19
        "        System.Func<int> f = () => { int InLambda() => 1; return InLambda(); };\n"  # 20
        "        if (true)\n"                           # 21
        "        {\n"                                   # 22
        "            int InBlock()\n"                   # 23
        "            {\n"                               # 24
        "                int Deeper() => 2;\n"          # 25
        "                return Deeper();\n"            # 26
        "            }\n"                               # 27
        "        }\n"                                   # 28
        "    }\n"                                       # 29
        "}\n"                                           # 30
    )
    assert _records(code) == [("C", 3, 4), ("InCtor", 5, 1), ("~C", 7, 4), ("InDtor", 9, 1), ("InSet", 15, 1),
                              ("M", 18, 12), ("InLambda", 20, 1), ("InBlock", 23, 5), ("Deeper", 25, 1)]
    from headrace.csharp_symbols import csharp_symbols
    assert [(f.name, f.line) for f in csharp_symbols(code).functions] == [
        (name, line) for name, line, _ in _records(code)]


def test_local_functions_of_top_level_statements_are_read(csharp_grammar):
    assert _records(PROGRAM) == [("Top", 3, 4), ("Other", 8, 1)]
    from headrace.csharp_symbols import csharp_symbols
    assert [(f.name, f.line, f.container) for f in csharp_symbols(PROGRAM).functions] == [
        ("Top", 3, ""), ("Other", 8, "")]


def test_the_members_of_an_extension_block_are_measured_at_their_name_lines(csharp_grammar):
    from headrace.csharp_symbols import csharp_symbols
    declared = [(f.name, f.line) for f in csharp_symbols(EXTENSION).functions]
    assert declared == [("IsBlank", 5), ("Make", 6)]
    details, reason = tree_sitter_parser.declared_function_details("a.cs", EXTENSION, declared)
    assert reason is None and details == {("IsBlank", 5): (1, 0, 1), ("Make", 6): (4, 0, 4)}


# ---------- 3. Declared functions ----------

def test_declared_csharp_functions_come_from_csharp_symbols():
    """No JS rule reads a C# file; the functions without a body and the operators are not declared functions to
    measure. Mutant: handing the operators over counts them as unread (tree-sitter gives them no record)"""
    assert CoreChecker._declared_functions(SOURCE, "csharp") == [(name, line) for name, line, _ in RECORDS]


def test_a_language_without_function_lengths_still_declares_no_functions():
    code = "function js() {\n}\nconst arrow = () => {\n};\n"
    for language in ("zig", "ruby"):
        assert CoreChecker._declared_functions(code, language) == [], language


# ---------- 4. Scan entries ----------

def test_scan_without_tree_sitter_gives_the_csharp_functions_and_no_lengths(tmp_path, no_tree_sitter):  # noqa: F811  (the fixture)
    root = _project(tmp_path, {CS_FILE: SOURCE})
    entry = _entry(ProjectScanner(root, "csharp", gitignore=None).scan(), CS_FILE)
    assert entry["functions"] == FUNCTIONS
    assert entry["function_lines"] == UNMEASURED


def test_scan_with_tree_sitter_measures_the_functions(tmp_path, csharp_grammar):
    root = _project(tmp_path, {CS_FILE: SOURCE})
    project_map = ProjectScanner(root, "csharp", gitignore=None).scan()
    entry = _entry(project_map, CS_FILE)
    assert entry["functions"] == FUNCTIONS
    assert entry["function_lines"] == MEASURED
    assert "warning" not in entry
    assert entry["nested_functions"] == {} and entry["own_function_lines"] == {}
    assert project_map["functions"]["Serve"]["function_kind"] == "leaf"


def test_a_name_declared_twice_is_judged_by_its_longest_function(tmp_path, csharp_grammar):
    code = _class(_method("Close", 4), name="A") + _class(_method("Close", 9), name="B")
    root = _project(tmp_path, {CS_FILE: code})
    entry = _entry(ProjectScanner(root, "csharp", gitignore=None).scan(), CS_FILE)
    assert entry["functions"] == ["Close", "Close"] and entry["function_lines"] == {"Close": 9}


def test_the_functions_of_a_generated_csharp_file_are_not_measured(tmp_path, csharp_grammar):
    code = "// <auto-generated/>\n" + _class(_method("Encode", 60))
    root = _project(tmp_path, {"src/App/Proto.cs": code})
    entry = _entry(ProjectScanner(root, "csharp", gitignore=None).scan(), "src/App/Proto.cs")
    assert entry["generated"] is True and entry["function_lines"] == {"Encode": 0}


def test_scan_caches_keep_the_csharp_lengths(tmp_path, csharp_grammar):
    root = _project(tmp_path, {CS_FILE: SOURCE})
    for _ in range(2):  # the second scan of each kind reads the cache the first one wrote
        for project_map in (ProjectScanning(root, "csharp", gitignore=None).project_map,
                            ProjectScanning(root, "csharp", gitignore=None).scan_parallel()):
            entry = _entry(project_map, CS_FILE)
            assert entry["functions"] == FUNCTIONS and entry["function_lines"] == MEASURED


def test_the_zero_lengths_of_a_scan_are_the_unmeasured_kinds_only(tmp_path, csharp_grammar):
    """Attributed methods, destructors and local functions were the zero lengths before C# joined the name-line
    languages: with tree-sitter every function with a body is measured"""
    root = _project(tmp_path, {CS_FILE: SOURCE, "Program.cs": PROGRAM})
    project_map = ProjectScanner(root, "csharp", gitignore=None).scan()
    for path in (CS_FILE, "Program.cs"):
        assert all(length > 0 for length in _entry(project_map, path)["function_lines"].values()), path
