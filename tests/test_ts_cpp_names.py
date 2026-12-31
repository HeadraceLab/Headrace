"""How the tree walk names a C++ function (headrace.ts_cpp_names, moved out of ts_visit by stream size-headroom with no
change of behaviour): as cpp_symbols names it, a destructor with its ~, an operator without whitespace, a word
operator with a space, any other name as written. Read from stand-in nodes, so it runs without the tree-sitter
extra (the walk over real C++ trees is tested in the tree-sitter group)."""
from types import SimpleNamespace

from headrace import ts_cpp_names, ts_visit

SOURCE = b"~A ( ) operator == operator new[] run"


def _node(kind: str, text: str):
    start = SOURCE.index(text.encode())
    return SimpleNamespace(type=kind, start_byte=start, end_byte=start + len(text), parent=None)


def test_the_walk_names_cpp_functions_as_the_recognizer_does():
    assert ts_cpp_names._cpp_name(_node("destructor_name", "~A ( )"), SOURCE) == "~A()"
    assert ts_cpp_names._cpp_name(_node("operator_name", "operator =="), SOURCE) == "operator=="
    assert ts_cpp_names._cpp_name(_node("operator_name", "operator new[]"), SOURCE) == "operator new[]"
    assert ts_cpp_names._cpp_name(_node("identifier", "run"), SOURCE) == "run"


def test_the_tree_walk_takes_the_names_from_the_module():
    assert ts_visit._cpp_name is ts_cpp_names._cpp_name and ts_visit._cpp_name_node is ts_cpp_names._cpp_name_node
