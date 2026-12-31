"""The recognizer of functions chosen by comparing a language or a family with a literal now asks the table of languages
(stream lang-guard-family, cluster C4a: the recognizer of functions).

Two sites, each a reader found by name (the designer's answer 1 of 2026-12-14: the table decides who takes part, the
site keeps a naming convention and no list of its own); the language-row columns `reader` and records_method_classes
say who takes part:
- checkers.duplication_content._declared_with_tests (the functions of a file the regex rules recognize, with the test
  flags and the C++ names): a family whose languages are read by Headrace's own reader (OWN) has its recognizer
  _declared_<family>, called with the language as given (the JVM recognizer reads Java and Kotlin apart); every other
  value (Python, read by Python's ast; a value outside the table) recognizes none. The family is
  languages.language_family's, so a family's name given as the language (js, jvm) takes the family's recognizer, as on
  main.
- core_baseline.method_owners (the class of each method, ruling R2 iii): per LANGUAGE (Java's and Kotlin's owners are
  read apart), a language read by Headrace's own reader whose recognizer records the class of each method (the language
  rows' keyword column records_method_classes, False for JS/TS: scanner.parse_js_symbols records no class) has its
  reader _owners_<language>; every other value, None.

For each site, two halves (the pattern of tests/test_marker_manifest_scan_facts_ask_the_table.py): the answer is the
one main 28f5b6af gave, for every name of the table, every family by itself and values outside it (main's answers on a
snippet of each family, and main's choice of recognizer, written out below); and a row changed at run time changes the
answer (the table decides, not a literal beside the code).
"""
import pytest

from headrace import language_table
from headrace.checkers import duplication_content
from headrace.checkers.duplication_content import _declared_with_tests, declared_functions
from headrace import core_baseline
from headrace.core_baseline import method_owners
from headrace.language_table import FAMILY_ROWS, OWN, ROWS

NAMES = tuple(row.name for row in ROWS)
FAMILIES = tuple(row.name for row in FAMILY_ROWS)
# Every language and family name, the titles (a name in another case), and values outside the table
VALUES = tuple(dict.fromkeys(NAMES + FAMILIES + tuple(row.title for row in ROWS) + (
    None, "", "cobol", "tsx", "c_sharp", "Go", "JVM", "JS", "CPP", "Python")))
# Values of no hash
UNHASHABLE = ([], {}, ["go"], ["jvm"])


def _replace_language(monkeypatch, language: str, **columns) -> None:
    """The language row of language with columns changed, for the test's duration"""
    monkeypatch.setitem(language_table.ROW, language, language_table.ROW[language]._replace(**columns))


def _outcome(function, *arguments):
    """What a call gives: its value, or the type of what it raised"""
    try:
        return function(*arguments)
    except Exception as error:  # noqa: BLE001  (the comparison is of outcomes)
        return ("raised", type(error))


# ---------- A snippet of each family (and Kotlin's own, which the JVM readers read apart from Java's) ----------

