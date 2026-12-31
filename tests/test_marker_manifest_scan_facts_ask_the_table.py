"""The facts the markers, the manifests and the scanner asked by comparing a language or a family with a literal now
ask the table of languages (stream lang-guard-family, cluster C10: markers, manifests, scanner).

Two columns of the family rows (language_table.FamilyRow), and one column of the language rows already there:
- marker_suffixes: the extensions whose files are the family's own evidence: they confirm its marker and count for
  detection (languages.family_marker_suffixes, detected_languages._family_source_below) and get its outside-project
  note in a project of another family (languages.note_suffixes, core_skips._CoreSkips._unchecked_note); None, the
  default, is every extension of the family's languages; R's are its scripts (an R document is written for other
  languages too, design M8);
- source_named_manifests: the base names (patterns, matched case-sensitively) of the family's build manifests whose
  names end in one of its source extensions, which are no source files (languages.is_family_manifest): Swift's
  Package.swift and Package@swift-*.swift. A manifest of a project's family is a checked file
  (core_directory_listing._is_checked_file) and confirms no family below a candidate directory
  (detected_languages._family_source_below);
- the language row's reader: a language read by Headrace's own reader has its family's scan entry,
  ProjectScanner._extract_<family> (scanner.ProjectScanner._extract_language_symbols; JS/TS's entry is _extract_js).

For each site, two halves (the pattern of tests/test_init_family_facts_ask_the_table.py): the answer is the one main
0155d7d3's comparison gave, for every name of the table, every family by itself and values outside it (the _main_*
values below are main's literals, written once here); and a row changed at run time changes the answer (the table
decides, not a literal beside the code).
"""
import fnmatch
import types

import pytest

from headrace import language_table
from headrace.language_table import FAMILY_ROWS, ROWS

NAMES = tuple(row.name for row in ROWS)
FAMILIES = tuple(row.name for row in FAMILY_ROWS)
# Every language and family name, the titles (a name in another case: R, C++), and values outside the table
VALUES = tuple(dict.fromkeys(NAMES + FAMILIES + tuple(row.title for row in ROWS) + (
    None, "", "cobol", "tsx", "c_sharp", "CPP", "Cpp", "JS", "Python", "SWIFT")))
# Values of no hash
UNHASHABLE = ([], {}, ["r"], ["swift"])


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


# ---------- marker_suffixes: languages.family_marker_suffixes and note_suffixes, core_skips, detected_languages ----------

_CPP_SHARED = {".h", ".ipp", ".inl", ".tpp", ".tcc"}
# main's family_suffixes of each family (the extensions of its languages), written out
_MAIN_FAMILY_SUFFIXES = {
    "python": {".py", ".pyi", ".pyw"},
    "js": {".cjs", ".cts", ".js", ".jsx", ".mjs", ".mts", ".ts", ".tsx"},
    "go": {".go"},
    "jvm": {".java", ".kt"},
    "rust": {".rs"},
    "php": {".php"},
    "csharp": {".cs"},
    "swift": {".swift"},
    "cpp": {".c++", ".cc", ".cp", ".cpp", ".cppm", ".cxx", ".h", ".h++", ".hh", ".hpp", ".hxx", ".inl", ".ipp", ".ixx",
            ".tcc", ".tpp"},
    "r": {".R", ".r", ".Rmd", ".rmd", ".qmd"},
}


def _main_marker(family) -> set:
    """languages.family_marker_suffixes on main: `set(R_SOURCE_SUFFIXES) if family == "r" else family_suffixes(family)`"""
    if family == "r":
        return {".R", ".r"}
    return set(_MAIN_FAMILY_SUFFIXES.get(family, set())) if isinstance(family, str) else set()


def _main_note_family(ext: str):
    """The family whose outside-project note core_skips._unchecked_note gave a (lower-case) extension on main: the first
    of FILE_OUTSIDE_PROJECT_NOTES with `ext in (family_marker_suffixes(family) if family == "r" else
    note_suffixes(family))`"""
    for family in ("go", "jvm", "rust", "php", "csharp", "swift", "cpp", "r"):
        if ext in (_main_marker(family) if family == "r" else _MAIN_FAMILY_SUFFIXES[family] - _CPP_SHARED):
            return family
    return None


@pytest.mark.parametrize("family", VALUES + UNHASHABLE, ids=repr)
def test_the_marker_suffixes_are_main_s(family):
    from headrace.languages import family_marker_suffixes
    assert family_marker_suffixes(family) == _main_marker(family)


