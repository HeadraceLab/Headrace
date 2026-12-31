"""
What one statement says to the declaration-level statement walker (c_family)

What one declaration-level statement of Java, C# or C++ says, read from its masked text: the statement cleaned of
annotations, attributes, template parameters and access labels, the name of the function it declares, and, for Java,
its annotations, the kind and modifiers of a type and the offset of a name; with the reserved words of each
language. Split out of c_family, which re-exports every name; it imports only source_masking.
"""
import re
from typing import List, Optional, Tuple

from .source_masking import _blank, _matching


_CF_CONTROL = frozenset(
    "if else for while do switch case return sizeof alignof decltype typeof new delete throw catch try using "
    "lock fixed checked unchecked nameof default foreach synchronized assert static_assert noexcept requires "
    "operator typeid co_return co_await co_yield goto break continue when yield await this base super".split())
_CF_PRIMITIVES = frozenset(
    "void int char bool float double long short unsigned signed auto byte sbyte uint ulong ushort decimal "
    "object var dynamic nint nuint boolean wchar_t".split())
_CF_REJECT_PREFIX = frozenset("typedef using friend return delegate operator throw goto case else event".split())
# Java has its own reserved words: a Java method may be named like a C# or C++ keyword (lock, delete, object, when)
_JAVA_CONTROL = frozenset("if else for while do switch case return new throw catch try finally synchronized assert "
                          "default break continue yield this super instanceof goto const".split())
_JAVA_PRIMITIVES = frozenset("void int char boolean float double long short byte".split())
_JAVA_REJECT_PREFIX = frozenset("return throw goto case else new".split())


def _reserved(language: str) -> Tuple[frozenset, frozenset, frozenset]:
    """(control words, primitive type names, words that cannot precede a declaration) of a language"""
    if language == "java":
        return _JAVA_CONTROL, _JAVA_PRIMITIVES, _JAVA_REJECT_PREFIX
    return _CF_CONTROL, _CF_PRIMITIVES, _CF_REJECT_PREFIX
_CF_MODIFIERS = {
    "java": frozenset("public protected private static final abstract synchronized native default strictfp "
                      "transient volatile sealed non-sealed".split()),
    "csharp": frozenset("public protected private internal static virtual override abstract sealed async unsafe "
                        "new extern readonly partial volatile ref file required".split()),
    "cpp": frozenset("inline static virtual explicit constexpr consteval constinit extern mutable thread_local "
                     "register __inline __forceinline".split()),
}
_CF_NAME_WINDOW = 256
# Qualified name + name (optionally with ~). Matches exactly the same as ((?:name\s*(?:<[^()]*?>)?\s*::\s*)*~?\s*name) (the same set of strings without parentheses):
# - no optional token between two runs of whitespace: the whitespace after :: has already been consumed, and only "~ plus whitespace" may follow; with no qualified name, leading whitespace is a branch of its own;
# - template arguments <…> may contain any character except parentheses (including later :: and other <…>), so "several qualifier segments with template arguments" and
#   "several segments without them, then one segment spanning from the first < to the last >, then several segments without them" are the same set of strings. In the original form every segment could carry
#   template arguments, so each segment of a run of a<>:: could stand alone or be folded into the preceding template arguments, and a failed match would try every split (each additional segment
#   doubles the time: a hundred or so characters in a declaration head would take seconds to days); written this way there is only one split
# A Java identifier: it may start with any letter (Ärende, Åtgärd), _ or $, and hold $ (Outer$Inner)
_JAVA_IDENTIFIER = r"(?:[^\W\d]|\$)[\w$]*"


def _cf_name_pattern(identifier: str) -> "re.Pattern":
    return re.compile(r"((?:" + identifier + r"\s*::\s*)*(?:" + identifier + r"\s*<[^()]*>\s*::\s*(?:" + identifier
                      + r"\s*::\s*)*)?(?:~\s*)?" + identifier + r"|\s+" + identifier + r")\s*$")


_CF_NAME = _cf_name_pattern(r"[A-Za-z_]\w*")
# Java: the same form with Java identifiers
_JAVA_NAME = _cf_name_pattern(_JAVA_IDENTIFIER)
_SPACES = re.compile(r"\s*")


