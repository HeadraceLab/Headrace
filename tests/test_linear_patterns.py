"""The product's own patterns that were quadratic or worse on crafted text, made linear with the same matches (line
R-D of the repair of 2026-12-12, change 3 of the design; findings 16-1, C05b-1, C01-4, C06-5, C07-10, C09-13, C09-23,
14-13, 17-12, 17-15 and the sweep's N-7, N-8, N-9).

Each rewrite is held two ways (the lead's ruling C7: no test decides by the clock):
- the same matches as the old pattern, which this file keeps as its oracle, over every string of a small alphabet up to a
  length (exhaustive), and a few long cases;
- a hand-written scan reads a number of characters that grows linearly (tests/_steps.py counts them, no clock), and a
  pattern kept as a regex has no two unbounded repetitions that compete for one character (tests/_regex_shape.py).
"""
import itertools
import re

import pytest

from _regex_shape import competing
from _steps import Scanned, grows_linearly, steps_of


def _strings(alphabet, longest):
    for length in range(longest + 1):
        for letters in itertools.product(alphabet, repeat=length):
            yield "".join(letters)


# ---------- C#: the explicit-interface qualifier (16-1) ----------

_IDENTIFIER = r"[^\W\d]\w*"
OLD_QUALIFIER = re.compile(r"(?:@?" + _IDENTIFIER + r"\s*(?:<[^()<>]*(?:<[^()<>]*>[^()<>]*)*>)?\s*(?:\.|::)\s*){1,64}$")


def _old_unqualified_part(text):
    return OLD_QUALIFIER.sub("", text)


def test_the_qualifier_scan_strips_what_the_old_pattern_stripped():
    """Every string of the qualifier's characters up to five long, digit-led words included. Mutant: the ID start
    taken at the run start, @ taken after a digit, the 64 cap off, :: read as one colon"""
    from headrace.csharp_syntax import _qualifier_start
    for text in _strings("a1._:< >@(²", 5):
        assert text[:_qualifier_start(text)] == _old_unqualified_part(text), repr(text)


@pytest.mark.parametrize("text", [
    "int IFoo.", "int global::N.I<T>.", "void A<B<C>>.", "void A<B<C<D>>>.", "x 12abc.", "@class.", "a @b.",
    "int " + "a." * 64, "int " + "a." * 65, "int " + "ab." * 65, "Dictionary<string, List<int>> IDict<K, V>.",
    "int a\n.\tb .", "int a<(b)>.", "int a< b >  .  ", "int a.b::c.", "int a:::", "int ²a.", "x.y\n",
])
def test_the_qualifier_scan_strips_what_the_old_pattern_stripped_on_longer_heads(text):
    from headrace.csharp_syntax import _qualifier_start
    assert text[:_qualifier_start(text)] == _old_unqualified_part(text)


def test_the_qualifier_scan_reads_a_long_identifier_linearly():
    """16-1's head, `int aaaa…a].Foo`: the old pattern read the identifier from each of its characters. Mutant: the
    scan restarted at each character of the run"""
    from headrace.csharp_syntax import _qualifier_start
    small, large, linear = grows_linearly(_qualifier_start, lambda n: "int " + "a" * n + "].")
    assert linear, (small, large)
    small, large, linear = grows_linearly(_qualifier_start, lambda n: "int " + "a." * n)
    assert linear, (small, large)


def test_a_member_head_with_a_long_identifier_is_still_read():
    """The member is still recorded or refused as before (the walk's own reading)"""
    from headrace.csharp_syntax import _unqualified
    assert _unqualified("int IFoo.", True) == "int"
    assert _unqualified("int " + "a" * 3000 + "].", True) is None
    assert _unqualified("x.", False) is None and _unqualified("int", True) == "int"


# ---------- the baseline: a duplicate-body subject (C05b-1) ----------

OLD_NAMED_PARTNER = re.compile(r"(function '.+?') = '.+?' in .+", re.DOTALL)


def _old_body_subject(subject):
    match = OLD_NAMED_PARTNER.fullmatch(subject)
    return match[1] if match else subject


def test_the_body_subject_is_what_the_old_pattern_read():
    """Every tail of `function '` over the pattern's characters up to seven long, and other heads. Mutant: group 1 or
    group 2 allowed empty, the last ` in ` allowed at the very end"""
    from headrace.baseline_file import body_subject
    for tail in _strings("' =inx\n", 7):
        for subject in ("function '" + tail, "function " + tail, tail):
            assert body_subject(subject) == _old_body_subject(subject), repr(subject)
    for subject in ("function 'f' = '' in p", "function '' = 'g' in p", "function 'f' = 'g' in ", "function 'f' = 'g' in p",
                    "function 'f' = 'g' = 'h' in p", "function 'f' = ' in p' in q"):
        assert body_subject(subject) == _old_body_subject(subject), repr(subject)


