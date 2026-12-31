"""What the C++ recognizer (cpp_symbols.py) gives tree-sitter: the functions it measures (design 2.10, R38), the
names of function-like macros, and the pre-parse rewrite that blanks macro words (item 21). Split out of
cpp_symbols.py unchanged; cpp_symbols re-exports every name."""

import re
from typing import Dict, Iterable, List, Optional, Tuple

from .source_masking import mask_source
from .cpp_records import CppFunction
from .cpp_gates import _matches


_ALL_CAPS = re.compile(r"[A-Z][A-Z0-9_]*")
# A function-like macro whose argument list may be followed by another ( (real-repos 2): an all-caps identifier of two
# or more characters (a one-letter T(min)() is a type) or a SAL annotation (_Success_(...))
_MACRO_CALL = re.compile(r"[A-Z][A-Z0-9_]+|_[A-Z][A-Za-z0-9_]*_")


# ---------- the functions tree-sitter measures (design 2.10, R38) ----------

def is_macro_call_name(name: str) -> bool:
    """Whether name, followed by an argument list and then a parameter list, is a function-like macro that makes a
    function's name (all-caps, or a SAL-like _X_), as the recognizer reads MACRO(x)(...)"""
    return _MACRO_CALL.fullmatch(name) is not None


def macro_name_text(text: str) -> str:
    """The name of a function whose name a macro makes, from the macro call's text as written
    (ABSL_INTERNAL_C_SYMBOL(\n    AbslFoo) -> ABSL_INTERNAL_C_SYMBOL(AbslFoo)): whitespace collapsed to one space,
    none next to a parenthesis; the recognizer and the tree-sitter records name such a function alike"""
    return re.sub(r" ?([()]) ?", r"\1", " ".join(text.split()))


def measured_functions(functions: Iterable[CppFunction]) -> List[Tuple[str, int, str]]:
    """(key, line, name) for each function of the recognizer that tree-sitter measures: every kind with a body but a
    section (a section counts toward its test), in source order. The key is what the tree-sitter record of the
    function is named after on the name's line: the name, or for a test its head's macro (TEST), since the rewritten
    head (rewrite_test_heads) reads as a function named by its macro, or for a later test head on the same line the
    name the rewrite gives it (later_head_name, item 19); a test's length is reported under name (Suite.Name)"""
    measured: List[Tuple[str, int, str]] = []
    heads_on_line: Dict[int, int] = {}
    for function in functions:
        if not function.has_body or function.kind == "section":
            continue
        key = function.name
        if function.kind == "test":
            index = heads_on_line.get(function.line, 0)
            heads_on_line[function.line] = index + 1
            key = later_head_name(function.macro, index)
        measured.append((key, function.line, function.name))
    return measured


def later_head_name(macro: str, index: int) -> str:
    """The name a test head with the given macro reads as when it is the index-th head on its line (from 0): the
    macro for the first, else _T followed by index, zero-padded to the macro's length (_T01 for a second TEST,
    _T0001 for a second TEST_F), so every byte offset holds; the macro when index does not fit"""
    digits = len(macro) - 2
    if index == 0 or digits < 1 or len(str(index)) > digits:
        return macro
    return "_T" + str(index).zfill(digits)


# ---------- the pre-parse rewrites (design 2.10; wired by the tree-sitter cluster) ----------

_MACRO_LINE = re.compile(r"^[ \t]*([A-Z][A-Z0-9_]{2,})[ \t]*$", re.MULTILINE)
_MACRO_WORD = re.compile(r"(?<![\w:.>])[A-Z][A-Z0-9]*_[A-Z0-9_]+(?=[ \t]+[A-Za-z_~])")
_SAL = re.compile(r"(?<![\w:.>])_[A-Z][A-Za-z0-9_]*_(?:\([^()\n]*(?:\([^()\n]*\)[^()\n]*)*\))?(?=\s+[A-Za-z_~*&])")
# Item 21: a run of upper-case words holding _ (each with one optional balanced argument list) in a function's tail
# (review round 1 H2: the maximal runs are found once, the argument list bounded at 512 characters, and what
# precedes and follows each run is tested afterwards, so the blanking is linear)
_TAIL_RUN = re.compile(r"(?<!\w)(?:[A-Z][A-Z0-9]*_[A-Z0-9_]*\b(?:[ \t]*\([^();{}]{0,512}\))?\s*)+")
_TAIL_KEYWORD = re.compile(r"(?:\b(?:noexcept|override|const)|\bconst[ \t]*&&?|\)[ \t]*&&?)\Z")
_WIN32_WORDS = re.compile(r"\b(?:WINAPI|APIENTRY|CALLBACK|NTAPI|CONST|STDMETHODCALLTYPE|STDAPI)\b")


def _decode(source: bytes) -> str:
    return source.decode("utf-8", "surrogateescape")


def _encode(text: str) -> bytes:
    return text.encode("utf-8", "surrogateescape")


def _blank_spans(text: str, spans: Iterable[Tuple[int, int]]) -> str:
    out: List[str] = []
    last = 0
    for start, end in sorted(spans):
        if start < last:
            start = last
        if end <= start:
            continue
        out.append(text[last:start])
        out.append("".join(ch if ch == "\n" else " " * len(_encode(ch)) for ch in text[start:end]))
        last = end
    out.append(text[last:])
    return "".join(out)