def _skip_spaces(text: str, pos: int) -> int:
    """Position after skipping whitespace from pos (the same characters str.lstrip() removes)"""
    return _SPACES.match(text, pos).end()


def _strip_balanced_prefix(text: str, pattern: "re.Pattern", opening: str, closing: str) -> str:
    """Repeatedly remove a leading pattern (optionally followed by balanced brackets), for example annotations @A(...), attributes [A(...)], template <...>.
    Walks forward by position and slices once at the end: slicing off the remaining text after removing each prefix would copy it N times for N prefixes (quadratic complexity)"""
    pos = 0
    while True:
        match = pattern.match(text, pos)
        if match is None:
            return text[pos:]
        rest = match.end()
        if rest < len(text) and text[rest] == opening:
            rest = _matching(text, rest, opening, closing) + 1
        elif opening in match.group():
            rest = _matching(text, match.group().index(opening) + match.start(), opening, closing) + 1
        pos = _skip_spaces(text, rest)


_JAVA_ANNOTATION = re.compile(r"\s*@(?!interface\b)[\w.]+\s*")
_CSHARP_ATTRIBUTE = re.compile(r"\s*\[")
_CPP_PREFIXES = re.compile(r"\s*(?:\[\[|__attribute__\s*(?=\()|__declspec\s*(?=\()|alignas\s*(?=\()|template\s*(?=<))")
# Used only with match (from a given position), without ^: with match(text, pos), ^ can only match at the start of the text
_CPP_LABEL = re.compile(r"\s*(?:public|private|protected|signals|slots|Q_SIGNALS|Q_SLOTS)(?:\s+(?:slots|Q_SLOTS))?\s*:(?!:)")


def _cf_clean(segment: str, language: str) -> str:
    """Remove annotations, attributes, template parameters and access labels before the declaration, and collapse whitespace"""
    text = segment.strip()
    if language == "java":
        text = _strip_balanced_prefix(text, _JAVA_ANNOTATION, "(", ")")
        # Annotations between modifiers (public @Nullable String f())
        text = re.sub(r"@(?!interface\b)[\w.]+(?:\s*\([^()]*\))?", " ", text)
    elif language == "csharp":
        text = _strip_balanced_prefix(text, _CSHARP_ATTRIBUTE, "[", "]")
    elif language == "cpp":
        # Like _strip_balanced_prefix, walk forward by position and slice once at the end
        pos = 0
        while True:
            label = _CPP_LABEL.match(text, pos)
            if label is None:
                break
            pos = label.end()
        pos = _skip_spaces(text, pos)
        while True:
            match = _CPP_PREFIXES.match(text, pos)
            if match is None:
                break
            token = match.group().strip()
            if token == "[[":
                end = text.find("]]", match.end())
                pos = _skip_spaces(text, end + 2) if end != -1 else len(text)
            else:
                opening = "<" if token.startswith("template") else "("
                start = text.index(opening, match.start())
                pos = _skip_spaces(text, _matching(text, start, opening, ">" if opening == "<" else ")") + 1)
        text = text[pos:]
    return " ".join(text.split())


def _first_paren(text: str) -> int:
    """Index of the first '(' outside angle brackets; -1 when there is none"""
    depth = 0
    for found in re.finditer(r"[<>(]", text):
        ch = found.group()
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth = max(0, depth - 1)
        elif depth == 0:
            return found.start()
    return -1


def _strip_trailing_generic(head: str) -> str:
    """C#'s Name<T>, C++'s f<int>: remove the type arguments after the name"""
    if not head.endswith(">"):
        return head
    depth = 0
    for index in range(len(head) - 1, -1, -1):
        ch = head[index]
        if ch == ">":
            depth += 1
        elif ch == "<":
            depth -= 1
            if depth == 0:
                before = head[:index].rstrip()
                return before if before and (before[-1].isalnum() or before[-1] == "_") else head
    return head