def test_the_body_subject_reads_a_long_subject_linearly():
    """C05b-1's subject, `function '` and many `' = '`: the old pattern was quadratic. Mutant: the old regex back (it
    reads nothing through the string's methods)"""
    from headrace.baseline_file import body_subject
    small, large, linear = grows_linearly(body_subject, lambda n: "function '" + "' = '" * n)
    assert linear, (small, large)
    small, large, linear = grows_linearly(body_subject, lambda n: "function 'f' = '" + "x' in " * n)
    assert linear, (small, large)


# ---------- C#: a string literal opening in an interpolation hole (N-7) ----------

OLD_CS_STRING_START = re.compile(r'(\$*)(@?)(\$*)("+)')


def _old_opening(code, j):
    match = OLD_CS_STRING_START.match(code, j)
    if match is None or not match.group(4):
        return None
    return len(match.group(1)) + len(match.group(3)), len(match.group(4)), bool(match.group(2)), match.end()


def test_the_string_opening_scan_reads_what_the_old_pattern_read():
    """Every string of $, @, quote and x up to seven long, from every position. Mutant: the $ after @ not counted"""
    from headrace.masking_csharp import _cs_string_opening
    for code in _strings('$@"x', 7):
        for j in range(len(code)):
            assert _cs_string_opening(code, j) == _old_opening(code, j), (code, j)


def test_a_hole_masks_as_before(monkeypatch):
    """The masking of a hole over $, @, quotes and braces up to five long is the old one (the old pattern and the old
    step of one character put back as the oracle). Mutant: the run of $ skipped past an @"""
    from headrace import masking_csharp
    from headrace.source_masking import mask_source
    bodies = list(_strings('$@"x{}', 5)) + ['@$@"{x}"', '@$$@"{x}" x', '$@$"{x}"', '@@$"{x}"', '@$"""{x}"""',
                                                      '@$@"{"}"} z "']
    codes = ['class A { string s = $"{' + body + '}"; }\n' for body in bodies]
    new = [mask_source(code, "csharp") for code in codes]
    monkeypatch.setattr(masking_csharp, "_cs_string_opening", _old_opening)
    monkeypatch.setattr(masking_csharp, "_past_dollars", lambda code, j: j + 1)
    assert [mask_source(code, "csharp") for code in codes] == new


def test_a_run_of_dollars_in_a_hole_is_read_linearly(monkeypatch):
    """N-7: `$"{` and a run of $ was cubic (each $ of the run tried the opening over the rest of the run). The
    characters the opening scan reads grow linearly. Mutant: one character stepped after a failed opening"""
    from headrace import masking_csharp
    from headrace.source_masking import mask_source
    read = []
    real = masking_csharp._cs_string_opening

    def counted(code, j):
        found = real(code, j)
        end = j
        while end < len(code) and code[end] in "$@":
            end += 1
        read.append(end - j + 1)
        return found
    monkeypatch.setattr(masking_csharp, "_cs_string_opening", counted)

    def total(n):
        read.clear()
        mask_source('class A { string s = $"{' + "$" * n + 'x}"; }\n', "csharp")
        return sum(read)
    small, large = total(200), total(800)
    assert 0 < large <= 6 * small, (small, large)


# ---------- PHP: the function_exists guard (N-8) ----------

_GUARD_CONJUNCT = r"(?:[^()&|;{}]|\([^();{}]*\))*"
OLD_GUARD = re.compile(r"(?ai:if)\s*\(\s*(?:" + _GUARD_CONJUNCT + r"&&)*\s*!\s*\\?(?ai:function_exists)\s*\(\s*"
                       r"(?:((?ai:__NAMESPACE__))\s*\.\s*)?(['\"])([^'\"\n]*)\2\s*\)\s*(?:&&" + _GUARD_CONJUNCT
                       + r")*\)\s*([{:]?)")


def _guard_reading(pattern, text):
    match = pattern.match(text)
    return None if match is None else (match.span(), match.groups())


def test_the_guard_pattern_reads_what_the_old_one_read():
    """Conditions over blanks, words, &&, ! and parentheses before and after the call. Mutant: the old leading blanks
    back"""
    from headrace.php_guards import _GUARD
    tails = ["", " ", "{", " :", ";", "&&x){", " && b ) {"]
    for before in _strings(" a&!()", 5):
        for after in tails:
            for text in ("if(" + before + "!function_exists('f')" + after + ")" + after,
                         "if (" + before + "! \\function_exists( __NAMESPACE__ . 'g' )" + after):
                assert _guard_reading(_GUARD, text) == _guard_reading(OLD_GUARD, text), repr(text)


def test_the_guard_pattern_has_no_competing_repetitions():
    """N-8: blanks after `if (` (a masked comment) were split between three repetitions"""
    from headrace.php_guards import _GUARD
    assert competing(OLD_GUARD) and not competing(_GUARD)