_NOT_PARAMETERS = frozenset({"if", "while", "for", "switch", "return", "catch", "sizeof", "alignof", "decltype",
                             "typeid", "case", "and", "or", "not", "throw", "co_return", "co_await", "co_yield"})


def _closes_parameters(masked: str, opening: Optional[int]) -> bool:
    """Whether the ( at opening (None when unbalanced) can open a parameter list or a noexcept(...): it follows a name
    other than a statement keyword or an all-caps macro name, or a >, ] or ) (a template, a lambda, operator()); a
    cast's, a condition's or a macro call's ( follows something else"""
    if opening is None:
        return False
    k = opening - 1
    while k >= 0 and masked[k] in " \t\r\n":
        k -= 1
    if k < 0:
        return False
    if masked[k] in ">])":
        return True
    end = k + 1
    while k >= 0 and (masked[k].isalnum() or masked[k] == "_"):
        k -= 1
    name = masked[k + 1:end]
    return bool(name) and name not in _NOT_PARAMETERS and not _ALL_CAPS.fullmatch(name)


def _tail_runs(masked: str) -> List[Tuple[int, int, int]]:
    """The tail-macro runs of item 21, each as (start, end, offset of the ) before it or -1): a maximal run of
    _TAIL_RUN preceded (whitespace between) by a ), noexcept, override, const, const& or const&& and followed by {,
    ;, = (not ==) or : (not ::), or preceded by a ref-qualifier & or && after a ) and followed by {. One pass: each
    run is found once and only the few characters around it are read"""
    runs: List[Tuple[int, int, int]] = []
    for found in _TAIL_RUN.finditer(masked):
        start, end = found.span()
        following = masked[end:end + 2]
        if not following:
            continue
        terminated = following[0] in "{;" or following[0] == "=" and following[1:] != "=" \
            or following[0] == ":" and following[1:] != ":"
        if not terminated:
            continue
        k = start
        while k > 0 and masked[k - 1].isspace():
            k -= 1
        if k and masked[k - 1] == ")":
            runs.append((start, end, k - 1))
            continue
        before = _TAIL_KEYWORD.search(masked, max(0, k - 64), k)
        if before is None:
            continue
        text = before.group()
        if text[0] == ")":  # a ref-qualifier after a parameter list: only before {
            if following[0] == "{":
                runs.append((start, end, before.start()))
        else:
            runs.append((start, end, -1))
    return runs


def blank_macro_words(source: bytes) -> bytes:
    """The source with the macro words that keep a grammar from reading a declaration blanked to spaces, decided on
    the masked source (no string, comment or directive is touched) and applied to the raw bytes, every byte offset
    kept: (1) a line whose only token is an identifier matching [A-Z][A-Z0-9_]{2,} (ABSL_NAMESPACE_BEGIN); (2) an
    upper-case word holding _ followed on its line by whitespace and a letter, _ or ~ (FMT_CONSTEXPR int f(),
    GTEST_API_ Foo, SPDLOG_INLINE void; never one followed by (, ;, * or &, so x = MAX_SIZE * 2; stays); (3) SAL
    annotations _X_ with an optional balanced (...) followed by whitespace, line breaks included, and a name
    (_In_ LPCSTR p; _Success_(...) on a line of its own); (4) the whole words WINAPI, APIENTRY, CALLBACK, NTAPI,
    CONST, STDMETHODCALLTYPE and STDAPI; (5) tail macros (item 21): a run of upper-case words holding _, each with
    one optional balanced argument list of at most 512 characters (line breaks included), after the ) of a
    parameter list or noexcept(...), or after const, const&, const&&, noexcept or override, and before {, ;, = (not ==) or : (not ::)
    (ABSL_LOCKS_EXCLUDED(mu_) in int f() const ABSL_LOCKS_EXCLUDED(mu_) {), and after a ref-qualifier & or && that
    follows ) only before { (so return (a - b) & GENERATION_MASK; stays); a ) counts only when its ( follows a
    name other than a statement keyword or an all-caps macro name, or a >, ] or ), so a macro call, a cast ((ULONG)IMAGE_ORDINAL(x);) and a condition
    (if (x) ADD_FAILURE();) keep their words. Other words (BOOL, DWORD, HANDLE) are not
    touched."""
    text = _decode(source)
    masked = mask_source(text, "cpp")
    spans = [found.span(1) for found in _MACRO_LINE.finditer(masked)]
    spans += [found.span() for found in _MACRO_WORD.finditer(masked)]
    spans += [found.span() for found in _SAL.finditer(masked)]
    spans += [found.span() for found in _WIN32_WORDS.finditer(masked)]
    tails = _tail_runs(masked)
    if tails:
        openers = {close: opening for opening, close in _matches(masked).items()}
        spans += [(start, end) for start, end, close in tails
                  if close < 0 or _closes_parameters(masked, openers.get(close))]
    if not spans:
        return source
    return _encode(_blank_spans(text, spans))
