"""source_masking.mask_source, characterized: the masked text and the comment and directive offsets it records for
every language with a lexicon, over seeded token soups and over nested C#, Kotlin and Swift literals. The digests were
taken from the token loop as one function, before the self-compliance cut into token handlers (design D-lexers,
section 6), and hold the cut to the same output. Literals and _digest serve the tests of the string lexers too."""
import hashlib
import inspect
import random
import re
import types

import pytest

from _split import defined_names
from headrace import masking_cpp, masking_csharp, masking_jvm_php, masking_lexicon, masking_swift, source_masking
from headrace.php_symbols import php_symbols
from headrace.source_masking import _LEXICON_PATTERNS, _LEXICONS, mask_source

# The pieces a soup is drawn from: the opening and closing tokens of every lexicon, with the text around them
SOUP = ["$", "$$", '"""', '""', '"', "@", "#", "##", "'", "//", "/*", "*/", "\n", "a", " ", "\\", "`", "<<<A\n", "A\n",
        "?>", "<?php ", "<?= ", "{", "}", "${", "{$", "r#\"", "r\"", "br##\"", "\"##", "R\"(", ")\"", "R\"ab(", ")ab\"",
        "u8", "(", ")", "[", "]", ":", "/", "#/", "/#", "\\(", "\\#(", "{{", "}}", "\r", "\r\n", "\\\n", "#if 0\n",
        "#if false // x\n", "#endif\n", "#else\n", "#include <a>", '#include "b"', "# pragma x", "1'000", "0xA'B",
        "'a'", "'\\''", "'ab", "__halt_compiler", "__HALT_COMPILER", "();", "() ?>", "<<<'B'\n", "<<<\"C\"\n", "C;\n",
        "B\n", "\ufeff", ";", "=", "return ", "x ", ".", ",", "#[", "\u00e9", "\u2003", "/* */#", "\t#", "$\"", "$@\"",
        "@$\"", "$$\"\"\"", "\"\"\"\"", "\\\\", "\\\"", "f'", "'static", "b'x'", "`"]
LANGUAGES = ["rust", "go", "java", "swift", "kotlin", "csharp", "cpp", "php"]


