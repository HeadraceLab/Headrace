"""The kinds of the result table (headrace.core_result_kinds; step 1 of the design of the tools' result schemas, rule R8):
every field row's type is a kind of the one table, every kind is a JSON Schema fragment the program's own validator
accepts, a mapping keyed by data says what its values are, and a field typed by scope names one kind per scope."""
import pytest

from headrace.core_result_fields import BY_PATH, DIRECTORY, FIELDS, FILE
from headrace.core_result_kinds import KINDS, MAPS, fragment, is_scoped
from headrace.json_schema_subset import errors


def test_every_row_s_type_is_a_kind_of_the_table():
    """Mutant: a row typed by a word outside KINDS"""
    assert sorted({field.type for field in FIELDS} - set(KINDS)) == []


@pytest.mark.parametrize("kind", sorted(KINDS))
@pytest.mark.parametrize("scope", [FILE, DIRECTORY])
def test_every_kind_is_a_fragment_the_validator_accepts(kind, scope):
    errors(None, fragment(kind, scope))  # raises SchemaError for a keyword outside the subset


def test_a_scoped_kind_names_a_kind_of_the_table_per_scope():
    scoped = [kind for kind in KINDS if is_scoped(kind)]
    assert scoped and all(set(KINDS[kind]) == {FILE, DIRECTORY} for kind in scoped)
    assert all(KINDS[kind][scope] in KINDS and not is_scoped(KINDS[kind][scope]) for kind in scoped
               for scope in (FILE, DIRECTORY))


def test_a_row_is_keyed_by_data_exactly_when_its_kind_is_a_mapping():
    """The kinds say what a value of a mapping keyed by data is (lack 2); a row whose keys are fixed has rows below it
    instead (unmeasured_functions)"""
    def mapping(field, scope):
        return KINDS[field.type][scope] if is_scoped(field.type) else field.type
    for field in FIELDS:
        scopes = (FILE, DIRECTORY) if field.scope == "both" else (field.scope,)
        assert field.keyed_by_data == any(mapping(field, scope) in MAPS for scope in scopes), field.path


def test_unmeasured_functions_has_its_three_rows():
    assert not BY_PATH["unmeasured_functions"].keyed_by_data
    assert [path for path in BY_PATH if path.startswith("unmeasured_functions.")] == [
        "unmeasured_functions.total", "unmeasured_functions.files", "unmeasured_functions.by_language"]
    assert BY_PATH["unmeasured_functions.by_language"].keyed_by_data


@pytest.mark.parametrize("path, file_value, directory_value", [
    ("second_opinion.decides", True, 2),
    ("baseline.moved_from", "src/origin.py", {"src/case.py": "src/origin.py"}),
])
def test_a_field_typed_by_scope_takes_each_scope_s_value_only(path, file_value, directory_value):
    kind = BY_PATH[path].type
    assert is_scoped(kind)
    assert errors(file_value, fragment(kind, FILE)) == [] and errors(directory_value, fragment(kind, DIRECTORY)) == []
    assert errors(directory_value, fragment(kind, FILE)) and errors(file_value, fragment(kind, DIRECTORY))


@pytest.mark.parametrize("kind, good, bad", [
    ("int or None", None, "1"), ("int or str", "src/a.py", None), ("list of str", ["a"], [1]),
    ("map of int", {"python": 3}, {"python": "3"}), ("map of str", {"a": "b"}, {"a": 1}),
    ("map of limits", {"python": {"max_file_lines": 40, "warn_file_lines": None}}, {"python": 40}),
    ("bool", False, 0), ("int", 1, True), ("float", 1.5, "1.5"),
])
def test_a_kind_s_fragment_takes_its_values(kind, good, bad):
    assert errors(good, fragment(kind, FILE)) == []
    assert errors(bad, fragment(kind, FILE)) != []


# ---------- Step 2: the own keys with their kinds, and the slots that may be without a value ----------

def test_every_own_key_has_a_kind_of_the_table_and_names_entry_points_of_the_table():
    """Lack 3. Mutant: an own key typed by a word outside KINDS"""
    from headrace.core_result_fields import ENTRY_POINTS, OWN_KEYS
    names = {entry.name for entry in ENTRY_POINTS}
    assert sorted(key for key, own in OWN_KEYS.items() if own.kind not in KINDS) == []
    assert all(set(own.entries) <= names for own in OWN_KEYS.values())


def test_an_own_key_that_holds_rows_or_a_layout_names_them():
    """known_violations holds the rows of violations[], check the layout of a write's check"""
    from headrace.core_result_fields import OWN_KEYS
    from headrace.core_result_layouts import LAYOUTS, PARTS
    assert OWN_KEYS["known_violations"].holds == "violations" and BY_PATH["violations"].type == "list"
    assert OWN_KEYS["check"].holds == "api.safe_write:check" == PARTS["check@enforcement"]
    assert all(own.holds is None or own.holds in BY_PATH or own.holds in LAYOUTS for own in OWN_KEYS.values())


def test_every_slot_that_may_be_without_a_value_is_a_slot_whose_row_would_require_it():
    """MAY_BE_ABSENT (lack 4) names slots of the layouts, each with its reason; a slot whose row is conditional is
    optional by its row and is not named again. Mutant: a slot named that no layout has"""
    from headrace.core_result_fields import ALWAYS, OWN_KEYS
    from headrace.core_result_layouts import LAYOUTS, MAY_BE_ABSENT, expanded
    slots = {name for layout in LAYOUTS for name in expanded(layout)}
    assert sorted(set(MAY_BE_ABSENT) - slots) == []
    assert all(isinstance(reason, str) and reason for reason in MAY_BE_ABSENT.values())
    for slot in MAY_BE_ABSENT:
        key, _, how = slot.partition("@")
        if key in BY_PATH and how != "own":
            assert BY_PATH[key].when == ALWAYS and not BY_PATH[key].on_some, slot
        else:
            assert key in OWN_KEYS, slot


@pytest.mark.parametrize("slot", ["known_violations", "pre_check", "summary@if_given", "risk_level@if_given",
                                  "skipped_checks@bounded_if_given", "violations@written"])
def test_a_slot_given_only_sometimes_is_named(slot):
    from headrace.core_result_layouts import MAY_BE_ABSENT
    assert slot in MAY_BE_ABSENT
