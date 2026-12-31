"""The attributes written before a Rust item (rust_attributes.py; self-compliance design C-recognizers, the module
that holds what the walk of rust_symbols reads from attributes): the readers of one attribute and the cfg predicate,
moved out of rust_walk.py unchanged, and _Attributes, the outer attributes of one item position. rust_walk and
rust_symbols re-export the moved names. Each docstring of a behaviour names the planted change its test fails on."""
import ast
from pathlib import Path

from headrace.rust_attributes import _NO_ATTRIBUTES, _Attributes
from headrace.rust_symbols import rust_symbols

from _split import assert_moved, headrace_imports

MOVED = ("_CFG_SPACE", "cfg_predicate", "_ATTRIBUTE_NAME", "_LINT_LIST", "_PATH_VALUE", "_TEST_ATTRIBUTES",
         "_attribute_info")


def _attributes(*texts: str) -> _Attributes:
    """An _Attributes that holds texts, each read the way the walk reads an outer attribute"""
    from headrace.rust_attributes import _attribute_info
    attributes = _Attributes()
    for text in texts:
        _, lints, is_cfg_test, path = _attribute_info(text)
        attributes.add(text, lints, is_cfg_test, path)
    return attributes


def _state(attributes: _Attributes):
    return (attributes.texts, attributes.lints, attributes.cfg_test, attributes.requires_test, attributes.path)


def test_the_names_moved_unchanged_and_rust_walk_reexports_them():
    assert_moved("headrace.rust_walk", "headrace.rust_attributes", MOVED)


def test_the_module_imports_only_rust_cfg_and_the_one_lexer():
    """rust_cfg, and source_masking, the one lexer of Rust comments that reads an attribute's structure (design K13,
    line L7; ledger 14-8)"""
    import headrace.rust_attributes as module
    assert headrace_imports(module.__file__) == {"rust_cfg", "source_masking"}


def test_add_keeps_every_attribute_and_what_it_says():
    """Planted change: add sets requires_test from the attribute it reads alone, so a later attribute clears it"""
    attributes = _attributes('path = "a.rs"', "cfg(test)", "allow(dead_code, unused)", "expect(unused)",
                             'path = "b.rs"', "inline")
    assert attributes.texts == ['path = "a.rs"', "cfg(test)", "allow(dead_code, unused)", "expect(unused)",
                                'path = "b.rs"', "inline"]
    assert list(attributes.lints) == ["dead_code", "unused"]
    assert (attributes.cfg_test, attributes.requires_test, attributes.path) == (True, True, "b.rs")


def test_a_cfg_that_names_test_without_requiring_it_marks_cfg_test_only():
    """Planted change: add sets cfg_test from the attribute it reads alone, so a later attribute clears it"""
    attributes = _attributes('cfg(any(test, feature = "x"))', "inline")
    assert (attributes.cfg_test, attributes.requires_test) == (True, False)


def test_an_attribute_without_a_path_keeps_the_path_read_before():
    """Planted change: add sets path whatever the attribute says, so None wipes the earlier value"""
    attributes = _attributes('path = "a.rs"', "allow(x)")
    assert attributes.path == "a.rs"
    assert _attributes("allow(x)").path == ""


def test_the_lints_of_a_block_are_those_of_the_block_it_is_in_then_its_own():
    """Planted change: block_lints merges the item's own lints first"""
    enclosing = {"a": None, "b": None}
    allowed = _attributes("allow(c, b)").block_lints(enclosing)
    assert list(allowed) == ["a", "b", "c"]
    assert allowed is not enclosing and list(enclosing) == ["a", "b"]


def test_the_lints_of_an_item_are_its_own_then_those_of_the_block_it_is_in():
    """Planted change: allowed_in merges the lints of the enclosing block first"""
    assert _attributes("allow(c, b)").allowed_in({"a": None, "b": None}) == ("c", "b", "a")


def test_a_test_attribute_is_known_by_the_last_segment_of_its_name():
    """Planted change: marks_test compares the whole name, so tokio::test is no test attribute"""
    for text in ("test", "tokio::test", "async_std::test", "rstest", "test_case(1)", "  test"):
        assert _attributes(text).marks_test(), text
    for text in ("testing", "cfg(test)", "tokio::main", "inline", ""):
        assert not _attributes(text).marks_test(), text


def test_macro_export_is_known_by_its_name_alone():
    """Planted change: exports_macro takes any attribute whose name starts with macro"""
    assert _attributes("inline", "macro_export").exports_macro()
    assert _attributes("macro_export(local_inner_macros)").exports_macro()
    assert not _attributes("macro_use").exports_macro()
    assert not _attributes().exports_macro()


def test_the_shared_empty_attributes_are_still_empty_after_the_walks():
    """Planted change: the walk adds the attributes of an item position to the shared _NO_ATTRIBUTES"""
    tests = Path(__file__).parent
    inputs = [node.value for path in sorted(tests.glob("test_rust_*.py"))
              for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
              if isinstance(node, ast.Constant) and isinstance(node.value, str) and "#[" in node.value]
    inputs.append("#[test]\nfn a() {}\n#[allow(x)]\nmod b { #![cfg(test)] fn c() {} }\n")
    assert len(inputs) > 100
    for code in inputs:
        rust_symbols(code)
    assert _state(_NO_ATTRIBUTES) == _state(_Attributes()) == ([], {}, False, False, "")
