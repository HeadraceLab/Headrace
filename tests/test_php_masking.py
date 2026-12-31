"""Source masking for PHP (headrace.source_masking).

The text before the first open tag (<?php, <?= or <? followed by whitespace) is blanked, and ?> closes back to HTML
until the next open tag; a file without an open tag is a template, masked as a whole. // and # line comments end at
the end of the line or at ?>, an #[...] attribute is kept as code (its strings masked), block comments are blanked.
Single and double-quoted strings are masked with their quotes kept, a double-quoted string with its {$...}
interpolations (a quote inside one neither closes the interpolation nor the string); heredoc and nowdoc bodies are
blanked up to their closing label (which may be indented, and is a label only when no word character follows it), a
quoted label <<<"EOT" included; backtick strings keep their backticks. A lone CR is a line break, as for Rust and the
JVM family, so masked line numbers agree with count_lines.
"""

import pytest

from headrace.scanner import count_lines
from headrace.source_masking import mask_source
from _timing import fastest as _best


def _php(code: str) -> str:
    return mask_source(code, "php")


def test_the_short_echo_tag_opens_php():
    masked = _php("<p>class Html {}</p><?= $title ?><p>function inHtml() {}</p><?php function real() {}\n")
    assert "Html" not in masked and "inHtml" not in masked
    assert "$title" in masked and "function real() {}" in masked


@pytest.mark.parametrize("code", ["<p>class Html {}</p><? function real() {}\n", "<p>class Html {}</p><?\nfunction real() {}\n",
                                  "<p>class Html {}</p><?\tfunction real() {}\n"])
def test_the_bare_short_open_tag_followed_by_whitespace_opens_php(code):
    masked = _php(code)
    assert "Html" not in masked and "function real() {}" in masked
    assert len(masked) == len(code)


@pytest.mark.parametrize("code", ['<?xml version="1.0"?> function fake() {}\n', "<?xml\nfunction fake() {}\n"])
def test_a_short_tag_followed_by_a_word_opens_nothing(code):
    masked = _php(code)
    assert masked.strip() == "" and len(masked) == len(code)


def test_a_close_tag_inside_a_string_is_no_close_tag():
    masked = _php("<?php\n$a = 'x ?> y';\n$b = \"x ?> y\";\nfunction real() {}\n")
    assert "function real() {}" in masked
    assert "$a = '" in masked and "$b = \"" in masked and "y" not in masked.replace("y()", "")


def test_a_close_tag_ends_a_line_comment():
    masked = _php("<?php // note ?><p>class Html {}</p><?php function real() {}\n")
    assert "note" not in masked and "Html" not in masked
    assert "function real() {}" in masked


def test_a_heredoc_label_followed_by_a_word_character_does_not_close_it():
    code = "<?php\n$x = <<<EOT\nEOTX function fake() {}\nEOT_2 class Fake {}\n  EOT;\nfunction real() {}\n"
    masked = _php(code)
    assert "fake" not in masked and "Fake" not in masked
    assert "function real() {}" in masked
    assert masked.count("\n") == code.count("\n")


def test_a_quoted_heredoc_label_and_a_nowdoc_are_blanked():
    for opener in ('<<<"EOT"', "<<<'EOT'", "<<< EOT"):
        masked = _php(f"<?php\n$x = {opener}\nfunction fake() {{}}\nEOT;\nfunction real() {{}}\n")
        assert "fake" not in masked and "function real() {}" in masked, opener


def test_an_attribute_holding_comment_marks_is_kept_and_its_strings_masked():
    masked = _php('<?php\n#[Route("//api/#x", name: \'a#b\')]\nfunction real() {}\n#[Pure] # a comment\nfunction other() {}\n')
    assert '#[Route("' in masked and "name: '" in masked and "api" not in masked
    assert "function real() {}" in masked and "#[Pure]" in masked
    assert "a comment" not in masked and "function other() {}" in masked


def test_a_file_without_an_open_tag_is_a_template_masked_as_a_whole():
    for code in ("<p>class NoTag {}</p>\nfunction fake() {}\n", "class NoTag { }", "@if($x) {{ $y }} @endif\n"):
        masked = _php(code)
        assert masked.strip() == "" and len(masked) == len(code)
        assert masked.count("\n") == code.count("\n")


def test_a_lone_cr_is_a_line_break():
    code = "<?php\r$a = 1;\rfunction f() {}\r// c\rfunction g() {}\r"
    masked = _php(code)
    assert len(masked) == len(code)
    assert masked.count("\n") == count_lines(code)
    assert "function g() {}" in masked


def test_crlf_is_kept():
    code = "<?php\r\nfunction f() {}\r\n"
    assert _php(code) == "     \r\nfunction f() {}\r\n"


