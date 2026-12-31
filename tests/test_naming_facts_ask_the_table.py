"""The facts the naming check asked by comparing a language with a literal now ask the table of languages (stream
lang-guard-family, cluster C8: naming).

- The naming check of a file (checkers.naming.NamingChecker.check): Python's ast reads the languages the table reads
  by the ast (read_by_ast); a language the table reads by Headrace's own reader (the language row's reader, OWN) takes
  its family's check, NamingChecker._check_<family> (JS/TS's is _check_js), found by the family's name; any other
  value takes none. Every family's check takes the scan results (project_map), which R's naming reads, so the engine
  passes them to the naming check of every file (core.CoreChecker._run_checkers) and no site chooses R by a literal.
- The file stems a family's language fixes, which the file name rule does not check (NamingChecker._check_file_name):
  a column of the family rows, exempt_file_stems (Java's package-info and module-info; Rust's mod, lib, main and
  build), read through the language row of the checker's language.

For each site, two halves (the pattern of tests/test_init_family_facts_ask_the_table.py and
tests/test_marker_manifest_scan_facts_ask_the_table.py): the answer is the one main 28f5b6af's comparison gave, for
every name of the table, every family by itself and values outside it (the _main_* functions below are main's
literals, written once here); and a row changed at run time changes the answer (the table decides), for every
language and every family by itself.
"""
import ast
import inspect

import pytest

from headrace import language_table
from headrace.language_table import FAMILY_ROWS, ROWS

NAMES = tuple(row.name for row in ROWS)
FAMILIES = tuple(row.name for row in FAMILY_ROWS)
# Every language and family name, the titles (a name in another case: R, C++), and values outside the table
VALUES = tuple(dict.fromkeys(NAMES + FAMILIES + tuple(row.title for row in ROWS) + (
    None, "", "cobol", "tsx", "c_sharp", "CPP", "Cpp", "JS", "Python", "RUST", "Java")))
# Values of no hash (the checker's language is hashed when it is built, so such a value is set afterwards)
UNHASHABLE = ([], {}, ["r"], ["rust"], ["java"])
# The families whose languages the table reads by Headrace's own reader: each has a naming check of its own
OWN_FAMILIES = tuple(dict.fromkeys(row.family for row in ROWS if row.reader == language_table.OWN))


def _replace(monkeypatch, family: str, **columns) -> None:
    """The family row of family with columns changed, for the test's duration"""
    monkeypatch.setitem(language_table.FAMILY_ROW, family, language_table.FAMILY_ROW[family]._replace(**columns))


def _replace_language(monkeypatch, language: str, **columns) -> None:
    """The language row of language with columns changed, for the test's duration"""
    monkeypatch.setitem(language_table.ROW, language, language_table.ROW[language]._replace(**columns))


def _checker(language, config=None):
    """A naming checker whose language is language (set after it is built, so that any value can be asked)"""
    from headrace.checkers.naming import NamingChecker
    checker = NamingChecker(config or {}, "python")
    checker.language = language
    return checker


# ---------- the naming check of a file: NamingChecker.check ----------

def _main_reader(language):
    """The check main's NamingChecker.check chose: _check_python where read_by_ast; _check_js_ts for `language in
    JS_FAMILY`; _check_r for `language == "r"` (the only one given project_map); _check_<family> for `language in
    OWN_PROJECT_LANGUAGES`; else none (no finding)"""
    if language == "python":
        return "python"
    if language in ("javascript", "typescript"):
        return "js"
    if language in ("java", "kotlin"):
        return "jvm"
    if language in ("go", "rust", "php", "csharp", "swift", "cpp", "r"):
        return language
    return None


@pytest.fixture
def choosing(monkeypatch):
    """Every family's naming check (main's _check_js_ts too) replaced by a stand-in that answers with its family's name
    and what it was given as the scan results"""
    from headrace.checkers.naming import NamingChecker

    def chosen(name):
        def reader(self, code, file_path="", *rest, **keywords):
            return [(name, keywords.get("project_map", rest[0] if rest and name != "python" else None))]
        return reader
    for family in FAMILIES:
        monkeypatch.setattr(NamingChecker, f"_check_{family}", chosen(family), raising=False)
    if hasattr(NamingChecker, "_check_js_ts"):
        monkeypatch.setattr(NamingChecker, "_check_js_ts", chosen("js"))
    return chosen


