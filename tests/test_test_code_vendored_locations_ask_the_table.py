"""The C++ test code by content, the C++ vendored paths and the test locations a project declares, chosen by comparing
a family with a literal, now ask the table of languages (stream lang-guard-family, cluster C4b).

Three facts of the family rows, each a keyword column:
- test_code_by_content (cpp): the family has a rule by which a file is test code also by what it holds (C++: a test
  head or an include of a test framework). content_hash.is_test_code finds the family's rule by name,
  _test_code_by_content_<family>; checkers.duplication_content._DuplicationContent._test_code finds the family's
  reader of the checked file's test facts by name, _test_facts_<family> (the lead's ruling M1 on the look: Shape R; a
  family flagged without its own rule is no longer read as C++, it raises).
- vendored_paths (cpp): a file of the family below a vendored directory at the top of the project, or an
  amalgamation (source_walk.is_cpp_vendored_path), is vendored. Asked by _DuplicationContent._vendored and by
  detected_by_files.Evidence.note (a vendored file is no evidence of the family).
- declared_test_locations (php, csharp, swift): a project of the family declares test locations of its own (Composer
  autoload-dev, C# test projects, Swift test modules). checkers.project_tests.in_project_test_location finds the
  family's reader by name, _in_<family>_test_location, which asks the family's index (a method named after the
  family of the indexes given: ProjectTestLocations, or the duplicate checker's own); has_project_test_locations
  asks the column.

For each site, two halves (the pattern of tests/test_function_recognizer_asks_the_table.py): the answer is the one
main 655e27aa gave, for every name of the table, every family by itself and values outside it (main's answers written
out below); and a row changed at run time changes the answer, for every family by itself (the table decides, not a
literal beside the code).
"""
import pytest

from headrace import content_hash, language_table
from headrace.checkers import duplication_content, project_tests
from headrace.checkers.duplication import DuplicationChecker
from headrace.checkers.project_tests import ProjectTestLocations, has_project_test_locations
from headrace.content_hash import is_test_code
from headrace.detected_by_files import Evidence
from headrace.language_table import FAMILY_ROW, FAMILY_ROWS, ROW, ROWS

NAMES = tuple(row.name for row in ROWS)
FAMILIES = tuple(row.name for row in FAMILY_ROWS)
# Every language and family name, the titles (a name in another case), and values outside the table
VALUES = tuple(dict.fromkeys(NAMES + FAMILIES + tuple(row.title for row in ROWS) + (
    None, "", "cobol", "tsx", "c_sharp", "Go", "JVM", "JS", "CPP", "Python")))
# Values of no hash: an iterable of names is a project's set of languages to checkers.base.language_for_path
UNHASHABLE = ([], {}, ["cpp"], ["php"], ["swift"])

# A C++ test: an include of a test framework and a test head
CPP_TEST = "#include <gtest/gtest.h>\nTEST(Suite, Name) {\n}\n"
CPP_TEST_INCLUDES = ("system:gtest/gtest.h",)


def _outcome(function, *arguments):
    """What a call gives: its value, or the type of what it raised"""
    try:
        return function(*arguments)
    except Exception as error:  # noqa: BLE001  (the comparison is of outcomes)
        return ("raised", type(error))


def _extension(value) -> str:
    """The first extension of a language, of a family's first language, of the first name of a list; .cc otherwise"""
    if isinstance(value, list) and value:
        value = value[0]
    if isinstance(value, str) and value in FAMILY_ROW and value not in ROW:
        value = FAMILY_ROW[value].languages[0]
    row = ROW.get(value) if isinstance(value, str) else None
    return row.extensions[0] if row is not None else ".cc"


def _replace_family(monkeypatch, family: str, **columns) -> None:
    """The family row of family with columns changed, for the test's duration"""
    monkeypatch.setitem(language_table.FAMILY_ROW, family, language_table.FAMILY_ROW[family]._replace(**columns))


def _replace_language(monkeypatch, language: str, **columns) -> None:
    """The language row of language with columns changed, for the test's duration"""
    monkeypatch.setitem(language_table.ROW, language, language_table.ROW[language]._replace(**columns))