@pytest.mark.parametrize("family", FAMILIES)
def test_the_note_suffixes_of_each_family_are_the_ones_its_note_was_given_for_on_main(family):
    """note_suffixes is the marker suffixes without the C++ shared ones: the extensions that got the family's note on
    main (for R its scripts: main's note_suffixes("r") also named the R documents, which the site overrode)"""
    from headrace.languages import note_suffixes
    assert note_suffixes(family) == (_main_marker(family) if family == "r"
                                     else _MAIN_FAMILY_SUFFIXES[family] - _CPP_SHARED)


_PROJECTS = (("python",), ("go",), ("r",), ("cpp",), ("swift",), ("python", "r"), ("typescript", "go"), ("java",))
_FILES = tuple(sorted({f"src/a{suffix}" for suffixes in _MAIN_FAMILY_SUFFIXES.values() for suffix in suffixes})) + (
    "doc.Rmd", "doc.QMD", "notes.txt", "Makefile", "ios/Package.swift", "a.R")


@pytest.mark.parametrize("languages", _PROJECTS, ids=repr)
def test_the_outside_project_note_is_main_s(languages):
    from headrace.checkers.base import file_extension
    from headrace.core_skips import FILE_OUTSIDE_PROJECT_NOTES, _CoreSkips
    from headrace.skip_notes import outside_project_note
    skips = types.SimpleNamespace(languages=languages)
    family_notes = {outside_project_note(note, languages) for note in FILE_OUTSIDE_PROJECT_NOTES.values()}
    for rel in _FILES:
        got = _CoreSkips._unchecked_note(skips, rel)
        family = _main_note_family(file_extension(rel))
        if rel.endswith("Package.swift") or (file_extension(rel) == ".h" and "cpp" in languages):
            assert not set(got) & family_notes, rel
        elif family is None:
            assert not set(got) & family_notes, rel
        else:
            assert got == [outside_project_note(FILE_OUTSIDE_PROJECT_NOTES[family], languages)], rel


def test_the_marker_suffixes_ask_the_family_row(monkeypatch):
    """Mutant: `set(R_SOURCE_SUFFIXES) if family == "r" else family_suffixes(family)` again (a literal beside the
    code), or the values of two families swapped"""
    from headrace.languages import family_marker_suffixes, note_suffixes
    _replace(monkeypatch, "r", marker_suffixes=None)
    _replace(monkeypatch, "go", marker_suffixes=(".R", ".r"))
    _replace(monkeypatch, "jvm", marker_suffixes=(".java",))
    assert family_marker_suffixes("r") == {".R", ".r", ".Rmd", ".rmd", ".qmd"}
    assert family_marker_suffixes("go") == {".R", ".r"} == note_suffixes("go")
    assert family_marker_suffixes("jvm") == {".java"} == note_suffixes("jvm")


def test_the_outside_project_note_asks_the_family_row(monkeypatch):
    """Mutant: the site chooses `family_marker_suffixes(family) if family == "r" else note_suffixes(family)` again"""
    from headrace.core_skips import FILE_OUTSIDE_PROJECT_NOTES, _CoreSkips
    from headrace.skip_notes import outside_project_note
    skips = types.SimpleNamespace(languages=("python",))

    def note(family):
        return [outside_project_note(FILE_OUTSIDE_PROJECT_NOTES[family], ("python",))]
    assert _CoreSkips._unchecked_note(skips, "doc.Rmd") != note("r")
    _replace(monkeypatch, "r", marker_suffixes=None)
    assert _CoreSkips._unchecked_note(skips, "doc.Rmd") == note("r")
    _replace(monkeypatch, "go", marker_suffixes=(".go", ".tmpl"))
    assert _CoreSkips._unchecked_note(skips, "page.tmpl") == note("go")
    # The families' values swapped: go's note now covers the R scripts (go comes first in the notes' order)
    _replace(monkeypatch, "go", marker_suffixes=(".R", ".r"))
    assert _CoreSkips._unchecked_note(skips, "a.R") == note("go")


# ---------- source_named_manifests: core_directory_listing._is_checked_file, detected_languages._family_source_below ----------

def _main_is_swift_manifest(name) -> bool:
    base = str(name).replace("\\", "/").rsplit("/", 1)[-1]
    return base == "Package.swift" or fnmatch.fnmatchcase(base, "Package@swift-*.swift")


_MANIFEST_NAMES = ("Package.swift", "ios/Package.swift", "Package@swift-5.9.swift", "a\\Package@swift-6.swift",
                   "package.swift", "Package.Swift", "main.swift", "Sources/App/main.swift", "a.go", "x.py", "go.mod")