def _reader_of(language, project_map=None):
    """The family whose naming check the checker of language chose, or None for no check"""
    found = _checker(language).check("x = 1\n", "a.txt", project_map=project_map)
    return found[0][0] if found else None


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_the_naming_check_chosen_is_main_s(choosing, language):
    assert _reader_of(language) == _main_reader(language)


@pytest.mark.parametrize("language", NAMES)
def test_every_family_s_naming_check_is_given_the_scan_results(choosing, language):
    """Every family's check takes project_map (R's reads it), so no site chooses R by a literal to pass it"""
    project_map = {"files": []}
    found = _checker(language).check("x = 1\n", "a.txt", project_map=project_map)
    if language_table.read_by_ast(language):
        assert found == [("python", None)]
    else:
        assert found == [(language_table.ROW[language].family, project_map)]


@pytest.mark.parametrize("language", tuple(row.name for row in ROWS if row.reader == language_table.OWN))
def test_each_language_s_naming_check_follows_its_row(choosing, monkeypatch, language):
    """Mutant: a literal again for the language (JS_FAMILY, "r", OWN_PROJECT_LANGUAGES), or the language's own name
    in place of its row's family"""
    own = language_table.ROW[language].family
    other = OWN_FAMILIES[(OWN_FAMILIES.index(own) + 1) % len(OWN_FAMILIES)]
    _replace_language(monkeypatch, language, family=other)
    assert _reader_of(language) == other
    _replace_language(monkeypatch, language, reader=language_table.AST)
    assert _reader_of(language) == "python"


@pytest.mark.parametrize("family", OWN_FAMILIES)
def test_each_family_s_naming_check_is_found_by_its_name(choosing, monkeypatch, family):
    """A language of another family pointed at family takes family's check"""
    language = "go" if family != "go" else "rust"
    _replace_language(monkeypatch, language, family=family)
    assert _reader_of(language) == family


def test_python_read_by_headrace_s_own_reader_would_take_no_ast(choosing, monkeypatch):
    """The ast reads what the table says the ast reads (read_by_ast), not the name python"""
    _replace_language(monkeypatch, "python", reader=language_table.OWN, family="go")
    assert _reader_of("python") == "go"


def test_every_family_read_by_headrace_s_own_reader_has_its_naming_check():
    """The site calls NamingChecker._check_<family>(code, file_path, project_map) for a language the table reads by
    Headrace's own reader: each such family has it (JS/TS's is _check_js), so a new row is pointed here instead of
    failing at run time"""
    from headrace.checkers.naming import NamingChecker
    assert set(OWN_FAMILIES) == set(FAMILIES) - {"python"}
    for family in OWN_FAMILIES:
        check = getattr(NamingChecker, f"_check_{family}", None)
        assert callable(check), family
        assert "project_map" in inspect.signature(check).parameters, family
    assert not hasattr(NamingChecker, "_check_js_ts")


# A file of each language with names its default rules report
_SAMPLES = {
    "python": ("pkg/BadModule.py", "def BadName():\n    pass\n"),
    "javascript": ("src/a.js", "function bad_name() {}\nclass bad_class {}\n"),
    "typescript": ("src/a.ts", "function bad_name(): void {}\nclass bad_class {}\n"),
    "go": ("bad-file.go", "package main\n\nfunc bad_name() {}\n"),
    "java": ("src/bad_name.java", "package a;\nclass bad_name { void Bad_Method() {} }\n"),
    "kotlin": ("src/bad_name.kt", "package a\nclass bad_name { fun Bad_Method() {} }\n"),
    "rust": ("src/BadFile.rs", "fn BadName() {}\nstruct bad_type {}\n"),
    "php": ("src/a.php", "<?php\nclass bad_name { function Bad_Name() {} }\n"),
    "csharp": ("src/A.cs", "class bad_name { void bad_method() {} }\n"),
    "swift": ("Sources/A.swift", "func Bad_Name() {}\nclass bad_name {}\n"),
    "cpp": ("src/a.cc", "class bad_name {};\nint Bad__Name() { return 0; }\n"),
    "r": ("R/BadFile.R", "BadName <- function(x) x\n"),
}


