"""swift_pbxproj: the literal reader of a project.pbxproj. _objects reads the entries of the innermost open dictionary
and hands each bracket to _Brackets, which gives an opener its role and turns a closed object into a record
(self-compliance design B-swift, section 5). The cases read small texts through _objects and drive _Brackets by
hand."""
from headrace import swift_pbxproj as pbx
from headrace.swift_pbxproj import _objects

_TARGET = "isa = PBXNativeTarget; name = App;"


def _project(objects: str, tail: str = "rootObject = R;") -> str:
    return "// !$*UTF8*$!\n{ archiveVersion = 1; objects = { " + objects + " }; " + tail + " }"


def test_an_object_of_a_kept_kind_is_read_with_its_scalars_and_lists():
    text = _project("T = { " + _TARGET + " buildPhases = ( P1, P2 ); }; X = { isa = PBXLegacyTarget; };")
    assert _objects(text) == ({"T": {"isa": "PBXNativeTarget", "name": "App", "buildPhases": ["P1", "P2"]}}, "R")


def test_an_entry_out_of_place_takes_up_after_the_next_semicolon():
    text = _project("T = { isa = PBXNativeTarget; name name = Lost; path = kept; };")
    assert _objects(text) == ({"T": {"isa": "PBXNativeTarget", "path": "kept"}}, "R")


def test_a_stray_closer_is_ignored():
    text = _project(") T = { " + _TARGET + " ) }; ")
    assert _objects(text) == ({"T": {"isa": "PBXNativeTarget", "name": "App"}}, "R")


def test_a_second_root_dictionary_is_passed_over():
    text = _project("T = { " + _TARGET + " };") + " { objects = { U = { " + _TARGET + " }; }; rootObject = S; }"
    assert _objects(text) == ({"T": {"isa": "PBXNativeTarget", "name": "App"}}, "R")


def test_a_list_under_a_key_that_is_not_read_is_passed_over():
    text = _project("T = { " + _TARGET + " other = ( A, B ); files = ( F ); };")
    assert _objects(text) == ({"T": {"isa": "PBXNativeTarget", "name": "App", "files": ["F"]}}, "R")


def test_the_objects_dictionary_that_never_closes_reads_as_none():
    assert _objects("{ objects = { T = { " + _TARGET + " }; ") is None
    assert _objects("{ rootObject = R; }") is None


def _under(brackets, role: int, key: str, into=None) -> list:
    """A frame of the given role on the stack of brackets, standing after its key and =, so the next opener is
    that key's value"""
    frame = ["{", role, pbx._VALUE, key, into, None]
    brackets.stack.append(frame)
    return frame


def _opened(top, kind: str = "{", brackets=None):
    brackets = brackets or pbx._Brackets()
    if top is not None:
        brackets.stack.append(top)
    assert brackets.open(kind, top) is True
    return brackets, brackets.stack[-1]


def test_the_first_top_level_dictionary_is_the_root_and_a_second_is_skipped():
    brackets, frame = _opened(None)
    assert frame == ["{", pbx._ROOT, pbx._KEY, None, None, None] and brackets.root_seen
    brackets.close("}")
    assert _opened(None, brackets=brackets)[1][1] == pbx._SKIP
    assert _opened(None, "(")[1][1] == pbx._SKIP


def test_each_opener_takes_the_role_its_parent_and_key_give():
    brackets = pbx._Brackets()
    top = _under(brackets, pbx._ROOT, "objects")
    assert brackets.open("{", top) and brackets.stack[-1][1] == pbx._OBJECTS and brackets.objects == 1
    assert top[2] == pbx._END
    top = _under(brackets, pbx._OBJECTS, "T")
    assert brackets.open("{", top) and brackets.stack[-1][1:] == [pbx._OBJECT, pbx._KEY, None, {}, "T"]
    assert brackets.count == 1
    fields: dict = {}
    for kind, key, role, value in (("(", "files", pbx._LIST, []), ("{", "buildSettings", pbx._SETTINGS, {}),
                                   ("{", "files", pbx._SKIP, None), ("(", "other", pbx._SKIP, None)):
        top = _under(brackets, pbx._OBJECT, key, fields)
        assert brackets.open(kind, top) and brackets.stack[-1][1] == role and brackets.stack[-1][4] == value
    assert fields == {"files": [], "buildSettings": {}}


def test_a_second_objects_dictionary_and_an_opener_out_of_place_are_skipped():
    brackets = pbx._Brackets()
    brackets.objects = 2
    assert _opened(["{", pbx._ROOT, pbx._VALUE, "objects", None, None], brackets=brackets)[1][1] == pbx._SKIP
    top = ["{", pbx._OBJECTS, pbx._EQUALS, "T", None, None]
    assert _opened(top)[1][1] == pbx._SKIP and top[2] == pbx._RESYNC
    top = ["(", pbx._LIST, pbx._KEY, None, [], None]
    assert _opened(top)[1][1] == pbx._SKIP and top[2] == pbx._KEY


def test_the_opener_past_the_depth_limit_is_refused():
    brackets = pbx._Brackets()
    for _ in range(pbx._MAX_PBXPROJ_DEPTH):
        assert brackets.open("(", None) is True
    assert brackets.open("(", None) is False
    assert len(brackets.stack) == pbx._MAX_PBXPROJ_DEPTH


def test_the_object_past_the_object_limit_is_refused():
    brackets = pbx._Brackets()
    brackets.count = pbx._MAX_PBXPROJ_OBJECTS - 1
    assert brackets.open("{", _under(brackets, pbx._OBJECTS, "last")) is True
    assert brackets.open("{", _under(brackets, pbx._OBJECTS, "over")) is False
    assert brackets.count == pbx._MAX_PBXPROJ_OBJECTS + 1


def test_closing_an_object_of_a_kept_kind_makes_a_record():
    brackets = pbx._Brackets()
    brackets.stack.extend([["{", pbx._OBJECTS, pbx._KEY, None, None, None],
                           ["{", pbx._OBJECT, pbx._END, None, {"isa": "PBXLegacyTarget"}, "L"],
                           ["{", pbx._OBJECT, pbx._END, None, {"isa": "PBXNativeTarget"}, "T"]])
    brackets.close(")")
    assert len(brackets.stack) == 3
    brackets.close("}")
    brackets.close("}")
    assert brackets.records == {"T": {"isa": "PBXNativeTarget"}} and brackets.objects == 0
    brackets.close("}")
    assert brackets.stack == [] and brackets.objects == 2
    brackets.close("}")
    assert brackets.stack == []
