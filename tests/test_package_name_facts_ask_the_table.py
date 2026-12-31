"""The facts the forbidden package rules asked by comparing a language with a literal now ask the table of languages
(stream lang-guard-family, cluster C2: forbidden package names).

Four columns of the family rows (language_table.FamilyRow), each read through the row of the language's family (a
value outside the table, a family name given as a language among them, has no row and takes the default):
- package_separator: the separator on whose boundaries an import name lies under a forbidden_packages entry
  (_DependencyPackages._matches): "." for Python, Java and Kotlin, C# and Swift, "::" for Rust, "\\" for PHP, none for
  C++ and R (compared exactly), "/" (the default) for Go, JS/TS and any value outside the table;
- package_kind_prefix: the pattern of the kind prefix an import name may carry, which _matches leaves out (PHP's
  function: and const: with a name after them, C#'s static:, any Swift declaration import's kind); none by default;
- package_name_rule: the name of the rule by which an import name becomes the name compared,
  _DependencyPackages._package_name_<rule> (_package_name): "js_specifier" (the default: JS/TS, Java and Kotlin, and
  any value outside the table, as on main), "as_written" (Python and Go, one rule), otherwise the family's own;
- package_names_by_index: an import of the family is compared, shown and judged external through the family's own
  index, _DependencyPackages._import_names_<family> (_package_violations: Rust's external path, C++'s include, C#'s
  resolved using); the other families by _package_name and _is_external over the names as written.

For each site, two halves (the pattern of tests/test_marker_manifest_scan_facts_ask_the_table.py): the answer is the one
main 28f5b6af's comparisons gave, for every name of the table, every family by itself and values outside it (the
_main_* functions below are main's code, written out once here); and a row changed at run time changes the answer
(the table decides, not a literal beside the code).
"""
import types

import pytest

from headrace import language_table
from headrace.checkers.dependency import DependencyChecker
from headrace.checkers.dependency_packages import _DependencyPackages
from headrace.language_table import FAMILY_ROWS, ROWS

NAMES = tuple(row.name for row in ROWS)
FAMILIES = tuple(row.name for row in FAMILY_ROWS)
# Every language and family name, the titles (a name in another case: R, C++), and values outside the table
VALUES = tuple(dict.fromkeys(NAMES + FAMILIES + tuple(row.title for row in ROWS) + (
    None, "", "cobol", "tsx", "c_sharp", "CPP", "Rust", "JS", "Python", "SWIFT")))
# Values of no hash
UNHASHABLE = ([], {}, ["rust"], ["php"])


def _replace(monkeypatch, family: str, **columns) -> None:
    """The family row of family with columns changed, for the test's duration"""
    monkeypatch.setitem(language_table.FAMILY_ROW, family, language_table.FAMILY_ROW[family]._replace(**columns))


def _replace_language(monkeypatch, language: str, **columns) -> None:
    """The language row of language with columns changed, for the test's duration"""
    monkeypatch.setitem(language_table.ROW, language, language_table.ROW[language]._replace(**columns))


def _outcome(function, *arguments):
    """What a call gives: its value, or the type of what it raised"""
    try:
        return function(*arguments)
    except Exception as error:  # noqa: BLE001  (the comparison is of outcomes)
        return ("raised", type(error))


# ---------- main's code, written out ----------

_MAIN_PHP_KINDS = ("function", "const")


def _main_package_name(name, language):
    """_DependencyPackages._package_name on main 28f5b6af"""
    from headrace.cpp_projects import parse_include
    if language == "r":
        kind, _, rest = name.partition(":")
        return (rest.split("::", 1)[0] or None) if kind == "package" else None
    if language == "rust":
        return (name[2:] if name.startswith("::") else name) or None
    if language == "csharp":
        name = name[len("global:"):] if name.startswith("global:") else name
        return name or None
    if language == "cpp":
        path = parse_include(name)[1].strip("/")
        first = path.split("/", 1)[0]
        if "/" not in path:
            first = first.rsplit(".", 1)[0] if "." in first[1:] else first
        return first or None
    if language == "swift":
        for prefix in ("testable:", "exported:"):
            if name.startswith(prefix):
                name = name[len(prefix):]
        return name or None
    if language == "php":
        if not name or name.startswith("."):
            return None
        kind, _, rest = name.partition(":")
        if rest and kind in _MAIN_PHP_KINDS:
            return f"{kind}:{rest.lstrip(chr(92))}" if rest.lstrip(chr(92)) else None
        return name.lstrip("\\") or None
    if not name or name.startswith("."):
        return None
    if language in ("python", "go"):
        return name
    if name.startswith("node:"):
        name = name[len("node:"):]
    if not name or name.startswith(("/", ".", "#")) or ":" in name:
        return None
    return name