@pytest.mark.parametrize("language", NAMES)
def test_each_language_s_findings_do_not_depend_on_being_given_the_scan_results(language):
    """What the engine now gives every file's naming check (the scan results) changes no family's findings but R's,
    whose reader reads them (here empty, as for a project with no R package facts)"""
    from headrace.checkers.naming import NamingChecker
    path, code = _SAMPLES[language]
    tree = ast.parse(code) if language_table.read_by_ast(language) else None
    alone = NamingChecker({}, language).check(code, path, tree=tree)
    assert alone, language  # the sample is reported, so the comparison means something
    given = NamingChecker({}, language).check(code, path, tree=tree, project_map={"files": []})
    assert [(v.line, v.message) for v in given] == [(v.line, v.message) for v in alone]


# ---------- the engine: CoreChecker._run_checkers gives the naming check the scan results ----------

class _Stop(Exception):
    """Raised by a stand-in naming check with what it was given"""


@pytest.mark.parametrize("language", NAMES)
def test_the_engine_gives_every_file_s_naming_check_the_scan_results(tmp_path, language):
    """Main gave them for `language == "r"` alone; R's naming reads them and every other family's check takes them"""
    from headrace.core import CoreChecker
    core = CoreChecker(tmp_path, "python", {}, gitignore=None)

    class Recorder:
        def check(self, *arguments, **keywords):
            raise _Stop(keywords)
    core.naming_checker_at = lambda *_arguments: Recorder()
    project_map = {"files": []}
    path, code = _SAMPLES[language]
    tree = ast.parse(code) if language_table.read_by_ast(language) else None
    with pytest.raises(_Stop) as stopped:
        core._run_checkers(path, code, language, tree, project_map, data=code.encode("utf-8"))
    assert stopped.value.args[0].get("project_map") is project_map
    assert stopped.value.args[0].get("tree") is tree


# ---------- the file stems a family's language fixes: NamingChecker._check_file_name ----------

_STEMS = ("package-info", "module-info", "mod", "lib", "main", "build", "setup", "conftest", "__init__", "other",
          "Package-info", "MOD", "lib.inner", "Foo.bar")
_DIRECTORIES = ("src/", "tests/")
_MAIN_JVM_STEMS = {"package-info", "module-info"}
_MAIN_RUST_STEMS = {"mod", "lib", "main", "build"}
_MAIN_R_STEMS = {"README", "NEWS", "CONTRIBUTING", "LICENSE", "index"}


def _style_fails(stem: str) -> bool:
    from headrace.checkers.naming_languages import NamingStyle
    core = stem.lstrip("_0123456789")
    return bool(core) and not NamingStyle("PascalCase").match(core)


def _main_reported(language, path: str) -> bool:
    """Whether main's _check_file_name reported path under a PascalCase files rule (no ignore, no project root):
    Python's stem cut by splitext, every other value's at the first dot; the stems every language fixes; `language in
    JVM_LANGUAGES` with _JVM_EXEMPT_FILE_STEMS; `language == "rust"` with _RUST_EXEMPT_FILE_STEMS; and Rust's cargo
    target files"""
    import posixpath
    name = posixpath.basename(path)
    stem = posixpath.splitext(name)[0] if language == "python" else name.split(".")[0]
    if stem in {"__init__", "__main__", "conftest", "setup"}:
        return False
    if language in ("java", "kotlin") and stem in _MAIN_JVM_STEMS:
        return False
    if language == "rust" and stem in _MAIN_RUST_STEMS:
        return False
    if not _style_fails(stem):
        return False
    return not (language == "rust" and path.startswith("tests/") and path.count("/") == 1)


