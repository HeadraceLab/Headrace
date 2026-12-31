"""A counted noun as Headrace writes it for a person (guard 8 of the systemic guards plan, class K: number agreement): the
one helper of headrace.visible. count_noun(n, noun) is the count and the noun in the form the count asks for ("1 file",
"2 files"), with the verb that agrees when one is given ("1 file passes", "2 files pass"); noun_for and verb_for give
the one word alone, for a sentence that puts other words between the count and its noun or verb. The table holds 0,
1, 2, a large count and every irregular form the program uses today.

A wrong form is never written in silence (the lead's ruling on the review's L1, 2026-12-02): the rule decides only the
nouns and verbs it decides rightly, and for every other one the caller gives the plural (plural=, verb_plural=), or the
helper raises ValueError at any count, a programming error the first test run shows."""
import pytest

from headrace import utils, visible
from headrace.visible import count_noun as counted, noun_for, verb_for

LARGE = 1234567


@pytest.mark.parametrize("count, noun, expected", [
    (0, "file", "0 files"), (1, "file", "1 file"), (2, "file", "2 files"), (LARGE, "file", f"{LARGE} files"),
    (1, "finding", "1 finding"), (2, "finding", "2 findings"), (2, "Language", "2 Languages"),
    # a consonant and y: ies
    (0, "entry", "0 entries"), (1, "entry", "1 entry"), (2, "entry", "2 entries"), (LARGE, "entry", f"{LARGE} entries"),
    (1, "directory", "1 directory"), (2, "directory", "2 directories"),
    # a vowel and y keeps the y
    (2, "key", "2 keys"),
    # a hissing end: es
    (2, "match", "2 matches"), (2, "class", "2 classes"), (2, "box", "2 boxes"), (2, "wish", "2 wishes"),
    # the severity info has no plural ("2 info"), as the summary line writes it
    (0, "info", "0 info"), (1, "info", "1 info"), (2, "info", "2 info"), (LARGE, "info", f"{LARGE} info"),
    (2, "error", "2 errors"), (2, "warning", "2 warnings"),
])
def test_a_counted_noun(count, noun, expected):
    assert counted(count, noun) == expected


@pytest.mark.parametrize("count, noun, verb, expected", [
    (0, "file", "passes", "0 files pass"), (1, "file", "passes", "1 file passes"),
    (2, "file", "passes", "2 files pass"),
    (LARGE, "file", "passes", f"{LARGE} files pass"),
    (1, "file", "does not", "1 file does not"), (2, "file", "does not", "2 files do not"),
    (0, "file", "is", "0 files are"), (1, "file", "is", "1 file is"), (2, "file", "is", "2 files are"),
    (1, "entry", "was", "1 entry was"), (2, "entry", "was", "2 entries were"),
    (1, "file", "has", "1 file has"), (2, "file", "has", "2 files have"),
    (1, "file", "matches", "1 file matches"), (2, "file", "matches", "2 files match"),
    (1, "finding", "lies", "1 finding lies"), (2, "finding", "lies", "2 findings lie"),
    (1, "pair", "imports", "1 pair imports"), (2, "pair", "imports", "2 pairs import"),
    (1, "file", "exists", "1 file exists"), (2, "file", "exists", "2 files exist"),
    (1, "entry", "takes", "1 entry takes"), (2, "entry", "takes", "2 entries take"),
])
def test_a_counted_noun_with_its_verb(count, noun, verb, expected):
    assert counted(count, noun, verb) == expected


@pytest.mark.parametrize("count, verb, expected", [
    (0, "is", "are"), (1, "is", "is"), (2, "is", "are"), (LARGE, "is", "are"),
    (1, "was", "was"), (2, "was", "were"), (1, "has", "has"), (2, "has", "have"), (1, "does", "does"),
    (2, "does", "do"),
    (2, "passes", "pass"), (2, "matches", "match"), (2, "belongs", "belong"), (2, "defines", "define"),
    (2, "gets", "get"), (2, "works", "work"), (2, "lies", "lie"), (2, "does not follow", "do not follow"),
    (1, "still works", "still works"), (2, "still works", "still work"),
    # an adverb of the closed list before the verb stays as it is (the review's L1: "always passes" was "alway passes")
    (2, "always passes", "always pass"), (2, "also has", "also have"), (2, "never matches", "never match"),
    (2, "only defines", "only define"), (2, "is not", "are not"),
])
def test_a_verb_agrees_with_its_count(count, verb, expected):
    assert verb_for(count, verb) == expected


