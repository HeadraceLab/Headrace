"""K6 line A, row C01-5 (design-k6-bounded-notes-20261222.v2, section 2.3; test 2): the MCP argument error for an array
argument whose items have a problem names at most five of them, through visible.named_then_counted, and counts the
others ("and 995 more items with a problem"); every item is still checked (every one is counted). Its length does not
grow with the array. An array of five or fewer wrong items, and an unknown argument of 200 characters, give today's
error byte for byte."""
import pytest

from headrace.tools import base as tools_base
from headrace.tools.base import validate_arguments

_SCHEMA = {"type": "object", "additionalProperties": False,
           "properties": {"relations": {"type": "array", "items": {"type": "string"}}}}


def _wrong(count):
    return validate_arguments(_SCHEMA, {"relations": list(range(count))})


def test_an_array_of_a_thousand_wrong_items_names_five_and_counts_the_rest():
    error = _wrong(1000)
    named = [f"argument relations[{index}] should be a string, got an integer" for index in range(5)]
    assert error == "; ".join(named) + "; and 995 more items with a problem"
    assert "relations[5]" not in error


def test_the_length_of_the_error_does_not_grow_with_the_array():
    assert len(_wrong(20_000)) - len(_wrong(1000)) == len("19995") - len("995")


def test_one_more_wrong_item_than_five_is_counted_in_the_singular():
    assert _wrong(6).endswith("; and 1 more item with a problem")


@pytest.mark.parametrize("count", [1, 3, 5])
def test_five_or_fewer_wrong_items_give_today_s_error_byte_for_byte(count):
    assert _wrong(count) == "; ".join(f"argument relations[{index}] should be a string, got an integer"
                                      for index in range(count))


def test_an_item_with_two_problems_is_one_item_of_the_count():
    schema = {"type": "object", "properties": {"rows": {"type": "array", "items": {
        "type": "object", "required": ["a", "b"], "properties": {"a": {"type": "string"}, "b": {"type": "string"}}}}}}
    error = validate_arguments(schema, {"rows": [{} for _ in range(7)]})
    first = "missing required argument: rows[0].a; missing required argument: rows[0].b"
    assert error.startswith(first)
    assert error.endswith("missing required argument: rows[4].b; and 2 more items with a problem")


def test_the_right_items_among_wrong_ones_are_not_counted():
    error = validate_arguments(_SCHEMA, {"relations": ["imports", 1, "uses", 2]})
    assert error == ("argument relations[1] should be a string, got an integer; "
                     "argument relations[3] should be a string, got an integer")


def test_an_unknown_argument_of_two_hundred_characters_is_shown_as_today():
    key = "k" * 200
    error = validate_arguments(_SCHEMA, {key: 1})
    assert error == "unknown argument: " + "k" * 77 + "..."


def test_six_unknown_arguments_name_five_and_count_one_as_today():
    error = validate_arguments(_SCHEMA, {f"z{index}": 1 for index in range(6)})
    assert error == "; ".join(f"unknown argument: z{index}" for index in range(5)) + "; and 1 more unknown argument"
    assert tools_base._UNKNOWN_NAMED == 5