# ---------- MSBuild: the EndsWith condition (N-9) ----------

OLD_ENDS_WITH = re.compile(r"\s*(!)?\s*\$\(\s*MSBuildProjectName\s*\.\s*EndsWith\s*\(\s*'([^']*)'\s*\)\s*\)\s*")


def test_the_ends_with_pattern_reads_what_the_old_one_read():
    """Mutant: the old pair of blank runs around the ! back"""
    from headrace.msbuild import _ENDS_WITH
    for before in _strings(" !\ta$", 6):
        for after in ("", " ", " x", "\n"):
            for inner in ("$(MSBuildProjectName.EndsWith('x'))", "$( MSBuildProjectName . EndsWith ( '' ) )"):
                text = before + inner + after
                old, new = OLD_ENDS_WITH.fullmatch(text), _ENDS_WITH.fullmatch(text)
                assert (old and old.groups()) == (new and new.groups()), repr(text)
    assert competing(OLD_ENDS_WITH) and not competing(_ENDS_WITH)


# ---------- the MCP explanation of a duplicate: the files' suffixes (C01-4) ----------

OLD_FILE_SUFFIX = re.compile(r"[^\s,:'\"()]+(\.[A-Za-z+]+)(?=[\s,)]|$)")


def test_the_suffix_scan_finds_what_the_old_pattern_found():
    """Mutant: a run that starts with its dot counted, a suffix before : counted"""
    from headrace.tools.explain_tools import _file_suffixes
    for text in _strings("a.+ ,:()\"1\n\x1c", 5):
        assert _file_suffixes(text) == [match.group(1) for match in OLD_FILE_SUFFIX.finditer(text)], repr(text)


def test_the_suffix_scan_reads_a_long_token_linearly():
    from headrace.tools.explain_tools import _file_suffixes
    small, large, linear = grows_linearly(_file_suffixes, lambda n: "a" * n)
    assert linear, (small, large)
    small, large, linear = grows_linearly(_file_suffixes, lambda n: "a." * n + ":")
    assert linear, (small, large)


# ---------- init: fastapi in a manifest (C06-5) ----------

_SPEC_END = r"""(\[[^\]]*\])?\s*(?=["'=<>!~;,@]|\s|$)"""
OLD_IN_PYPROJECT = re.compile(r"""["']fastapi""" + _SPEC_END + r"""|^\s*fastapi\s*=""", re.IGNORECASE | re.MULTILINE)
OLD_IN_REQUIREMENTS = re.compile(r"^\s*fastapi" + _SPEC_END, re.IGNORECASE | re.MULTILINE)


def test_the_fastapi_scan_finds_what_the_old_patterns_found():
    """Mutant: the extras read up to the line end only, a requirement found after text on its line"""
    from headrace.rule_templates_frameworks import _names_fastapi
    tokens = ['"fastapi', "fastapi", " ", "\n", "[", "]", "=", "x", "'FastAPI", "faſtapi"]
    for text in _strings_of(tokens, 4):
        assert _names_fastapi(text, True) == bool(OLD_IN_PYPROJECT.search(text)), repr(text)
        assert _names_fastapi(text, False) == bool(OLD_IN_REQUIREMENTS.search(text)), repr(text)


def _strings_of(tokens, longest):
    for length in range(longest + 1):
        for letters in itertools.product(tokens, repeat=length):
            yield "".join(letters)


def test_the_fastapi_scan_reads_linearly():
    """C06-5: every `"fastapi[` without a `]` read to the end; and blank lines before a line start read again from
    each line"""
    from headrace.rule_templates_frameworks import _names_fastapi
    for make in (lambda n: '"fastapi[' * n, lambda n: "\n" * n + "fastapi", lambda n: " \n" * n + "fastapix"):
        for pyproject in (True, False):
            small, large, linear = grows_linearly(_names_fastapi, make, pyproject)
            assert linear, (small, large)


# ---------- C++ naming: the line of a namespace (C07-10) ----------

def _old_namespace_line(code, segment):
    found = re.search(r"\bnamespace\b[^{;]*?\b" + re.escape(segment) + r"\b", code)
    return code.count("\n", 0, found.start()) + 1 if found else 1


def test_the_namespace_line_is_the_old_one():
    """Mutant: a word after a { counted for the namespace before it, the first namespace of a head not taken"""
    from headrace.checkers.naming_languages import symbols_namespace_line
    tokens = ["namespace", " ", "a", "b", "{", ";", "\n", "ab", "namespacex"]
    for code in _strings_of(tokens, 5):
        for segment in ("a", "b", "ab", "namespace"):
            assert symbols_namespace_line(code, segment) == _old_namespace_line(code, segment), (code, segment)