@pytest.mark.parametrize("count, word, plural, expected", [
    (0, "file", None, "files"), (1, "file", None, "file"), (2, "file", None, "files"),
    (LARGE, "entry", None, "entries"),
    (1, "it", "them", "it"), (2, "it", "them", "them"), (0, "it", "they", "they"), (1, "its", "their", "its"),
    (2, "its", "their", "their"), (2, "this entry", "these entries", "these entries"),
])
def test_a_word_alone_by_its_count(count, word, plural, expected):
    assert (noun_for(count, word, plural) if plural else noun_for(count, word)) == expected


def test_an_explicit_plural_wins_over_the_rule():
    assert counted(2, "person", plural="people") == "2 people"
    assert counted(1, "person", plural="people") == "1 person"


# The shapes the rule refuses (the review's L1 found the wrong words in brackets): a noun already plural or ending in a
# single s ("files" [fileses], "analysis" [analysises], "status"), a noun of several words ("line of code" [line of
# codes], "known finding"), a noun with a parenthesis or any other sign ("file(s)" [file(s)s], "sub-project"), an
# irregular noun ("child" [childs], "person", "man") and the endings f, fe and o ("leaf", "knife", "hero")
REFUSED_NOUNS = ["files", "analysis", "status", "line of code", "known finding", "file(s)", "sub-project", "child",
                 "person", "man", "leaf", "knife", "hero", ""]


@pytest.mark.parametrize("count", [0, 1, 2])
@pytest.mark.parametrize("noun", REFUSED_NOUNS)
def test_a_noun_the_rule_does_not_decide_raises_without_its_plural(noun, count):
    with pytest.raises(ValueError, match="plural="):
        counted(count, noun)
    with pytest.raises(ValueError, match="plural="):
        noun_for(count, noun)


@pytest.mark.parametrize("noun", REFUSED_NOUNS)
def test_a_noun_the_rule_does_not_decide_takes_its_given_plural(noun):
    assert counted(1, noun, plural="PLURAL") == f"1 {noun}"
    assert counted(2, noun, plural="PLURAL") == "2 PLURAL"
    assert noun_for(2, noun, "PLURAL") == "PLURAL"


# A verb outside the closed list ("uses" [us], "causes" [caus], "closes" [clos], "goes" [goe]), and a word before the
# verb that is not an adverb of the list ("this is" [thi is], "it is")
REFUSED_VERBS = ["uses", "causes", "closes", "goes", "fixes", "carries", "runs", "this is", "it is", "always", ""]


@pytest.mark.parametrize("count", [0, 1, 2])
@pytest.mark.parametrize("verb", REFUSED_VERBS)
def test_a_verb_outside_the_closed_list_raises_without_its_plural(verb, count):
    with pytest.raises(ValueError, match="plural="):
        verb_for(count, verb)


def test_an_explicit_verb_pair_wins_over_the_rule():
    assert verb_for(1, "goes", "go") == "goes"
    assert verb_for(2, "goes", "go") == "go"
    assert counted(2, "file", "goes", verb_plural="go") == "2 files go"
    assert counted(1, "file", "goes", verb_plural="go") == "1 file goes"
    with pytest.raises(ValueError, match="plural="):
        counted(2, "file", "goes")


def test_the_docstring_names_the_closed_list_of_verbs():
    # the docstring says exactly which verbs and adverbs the rule takes: every one of the lists, by name
    for word in [*visible.VERB_PLURALS, *visible.VERB_PLURALS.values(), *visible.ADVERBS]:
        assert f'"{word}"' in verb_for.__doc__, word


@pytest.mark.parametrize("count", [0, 1, 2, 7, LARGE])
@pytest.mark.parametrize("noun", ["file", "line", "violation", "level", "method", "node", "problem", "item"])
def test_count_noun_of_utils_is_the_one_helper(count, noun):
    # utils.count_noun (about 100 callers) is the helper itself, not a second rule; the old rule gave these words too
    # (a noun of several words is given with its plural: tests/test_counted_nouns_callers.py holds each caller's words)
    assert counted(count, noun) == (f"{count} {noun}" if count == 1 else f"{count} {noun}s")
    assert utils.count_noun is counted
