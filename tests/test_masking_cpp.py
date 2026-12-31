"""masking_cpp: where a C++ // comment ends (line continuations included), where a directive ends, where an #if 0 group
ends, and whether a ' is a digit separator. The masking of whole files is characterized in tests/test_source_masking.py
and tests/test_cpp_masking.py; these tests read the four helpers directly, as seeded digests taken from the module as it
was split out of source_masking, and on worked examples."""
import random

import pytest

from headrace.masking_cpp import _cpp_directive_end, _cpp_if_zero_end, _cpp_pp_number_start, _line_comment_end
from test_source_masking import _digest

PIECES = ["#if 0", "#if 1", "#ifdef X", "#else", "#elif Y", "#endif", "#define A", "//", "/*", "*/", "\\", "\n", "\r\n",
          "'", '"', "1", "0x", "e+", ".5", "a", " ", "\t", "x'y", "1'0", "u8"]


def _texts():
    rng = random.Random(4646)
    for _ in range(2000):
        yield "".join(rng.choice(PIECES) for _ in range(rng.randint(1, 30)))


def _results(text: str):
    """What each helper returns for every offset of text it can be called at"""
    for k in range(len(text)):
        if text.startswith("//", k):
            yield "line", k, _line_comment_end(text, k, False), _line_comment_end(text, k, True)
        if text[k] == "#":
            comments = []
            yield "directive", k, _cpp_directive_end(text, k, comments), comments, _cpp_if_zero_end(text, k + 1)
        if text[k] == "'":
            memo = [0, 0]
            yield "separator", k, _cpp_pp_number_start(text, k, memo), memo


def test_the_helpers_are_the_characterized_ones():
    # Repair line R-F (99f21c2cafe0c06e before): the end of an #if 0 group is found by lexing the group (17-1)
    assert _digest(result for text in _texts() for result in _results(text)) == "9e74844ddc61e07c"


@pytest.mark.parametrize("text, continuation, end", [
    ("// a\nb", False, 4), ("// a \\\nb\nc", False, 6), ("// a \\\nb\nc", True, 8), ("// a \\\r\nb\nc", True, 9),
    ("// a", True, 4),
])
def test_a_line_comment_ends_at_its_line_break(text, continuation, end):
    assert _line_comment_end(text, 0, continuation) == end


def test_a_directive_ends_at_a_line_break_past_continuations_comments_and_literals():
    comments = []
    text = '#define A "x\\n" /* c\nd */ \'"\' \\\nB // e\nf'
    assert _cpp_directive_end(text, 0, comments) == text.index("\nf")
    assert comments == [(16, 25), (text.index("//"), text.index("\nf"))]
    assert _cpp_directive_end("#pragma x", 0, None) == 9


@pytest.mark.parametrize("text, end", [
    ("#if 0\na\n#endif\n", 8), ("#if 0\n#if 1\n#else\n#endif\n#else\n", 25), ("#if 0\n/* #endif */\n# elif X\n", 19),
    ("#if 0\na", 7), ("#if 0\n/* #endif", 15), ("#if 0\n#ifndef X\n#else\n#endif\n#else\n", 29),
    ("#if 0\n#ifdef X\n#elif Y\n#endif\n#elifdef Z\n", 30),
])
def test_an_if_zero_group_ends_at_its_own_else_elif_or_endif(text, end):
    assert _cpp_if_zero_end(text, 1) == end


@pytest.mark.parametrize("text, k, separator", [
    ("1'000", 1, True), ("0x1F'2", 4, True), (".5'0", 2, True), ("1e+5'0", 4, True), ("x'y'", 1, False),
    ("u8'a'", 2, False), ("'a'", 0, False),
])
def test_a_quote_inside_a_pp_number_is_a_digit_separator(text, k, separator):
    assert _cpp_pp_number_start(text, k, [0, 0]) is separator


def test_a_run_of_separators_reuses_the_start_of_its_number():
    memo = [0, 0]
    assert _cpp_pp_number_start("1'1'1", 1, memo) and memo == [2, 0]
    assert _cpp_pp_number_start("1'1'1", 3, memo) and memo == [4, 0]