def test_the_namespace_lines_of_a_file_are_read_once(monkeypatch):
    """C07-10: each finding searched the file from its start. The file's namespace heads are read once for all its
    findings, and a finding reads no more of the file. Mutant: the index built per finding"""
    from headrace.checkers import naming_languages
    from headrace.checkers.naming import NamingChecker
    calls = []
    real = naming_languages._namespace_lines
    monkeypatch.setattr(naming_languages, "_namespace_lines", lambda code: calls.append(len(code)) or real(code))
    code = "".join(f"namespace Bad{i} {{\n" for i in range(40)) + "}\n" * 40
    found = [v for v in NamingChecker({}, "cpp").check(code, "src/a.cc") if "namespace name" in v.message]
    assert len(found) == 40 and [v.line for v in found[:3]] == [1, 2, 3]
    assert calls == [len(code)]
    assert steps_of(naming_languages.symbols_namespace_line, code, "Bad7", real(code)) == 0


# ---------- Swift dangerous calls: an assignment left open at a line end (C09-13) ----------

OLD_OPEN_ASSIGNMENT = re.compile(r"(?<![=!<>])=\s*$")


def test_the_open_assignment_is_the_old_one():
    """Mutant: the character before the = read inside the statement only"""
    from headrace.checkers.dangerous_calls.swift import _ends_open
    for text in _strings("=! \na<>", 6):
        for low in range(min(len(text), 3) + 1):
            assert bool(_ends_open(text, low, len(text))) == bool(OLD_OPEN_ASSIGNMENT.search(text, low)), (text, low)


def test_a_statement_open_over_many_lines_is_read_once(monkeypatch):
    """C09-13: `q =` and blank lines re-read the statement from its start at each line"""
    from headrace.checkers.dangerous_calls import swift
    from headrace.checkers.patterns import ForbiddenPatternChecker
    read = []
    real = swift._ends_open

    def counted(masked, low, stop):
        read.append(stop - low)
        return real(masked, low, stop)
    monkeypatch.setattr(swift, "_ends_open", counted)
    checker = ForbiddenPatternChecker({"dangerous_calls": True})

    def total(n):
        read.clear()
        checker.check("import Foundation\nlet p = Process()\nq =" + "\n" * n + "1\n", "swift", file_path="a.swift")
        return sum(read)
    small, large = total(200), total(800)
    assert 0 < large <= 6 * small, (small, large)


# ---------- C# dangerous calls: a string literal operand (C09-23) ----------

OLD_CSHARP_LITERAL = re.compile(r'(?:@|\$+@?|@\$+)?"+[^"]*"+|\'[^\']*\'')


def test_the_literal_scan_is_the_old_pattern():
    from headrace.checkers.dangerous_calls.csharp_values import _csharp_literal
    for text in _strings("\"'$@x ", 7):
        assert _csharp_literal(text) == bool(OLD_CSHARP_LITERAL.fullmatch(text)), repr(text)


def test_the_literal_scan_reads_a_long_quote_run_linearly():
    from headrace.checkers.dangerous_calls.csharp_values import _csharp_literal
    small, large, linear = grows_linearly(_csharp_literal, lambda n: '"' * n + "x")
    assert linear, (small, large)


# ---------- C++ directives: block comments (14-13) ----------

OLD_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)


def test_the_comment_scan_blanks_what_the_old_pattern_blanked():
    from headrace.cpp_walk_directives import _without_block_comments
    for text in _strings("/*x\n", 8):
        assert _without_block_comments(text) == OLD_BLOCK_COMMENT.sub(" ", text), repr(text)


def test_the_comment_scan_reads_unclosed_openers_linearly():
    from headrace.cpp_walk_directives import _without_block_comments
    small, large, linear = grows_linearly(_without_block_comments, lambda n: "#define X " + "/* " * n)
    assert linear, (small, large)


# ---------- R documents: knitr's chunk opener (17-12) ----------

OLD_OPENER = re.compile(r"\s*\{([a-zA-Z0-9_]+)( *[ ,].*)?\}\s*$")


def test_the_opener_pattern_reads_what_the_old_one_read():
    """Mutant: the old run of blanks before [ ,] back"""
    from headrace.masking_r import _OPENER
    for text in _strings("{}r ,x\t", 6):
        old, new = OLD_OPENER.match(text), _OPENER.match(text)
        assert (old and (old.span(), old.groups())) == (new and (new.span(), new.groups())), repr(text)
    assert competing(OLD_OPENER) and not competing(_OPENER)


# ---------- C++ masking: #if 0 (17-15) ----------

_CPP_ZERO_LITERAL = (r"(?:0[xXbB])?0(?:'?0)*"
                     r"(?:[uU](?:ll|LL|[lLzZ]|wb|WB)?|(?:ll|LL|[lLzZ]|wb|WB)[uU]?)?")