def _main_matches(entry, name, language):
    """_DependencyPackages._matches on main 28f5b6af (JVM_LANGUAGES written out)"""
    if language == "php":
        kind, _, rest = name.partition(":")
        if rest and kind in _MAIN_PHP_KINDS:
            name = rest
        return name == entry or name.startswith(entry + "\\")
    if language == "csharp":
        name = name[len("static:"):] if name.startswith("static:") else name
        return name == entry or name.startswith(entry + ".")
    if language == "swift":
        kind, separator, rest = name.partition(":")
        name = rest if separator else name
        return name == entry or name.startswith(entry + ".")
    if language in ("cpp", "r"):
        return name == entry
    separator = "." if language == "python" or language in ("java", "kotlin") else "::" if language == "rust" else "/"
    return name == entry or name.startswith(entry + separator)


def _main_path(language) -> str:
    """The path main's _package_violations took for an import of the language"""
    if language == "rust":
        return "rust"
    if language == "cpp":
        return "cpp"
    if language == "csharp":
        return "csharp"
    return "written"


# ---------- _package_name: package_name_rule ----------

# Import names that reach every branch of every family's rule: empty, relative, absolute, URLs and #subpaths, node:,
# Rust's leading ::, C#'s global: and static:, C++'s recorded and written includes, Swift's attributes and kinds, PHP's
# leading \\ and kinds, R's package: and source: references, and plain dotted, slashed and scoped names
_IMPORT_NAMES = ("", ".", ".x", "./a", "../a", "/abs", "#sub", "node:fs", "node:", "node:/x", "https://x.org/a", "a:b",
                 "::std::io", "::", "std::io", "global:System.IO", "global:", "static:System.Math", "local:a/b.h",
                 "system:vector", "local:", '"x/y.h"', "<vector>", "x.h", ".h", "sqlite3.h", "QtCore/QWidget",
                 "/zlib/zlib.h", "testable:Foo", "exported:Bar", "testable:", "struct:Foundation.Date",
                 "\\Illuminate\\Support", "\\", "function:\\A\\b", "function:\\", "function:", "const:A\\B",
                 "package:stats", "package:dplyr::filter", "package:", "source:x.R", "lodash", "lodash/fp",
                 "@scope/name", "java.util.List", "github.com/x/y", "sqlalchemy.orm", None)


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_the_package_name_is_main_s(language):
    for name in _IMPORT_NAMES:
        got = _outcome(_DependencyPackages._package_name, name, language)
        assert got == _outcome(_main_package_name, name, language), (name, language)


def test_the_package_name_through_an_instance_is_the_class_s():
    checker = DependencyChecker.__new__(DependencyChecker)
    for language in NAMES:
        for name in _IMPORT_NAMES[:-1]:
            assert checker._package_name(name, language) == _main_package_name(name, language), (name, language)


def _rules() -> set:
    """Every value of package_name_rule: each family row's, and the default a value outside the table takes"""
    default = language_table.FamilyRow._field_defaults["package_name_rule"]
    return {row.package_name_rule for row in FAMILY_ROWS} | {default}


def test_every_value_of_the_rule_column_names_an_existing_rule():
    """The missing symbol: the site calls _DependencyPackages._package_name_<rule> for the rule the family row names
    (or the default): each value of the column, the default included, has its rule"""
    for rule in _rules():
        assert callable(getattr(_DependencyPackages, f"_package_name_{rule}", None)), rule


def test_a_rule_the_module_does_not_have_fails_the_lookup(monkeypatch):
    """A row naming a rule that does not exist fails at the lookup, rather than any other rule being taken"""
    _replace(monkeypatch, "python", package_name_rule="no_such_rule")
    with pytest.raises(AttributeError):
        _DependencyPackages._package_name("a", "python")


