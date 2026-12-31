"""The declaration-level statement walk (c_family.py), pinned before walk_c_family is cut into a class
(self-compliance design C-recognizers, the characterization tests of section 6): two control-flow details of its Java
branch that no other test pinned. Each docstring names the planted change its test fails on."""
from headrace.c_family import walk_c_family


def test_the_mark_of_an_enum_body_is_dropped_when_the_body_closes():
    """Planted change: `enum_members.discard(len(stack))` at a `}` becomes `pass`, so the second enum at the same
    depth inherits the mark of the first, and its constant's body is no longer read as one"""
    walk = walk_c_family("class X { enum A { P; void f() {} } enum B { Q { void g() {} }; void h() {} } }", "java")
    assert [(f.name, f.owner, f.owner_kind) for f in walk.functions] == [
        ("f", "A", "enum"), ("g", "Q", "enum_constant"), ("h", "B", "enum")]


def test_the_parenthesis_count_starts_again_with_each_statement():
    """Planted change: the reset `if counted < segment_start: parens, counted = 0, segment_start` is deleted, so a
    parenthesis left open in one statement makes every later `{` part of a statement"""
    walk = walk_c_family("class A { int x = (1; }\nclass B { void g() {} }\n", "java")
    assert [t.name for t in walk.types] == ["A", "B"]
    assert [f.name for f in walk.functions] == ["g"]


# The walk as a class (ruling C-recognizers): walk_c_family hands the masked source to _Walk, whose driver finds each
# ;, { and } and hands it to close, statement, enter_container or skip_block. These tests call the steps directly;
# the driver's Java parenthesis count is read through walk_c_family.

def test_the_walk_appends_csharp_usings_to_the_list_it_was_given():
    """Planted change: _Walk.__init__ keeps a copy of the imports (`self.imports = list(imports)`)"""
    from headrace.c_family import _Walk
    imports = [(0, "first")]
    walk = _Walk("using System;", "csharp", imports)
    walk.run()
    assert walk.imports is imports
    assert imports == [(0, "first"), (12, "System")]


def test_only_a_brace_inside_open_parentheses_is_part_of_the_statement():
    """Planted change: the driver's test `if ch == "{" and parens:` becomes `if parens:`, whatever the token, so the
    ; after an unclosed parenthesis no longer ends the statement"""
    walk = walk_c_family("class A { @A({1}) int x = f(a; int y; void g() {} }\nclass B { void h() {} }", "java")
    assert [t.name for t in walk.types] == ["A", "B"]
    assert [f.name for f in walk.functions] == ["g", "h"]
    assert walk.fields == [(9, 29, "class"), (30, 36, "class")]


def test_a_namespace_is_entered_and_a_function_body_is_not():
    """Planted change: the namespace branch of enter_container returns False after entering"""
    from headrace.c_family import _Walk
    walk = _Walk("namespace N { void f() { } }", "csharp", [])
    assert walk.enter_container(12, "namespace N") is True
    assert (walk.stack, walk.kinds, walk.position, walk.segment_start) == ([None], [None], 13, 13)
    assert walk.enter_container(23, "void f()") is False
    assert walk.stack == [None]


def test_a_skipped_block_records_its_function_and_resumes_after_its_close():
    """Planted change: skip_block resumes after the { (`k + 1`) instead of after the matching }"""
    from headrace.c_family import _Walk
    walk = _Walk("void f() { { } } int g();", "cpp", [])
    walk.skip_block(9, "void f()")
    assert [(f.name, f.kind) for f in walk.functions] == [("f", "function")]
    assert walk.position == walk.segment_start == 16


def test_a_close_brace_outside_every_container_is_passed():
    """Planted change: close pops the stack without testing that it holds a container"""
    from headrace.c_family import _Walk
    walk = _Walk("} class A { }", "java", [])
    walk.close(0)
    assert (walk.stack, walk.position, walk.segment_start) == ([], 1, 1)
