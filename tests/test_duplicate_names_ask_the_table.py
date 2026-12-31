"""The duplicate-name check chooses each family's reader by asking the table, not by comparing the language or the
family with a literal (stream lang-guard-family, cluster C3: duplicate names).

Two sites:
- DuplicationChecker.check: the family whose reader reads the file for duplicate names is the table's (language_checks,
  the cell's reader; none outside the table, and none where the check does not run), and its check is the method named
  after it, _check_<family>: the JVM, Rust, PHP, C#, Swift, C++ and R checks of duplication_families, and Python's,
  JS/TS's and Go's, which compare the top-level function names of the checked file with the shared function table. A
  language read by Python's ast (the cell's engine) hands its check the syntax tree the caller parsed.
- _DuplicationTables._file_tables: each file of the checked file's family (language_family, the table's) is added to
  the tables by the method named after the family, _<family>_entry, where the family row's column
  duplicate_names_exported says the family's files take part by the names their scan entries export (C++, Swift, C#,
  PHP, Rust, JVM), and by _names_entry (their top-level function names) otherwise (Python, JS/TS, Go, R, and any value
  outside the table).

For each site, two halves (the pattern of tests/test_marker_manifest_scan_facts_ask_the_table.py): the answer is the
one main 28f5b6af's comparison gave, for every name of the table, every family by itself and values outside it (main's
answers are written out below); and the table changed at run time changes the answer (a family pointed at another
family's reader, or at a family whose reader is new, runs that reader). The two Go sites that stay (_other_files: a Go
package is its directory; _skip_name: a Go name is exported by its first letter) are not changed here.
"""
import ast

import pytest

from headrace import language_table
from headrace.checkers.duplication import DuplicationChecker
from headrace.checkers.duplication_families import _DuplicationFamilies
from headrace.language_checks import CELLS, languages_running
from headrace.language_table import FAMILY_ROWS, ROWS

NAMES = tuple(row.name for row in ROWS)
FAMILIES = tuple(row.name for row in FAMILY_ROWS)
CHECK = "duplicate names"
# Values outside the table: no name, a family name that is no language's, a grammar name, a title, no hash
OUTSIDE = (None, "", "cobol", "tsx", "c_sharp", "js", "jvm", "Python", ["python"], {})

# ---------- DuplicationChecker.check ----------

# The families whose check main 28f5b6af called by its method (the others' names were read in check itself)
OWN_CHECKS = ("jvm", "rust", "php", "csharp", "swift", "cpp", "r")
# The scan results the Python, JS/TS and Go files are compared with
PROJECT = {"files": [{"path": "b/y.py", "top_level_functions": ["shared", "_private"]},
                     {"path": "b/y.js", "top_level_functions": ["shared"]},
                     {"path": "b/y.ts", "top_level_functions": ["shared"]},
                     {"path": "b/y.go", "top_level_functions": ["Shared", "Method"]},
                     {"path": "a/z.go", "top_level_functions": ["Shared"]}]}
# A sample file of each language (code, path)
SAMPLES = {"python": ("def shared():\n    pass\n\ndef _private():\n    pass\n", "a/x.py"),
           "javascript": ("function shared() {}\n", "a/x.js"),
           "typescript": ("function shared(): void {}\n", "a/x.ts"),
           "go": ("package a\n\nfunc Shared() {}\n\nfunc (t T) Method() {}\n", "a/x.go"),
           "java": ("class A {}\n", "a/A.java"), "kotlin": ("fun a() {}\n", "a/A.kt"),
           "rust": ("pub fn a() {}\n", "a/a.rs"), "php": ("<?php function a() {}\n", "a/a.php"),
           "csharp": ("class A {}\n", "a/A.cs"), "swift": ("class A {}\n", "a/A.swift"),
           "cpp": ("void a() {}\n", "a/a.cpp"), "r": ("a <- function() 1\n", "a/R/a.R")}
