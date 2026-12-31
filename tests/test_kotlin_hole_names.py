"""Kotlin's holes, line LH of design K13: the name of a $name template is a Kotlin Identifier as masking_lexicon.NAMES
reads it, a backticked one included and a numeral that is no letter left out (ledger N-56), and a string nested in a
template opens with the run of $ before its quotes (ledger N-81). The rows of tests/conformance/lexical_forms_jvm.py
hold each form in both directions; these hold the reader's side and the holder itself: the names a file uses, the
verdict of a backticked keyword in a template against the same name on its own line (the designer, 2026-12-18:
"the same variable written two legal ways gets two verdicts" is what his condition forbids), and NAMES["kotlin"]
against Kotlin's grammar at every character of the interpreter's Unicode database."""
import unicodedata

import pytest

from headrace import masking_jvm_php
from headrace.jvm_symbols import referenced_names
from headrace.masking_lexicon import NAMES
from headrace.source_masking import mask_source
from test_interpolation_holes import KT_FILES, _project, _verdict

# Kotlin grammar, Identifier: Letter is a character of these categories (or _), UnicodeDigit one of Nd
LETTER = ("Lu", "Ll", "Lt", "Lm", "Lo", "Nl")


def _ranges(points):
    """The code points as ranges of hexadecimal numbers, for a short failure message"""
    found = []
    for point in points:
        if found and found[-1][1] == point - 1:
            found[-1][1] = point
        else:
            found.append([point, point])
    return [f"{a:04x}" if a == b else f"{a:04x}-{b:04x}" for a, b in found]


def test_a_kotlin_name_is_what_kotlin_s_grammar_says_at_every_character():
    """NAMES["kotlin"] takes a character first in a name when it is _ or of Letter's categories, and after the first
    when it is also of Nd, at every code point the interpreter knows (U+00BD, U+00B2 and the other numerals of No,
    which Python's \\w takes, are no part of a Kotlin name: ledger N-56); a mismatch is named by its ranges"""
    pattern = NAMES["kotlin"].pattern
    wrong_first, wrong_after = [], []
    for point in range(0x110000):
        if 0xD800 <= point <= 0xDFFF:
            continue
        character = chr(point)
        category = unicodedata.category(character)
        letter = character == "_" or category in LETTER
        if bool(pattern.fullmatch(character)) != letter:
            wrong_first.append(point)
        if bool(pattern.fullmatch("a" + character)) != (letter or category == "Nd"):
            wrong_after.append(point)
    assert (_ranges(wrong_first), _ranges(wrong_after)) == ([], [])


def test_the_template_name_asks_the_one_holder_of_kotlin_names():
    """Design K13, the lead's ruling 8 (a): Kotlin's template name is the JVM family's name row, and it asks NAMES"""
    assert masking_jvm_php._KOTLIN_TEMPLATE_NAME is NAMES["kotlin"].pattern


@pytest.mark.parametrize("template", ['"$`Db`"', '"""$`Db`"""', '"x $`Db` y"'])
def test_a_backticked_name_in_a_template_is_a_name_the_file_uses(template):
    """The ledger's own case: "$`Db`" reads Db, so it is a use that links a wildcard import to its files, as Db on its
    own line is"""
    assert "Db" in referenced_names("package v\nimport r.*\nfun s() = " + template + "\n", "kotlin")


@pytest.mark.parametrize("text", ['"`Db`"', '"$ `Db`"', '"\\$`Db`"'])
def test_a_backticked_name_that_no_template_opens_is_text(text):
    """The twin: backticks in a string's text, after a $ that opens nothing or an escaped $, are text"""
    assert "Db" not in referenced_names("package v\nimport r.*\nfun s() = " + text + "\n", "kotlin")


def test_a_backticked_keyword_in_a_template_is_judged_as_on_its_own_line(tmp_path):
    """$`class` keeps its backticks in the masked text, so the readers take it as they take `class` on its own line
    (their backticked names are names): no declaration and no import is read from it, and the verdicts are one"""
    guard = _project(tmp_path, "build.gradle.kts", dict(KT_FILES))
    rel = "src/main/kotlin/com/acme/lib/K.kt"
    own = 'package com.acme.lib\nfun k(`class`: String) = `class`.length\n'
    hole = 'package com.acme.lib\nfun k(`class`: String) = "$`class`".length\n'
    assert "`class`.length" not in mask_source(hole, "kotlin") and mask_source(hole, "kotlin").count("`class`") == 2
    assert _verdict(guard, rel, hole) == _verdict(guard, rel, own)


def test_a_bare_hard_keyword_after_a_dollar_is_still_blanked_with_the_text():
    """The designer's confirmation of 2026-12-18 stands: a bare $class, which the masked text cannot show with its
    backticks, is blanked with the string's text, and so is $import"""
    masked = mask_source('val s = "$class $import $`class`"\n', "kotlin")
    assert "$class " not in masked and "import" not in masked and "`class`" in masked


def test_a_long_run_of_dollars_before_a_nested_string_is_its_prefix():
    """Ledger N-81: five $ before a string nested in a template open it with a prefix of five, so four $ before a name
    are text there and five open a template"""
    code = 'val s = "${ f(' + "$" * 5 + '"x $$$$aaa $$$$$bbb") }"\n'
    masked = mask_source(code, "kotlin")
    assert "bbb" in masked and "aaa" not in masked and len(masked) == len(code)
