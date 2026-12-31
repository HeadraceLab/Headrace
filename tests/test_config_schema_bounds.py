"""Every bound and every choice list of the schema is held to the row it comes from (AZL-40 (c), the review of the
schema, second look, point 4): a test per row of the table of keys. In every document that holds the key, the bounds
its schema states (minimum, maximum, the lengths, the least number of items) are those of the row's kind, written out
below from the loader's validators, and the lists its value is chosen from are the row's choices or the program's own
table of names for the kind. So a bound changed or added in the generator for one key, for some keys or for a kind,
with the committed copies written again, fails here: the generator cannot be the only place that says it."""
from functools import lru_cache

import pytest

from conformance.schema_subset import ANNOTATIONS, ASSERTIONS
from headrace.config_form import EMPTY_LIST
from headrace.config_keys import LEVELS, ROWS, children, row
from test_config_schema import _nodes, _schemas

# The keywords of the subset that state a bound, the one that states a choice list, and the others (the structure of a
# value, its type and its pattern): every assertion the generator may write is one of the three
BOUND_KEYWORDS = frozenset(("minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems"))
CHOICE_KEYWORDS = frozenset(("enum",))
STRUCTURE_KEYWORDS = frozenset(("$ref", "type", "properties", "additionalProperties", "required", "items", "pattern",
                                "anyOf", "propertyNames", "contains",
                                "patternProperties"))  # the project's own keys (config_own_keys; unknown-keys)


def _bounds():
    """kind -> the bounds of a value of the kind, where the loader's validator turns (config_enforcement.
    _is_positive_int and _is_score, config_enforcement_keys.threshold_ok, the longest custom regex, a list that may
    not be empty); a kind not named has none"""
    from headrace.checkers.patterns import MAX_CUSTOM_REGEX_CHARS
    return {"positive int": {("minimum", 1)}, "soft limit": {("minimum", 1)}, "optional limit": {("minimum", 1)},
            "score": {("minimum", 0), ("maximum", 100)}, "threshold": {("minimum", 0)},
            "range percent": {("minimum", 0), ("maximum", 50)},  # checkers.size.is_range_percent (design A)
            "regex": {("minLength", 1), ("maxLength", MAX_CUSTOM_REGEX_CHARS)},
            "test patterns": {("minItems", 1)}, "globs": {("minItems", 1)}, "globs with exclusions": {("minItems", 1)}, "pattern languages": {("minItems", 1)},
            "checks": {("minItems", 1)},
            "import roots": {("minItems", 1)},  # the roots of a part (config_python_start)
            # a program and its arguments (config_second_opinion.is_command), each a non-empty string
            "argument list": {("minItems", 1), ("maxItems", 32), ("minLength", 1)}}


def _choices(key):
    """The lists a value of the row is chosen from: the row's choices, or the program's table of names for its kind"""
    from headrace.checkers.naming import STYLE_CHECKS
    from headrace.checkers.patterns import PATTERN_LANGUAGES
    from headrace.checkers.size import SIZE_KINDS
    from headrace.config_keys import RENAMED
    from headrace.core_findings import EXEMPTIBLE
    from headrace.languages import LANGUAGE_NAMES
    tables = {"level": (LEVELS,), "level or kinds": (LEVELS, SIZE_KINDS), "style": (STYLE_CHECKS,),
              "language names": (LANGUAGE_NAMES,), "pattern languages": (PATTERN_LANGUAGES,), "checks": ((*EXEMPTIBLE, *RENAMED),),
              "check type": (key.choices,)}
    return {tuple(names) for names in tables.get(key.kind, ())}


def _stated(node, below):
    """(the bounds, the choice lists) a key's schema states, in every form of its value; the keys below it (below:
    their names) have rows of their own"""
    bounds, choices = set(), set()
    if node == EMPTY_LIST:  # the empty append form, taken whatever the row's bounds (config_form.form_schema)
        return bounds, choices
    if isinstance(node, list):
        for item in node:
            found = _stated(item, below)
            bounds |= found[0]
            choices |= found[1]
    if not isinstance(node, dict):
        return bounds, choices
    for keyword, value in node.items():
        if keyword in BOUND_KEYWORDS:
            bounds.add((keyword, value))
        elif keyword in CHOICE_KEYWORDS:
            choices.add(tuple(value))
        elif keyword not in ANNOTATIONS:
            inner = [sub for name, sub in value.items() if name not in below] if keyword == "properties" else value
            found = _stated(inner, below)
            bounds |= found[0]
            choices |= found[1]
    return bounds, choices


@lru_cache(maxsize=None)
def _documents():
    return _schemas()


def _places(path):
    """(document, node) of every place a document's schema names the key"""
    return [(name, node) for name, schema in _documents().items() for found, node in _nodes(schema) if found == path]


# The key of the kind family rules holds each family's rules: every key of them is held in the family's own schema,
# and tests/test_config_schema_languages.py holds the section to those schemas
HELD_BY_THE_FAMILY_SCHEMAS = "family rules"


@pytest.mark.parametrize("path", [key.path for key in ROWS if key.kind != HELD_BY_THE_FAMILY_SCHEMAS])
def test_the_bounds_and_the_choice_lists_of_a_key_are_those_of_its_row(path):
    key = row(path)
    below = {*children(path), *children(f"{path}[]")}
    places = _places(path)
    assert places, path
    for name, node in places:
        family = name.split()[1] if name.startswith("family ") else None
        # a key without effect for the family takes any value in its file (rules check only warns)
        expected = (set(), set()) if family is not None and family not in key.families else (
            _bounds().get(key.kind, set()), _choices(key))
        assert _stated(node, below) == expected, (name, path)


def test_every_assertion_of_the_subset_is_a_bound_a_choice_list_or_structure():
    """A keyword the generator starts to write is put into one of the three, so that a new bound is held too"""
    assert BOUND_KEYWORDS | CHOICE_KEYWORDS | STRUCTURE_KEYWORDS == ASSERTIONS
    assert not (BOUND_KEYWORDS & STRUCTURE_KEYWORDS) and not (CHOICE_KEYWORDS & STRUCTURE_KEYWORDS)


def test_every_kind_with_bounds_has_a_row():
    """No bound is written out for a kind the table has dropped"""
    assert set(_bounds()) <= {key.kind for key in ROWS}
