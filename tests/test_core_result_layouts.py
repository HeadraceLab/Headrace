"""The layouts of the result table (headrace.core_result_layouts, stage S1 of the structure plan) agree with its rows:
every slot is a field of the result or a key of the entry point's own answer, every way a value is computed in is
stated, and every top-level field of an entry point's scope is in one of its layouts or is stated as left out, given
with another value, or placed elsewhere (headrace.core_result_facts, core_result_fields.PLACED). A new field that reaches
no layout and is stated nowhere fails here."""
import pytest

from headrace.core_result_facts import DEPRECATED_CELLS, DIFFERS, LEAVES_OUT
from headrace.core_result_fields import (BY_NAME, BY_PATH, OWN_KEYS, PARTIAL, PLACED, VERDICT, entry_points,
                                       fields)
from headrace.core_result_layouts import ANSWERS, FROM_RESULT, LAYOUTS, VARIANTS, expanded

# The ways of computing a slot that are not a variant of one value but where the value comes from (computed apart,
# given by the entry point, an attribute that may be missing, an entry's item, a part of the answer)
_SOURCES = ("computed", "own", "if_given", "item", "get", "none", "pre", "notes", "entry", "check",
            "report", "enforcement")


def _keys(layout: str):
    """The keys of a layout's slots, FROM_RESULT replaced by the slots of the result it stands for and a splice of
    another layout's slots expanded (core_result_layouts.spliced)"""
    from headrace.core_result_layouts import spliced
    return [name.partition("@")[0] for name in spliced(layout)]


@pytest.mark.parametrize("layout", sorted(LAYOUTS))
def test_every_slot_is_a_field_or_an_own_key(layout):
    own = {path.rsplit(".", 1)[-1] for path in OWN_KEYS}
    unknown = [key for key in _keys(layout) if key not in BY_PATH and key not in own and key != "rest"]
    assert FROM_RESULT not in _keys(layout)
    assert unknown == []


def test_every_variant_a_layout_uses_is_stated_and_every_stated_one_is_used():
    used = {name for layout in LAYOUTS for name in expanded(layout) if "@" in name and not name.startswith("...")}
    stated = {f"{key}@{how}" for key, ways in VARIANTS.items() for how in ways if how}
    unstated = sorted(name for name in used - stated if name.partition("@")[2] not in _SOURCES)
    assert unstated == []
    assert sorted(stated - used) == []


def test_every_structured_entry_point_but_the_api_s_objects_has_its_layouts():
    """The API entry points that return a CheckResult (or a list of violations) give the object itself"""
    for scope in ("file", "directory"):
        named = {entry for entry in entry_points(scope, True)
                 if not (entry.startswith("api.") and (scope, entry) not in ANSWERS)}
        assert named == {entry for (where, entry) in ANSWERS if where == scope}


@pytest.mark.parametrize("scope,entry", sorted(key for key in ANSWERS if BY_NAME[key].kind == VERDICT))
def test_every_top_level_field_is_in_a_layout_or_stated(scope, entry):
    given = {key for layout in ANSWERS[(scope, entry)] for key in _keys(layout)}
    stated = (set(LEAVES_OUT.get((scope, entry), {})) | set(DIFFERS.get((scope, entry), {}))
              | set(DEPRECATED_CELLS.get((scope, entry), {})))
    placed = {path for (where, name, path) in PLACED if (where, name) == (scope, entry)}
    top = [field.path for field in fields(scope) if "." not in field.path and "[]" not in field.path]
    assert sorted(path for path in top if path not in given | stated | placed) == []


@pytest.mark.parametrize("scope,entry", sorted(key for key in ANSWERS if BY_NAME[key].kind == PARTIAL))
def test_a_partial_entry_point_s_layout_holds_the_fields_it_returns(scope, entry):
    from headrace.core_result_fields import PARTIAL_RETURNS
    given = {key for layout in ANSWERS[(scope, entry)] for key in _keys(layout)}
    assert {path for path in PARTIAL_RETURNS[entry] if "." not in path} <= given



def test_today_s_builders_hand_over_no_value_their_layout_does_not_name(tmp_path, monkeypatch):
    """Every layout is used by today's builders over the projects of the conformance suite (and the MCP tool
    safe_write called with an argument that is not a string), with the guard of core_result_json on: a value no slot names
    would raise UnnamedKey. A part of an answer (report's summary and files, check's files) is checked with its whole"""
    import headrace.core_result_json as serialiser
    from conformance.result_projects import VARIANTS, build, run_variant
    checked, real = set(), serialiser._check_named

    def record(layout, own, computed):
        real(layout, own, computed)
        checked.add(layout)
    monkeypatch.setattr(serialiser, "_check_named", record)
    for variant in VARIANTS:
        run_variant(tmp_path / variant, variant)
    from headrace import Headrace
    from headrace.tools.enforcement_tools import SafeWriteTool  # the server's schema refuses it before the tool
    assert SafeWriteTool().execute_tool(Headrace(str(build(tmp_path / "invalid", "plain"))),
                                        {"file_path": 1, "content": "x"})["action"] == "rejected"
    parts = set(serialiser._PARTS.values())
    assert sorted(set(LAYOUTS) - parts - checked) == []
