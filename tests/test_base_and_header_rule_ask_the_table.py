"""The generated-file rule, the .h rule, the families every scan reads and the module set by the file layout, chosen
by comparing a language or a family with a literal, now ask the table of languages (stream lang-guard-family, cluster
C5: base and the .h rule).

The sites, each with the table's fact it asks (the designer's answer 1 of 2026-12-14: a reader found by the family's
name is asking the table, which says who takes part; the site keeps a naming convention and no list of its own):
- checkers.base.language_for_path: the families every scan reads (EVERY_SCAN_FAMILIES: Python and JS/TS, named by
  their extensions alone) are left out of the set the other extensions are looked up in; the .h rule asks the family
  rows' root_only_suffixes (C++: .h) and whether the primary is a language of the family.
- checkers.base.is_generated: a family whose row has generated_rule asks its _generated_<family> (Go, Java and Kotlin,
  Rust, PHP, C#, Swift, C++, R); Python, JS/TS and a value outside the table are never generated. Not
  GENERATED_OUT_OF_DUPLICATES, which leaves Go out while Go has a rule (the plan's risk 2).
- project_map.cpp_header_roots and split_unchecked_headers: the families of the .h rule (_root_only_families: a family
  with root_only_suffixes in the set but not the primary), the roots by the family's _suffix_roots_<family>.
- core_families._CoreFamilies._family_entries: the files the .h rule left out are held per family (none for a family
  without root_only_suffixes), and the C++ model of the fallback reads C++'s.
- project_map.build_project_map (_locate_by_layout) and scan_cache._ScanCache._map_of: a family whose row has
  module_from_layout (Rust) has its files located by _locate_<family>_files, and its held results are copied before a
  build.

For each site, two halves (the pattern of tests/test_function_recognizer_asks_the_table.py): the answer is the one main
968757c0 (the join of the wave) gave, for every name of the table, every family by itself and values outside it (main's
answers written out below: as main's own code with its literals where the answer is a function of the input, as a list
where it is not); and a row changed at run time changes the answer, for every family by itself.
"""
from pathlib import Path
from types import SimpleNamespace

import pytest

from headrace import Headrace, language_table, project_map, scan_cache
from headrace.checkers import base
from headrace.checkers.base import _in_cpp_root, file_extension, is_generated, language_for_path
from headrace.file_info import FileInfo
from headrace.language_table import FAMILY_ROWS, ROWS
from headrace.languages import EXTENSION_MAP, family_language, is_swift_manifest, language_names
from headrace.project_map import build_project_map, cpp_header_roots, split_unchecked_headers

NAMES = tuple(row.name for row in ROWS)
FAMILIES = tuple(row.name for row in FAMILY_ROWS)
# Every language and family name, the titles (a name in another case), and values outside the table
VALUES = tuple(dict.fromkeys(NAMES + FAMILIES + tuple(row.title for row in ROWS) + (
    None, "", "cobol", "tsx", "c_sharp", "Go", "JVM", "JS", "CPP", "Python")))
# Values of no hash
UNHASHABLE = ([], {}, ["go"], ["cpp"])
# The families of the table with a generated-file rule on main (the branches of is_generated)
RULE_FAMILIES = ("go", "jvm", "rust", "php", "csharp", "swift", "cpp", "r")


def _replace_family(monkeypatch, family: str, **columns) -> None:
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


def _first_extension(family: str) -> str:
    """The first extension of the first language of a family, in lower case (as file_extension gives it)"""
    return sorted(EXTENSION_MAP[language_table.FAMILY_ROW[family].languages[0]])[0].lower()


def _other_language(family: str) -> str:
    """A language of another family with a project of its own, as the primary of a set"""
    return "rust" if family == "go" else "go"


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ---------- language_for_path: main's answers ----------

def _main_language_for_path(path, project_language, cpp_roots=None):
    """main 968757c0's language_for_path, its literals as they were"""
    ext = file_extension(path)
    if ext in base.PYTHON_EXTENSIONS:
        return "python"
    if ext in base.JAVASCRIPT_EXTENSIONS:
        return "javascript"
    if ext in base.TYPESCRIPT_EXTENSIONS:
        return "typescript"
    names = language_names(project_language)
    others = tuple(name for name in names if name not in ("python", "javascript", "typescript"))
    if not others or not ext or is_swift_manifest(path):
        return None
    language = family_language(ext, others)
    if language == "cpp" and ext == ".h" and names[0] != "cpp" and not _in_cpp_root(path, cpp_roots):
        return None
    return language


