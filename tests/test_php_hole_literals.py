"""PHP's holes, line LH of design K13: a heredoc or nowdoc in the code of an interpolation is a literal there as in any
code (ledger N-58), and every name of a simple interpolation is a PHP name (ledger N-197). The rows of
tests/conformance/lexical_forms_php.py hold each form in both directions; these hold the masker's own promises
beside them: the depth of nesting it reads without recursion, that the closing line of a heredoc or nowdoc is decided
in one place, and that the simple interpolation asks the one holder of PHP's names."""
import pytest

from headrace import masking_jvm_php
from headrace.masking_lexicon import NAMES
from headrace.source_masking import mask_source


def _nested(depth: int) -> str:
    """A string whose interpolation holds a heredoc whose interpolation holds a heredoc ..., depth times, with text
    in the innermost heredoc and a call after the string"""
    return ('<?php $s = "' + "{$a(<<<E\n" * depth + "run(\n" + "E\n)}\n" * depth + '";\nsystem($c);\n')


def test_heredocs_nested_in_interpolations_are_read_to_any_depth_without_recursion():
    """Each heredoc of an interpolation is a frame of the lexer's one stack, so a depth past the interpreter's
    recursion limit is read to its end: the innermost body is text, and the code after the string is code"""
    code = _nested(3000)
    masked = mask_source(code, "php")
    assert len(masked) == len(code)
    assert "run(" not in masked and "system($c);" in masked
    assert masked.count("{$a(<<<E") == 3000


def test_a_heredoc_nested_once_is_read_as_the_deep_one_is():
    masked = mask_source(_nested(1), "php")
    assert "run(" not in masked and "system($c);" in masked and "{$a(<<<E" in masked


def test_a_less_than_sign_in_an_interpolation_that_opens_no_heredoc_is_code():
    """A comparison, a shift or a <<< with no name after it is code of the interpolation, which reads on"""
    code = '<?php $s = "{$a->f($b < 1, $c << 2, $d <<< 3)} text";\nsystem($c);\n'
    masked = mask_source(code, "php")
    assert "$b < 1, $c << 2, $d <<< 3" in masked and "text" not in masked and "system($c);" in masked


def test_an_empty_heredoc_and_an_unclosed_nowdoc_in_an_interpolation():
    """An empty body closes at once; a nowdoc that never closes runs to the end of the text, its interpolation and
    string with it"""
    empty = '<?php $s = "{$a->f(<<<E\nE)} text";\nsystem($c);\n'
    masked = mask_source(empty, "php")
    assert "system($c);" in masked and "text" not in masked
    unclosed = "<?php $s = \"{$a->f(<<<'E'\nrun(\n\";\nsystem($c);\n"
    masked = mask_source(unclosed, "php")
    assert "run(" not in masked and "system" not in masked and len(masked) == len(unclosed)


@pytest.mark.parametrize("code", ["<?php $s = <<<'E'\nrun(\nE;\nsystem($c);\n",
                                  "<?php $s = \"{$a->f(<<<'E'\nrun(\nE)}\";\nsystem($c);\n",
                                  # an indented closing name, CR LF line ends, a line that a longer name starts
                                  "<?php $s = <<<'E'\n  run(\n  E;\nsystem($c);\n",
                                  "<?php $s = <<<'E'\r\nrun(\r\nE;\r\nsystem($c);\r\n",
                                  "<?php $s = <<<'E'\nrun(\nEX run(\nE;\nsystem($c);\n"])
def test_a_nowdoc_ends_at_the_one_form_of_a_closing_name(code, monkeypatch):
    """The closing line of a heredoc or nowdoc is decided in one place, _php_doc_label (the look k13lh-x2): a nowdoc,
    in code or in an interpolation, asks it, and ends where it says: at an indented name, with CR LF line ends, and
    not at a line that a longer name starts (the look k13lhb-4)"""
    asked = []
    real = masking_jvm_php._php_doc_label
    monkeypatch.setattr(masking_jvm_php, "_php_doc_label",
                        lambda heredoc: asked.append(heredoc.group(2)) or real(heredoc))
    masked = mask_source(code, "php")
    assert asked == ["E"]
    assert "run(" not in masked and "system($c);" in masked


def test_the_simple_interpolation_asks_the_one_holder_of_php_names():
    """The variable, the property and the key of a simple interpolation are read with masking_lexicon.NAMES["php"]
    (design K13, the lead's ruling 8 (a): every name site of a family with a name row asks it)"""
    name = NAMES["php"].pattern.pattern
    assert masking_jvm_php._PHP_NAME == name
    assert masking_jvm_php._PHP_SIMPLE.pattern.count(name) == 4