SNIPPETS = {
    "python": "class A:\n    def run(self):\n        pass\n\n\ndef f():\n    pass\n",
    "js": "function f() {\n}\nclass A {\n  run() {\n  }\n}\nconst g = () => {\n};\n",
    "go": "package p\n\nfunc (s *S) Run() {\n}\n\nfunc F() {\n}\n",
    "jvm": "class A {\n  void run() {\n  }\n  class B {\n    void go() {\n    }\n  }\n}\n",
    "kotlin": "class A {\n  fun run() {\n  }\n  object B {\n    fun go() {\n    }\n  }\n}\nfun top() {\n}\n",
    # a function of a #[cfg(test)] module without #[test] (a test by its module)
    "rust": ("struct S;\nimpl S {\n    fn run(&self) {\n    }\n}\nfn f() {\n}\n#[cfg(test)]\nmod tests {\n"
             "    #[test]\n    fn t() {\n    }\n    fn helper() {\n    }\n}\n"),
    "php": "<?php\nclass A {\n  function run() {\n  }\n}\ninterface I {\n  function abs();\n}\nfunction f() {\n}\n",
    # a local function (declared, no owner) and an operator (no function, an owner)
    "csharp": ("class A {\n  void Run() {\n    int Local() {\n      return 1;\n    }\n  }\n"
               "  class B {\n    void Go() {\n    }\n  }\n"
               "  public static A operator +(A a, A b) {\n    return a;\n  }\n}\n"),
    # an operator (no function, an owner)
    "swift": ("class A {\n  func run() {\n  }\n  static func + (a: A, b: A) -> A {\n    return a\n  }\n}\n"
              "extension A {\n  func more() {\n  }\n}\nfunc f() {\n}\n"),
    "cpp": ("namespace n {\nclass A {\n  void run() {\n  }\n};\n}\nvoid n::A::go() {\n}\nvoid free() {\n}\n"
            "TEST(Suite, Name) {\n}\n"),
    "r": ("f <- function(x) {\n  x\n}\nA <- R6::R6Class(\"A\", public = list(run = function() {\n  1\n}))\n"
          "setMethod(\"show\", \"A\", function(object) {\n  1\n})\n"),
}
# A Kotlin snippet that the JVM recognizer reads apart from Java's (a backticked name, an expression body)
KOTLIN_APART = "class A {\n  fun `a b`() {\n  }\n  fun run(): Int = 1\n}\n"
# An R Markdown document: its R chunks alone are read when the path names a document
R_DOCUMENT = "# T\n\n```{r}\nf <- function(x) {\n  x\n}\n```\n"
R_DOCUMENT_R6 = "# T\n\n```{r}\nA <- R6::R6Class(\"A\", public = list(run = function() {\n  1\n}))\n```\n"


def _snippet(value) -> str:
    """The snippet of a value: its own (kotlin), its family's (a language, a family), else Go's"""
    if value in SNIPPETS:
        return SNIPPETS[value]
    row = language_table.ROW.get(value) if isinstance(value, str) else None
    return SNIPPETS[row.family] if row is not None else SNIPPETS["go"]


# ---------- _declared_with_tests: main's answers ----------

_NONE = ([], [], {})
_JS = ([("f", 1), ("g", 7)], [], {})
_JVM = ([("run", 2), ("go", 5)], [], {})
# main 28f5b6af's _declared_with_tests(_snippet(value), value) for each value; every other value: _NONE
_MAIN_DECLARED = {
    "javascript": _JS,
    "typescript": _JS,
    "js": _JS,
    "go": ([("Run", 3), ("F", 6)], [], {}),
    "java": _JVM,
    "jvm": _JVM,
    "kotlin": ([("run", 2), ("go", 5), ("top", 9)], [], {}),
    "rust": ([("run", 3), ("f", 6), ("t", 11), ("helper", 13)], [("t", 11), ("helper", 13)], {}),
    "php": ([("run", 3), ("f", 9)], [], {}),
    "csharp": ([("Run", 2), ("Local", 3), ("Go", 8)], [], {}),
    "swift": ([("run", 2), ("more", 9), ("f", 12)], [], {}),
    "cpp": ([("run", 3), ("go", 7), ("free", 9), ("TEST", 11)], [("Suite.Name", 11)],
            {("run", 3): "run", ("go", 7): "go", ("free", 9): "free", ("TEST", 11): "Suite.Name"}),
    "r": ([("f", 1), ("run", 4), ("show", 7)], [], {}),
}
# main's choice of recognizer: the family whose branch a value took (`language == "go"`, `family == "jvm"`,
# `language == "rust"`, "php", "csharp", "swift", "cpp", `family == "js"`, `language == "r"`), None for none
_MAIN_DECLARED_READER = {"go": "go", "java": "jvm", "kotlin": "jvm", "jvm": "jvm", "rust": "rust", "php": "php",
                         "csharp": "csharp", "swift": "swift", "cpp": "cpp", "javascript": "js", "typescript": "js",
                         "js": "js", "r": "r"}