# One file of every extension of the table, below a C++ root and outside it, and files of no language
PATHS = tuple(f"{where}/a{ext}" for suffixes in EXTENSION_MAP.values() for ext in sorted(suffixes)
              for where in ("native", "lib")) + (
    "a.h", "lib/A.H", "native/x.h", "Package.swift", "lib/Package@swift-5.9.swift", "README.md", "noext", "lib/x.c",
    "lib/x.m", "x.h.")
ROOTS = (None, (), ("native",), (".",))
# Every value alone, with C++ after it and before it, a set of three, as a tuple and as a list
SETS = tuple(dict.fromkeys(
    [(value,) for value in VALUES] + [(value, "cpp") for value in VALUES] + [("cpp", value) for value in VALUES]
    + [("go", "cpp", "rust"), ("typescript", "cpp"), ("python", "js"), ("js",), ("jvm", "cpp")]))


@pytest.mark.parametrize("names", SETS + tuple("go cpp python typescript".split()))
def test_the_language_of_a_path_is_main_s(names):
    """Every language and family by itself, alone and with C++ (the .h rule) as a string, a tuple and a list, every
    extension of the table below a C++ root and outside it (mutants: the every-scan families asked by
    OWN_PROJECT_LANGUAGES, which drops a name outside the table; the .h rule's primary compared with the family)"""
    for path in PATHS:
        for roots in ROOTS:
            for given in (names, list(names)) if isinstance(names, tuple) else (names,):
                assert _outcome(language_for_path, path, given, roots) == _outcome(
                    _main_language_for_path, path, given, roots), (path, given, roots)


@pytest.mark.parametrize("value", UNHASHABLE)
def test_the_language_of_a_path_with_a_value_of_no_hash_is_main_s(value):
    for path in PATHS:
        for names in ((value,), (value, "cpp"), ("cpp", value), ("go", value)):
            assert _outcome(language_for_path, path, names, ("native",)) == _outcome(
                _main_language_for_path, path, names, ("native",)), (path, names)


def test_the_header_rule_reads_the_family_names_and_the_language_as_main():
    """The family name js given as a language (kept by main's literal, left out by the subset) and cobol (kept by
    both) give main's answers; a .h outside the roots with C++ beside another primary is no C++"""
    for names in (("js",), ("js", "go"), ("cobol",), ("cobol", "cpp"), ("go", "cpp")):
        for path in ("a.go", "a.h", "lib/a.h", "native/a.h", "a.cpp"):
            assert language_for_path(path, names, ("native",)) == _main_language_for_path(path, names, ("native",))
    assert language_for_path("lib/a.h", ("go", "cpp"), ("native",)) is None
    assert language_for_path("native/a.h", ("go", "cpp"), ("native",)) == "cpp"
    assert language_for_path("lib/a.h", ("cpp", "go"), ("native",)) == "cpp"


# ---------- language_for_path: the table decides ----------

@pytest.mark.parametrize("family", FAMILIES)
def test_the_families_named_by_their_extensions_alone_are_the_table_s(monkeypatch, family):
    """Every family by itself: a family put among the families every scan reads has its files named by no lookup in
    the set (a family with a project of its own: None); Python's and JS/TS's extensions are named before the subset is
    asked, so taking them out of it changes none of their answers (mutant: the literal ("python",) + JS_FAMILY back)"""
    row = language_table.FAMILY_ROW[family]
    for language in row.languages:
        path = "a" + sorted(EXTENSION_MAP[language])[0]
        before = language_for_path(path, (language,))
        if row.own_project:
            monkeypatch.setattr(base, "EVERY_SCAN_FAMILIES", (family,))
            assert before in row.languages and language_for_path(path, (language,)) is None
            assert language_for_path(path, (_other_language(family), language)) is None
        else:
            monkeypatch.setattr(base, "EVERY_SCAN_FAMILIES", ())
            assert before == language_for_path(path, (language,)) in row.languages
            assert language_for_path("a.go", (language,)) is None
        monkeypatch.undo()


