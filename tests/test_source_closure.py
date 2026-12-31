"""AZL-31: where the structure of code read without a parser does not close (source_closure.unclosed_structure, and
the masking's record of a literal or comment that does not close). Code whose brackets and quoting close gives None:
the readers' own lexing is followed (C++ #if branches as the C++ reader takes them, R's and Kotlin's and Swift's
backtick names, JS/TS regex literals)."""
import pytest

from conformance.language_samples import SAMPLES
from headrace.masking_r import mask_r, mask_r_path
from headrace.source_closure import BRACKETS, QUOTING, unclosed_structure
from headrace.source_masking import mask_source

# Short lines of unreadable code per language, each with the kind of structure that does not close
_BRACKETS = {"(": BRACKETS, ")": BRACKETS, "[": BRACKETS, "]": BRACKETS, "{": BRACKETS, "}": BRACKETS,
             "if (a {": BRACKETS, "f(x, {": BRACKETS, "x = [1, (2": BRACKETS, "{ (": BRACKETS, ") {": BRACKETS,
             "}}": BRACKETS, "))": BRACKETS, "]]": BRACKETS}
_COMMENT = {"/* abc": QUOTING}
SHAPES = {
    "javascript": {**_BRACKETS, **_COMMENT, '"abc': QUOTING, "'abc": QUOTING, "`abc": QUOTING, "`a ${": QUOTING},
    "typescript": {**_BRACKETS, **_COMMENT, '"abc': QUOTING, "'abc": QUOTING, "`abc": QUOTING, "`a ${": QUOTING},
    "go": {**_BRACKETS, **_COMMENT, '"abc': QUOTING, "`abc": QUOTING, "'a": QUOTING},
    "java": {**_BRACKETS, **_COMMENT, '"abc': QUOTING, '"""': QUOTING, "'a": QUOTING},
    "kotlin": {**_BRACKETS, **_COMMENT, '"abc': QUOTING, '"""abc': QUOTING, '"a ${': QUOTING, "`abc": QUOTING},
    "rust": {**_BRACKETS, **_COMMENT, '"abc': QUOTING, 'r#"abc': QUOTING, "/* /* abc */": QUOTING},
    "php": {**_BRACKETS, **_COMMENT, '"abc': QUOTING, "'abc": QUOTING, "$x = <<<EOT": QUOTING,
            "$x = <<<'EOT'": QUOTING, "`abc": QUOTING, '"a {$': QUOTING},
    "csharp": {**_BRACKETS, **_COMMENT, '"abc': QUOTING, '"""': QUOTING, '@"abc': QUOTING, '$"a {': QUOTING,
               "'a": QUOTING},
    "swift": {**_BRACKETS, **_COMMENT, '"abc': QUOTING, '#"abc': QUOTING, '"""': QUOTING, '"a \\(': QUOTING,
              "/* /* abc */": QUOTING},
    "cpp": {**_BRACKETS, **_COMMENT, '"abc': QUOTING, 'R"x(abc': QUOTING, "'a": QUOTING},
    "r": {**_BRACKETS, '"abc': QUOTING, "'abc": QUOTING, 'r"(abc': QUOTING, "`abc": QUOTING},
}
CASES = [(language, line) for language, lines in SHAPES.items() for line in lines]


def _subject(language: str) -> tuple:
    sample = SAMPLES[language]
    return sample["subject"], sample["files"][sample["subject"]]