def _checker(language):
    return DuplicationChecker(language, {"content": {}})


# ---------- main's answers (main 655e27aa), written out ----------

# The values whose files are test code by their content (a test head, an include of a test framework):
# `language_family(language) != "cpp"` answered False for every other value
_MAIN_TEST_CODE_BY_CONTENT = ("cpp",)
# The values given as a checker's language whose file (src/widget.<the value's extension>) is vendored C++ code below
# third_party/, and whose checked file holding a C++ test is test code (`language_family(...) != "cpp"`); a list names
# a project's set of languages
_MAIN_CPP_CHECKER = ("cpp", ("cpp",))
# The values whose checker raises before the comparison (checkers.base.language_for_path, with no language)
_MAIN_CHECKER_RAISES = (None,)
# The values given as a family whose vendored file is no evidence (`family == "cpp" and is_cpp_vendored_path(rel)`)
_MAIN_VENDORED_EVIDENCE = ("cpp",)
# The values whose file asks a project index, and which method of which index: php the autoload-dev paths of its
# Composer packages, with the path normalised; csharp and swift the test project or test module of the path as given
_MAIN_DECLARED = {"php": ("php", "in_test_directories"), "csharp": ("csharp", "is_test"),
                  "swift": ("swift", "is_test")}


def _key(value):
    """A value as main's answers above name it (a list as a tuple)"""
    return tuple(value) if isinstance(value, list) else value


def _main_family(value):
    """The family a value's file is read in, as main's answers name it: a language's family, a family's own name, the
    first name of a list's family; the value itself otherwise"""
    if isinstance(value, list):
        value = value[0] if value else None
    if isinstance(value, str) and value in ROW:
        return ROW[value].family
    return value if isinstance(value, str) else None


# ---------- content_hash.is_test_code ----------

@pytest.mark.parametrize("value", VALUES + UNHASHABLE)
def test_test_code_by_content_is_main_s(value):
    """A file holding a test head and an include of a test framework is test code for C++ alone; without them, or
    below no test directory, for no value; below a test directory for every value (mutants: the content rule for
    every family; the column read from another family's row)"""
    expected = _key(value) in _MAIN_TEST_CODE_BY_CONTENT
    assert is_test_code("src/widget.cc", value, CPP_TEST_INCLUDES, 1) is expected
    assert is_test_code("src/widget.cc", value, CPP_TEST_INCLUDES) is expected
    assert is_test_code("src/widget.cc", value, (), 1) is expected
    assert is_test_code("src/widget.cc", value) is False
    assert is_test_code("tests/widget.cc", value) is True


def _rule_stand_in(monkeypatch, family, log):
    """A stand-in for the family's rule of test code by content (content_hash._test_code_by_content_<family>): it
    records its arguments and says yes"""
    def rule(path, imports, test_heads):
        log.append((family, path, tuple(imports or ()), test_heads))
        return True
    monkeypatch.setattr(content_hash, f"_test_code_by_content_{family}", rule, raising=False)


@pytest.mark.parametrize("family", FAMILIES)
def test_each_family_s_test_code_by_content_asks_the_table(monkeypatch, family):
    """Every family by itself: a family whose row no longer says test_code_by_content (its flag taken away at run time)
    has no rule by content; a family flagged at run time takes the rule named after it, and without one raises (it is
    not read as C++) (mutants: a literal put back for any one family; the flag read as "apply C++'s rule")"""
    flagged = not FAMILY_ROW[family].test_code_by_content
    _replace_family(monkeypatch, family, test_code_by_content=flagged)
    for value in FAMILY_ROW[family].languages + (family,):
        path = "src/widget" + _extension(value)
        if not flagged:
            assert is_test_code(path, value, CPP_TEST_INCLUDES, 1) is False, value
            continue
        assert _outcome(is_test_code, path, value, CPP_TEST_INCLUDES, 1) == ("raised", KeyError), value
        log = []
        _rule_stand_in(monkeypatch, family, log)
        assert is_test_code(path, value, CPP_TEST_INCLUDES, 1) is True
        assert log == [(family, path, CPP_TEST_INCLUDES, 1)]
        monkeypatch.delattr(content_hash, f"_test_code_by_content_{family}")


