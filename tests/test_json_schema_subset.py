"""The small JSON Schema validator of the program (headrace.json_schema_subset; ruling F7 of brief r0-graph, moved out
of the test suite by the designer's answer 40): exactly the keywords the published schema of graph.json and the schema
of a second opinion's answer may use, each with one accepted and one refused case. A keyword outside that list makes
the schema itself invalid, and so does a malformed value of an annotation keyword, which is what refuses a schema for
the keywords that do not constrain an instance ($schema, $id, title, description, $defs)."""
import pytest

from headrace.json_schema_subset import DRAFT, KEYWORDS, SchemaError, errors

OBJECT = {"type": "object"}


def test_the_keywords_are_those_of_the_ruling():
    assert KEYWORDS == {"$schema", "$id", "title", "description", "type", "properties", "required",
                        "additionalProperties", "items", "enum", "const", "minimum", "$defs", "$ref",
                        "maxItems", "minLength", "maxLength",  # the three of a second opinion's answer
                        "pattern"}  # the generator string of graph.json (the designer's answer P5)


# keyword -> (schema, an instance it accepts, an instance it refuses)
CASES = {
    "type": ({"type": "integer"}, 3, 3.5),
    "properties": ({"properties": {"a": {"type": "string"}}}, {"a": "x"}, {"a": 1}),
    "required": ({"required": ["a"]}, {"a": None}, {"b": 1}),
    "additionalProperties": ({"properties": {"a": {}}, "additionalProperties": False}, {"a": 1}, {"a": 1, "b": 2}),
    "items": ({"items": {"type": "string"}}, ["x", "y"], ["x", 2]),
    "enum": ({"enum": ["edge", "with_reverse"]}, "edge", "pair"),
    "const": ({"const": 1}, 1.0, True),
    "minimum": ({"minimum": 1}, 1, 0),
    "$ref": ({"$defs": {"n": {"type": "null"}}, "$ref": "#/$defs/n"}, None, 0),
    "maxItems": ({"maxItems": 2}, [1, 2], [1, 2, 3]),
    "minLength": ({"minLength": 1}, "x", ""),
    "maxLength": ({"maxLength": 3}, "äöü", "äöüx"),  # characters, not bytes
    "pattern": ({"pattern": "^[a-z]+$"}, "headrace", "Headrace"),
}


@pytest.mark.parametrize("keyword", sorted(CASES))
def test_each_constraining_keyword_accepts_and_refuses(keyword):
    schema, accepted, refused = CASES[keyword]
    assert errors(accepted, schema) == []
    assert errors(refused, schema) != []


# keyword -> (a schema with a well-formed value, the same with a malformed one)
ANNOTATIONS = {
    "$schema": ({"$schema": DRAFT}, {"$schema": "http://json-schema.org/draft-07/schema#"}),
    "$id": ({"$id": "graph-v1.schema.json"}, {"$id": "https://example.org/graph.schema.json"}),
    "title": ({"title": "graph.json"}, {"title": 1}),
    "description": ({"description": "text"}, {"description": ["text"]}),
    "$defs": ({"$defs": {"n": OBJECT}}, {"$defs": {"n": {"oneOf": [OBJECT]}}}),
}


@pytest.mark.parametrize("keyword", sorted(ANNOTATIONS))
def test_each_annotation_keyword_accepts_a_well_formed_value_and_refuses_another(keyword):
    good, bad = ANNOTATIONS[keyword]
    assert errors({}, good) == []
    with pytest.raises(SchemaError):
        errors({}, bad)


@pytest.mark.parametrize("schema", [{"pattern": 1}, {"pattern": "("}, {"oneOf": [OBJECT]}, {"properties": {"a": {"format": "uri"}}},
                                    {"items": {"minItems": 3}}, {"$ref": "other.json#/x"}, {"$ref": "#/$defs/none"},
                                    {"type": "decimal"}, {"required": "a"}])
def test_any_other_keyword_or_a_malformed_one_makes_the_schema_invalid(schema):
    with pytest.raises(SchemaError):
        errors({"a": "b"}, schema)


def test_the_types_follow_json():
    assert [errors(value, {"type": "number"}) == [] for value in (1, 1.5, True, "1")] == [True, True, False, False]
    assert [errors(value, {"type": "integer"}) == [] for value in (1, 1.0, False, 2.5)] == [True, True, False, False]
    assert [errors(value, {"type": "boolean"}) == [] for value in (True, 0)] == [True, False]
    assert errors([1], {"type": ["array", "null"]}) == [] and errors(None, {"type": ["array", "null"]}) == []
    assert errors({}, {"type": "array"}) != [] and errors([], {"type": "object"}) != []


def test_equality_follows_json():
    assert errors(1, {"enum": [1.0]}) == [] and errors(True, {"enum": [1]}) != []
    assert errors({"a": [1]}, {"const": {"a": [1.0]}}) == [] and errors({"a": [True]}, {"const": {"a": [1]}}) != []


def test_unknown_properties_are_allowed_unless_additional_properties_says_otherwise():
    assert errors({"later": 1}, {"properties": {"a": {}}}) == []
    assert errors({"a": 1, "later": "x"}, {"properties": {"a": {}}, "additionalProperties": {"type": "string"}}) == []
    assert errors({"later": 1}, {"properties": {"a": {}}, "additionalProperties": {"type": "string"}}) != []


def test_an_error_names_the_place_in_the_instance():
    schema = {"properties": {"links": {"items": {"required": ["source"]}}}}
    assert errors({"links": [{"source": "a"}, {}]}, schema) == ["/links/1: required property source is missing"]


@pytest.mark.parametrize("keyword", ["maxItems", "minLength", "maxLength"])
@pytest.mark.parametrize("value", [-1, 1.5, "3", True, None])
def test_a_count_that_is_no_integer_from_zero_makes_the_schema_invalid(keyword, value):
    with pytest.raises(SchemaError):
        errors([], {keyword: value})


def test_the_bounds_of_a_string_and_of_a_list_name_their_place():
    schema = {"properties": {"findings": {"maxItems": 1, "items": {"properties": {
        "message": {"type": "string", "minLength": 1, "maxLength": 5}}}}}}
    assert errors({"findings": [{"message": ""}, {"message": "longer"}]}, schema) == [
        "/findings: more than 1 items", "/findings/0/message: shorter than 1 characters",
        "/findings/1/message: longer than 5 characters"]
    assert errors({"findings": [3]}, {"properties": {"findings": {"maxItems": 1}}}) == []  # the bound itself


def test_a_pattern_searches_and_reads_a_final_dollar_as_the_end_of_the_string():
    """ECMA-262, the language of a schema's patterns: unanchored, and $ is the end of the string (Python's $ also
    matches before a final line break, which would let a line break through ^[^...]*$). Mutant: re.search as it is"""
    assert errors("a headrace b", {"pattern": "headrace"}) == []
    assert errors("abc\n", {"pattern": "^[^\\u0000-\\u001f]*$"}) == ["/: does not match ^[^\\u0000-\\u001f]*$"]
    assert errors("abc", {"pattern": "^[^\\u0000-\\u001f]*$"}) == []
    assert errors("a$", {"pattern": "\\$$"}) == []  # an escaped $ stays a dollar sign
    assert errors(3, {"pattern": "^x$"}) == []  # a pattern constrains strings only
