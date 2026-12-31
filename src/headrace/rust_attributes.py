"""
Rust attributes - the attributes written before a Rust item, as the Rust walk (rust_walk) reads them

What one attribute says (its name, the lints it allows or expects, whether its cfg names test, its #[path] value),
the cfg predicate of a module declaration, and the attributes of one item position taken together. An attribute is
read as rustc's lexer reads it (design K13, line L7; ledger 14-8, N-196): its structure (its name, its lists, its
predicate) from its text with the comments blanked (structure), and the value of a string literal in it through the
one decoder of Rust string literals (rust_string_value); the list of an allow or expect from its masked text.
Split out of rust_walk, which re-exports the names that moved (not those added since: rust_string_value, structure
and their helpers); it imports only rust_cfg and source_masking (the one lexer of Rust comments and strings).
"""
import re
from typing import Dict, Iterable, List, Optional, Tuple

from .rust_cfg import _cfg_names_test, cfg_requires_test
from .source_masking import mask_source

_CFG_SPACE = re.compile(r"\s*([(),=])\s*")
# A string literal of an attribute: a plain one ("...") or a raw one (r"...", r#"..."#)
_STRING_START = re.compile(r'(?<![\w])r#*"|"')
# The escapes of a Rust string literal that stand for one character (Rust reference, Tokens, String literals)
_ESCAPES = {"n": "\n", "r": "\r", "t": "\t", "\\": "\\", "0": "\0", "'": "'", '"': '"'}
_HEX = re.compile(r"x([0-7][0-9A-Fa-f])")
_UNICODE = re.compile(r"u\{((?:[0-9A-Fa-f]_*){1,6})\}")
# The whitespace a string continuation skips after its line break (Rust reference: U+0020, U+0009, U+000A, U+000D)
_CONTINUED = re.compile(r"[ \t\n\r]*")


def rust_string_value(text: str, start: int) -> Optional[Tuple[str, int]]:
    """The one decoder of a Rust string literal: (its value, the index after it) for the literal that starts at start
    ("..." with its escapes, or a raw r"..." / r#"..."# as written), None when none starts there. The escapes are the
    Rust reference's (Tokens, String literals): \\n \\r \\t \\\\ \\0 \\' \\", \\x00 to \\x7F,
    \\u{...} (one to six hex digits, a Unicode scalar value) and the string continuation (a backslash before a line
    break skips the break and the whitespace after it). An escape rustc refuses is kept as written (rustc refuses the
    file; the reader neither drops nor invents a character), and a literal that does not close runs to the end of
    text. Linear in the literal's length."""
    found = _STRING_START.match(text, start)
    if found is None:
        return None
    opening = found.group()
    if opening != '"':  # a raw string: no escapes, closed by a quote and as many # as it opened with
        closing = '"' + "#" * (len(opening) - 2)
        end = text.find(closing, found.end())
        if end < 0:
            return text[found.end():], len(text)
        return text[found.end():end], end + len(closing)
    out: List[str] = []
    index, n = found.end(), len(text)
    while index < n:
        char = text[index]
        if char == '"':
            return "".join(out), index + 1
        if char != "\\" or index + 1 >= n:
            out.append(char)
            index += 1
            continue
        index = _escape(text, index, out)
    return "".join(out), n


def _escape(text: str, index: int, out: List[str]) -> int:
    """Decode the escape at text[index] (a backslash, with a character after it) into out; the index after it"""
    following = text[index + 1]
    if following in _ESCAPES:
        out.append(_ESCAPES[following])
        return index + 2
    if following in ("\n", "\r"):  # a string continuation (a CR LF line break read as rustc reads it, as LF)
        return _CONTINUED.match(text, index + 2).end()
    escaped = _HEX.match(text, index + 1) or _UNICODE.match(text, index + 1)
    if escaped is not None:
        code = int(escaped.group(1).replace("_", ""), 16)
        if code <= 0x10FFFF and not 0xD800 <= code <= 0xDFFF:
            out.append(chr(code))
            return escaped.end()
    out.append("\\")  # an escape rustc refuses: kept as written
    return index + 1


def structure(text: str) -> str:
    """An attribute text (as written inside #[...]) as rustc's lexer reads its structure: every comment in it (line,
    block, nested) blanked, offsets kept; strings as written, their values read through rust_string_value"""
    if "/" not in text:  # no comment can open without a /
        return text
    comments: List[Tuple[int, int]] = []
    mask_source(text, "rust", comments=comments)
    if not comments:
        return text
    pieces, last = [], 0
    for start, end in comments:
        pieces.append(text[last:start])
        pieces.append("".join(char if char == "\n" else " " for char in text[start:end]))
        last = end
    pieces.append(text[last:])
    return "".join(pieces)


def _normalized_predicate(inner: str) -> str:
    """The text inside cfg(...) (its comments blanked) with its whitespace normalized and each string literal written
    back as the value rust_string_value decodes, quoted with only \\\\ and \\" escaped (so two predicates that
    rustc reads alike are written alike)"""
    pieces, index = [], 0
    for found in _STRING_START.finditer(inner):
        if found.start() < index:
            continue
        value, after = rust_string_value(inner, found.start())
        pieces.append(_CFG_SPACE.sub(r"\1", " ".join(inner[index:found.start()].split())))
        pieces.append('"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"')
        index = after
    pieces.append(_CFG_SPACE.sub(r"\1", " ".join(inner[index:].split())))
    return "".join(pieces)