OLD_CPP_IF_ZERO = re.compile(r"#[ \t]*if(?=[ \t(])[ \t]*((?:\([ \t]*)*)(?:" + _CPP_ZERO_LITERAL
                             + r"|false)[ \t]*((?:\)[ \t]*)*)(?:/\*(?:(?!\*/).)*\*/[ \t]*)*(?://.*|/\*(?!.*\*/).*)?\r?$")


def _old_if_zero(directive):
    match = OLD_CPP_IF_ZERO.match(directive)
    return match is not None and match.group(1).count("(") == match.group(2).count(")")


def test_if_zero_is_read_as_before():
    """Every tail of comments, blanks, parentheses and line ends up to six long after several heads. Mutant: a
    closed comment allowed over a line break, an open comment allowed when */ follows on its line"""
    from headrace.masking_cpp import _cpp_if_zero
    heads = ["#if 0", "#if (0", "# if false", "#if(0)", "#if 0u", "#if 1", "#if 0'0", "#ifdef 0"]
    for head in heads:
        for tail in _strings("/* x\n\r)", 6):
            assert _cpp_if_zero(head + tail) == _old_if_zero(head + tail), repr(head + tail)


def test_if_zero_reads_a_line_of_comments_linearly():
    """17-15: closed comments then text: the old tail tried an open comment from each of them"""
    from headrace.masking_cpp import _cpp_if_zero
    small, large, linear = grows_linearly(_cpp_if_zero, lambda n: "#if 0 " + "/**/ " * n + "x")
    assert linear, (small, large)


def test_a_scanned_string_counts_what_a_regex_does_not():
    """The counter itself: a regex run on a Scanned string reads nothing it can count"""
    assert steps_of(lambda text: re.search("b", text), "a" * 100) == 0
    assert steps_of(lambda text: text.find("b"), "a" * 100) == 100
    assert isinstance(Scanned("x"), str)


# ---------- the dangerous-call patterns the sweep flagged (N-10, branch repair/rd3) ----------
# Each was confirmed quadratic in the mode its caller runs it (a run of blanks split between two repetitions, or, for
# the Rust use declaration, between the blanks after `use` and its text); off by default, as every dangerous call is.

OLD_CPP_LEADING_NAME = re.compile(r"\s*[&*(]*\s*([A-Za-z_]\w*)")
OLD_RUST_LIST_START = re.compile(r"\s*&?\s*(?:vec\s*!\s*)?\[")
OLD_RUST_USE = r"(?<![\w:])use\s+([^;]{1,%d});"
_SWIFT_Q = r"(?:Foundation\s*\.\s*)?"
OLD_SWIFT_PROCESS = re.compile(
    r"(?<![\w.])(?:self\s*\.\s*)?([^\W\d]\w*)\s*(?::\s*" + _SWIFT_Q + r"Process\s*[?!]?\s*)?=\s*" + _SWIFT_Q
    + r"Process\s*(?:\.\s*init\s*)?\(\s*\)")
OLD_SWIFT_JS_CONTEXT = re.compile(
    r"(?<![\w.])(?:self\s*\.\s*)?([^\W\d]\w*)\s*(?::\s*JSContext\s*[?!]?\s*)?=\s*JSContext\s*\(")


def _matched(pattern, text, pos=0):
    match = pattern.match(text, pos)
    return None if match is None else (match.span(), match.groups())


def _found(pattern, text):
    return [(match.span(), match.groups()) for match in pattern.finditer(text)]


def test_the_cpp_leading_name_is_the_old_one():
    """Mutant: the old pair of blank runs around the &, * and ( back"""
    from headrace.checkers.dangerous_calls.cpp_values import _CPP_LEADING_NAME
    for text in _strings(" &*(a1_\t", 6):
        assert _matched(_CPP_LEADING_NAME, text) == _matched(OLD_CPP_LEADING_NAME, text), repr(text)
    assert competing(OLD_CPP_LEADING_NAME) and not competing(_CPP_LEADING_NAME)


def test_the_rust_list_start_is_the_old_one():
    """Mutant: the old pair of blank runs around the & back"""
    from headrace.checkers.dangerous_calls.rust import _RUST_LIST_START
    pieces = [" ", "&", "vec", "!", "[", "x", "\n"]
    for count in range(6):
        for chosen in itertools.product(pieces, repeat=count):
            text = "".join(chosen)
            assert _matched(_RUST_LIST_START, text) == _matched(OLD_RUST_LIST_START, text), repr(text)
    assert competing(OLD_RUST_LIST_START) and not competing(_RUST_LIST_START)


@pytest.mark.parametrize("name, old", [("_SWIFT_PROCESS", OLD_SWIFT_PROCESS),
                                       ("_SWIFT_JS_CONTEXT", OLD_SWIFT_JS_CONTEXT)])