@pytest.mark.parametrize("family", FAMILIES)
def test_the_header_rule_s_suffixes_are_the_table_s(monkeypatch, family):
    """Every family by itself: a family given root_only_suffixes (its first extension, C++'s .h taken away) has a file
    of that extension outside every root named no language when it is in the set but not the primary, its language
    inside a root or as the primary; C++'s .h is then C++ everywhere. Python's and JS/TS's extensions are named first
    (mutants: the literals "cpp" and ".h" back at the site)"""
    ext = _first_extension(family)
    language = language_table.FAMILY_ROW[family].languages[0]
    expected = "python" if family == "python" else "javascript" if family == "js" else language
    _replace_family(monkeypatch, "cpp", root_only_suffixes=())
    _replace_family(monkeypatch, family, root_only_suffixes=(ext,))
    primary = _other_language(family)
    outside_set = language_for_path(f"lib/a{ext}", (primary, language), ("native",))
    assert outside_set == (expected if family in ("python", "js") else None)
    assert language_for_path(f"native/a{ext}", (primary, language), ("native",)) == expected
    assert language_for_path(f"lib/a{ext}", (language, primary), ("native",)) == expected
    if family != "cpp":
        assert language_for_path("lib/a.h", ("go", "cpp"), ("native",)) == "cpp"


# ---------- is_generated: main's answers ----------

# One generated file of each family (its code and path); Python's and JS/TS's with markers other rules read
GENERATED = {
    "go": ("// Code generated by x. DO NOT EDIT.\n\npackage p\n", "a.go"),
    "jvm": ("// DO NOT EDIT\nclass A {}\n", "A.java"),
    "rust": ("// @generated\nfn f() {}\n", "a.rs"),
    "php": ("<?php\n// @generated\nfunction f() {}\n", "a.php"),
    "csharp": ("class A {}\n", "A.g.cs"),
    "swift": ("class A {}\n", "A.generated.swift"),
    "cpp": ("int f();\n", "a.pb.h"),
    "r": ("# Generated by roxygen2: do not edit by hand\nf <- 1\n", "R/a.R"),
    "python": ("# DO NOT EDIT\n# @generated\nx = 1\n", "a.py"),
    "js": ("// DO NOT EDIT\n// @generated\nconst x = 1\n", "a.js"),
}
# main 968757c0's is_generated(code, value, path) over GENERATED: the (value, snippet) pairs it called generated; every
# other pair, and every value of no hash, False
_MAIN_GENERATED = {
    ("go", "go"), ("java", "go"), ("java", "jvm"), ("java", "js"), ("kotlin", "go"), ("kotlin", "jvm"),
    ("kotlin", "js"),
    ("rust", "go"), ("rust", "jvm"), ("rust", "rust"), ("rust", "php"), ("rust", "js"), ("php", "php"),
    ("csharp", "csharp"), ("swift", "go"), ("swift", "jvm"), ("swift", "rust"), ("swift", "php"), ("swift", "swift"),
    ("swift", "js"), ("cpp", "go"), ("cpp", "jvm"), ("cpp", "rust"), ("cpp", "php"), ("cpp", "cpp"), ("cpp", "js"),
    ("r", "r"), ("r", "python"),
}


@pytest.mark.parametrize("value", VALUES + UNHASHABLE)
def test_a_generated_file_is_main_s(value):
    """Every language, every family's name and values outside the table, over one generated file of each family
    (mutants: GENERATED_OUT_OF_DUPLICATES asked, which leaves Go out; the language row asked, which leaves the name
    jvm out)"""
    for snippet, (code, path) in GENERATED.items():
        main = isinstance(value, (str, type(None))) and (value, snippet) in _MAIN_GENERATED
        assert is_generated(code, value, path) == main, (value, snippet)