@pytest.mark.parametrize("value", VALUES)
def test_the_functions_a_file_declares_are_main_s(value):
    """Every language, every family by itself (a family's name given as the language too) and values outside the table
    (mutants: the JVM recognizer read without the language; JS/TS asked by the language row, which leaves out the
    family name js; Python given a recognizer)"""
    expected = _MAIN_DECLARED.get(value, _NONE)
    assert _declared_with_tests(_snippet(value), value) == expected
    assert declared_functions(_snippet(value), value) == expected[0]


@pytest.mark.parametrize("value", UNHASHABLE)
def test_a_value_of_no_hash_declares_no_function(value):
    assert _declared_with_tests(SNIPPETS["go"], value) == _NONE


def test_the_jvm_recognizer_reads_the_language_as_given():
    """The JVM branch passed the language on (jvm_functions(code, language)): Kotlin is read apart from Java, and the
    family's name given as the language as main read it (mutant: the language replaced by the family)"""
    assert _declared_with_tests(KOTLIN_APART, "kotlin") == ([("a b", 2), ("run", 4)], [], {})
    assert _declared_with_tests(KOTLIN_APART, "java") == _NONE
    assert _declared_with_tests(KOTLIN_APART, "jvm") == _NONE


def test_the_r_recognizer_reads_a_document_by_its_path():
    """R's recognizer is given the path: a document is read in its R chunks (mutant: the path dropped)"""
    assert _declared_with_tests(R_DOCUMENT, "r", "doc.Rmd") == ([("f", 4)], [], {})
    assert _declared_with_tests(R_DOCUMENT, "r") == _NONE
    assert declared_functions(R_DOCUMENT, "r", "doc.Rmd") == [("f", 4)]


@pytest.fixture
def choosing_recognizer(monkeypatch):
    """Each family's recognizer _declared_<family> replaced by one that says which was chosen and with what"""
    for family in FAMILIES:
        def chosen(code, language, path=None, family=family):
            return [(family, language, path)], [], {}
        monkeypatch.setattr(duplication_content, f"_declared_{family}", chosen, raising=False)


@pytest.mark.parametrize("value", VALUES + UNHASHABLE)
def test_the_recognizer_chosen_is_main_s(choosing_recognizer, value):
    """main's branch for every value, the language and the path passed on as given"""
    family = _MAIN_DECLARED_READER.get(value) if isinstance(value, str) else None
    expected = ([(family, value, "p")], [], {}) if family is not None else _NONE
    assert _declared_with_tests("", value, "p") == expected


def test_every_family_read_by_headrace_s_own_reader_has_its_recognizer():
    """The naming convention: each family whose languages are read by Headrace's own reader has _declared_<family>;
    Python's (read by Python's ast) has none (mutant: a recognizer renamed)"""
    for family in FAMILY_ROWS:
        own = all(language_table.ROW[name].reader == OWN for name in family.languages)
        assert callable(getattr(duplication_content, f"_declared_{family.name}", None)) == own, family.name


def test_the_recognizer_asks_the_table(choosing_recognizer, monkeypatch):
    """A row changed at run time changes the recognizer: a language moved to another family takes that family's
    recognizer, with its own name passed on; a language read by Python's ast takes none; Python read by Headrace's own
    reader takes the recognizer its family would have (mutants: a literal back for go, r or the JS family)"""
    _replace_language(monkeypatch, "go", family="r")
    _replace_language(monkeypatch, "r", family="go")
    _replace_language(monkeypatch, "typescript", family="cpp")
    _replace_language(monkeypatch, "javascript", reader=language_table.AST)
    assert _declared_with_tests("", "go") == ([("r", "go", None)], [], {})
    assert _declared_with_tests("", "r") == ([("go", "r", None)], [], {})
    assert _declared_with_tests("", "typescript") == ([("cpp", "typescript", None)], [], {})
    # js's languages: javascript read by Python's ast now, so the family takes part no more (by either name)
    assert _declared_with_tests("", "javascript") == _NONE
    assert _declared_with_tests("", "js") == _NONE
    _replace_language(monkeypatch, "kotlin", reader=language_table.AST)
    assert _declared_with_tests("", "java") == _NONE
    _replace_language(monkeypatch, "python", reader=OWN)
    assert _declared_with_tests("", "python") == ([("python", "python", None)], [], {})


