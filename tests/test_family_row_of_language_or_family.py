"""The second form of reaching a family's row from a value, `family_row(language_family(x))`, is a named helper of the
table of languages, language_table.family_row_of_language_or_family, beside language_family_row (stream
lang-guard-family, its closing branch, step 2; the designer's answer of 2026-12-16 on the question "two forms to a
family row": both forms are intended, since they answer different questions, "a language" and "a language or a
family's name", and a named helper makes the site's choice visible by name instead of by the shape of the call).

- language_family_row(x): the family row of a language; None for a family's name that names no language (js, jvm).
- family_row_of_language_or_family(x): a language's name answers as its family, a family's name as that family;
  None for a value that is neither (a title, None, "", a grammar's name that is no language's, a value of no hash).

The helper's answers are written out below for every name of the table and values outside it, and held equal to the
old form's for every one of them; the two forms differ for js and jvm alone. Each site that wrote the old form now asks
the helper (a recorder in its place sees the question) and, for every value the test asks it with, answers as with the
old form in the helper's place. That swaps the helper alone: the sites' other edits, which read the family's name from
the row the helper gives (row.name in a reader's name, a title, a return value), run the same in both, and are held by
test_a_row_s_name_is_its_key here and by the families' own tests (tests/test_function_recognizer_asks_the_table.py,
tests/test_test_code_vendored_locations_ask_the_table.py and others), not by this file alone.
"""
from types import SimpleNamespace

import pytest

from headrace import config_fallback, config_infer, content_hash, language_table
from headrace.checkers import base, duplication_content, project_tests
from headrace.checkers.duplication_content import _declared_with_tests, _DuplicationContent
from headrace.language_table import FAMILY_ROW, FAMILY_ROWS, GRAMMARS, ROWS, family_row, language_family_row
from headrace.languages import language_family

HELPER = "family_row_of_language_or_family"
# The family each language and each family's name answers as (main's family_row(language_family(x)), written out)
WRITTEN = {"python": "python", "javascript": "js", "typescript": "js", "go": "go", "java": "jvm", "kotlin": "jvm",
           "rust": "rust", "php": "php", "csharp": "csharp", "swift": "swift", "cpp": "cpp", "r": "r",
           "js": "js", "jvm": "jvm"}
# Values that answer None: titles, grammars' names that are no language's, and values outside the table
NONE = tuple(dict.fromkeys(tuple(row.title for row in ROWS if row.title not in WRITTEN) + tuple(
    grammar for grammar in GRAMMARS if grammar not in WRITTEN) + (None, "", "cobol", "Python", "JS", "JVM", "C++",
                                                                    "c_sharp", "tsx", 0, 1.5, b"go")))
UNHASHABLE = ([], {}, ["go"], {"js": 1}, set())
VALUES = tuple(WRITTEN) + NONE + UNHASHABLE


def _helper():
    return getattr(language_table, HELPER)


def _old(value):
    """main's form, written at each site: family_row(language_family(value))"""
    return family_row(language_family(value))


# ---------- the helper's answers ----------

def test_the_written_answers_cover_every_language_and_family_of_the_table():
    assert set(WRITTEN) >= {row.name for row in ROWS} | {row.name for row in FAMILY_ROWS}


@pytest.mark.parametrize("value", VALUES, ids=repr)
def test_the_old_form_gives_the_written_answers(value):
    expected = FAMILY_ROW[WRITTEN[value]] if isinstance(value, str) and value in WRITTEN else None
    assert _old(value) is expected


@pytest.mark.parametrize("value", VALUES, ids=repr)
def test_the_helper_gives_the_written_answers(value):
    expected = FAMILY_ROW[WRITTEN[value]] if isinstance(value, str) and value in WRITTEN else None
    assert _helper()(value) is expected


@pytest.mark.parametrize("value", VALUES, ids=repr)
def test_the_helper_answers_as_the_old_form(value):
    assert _helper()(value) is _old(value)


@pytest.mark.parametrize("value", VALUES, ids=repr)
def test_the_two_forms_differ_for_a_family_s_name_that_names_no_language_alone(value):
    differ = _helper()(value) is not language_family_row(value)
    assert differ is (value in ("js", "jvm"))


def test_a_row_s_name_is_its_key():
    # the sites that need the family's name read it from the row the helper gives
    for row in FAMILY_ROWS:
        assert FAMILY_ROW[row.name] is row


# ---------- the table decides ----------

@pytest.mark.parametrize("family", [row.name for row in FAMILY_ROWS])
def test_the_helper_reads_the_family_rows(monkeypatch, family):
    changed = FAMILY_ROW[family]._replace(languages=FAMILY_ROW[family].languages + ("cobol",))
    monkeypatch.setitem(language_table.FAMILY_ROW, family, changed)
    assert _helper()(family) is changed
    for row in ROWS:
        assert (_helper()(row.name) is changed) is (row.family == family)