# Leftover row 27: a condition that is an integer literal of value zero by the preprocessor's integer-constant grammar
# (octal 0 and 00, hexadecimal 0x0, binary 0b0, digit separators, the u, l, ll, z, and wb suffixes) or false, in any
# number of balanced parentheses, masks its group; any other condition is read
@pytest.mark.parametrize("condition", [
    "0", "(0)", "((0))", "( 0 )", "0L", "0l", "0u", "0UL", "0lu", "0LL", "0ull", "0LLU", "0z", "0uz", "0wb", "0uwb",
    "00", "0x0", "0X00L", "0b0", "0B0u", "0'0", "0x0'0", "false", "(false)", "(0L) // off", "(0x0) /* off */",
    "(0) // comment", "(0) /* a */ /* b */ // c",
])
def test_a_zero_literal_in_parentheses_or_with_a_suffix_masks_its_group(condition):
    from headrace.cpp_symbols import cpp_symbols
    assert [t.name for t in cpp_symbols(f"#if {condition}\nstruct S {{}};\n#endif\n").types] == []
    assert [t.name for t in cpp_symbols(f"#if{condition}\nstruct S {{}};\n#endif\n").types] == (
        [] if condition.startswith("(") else ["S"])  # #if0 is not an #if; #if(0) is


@pytest.mark.parametrize("condition", [
    "1", "(1)", "01", "0x10", "0b01", "(0", "0)", "((0)", "0LLL", "0lL", "0x", "0.0", "0 + 0", "!1", "0 && X",
    "(0) || 1", "0uu", "0zz", "false_flag", "(0)(0)",
    # The lead's ruling (review L1): the literal is the whole condition, comments aside
    "(0) /* c */ || 1", "0 /* c */ || 1", "(0L) /* a */ /* b */ && 1",
    # Review L2: separators only between digits, wb in one case
    "0''0", "0'", "0x'0", "0b'0", "0Wb", "0wB",
])
def test_any_other_condition_keeps_its_group(condition):
    from headrace.cpp_symbols import cpp_symbols
    assert [t.name for t in cpp_symbols(f"#if {condition}\nstruct S {{}};\n#endif\n").types] == ["S"]


def test_the_survey_case_records_none_of_the_three_functions():
    from headrace.cpp_symbols import cpp_symbols
    text = ("#if 0\nint zero_fn() { return 0; }\n#endif\n#if (0)\nint paren_zero_fn() { return 0; }\n#endif\n"
            "#if 0L\nint long_zero_fn() { return 0; }\n#endif\n")
    assert [f.name for f in cpp_symbols(text).functions] == []


# AZL-65: a directive's text ends before its LF, so the line of an #if 0 ending in CR LF holds a \r at its end; the
# group is hidden as in a file with LF line ends
@pytest.mark.parametrize("condition", ["0", "(0)", "false", "0 // off", "(0) /* off */"])
def test_an_if_zero_line_ending_in_cr_lf_hides_its_group(condition):
    from headrace.cpp_symbols import cpp_symbols
    from headrace.source_masking import mask_source
    text = f"#if {condition}\r\nstruct S {{}};\r\nint hidden_fn() {{ return 0; }}\r\n#endif\r\nint kept_fn();\r\n"
    symbols = cpp_symbols(text)
    assert ([t.name for t in symbols.types], [f.name for f in symbols.functions]) == ([], ["kept_fn"])
    assert "hidden_fn" not in mask_source(text, "cpp") and "kept_fn" in mask_source(text, "cpp")


def test_an_if_one_line_ending_in_cr_lf_keeps_its_group():
    from headrace.cpp_symbols import cpp_symbols
    assert [t.name for t in cpp_symbols("#if 1\r\nstruct S {};\r\n#endif\r\n").types] == ["S"]


# AZL-67, the lead's ruling (no program change): the condition's comments must close on the #if line (README, "C++
# recognition is approximate"); a block comment that spans lines leaves the group recorded, with LF and CR LF alike.
# A known case, pinned so that a change of it is seen
@pytest.mark.parametrize("eol", ["\n", "\r\n"])
@pytest.mark.parametrize("condition", ["0 /* off", "(0) /* off", "false /* a */ /* off"])
def test_a_block_comment_spanning_lines_after_an_if_zero_leaves_its_group_recorded(condition, eol):
    from headrace.cpp_symbols import cpp_symbols
    text = f"#if {condition}{eol} still off */{eol}int hidden_fn() {{ return 0; }}{eol}#endif{eol}int kept_fn();{eol}"
    assert [f.name for f in cpp_symbols(text).functions] == ["hidden_fn", "kept_fn"]
    closed = f"#if {condition} */{eol}int hidden_fn() {{ return 0; }}{eol}#endif{eol}int kept_fn();{eol}"
    assert [f.name for f in cpp_symbols(closed).functions] == ["kept_fn"]