def test_every_family_with_test_code_by_content_has_its_readers():
    """The naming convention, both ways: a family has its rule content_hash._test_code_by_content_<family> and its
    reader of the checked file's test facts duplication_content._test_facts_<family> exactly when its row says
    test_code_by_content; that is C++ alone, as on main (mutant: a reader renamed)"""
    flagged = tuple(row.name for row in FAMILY_ROWS if row.test_code_by_content)
    assert flagged == _MAIN_TEST_CODE_BY_CONTENT
    for family in FAMILIES:
        has = family in flagged
        assert callable(getattr(content_hash, f"_test_code_by_content_{family}", None)) == has, family
        assert callable(getattr(duplication_content, f"_test_facts_{family}", None)) == has, family


# ---------- _DuplicationContent._test_code ----------

@pytest.fixture
def reads(monkeypatch):
    """The paths whose code the C++ recognizer read (cpp_symbols.cpp_symbols, which _test_code imports when it reads)"""
    from headrace import cpp_symbols
    read, recognizer = [], cpp_symbols.cpp_symbols

    def counted(code, *arguments, **keywords):
        read.append(code)
        return recognizer(code, *arguments, **keywords)
    monkeypatch.setattr(cpp_symbols, "cpp_symbols", counted)
    return read


@pytest.mark.parametrize("value", VALUES + UNHASHABLE)
def test_the_checked_file_s_test_code_is_main_s(reads, value):
    """The checked file's code is read for its test heads and includes in a C++ file alone, once per file and code
    (mutants: the code read for every family, which gives the same answer at a cost; the code never read)"""
    if _key(value) in _MAIN_CHECKER_RAISES:
        assert _outcome(_checker(value)._test_code, {}, "src/widget.cc", None, CPP_TEST)[0] == "raised"
        return
    expected = _key(value) in _MAIN_CPP_CHECKER
    checker = _checker(value)
    assert checker._test_code({}, "src/widget" + _extension(value), None, CPP_TEST) is expected
    assert checker._test_code({}, "src/widget" + _extension(value), None, CPP_TEST) is expected
    assert _checker(value)._test_code({}, "src/widget.cc", None, CPP_TEST) is expected
    assert _checker(value)._test_code({}, "src/widget.cc", None, None) is False
    assert len(reads) == (2 if expected else 0)


def test_a_partner_s_test_code_is_main_s():
    """A partner's entry: its recorded test_code, or the rule over its test heads and imports (C++ alone)"""
    checker = _checker("cpp")
    assert checker._test_code({}, "src/a.cc", {"test_code": False, "test_macros": 1}, None) is False
    assert checker._test_code({}, "src/a.cc", {"test_macros": 1}, None) is True
    assert checker._test_code({"imports": {"src/a.cc": list(CPP_TEST_INCLUDES)}}, "src/a.cc", {}, None) is True
    assert checker._test_code({}, "src/a.go", {"test_macros": 1}, None) is False
    assert _checker("go")._test_code({}, "src/a.go", {"test_macros": 1}, None) is False


@pytest.mark.parametrize("family", FAMILIES)
def test_each_family_s_checked_file_asks_the_table(monkeypatch, reads, family):
    """Every family by itself: the checked file's code is read only for a family whose row says test_code_by_content,
    by the family's own reader of test facts, and the facts go to the family's own rule; a family flagged at run time
    without a reader raises (it is not read as C++) (mutants: a literal put back for any one family; the flag read as
    "apply C++'s rule")"""
    flagged = not FAMILY_ROW[family].test_code_by_content
    _replace_family(monkeypatch, family, test_code_by_content=flagged)
    for language in FAMILY_ROW[family].languages:
        path = "src/widget" + _extension(language)
        if not flagged:
            assert _checker(language)._test_code({}, path, None, CPP_TEST) is False, language
            continue
        assert _outcome(_checker(language)._test_code, {}, path, None, CPP_TEST) == ("raised", KeyError), language
        facts, log = [], []
        monkeypatch.setattr(duplication_content, f"_test_facts_{family}",
                            lambda code: facts.append(code) or (["local:x.h"], 3), raising=False)
        _rule_stand_in(monkeypatch, family, log)
        assert _checker(language)._test_code({}, path, None, CPP_TEST) is True
        assert facts == [CPP_TEST] and log == [(family, path, ("local:x.h",), 3)]
        monkeypatch.delattr(duplication_content, f"_test_facts_{family}")
        monkeypatch.delattr(content_hash, f"_test_code_by_content_{family}")
    assert reads == []