@pytest.mark.parametrize("language", [row.name for row in ROWS])
def test_the_helper_reads_the_language_rows(monkeypatch, language):
    other = "r" if language_table.ROW[language].family != "r" else "go"
    monkeypatch.setitem(language_table.ROW, language, language_table.ROW[language]._replace(family=other))
    assert _helper()(language) is FAMILY_ROW[other]


# ---------- each site asks the helper ----------

class _Asked:
    """The helper in a module's place: records each question and answers as the given form"""

    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def __call__(self, value):
        self.asked.append(value)
        return self.answer(value)


def _patch(monkeypatch, module, form) -> _Asked:
    """The helper replaced by a recorder of form, in the table (where a site imports it at the call) and in module
    (where a site imported it at the module's top)"""
    asked = _Asked(form)
    monkeypatch.setattr(language_table, HELPER, asked)
    if hasattr(module, HELPER):
        monkeypatch.setattr(module, HELPER, asked)
    return asked


_GO_GENERATED = "// Code generated by x. DO NOT EDIT.\n\npackage x\n"
_CPP_TEST = "#include <gtest/gtest.h>\nTEST(A, B) {}\n"


def _built_in(value):
    from headrace.config_lint_families import built_in_value
    return built_in_value("test_presence.enabled", value)


def _vendored(value):
    return _DuplicationContent._vendored(SimpleNamespace(language=value), "third_party/x/a.cpp")


def _test_code(value):
    checker = SimpleNamespace(language=value, _content_test_memo=None)
    return _DuplicationContent._test_code(checker, {}, "src/a.cpp", None, _CPP_TEST)


def _fallback(monkeypatch, value):
    monkeypatch.setattr(config_fallback, "reach_of", lambda _path: value)
    return config_fallback.fallback_note(".")


# site -> (the module whose name the site reads the helper by, the call of the site for a value, the value the site
# asks the helper about for that value)
SITES = {
    "config_lint_families.built_in_value": (None, lambda mp, v: _built_in(v), lambda v: v),
    "config_infer._family_of": (config_infer, lambda mp, v: config_infer._family_of(v), lambda v: v),
    "checkers.base.is_generated": (base, lambda mp, v: base.is_generated(_GO_GENERATED, v, "a.go"), lambda v: v),
    "duplication_content._vendored": (duplication_content, lambda mp, v: _vendored(v),
                                      lambda v: base.language_for_path("third_party/x/a.cpp", v)),
    "duplication_content._test_code": (duplication_content, lambda mp, v: _test_code(v),
                                       lambda v: base.language_for_path("src/a.cpp", v)),
    "duplication_content._declared_with_tests": (duplication_content,
                                                 lambda mp, v: _declared_with_tests("func f() {}\n", v, "a.go"),
                                                 lambda v: v),
    "content_hash.is_test_code": (content_hash, lambda mp, v: content_hash.is_test_code("src/a.cpp", v,
                                                                                         ("system:gtest/gtest.h",), 1),
                                  lambda v: v),
    "project_tests._declaring_family": (project_tests,
                                        lambda mp, v: project_tests._declaring_family("src/A.php", v),
                                        lambda v: base.language_for_path("src/A.php", v)),
    "config_fallback.fallback_note": (config_fallback, _fallback, lambda v: v),
}
# The values a site is asked with: every language and family name, and values outside the table (the sites that take
# a language from language_for_path are asked with what it gives)
SITE_VALUES = tuple(WRITTEN) + ("Python", "cobol", None, "")


def _outcome(call, monkeypatch, value):
    try:
        return "answer", call(monkeypatch, value)
    except Exception as error:  # an exception is an answer too: the same type for the same value
        return "raises", type(error)


@pytest.mark.parametrize("site", SITES)
@pytest.mark.parametrize("value", SITE_VALUES, ids=repr)
def test_each_site_asks_the_helper_and_answers_as_the_old_form(monkeypatch, site, value):
    # the recorder answers as the helper: the site asks it, about the value it asked the old form about; with the old
    # form in the helper's place (the site as main wrote it) the site's answer is the same
    module, call, argument = SITES[site]
    module = module or language_table
    asked = _patch(monkeypatch, module, _helper())
    now = _outcome(call, monkeypatch, value)
    reached = _outcome(lambda _mp, v: argument(v), monkeypatch, value)
    if reached[0] == "raises":  # the site raises before its question (language_for_path of None), on main as now
        assert not asked.asked and now == reached
    else:
        assert asked.asked and asked.asked[0] == reached[1], asked.asked
    _patch(monkeypatch, module, _old)
    assert _outcome(call, monkeypatch, value) == now


@pytest.mark.parametrize("site", SITES)
def test_each_site_s_answer_follows_the_helper(monkeypatch, site):
    # the helper answering None (no family) for every value: each site answers as for a value outside the table,
    # which for at least one of the values the site is asked with differs from its answer with the real helper
    module, call, _argument = SITES[site]
    module = module or language_table
    real = {value: _outcome(call, monkeypatch, value) for value in SITE_VALUES}
    _patch(monkeypatch, module, lambda value: None)
    nothing = {value: _outcome(call, monkeypatch, value) for value in SITE_VALUES}
    assert real != nothing