# What check gave on main 28f5b6af for each language: the family whose own check it called, or the findings
# (line, message) of the Python, JS/TS and Go files read in check itself
MAIN_CHECK = {
    "python": [(1, "function name 'shared' is already defined in other files: b/y.py")],
    "javascript": [(1, "function name 'shared' is already defined in other files: b/y.js, b/y.ts")],
    "typescript": [(1, "function name 'shared' is already defined in other files: b/y.js, b/y.ts")],
    "go": [(3, "function name 'Shared' is already defined in other files: b/y.go")],
    "java": "jvm", "kotlin": "jvm", "rust": "rust", "php": "php", "csharp": "csharp", "swift": "swift", "cpp": "cpp",
    "r": "r",
}


def _record_checks(monkeypatch, families) -> list:
    """Stand-ins for the _check_<family> of families (set where absent): each records (family, its arguments) and
    returns [family]"""
    called = []

    def stand_in(family):
        def check(self, *args):
            called.append((family, args))
            return [family]
        return check

    for family in families:
        monkeypatch.setattr(DuplicationChecker, f"_check_{family}", stand_in(family), raising=False)
    return called


@pytest.mark.parametrize("language", NAMES)
def test_check_answers_as_main_for_every_language(monkeypatch, language):
    """Each language of the table runs the check main ran for it (every family by itself): the JVM, Rust, PHP, C#,
    Swift, C++ and R checks by their method, with the code, the scan results and the checked path; Python, JS/TS and
    Go compare their top-level function names with the shared function table, with main's findings"""
    called = _record_checks(monkeypatch, OWN_CHECKS)
    code, path = SAMPLES[language]
    found = DuplicationChecker(language).check(code, PROJECT, path)
    expected = MAIN_CHECK[language]
    if isinstance(expected, str):
        assert found == [expected]
        assert called == [(expected, (code, PROJECT, path))]
    else:
        assert called == []
        assert [(item.type, item.line, item.file, item.message) for item in found] == [
            ("duplication", line, path, message) for line, message in expected]


def test_check_hands_python_the_tree_the_caller_parsed():
    """Python's check reads the syntax tree it is given (the code is not parsed again), as main's check did"""
    found = DuplicationChecker("python").check("", PROJECT, "a/x.py", tree=ast.parse("def shared(): pass"))
    assert [(item.line, item.message) for item in found] == [
        (1, "function name 'shared' is already defined in other files: b/y.py")]


def test_check_gives_python_s_parse_error():
    """Python code that does not parse gives its parse error and no finding of names, as on main"""
    found = DuplicationChecker("python").check("def (", PROJECT, "a/x.py")
    assert [(item.type, item.file) for item in found] == [("parse_error", "a/x.py")]


def test_check_hands_no_tree_to_a_language_not_read_by_python_s_ast(monkeypatch):
    """A tree given for a file of another language is not passed on (main's check read it for Python alone)"""
    called = _record_checks(monkeypatch, FAMILIES)
    DuplicationChecker("go").check("package a\n", PROJECT, "a/x.go", tree=ast.parse("def shared(): pass"))
    assert called == [("go", ("package a\n", PROJECT, "a/x.go"))]


@pytest.mark.parametrize("value", OUTSIDE, ids=repr)
def test_check_has_no_finding_outside_the_table(monkeypatch, value):
    """A value outside the table (no hash included) runs no family's check and has no finding, as on main"""
    called = _record_checks(monkeypatch, FAMILIES)
    assert DuplicationChecker(value).check("def shared(): pass\n", PROJECT, "a/x.py") == []
    assert called == []


@pytest.mark.parametrize("family", FAMILIES)
def test_check_runs_the_reader_the_cell_names(monkeypatch, family):
    """The table decides: a Go file whose cell names another family's reader (each family by itself) runs that
    family's check (main compared the language with literals and ran Go's)"""
    called = _record_checks(monkeypatch, FAMILIES)
    monkeypatch.setitem(CELLS, ("go", CHECK), CELLS[("go", CHECK)]._replace(reader=family))
    code, path = SAMPLES["go"]
    assert DuplicationChecker("go").check(code, PROJECT, path) == [family]
    assert called == [(family, (code, PROJECT, path))]


