"""The Kotlin recognizer (kotlin_symbols.py): the two readers that _kotlin_symbols hands its work to since it was cut
below 50 lines (self-compliance design C-recognizers, the cut of _kotlin_symbols in section 3): _named, the text of
a group read from the source with its backticked names as written, and _kotlin_types, the types of a file in source
order. Each docstring names the planted change its test fails on."""
import re

from headrace.kotlin_symbols import _KOTLIN_BACKTICKED, _kotlin_types, _named


def _blanked(named: str) -> str:
    """The body _kotlin_symbols reads the declarations in: every backticked name blanked to underscores"""
    return _KOTLIN_BACKTICKED.sub(lambda m: "`" + "_" * (len(m.group()) - 2) + "`", named)


def test_named_reads_the_group_from_the_given_text():
    """Planted change: `_named` returns `m.group(group)`, the blanked text of the match"""
    named = "class `my type` {}"
    m = re.match(r"class (`[^`]+`) (?P<brace>\{)", _blanked(named))
    assert _named(named, m) == "`my type`"
    assert _named(named, m, "brace") == "{"


def test_the_types_are_in_source_order_with_the_type_aliases():
    """Planted change: `types.sort()` in _kotlin_types is deleted, so the type aliases come after the other types"""
    named = "typealias A = Int\nclass B\n"
    assert _kotlin_types(_blanked(named), named) == [(0, "A", 10, "typealias", False), (18, "B", 24, "class", False)]


def test_a_backticked_name_is_read_from_the_source_and_marked():
    """Planted change: `_named(named, m, "name")` in _kotlin_types reads from the body, which gives the blanked name"""
    named = "class `my type` {}"
    assert _kotlin_types(_blanked(named), named) == [(0, "my type", 6, "class", True)]


def test_a_companion_object_without_a_name_is_named_companion_at_its_keyword():
    """Planted change: the name of a companion object without one, `"Companion"`, becomes `None`, which drops it"""
    named = "class A { companion object { } }"
    assert _kotlin_types(_blanked(named), named) == [(0, "A", 6, "class", False),
                                                     (20, "Companion", 20, "object", False)]
