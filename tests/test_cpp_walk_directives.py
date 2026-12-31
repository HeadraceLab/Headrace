"""The preprocessor directives of the C++ declaration walk (cpp_walk_directives.py): reading a directive, the #if
gates each record carries, include guards, the directive the walk meets between statements (directive_at), and the
later branches of an #if (later_branch) (self-compliance design A-cpp, section 2.1 and the cuts of run and directive
in section 3)."""
from headrace.cpp_records import CppDirective
from headrace.cpp_walk import _Walk
from headrace.cpp_symbols import _walked
from headrace.cpp_walk_directives import _Directives, MAX_ELIF_NEGATIONS, _negated, _read_directive
from headrace.cpp_walk_state import _child
from headrace.source_masking import mask_source


def test_a_directive_is_read_with_its_name_value_and_kind():
    """Planted change: an include in angle brackets read as a local one"""
    assert _read_directive("#include <vector>", 3) == CppDirective("include", 3, "<vector>", "system")
    assert _read_directive("#  if defined(A) && B // why", 1) == CppDirective("if", 1, "defined(A) && B", "")


def test_a_condition_is_negated_in_its_normal_form():
    """Planted change: a negated condition negated again instead of unwrapped"""
    assert _negated("A && B") == "!(A && B)"
    assert _negated("!defined(A)") == "defined(A)"


def test_the_branches_of_an_if_gate_the_records_and_an_include_guard_gates_none():
    """Planted changes: no #ifndef read as an include guard; the #else branch keeps the #if's condition"""
    walk, _ = _walked("#ifndef G_H\n#define G_H\n#ifdef A\nint x();\n#else\nint y();\n#endif\n#endif\n")
    assert isinstance(walk, _Directives)
    assert [(record.fields["name"], record.fields["gates"]) for record in walk.records] == [
        ("G_H", ()), ("x", ((3, 0, "defined(A)"),)), ("y", ((3, 1, "!defined(A)"),))]


def _fresh(code: str) -> _Walk:
    """A walk over code that has not run yet, made as cpp_symbols makes it"""
    spans = []
    masked = mask_source(code, "cpp", [], spans)
    return _Walk(code, masked, spans, [_read_directive(code[a:b], code.count("\n", 0, a) + 1) for a, b in spans])


def test_a_directive_between_statements_is_processed_once():
    """directive_at, the ordinary way and a directive met again. Planted change: the test against dir_mark dropped"""
    walk = _fresh("#include <a.h>\nint x;\n")
    assert walk.directive_at(0, walk.tokens[0]) == 1
    assert (walk.dir_mark, [include.path for include in walk.includes]) == (0, ["system:a.h"])
    assert walk.directive_at(0, walk.tokens[0]) == 1
    assert [include.path for include in walk.includes] == ["system:a.h"]


def test_a_directive_at_the_start_of_a_passed_over_range_jumps_past_it():
    """directive_at, the jump. Planted change: the jump not taken (the walk goes on at the next token)"""
    walk = _fresh("#include <a.h>\nint x;\n")
    walk.jumps[0] = 3
    assert walk.directive_at(0, walk.tokens[0]) == 3
    assert (walk.dir_mark, walk.includes) == (-1, [])


def test_a_later_branch_of_an_if_opened_in_a_head_is_passed_over():
    """directive_at, the later branch: passed over to its #endif while the body the head opened is open, read as a
    new branch once the statement is finished. Planted change: the later branch read as a new branch (not passed
    over)"""
    walk = _fresh("void f()\n#if A\n{\n#else\n{\n#endif\n}\n")
    assert walk.statement(0) == 6 and walk.tokens[6].kind == "dir"
    assert walk.directive_at(6, walk.tokens[6]) == 9 and walk.gates == []
    walk = _fresh("int x\n#if A\n;\n#else\nint y;\n#endif\n")
    assert walk.statement(0) == 4
    assert walk.directive_at(4, walk.tokens[4]) == 5 and walk.gates[-1][1] == 1


def test_a_later_branch_negates_the_earlier_conditions_and_goes_back_to_the_frames_at_the_if():
    """later_branch: the gate's branch number and condition (an #elif's own condition in parentheses when it holds
    ||), and at statement level the frames at the #if, the frames the first branch ended with kept; inside a head the
    frames stay. Planted changes: the own condition never parenthesized; the frames left as they are at statement
    level; the frames of the first branch not kept"""
    walk = _fresh("#if A\n#elif B || C\n#else\n#endif\n")
    walk.directive_at(0, walk.tokens[0])
    top = walk.frames
    walk.frames = inner = _child(top, "block")
    walk.later_branch(walk.directives[1], False)
    gate = walk.gates[-1]
    assert (gate[1], gate[2], gate[3]) == (1, "!(A) && (B || C)", ["A", "B || C"])
    assert walk.frames is top and gate[5] is inner and gate[7] is False
    walk.frames = inner
    walk.later_branch(walk.directives[2], True)
    assert (gate[1], gate[2], gate[3]) == (2, "!(A) && !(B || C)", ["A", "B || C"])
    assert walk.frames is inner and gate[5] is inner


def test_beyond_the_cap_a_later_branch_takes_its_own_condition_only():
    """later_branch: after MAX_ELIF_NEGATIONS earlier conditions an #elif's gate is its own condition. Planted
    change: the cap never reached (the comparison against MAX_ELIF_NEGATIONS made false)"""
    last = MAX_ELIF_NEGATIONS + 1
    walk = _fresh("#if A0\n" + "".join(f"#elif A{k}\n" for k in range(1, last + 1)) + "#endif\n")
    walk.directive_at(0, walk.tokens[0])
    for k in range(1, last + 1):
        walk.later_branch(walk.directives[k], False)
        if k == MAX_ELIF_NEGATIONS:
            assert walk.gates[-1][2] == " && ".join(f"!(A{n})" for n in range(k)) + f" && A{k}"
    assert (walk.gates[-1][1], walk.gates[-1][2]) == (last, f"A{last}")