def test_only_swift_has_manifests_with_a_source_name_and_they_are_swift_s_own():
    from headrace.language_suffixes import SWIFT_MANIFEST, SWIFT_MANIFEST_VARIANTS
    assert {row.name: row.source_named_manifests for row in FAMILY_ROWS if row.source_named_manifests} == {
        "swift": (SWIFT_MANIFEST, SWIFT_MANIFEST_VARIANTS)}


@pytest.mark.parametrize("family", VALUES + UNHASHABLE, ids=repr)
def test_a_family_s_manifest_is_main_s(family):
    """is_family_manifest(family, name) is main's `family == "swift" and is_swift_manifest(name)`, and is_swift_manifest
    is the swift row's"""
    from headrace.languages import is_family_manifest, is_swift_manifest
    for name in _MANIFEST_NAMES:
        assert is_family_manifest(family, name) == (family == "swift" and _main_is_swift_manifest(name)), name
        assert is_swift_manifest(name) == _main_is_swift_manifest(name) == is_family_manifest("swift", name), name


_LANGUAGE_SETS = VALUES + UNHASHABLE + (("python", "swift"), ("python",), ("go", "swift"), [["swift"]], ("SWIFT",),
                                        ("jvm",), ("swift", None))


@pytest.mark.parametrize("language", _LANGUAGE_SETS, ids=repr)
def test_a_checked_file_is_main_s(language):
    from headrace.core_directory_listing import _is_checked_file, is_code_file

    def main(path, language):
        names = (language,) if isinstance(language, str) else tuple(language)
        return is_code_file(path, language, None) or ("swift" in names and _main_is_swift_manifest(path))
    for path in _MANIFEST_NAMES:
        assert _outcome(_is_checked_file, path, language) == _outcome(main, path, language), path


def test_a_checked_manifest_asks_the_family_row(monkeypatch):
    """Mutant: `"swift" in names and is_swift_manifest(file_path)` again, or two families' values swapped"""
    from headrace.core_directory_listing import _is_checked_file
    from headrace.language_suffixes import SWIFT_MANIFEST, SWIFT_MANIFEST_VARIANTS
    _replace(monkeypatch, "swift", source_named_manifests=())
    _replace(monkeypatch, "go", source_named_manifests=(SWIFT_MANIFEST, SWIFT_MANIFEST_VARIANTS))
    assert not _is_checked_file("ios/Package.swift", ("python", "swift"))
    assert _is_checked_file("ios/Package.swift", ("python", "go"))
    # A language of a family of two asks its family's row (a file that is no code file of the project)
    _replace(monkeypatch, "jvm", source_named_manifests=(SWIFT_MANIFEST,))
    assert not _is_checked_file("a/Package.swift", ("python",))
    assert _is_checked_file("Package.swift", "kotlin") and _is_checked_file("a/Package.swift", ("python", "java"))


@pytest.fixture(scope="module")
def one_file_per_directory(tmp_path_factory):
    """A project with one directory per file name, each holding that one file"""
    root = tmp_path_factory.mktemp("below")
    names = tuple(sorted({f"a{suffix}" for suffixes in _MAIN_FAMILY_SUFFIXES.values() for suffix in suffixes})) + (
        "Package.swift", "Package@swift-5.9.swift", "package.swift", "Makefile", "doc.QMD")
    for index, name in enumerate(names):
        directory = root / f"d{index}"
        directory.mkdir()
        (directory / name).write_text("x\n", encoding="utf-8")
    return root, {f"d{index}": name for index, name in enumerate(names)}


def _below(root, family, directory) -> bool:
    from headrace.detected_languages import WalkBudget, _family_source_below
    return _family_source_below(root, family, directory, None, WalkBudget(10_000))


@pytest.mark.parametrize("family", VALUES + UNHASHABLE, ids=repr)
def test_a_family_source_below_a_candidate_is_main_s(one_file_per_directory, family):
    """main: a file with one of family_marker_suffixes(family) (compared as written), and for swift not a manifest"""
    root, directories = one_file_per_directory
    for directory, name in directories.items():
        expected = name.endswith(tuple(_main_marker(family))) and not (
            family == "swift" and _main_is_swift_manifest(name))
        assert _below(root, family, directory) == expected, (directory, name)