def test_the_swift_constructions_are_the_old_ones(name, old):
    """Mutant: the old pair of blank runs around the ? or ! of the type back"""
    from headrace.checkers.dangerous_calls import swift
    new = getattr(swift, name)
    type_name = "Process" if name == "_SWIFT_PROCESS" else "JSContext"
    pieces = [" ", "p", ":", type_name, "?", "!", "=", "(", ")", ".init", "self.", "Foundation."]
    for count in range(6):
        for chosen in itertools.product(pieces, repeat=count):
            text = "".join(chosen)
            assert _found(new, text) == _found(old, text), repr(text)
    assert competing(old) and not competing(new)


def _old_use_lists(masked, longest):
    return [match.group(1) for match in re.finditer(OLD_RUST_USE % longest, masked)]


def test_the_use_declarations_are_the_old_ones(monkeypatch):
    """With the cap made 3 so that every case fits a small alphabet, then with the real cap on long cases. Mutant: the
    last blank before a `;` not taken as the text; the cap read as one more; a candidate inside a match read again"""
    from headrace.checkers.dangerous_calls import rust
    monkeypatch.setattr(rust, "_RUST_USE_LONGEST", 3)
    for text in _strings("use; x:", 7):
        assert list(rust._rust_use_lists(text)) == _old_use_lists(text, 3), repr(text)
    for text in ("use  ;", "use ;", "a::use x;", "use a; use b;", "use use x;", "use\n\tx ;", "use    xyz;"):
        assert list(rust._rust_use_lists(text)) == _old_use_lists(text, 3), repr(text)
    monkeypatch.setattr(rust, "_RUST_USE_LONGEST", 4000)
    for text in ("use " + "a" * 4000 + ";", "use " + "a" * 4001 + ";", "use" + " " * 5000 + "x;",
                 "use" + " " * 5000 + ";", "use std::process::Command;\nfn f() { use a::{b, c}; }"):
        assert list(rust._rust_use_lists(text)) == _old_use_lists(text, 4000), repr(text[:20])


@pytest.mark.parametrize("make", [lambda n: "use" + " " * n + "x", lambda n: "use x " * n],
                         ids=["blanks", "declarations"])
def test_the_use_declarations_are_read_linearly(make):
    """N-10: `use` and a run of blanks with no `;`: the blanks were split between `\\s+` and the text, each split read
    up to the cap"""
    from headrace.checkers.dangerous_calls.rust import _rust_bindings
    small, large, linear = grows_linearly(_rust_bindings, make)
    assert linear, (small, large)


# ---------- found on branch repair/rd3: the sweep's search-mode flags read at their callers, a sweep of every pattern
# of the package for two repetitions that compete for a blank (tests/_regex_shape.py), and a sweep of the patterns
# built inside functions. Each was confirmed quadratic in its caller's mode by a probe at two sizes. ----------

OLD_SWIFT_EVALUATE_SCRIPT = re.compile(
    r"(?:(?<![\w.])JSContext\s*\(\s*\)|(?<![\w])([^\W\d]\w*))\s*[?!]?\s*\.\s*evaluateScript\s*\(")
OLD_R_EMPTY = re.compile(r"\s*(?:(?:base::)?character\s*\(\s*0?\s*\)|NULL)\s*")
OLD_EXTENSION = re.compile(r"extension\s*(?:<[^(]*>)?\s*\(")
OLD_ATTRIBUTE_START = re.compile(r"#\s*(!?)\s*\[")
OLD_SHELL_COMMAND_FLAG = re.compile(r"-[A-Za-z]*c[A-Za-z]*\Z")
OLD_WARNING_ID = re.compile(r"[A-Za-z]+\d+")
OLD_PHP_CONSTANT_NAME = re.compile(r"([A-Za-z_]\w*)\s*$")
OLD_CSHARP_CONSTANT_NAME = re.compile(r"@?([^\W\d]\w*)\s*$")
OLD_R_DIRECTIVE = re.compile(r"([A-Za-z_.][A-Za-z0-9_.]*)\s*\(")


def _old_operator_text():
    from headrace.cpp_walk_functions import _OPERATORS
    return re.compile(r"\s*(" + "|".join(re.escape(op).replace(r"\[\]", r"\s*\[\s*\]") for op in _OPERATORS)
                      + r'|""\s*[^\W\d]\w*)')


def test_the_evaluate_script_pattern_is_the_old_one():
    """Mutant: the old pair of blank runs around the ? or ! back"""
    from headrace.checkers.dangerous_calls.swift import _SWIFT_EVALUATE_SCRIPT
    pieces = [" ", "c", "?", "!", ".", "evaluateScript", "(", ")", "JSContext", "x."]
    for count in range(6):
        for chosen in itertools.product(pieces, repeat=count):
            text = "".join(chosen)
            assert _found(_SWIFT_EVALUATE_SCRIPT, text) == _found(OLD_SWIFT_EVALUATE_SCRIPT, text), repr(text)
    assert competing(OLD_SWIFT_EVALUATE_SCRIPT) and not competing(_SWIFT_EVALUATE_SCRIPT)