def _cf_function_name(text: str, language: str, enclosing: Optional[str]) -> Optional[str]:
    """If a (cleaned) declaration is a function or a constructor/destructor, return its name"""
    paren = _first_paren(text)
    if paren < 0:
        return None
    head = text[:paren].rstrip()
    if "=" in head:
        return None
    head = _strip_trailing_generic(head)
    # The name is at the end of the declaration head: only the last stretch is searched, so even a very long declaration head is linear
    match = (_JAVA_NAME if language == "java" else _CF_NAME).search(head, max(0, len(head) - _CF_NAME_WINDOW))
    if match is None:
        return None
    parts = [part.strip() for part in match.group(1).split("::")]
    name = parts[-1]
    destructor = name.startswith("~")
    name = name.lstrip("~").strip()
    control, primitives, reject_prefix = _reserved(language)
    if not name or name in control or name in primitives:
        return None
    prefix = head[:match.start(1)].split()
    if any(token in reject_prefix for token in prefix):
        return None
    modifiers = _CF_MODIFIERS[language]
    while prefix and prefix[0] in modifiers:
        prefix.pop(0)
    if not prefix:
        # No return type: it can only be a constructor or destructor
        owner = re.sub(r"<.*$", "", parts[-2]).strip() if len(parts) >= 2 else enclosing
        return name if destructor or owner == name else None
    rest = " ".join(prefix)
    if destructor or not re.search(r"[\w$>\]*&?]$" if language == "java" else r"[\w>\]*&?]$", rest) or rest in control:
        return None
    return name


# A Java annotation (the name as written, @interface excluded) and the kind keyword of a Java type declaration
_JAVA_ANNOTATION_NAME = re.compile(r"@(?!interface\b)((?:[^\W\d]|\$)[\w$.]*)")
_JAVA_KIND = re.compile(r"@interface\b|\b(class|interface|enum|record)\b")
_JAVA_KINDS = {"class": "class", "interface": "interface", "enum": "enum", "record": "record", None: "annotation"}


def _java_annotations(segment: str) -> Tuple[Tuple[str, ...], str]:
    """(the annotations in a raw declaration statement, the statement with each annotation and its argument list
    blanked, offsets kept): an argument list is balanced parentheses (it may hold braces, as array arguments do);
    an unclosed one runs to the end of the statement. Linear in the length of the statement."""
    names: List[str] = []
    out: List[str] = []
    last = pos = 0
    n = len(segment)
    while True:
        found = _JAVA_ANNOTATION_NAME.search(segment, pos)
        if found is None:
            break
        names.append(found.group(1).rstrip("."))
        end = found.end()
        after = _skip_spaces(segment, end)
        if after < n and segment[after] == "(":
            end = min(n, _matching(segment, after, "(", ")") + 1)
        out.append(segment[last:found.start()])
        out.append(_blank(segment[found.start():end]))
        last = pos = end
    out.append(segment[last:])
    return tuple(names), "".join(out)


def _java_function_position(blanked: str, name: str) -> int:
    """The offset of a method or constructor name in its statement (annotations blanked): the identifier right before
    the first parenthesis outside angle brackets (the whole statement for a compact constructor, which has none)"""
    paren = _first_paren(blanked)
    if paren < 0:
        return blanked.rfind(name)
    end = paren
    while end > 0 and blanked[end - 1].isspace():
        end -= 1
    if blanked.startswith(name, end - len(name)):
        return end - len(name)
    return blanked.rfind(name, 0, paren)


def _java_type(blanked: str, name: str) -> Tuple[str, int, Tuple[str, ...]]:
    """(kind, offset of the name, modifiers before the kind keyword) of a type declaration statement (annotations
    blanked)"""
    found = _JAVA_KIND.search(blanked)
    if found is None:
        return "class", blanked.find(name), ()
    start = _skip_spaces(blanked, found.end())
    modifiers = tuple(word for word in blanked[:found.start()].split() if word in _CF_MODIFIERS["java"])
    return (_JAVA_KINDS[found.group(1)], start if blanked.startswith(name, start) else blanked.find(name, start),
            modifiers)


def _record_constructor(text: str, enclosing: Optional[str]) -> Optional[str]:
    """The name of a Java record's compact constructor (Name { ... } inside record Name), from a cleaned statement"""
    words = text.split()
    while words and words[0] in _CF_MODIFIERS["java"]:
        words.pop(0)
    return enclosing if enclosing and words == [enclosing] else None


