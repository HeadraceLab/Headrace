"""The holder of names (design K13, the frame L0; the lead's ruling of 2026-12-22, point 8): masking_lexicon.NAMES says
what a name is in every language of the table of languages, and the places of src/headrace that still decide a name
by a literal of their own are listed, family by family, in NAME_SITES of tests/conformance/lexical_forms_<family>.py
(and in lexical_forms.py's NAME_SITES for the places of no one family). The list only shrinks: a new place is a red
here, and so is a place a line made ask NAMES until the line strikes it out.

A place is a line of src/headrace that spells a name's head by a character class of its own: [A-Za-z_] (and its
reorderings) or [^\\W\\d] (with R's [^\\W\\d_]). Other spellings are not seen by this guard, as the regular-expression
windows are not seen by tests/test_limits_asked_of_the_table.py. NOT_NAMES are the lines that spell such a class but
decide no name of a source language, each with its reason; masking_lexicon.py, the holder itself, is not read."""
import re
from collections import Counter
from pathlib import Path

import pytest

from conformance import lexical_forms
from headrace import language_table
from headrace.masking_lexicon import NAMES

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
HOLDER = "masking_lexicon.py"
NAME_HEAD = re.compile(r"\[(?:A-Za-z_|a-zA-Z_|_A-Za-z|_a-zA-Z|\^\\W\\d_?)\]")
# module -> lines that spell a name's head but decide no name of a source language
NOT_NAMES = {
    "config_schema_kinds.py": 3,  # the words of a rules file's keys and values
    "config_enforcement.py": 1,  # a Rust path written in the rules file
    "core_second_opinion_closed.py": 1,  # the name of an environment variable
    "content_hash.py": 1,  # a preprocessor directive's word (#include, #define)
    "cpp_walk_directives.py": 1,  # a preprocessor directive's word
}
# Names each language's grammar takes, and strings it does not (the specification's section is in NAMES)
SAMPLES = {
    "python": (["\u00e4rende", "_x", "x1"], ["1x", "a-b", "$x"]),
    "javascript": (["$x", "\u00e4rende", "_", "a\u200db"], ["1x", "a-b"]),
    "typescript": (["$x", "\u00e4rende", "_"], ["1x", "a-b"]),
    "go": (["\u00e4rende", "_x", "x1"], ["1x", "$x"]),
    "java": (["$x", "\u00c4rende", "_x"], ["1x", "a-b"]),
    "kotlin": (["\u00e4rende", "_x", "`a b`", "x\u0661", "\u2160x"], ["1x", "$x", "``", "\u00bd", "x\u00b2", "\u2460"]),
    "rust": (["\u00e4rende", "r#match", "_x"], ["1x", "$x"]),
    "php": (["\u00e4rende", "_x", "x1"], ["1x", "a-b", "$x"]),
    "csharp": (["\u00c4rende", "@class", "_x"], ["1x", "$x"]),
    "swift": (["\u00e4rende", "`class`", "$0", "$x", "\U0001f600x"], ["1x", "a-b", "$"]),
    "cpp": (["\u00e4rende", "_x"], ["1x", "$x"]),
    "r": ([".x", "x.y", "x_y", "\u00e4rende", "`a b`"], ["_x", ".1x", "1x"]),
}


def name_sites(root: Path = SRC) -> Counter:
    """module -> the lines of the .py files below root (not the holder) that spell a name's head by a class of their own"""
    found = Counter()
    for path in sorted(root.rglob("*.py")):
        module = path.relative_to(root).as_posix()
        if module != HOLDER:
            found[module] += sum(1 for line in path.read_text(encoding="utf-8").splitlines() if NAME_HEAD.search(line))
    return +found


def listed_sites() -> Counter:
    """The places listed: every family's NAME_SITES, lexical_forms' own, and NOT_NAMES"""
    listed = Counter(lexical_forms.NAME_SITES) + Counter(NOT_NAMES)
    for family in lexical_forms.families():
        listed += Counter(lexical_forms.family_module(family).NAME_SITES)
    return listed


def test_every_place_that_decides_a_name_by_a_literal_of_its_own_is_listed():
    """A new place is a red (a name is asked of masking_lexicon.NAMES, or the place is listed with its family); a place
    taken, or gone, is a red until it is struck out: the list only shrinks"""
    found, listed = name_sites(), listed_sites()
    assert {module: (found[module], listed[module]) for module in found | listed if found[module] != listed[module]} \
        == {}


def test_the_guard_finds_a_place_and_passes_a_line_that_asks_the_holder(tmp_path):
    """The guard's twin: a module that spells a name's head is found, line by line, and one that asks NAMES is not"""
    (tmp_path / "a.py").write_text('A = r"[A-Za-z_]\\w*"\nB = r"[^\\W\\d]\\w*"\nC = r"[^\\W\\d_][\\w.]*"\n',
                                   encoding="utf-8")
    (tmp_path / "b.py").write_text('from .masking_lexicon import NAMES\nD = NAMES["php"].pattern\n', encoding="utf-8")
    assert name_sites(tmp_path) == Counter({"a.py": 3})


def test_every_language_of_the_table_has_its_names():
    assert list(NAMES) == [row.name for row in language_table.ROWS] == list(SAMPLES)
    for rule in NAMES.values():
        assert rule.section and isinstance(rule.confirmed, bool)


@pytest.mark.parametrize("language", list(SAMPLES))
def test_a_name_is_what_the_language_s_grammar_says(language):
    """What NAMES takes for a whole name: each name the grammar takes, and none of the strings it does not"""
    taken, refused = SAMPLES[language]
    pattern = NAMES[language].pattern
    assert [name for name in taken if not pattern.fullmatch(name)] == []
    assert [text for text in refused if pattern.fullmatch(text)] == []