# The families read by Headrace's own reader, each with another such family its first language is moved to below
_OWN_FAMILIES = tuple(row.name for row in FAMILY_ROWS
                      if all(language_table.ROW[name].reader == OWN for name in row.languages))
_MOVED_TO = dict(zip(_OWN_FAMILIES, _OWN_FAMILIES[1:] + _OWN_FAMILIES[:1]))


@pytest.mark.parametrize("family", _OWN_FAMILIES)
def test_each_family_s_recognizer_asks_the_table(choosing_recognizer, monkeypatch, family):
    """Every family by itself (Addendum 7): its first language moved to another family takes that family's recognizer;
    its languages read by Python's ast take none, by a language's name or the family's (mutants: a literal put back for
    any one family)"""
    first = language_table.FAMILY_ROW[family].languages[0]
    other = _MOVED_TO[family]
    with monkeypatch.context() as patch:
        _replace_language(patch, first, family=other)
        assert _declared_with_tests("", first) == ([(other, first, None)], [], {})
    for name in language_table.FAMILY_ROW[family].languages:
        _replace_language(monkeypatch, name, reader=language_table.AST)
    for value in language_table.FAMILY_ROW[family].languages + (family,):
        assert _declared_with_tests("", value) == _NONE, value


def test_the_recognizer_asks_the_real_reader_of_the_family_the_table_says(monkeypatch):
    """Without stand-ins: Go's file given as a language of the family rust is read by Rust's recognizer (a family
    pointed at another family's reader)"""
    rust = SNIPPETS["rust"]
    _replace_language(monkeypatch, "go", family="rust")
    assert _declared_with_tests(rust, "go") == _MAIN_DECLARED["rust"]


# ---------- method_owners: main's answers ----------

# main 28f5b6af's method_owners(_snippet(value), value) for each value; every other value: None
_MAIN_OWNERS = {
    "go": {("Run", 3): "S.Run"},
    "java": {("run", 2): "A.run", ("go", 5): "A.B.go"},
    "kotlin": {("run", 2): "A.run", ("go", 5): "A.B.go"},
    "rust": {("run", 3): "S.run"},
    "php": {("run", 3): "A.run", ("abs", 7): "I.abs"},
    "csharp": {("Run", 2): "A.Run", ("Go", 8): "A.B.Go", ("operator+", 11): "A.operator+"},
    "swift": {("run", 2): "A.run", ("+", 4): "A.+", ("more", 9): "A.more"},
    "cpp": {("run", 3): "n::A::run", ("go", 7): "n::A::go"},
    "r": {("run", 4): "A.run", ("show", 7): "A.show"},
}
# main's choice: `language == "go"`, "java", "kotlin", "rust", "php", "csharp", "swift", "cpp", "r"; None for the rest
_MAIN_OWNERS_READER = ("go", "java", "kotlin", "rust", "php", "csharp", "swift", "cpp", "r")


@pytest.mark.parametrize("value", VALUES)
def test_the_owners_of_methods_are_main_s(value):
    """Every language, every family by itself and values outside the table (mutants: Kotlin read as Java; JS/TS given
    owners; a family name such as jvm given the owners of its languages)"""
    found = method_owners(_snippet(value), value)
    if value in _MAIN_OWNERS:
        assert type(found) is core_baseline.SourceOwners
        assert found == _MAIN_OWNERS[value]
    else:
        assert found is None


@pytest.mark.parametrize("value", UNHASHABLE)
def test_a_value_of_no_hash_has_no_owners(value):
    assert method_owners(SNIPPETS["go"], value) is None


def test_kotlin_s_owners_are_read_apart_from_java_s():
    assert method_owners(KOTLIN_APART, "kotlin") == {("a b", 2): "A.a b", ("run", 4): "A.run"}
    assert method_owners(KOTLIN_APART, "java") == {}
    assert method_owners(KOTLIN_APART, "jvm") is None


def test_r_s_owners_read_a_document_by_its_path():
    """mutant: the path dropped"""
    assert method_owners(R_DOCUMENT_R6, "r", "doc.Rmd") == {("run", 4): "A.run"}
    assert method_owners(R_DOCUMENT_R6, "r") == {}