def test_a_family_source_below_a_candidate_asks_the_family_row(one_file_per_directory, monkeypatch):
    """Mutant: `exclude = is_swift_manifest if family == "swift" else None` again, or two families' values swapped;
    and the marker suffixes it reads are the row's"""
    root, directories = one_file_per_directory
    at = {name: directory for directory, name in directories.items()}
    assert not _below(root, "swift", at["Package.swift"]) and _below(root, "swift", at["a.swift"])
    _replace(monkeypatch, "swift", source_named_manifests=())
    _replace(monkeypatch, "go", source_named_manifests=("a.go",))
    assert _below(root, "swift", at["Package.swift"]) and _below(root, "swift", at["Package@swift-5.9.swift"])
    assert not _below(root, "go", at["a.go"])
    _replace(monkeypatch, "r", marker_suffixes=(".qmd", ".QMD"))
    assert _below(root, "r", at["doc.QMD"]) and not _below(root, "r", at["a.r"])


# ---------- the scan entry: scanner.ProjectScanner._extract_language_symbols ----------

class _Chosen(Exception):
    """Raised by a stand-in reader with the name of the reader the site chose"""


def _main_reader(language) -> str:
    """The reader main's _extract_language_symbols chose: Python's ast; _extract_js_ts for `language in
    JS_TS_LANGUAGES`; _extract_<family> for `language in OWN_PROJECT_LANGUAGES`; else the regex parser"""
    if language == "python":
        return "ast"
    if language in ("javascript", "typescript"):
        return "js"
    if language in ("java", "kotlin"):
        return "jvm"
    if language in ("go", "rust", "php", "csharp", "swift", "cpp", "r"):
        return language
    return "regex"


@pytest.fixture
def choosing_scanner(monkeypatch):
    """A scanner whose readers each raise _Chosen with their name instead of reading"""
    from headrace import scanner as scanner_module
    from headrace.scanner import ProjectScanner

    def chosen(name):
        def reader(*_arguments, **_keywords):
            raise _Chosen(name)
        return reader
    monkeypatch.setattr(scanner_module, "parse_python_source", chosen("ast"))
    monkeypatch.setattr(ProjectScanner, "_parse_by_language", chosen("regex"))
    for family in FAMILIES:
        if hasattr(ProjectScanner, f"_extract_{family}"):
            monkeypatch.setattr(ProjectScanner, f"_extract_{family}", chosen(family))
    scanner = ProjectScanner.__new__(ProjectScanner)
    scanner.file_language = lambda _path: "cobol"
    return scanner


def _reader_of(scanner, language) -> str:
    from headrace.file_info import FileInfo
    from headrace.scanner import ProjectScanner
    info = FileInfo(path="a.txt", language=language)
    with pytest.raises(_Chosen) as chosen:
        ProjectScanner._extract_language_symbols(scanner, info, "x = 1\n")
    return str(chosen.value)


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_the_scan_entry_is_main_s(choosing_scanner, language):
    expected = _main_reader(language if language else "cobol")
    assert _reader_of(choosing_scanner, language) == expected


def test_every_family_read_by_headrace_s_own_reader_has_its_scan_entry():
    """The site calls ProjectScanner._extract_<family> for a language the table reads by Headrace's own reader: each
    such family has it (JS/TS's is _extract_js), so a new row is pointed here instead of failing at run time"""
    from headrace.scanner import ProjectScanner
    families = {row.family for row in ROWS if row.reader == language_table.OWN}
    assert families == set(FAMILIES) - {"python"}
    for family in families:
        assert callable(getattr(ProjectScanner, f"_extract_{family}", None)), family
    assert not hasattr(ProjectScanner, "_extract_js_ts")


def test_the_scan_entry_asks_the_language_row(choosing_scanner, monkeypatch):
    """Mutant: `language in JS_TS_LANGUAGES` or `language in OWN_PROJECT_LANGUAGES` again, or two languages' families
    swapped"""
    _replace_language(monkeypatch, "go", family="r")
    _replace_language(monkeypatch, "r", family="go")
    _replace_language(monkeypatch, "typescript", family="cpp")
    _replace_language(monkeypatch, "javascript", reader=language_table.AST)
    assert _reader_of(choosing_scanner, "go") == "r" and _reader_of(choosing_scanner, "r") == "go"
    assert _reader_of(choosing_scanner, "typescript") == "cpp"
    assert _reader_of(choosing_scanner, "javascript") == "ast"
    _replace_language(monkeypatch, "kotlin", reader=language_table.AST)
    assert _reader_of(choosing_scanner, "kotlin") == "ast" and _reader_of(choosing_scanner, "java") == "jvm"


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_the_language_row_is_the_table_s(language):
    row = language_table.language_row(language)
    assert row is (language_table.ROW[language] if isinstance(language, str) and language in NAMES else None)


def test_every_family_row_hashes():
    for row in FAMILY_ROWS:
        hash(row)
