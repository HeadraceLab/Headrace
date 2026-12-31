"""The rows of the result table (headrace.core_result_fields, stage S1 of the structure plan): each field has a known
scope, each own key and each placed field names entry points of the table, and the keys of a violation are the
attributes of checkers.base.Violation in their order."""
import dataclasses

from headrace.checkers.base import Violation
from headrace.core_result_fields import (BOTH, BY_NAME, BY_PATH, DIRECTORY, ENTRY_POINTS, FIELDS, FILE, OWN_KEYS,
                                       PLACED, VIOLATION_KEYS)


def test_every_field_has_a_known_scope_and_one_row():
    assert {field.scope for field in FIELDS} <= {FILE, DIRECTORY, BOTH}
    assert len(BY_PATH) == len(FIELDS)


def test_every_own_key_and_placed_field_names_entry_points_of_the_table():
    names = {entry.name for entry in ENTRY_POINTS}
    assert all(set(own.entries) <= names for own in OWN_KEYS.values())
    assert all((scope, entry) in BY_NAME and path in BY_PATH for (scope, entry, path) in PLACED)


def test_the_keys_of_a_violation_are_the_dataclass_s_in_its_order():
    # then the keys of its rule, attributes set like the baseline marks (the designer's answer 2)
    # and the origin of a finding of a second opinion (answer 40)
    # and within_range, on a size finding within the range above its limit (design A)
    assert VIOLATION_KEYS == tuple(field.name for field in dataclasses.fields(Violation)) + ("rule_id", "rule_source",
                                                                                             "source", "within_range")