def test_the_package_name_asks_the_family_row(monkeypatch):
    """Mutant: `if language == "php"` (or any family's comparison) again, a family's rule named after the language, or
    two families' rules swapped"""
    name = "\\Illuminate\\Support"
    assert _DependencyPackages._package_name(name, "java") == name
    _replace_language(monkeypatch, "java", family="php")
    assert _DependencyPackages._package_name(name, "java") == "Illuminate\\Support"
    assert _DependencyPackages._package_name("::std::io", "go") == "::std::io"
    _replace_language(monkeypatch, "go", family="rust")
    assert _DependencyPackages._package_name("::std::io", "go") == "std::io"
    assert _DependencyPackages._package_name("package:stats", "r") == "stats"
    _replace_language(monkeypatch, "r", family="python")
    assert _DependencyPackages._package_name("package:stats", "r") == "package:stats"
    _replace_language(monkeypatch, "typescript", family="r")
    assert _DependencyPackages._package_name("package:stats", "typescript") == "stats"
    assert _DependencyPackages._package_name("package:stats", "javascript") is None


def test_the_package_name_asks_the_rule_column(monkeypatch):
    """Mutant: package_name_rule not read (each family's rule named after the family, or JS/TS's rule for every
    family)"""
    assert _DependencyPackages._package_name("node:fs", "python") == "node:fs"
    _replace(monkeypatch, "python", package_name_rule="js_specifier")
    assert _DependencyPackages._package_name("node:fs", "python") == "fs"
    assert _DependencyPackages._package_name("a:b", "python") is None
    _replace(monkeypatch, "cpp", package_name_rule="js_specifier")
    assert _DependencyPackages._package_name("QtCore/QWidget", "cpp") == "QtCore/QWidget"
    assert _DependencyPackages._package_name("a:b", "java") is None
    _replace(monkeypatch, "jvm", package_name_rule="as_written")
    assert _DependencyPackages._package_name("a:b", "java") == "a:b"


# ---------- _matches: package_separator and package_kind_prefix ----------

_ENTRIES = ("a", "a.b", "a::b", "A\\B", "Foundation", "Darwin", "stats", "QtCore", "lodash", "System", "", "static:",
            "function:", "x:", "a/b")
_COMPARED = ("a", "a.b", "a.b.c", "a/b", "a/b/c", "a::b", "a::b::c", "A\\B", "A\\B\\c", "A\\Bc", "function:A\\B",
             "function:A\\B\\c", "function:", "const:A\\B", "const:", "method:A\\B", "static:System", "static:System.Math",
             "static:", "global:System", "struct:Foundation.Date", "Foundation.Date", "Darwin.C", "func:Darwin", "x:",
             ":", ":a", "stats", "statsmodels", "stats::x", "QtCore", "QtWidgets", "QtCore/x", "lodash", "lodash/fp",
             "lodashx", "System.IO", "", "a.", "a::",
             # a kind inside the name, not at its start (the kind prefix is matched at the start)
             "a\\function:b", "a.static:b", "a.b:c", "a\\const:b\\c")


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_matches_is_main_s(language):
    for entry in _ENTRIES:
        for name in _COMPARED:
            got = _outcome(_DependencyPackages._matches, entry, name, language)
            assert got == _outcome(_main_matches, entry, name, language), (entry, name, language)


@pytest.mark.parametrize("language", NAMES)
def test_the_matching_entry_is_main_s(language):
    checker = DependencyChecker.__new__(DependencyChecker)
    for name in _COMPARED:
        matching = [entry for entry in _ENTRIES if _main_matches(entry, name, language)]
        expected = max(matching, key=len) if matching else None
        assert checker._matching_entry(list(_ENTRIES), name, language) == expected, (name, language)


def test_matches_asks_the_separator_column(monkeypatch):
    """Mutant: `language == "python" or language in JVM_LANGUAGES` (or any family's separator) again, or two families'
    separators swapped"""
    match = _DependencyPackages._matches
    assert not match("A", "A/B", "php") and match("A", "A\\B", "php")
    _replace(monkeypatch, "php", package_separator="/")
    assert match("A", "A/B", "php") and not match("A", "A\\B", "php")
    assert not match("stats", "stats.x", "r")
    _replace(monkeypatch, "r", package_separator=".")
    assert match("stats", "stats.x", "r")
    _replace(monkeypatch, "rust", package_separator=None)
    assert not match("a", "a::b", "rust") and match("a", "a", "rust")
    _replace(monkeypatch, "js", package_separator="::")
    assert match("a", "a::b", "typescript") and not match("a", "a/b", "javascript")


