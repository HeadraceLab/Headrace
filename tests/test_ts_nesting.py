"""The nesting depth of a function in the nine grammar languages (design-nesting-and-detection-20261128 section 1,
tests 3 and 4; stream q24a): the same shapes give the same depths in every language that has their constructs. No
output shows the depth yet, so it is read where the lengths travel: the sixth value of measured_function_report."""
import pytest

from _nesting_shapes import LANGUAGES, SHAPES, build

from headrace import tree_sitter_parser
from headrace.checkers.duplication import measured_function_report
from headrace.ts_nesting import NESTING_TABLES

_TREE_SITTER_NAME = {"csharp": "c_sharp"}
_CASES = [(language, shape) for language in LANGUAGES for shape in SHAPES
          if build(language, SHAPES[shape][0]) is not None]


def _grammar(language: str) -> None:
    pytest.importorskip("tree_sitter")
    supported = set(tree_sitter_parser.get_tree_sitter_parser().get_supported_languages())
    if _TREE_SITTER_NAME.get(language, language) not in supported:
        pytest.skip(f"the tree-sitter grammar for {language} is not installed")


def depths(language: str, code: str) -> dict:
    """name -> nesting depth of the functions of code measured for language"""
    rel = LANGUAGES[language][0]
    functions, reason, unread, _ = measured_function_report(rel, code, language, nesting=True)
    assert reason is None and unread == 0
    return {item[0]: item[5] for item in functions}


@pytest.mark.parametrize("language, shape", _CASES, ids=[f"{language}-{shape}" for language, shape in _CASES])
def test_each_shape_has_the_same_depth_in_every_language(language, shape):
    _grammar(language)
    constructs, expected = SHAPES[shape]
    found = depths(language, build(language, constructs))
    if isinstance(expected, tuple):
        assert (found["f"], found["inner"]) == expected
    else:
        assert found["f"] == expected


def test_every_language_has_the_core_shapes():
    """A table of language by construct: the shapes every language must have (Go has no do loop and no try)"""
    core = {"if", "else_if_chain", "if_in_else_block", "for", "while", "switch_arm_opens_none", "closure_with_block",
            "closure_in_loop", "ten_ifs"}
    for language in LANGUAGES:
        missing = {shape for shape in core if build(language, SHAPES[shape][0]) is None}
        assert not missing, (language, missing)


def test_every_node_type_of_the_tables_is_one_of_its_grammar():
    """A misspelt node type in a table would open no level and no shape would tell"""
    pytest.importorskip("tree_sitter")
    parser = tree_sitter_parser.get_tree_sitter_parser()
    for language, table in NESTING_TABLES.items():
        ts = parser._parsers.get(language)
        if ts is None:
            continue
        grammar = ts.language
        kinds = table.levels | table.closures | table.named | table.elses
        unknown = {kind for kind in kinds if grammar.id_for_node_kind(kind, True) is None}
        assert not unknown, (language, unknown)