# The rule each family's branch called on main, and the arguments it passed (the language as given to the JVM rule;
# the path to C#'s, Swift's, C++'s and R's)
_RULES = {"go": ("headrace.checkers.base", "is_generated_go", ("code",)),
          "jvm": ("headrace.jvm_symbols", "is_generated_jvm", ("code", "language")),
          "rust": ("headrace.rust_symbols", "is_generated_rust", ("code",)),
          "php": ("headrace.php_symbols", "is_generated_php", ("code",)),
          "csharp": ("headrace.csharp_symbols", "is_generated_csharp", ("code", "path")),
          "swift": ("headrace.swift_symbols", "is_generated_swift", ("code", "path")),
          "cpp": ("headrace.cpp_symbols", "is_generated_cpp", ("code", "path")),
          "r": ("headrace.r_symbols", "is_generated_r", ("code", "path"))}
# main's branch for each value: the family it took (`family == "go"`, ... `family == "r"`, by language_family)
_MAIN_RULE_OF = {"go": "go", "java": "jvm", "kotlin": "jvm", "jvm": "jvm", "rust": "rust", "php": "php",
                 "csharp": "csharp", "swift": "swift", "cpp": "cpp", "r": "r"}


@pytest.fixture
def choosing_rule(monkeypatch):
    """Each family's rule replaced by one that says which was chosen and with what"""
    import importlib
    for family, (module, name, _) in _RULES.items():
        def chosen(*arguments, family=family):
            return (family,) + arguments
        monkeypatch.setattr(importlib.import_module(module), name, chosen)


@pytest.mark.parametrize("value", VALUES + UNHASHABLE)
def test_the_rule_chosen_is_main_s(choosing_rule, value):
    """main's branch for every value, with the arguments main passed"""
    family = _MAIN_RULE_OF.get(value) if isinstance(value, str) else None
    if family is None:
        assert is_generated("c", value, "p") is False
        return
    given = {"code": "c", "language": value, "path": "p"}
    assert is_generated("c", value, "p") == (family,) + tuple(given[name] for name in _RULES[family][2])


# ---------- is_generated: the table decides ----------

@pytest.mark.parametrize("family", FAMILIES)
def test_whether_a_family_has_a_generated_file_rule_is_the_table_s(choosing_rule, monkeypatch, family):
    """Every family by itself: a family with a rule whose row says it has none is never generated; a family without
    one whose row says it has one asks its _generated_<family>, and raises where it has none (the naming convention
    is held, no default reader stands in) (mutants: a literal back for a family)"""
    language = language_table.FAMILY_ROW[family].languages[0]
    if family in RULE_FAMILIES:
        assert is_generated("c", language, "p")[0] == family
        _replace_family(monkeypatch, family, generated_rule=False)
        assert is_generated("c", language, "p") is False
    else:
        assert is_generated("c", language, "p") is False
        _replace_family(monkeypatch, family, generated_rule=True)
        with pytest.raises(KeyError):
            is_generated("c", language, "p")
        monkeypatch.setattr(base, f"_generated_{family}", lambda code, language, path: ("planted", language),
                            raising=False)
        assert is_generated("c", language, "p") == ("planted", language)


# Each family with a rule, and another such family its first language is moved to below
_MOVED_TO = dict(zip(RULE_FAMILIES, RULE_FAMILIES[1:] + RULE_FAMILIES[:1]))


@pytest.mark.parametrize("family", FAMILIES)
def test_the_rule_of_a_language_is_its_family_s_in_the_table(choosing_rule, monkeypatch, family):
    """Every family by itself: its first language moved to another family with a rule takes that family's rule (a
    family without a rule moved to Go takes Go's) (mutants: a literal back for a family)"""
    language = language_table.FAMILY_ROW[family].languages[0]
    target = _MOVED_TO.get(family, "go")
    _replace_language(monkeypatch, language, family=target)
    assert is_generated("c", language, "p")[0] == target


# ---------- cpp_header_roots and split_unchecked_headers: main's answers ----------

HEADER_PROJECT = {
    "native/CMakeLists.txt": "project(n)\n",
    "native/src/core.cpp": '#include "core.h"\nint core() { return 1; }\n',
    "native/src/core.h": "int core();\n",
    "ios/Bridge.h": "int bridge();\n",
    "src/a.go": "package a\n",
}


def _main_header_roots(names, roots_found):
    """main 968757c0's cpp_header_roots over a root, its literals as they were"""
    return () if "cpp" not in names or names[0] == "cpp" else roots_found


