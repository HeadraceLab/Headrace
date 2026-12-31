"""R masking, the script form (design section 3, test 1 of section 14): comments, strings, raw strings, backtick
names and %op% operators, a lone CR, unclosed constructs, and a seeded fuzz of the shape.

Each docstring names the mutant the test catches.
"""
import random

import pytest

from headrace.masking_r import mask_r


def _same_shape(code, masked):
    assert len(masked) == len(code)
    assert [i for i, c in enumerate(code) if c == "\n"] == [i for i, c in enumerate(masked) if c == "\n"]


# ---------- 1. the script form ----------

def test_a_comment_is_blanked_to_the_end_of_its_line():
    """Mutant: the # branch keeps the comment text"""
    code = "x <- 1 # set x\ny <- 2\n"
    masked = mask_r(code)
    _same_shape(code, masked)
    assert masked == "x <- 1        \ny <- 2\n"


def test_a_roxygen_comment_is_a_comment_and_its_offsets_are_reported():
    """Mutant: the comments list is not filled"""
    code = "#' @export\nf <- function() 1\n"
    comments = []
    masked = mask_r(code, comments)
    assert masked.startswith(" " * 10 + "\n")
    assert comments == [(0, 10)]


def test_double_and_single_quoted_strings_keep_their_quotes_and_blank_their_bodies():
    """Mutant: the string body is kept"""
    code = 'a <- "x # y"; b <- \'p "q\'\n'
    assert mask_r(code) == 'a <- "     "; b <- \'    \'\n'


def test_a_string_spans_lines_and_honours_escapes():
    """Mutant: strings are single-line, or an escaped quote closes the string"""
    code = 'a <- "one \\" # two\nthree" # c\nb <- 1\n'
    masked = mask_r(code)
    _same_shape(code, masked)
    assert masked.split("\n")[1] == '     "    '
    assert masked.split("\n")[2] == "b <- 1"


@pytest.mark.parametrize("code,expected", [
    ('x <- r"(a "b" # c)"\n', 'x <- r"(         )"\n'),
    ("x <- R'[a ' b]'\n", "x <- R'[     ]'\n"),
    ('x <- r"--{a )" }-" }--"\n', 'x <- r"--{         }--"\n'),
])
def test_raw_strings_close_with_their_own_bracket_and_dashes(code, expected):
    """Mutant: a raw string is lexed as an ordinary string (its quotes inside close it)"""
    assert mask_r(code) == expected


def test_r_after_an_identifier_character_opens_no_raw_string():
    """Mutant: the raw-string prefix ignores the character before r"""
    code = 'xr"(a)" ; y.r"(b)"\n'
    assert mask_r(code) == 'xr"   " ; y.r"   "\n'


def test_backtick_names_and_percent_operators_keep_their_text():
    """Mutant: a backtick name or a %op% is masked as a string, or its # starts a comment"""
    code = "`my # name` <- 1; x %in# y% z; `a`b\n"
    assert mask_r(code) == code


def test_a_lone_percent_is_an_operator_and_masking_goes_on():
    """Mutant: a % without a second one on its line runs to the end of the text"""
    code = 'x <- 5 % 2\ny <- "s" # c\n'
    assert mask_r(code) == 'x <- 5 % 2\ny <- " "    \n'


def test_a_lone_cr_is_a_line_break():
    """Mutant: a lone CR is kept, so the comment runs over the next line"""
    code = "x <- 1 # c\ry <- 2\n"
    assert mask_r(code) == "x <- 1    \ny <- 2\n"


@pytest.mark.parametrize("code", ['x <- "abc', "x <- r\"(abc", "x <- `abc", "x <- 'abc\n# d"])
def test_an_unclosed_construct_runs_to_the_end_of_its_range(code):
    """Mutant: an unclosed construct raises or is dropped"""
    masked = mask_r(code)
    _same_shape(code, masked)
    assert "abc" not in masked or code.startswith("x <- `")


def test_the_noweb_edge_of_l8_in_a_script_is_ordinary_code():
    """L8 edges: <<- is an operator in a script; only a document blanks <<name>> lines"""
    code = "x <<- 1\n<<setup>>\n"
    assert mask_r(code) == code


def test_seeded_fuzz_keeps_the_shape():
    """Mutant: any construct that changes the length or moves a line break; 200,000 random inputs"""
    rng = random.Random(25)
    alphabet = ['"', "'", "`", "#", "%", "r", "R", "(", ")", "[", "]", "{", "}", "-", "\\", "\n", "\r", " ", "x",
                "<", "é"]
    for _ in range(200_000):
        code = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 12)))
        masked = mask_r(code)
        expected = code.replace("\r\n", "\x00").replace("\r", "\n").replace("\x00", "\r\n")
        assert len(masked) == len(code), code
        assert [i for i, c in enumerate(expected) if c == "\n"] == [i for i, c in enumerate(masked) if c == "\n"], code
