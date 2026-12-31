"""The shape of the append form (headrace.config_form): one mapping key, append, whose value is the key's plain value
and never a mapping; the JSON schema of the same shape (the review's H1 of the stream append; the run over every list
of the key table and generated shapes is tests/test_append_form_shapes.py)."""
from conformance.schema_subset import errors
from headrace.config_form import FORM_WRITTEN, append_form, appended, form_schema


def test_the_form_holds_the_plain_value_and_nothing_else():
    assert appended({"append": ["a"]}) == ["a"]
    assert appended({"append": "a"}) == "a"  # judged later by the key's own rule for its plain value
    assert appended({"append": {"append": ["a"]}}) is None
    assert appended({"append": ["a"], "other": 1}) is None
    assert appended(["a"]) is None and appended(None) is None


def test_the_writer_and_the_schema_give_the_same_shape():
    schema = form_schema({"type": "array", "items": {"type": "string"}})
    assert append_form(("a", "b")) == {"append": ["a", "b"]}
    assert errors(schema, append_form(["a"])) == []
    assert errors(schema, {"append": {"append": ["a"]}}) != []
    assert FORM_WRITTEN == "{append: [...]}"