def test_the_header_roots_are_main_s(tmp_path):
    """Every set above (each value alone, with C++ after and before it), and without a root"""
    root = _write(tmp_path, HEADER_PROJECT)
    for names in SETS:
        assert cpp_header_roots(root, names, None) == _main_header_roots(names, ("native",)), names
        assert cpp_header_roots(None, names, None) == ()
    for value in UNHASHABLE:
        assert cpp_header_roots(root, (value, "cpp"), None) == ("native",)
        assert cpp_header_roots(root, ("cpp", value), None) == ()


HEADER_FILES = ["native/src/core.h", "ios/Bridge.h", "ios/B.H", "a.go", "native/a.cpp", "lib/x.hpp", "x.h."]


def _main_split(files, names, cpp_roots):
    """main 968757c0's split_unchecked_headers, its literals as they were"""
    if "cpp" not in names or names[0] == "cpp":
        return files, []
    kept, dropped = [], []
    for rel in files:
        if rel.lower().endswith(".h") and _main_language_for_path(rel, names, cpp_roots) is None:
            dropped.append(rel)
        else:
            kept.append(rel)
    return kept, dropped


def test_the_headers_left_out_are_main_s():
    """Every set above; where the rule does not apply main gave the list itself back"""
    for names in SETS:
        files = list(HEADER_FILES)
        result = split_unchecked_headers(files, names, ("native",))
        assert result == _main_split(files, names, ("native",)), names
        assert (result[0] is files) == ("cpp" not in names or names[0] == "cpp")
    assert split_unchecked_headers(list(HEADER_FILES), ("go", "cpp"), ("native",))[1] == ["ios/Bridge.h", "ios/B.H"]


# ---------- cpp_header_roots and split_unchecked_headers: the table decides ----------

@pytest.mark.parametrize("family", FAMILIES)
def test_the_families_of_the_header_rule_are_the_table_s(tmp_path, monkeypatch, family):
    """Every family by itself: a family given root_only_suffixes (C++'s taken away) has its roots read by its
    _suffix_roots_<family> when it is in the set but not the primary, raises without one, and gets its files of
    those suffixes outside the roots left out (mutants: the literal "cpp" back in either function)"""
    root = _write(tmp_path, HEADER_PROJECT)
    ext = _first_extension(family)
    language = language_table.FAMILY_ROW[family].languages[0]
    primary = _other_language(family)
    _replace_family(monkeypatch, "cpp", root_only_suffixes=())
    _replace_family(monkeypatch, family, root_only_suffixes=(ext,))
    if family != "cpp":
        assert cpp_header_roots(root, (primary, "cpp"), None) == ()
        assert split_unchecked_headers(["ios/Bridge.h"], (primary, "cpp"), ("native",)) == (["ios/Bridge.h"], [])
        with pytest.raises(KeyError):
            cpp_header_roots(root, (primary, language), None)
    monkeypatch.setattr(project_map, f"_suffix_roots_{family}", lambda root, gitignore: ("planted",), raising=False)
    assert cpp_header_roots(root, (primary, language), None) == ("planted",)
    assert cpp_header_roots(root, (language, primary), None) == ()
    assert cpp_header_roots(root, (primary,), None) == ()
    files = [f"lib/a{ext}", f"planted/a{ext}", "lib/a.h"]
    kept, dropped = split_unchecked_headers(files, (primary, language), ("planted",))
    if family in ("python", "js"):  # named by their extensions first: no file of theirs is left out
        assert dropped == []
    else:
        assert dropped == [f"lib/a{ext}"] and kept == [f"planted/a{ext}", "lib/a.h"]
    assert split_unchecked_headers(files, (language, primary), ("planted",)) == (files, [])