# AZL-69 held that a condition continued onto the next line with a backslash leaves the group recorded, wherever the
# backslash stands (the lead's leaning then: no program change). The lead's ruling on the second look at rf3 (H1,
# 2026-12-18): the condition is read as translation phase 2 leaves it, its lines joined, with LF and CR LF alike; a
# condition that joins into another condition (0 && FEATURE) still leaves its group recorded (README, "C++
# recognition is approximate")
@pytest.mark.parametrize("eol", ["\n", "\r\n"])
@pytest.mark.parametrize("head, tail, recorded", [("0 \\", "&& FEATURE", True), ("0 \\", "", False),
                                                  ("\\", "0", False), ("(0) \\", "/* off */", False)])
def test_an_if_zero_condition_continued_onto_the_next_line_is_read_joined(head, tail, recorded, eol):
    from headrace.cpp_symbols import cpp_symbols
    text = f"#if {head}{eol}{tail}{eol}int hidden_fn() {{ return 0; }}{eol}#endif{eol}int kept_fn();{eol}"
    assert [f.name for f in cpp_symbols(text).functions] == (["hidden_fn", "kept_fn"] if recorded else ["kept_fn"])
    one_line = f"#if 0{eol}int hidden_fn() {{ return 0; }}{eol}#endif{eol}int kept_fn();{eol}"
    assert [f.name for f in cpp_symbols(one_line).functions] == ["kept_fn"]


# ---------- repair line R-F (design-repair-rf-20261212.md, rulings 7 and 8) ----------

def _visible(masked: str) -> str:
    return "".join(ch for ch in masked if not ch.isspace())


@pytest.mark.parametrize("dead", ['  glob("src/*.cpp");', "  // see src/*.cpp", "  char c = '/*';",
                                  '  auto r = R"x(/*)x";', '  auto s = u8"/*";', "  #error a /* b */ c"])
def test_a_comment_opener_in_a_literal_or_comment_of_a_dead_group_opens_nothing(dead):
    """17-1: the comments and literals of a skipped group are formed as in live code (translation phase 3 before
    phase 4), so a /* inside one opens no comment and the group ends at its own #endif"""
    from headrace.source_masking import mask_source
    code = "#if 0\n" + dead + '\n#endif\n#include "a.h"\nint b;\n'
    assert _visible(mask_source(code, "cpp")) == '#if#endif#include""intb;'


def test_a_closed_block_comment_before_endif_still_ends_the_group():
    """17-19, second half: a comment is one space, so a # after a closed block comment is first on its line"""
    from headrace.source_masking import mask_source
    assert _visible(mask_source("#if 0\nint a;\n/* c */ #endif\nint b;\n", "cpp")) == "#if#endifintb;"


@pytest.mark.parametrize("dead", ["it's dead text", 'say "hi', "it's /* not a comment"])
def test_a_quote_left_open_in_a_dead_group_ends_at_its_line(dead):
    from headrace.source_masking import mask_source
    assert _visible(mask_source("#if 0\n" + dead + "\n#endif\nint b;\n", "cpp")) == "#if#endifintb;"


def test_a_directive_inside_a_literal_of_a_dead_group_is_no_directive():
    from headrace.source_masking import mask_source
    code = '#if 0\nconst char *s = "\\\n#endif";\n#endif\nint b;\n'
    assert _visible(mask_source(code, "cpp")) == "#if#endifintb;"


def test_a_raw_string_of_a_dead_group_runs_to_its_delimiter():
    from headrace.source_masking import mask_source
    code = '#if 0\nauto r = R"x(\n#endif\n)x";\n#endif\nint b;\n'
    assert _visible(mask_source(code, "cpp")) == "#if#endifintb;"


@pytest.mark.parametrize("code", ["#if 0\nint a;\n", "#if 0\nint a;\n/* never closed\n#endif\n"])
def test_an_if_0_group_never_closed_is_unclosed(code):
    """Ruling 8: an #if 0 group that reaches the end of the text is reported among the unclosed openings, so the
    checks that read the file say so (docs/GUIDE.md:864)"""
    from headrace.source_masking import mask_source
    unclosed = []
    mask_source(code, "cpp", unclosed=unclosed)
    assert unclosed == [0]


def test_a_closed_if_0_group_is_not_unclosed():
    from headrace.source_masking import mask_source
    unclosed = []
    mask_source("#if 0\nint a;\n#endif\nint b;\n", "cpp", unclosed=unclosed)
    assert unclosed == []


