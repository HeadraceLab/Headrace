"""Swift's shapes of function that function length does not measure, read by the walk of the Swift recognizer
(headrace.core_shapes_swift, moved out of core_function_shapes; queue row SR-1). Since the review of kinds-named (H2) the
kinds of queue row KN-1 are read from the tree of the parse that measures the file (headrace.ts_kinds), never by the walk:
the walk gives main's two shapes and nothing else."""
from headrace.core_shapes_swift import swift_shapes

KINDS_AT_FILE_LEVEL = ("let v = Button { print(1) } label: { print(2) }\nprint(1)\nrun { 1 }\n"
                       "struct A {\n    var x: Int = 0 { didSet { } }\n    let f = { 1 }\n}\n")


def test_the_walk_gives_main_s_two_shapes_alone():
    """Mutant: the walk reads a kind of KN-1 again"""
    assert swift_shapes.__wrapped__(KINDS_AT_FILE_LEVEL) == frozenset()
    assert swift_shapes.__wrapped__("struct A {\n    var x: Int { 1 }\n}\nfunc +++ (a: Int, b: Int) -> Int { a }\n") == {
        "computed property", "operator function"}