def test_two_families_of_the_header_rule_pool_their_roots(tmp_path, monkeypatch):
    """The present pooled behaviour, pinned so that nobody finds it by surprise (queue row
    h-rule-roots-pooled-across-families): the roots of every family of the .h rule travel as one tuple (cpp_roots).
    With C++ and a second family (Swift, given .swift) both in the set and neither the primary, cpp_header_roots
    joins their roots, and a file of either family's root-only extensions counts as its language inside a root of
    EITHER family: a Swift file below a C++ root is Swift, a .h below a Swift root is C++. Holding the roots per
    family is to be settled before a second family gets the column"""
    root = _write(tmp_path, HEADER_PROJECT)
    _replace_family(monkeypatch, "swift", root_only_suffixes=(".swift",))
    monkeypatch.setattr(project_map, "_suffix_roots_swift", lambda root, gitignore: ("app",), raising=False)
    names = ("go", "cpp", "swift")
    roots = cpp_header_roots(root, names, None)
    assert roots == ("native", "app")
    assert language_for_path("native/a.swift", names, roots) == "swift"
    assert language_for_path("app/a.h", names, roots) == "cpp"
    assert language_for_path("lib/a.swift", names, roots) is None
    assert language_for_path("lib/a.h", names, roots) is None
    files = ["native/a.swift", "app/a.h", "lib/a.swift", "lib/a.h", "native/b.h", "app/b.swift"]
    assert split_unchecked_headers(files, names, roots) == (
        ["native/a.swift", "app/a.h", "native/b.h", "app/b.swift"], ["lib/a.swift", "lib/a.h"])


# ---------- _family_entries: the headers left out, held per family ----------

TS_WITH_CPP = {"package.json": "{}\n", "tsconfig.json": "{}\n", "web/a.ts": "export const a = 1\n",
               "native/CMakeLists.txt": "project(n)\n",
               "native/src/core.cpp": '#include "../../ios/Bridge.h"\nint core() { return 1; }\n',
               "ios/Bridge.h": "int bridge();\n",
               ".headrace/rules.yaml": ('layers:\n  - name: native\n    pattern: "native/**"\n'
                                        '    forbidden_dependencies: [ios]\n  - name: ios\n    pattern: "ios/**"\n'
                                        'test_presence:\n  enabled: false\nscope: ["native/**"]\n')}


def test_an_include_of_a_header_left_out_resolves_in_the_fallback_as_on_main(tmp_path):
    """main's answer: the scoped fallback's C++ model knows the .h the rule left out, so the include of it is a
    dependency on its layer (mutant: the headers left out given to no family)"""
    guard = Headrace(str(_write(tmp_path, TS_WITH_CPP)))
    assert guard.languages == ("typescript", "cpp") and guard.cpp_roots == ("native",)
    found = [v.message for v in guard.check_file("native/src/core.cpp").violations if v.type == "dependency"]
    assert found == ["dependency from the 'native' layer on the 'ios' layer is forbidden (\"../../ios/Bridge.h\")"]
    for family in FAMILIES:  # asking every family's entries leaves C++'s left-out header known to its model
        guard._checker._family_entries(family)
    assert guard._checker._fallback_resolution("cpp").cpp_projects.model["unchecked_headers"] == ["ios/Bridge.h"]


def test_the_headers_left_out_follow_the_latest_listing(tmp_path):
    """The headers held for the C++ model of the fallback are those of the latest listing of the family: a .h added
    outside every root after a first fallback, and another removed, are known (and no more known) to the next one
    (the look's mutant OM2: the entries held before written over the new listing's)"""
    root = _write(tmp_path, TS_WITH_CPP)
    checker = Headrace(str(root))._checker
    assert checker._fallback_resolution("cpp").cpp_projects.model["unchecked_headers"] == ["ios/Bridge.h"]
    _write(root, {"ios/Other.h": "int other();\n"})
    (root / "ios/Bridge.h").unlink()
    assert checker._fallback_resolution("cpp").cpp_projects.model["unchecked_headers"] == ["ios/Other.h"]


def test_the_headers_left_out_are_held_for_each_family_by_itself(tmp_path):
    """Every family by itself: the entries of a family hold the files of the family the .h rule left out, C++'s .h
    outside the roots, none for every other family; asking another family after C++ leaves C++'s in place (mutant:
    one list for every family, overwritten by the last)"""
    checker = Headrace(str(_write(tmp_path, TS_WITH_CPP)))._checker
    checker._family_entries("cpp")
    for family in FAMILIES:
        checker._family_entries(family)
        assert checker._unchecked_headers.get(family) == (["ios/Bridge.h"] if family == "cpp" else []), family
    assert checker._unchecked_headers.get("cpp") == ["ios/Bridge.h"]


# ---------- build_project_map and _map_of: the module set by the file layout ----------

