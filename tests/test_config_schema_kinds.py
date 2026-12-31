"""The one table from a kind of value of the table of keys to its JSON Schema (headrace.config_schema_kinds; brief
schema of 2026-11-24, item 1): one entry per kind, and the bounds of the numeric kinds where the loader's validators
turn."""
from headrace.config_keys import KINDS, ROWS, row


def test_the_table_from_kind_to_schema_has_one_entry_per_kind_of_the_key_table():
    from headrace.config_schema_kinds import KIND_SCHEMAS, NULL_NOT_WRITTEN
    assert set(KIND_SCHEMAS) == set(KINDS)
    assert NULL_NOT_WRITTEN <= set(KINDS)


def test_the_bounds_of_the_numeric_kinds_are_the_validators():
    """positive int, score and threshold: the schema's minimum and maximum are where the loader's validator turns"""
    from headrace.config_enforcement import _is_positive_int, _is_score
    from headrace.config_enforcement_keys import threshold_ok
    from headrace.config_schema_kinds import KIND_SCHEMAS
    for kind, valid in (("positive int", _is_positive_int), ("score", _is_score), ("threshold", threshold_ok)):
        schema = KIND_SCHEMAS[kind](row(next(key.path for key in ROWS if key.kind == kind)), None)
        low = schema["minimum"]
        assert valid(low) and not valid(low - 1), kind
        if "maximum" in schema:
            assert valid(schema["maximum"]) and not valid(schema["maximum"] + 1), kind