@pytest.mark.parametrize("language", NAMES)
def test_check_runs_a_new_family_s_reader_by_its_name(monkeypatch, language):
    """The table decides, each language by itself: its cell naming a family with no literal anywhere runs that
    family's _check_<family> (with the tree where the cell's engine is Python's ast)"""
    called = _record_checks(monkeypatch, ("newfam",))
    monkeypatch.setitem(CELLS, (language, CHECK), CELLS[(language, CHECK)]._replace(reader="newfam"))
    code, path = SAMPLES[language]
    assert DuplicationChecker(language).check(code, {}, path) == ["newfam"]
    assert [(family, args[:3]) for family, args in called] == [("newfam", (code, {}, path))]


def test_check_hands_the_tree_by_the_cell_s_engine(monkeypatch):
    """The table decides which check receives the tree: a cell of Python's ast engine (here Go's, pointed at Python's
    reader and engine) hands its check the tree the caller parsed"""
    called = _record_checks(monkeypatch, ("python",))
    python = CELLS[("python", CHECK)]
    monkeypatch.setitem(CELLS, ("go", CHECK), CELLS[("go", CHECK)]._replace(engine=python.engine, reader="python"))
    tree = ast.parse("x = 1")
    DuplicationChecker("go").check("package a\n", {}, "a/x.go", tree=tree)
    assert called == [("python", ("package a\n", {}, "a/x.go", tree))]


def test_a_cell_naming_a_family_without_its_check_raises(monkeypatch):
    """The table decides, and a missing reader is an error, not a file without findings: a cell naming a family that
    has no _check_<family> raises AttributeError (main's tolerance of a missing method, R's alone, is not kept: every
    family of the check has its method, test_every_language_of_the_check_has_its_family_s_check)"""
    monkeypatch.setitem(CELLS, ("rust", CHECK), CELLS[("rust", CHECK)]._replace(reader="nofamily"))
    with pytest.raises(AttributeError, match="_check_nofamily"):
        DuplicationChecker("rust").check("pub fn a() {}\n", {}, "a/a.rs")


@pytest.mark.parametrize("language", NAMES)
def test_check_without_scan_results_answers_as_main(monkeypatch, language):
    """Scan results of None are read as none, as on main (`project_map or {}`), each language by itself: a family's
    own check receives {}, and Python, JS/TS and Go have no finding"""
    called = _record_checks(monkeypatch, OWN_CHECKS)
    code, path = SAMPLES[language]
    found = DuplicationChecker(language).check(code, None, path)
    expected = MAIN_CHECK[language]
    if isinstance(expected, str):
        assert called == [(expected, (code, {}, path))]
    else:
        assert (found, called) == ([], [])


def test_check_runs_no_reader_where_the_check_does_not_run(monkeypatch):
    """The table decides: a cell without a reader (a check that does not run for the language) has no finding"""
    called = _record_checks(monkeypatch, FAMILIES)
    monkeypatch.setitem(CELLS, ("rust", CHECK), CELLS[("rust", CHECK)]._replace(engine=None, reader=""))
    assert DuplicationChecker("rust").check("pub fn a() {}\n", {}, "a/a.rs") == []
    assert called == []


def test_every_language_of_the_check_has_its_family_s_check():
    """The mixin that holds the families' own checks is a base of the checker, and every language the check runs for
    has the check its cell names (so the dispatch needs no tolerance of a missing method: main's for R alone,
    `getattr(self, "_check_r", None)`, was never needed)"""
    assert _DuplicationFamilies in DuplicationChecker.__mro__
    readers = {CELLS[(language, CHECK)].reader for language in languages_running(CHECK)}
    assert readers == set(FAMILIES)
    assert all(callable(getattr(DuplicationChecker, f"_check_{reader}", None)) for reader in readers)