# ---------- _DuplicationContent._vendored and Evidence.note ----------

@pytest.mark.parametrize("value", VALUES + UNHASHABLE)
def test_a_vendored_file_of_the_duplicate_checker_is_main_s(value):
    """A file below third_party/ is vendored in C++ alone, a file below src/ in no family"""
    if _key(value) in _MAIN_CHECKER_RAISES:
        assert _outcome(_checker(value)._vendored, "third_party/widget.cc")[0] == "raised"
        return
    expected = _key(value) in _MAIN_CPP_CHECKER
    assert _checker(value)._vendored("third_party/widget" + _extension(value)) is expected
    assert _checker(value)._vendored("third_party/widget.cc") is expected
    assert _checker(value)._vendored("src/widget.cc") is False


@pytest.mark.parametrize("value", VALUES)
def test_a_vendored_file_is_evidence_as_on_main(value):
    """The walk's file below third_party/ is no evidence of the family cpp; of every other value it is"""
    evidence = Evidence()
    evidence.note(value, "third_party", "a" + _extension(value))
    evidence.note(value, "src", "b" + _extension(value))
    expected = 1 if value in _MAIN_VENDORED_EVIDENCE else 2
    assert evidence._families == {value: expected}


@pytest.mark.parametrize("value", UNHASHABLE)
def test_a_family_of_no_hash_raises_as_on_main(value):
    """A value of no hash is counted under its own name, which raises (main's outcome)"""
    assert _outcome(Evidence().note, value, "third_party", "a.cc")[0] == "raised"


@pytest.mark.parametrize("family", FAMILIES)
def test_each_family_s_vendored_paths_ask_the_table(monkeypatch, family):
    """Every family by itself: its row's vendored_paths turned over turns over whether its file below third_party/ is
    vendored (the duplicate checker) and whether it is evidence (detection by files) (mutant: a literal put back for
    any one family)"""
    flipped = not FAMILY_ROW[family].vendored_paths
    _replace_family(monkeypatch, family, vendored_paths=flipped)
    for language in FAMILY_ROW[family].languages:
        assert _checker(language)._vendored("third_party/widget" + _extension(language)) is flipped, language
        assert _checker(language)._vendored("src/widget" + _extension(language)) is False
    evidence = Evidence()
    evidence.note(family, "third_party", "a" + _extension(family))
    assert evidence._families == ({} if flipped else {family: 1})


# ---------- in_project_test_location: the test locations a project declares ----------

class _Index:
    """A stand-in for a family's index of test locations: it records the method asked and the path, and says yes"""

    def __init__(self, log, family):
        self.log, self.family = log, family

    def in_test_directories(self, path):
        self.log.append((self.family, "in_test_directories", path))
        return True

    def is_test(self, path):
        self.log.append((self.family, "is_test", path))
        return True


def _locations(monkeypatch, log, families=FAMILIES):
    """ProjectTestLocations whose index of each family (a method named after it) is a stand-in"""
    locations = ProjectTestLocations({}, None)
    for family in families:
        monkeypatch.setattr(locations, family, lambda family=family: _Index(log, family), raising=False)
    return locations


def _duplication_checker(monkeypatch, language, log):
    """A duplicate checker whose own index of each family with declared test locations is a stand-in"""
    checker = _checker(language)
    for family in _MAIN_DECLARED:
        monkeypatch.setattr(checker, f"_{family}_index", lambda project_map, family=family: _Index(log, family))
    return checker