def test_a_directive_name_is_the_whole_identifier_after_the_hash():
    """#endif0 is the directive endif0, no #endif: the group runs on to the real one"""
    from headrace.source_masking import mask_source
    assert _visible(mask_source("#if 0\n#endif0\nint a;\n#endif\nint b;\n", "cpp")) == "#if#endifintb;"


# ---------- ledger N-21: a comment inside a live directive is one space (C++ translation phase 3) ----------

def test_a_live_directive_is_read_past_the_comments_after_its_hash_and_its_name():
    """The masked text keeps the #, the name and the include's delimiters, and blanks the comments; the directive is
    recorded whole and the comments are among the comments"""
    from headrace.source_masking import mask_source
    for code, masked in (
            ('#/**/include "a.h"\nint b;\n', '#    include "   "\nint b;\n'),
            ('# /* c */ include <a.h>\nint b;\n', '#         include <   >\nint b;\n'),
            ('#include /* c */ "a.h"\nint b;\n', '#include         "   "\nint b;\n'),
            ('#include/**/<a.h> // d\nint b;\n', '#include    <   >     \nint b;\n'),
            ('#/* a *//* b */define X 1\nint b;\n', '#              define    \nint b;\n')):
        comments, directives = [], []
        assert mask_source(code, "cpp", comments, directives) == masked, code
        assert directives == [(0, code.index("\n"))], code
        assert [code[a:b][:2] for a, b in comments][:1] == ["/*"], code


def test_a_commented_if_zero_masks_its_group_and_a_commented_if_one_does_not():
    from headrace.source_masking import mask_source
    for head in ("# /* c */ if 0\n", "#if /* c */ 0\n", "#if 0 /* c */\n", "#/**/if/**/0/**/\n", "#if /* a */ ( 0 ) // b\n"):
        assert "old" not in mask_source(head + "int old;\n#endif\nint live;\n", "cpp"), head
    for head in ("# /* c */ if 1\n", "#if /* 0 */ 1\n", "#/* if 0 */ifdef X\n"):
        assert "old" in mask_source(head + "int old;\n#endif\nint live;\n", "cpp"), head


def test_a_comment_left_open_after_a_hash_gives_no_name_and_runs_to_the_end():
    """The comment is no space until it closes: the directive has no name and takes the rest of the text (that it is
    said among the code that does not close is ledger N-26, held below)"""
    from headrace.source_masking import mask_source
    code = '#/* never closed\n#include "a.h"\nint b;\n'
    directives: list = []
    assert mask_source(code, "cpp", directives=directives).strip() == "#" and directives == [(0, len(code))]


def test_a_name_on_a_later_line_than_its_hash_is_not_kept_in_the_masked_text():
    """A comment that spans lines between the # and the name: the masked text cannot show the directive on one line
    for its line-by-line readers, so it keeps nothing after the # (as before N-21; a name alone on the next line
    would be code to them). The recognizer reads the directive from the source, and finds the include"""
    from headrace.cpp_symbols import cpp_symbols
    from headrace.source_masking import mask_source
    code = '#/* a\nb */include "x.h"\nint c;\n'
    directives: list = []
    assert mask_source(code, "cpp", directives=directives) == '#    \n                 \nint c;\n'
    assert directives == [(0, code.index("\nint"))]
    assert [include.written for include in cpp_symbols(code).includes] == ['"x.h"']


# ---------- the second look at rf3, H1: a line splice is joined before a directive is read (translation phase 2) ----

@pytest.mark.parametrize("end", ["#el\\\nse", "#endi\\\nf", "#\\\nendif", "# \\\r\nendif", "#e\\\nl\\\ni\\\nf 1",
                                 "#/* c */ \\\nelse", "#\\\n/* c */else"])
def test_a_spliced_name_ends_a_dead_group_as_the_joined_name_does(end):
    """A backslash before a line break is deleted in phase 2, before comments (phase 3) and directives (phase 4):
    the name of a directive of a dead group is read across it, so the code after the group's end is live"""
    from headrace.source_masking import mask_source
    masked = mask_source("#if 0\nint dead;\n" + end + "\nint live;\n#endif\n", "cpp")
    assert "dead" not in masked and "live" in masked, end


def test_a_spliced_if_inside_a_dead_group_is_nested():
    from headrace.source_masking import mask_source
    masked = mask_source("#if 0\n#i\\\nfdef X\nint a;\n#endif\nint b;\n#endif\nint c;\n", "cpp")
    assert _visible(masked) == "#if#endifintc;"