# ---------- _DuplicationTables._file_tables ----------

# The scan results the tables are built from: one or more files of each family, and a generated file of each of Go
# and Kotlin (a generated Go file takes part, a generated Kotlin one does not)
TABLE_FILES = [
    {"path": "a/x.py", "top_level_functions": ["foo"]},
    {"path": "a/x.js", "top_level_functions": ["bar"]},
    {"path": "a/y.ts", "functions": ["baz"]},
    {"path": "a/x.go", "top_level_functions": ["Go1"], "exported_functions": [["GoF", "", "pub"]]},
    {"path": "a/X.java", "exported_types": ["JType"], "exported_functions": [], "package": "p"},
    {"path": "a/Y.kt", "exported_functions": [["kf", "Recv"]], "top_level_types": ["Old"], "package": "q"},
    {"path": "a/lib.rs", "exported_functions": [["rf", "", "pub"]], "exported_types": [["RT", "inner", "crate"]],
     "crate": "c", "module": "m"},
    {"path": "a/x.php", "exported_functions": [["pf", "App"]], "exported_types": [["PC", "App"]]},
    {"path": "a/X.cs", "exported_types": [["CsT", "App", "public"], ["CsI", "App", "internal"]]},
    {"path": "a/X.swift", "exported_types": [["SwT", "public"]]},
    {"path": "a/x.cpp", "exported_types": [["ns::CT", "external"]], "exported_functions": [["ns::cf", 1, "external"]]},
    {"path": "a/R/x.R", "top_level_functions": ["rfun"]},
    {"path": "a/gen.kt", "exported_functions": [["genf", ""]], "generated": True, "package": "g"},
    {"path": "a/gen.go", "top_level_functions": ["GenGo"], "generated": True},
]
_EMPTY = ({}, {}, {}, {}, [], {}, [], {}, {})
_JVM = ({"kf": ["a/Y.kt"]}, {"JType": ["a/X.java"], "Old": ["a/Y.kt"]}, {"a/X.java": "p", "a/Y.kt": "q"},
        {"kf": [("a/Y.kt", "Recv")]}, [], {}, [], {}, {})
_JS = ({"bar": ["a/x.js"], "baz": ["a/y.ts"]}, {}, {}, {}, [], {}, [], {}, {})
# What _tables gave on main 28f5b6af for a checker of each language and of values outside the table: the function
# index, the type index, the packages, and the tables the family checks read (_jvm_functions, _rust_crate_local,
# _rust_scopes, _csharp_public, _swift_types, _cpp_gates), each sorted
MAIN_TABLES = {
    "python": ({"foo": ["a/x.py"]}, {}, {}, {}, [], {}, [], {}, {}),
    "javascript": _JS,
    "typescript": _JS,
    "go": ({"GenGo": ["a/gen.go"], "Go1": ["a/x.go"]}, {}, {}, {}, [], {}, [], {}, {}),
    "java": _JVM,
    "kotlin": _JVM,
    "rust": ({"rf": ["a/lib.rs"]}, {"RT": ["a/lib.rs"]}, {"a/lib.rs": ("c", "m")}, {}, [("class", "RT", "a/lib.rs")],
             {("class", "RT", "a/lib.rs"): [("inner",)], ("function", "rf", "a/lib.rs"): [()]}, [], {}, {}),
    "php": ({"app\\pf": ["a/x.php"]}, {"app\\pc": ["a/x.php"]}, {}, {}, [], {}, [], {}, {}),
    "csharp": ({}, {"App.CsI": ["a/X.cs"], "App.CsT": ["a/X.cs"]}, {}, {}, [], {}, [("App.CsT", "a/X.cs")], {}, {}),
    "swift": ({}, {"SwT": ["a/X.swift"]}, {}, {}, [], {}, [], {("SwT", "a/X.swift"): (frozenset({"public"}), ((),))},
              {}),
    "cpp": ({"ns::cf/1": ["a/x.cpp"]}, {"ns::CT": ["a/x.cpp"]}, {}, {}, [], {}, [], {},
            {("ns::CT", "a/x.cpp"): ((),), ("ns::cf/1", "a/x.cpp"): ((),)}),
    "r": ({"rfun": ["a/R/x.R"]}, {}, {}, {}, [], {}, [], {}, {}),
    "": _EMPTY, "cobol": _EMPTY, "tsx": _EMPTY, "c_sharp": _EMPTY, "js": _JS, "jvm": _EMPTY, "Python": _EMPTY,
}