def _digest(parts) -> str:
    """The first 16 hex digits of the SHA-256 of the parts' reprs"""
    h = hashlib.sha256()
    for part in parts:
        h.update(repr(part).encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()[:16]


class Literals:
    """Seeded C#, Kotlin and Swift literals nested to a bounded depth, some damaged on purpose (left open, a line
    break in a hole), and programs made of them"""

    def __init__(self, seed: int):
        self.r = random.Random(seed)

    def pick(self, *options):
        return self.r.choice(options)

    def words(self) -> str:
        return "".join(self.pick("a", "b1", " ", "x.y", "+", "?", ":", "::", ",", "(", ")", "[", "]", "{", "}", "'c'",
                                 "'\\''", "//c", "/*c*/", "\n", "$", "@", "#", "\\", "/", "=", "\t")
                       for _ in range(self.r.randint(0, 6)))

    def csharp(self, depth: int = 0) -> str:
        kind = self.pick("reg", "verb", "raw", "plain", "vplain", "rawplain")
        dollars = self.r.randint(1, 3) if kind == "raw" else 1
        parts = []
        for _ in range(self.r.randint(0, 5)):
            what = self.r.randint(0, 9)
            if what < 3:
                parts.append(self.pick("text", "{{", "}}", "\\\"", '""', "\\\\", "{", "}", "\n", ":", "$", "@"))
            elif what < 8 and kind in ("reg", "verb", "raw") and depth < 4:
                inner = self.words() + (self.csharp(depth + 1) if self.r.random() < 0.5 else "") + self.words()
                clause = self.pick("", "", ":N2", ":x}}", ",5:F\n", ": yyyy")
                parts.append("{" * dollars + inner + clause + self.pick("}" * dollars, "}" * dollars, "", "}"))
            else:
                parts.append(self.words())
        head = {"reg": '$"', "verb": self.pick('$@"', '@$"'), "raw": "$" * dollars + '"""', "plain": '"',
                "vplain": '@"', "rawplain": '""""'}[kind]
        tail = {"raw": '"""', "rawplain": '""""'}.get(kind, '"')
        return head + "".join(parts) + self.pick(tail, tail, tail, "", "\n")

    def kotlin(self, depth: int = 0) -> str:
        raw = self.r.random() < 0.4
        dollars = self.pick(1, 1, 1, 2)
        parts = []
        for _ in range(self.r.randint(0, 5)):
            what = self.r.randint(0, 9)
            if what < 3:
                parts.append(self.pick("text", "$name", "$", "$$", "\\\"", "\\$", '"', '""', "\n", "\\\\"))
            elif what < 8 and depth < 4:
                inner = self.words() + (self.kotlin(depth + 1) if self.r.random() < 0.5 else "") + self.words()
                parts.append("$" * dollars + "{" + inner + self.pick("}", "}", "}", ""))
            else:
                parts.append(self.words())
        quote = '"""' if raw else '"'
        return ("$" * dollars if dollars > 1 else "") + quote + "".join(parts) + self.pick(quote, quote, "", "\n")

    def swift(self, depth: int = 0) -> str:
        hashes = "#" * self.pick(0, 0, 0, 1, 2)
        if self.r.random() < 0.15:
            return hashes + "/" + self.words().replace("\n", "") + self.pick("/" + hashes, "/" + hashes, "")
        parts = []
        for _ in range(self.r.randint(0, 5)):
            what = self.r.randint(0, 9)
            if what < 3:
                parts.append(self.pick("text", "\\n", "\\\"", "\\" + hashes + "n", '"', '""', "\n", "\\(", "\\#(",
                                       "\\"))
            elif what < 8 and depth < 4:
                inner = self.words() + (self.swift(depth + 1) if self.r.random() < 0.5 else "") + self.words()
                parts.append("\\" + hashes + "(" + inner + self.pick(")", ")", ")", ""))
            else:
                parts.append(self.words())
        quote = '"""' if self.r.random() < 0.3 else '"'
        return hashes + quote + "".join(parts) + self.pick(quote + hashes, quote + hashes, "", "\n", quote)

    def program(self, language: str) -> str:
        make = {"csharp": self.csharp, "kotlin": self.kotlin, "swift": self.swift}[language]
        return "".join(self.pick(self.words(), make(), make(), "\n", "#if X\n", " #region r\n", "/* a /* b */ c */",
                                 "// c\n", "x / y", "= /re/ ", "`a b`", "'c'")
                       for _ in range(self.r.randint(1, 8)))


def _texts(language: str):
    """Token soups of three lengths, and for C#, Kotlin and Swift programs of nested literals"""
    rng = random.Random("soup-" + language)
    for longest in (6, 30, 90):
        for _ in range(200):
            yield "".join(rng.choice(SOUP) for _ in range(rng.randint(1, longest)))
    if language in ("csharp", "kotlin", "swift"):
        literals = Literals({"csharp": 1000, "kotlin": 1001, "swift": 1002}[language])
        for _ in range(400):
            yield literals.program(language)


def _masked(language: str):
    for text in _texts(language):
        comments, directives = [], []
        yield mask_source(text, language, comments, directives), comments, directives
        yield mask_source(text, language)


GOLDEN = {
    "rust": "00d28923566121df",
    "go": "4debbe7a1d37ba86",
    "java": "3b18b9e6c9d64d25",
    "swift": "fe00f5f0144351fd",
    # answer 5 of 2026-12-12 (36d37e4f338b2e33, 0f9d2b4740174784 and a465ca11fa6fea57 before): the code of a hole is
    # code; the masked text of 175 / 102 / 28 inputs changed, each only by characters of holes the base blanked and
    # this keeps (two PHP inputs end elsewhere: their backtick string and heredoc now follow a ${ or {$ hole), see
    # structure/out/repair-rf3/digests/compare.out
    # kotlin: the look at repair/rf3, L3 (3b25708e8914f712 before): a $name template whose name is a hard keyword
    # other than this is blanked with the text; 3 of the 1000 inputs changed ("$return "), each only by such a name,
    # see structure/out/repair-rf3/carry-20261217/digests/compare-l3.out
    # kotlin: ledger row N-78 (8835bcd2393f16b8 before): a one-line string's whole run of dollars opens it, so a
    # $name with fewer dollars than its $$"..." prefix is text; 4 of the 1000 inputs changed, each only by such a name
    # now blanked, see bugfix-queue/reports/n53-look-kotlin-golden-compare.out
    # kotlin: line LH of design K13, ledger N-81 (f37c260bc94458c5 before): a string nested in a template opens with the
    # run of $ before its quotes; 9 of the 1000 inputs changed, each back to the base when that mend alone is undone (a
    # nested $$"..." or $$"""...""" reads a $name or ${ of fewer dollars as text), see
    # structure/out/repair2-k13-lh/logs/golden-compare.log and golden-attribute.log
    "kotlin": "79e1235e8275be77",
    "csharp": "064c06449bc9941a",
    "cpp": "a3ee5e309456d1e6",  # repair line R-F (dd59d79006aad7ec before): #if 0 groups lexed, never closed = unclosed
    # the look at repair/rf3, H1 and H2 (d20f24e69f0b70c3 before): the comments in the code of an interpolation are
    # comments; 13 of the 600 inputs changed, 8 only by characters of such comments now blanked, 5 ending elsewhere
    # because a quote, backtick or brace in such a comment no longer opens or closes anything; with those comments
    # not lexed the 600 are as before, see structure/out/repair-rf3/carry-20261217/digests/compare-look.out
    # line LH of design K13, ledger N-58 (c89ed378e5c62ac5 before): a heredoc or nowdoc in the code of an interpolation
    # is a literal there; 3 of the 600 inputs changed, each back to the base when that mend alone is undone (its body
    # blanked as text, so a quote or brace in it ends nothing), see structure/out/repair2-k13-lh/logs/golden-compare.log
    # and golden-attribute.log
    "php": "2b6448a8795620d0",
}


def test_the_characterized_languages_are_those_with_a_lexicon():
    assert sorted(GOLDEN) == sorted(_LEXICONS) == sorted(LANGUAGES)


@pytest.mark.parametrize("language", LANGUAGES)
def test_mask_source_output_and_offsets_are_the_characterized_ones(language):
    assert _digest(_masked(language)) == GOLDEN[language]


@pytest.mark.parametrize("call", ["__HALT_COMPILER();", "__halt_compiler ( ) ;", "__Halt_Compiler()?>"])
def test_everything_after_halt_compiler_in_any_case_is_blanked_as_data(call):
    """PHP reads nothing after a __halt_compiler() call, whatever the case of its name: the rest of the file is data,
    blanked and recorded as no comment; the name without a call is code"""
    comments: list = []
    code = "<?php\n" + call + " 'x' /* y\n<?php // z"
    assert mask_source(code, "php", comments) == "     \n" + call + " " * 9 + "\n" + " " * 10
    assert comments == []
    assert mask_source("<?php __HALT_COMPILER; 'x'", "php") == "      __HALT_COMPILER; ' '"


def test_every_ascii_case_of_halt_compiler_halts():
    """PHP's keywords are ASCII, without regard to the case of each letter: every mix of cases is the halt keyword"""
    letters = "haltcompiler"
    for bits in range(1 << len(letters)):
        cased = iter(c.upper() if bits >> n & 1 else c for n, c in enumerate(letters))
        name = re.sub("[a-z]", lambda _: next(cased), "__halt_compiler")
        assert mask_source(f"<?php {name}(); 'x'", "php") == f"      {name}();    ", name


@pytest.mark.parametrize("name", ["__halt_compıler", "__HALT_COMPİLER"])
def test_a_dotless_or_dotted_i_makes_an_ordinary_name_not_the_halt_keyword(name):
    """Python's case-insensitive matching takes ı (U+0131) and İ (U+0130) for i; PHP does not, so a name spelled with
    one is an identifier and the code after its call is still code"""
    code = f"<?php\n{name}();\nfunction after() {{ return 'x'; }}\n"
    assert mask_source(code, "php") == f"     \n{name}();\nfunction after() {{ return ' '; }}\n"
    assert [function.name for function in php_symbols(code).functions] == ["after"]


# ---------- The token table (ruling D-lexers: a per-language table keyed by the token's last character) ----------

# Per language, the handler each kind of token reaches, by the token's last character, as module.name: the common
# handlers in masking_lexicon, a language's own constructs beside its string lexer
TOKEN_TABLE = {
    "rust": {"/": "masking_lexicon._line_comment", "*": "masking_lexicon._block_comment",
             '"': "source_masking._rust_string", "'": "source_masking._rust_char"},
    "go": {"/": "masking_lexicon._line_comment", "*": "masking_lexicon._block_comment", '"': "masking_lexicon._string",
           "'": "masking_lexicon._char", "`": "source_masking._go_raw_string"},
    "java": {"/": "masking_lexicon._line_comment", "*": "masking_lexicon._block_comment",
             '"': "source_masking._java_string", "'": "masking_lexicon._char"},
    "swift": {"/": "masking_swift._swift_slash", "*": "masking_lexicon._block_comment",
              '"': "masking_swift._swift_string"},
    "kotlin": {"/": "masking_lexicon._line_comment", "*": "masking_lexicon._block_comment",
               '"': "masking_jvm_php._kotlin_string", "'": "masking_lexicon._char",
               "`": "masking_jvm_php._kotlin_name"},
    "csharp": {"/": "masking_lexicon._line_comment", "*": "masking_lexicon._block_comment",
               "#": "masking_csharp._csharp_directive", '"': "masking_csharp._csharp_string",
               "'": "masking_lexicon._char"},
    "cpp": {"/": "masking_cpp._cpp_line_comment", "*": "masking_cpp._cpp_block_comment",
            "#": "masking_cpp._cpp_directive", '"': "masking_lexicon._string", "(": "masking_cpp._cpp_raw_string",
            "'": "masking_cpp._cpp_char"},
    "php": {"/": "masking_jvm_php._php_line_comment", "#": "masking_jvm_php._php_line_comment",
            "*": "masking_lexicon._block_comment", '"': "masking_jvm_php._php_string", "'": "masking_lexicon._char",
            "`": "masking_jvm_php._php_backtick", "<": "masking_jvm_php._php_heredoc",
            ">": "masking_jvm_php._php_close_tag", "r": "masking_jvm_php._php_halt", "R": "masking_jvm_php._php_halt"},
}


def _table() -> dict:
    return getattr(source_masking, "_TOKEN_HANDLERS", {})


def _token_kinds(lexicon: dict) -> set:
    """The last characters of the tokens a lexicon's opening-token pattern can find, from its flags"""
    kinds = {"/", "*", '"'}
    flags = {"'": ("char", "single"), "`": ("backtick", "backtick_name"), "#": ("hash", "directives", "cpp_directives"),
             "(": ("cpp_raw",), "<": ("heredoc",), ">": ("php",), "r": ("php",), "R": ("php",)}
    return kinds | {kind for kind, names in flags.items() if any(lexicon.get(name) for name in names)}


def test_the_token_table_has_a_row_for_every_lexicon():
    assert sorted(_table()) == sorted(_LEXICONS)


@pytest.mark.parametrize("language", LANGUAGES)
def test_each_token_kind_reaches_the_handler_of_its_language(language):
    """The cells of the table, each the arm of the former token loop that the language's tokens reached"""
    row = _table().get(language, {})
    assert {key: f"{handler.__module__.rsplit('.', 1)[1]}.{handler.__name__}" for key, handler in row.items()} == (
        TOKEN_TABLE[language])
    assert set(row) == _token_kinds(_LEXICONS[language])


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_token_the_lexicon_finds_has_a_handler(language):
    row = _table().get(language, {})
    found = {match.group()[-1] for text in _texts(language) for match in _LEXICON_PATTERNS[language].finditer(text)}
    assert found and found <= set(row)


def test_mask_source_is_a_driver_over_the_token_table():
    """No nested function; the next token still read through source_masking's own _lexicon_next (tests patch it)"""
    code = mask_source.__code__
    assert not [const for const in code.co_consts if isinstance(const, types.CodeType)]
    assert {"_TOKEN_HANDLERS", "_lexicon_next", "_Masking"} <= set(code.co_names)


def _functions(module):
    """The code objects of the functions a module defines, nested ones included"""
    stack = [value.__code__ for value in vars(module).values()
             if inspect.isfunction(value) and value.__module__ == module.__name__]
    while stack:
        code = stack.pop()
        yield code
        stack.extend(const for const in code.co_consts if isinstance(const, types.CodeType))


@pytest.mark.parametrize("module", [source_masking, masking_lexicon, masking_jvm_php, masking_csharp, masking_swift,
                                    masking_cpp], ids=lambda module: module.__name__)
def test_each_pattern_is_defined_in_the_module_of_the_functions_that_use_it(module):
    """A compiled pattern a function reads is assigned in that function's own module, never imported (the Python 3.12
    rule of the size-debt split: a method call on an imported name compiles differently)"""
    defined = defined_names(module.__file__)
    used = {name for code in _functions(module) for name in code.co_names
            if isinstance(getattr(module, name, None), re.Pattern)}
    assert used and used <= defined


def test_the_line_breaks_are_cr_lf_cr_and_lf_and_nothing_else():
    """source_masking._LINE_BREAK, the one pattern of a line break the regex recognizers, file_info and content_hash
    share (hygiene-1c): a form feed, \\x1c-\\x1e, \\x85 and U+2028/U+2029 break no line, unlike str.splitlines"""
    text = "a\r\nb\rc\nd\x0ce\x85f g h\x1ci"
    assert source_masking._LINE_BREAK.split(text) == ["a", "b", "c", "d\x0ce\x85f g h\x1ci"]
    assert source_masking._LINE_BREAK.split("\r\r\n\n") == ["", "", "", ""]


def test_the_head_of_a_text_ends_after_its_nth_line_break():
    """source_masking._head, the one definition the six is_generated_* readers share (hygiene-1c)"""
    text = "a\r\nb\rc\nd\x0ce f\n"
    assert source_masking._head(text, 1) == "a\r\n"
    assert source_masking._head(text, 2) == "a\r\nb\r"
    assert source_masking._head(text, 3) == "a\r\nb\rc\n"
    assert source_masking._head(text, 4) == text
    assert source_masking._head(text, 20) == text
    assert source_masking._head("x", 1) == "x" and source_masking._head("", 5) == ""


def test_a_masked_text_splits_at_its_commas_outside_brackets_with_the_offset_of_each_part():
    """source_masking._split_top_level, the one definition the C# and the PHP recognizers share (hygiene-1c); a
    closing bracket with none open leaves the depth at 0"""
    assert source_masking._split_top_level("a, f(b, c), [d, e], {g, h}, i") == [
        (0, "a"), (2, " f(b, c)"), (11, " [d, e]"), (19, " {g, h}"), (27, " i")]
    assert source_masking._split_top_level("a), b") == [(0, "a)"), (3, " b")]
    assert source_masking._split_top_level("") == [(0, "")]