def cfg_predicate(attributes: Iterable[str]) -> str:
    """The predicates of the #[cfg(...)] attributes among attributes (each as written inside #[...]), whitespace
    normalized, joined by ", " (the cfg of RustModule): an attribute that requires test (cfg_requires_test) adds
    nothing, and one that names test without requiring it adds its whole predicate (any(test,feature="x"); an any(...)
    with a test alternative holds in every test build, so it is exclusive of nothing, and a test conjunct of an
    all(...) always makes the attribute require test)"""
    predicates = []
    for text in attributes:
        name, _, is_test, _ = _attribute_info(text)
        read = structure(text)
        start, end = read.find("("), read.rfind(")")
        if name != "cfg" or start < 0 or end <= start or (is_test and cfg_requires_test(read)):
            continue
        predicate = _normalized_predicate(read[start + 1:end])
        if predicate:
            predicates.append(predicate)
    return ", ".join(predicates)


_ATTRIBUTE_NAME = re.compile(r"\s*([\w:]+)")
_LINT_LIST = re.compile(r"\b(?:allow|expect)\s*\(([^()]*)\)")
# The start of the value of #[path = "..."] (a plain or a raw string literal), read by rust_string_value
_PATH_VALUE = re.compile(r'^\s*path\s*=\s*(?=r#*"|")')
# The test attributes: test (#[test], and #[tokio::test], #[async_std::test] and the like by their last segment),
# rstest and test_case
_TEST_ATTRIBUTES = ("test", "rstest", "test_case")


def _attribute_info(text: str) -> Tuple[str, List[str], bool, Optional[str]]:
    """The attribute text inside #[...] (as written): (name, the lints allow/expect names, cfg(test), the #[path]
    value or None), read as rustc reads it: the structure with its comments blanked (structure), so a lint or a cfg
    word inside a comment is none, and the #[path] value decoded (rust_string_value). An allow inside
    cfg_attr(<condition>, ...) is conditional (rustc lints the item in the builds where the condition is false), so it
    allows nothing."""
    read = structure(text)
    name = _attribute_name(read)
    lints: List[str] = []
    if name in ("allow", "expect"):  # the list read from the masked text: a string's contents are no structure, and
        # a key = value item (reason = "...") names no lint (check k13l7-4)
        for group in _LINT_LIST.finditer(mask_source(text, "rust")):
            lints.extend(part.strip() for part in group.group(1).split(",") if part.strip() and "=" not in part)
    cfg_test = name == "cfg" and _cfg_names_test(read)
    path = None
    value = _PATH_VALUE.match(read)
    if value:
        path = rust_string_value(read, value.end())[0]
    return name, lints, cfg_test, path


def _attribute_name(text: str) -> str:
    """The name of an attribute text whose comments are blanked (structure), or "" without one"""
    found = _ATTRIBUTE_NAME.match(text)
    return found.group(1) if found else ""


class _Attributes:
    """The outer attributes written at an item position (#[...]; an inner #![...] applies to the block it is in and
    is no part of them): texts, each as written inside the brackets; lints, the names their allow and expect list;
    cfg_test, one names test in a cfg; requires_test, one is a cfg that requires test (cfg_requires_test); path, the
    value of #[path = "..."] (empty without one). They stay those of the walk until the next item position, so a
    block opened before it is read under them"""
    __slots__ = ("texts", "lints", "cfg_test", "requires_test", "path")

    def __init__(self):
        self.texts: List[str] = []
        self.lints: Dict[str, None] = {}
        self.cfg_test = self.requires_test = False
        self.path = ""

    def add(self, text: str, lints: List[str], is_cfg_test: bool, path: Optional[str]) -> None:
        self.texts.append(text)
        for lint in lints:
            self.lints[lint] = None
        self.cfg_test = self.cfg_test or is_cfg_test
        self.requires_test = self.requires_test or (is_cfg_test and cfg_requires_test(text))
        if path is not None:
            self.path = path

    def block_lints(self, enclosing: Dict[str, None]) -> Dict[str, None]:
        """The lints allowed in the block the item opens: those of the block it is in (enclosing), then its own"""
        allowed = dict(enclosing)
        allowed.update(self.lints)
        return allowed

    def allowed_in(self, enclosing: Dict[str, None]) -> Tuple[str, ...]:
        """The lints allowed on the item itself: its own, then those of the block it is in (enclosing)"""
        merged = dict(self.lints)
        merged.update(enclosing)
        return tuple(merged)

    def exports_macro(self) -> bool:
        """Whether one of the attributes is #[macro_export]"""
        return any(_attribute_name(structure(a)) == "macro_export" for a in self.texts)

    def marks_test(self) -> bool:
        """Whether one of the attributes is a test attribute, by the last segment of its name (tokio::test)"""
        return any(_attribute_name(structure(a)).rsplit("::", 1)[-1] in _TEST_ATTRIBUTES
                   for a in self.texts if _attribute_name(structure(a)))


# The attributes of an item position without any: one object for all of them, never changed
_NO_ATTRIBUTES = _Attributes()