def test_matches_asks_the_language_s_family(monkeypatch):
    """Mutant: the separator chosen by the language's name (a language that is no family's name), or by language_family
    (a family name given as a language would then have a row)"""
    match = _DependencyPackages._matches
    assert not match("a", "a.b", "go") and match("a", "a.b", "kotlin") and not match("a", "a.b", "jvm")
    _replace_language(monkeypatch, "go", family="python")
    _replace_language(monkeypatch, "kotlin", family="cpp")
    assert match("a", "a.b", "go") and not match("a", "a.b", "kotlin") and match("a", "a.b", "java")


def test_matches_asks_the_kind_column(monkeypatch):
    """Mutant: a kind prefix dropped by `language == "csharp"` (or PHP's or Swift's comparison) again, or two families'
    kinds swapped"""
    match = _DependencyPackages._matches
    assert match("System.Math", "static:System.Math", "csharp")
    _replace(monkeypatch, "csharp", package_kind_prefix=None)
    assert not match("System.Math", "static:System.Math", "csharp")
    assert not match("A", "struct:A.B", "php")
    _replace(monkeypatch, "php", package_kind_prefix="[^:]*:")
    assert match("A", "struct:A\\B", "php") and match("", "function:", "php")
    _replace(monkeypatch, "python", package_kind_prefix="static:")
    assert match("a.b", "static:a.b.c", "python") and not match("a.b", "struct:a.b.c", "python")


def test_the_php_kinds_are_said_once():
    """PHP's import kinds are one tuple of the table: the PHP name rule's _PHP_KINDS is that tuple, and the PHP row's
    package_kind_prefix is built from it (a kind with a name after it is left out of the comparison)"""
    from headrace.checkers.dependency_packages import _PHP_KINDS
    assert _PHP_KINDS is language_table.PHP_IMPORT_KINDS
    assert language_table.FAMILY_ROW["php"].package_kind_prefix == \
        rf"(?:{'|'.join(language_table.PHP_IMPORT_KINDS)}):(?!\Z)"


# ---------- _package_violations: package_names_by_index ----------

class _Chosen(Exception):
    """Raised by a stand-in with the name of the path the site chose"""


class _Index:
    """An index of a family whose every method raises _Chosen with the family's name"""

    def __init__(self, name):
        self.name = name

    def __getattr__(self, _attribute):
        def chosen(*_arguments, **_keywords):
            raise _Chosen(self.name)
        return chosen


@pytest.fixture
def choosing_checker(monkeypatch):
    """A checker whose paths each raise _Chosen with their name: Rust's, C++'s and C#'s indexes, the C++ include's
    name, and _package_name for the names as written"""
    def chosen(name):
        def path(*_arguments, **_keywords):
            raise _Chosen(name)
        return path
    monkeypatch.setattr(_DependencyPackages, "_package_name", staticmethod(chosen("written")))
    monkeypatch.setattr(_DependencyPackages, "_cpp_package_name", chosen("cpp"))
    checker = DependencyChecker.__new__(DependencyChecker)
    checker.forbidden_packages = ["x"]
    ctx = types.SimpleNamespace(resolution=types.SimpleNamespace(
        rust_crates=_Index("rust"), cpp_projects=_Index("cpp"), csharp_projects=_Index("csharp")))
    return checker, ctx


def _path_of(choosing, language) -> str:
    checker, ctx = choosing
    with pytest.raises(_Chosen) as chosen:
        checker._package_violations(ctx, "a.x", "unknown", [], [(1, ["n"])], language)
    return str(chosen.value)


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_the_path_of_an_import_is_main_s(choosing_checker, language):
    assert _path_of(choosing_checker, language) == _main_path(language)


def test_every_family_compared_through_its_index_has_its_names():
    """The site calls _DependencyPackages._import_names_<family> for a family whose row says its imports are compared
    through its own index: each such family has it"""
    by_index = [row.name for row in FAMILY_ROWS if row.package_names_by_index]
    assert by_index == ["rust", "csharp", "cpp"]
    for family in by_index:
        assert callable(getattr(_DependencyPackages, f"_import_names_{family}", None)), family