@pytest.mark.parametrize("head", ["#i\\\nf 0", "#\\\nif 0", "#if \\\n0", "#if 0\\\n", "#if 0 /* a \\\n b */",
                                  "#if (\\\n0)", "#if 0\\\r\n"])
def test_a_spliced_if_zero_masks_its_group(head):
    from headrace.source_masking import mask_source
    assert "old" not in mask_source(head + "\nint old;\n#endif\nint live;\n", "cpp"), head


@pytest.mark.parametrize("head", ["#if 0 \\\n|| 1", "#if 0 \\\n&& FEATURE", "#if 0\\\n1", "#if 0 /* a\n b */"])
def test_a_condition_joined_by_a_splice_into_another_condition_is_read(head):
    """The README's examples: a condition continued with a backslash is read joined, so `0 && FEATURE` is another
    condition; a block comment that spans lines without a splice leaves the condition read as another one (AZL-67);
    `0\\` before `1` joins into 01, which is no zero, so it is read too"""
    from headrace.source_masking import mask_source
    assert "old" in mask_source(head + "\nint old;\n#endif\nint live;\n", "cpp"), head


@pytest.mark.parametrize("head", ["#if /* a \\\n b */ 0", "# /* a \\\n */ if 0", "#/* \\\n */if 0"])
def test_a_comment_whose_line_breaks_are_all_spliced_is_one_space(head):
    """Phase 2 deletes the splices before phase 3 reads the comments: a block comment whose every line break is
    spliced closes on its logical line and is one space, so each head is #if 0 and masks its group (clang -E -P
    agrees: only `int live;` is left). A comment that spans an unspliced line break stays as written (the condition
    is then read as another one, AZL-67: the controls above)"""
    from headrace.source_masking import mask_source
    masked = mask_source(head + "\nint old;\n#endif\nint live;\n", "cpp")
    assert "old" not in masked and "live" in masked, head


@pytest.mark.parametrize("code", ['#\\\ndefine X "{"\nint a;\n', '#def\\\nine X {\nint a;\n',
                                  '#\\\ninclude "a{.h"\nint a;\n'])
def test_a_directive_reached_across_a_splice_keeps_nothing_after_its_hash(code):
    """A directive whose name is reached across a line splice spans lines in the source: the masked text cannot show
    it on one line for its line-by-line readers, so it keeps nothing after the # (no comment need stand there), and a
    brace or quote in it opens nothing: the file's brackets close"""
    from headrace.source_closure import unclosed_structure
    from headrace.source_masking import mask_source
    masked = mask_source(code, "cpp")
    assert masked[0] == "#" and masked[1:code.index("\nint")].strip() == "" and masked.endswith("\nint a;\n"), masked
    assert unclosed_structure(code, "cpp") is None


# ---------- ledger N-27 (found reading for H1, the lead's ruling of 2026-12-18): the recognizer joins splices too ----

_BRANCHES = "#if 1\nint f() {\n{else}\nint f() { int z;\n#endif\n  return 1;\n}\n"


@pytest.mark.parametrize("written", ["#el\\\nse", "#e\\\nl\\\nse", "#\\\nelse", "#else \\\n"])
def test_the_recognizer_reads_a_spliced_directive_as_the_joined_one(written):
    """cpp_walk_directives read a splice as a space, so #el\\ newline se was a directive named el: the #else branch
    was not one, and the function whose head each branch writes was recorded once instead of once per branch"""
    from headrace.cpp_symbols import cpp_symbols
    plain = cpp_symbols(_BRANCHES.replace("{else}", "#else"))
    spliced = cpp_symbols(_BRANCHES.replace("{else}", written))
    assert [f.name for f in spliced.functions] == [f.name for f in plain.functions]
    assert len(plain.functions) == 2


@pytest.mark.parametrize("code, kept", [
    ('#\\\ninclude "a.h"\n', "local:a.h"),            # a splice after the #
    ('#include \\\n"a.h"\n', "local:a.h"),            # a splice before the operand
    ('#include "a.h" \\\n\n', "local:a.h"),           # a splice after the operand
    ('#incl\\ \nude "a.h"\n', None),                  # a backslash, a blank, then the line break: no splice here
])
def test_the_recognizer_keeps_what_a_splice_elsewhere_gives(code, kept):
    """A backslash followed by blanks before the line break is no splice to Headrace (clang and GCC join it with a
    warning, "backslash and newline separated by space"; C++23 makes it a splice): the directive is named incl"""
    from headrace.cpp_symbols import cpp_symbols
    assert [i.path for i in cpp_symbols(code + "int g();\n").includes] == ([kept] if kept else [])