@pytest.mark.parametrize("literal", [
    '"{$a["k"]} use Fake;"',
    '"{$a->b("x", \'y\')} class Fake {}"',
    '"${a["k"]} function fake() {}"',
    '"${a["use Fake;"]}"',
    '"{$a[\'k\']} use Fake;"',
    '"a {$b} c" . "{$d["e"]["f"]}"',
    '"{$a["it\'s"]} use Fake;"',
    '"{$a[\'"\']} use Fake;"',
])
def test_an_interpolation_holding_quotes_does_not_close_the_string(literal):
    masked = _php(f"<?php\n$x = {literal};\nfunction real() {{}}\n")
    assert "Fake" not in masked and "fake" not in masked
    assert masked.endswith(";\nfunction real() {}\n")


def test_an_escaped_brace_opens_no_interpolation():
    masked = _php('<?php\n$x = "\\{$a "; function real() {}\n')
    assert "function real() {}" in masked


def test_backtick_strings_keep_their_backticks():
    masked = _php("<?php\n$out = `ls -la function fake() {}`;\nfunction real() {}\n")
    assert "`" + " " * len("ls -la function fake() {}") + "`" in masked
    assert "function real() {}" in masked


def test_an_escaped_backtick_does_not_close_a_backtick_string():
    code = "<?php\n$a = `echo \\` function nope() {}`;\nfunction after9() {}\n"
    masked = _php(code)
    assert "nope" not in masked and "function after9() {}" in masked
    assert "$a = `" + " " * len("echo \\` function nope() {}") + "`;" in masked


def test_a_go_raw_string_still_closes_at_the_next_backtick():
    masked = mask_source("package a\nvar s = `a\\`\nfunc real() {}\n", "go")
    assert "var s = `  `\nfunc real() {}" in masked


@pytest.mark.parametrize("call", ["__halt_compiler();", "__HALT_COMPILER ( ) ;", "__halt_compiler()?>",
                                  "__Halt_Compiler()\n;"])
def test_everything_after_a_halt_compiler_call_is_blanked(call):
    data = "\x00\x01function after_halt() {}\nclass Junk {} ?> <?php eval($x); `ls`\r\n// x\n"
    code = f"<?php\nfunction before() {{}}\n{call}{data}"
    masked = _php(code)
    assert masked.startswith(f"     \nfunction before() {{}}\n{call}")
    tail = masked[len(code) - len(data):]
    assert tail.strip() == "" and len(masked) == len(code)
    assert tail.count("\n") == data.count("\n")


@pytest.mark.parametrize("code", [
    "<?php\n$s = '__halt_compiler();';\nfunction real() {}\n",
    "<?php\n// __halt_compiler();\nfunction real() {}\n",
    "<?php\n$o->__halt_compiler();\nfunction real() {}\n",
    "<?php\nA::__halt_compiler();\nfunction real() {}\n",
    "<?php\nmy__halt_compiler();\nfunction real() {}\n",
    "<?php\n__halt_compiler;\nfunction real() {}\n",
    "<?php\n__halt_compiler($x);\nfunction real() {}\n",
    "<?php\n__halt_compiler()\nfunction real() {}\n",
    "<?php\n__halt_compiler() + 1;\nfunction real() {}\n",
])
def test_a_halt_compiler_that_is_no_halt_blanks_nothing(code):
    assert "function real() {}" in _php(code)


LARGE = {
    "interpolations": lambda n: "<?php\n$x = \"" + '{$a["k"]} ' * (n // 10) + '";\n',
    "open-interpolations": lambda n: "<?php\n$x = \"" + "{$" * (n // 2),
    "nested-quotes": lambda n: "<?php\n$x = \"{$" + '"{$' * (n // 3),
    "lone-crs": lambda n: "<?php" + "\r$a = 1;" * (n // 8),
    "no-open-tag": lambda n: "<p>x</p>\n" * (n // 9),
    "halt-look-alikes": lambda n: "<?php\n" + "__halt_compiler " * (n // 16),
    "escaped-backticks": lambda n: "<?php\n$x = `" + "\\` " * (n // 3),
}


@pytest.mark.parametrize("kind", sorted(LARGE))
def test_php_masking_is_linear(kind):
    """Four times the input takes at most eight times as long, the fastest of five runs each, with the baseline
    counted as at least 100 milliseconds"""
    small, large = _best(_php, LARGE[kind](1 << 16)), _best(_php, LARGE[kind](1 << 18))
    assert large < 8 * max(small, 0.1), f"{kind}: 64K took {small:.4f}s, 256K took {large:.4f}s"