def _sorted(mapping) -> dict:
    return {key: sorted(value) for key, value in sorted(mapping.items())}


def _tables_of(language) -> tuple:
    checker = DuplicationChecker(language)
    index, types, packages = checker._tables({"files": TABLE_FILES})
    return (_sorted(index), _sorted(types), dict(sorted(packages.items())), checker._jvm_functions,
            sorted(checker._rust_crate_local), _sorted(checker._rust_scopes), sorted(checker._csharp_public),
            dict(sorted(checker._swift_types.items())), dict(sorted(checker._cpp_gates.items())))


@pytest.mark.parametrize("language", tuple(MAIN_TABLES), ids=repr)
def test_the_tables_are_main_s_for_every_language(language):
    """The tables of a checker of each language (every family by itself) and of values outside the table are main's"""
    assert _tables_of(language) == MAIN_TABLES[language]


def test_the_tables_of_no_language_raise_as_main():
    """None: main's _usable asked language_for_path, which raised TypeError; so does the branch"""
    with pytest.raises(TypeError):
        _tables_of(None)


def test_the_tables_of_a_value_of_no_hash_are_empty():
    """A value of no hash runs no family's entry and adds nothing, as on main"""
    assert _tables_of(["python"]) == _EMPTY


def _record_entries(monkeypatch, families) -> list:
    """Stand-ins for _<family>_entry of families (set where absent): each records (family, the entry's path)"""
    called = []

    def stand_in(family):
        def entry_of(self, *args):
            called.append((family, args[2]))
        return entry_of

    for family in families:
        monkeypatch.setattr(DuplicationChecker, f"_{family}_entry", stand_in(family), raising=False)
    return called


# The paths of TABLE_FILES that take part for a checker of each family (a generated file of a family of
# GENERATED_OUT_OF_DUPLICATES does not)
FAMILY_PATHS = {"python": ["a/x.py"], "js": ["a/x.js", "a/y.ts"], "go": ["a/x.go", "a/gen.go"],
                "jvm": ["a/X.java", "a/Y.kt"], "rust": ["a/lib.rs"], "php": ["a/x.php"], "csharp": ["a/X.cs"],
                "swift": ["a/X.swift"], "cpp": ["a/x.cpp"], "r": ["a/R/x.R"]}


# The families whose files enter the tables through an entry of their own on main 28f5b6af (its six literals); the
# others' function names were read in _file_tables itself
MAIN_OWN_ENTRIES = ("jvm", "rust", "php", "csharp", "swift", "cpp")


def _family_row(monkeypatch, family: str, **columns) -> None:
    """Replace a family row (or add one) at run time"""
    row = language_table.FAMILY_ROW.get(family) or language_table.FAMILY_ROW["rust"]._replace(name=family)
    monkeypatch.setitem(language_table.FAMILY_ROW, family, row._replace(**columns))


def test_the_column_says_main_s_families():
    """duplicate_names_exported holds the families whose exported names main compared (its six branches, each to the
    family's entry), and only those"""
    assert tuple(row.name for row in FAMILY_ROWS if row.duplicate_names_exported) == MAIN_OWN_ENTRIES


@pytest.mark.parametrize("family", FAMILIES)
def test_a_family_with_the_column_has_its_entry(family):
    """Every family the column names has the entry named after it, and no other family has one (the column is the
    fact the site asks; the method is its reader)"""
    has_entry = callable(getattr(DuplicationChecker, f"_{family}_entry", None))
    assert has_entry == language_table.FAMILY_ROW[family].duplicate_names_exported