def test_a_splice_inside_a_define_body_keeps_the_macro():
    from headrace.cpp_symbols import cpp_symbols
    symbols = cpp_symbols("#define TWICE(x) \\\n  ((x) + \\\n   (x))\n#define ONE 1\nint g();\n")
    assert [c.name for c in symbols.constants if c.kind == "macro"] == ["TWICE", "ONE"]


# ---------- README's limits that the second look at rf3 named (L1, L8): held as written ----------

@pytest.mark.parametrize("head", ["#/* a\n */if 1", "#\\\nif 1"])
def test_a_directive_whose_name_is_on_a_later_line_is_not_seen_by_the_bracket_count(tmp_path, head):
    """L1: the masked text keeps nothing after such a # (its readers go line by line), so the bracket count of
    naming, duplicate detection and the test-file check reads both branches' braces and says they do not close; the
    recognizer reads the directive from the source, so both branches' functions are recorded"""
    from headrace import Headrace
    from headrace.cpp_symbols import cpp_symbols
    code = head + "\nint f() {\n#else\nint f() { int z;\n#endif\n  return 1;\n}\n"
    (tmp_path / "CMakeLists.txt").write_text("project(x)\n", encoding="utf-8")
    skipped = Headrace(str(tmp_path), language="cpp").check_new_code("src/v.cpp", code).skipped_checks
    assert [s.split(" (")[0] for s in skipped if "brackets do not close" in s] == [
        "naming for C++", "duplicate detection for C++", "test file check for C++"]
    assert [f.name for f in cpp_symbols(code).functions] == ["f", "f"]


def test_a_digraph_directive_is_not_read_as_one():
    """L8: %: is not read as #: %:include records no include, and %:if 0 masks nothing"""
    from headrace.cpp_symbols import cpp_symbols
    from headrace.source_masking import mask_source
    assert cpp_symbols('%:include "a.h"\nint g();\n').includes == []
    code = "%:if 0\nint hidden;\n%:endif\n"
    assert mask_source(code, "cpp") == code


# ---------- ledger N-26 (the second look at rf3, L7): a block comment left open inside a directive is said ----------

@pytest.mark.parametrize("code", ['#define X /* never closed\n#include "a.h"\nint b;\n',
                                  '#/* never closed\n#include "a.h"\nint b;\n',
                                  '#include "a.h" /* never closed\nint b;\n'])
def test_a_block_comment_left_open_in_a_directive_is_code_that_does_not_close(code):
    """The comment masks the rest of the text, as one left open anywhere does; it is said among the code that does
    not close (its directive's #), so the checks that read the code say so instead of passing on what they lost"""
    from headrace.source_masking import mask_source
    unclosed: list = []
    mask_source(code, "cpp", unclosed=unclosed)
    assert unclosed == [0]


@pytest.mark.parametrize("code", ["# /* open x", "int a;\n# /* c", "#/*x", "#if 0\n# /* open x"])
def test_after_a_block_comment_left_open_in_a_directive_nothing_of_the_text_is_left(code):
    """The comment runs to the end of the text (masking_cpp._cpp_after_comments returns that end): every character
    from its /* on is masked, the last one, a name, too (the third look at rf3, F2)"""
    from headrace.source_masking import mask_source
    masked = mask_source(code, "cpp")
    assert len(masked) == len(code) and masked[code.rindex("/*"):].strip() == "", masked


def test_a_directive_whose_comments_close_is_no_code_that_does_not_close():
    from headrace.source_masking import mask_source
    for code in ('#define X /* closed */ 1\nint b;\n', '#define X 1 /* closed\n */\nint b;\n', '#define X // open\n'):
        unclosed: list = []
        mask_source(code, "cpp", unclosed=unclosed)
        assert unclosed == [], code


def test_a_forbidden_include_after_a_directive_with_an_open_comment_is_said_not_read(tmp_path):
    from headrace import Headrace
    for rel, text in (("CMakeLists.txt", "project(x)\n"), ("src/repositories/db.h", "int db();\n")):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    result = Headrace(str(tmp_path), language="cpp").check_new_code(
        "src/views/v.cpp", '#define X /* never closed\n#include "../repositories/db.h"\nint b;\n')
    assert any("layer dependencies for C++" in s and "does not close" in s for s in result.skipped_checks), \
        result.skipped_checks