def _inserted(code: str, language: str, line: str, position: str) -> tuple:
    """code with line inserted at the start (PHP: after the open tag), in the middle or at the end, and its line"""
    lines = code.split("\n")
    at = {"start": 1 if language == "php" else 0, "middle": len(lines) // 2, "end": len(lines) - 1}[position]
    return "\n".join(lines[:at] + [line] + lines[at:]), at + 1


@pytest.mark.parametrize("language", list(SHAPES))
def test_the_samples_close(language):
    rel, code = _subject(language)
    assert unclosed_structure(code, language, rel) is None


@pytest.mark.parametrize("position", ["start", "middle", "end"])
@pytest.mark.parametrize("language,line", CASES, ids=[f"{language}-{line}" for language, line in CASES])
def test_each_shape_is_found_with_its_kind(language, line, position):
    """The kind of each shape; the line is where the reading loses the structure, which for a bracket or a quote
    that pairs with a later one lies after the inserted line (exact lines: the test below)"""
    rel, code = _subject(language)
    broken, number = _inserted(code, language, line, position)
    found = unclosed_structure(broken, language, rel)
    assert found is not None and found.kind == SHAPES[language][line]
    assert number <= found.line <= broken.count("\n") + 1 or found.line < number and found.kind == BRACKETS


def test_the_first_place_wins_and_a_closer_too_many_is_in_doubt_from_its_group():
    code = "fn a() {}\n\nfn b() { x }\n)\nlet s = \"abc\n"
    assert unclosed_structure(code, "rust", "src/a.rs")[:2] == (BRACKETS, 3)  # the group of line 3
    assert unclosed_structure('let s = "abc\n(\n', "rust", "src/a.rs")[:2] == (QUOTING, 1)
    assert unclosed_structure("fn a() { (] }\n", "rust", "src/a.rs")[:2] == (BRACKETS, 1)


@pytest.mark.parametrize("language,code", [
    ("cpp", "#if A\nvoid f() {\n#else\nvoid f(int x) {\n#endif\n  return;\n}\n"),
    ("cpp", "#ifdef A\nint f() {\n#elif B\nint f() { if (x) {\n#endif\n  return 1;\n}\n"),
    ("cpp", "#if 0\nvoid f() {\n#endif\nint x;\n"),
    ("csharp", "class A {\n#if X\n  void F() {\n#endif\n  }\n}\n"),
    ("r", "`[[.proxy` <- `$.proxy`\nx <- a %in% b\ny <- `(`\nz <- a %+(% b\n"),
    ("kotlin", "class A {\n    fun `returns (x`() {}\n}\n"),
    ("swift", "struct A {\n    func `test (x`() {}\n}\n"),
    ("javascript", "const r = /[(]/;\nconst t = `a ${b ? '(' : ')'} c`;\nconst u = x / (y);\n"),
    ("typescript", "const s = \"({[\";\n// a ( comment\n/* { */\n"),
    ("go", "var s = `(\n{`\nvar c = '('\n"),
    ("php", "<html>(</html><?php\nif ($a) { ?>\n<p>)</p>\n<?php } ?>\n"),
    ("rust", "fn a<'a>(x: &'a str) -> char { '{' }\n"),
], ids=["cpp-branches", "cpp-elif", "cpp-if0", "csharp-branch", "r-names", "kotlin-name", "swift-name",
        "js-regex", "ts-strings", "go-raw", "php-html", "rust-char"])
def test_code_that_closes_in_the_readers_own_lexing_gives_none(language, code):
    assert unclosed_structure(code, language, "src/a") is None


def test_the_masking_records_the_literals_that_do_not_close():
    found = []
    mask_source('x = "a";\ny = "b\nz = /* c\n', "java", unclosed=found)
    assert found == [13, 20]
    found = []
    mask_source("x = 1; // a comment\ny = 'c';\n", "java", unclosed=found)
    assert found == []
    found = []
    mask_r('x <- "a"\ny <- `b\n', unclosed=found)
    assert found == [14]
    found = []
    mask_r_path('Text\n\n```{r}\nx <- "a\n```\n', "a.Rmd", unclosed=found)
    assert found == [18]


def test_python_is_not_read_here():
    assert unclosed_structure("def f(:\n", "python", "a.py") is None


def test_preprocessor_branches_that_differ_make_the_count_uncertain_but_an_if_false_group_does_not():
    """C# and C++ (review of AZL-31, second look): a block whose branches leave different brackets open, or whose one
    branch changes them, makes the count uncertain, and no bracket is reported after it; a C# #if false group is
    passed over (the compiler does not read it), so a break after it is still found"""
    differing = "namespace A {\n#if X\nclass B {\n#else\nclass C { class B {\n#endif\n}\n#if !X\n}\n#endif\n}\nvoid F( {\n"
    assert unclosed_structure(differing, "csharp", "a.cs") is None
    assert unclosed_structure(differing, "cpp", "a.cpp") is None
    one_branch = "#if defined(NEVER)\nvoid old() {\n#endif\nint f() { return 1; }\n"
    assert unclosed_structure(one_branch, "cpp", "a.cpp") is None
    if_false = "class A {\n#if false\n    void Old() {\n#endif\n    void F() { if (a { }\n}\n"
    assert unclosed_structure(if_false, "csharp", "a.cs")[:1] == (BRACKETS,)
    if_false_else = "class A {\n#if false\n    void Old() {\n#else\n    void New() {\n#endif\n    }\n}\n"
    assert unclosed_structure(if_false_else, "csharp", "a.cs") is None


def test_the_quoting_left_open_is_said_whatever_structure_comes_first():
    """Ledger row C09-20, the look's k3r4b-1: a closing bracket that closes nothing before a comment left open makes
    the brackets the first place, and the record still says that the quoting does not close (Unclosed.quoting), which
    a reader of the quoting asks (core_unclosed: the forbidden-pattern check's custom patterns)"""
    found = unclosed_structure("fn a() { }\n)\n/* abc\nfn b() { }\n", "rust", "src/a.rs")
    assert found[:2] == (BRACKETS, 1) and found.quoting is True  # the stray closer, named at the group before it
    assert unclosed_structure("fn a() { (\nfn b() { }\n", "rust", "src/a.rs").quoting is False
    assert unclosed_structure('let s = "abc\n(\n', "rust", "src/a.rs").quoting is True