@pytest.mark.parametrize("family", FAMILIES)
def test_the_column_sends_a_family_s_files_to_its_entry(monkeypatch, family):
    """The table decides, each family by itself: with duplicate_names_exported set, a file of the checked file's family
    goes to _<family>_entry (main compared the family with six literals)"""
    _family_row(monkeypatch, family, duplicate_names_exported=True)
    called = _record_entries(monkeypatch, (family, "names"))
    _tables_of(language_table.FAMILY_ROW[family].languages[0])
    assert called == [(family, path) for path in FAMILY_PATHS[family]]


@pytest.mark.parametrize("family", FAMILIES)
def test_without_the_column_a_family_s_files_give_their_names(monkeypatch, family):
    """The table decides, each family by itself: without duplicate_names_exported, a file of the family goes to
    _names_entry (its function names), whatever entry the class holds"""
    _family_row(monkeypatch, family, duplicate_names_exported=False)
    called = _record_entries(monkeypatch, (family, "names"))
    _tables_of(language_table.FAMILY_ROW[family].languages[0])
    assert called == [("names", path) for path in FAMILY_PATHS[family]]


# The paths of TABLE_FILES of each language (a file's language by its extension)
LANGUAGE_PATHS = {"python": ["a/x.py"], "javascript": ["a/x.js"], "typescript": ["a/y.ts"],
                  "go": ["a/x.go", "a/gen.go"], "java": ["a/X.java"], "kotlin": ["a/Y.kt", "a/gen.kt"],
                  "rust": ["a/lib.rs"], "php": ["a/x.php"], "csharp": ["a/X.cs"], "swift": ["a/X.swift"],
                  "cpp": ["a/x.cpp"], "r": ["a/R/x.R"]}


@pytest.mark.parametrize("language", NAMES)
def test_a_language_pointed_at_a_new_family_takes_its_entry(monkeypatch, language):
    """The table decides, each language by itself: a language's row pointed at a family with no literal anywhere,
    whose row has the column, sends the language's files to that family's _<family>_entry (no generated file is left
    out: the new family is not of GENERATED_OUT_OF_DUPLICATES)"""
    _family_row(monkeypatch, "newfam", duplicate_names_exported=True)
    monkeypatch.setitem(language_table.ROW, language, language_table.ROW[language]._replace(family="newfam"))
    called = _record_entries(monkeypatch, ("newfam", "names"))
    _tables_of(language)
    assert called == [("newfam", path) for path in LANGUAGE_PATHS[language]]


def test_a_language_pointed_at_another_family_takes_that_family_s_entry(monkeypatch):
    """The table decides: Go's row pointed at the family rust makes a Go file's checker read the Go file through
    Rust's entry (its exported functions, and its crate and module recorded; the generated Go file now takes no part,
    as a generated Rust file does not)"""
    monkeypatch.setitem(language_table.ROW, "go", language_table.ROW["go"]._replace(family="rust"))
    tables = _tables_of("go")
    assert tables[2] == {"a/x.go": ("", "")}
    assert tables[0] == {"GoF": ["a/x.go"]}


class _AllTests:
    """A stand-in for a family's index of test code: every path is test code"""

    @staticmethod
    def is_test(path) -> bool:
        return True


@pytest.mark.parametrize("language, stand_in", [
    ("csharp", ("_csharp_index", lambda self, project_map: _AllTests())),
    ("swift", ("_swift_index", lambda self, project_map: _AllTests())),
    ("php", ("_php_test_file", lambda self, project_map, path: True)),
])
def test_test_code_by_the_family_s_index_takes_no_part(monkeypatch, language, stand_in):
    """C#'s test projects, Swift's test modules and PHP's autoload-dev paths leave their files out of the tables (the
    family's entry asks its index, as main's branches did)"""
    monkeypatch.setattr(DuplicationChecker, *stand_in)
    assert _tables_of(language) == _EMPTY