def _reported(language, path: str) -> bool:
    found: list = []
    _checker(language, {"files": "PascalCase"})._check_file_name(path, found)
    return bool(found)


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_a_file_stem_exempt_from_the_file_name_rule_is_main_s(language):
    for directory in _DIRECTORIES:
        for stem in _STEMS:
            for suffix in (".java", ".rs", ".py", ".x"):
                path = f"{directory}{stem}{suffix}"
                assert _reported(language, path) == _main_reported(language, path), path


def test_the_exempt_stems_of_each_family_are_main_s():
    """Java's, Rust's and R's, as main's _JVM_EXEMPT_FILE_STEMS, _RUST_EXEMPT_FILE_STEMS and naming_r's
    R_EXEMPT_FILE_STEMS held them; none elsewhere"""
    main = {"jvm": _MAIN_JVM_STEMS, "rust": _MAIN_RUST_STEMS, "r": _MAIN_R_STEMS}
    stems = {row.name: set(row.exempt_file_stems) for row in FAMILY_ROWS}
    assert stems == {family: main.get(family, set()) for family in FAMILIES}


@pytest.mark.parametrize("family", FAMILIES)
def test_each_family_s_exempt_stems_are_its_row_s(monkeypatch, family):
    """Mutant: a literal again for a family (`language in JVM_LANGUAGES`, `language == "rust"`), or the stems of one
    family read for another"""
    before = language_table.FAMILY_ROW[family].exempt_file_stems
    _replace(monkeypatch, family, exempt_file_stems=("zz-top",))
    for row in ROWS:
        assert _reported(row.name, "src/zz-top.x") == (row.family != family), row.name
        for stem in filter(_style_fails, before):  # a stem the style passes is reported by no rule
            assert _reported(row.name, f"src/{stem}.x"), (row.name, stem)


@pytest.mark.parametrize("language", NAMES)
def test_each_language_s_exempt_stems_follow_its_row_s_family(monkeypatch, language):
    """A language pointed at another family takes that family's stems (Rust's crate roots for every language but
    Rust's, which takes Java's)"""
    own = language_table.ROW[language].family
    other = "jvm" if own == "rust" else "rust"
    _replace_language(monkeypatch, language, family=other)
    for stem in language_table.FAMILY_ROW[other].exempt_file_stems:
        assert not _reported(language, f"src/{stem}.x"), stem
    for stem in filter(_style_fails, language_table.FAMILY_ROW[own].exempt_file_stems):
        assert _reported(language, f"src/{stem}.x"), stem


@pytest.mark.parametrize("family", FAMILIES)
def test_every_family_row_hashes(family):
    hash(language_table.FAMILY_ROW[family])


# ---------- R's file name rule: _NamingR._check_r_file_name (reached through the check of the family r) ----------

# Main's answers under R's default files style (snake_case|kebab-case): whether the file name was reported. Main
# exempted the stems of naming_r.R_EXEMPT_FILE_STEMS (a stem cut by r_file_stem: the first dot, one leading _, a
# numbered prefix) and, in any case, those of R_EXEMPT_LOWER_STEMS
_MAIN_R_FILE_NAMES = {
    "R/README.R": False, "R/README.Rmd": False, "README.qmd": False, "R/NEWS.R": False, "R/LICENSE.R": False,
    "R/CONTRIBUTING.R": False, "R/index.Rmd": False, "R/01_README.R": False, "R/_README.R": False,
    "R/_disable_autoload.R": False, "R/good_name.R": False,
    "R/Readme.R": True, "R/News.R": True, "R/BadName.R": True, "R/Index.R": True, "R/READMEs.R": True,
    "R/mod.R": False, "R/Package-Info.R": True,
}


def _r_reported(path: str, language: str = "r") -> bool:
    from headrace.checkers.naming import NamingChecker
    checker = NamingChecker({}, "r")
    checker.language = language
    found: list = []
    checker._check_r_file_name(path, found)
    return bool(found)