def test_the_path_asks_the_family_row(choosing_checker, monkeypatch):
    """Mutant: `language == "rust"` (or C++'s or C#'s comparison) again, the column not read, or two families' paths
    swapped"""
    _replace_language(monkeypatch, "go", family="rust")
    _replace_language(monkeypatch, "rust", family="cpp")
    _replace_language(monkeypatch, "kotlin", family="csharp")
    assert [_path_of(choosing_checker, language) for language in ("go", "rust", "kotlin", "java")] == \
        ["rust", "cpp", "csharp", "written"]
    _replace(monkeypatch, "cpp", package_names_by_index=False)
    assert _path_of(choosing_checker, "rust") == "written" and _path_of(choosing_checker, "cpp") == "written"
    assert _path_of(choosing_checker, "csharp") == "csharp"


# ---------- the table decides, for every language and every family by itself ----------

# The first language of each family: the language whose answers stand for the family's rule
_FIRST = {row.name: row.languages[0] for row in FAMILY_ROWS}


@pytest.mark.parametrize("language", NAMES)
def test_each_language_pointed_at_every_other_family_takes_that_family_s_rule(language, monkeypatch):
    """For every language, and every family it does not belong to: the language's row pointed at the family gives the
    family's answers in _package_name and _matches (each family's answers taken first, from its first language). A
    literal put back for any one language or family keeps the old answer and fails here"""
    own = language_table.ROW[language].family
    names = {family: [_outcome(_DependencyPackages._package_name, name, _FIRST[family]) for name in _IMPORT_NAMES]
             for family in FAMILIES}
    matched = {family: [_DependencyPackages._matches(entry, name, _FIRST[family]) for entry in _ENTRIES
                        for name in _COMPARED] for family in FAMILIES}
    for family in FAMILIES:
        if family == own:
            continue
        _replace_language(monkeypatch, language, family=family)
        assert [_outcome(_DependencyPackages._package_name, name, language) for name in _IMPORT_NAMES] == \
            names[family], family
        assert [_DependencyPackages._matches(entry, name, language) for entry in _ENTRIES for name in _COMPARED] == \
            matched[family], family


@pytest.mark.parametrize("language", NAMES)
def test_each_language_pointed_at_every_other_family_takes_that_family_s_path(choosing_checker, language,
                                                                               monkeypatch):
    """For every language, and every family it does not belong to: the language's row pointed at the family takes the
    family's path in _package_violations (its index, or the names as written)"""
    own = language_table.ROW[language].family
    for family in FAMILIES:
        if family == own:
            continue
        _replace_language(monkeypatch, language, family=family)
        assert _path_of(choosing_checker, language) == _main_path(_FIRST[family]), family


@pytest.mark.parametrize("family", FAMILIES)
def test_each_family_s_separator_and_kind_are_its_row_s(family, monkeypatch):
    """For every family: a separator and a kind prefix set at run time are the ones its languages compare by"""
    _replace(monkeypatch, family, package_separator="@", package_kind_prefix="zz:")
    for language in language_table.FAMILY_ROW[family].languages:
        assert _DependencyPackages._matches("a", "a@b", language), language
        assert _DependencyPackages._matches("a", "zz:a@b", language), language
        assert not _DependencyPackages._matches("a", "a.b", language), language
    _replace(monkeypatch, family, package_separator=None, package_kind_prefix=None)
    for language in language_table.FAMILY_ROW[family].languages:
        assert not _DependencyPackages._matches("a", "a@b", language), language
        assert not _DependencyPackages._matches("a", "zz:a", language), language


@pytest.mark.parametrize("family", FAMILIES)
def test_each_family_s_rule_is_its_row_s(family, monkeypatch):
    """For every family, and every value of the rule column: the family row naming the rule gives its languages that
    rule's answers"""
    languages = language_table.FAMILY_ROW[family].languages
    for rule in sorted(_rules()):
        expected = [_outcome(getattr(_DependencyPackages, f"_package_name_{rule}"), name) for name in _IMPORT_NAMES]
        _replace(monkeypatch, family, package_name_rule=rule)
        for language in languages:
            assert [_outcome(_DependencyPackages._package_name, name, language) for name in _IMPORT_NAMES] == \
                expected, (language, rule)


