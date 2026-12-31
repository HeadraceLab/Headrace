"""The state of the C++ declaration walk (cpp_walk_state.py): the tokens of the masked source, the frames, and the
state object every layer of the walk reads and writes (self-compliance design A-cpp, section 2.1)."""
from headrace.cpp_gates import GATES_TRUNCATED
from headrace.cpp_records import _Token
from headrace.cpp_walk import _Walk
from headrace.cpp_walk_state import _child, _Frame, _State, _tokens


def test_tokens_are_words_numbers_operators_and_one_directive_token_per_span():
    """Planted change: the directive token of a span made an operator token"""
    assert _tokens("#define A\nint x = 1;", [(0, 9)]) == [
        _Token("dir", "#", 0, 0), _Token("id", "int", 10, -1), _Token("id", "x", 14, -1), _Token("op", "=", 16, -1),
        _Token("num", "1", 18, -1), _Token("op", ";", 19, -1)]


def test_a_child_frame_keeps_its_parent_fields_and_starts_without_a_label():
    """Planted change: the label no longer reset in _child"""
    parent = _Frame("class", None, "C::", "C", "C", "public", "slots", False, False, "", "class", 1)
    child = _child(parent, "block", name="body")
    assert child.parent is parent
    assert (child.kind, child.path, child.cls, child.access, child.label, child.name, child.depth) == (
        "block", "C::", "C", "public", "", "body", 1)


def test_the_state_maps_offsets_to_lines_and_records_with_the_current_gates():
    """Planted changes: the line number one less; the truncation mark left out of the gates"""
    state = _State("a\nb\nc", "a\nb\nc", [], [])
    assert [state.line(offset) for offset in (0, 1, 2, 4)] == [1, 1, 2, 3]
    assert (state.text(0), state.text(state.n)) == ("a", "")
    state.ignored_gates, state.gates_cache = 1, None
    record = state.record("function", 3, name="f")
    assert state.records == [record]
    assert (record.kind, record.line, record.fields) == ("function", 3, {"name": "f", "gates": (GATES_TRUNCATED,)})
    assert _State in _Walk.__mro__ and "__init__" in vars(_State) and "__init__" not in vars(_Walk)


def test_the_state_starts_with_no_namespace_seen():
    """Every field of the walk is set in _State.__init__ (ruling A-cpp), the set of namespaces seen included: a walk
    made without cpp_symbols._walked records each namespace once. Planted change: the field left out of __init__"""
    state = _State("", "", [], [])
    assert state._seen_namespaces == set()
    walk = _Walk("namespace a {}\nnamespace a {}\n", "namespace a {}\nnamespace a {}\n", [], [])
    walk.run()
    assert walk.namespaces == ["a"]