@pytest.mark.parametrize("path", sorted(_MAIN_R_FILE_NAMES))
def test_an_r_file_name_exempt_from_the_rule_is_main_s(path):
    assert _r_reported(path) == _MAIN_R_FILE_NAMES[path]
    from headrace.checkers.naming import NamingChecker
    found = NamingChecker({}, "r").check("", path)  # the same through the check of the family r
    assert any(v.message.startswith("file name") for v in found) == _MAIN_R_FILE_NAMES[path]


def test_r_s_exempt_stems_are_its_row_s(monkeypatch):
    """Mutant: R's stems written in naming_r again, or read from another family's row"""
    _replace(monkeypatch, "r", exempt_file_stems=("BadName",))
    assert not _r_reported("R/BadName.R")
    assert _r_reported("R/README.R") and _r_reported("R/NEWS.R") and _r_reported("R/01_README.R")
    assert not _r_reported("R/_disable_autoload.R")  # R_EXEMPT_LOWER_STEMS, another fact, stays naming_r's


@pytest.mark.parametrize("family", FAMILIES)
def test_r_s_file_name_rule_reads_the_stems_of_its_language_s_family(monkeypatch, family):
    """The R language pointed at another family takes that family's stems (each family by itself)"""
    _replace_language(monkeypatch, "r", family=family)
    for stem in sorted(_MAIN_R_STEMS - set(language_table.FAMILY_ROW[family].exempt_file_stems) - {"index"}):
        assert _r_reported(f"R/{stem}.R"), stem
    _replace(monkeypatch, family, exempt_file_stems=("BadName",))
    assert not _r_reported("R/BadName.R")


def test_the_reader_column_holds_the_two_readers():
    """The naming dispatch takes the ast where read_by_ast says so and the family's check where the reader is OWN: a
    third reader would fall to no check, so the column holds exactly these two (the look's L1)"""
    assert {row.reader for row in ROWS} == {language_table.AST, language_table.OWN}


# The stems other families fix, which main's _check_r_file_name exempted for no checker language
_OTHER_FAMILIES_STEMS = ("package-info", "module-info", "mod", "lib", "main", "build")
# The stems of those a direct call for the language now exempts: its own family's (jvm's; rust's)
_OWN_STEMS_NOW = {"java": ("package-info", "module-info"), "kotlin": ("package-info", "module-info"),
                  "rust": ("mod", "lib", "main", "build")}


def _r_reported_in_style(path: str, language, style: str) -> bool:
    """_r_reported with the files style given (one that rejects every stem of _OTHER_FAMILIES_STEMS)"""
    from headrace.checkers.naming import NamingChecker
    checker = NamingChecker({"files": style}, "r")
    checker.language = language
    found: list = []
    checker._check_r_file_name(path, found)
    return bool(found)


@pytest.mark.parametrize("language", ("python", "go", "java", "kotlin", "rust", "cobol", None))
def test_r_s_stems_called_for_a_language_outside_the_family_r_differ_from_main(language):
    """DIFFERS FROM MAIN, on purpose, in two halves. Main's _check_r_file_name exempted R's stems
    (naming_r.R_EXEMPT_FILE_STEMS) for any checker language, and no other stem; it now exempts the stems of the
    language row's family, so a direct call for a language outside the family r (a value outside the table included)
    reports README.R; and a direct call for a language whose family fixes stems of its own exempts those, which main
    reported where the files style rejects them: package-info and module-info for Java and Kotlin, mod, lib, main and
    build for Rust (PascalCase here). No output changes: the program reaches _check_r_file_name only through _check_r,
    the naming check of the family r, whose languages' row holds R's stems
    (test_an_r_file_name_exempt_from_the_rule_is_main_s pins main's answers there)"""
    assert _r_reported("R/README.R", language)
    assert not _r_reported("R/README.R", "r")
    for stem in _OTHER_FAMILIES_STEMS:
        # main's answer for every checker language: reported (R's own row's answer, unchanged)
        assert _r_reported_in_style(f"R/{stem}.R", "r", "PascalCase"), stem
        assert _r_reported_in_style(f"R/{stem}.R", language, "PascalCase") is (
            stem not in _OWN_STEMS_NOW.get(language, ())), stem