@pytest.mark.parametrize("family", FAMILIES)
def test_each_family_s_index_path_is_its_row_s(choosing_checker, family, monkeypatch):
    """For every family: package_names_by_index turned off gives its languages the path of the names as written;
    turned on where the family has no _import_names_<family>, the lookup fails rather than any other family's path
    being taken"""
    languages = language_table.FAMILY_ROW[family].languages
    _replace(monkeypatch, family, package_names_by_index=False)
    for language in languages:
        assert _path_of(choosing_checker, language) == "written", language
    if not hasattr(_DependencyPackages, f"_import_names_{family}"):
        _replace(monkeypatch, family, package_names_by_index=True)
        for language in languages:
            with pytest.raises(AttributeError):
                _path_of(choosing_checker, language)


# ---------- the four columns, by themselves ----------

def test_the_columns_of_each_family():
    """Each family's four values, written out (main's literals: the separators of _matches, the kinds it left out, the
    families with a rule of their own in _package_name and those with a path of their own in _package_violations)"""
    import re
    got = {row.name: (row.package_separator, row.package_name_rule, row.package_names_by_index) for row in FAMILY_ROWS}
    assert got == {
        "python": (".", "as_written", False), "js": ("/", "js_specifier", False), "go": ("/", "as_written", False),
        "jvm": (".", "js_specifier", False), "rust": ("::", "rust", True), "php": ("\\", "php", False),
        "csharp": (".", "csharp", True), "swift": (".", "swift", False), "cpp": (None, "cpp", True),
        "r": (None, "r", False)}
    kinds = {row.name: row.package_kind_prefix for row in FAMILY_ROWS}
    assert {family for family, pattern in kinds.items() if pattern is None} == {"python", "js", "go", "jvm", "rust",
                                                                                  "cpp", "r"}
    dropped = {family: [name for name in ("function:A", "function:", "const:A", "static:A", "static:", "struct:A", "x:",
                                          ":A", "A")
                        if re.match(pattern, name)] for family, pattern in kinds.items() if pattern is not None}
    assert dropped == {"php": ["function:A", "const:A"], "csharp": ["static:A", "static:"],
                       "swift": ["function:A", "function:", "const:A", "static:A", "static:", "struct:A", "x:", ":A"]}


def test_every_family_row_hashes():
    for row in FAMILY_ROWS:
        hash(row)


# ---------- the jvm cell of package_name_rule: what check_dependency gives a Java source (the closing branch, step 3) ----------

_JAVA_SOURCE = "src/main/java/a/A.java"


def _java_project(root):
    """A Java project whose top-level forbidden_packages are fs and #x"""
    from headrace import Headrace
    (root / "pom.xml").write_text("<project/>\n", encoding="utf-8")
    (root / "src/main/java/a").mkdir(parents=True)
    (root / _JAVA_SOURCE).write_text("package a;\nimport fs.Files;\npublic class A {}\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace/rules.yaml").write_text('forbidden_packages: ["fs", "#x"]\n', encoding="utf-8")
    return Headrace(str(root))


def _forbidden(guard, target) -> bool:
    """check_dependency's answer for the Java source and target (CheckDependencyTool._verdict -> forbidden_package ->
    _package_name(target, "java"))"""
    from headrace.tools.check_tools import CheckDependencyTool
    return CheckDependencyTool().execute(guard, {"source": _JAVA_SOURCE, "target": target})["is_forbidden"]


def test_check_dependency_of_a_java_source_follows_the_jvm_cell_of_the_rule(tmp_path, monkeypatch):
    """The jvm cell states the rule the product applies to a JVM file's target names, the JS/TS specifier rule: a
    target node:fs with fs forbidden is forbidden, a target #x with #x forbidden is not; the dotted names a JVM file's
    scan produces (fs, fs.Files) get the same answer under as_written. Under as_written the two answers turn round, so
    a cell of as_written would change them (the lead's ruling on step 3: the cell stays js_specifier). Mutant: the jvm
    cell set to as_written"""
    guard = _java_project(tmp_path)
    # the answers first, so that a cell of as_written is caught by what it does, not by its name
    assert [_forbidden(guard, target) for target in ("node:fs", "#x", "fs", "fs.Files")] == [True, False, True, True]
    assert language_table.FAMILY_ROW["jvm"].package_name_rule == "js_specifier"
    _replace(monkeypatch, "jvm", package_name_rule="as_written")
    assert [_forbidden(guard, target) for target in ("node:fs", "#x", "fs", "fs.Files")] == [False, True, True, True]