@pytest.mark.parametrize("value", VALUES + UNHASHABLE)
def test_the_declared_test_locations_are_main_s(monkeypatch, value):
    """Init's proposals (ProjectTestLocations.is_test_file), the skipped notes (has_project_test_locations) and the
    duplicate body check (_is_test_file) ask the index of php, csharp and swift alone, each by its own method (mutants:
    the index of every family asked; php asked by is_test; csharp's path normalised)"""
    path = "./src/Widget" + _extension(value)
    if _key(value) in _MAIN_CHECKER_RAISES:
        assert _outcome(has_project_test_locations, path, value)[0] == "raised"
        assert _outcome(_locations(monkeypatch, []).is_test_file, path, value)[0] == "raised"
        return
    family = _main_family(value)
    asked = _MAIN_DECLARED.get(family)
    expected = [] if asked is None else [asked + ("src/Widget.php" if family == "php" else path,)]
    log = []
    assert _locations(monkeypatch, log).is_test_file(path, value) is bool(asked)
    assert log == expected
    assert has_project_test_locations(path, value) is bool(asked)
    log = []
    assert _duplication_checker(monkeypatch, value, log)._is_test_file({}, path) is bool(asked)
    assert log == expected


def test_the_duplicate_checker_asks_php_s_index_without_scan_results():
    """The duplicate checker gives PHP's index the scan results or, without them, none ({}), as main's lambda did;
    C#'s and Swift's indexes are given the value as it is (mutant: PHP's index given None, which raises)"""
    assert _checker("php")._is_test_file(None, "src/Widget.php") is False
    assert _checker("csharp")._is_test_file(None, "src/Widget.cs") is False


def test_every_family_with_declared_test_locations_has_its_readers():
    """The naming convention, both ways: a family has its reader _in_<family>_test_location and an index method named
    after it in ProjectTestLocations and in the duplicate checker's indexes exactly when its row says
    declared_test_locations; the families are main's three (mutant: a reader renamed)"""
    declared = tuple(row.name for row in FAMILY_ROWS if row.declared_test_locations)
    assert declared == tuple(_MAIN_DECLARED)
    for family in FAMILIES:
        has = family in declared
        assert callable(getattr(project_tests, f"_in_{family}_test_location", None)) == has, family
        assert callable(getattr(ProjectTestLocations, family, None)) == has, family
        assert callable(getattr(duplication_content._TestLocationIndexes, family, None)) == has, family


@pytest.mark.parametrize("family", FAMILIES)
def test_each_family_s_declared_test_locations_ask_the_table(monkeypatch, family):
    """Every family by itself: its row's declared_test_locations turned over turns the answer over. A family that
    declares them asks no index once its row says no; a family that does not takes the reader named after it once its
    row says yes (a stand-in reader here) (mutant: a literal put back for any one family)"""
    declares = FAMILY_ROW[family].declared_test_locations
    _replace_family(monkeypatch, family, declared_test_locations=not declares)
    if not declares:
        def reader(indexes, path, family=family):
            return getattr(indexes, family)().is_test(path)
        monkeypatch.setattr(project_tests, f"_in_{family}_test_location", reader, raising=False)
    for language in FAMILY_ROW[family].languages:
        path = "src/Widget" + _extension(language)
        log = []
        assert _locations(monkeypatch, log).is_test_file(path, language) is not declares, language
        assert has_project_test_locations(path, language) is not declares, language
        assert [entry[0] for entry in log] == ([] if declares else [family])


@pytest.mark.parametrize("family", tuple(_MAIN_DECLARED))
def test_a_language_moved_to_another_family_takes_that_family_s_reader(monkeypatch, family):
    """A family pointed at another family's reader: its language moved to the next family with declared test locations
    asks that family's index, by that family's method"""
    families = tuple(_MAIN_DECLARED)
    other = families[(families.index(family) + 1) % len(families)]
    language = FAMILY_ROW[family].languages[0]
    _replace_language(monkeypatch, language, family=other)
    path = "src/Widget" + _extension(language)
    log = []
    assert _locations(monkeypatch, log).is_test_file(path, language) is True
    assert log == [_MAIN_DECLARED[other] + (path,)]