def test_the_process_member_pattern_has_no_competing_blanks():
    """The pattern _swift_processes builds for each variable a Process is assigned to (built inside the function).
    Mutant: the old pair of blank runs around the ? or ! back"""
    import inspect
    from headrace.checkers.dangerous_calls import swift
    source = inspect.getsource(swift._SwiftCalls._swift_processes)
    built = re.search(r're\.compile\(r"(.*?)" \+ name \+\s*r"(.*?)"\)', source, re.S)
    assert built is not None
    new = built.group(1) + "p" + built.group(2)
    old = r"\s*(?:self\s*\.\s*)?p\s*[?!]?\s*\.\s*(launchPath|executableURL|arguments)\s*=(?!=)"
    for count in range(6):
        for chosen in itertools.product([" ", "p", "?", "!", ".", "self.", "arguments", "=", "=="], repeat=count):
            text = "".join(chosen)
            assert _matched(re.compile(new), text) == _matched(re.compile(old), text), repr(text)
    assert competing(old) and not competing(new)


def test_the_r_empty_value_is_the_old_one():
    from headrace.checkers.dangerous_calls.r import _R_EMPTY
    pieces = [" ", "character", "base::", "(", "0", ")", "NULL", "x"]
    for count in range(6):
        for chosen in itertools.product(pieces, repeat=count):
            text = "".join(chosen)
            assert bool(_R_EMPTY.fullmatch(text)) == bool(OLD_R_EMPTY.fullmatch(text)), repr(text)
    assert competing(OLD_R_EMPTY) and not competing(_R_EMPTY)


def test_the_operator_text_is_the_old_one():
    """The text after `operator`: blanks, then an operator. Mutant: operator [] with blanks of its own before the ["""
    from headrace.cpp_walk_functions import _OPERATOR_TEXT
    old = _old_operator_text()
    for text in _strings(" []()<=>new*\"x", 4):
        assert _matched(_OPERATOR_TEXT, text) is None and _matched(old, text) is None \
            or (_matched(_OPERATOR_TEXT, text)[0], re.sub(r"\s+", "", _OPERATOR_TEXT.match(text).group(1))) \
            == (_matched(old, text)[0], re.sub(r"\s+", "", old.match(text).group(1))), repr(text)
    assert competing(old) and not competing(_OPERATOR_TEXT)


def test_the_extension_head_is_the_old_one():
    from headrace.csharp_walk import _EXTENSION
    pieces = [" ", "extension", "<", ">", "T", "(", "x"]
    for count in range(6):
        for chosen in itertools.product(pieces, repeat=count):
            text = "".join(chosen)
            assert _matched(_EXTENSION, text) == _matched(OLD_EXTENSION, text), repr(text)
    assert competing(OLD_EXTENSION) and not competing(_EXTENSION)


def test_the_rust_attribute_start_is_the_old_one():
    """Group 1 stays the ! or the empty string. Mutant: the blanks after the ! read without one"""
    from headrace.rust_walk import _ATTRIBUTE_START
    for text in _strings(" #![x\n", 6):
        for position in range(len(text) + 1):
            assert _matched(_ATTRIBUTE_START, text, position) == _matched(OLD_ATTRIBUTE_START, text, position), \
                repr(text)
    assert competing(OLD_ATTRIBUTE_START) and not competing(_ATTRIBUTE_START)


def test_the_shell_command_flag_is_the_old_one():
    """Only whether it matches is read. Mutant: a flag without c taken"""
    from headrace.checkers.dangerous_calls.cpp import _CPP_SHELL_COMMAND_FLAG
    for text in _strings("-ca1", 6):
        assert bool(_CPP_SHELL_COMMAND_FLAG.match(text)) == bool(OLD_SHELL_COMMAND_FLAG.match(text)), repr(text)
    assert competing(OLD_SHELL_COMMAND_FLAG) and not competing(_CPP_SHELL_COMMAND_FLAG)