@pytest.mark.parametrize("language", ("javascript", "typescript"))
def test_js_ts_have_no_owners(language):
    """JS/TS's recognizer records no class (their rows' records_method_classes): no owners for any code"""
    assert not language_table.ROW[language].records_method_classes
    for code in SNIPPETS.values():
        assert method_owners(code, language) is None


@pytest.fixture
def choosing_owners(monkeypatch):
    """Each language's reader _owners_<language> replaced by one that says which was chosen and with what"""
    for language in NAMES:
        def chosen(code, path=None, language=language):
            return core_baseline.SourceOwners({(language, 1): str(path)})
        monkeypatch.setattr(core_baseline, f"_owners_{language}", chosen, raising=False)


@pytest.mark.parametrize("value", VALUES + UNHASHABLE)
def test_the_owners_reader_chosen_is_main_s(choosing_owners, value):
    """main's branch for every value, the path passed on"""
    chosen = method_owners("", value, "p")
    if isinstance(value, str) and value in _MAIN_OWNERS_READER:
        assert chosen == {(value, 1): "p"}
    else:
        assert chosen is None


def test_every_language_whose_recognizer_records_classes_has_its_owners_reader():
    """The naming convention, both ways: each language read by Headrace's own reader whose recognizer records the class
    of each method has _owners_<language>; every other language has none: Python (its owners are python_owners', from
    the syntax tree) and JS/TS (mutant: a reader renamed)"""
    for row in ROWS:
        expected = row.reader == OWN and row.records_method_classes
        assert callable(getattr(core_baseline, f"_owners_{row.name}", None)) == expected, row.name
    # the languages with owners are main's, so the test below covers each of them by itself
    assert {row.name for row in ROWS if row.reader == OWN and row.records_method_classes} == set(_MAIN_OWNERS_READER)


@pytest.mark.parametrize("language", _MAIN_OWNERS_READER)
def test_each_language_s_owners_ask_the_table(choosing_owners, monkeypatch, language):
    """Every language with owners by itself (Addendum 7): read by Python's ast, or its recognizer recording no class, it
    has no owners here (mutants: a literal put back for any one language)"""
    assert method_owners("", language) == {(language, 1): "None"}
    with monkeypatch.context() as patch:
        _replace_language(patch, language, records_method_classes=False)
        assert method_owners("", language) is None
    _replace_language(monkeypatch, language, reader=language_table.AST)
    assert method_owners("", language) is None


@pytest.mark.parametrize("language", ("javascript", "typescript"))
def test_js_ts_owners_ask_the_table(choosing_owners, monkeypatch, language):
    """JS/TS's row saying its recognizer records classes takes the reader by the naming convention"""
    _replace_language(monkeypatch, language, records_method_classes=True)
    assert method_owners("", language) == {(language, 1): "None"}


def test_the_owners_reader_asks_the_table(choosing_owners, monkeypatch):
    """A row changed at run time changes the answer: a language read by Python's ast has no owners here; Python read by
    Headrace's own reader takes its reader (mutants: a literal back for go, java or r)"""
    _replace_language(monkeypatch, "go", reader=language_table.AST)
    _replace_language(monkeypatch, "java", reader=language_table.AST)
    _replace_language(monkeypatch, "r", reader=language_table.AST)
    _replace_language(monkeypatch, "python", reader=OWN)
    assert method_owners("", "go") is None
    assert method_owners("", "java") is None
    assert method_owners("", "r") is None
    assert method_owners("", "kotlin") == {("kotlin", 1): "None"}
    assert method_owners("", "python") == {("python", 1): "None"}


def test_the_owners_of_a_language_the_table_no_longer_reads_by_its_own_reader_are_none(monkeypatch):
    """Without stand-ins: Go read by Python's ast has no owners here"""
    _replace_language(monkeypatch, "go", reader=language_table.AST)
    assert method_owners(SNIPPETS["go"], "go") is None
    assert _outcome(method_owners, SNIPPETS["rust"], "rust") == _MAIN_OWNERS["rust"]