RUST_PROJECT = {"Cargo.toml": '[package]\nname = "demo"\n', "src/lib.rs": "mod a;\n", "src/a.rs": "fn f() {}\n"}


def _infos():
    return [FileInfo(path="src/lib.rs", language="rust"), FileInfo(path="src/a.rs", language="rust"),
            FileInfo(path="x.go", language="go"), FileInfo(path="y.py", language="python")]


def test_the_modules_the_layout_sets_are_main_s(tmp_path):
    """main's answer: the Rust files get their crate and module from the layout, the others none"""
    infos = _infos()
    build_project_map(infos, "rust", _write(tmp_path, RUST_PROJECT), gitignore=None)
    assert [(info.path, info.crate, info.module) for info in infos] == [
        ("src/lib.rs", "demo", ""), ("src/a.rs", "demo", "a"), ("x.go", None, None), ("y.py", None, None)]


@pytest.mark.parametrize("family", FAMILIES)
def test_the_families_located_by_the_layout_are_the_table_s(tmp_path, monkeypatch, family):
    """Every family by itself, with a file of every language of it: a family whose row has module_from_layout has its
    own files (by their language's family) given to its _locate_<family>_files, and raises without one; Rust's row
    without it leaves the Rust files unlocated (mutants: the literal "rust" back; a literal for a second language of a
    family)"""
    root = _write(tmp_path, RUST_PROJECT)
    calls = []
    for row in FAMILY_ROWS:
        monkeypatch.setattr(project_map, f"_locate_{row.name}_files",
                            lambda own, by_path, root, name=row.name: calls.append((name, sorted(own))), raising=False)
    _replace_family(monkeypatch, "rust", module_from_layout=family == "rust")
    _replace_family(monkeypatch, family, module_from_layout=True)
    infos = _infos() + [FileInfo(path=f"own/{language}{sorted(EXTENSION_MAP[language])[0].lower()}", language=language)
                        for language in language_table.FAMILY_ROW[family].languages]
    build_project_map(infos, "rust", root, gitignore=None)
    own = sorted(info.path for info in infos if language_table.ROW[info.language].family == family)
    assert calls == [(family, own)]
    monkeypatch.delattr(project_map, f"_locate_{family}_files")
    with pytest.raises(KeyError):
        build_project_map(_infos(), "rust", root, gitignore=None)


def _held_map(infos):
    """The infos _map_of gives the build, over a stand-in of the scanning and of its scanner"""
    given = []
    scanner = SimpleNamespace(project_path=None, gitignore=None, unchecked_headers=[], js_workspaces=True,
                              js_aliases=True)
    holder = SimpleNamespace(language="rust", languages=("rust",), explicit=False, _scanner=scanner)
    original = scan_cache.build_project_map
    scan_cache.build_project_map = lambda infos, *a, **k: given.append(list(infos)) or {}
    try:
        scan_cache._ScanCache._map_of(holder, {info.path: info for info in infos})
    finally:
        scan_cache.build_project_map = original
    return given[0]


def test_the_held_results_copied_are_main_s():
    """main's answer: the Rust results are copies, every other result the one held (Python, Go, a language outside the
    table, None)"""
    infos = _infos() + [FileInfo(path="z.cob", language="cobol"), FileInfo(path="n", language=None)]
    given = _held_map(infos)
    assert [(info is held, info == held) for info, held in zip(given, infos)] == [
        (False, True), (False, True), (True, True), (True, True), (True, True), (True, True)]


@pytest.mark.parametrize("family", FAMILIES)
def test_the_held_results_copied_are_the_table_s(monkeypatch, family):
    """Every family by itself, with a result of every language of every family: the results of a family whose row has
    module_from_layout are copied, Rust's not when its row has it not (mutants: the literal "rust" back; a literal for
    a second language of a family)"""
    _replace_family(monkeypatch, "rust", module_from_layout=family == "rust")
    _replace_family(monkeypatch, family, module_from_layout=True)
    infos = [FileInfo(path=f"a.{row.name}", language=row.name) for row in ROWS]
    given = _held_map(infos)
    assert [info is not held for info, held in zip(given, infos)] == [row.family == family for row in ROWS]
    assert given == infos