@pytest.mark.parametrize("module, name, old, run, alphabet", [
    ("csharp_suppressions", "_WARNING_ID", OLD_WARNING_ID, lambda p, t: p.findall(t), "ab1 é"),
    ("php_walk", "_CONSTANT_NAME", OLD_PHP_CONSTANT_NAME,
     lambda p, t: [(m.start(1), m.group(1)) for m in [p.search(t, 0, len(t))] if m], "a1_ é²-\n"),
    ("csharp_walk", "_CONSTANT_NAME", OLD_CSHARP_CONSTANT_NAME,
     lambda p, t: [(m.start(1), m.group(1)) for m in [p.search(t, 0, len(t))] if m], "a1_ @é²-\n"),
    ("r_manifests", "_DIRECTIVE", OLD_R_DIRECTIVE,
     lambda p, t: [(m.end(), m.group(1)) for m in [p.search(t, 0)] if m], "a1_. (x"),
], ids=["warning-id", "php-constant", "csharp-constant", "r-directive"])
def test_a_pattern_searched_from_each_position_finds_what_the_old_one_found(module, name, old, run, alphabet):
    """The patterns a caller searches (or finds all of) whose match could start at every character of a long run of
    word characters and read the run to its end each time: they now start where a run starts. The same matches as
    before; and no match starts inside a run (what made each search quadratic in the run). Mutant: the lookbehind
    dropped"""
    import importlib
    new = getattr(importlib.import_module("headrace." + module), name)
    for text in _strings(alphabet, 6):
        assert run(new, text) == run(old, text), repr(text)
    assert old.match("ab1(", 1) is not None or old.match("ab1", 1) is not None
    assert new.match("ab1(", 1) is None and new.match("ab1", 1) is None


def test_the_r_tokens_are_the_old_ones():
    """The R reader's tokens: blanks that end a range now end it in one match (kind end, not a token). Mutant: the
    end alternative dropped, or the reader keeping it as a token"""
    from headrace.r_records import _TOKEN
    old = re.compile(_TOKEN.pattern.replace("\n|(?P<end>\\Z)", ""), re.X)
    assert "end" not in old.groupindex
    for text in _strings(" a\n\"(1%", 5):
        for end in range(len(text) + 1):
            found = [(m.lastgroup, m.group(m.lastgroup), m.start(m.lastgroup))
                     for m in _TOKEN.finditer(text, 0, end) if m.lastgroup != "end"]
            assert found == [(m.lastgroup, m.group(m.lastgroup), m.start(m.lastgroup))
                             for m in old.finditer(text, 0, end)], repr(text[:end])
    assert old.match("x   ", 1) is None and _TOKEN.match("x   ", 1).lastgroup == "end"


def test_the_csharp_static_calls_have_no_competing_blanks(monkeypatch):
    """The patterns _CsharpUses.calls builds (inside the function) for a class's static calls, qualified and bare: the
    blanks before the type arguments are read only with them. The calls found are those of the old patterns. Mutant:
    the old `\\s*` + type arguments + `\\s*` back"""
    from types import SimpleNamespace
    from headrace.checkers.dangerous_calls import csharp
    built = []
    finditer = re.finditer
    monkeypatch.setattr(csharp.re, "finditer", lambda pattern, text: built.append(pattern) or finditer(pattern, text))
    names = SimpleNamespace(patterns={"Process": csharp._CSHARP_NOT_AFTER + r"(?:Process)(?![\w@])"},
                            static_bound=lambda simple: True)

    def calls(text):
        built.clear()
        found = list(csharp._CsharpUses(text, text, {}, names).calls("Process", ["Start"]))
        return found, list(built)

    old_qualified = names.patterns["Process"] + r"\s*\.\s*(Start)\s*" + csharp._CSHARP_TYPE_ARGUMENTS + r"\s*\("
    old_bare = csharp._CSHARP_NOT_AFTER + r"(Start)\s*" + csharp._CSHARP_TYPE_ARGUMENTS + r"\s*\("
    for count in range(5):
        for chosen in itertools.product([" ", "Process", ".", "Start", "<", "T", ">", "(", "x"], repeat=count):
            text = "".join(chosen)
            found, patterns = calls(text)
            old = [(m.start(), m.group(1), m.end() - 1) for m in finditer(old_qualified, text)]
            old += [(m.start(), m.group(1), m.end() - 1) for m in finditer(old_bare, text)
                    if not csharp._csharp_declares(text, m.start())]
            assert found == old, repr(text)
    assert len(patterns) == 2 and not any(competing(pattern) for pattern in patterns), patterns
    assert competing(old_qualified) and competing(old_bare)


def test_a_program_stem_drops_its_version_as_before():
    """The second opinion's program stem (python3.12 -> python, built inside _stem): the trailing run of digits and
    dots, found from the start of the run, not from each of its characters. Mutant: the lookbehind dropped"""
    import inspect
    from headrace import core_second_opinion_closed as closed
    for text in _strings("p1.\n/", 6):
        old = re.sub(r"[\d.]+$", "", re.sub(r"\.exe$", "", re.split(r"[\\/]", text)[-1].lower()))
        assert closed._stem(text) == old, repr(text)
    built = re.findall(r're\.sub\(r"(\S+?)", ""', inspect.getsource(closed._stem))
    assert built and not re.compile(built[-1]).match("11.1", 1), built
