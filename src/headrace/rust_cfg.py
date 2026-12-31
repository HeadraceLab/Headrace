"""
Rust cfg predicates - which #[cfg(...)] conditions exclude each other and which require a test build

The readers of a cfg predicate's text: whether two predicates can never hold together (two different values of one
platform key, or X and not(X)), whether a predicate names test (so the item is compiled for tests only), and
whether one marks a doctest. A cfg text is read as rustc's lexer reads it: its comments and the contents of its
string literals are masked by the one lexer (source_masking.mask_source) before its tokens are read (design K13, line
L7; ledger 14-8), and a predicate as cfg_predicate gives it writes each string's decoded value with only \\ and \"
escaped. Split out of rust_symbols, which re-exports every name; it imports only source_masking from the package.
"""
import re
from typing import List, Optional, Tuple

from .source_masking import mask_source

# The single-valued cfg keys of the target platform (one build has one value of each): two different values of one
# key are never true in one build; unix and windows are values of target_family
_PLATFORM_WORDS = {"unix": ("target_family", "unix"), "windows": ("target_family", "windows")}
_PLATFORM_KEY = re.compile(r'(target_os|target_family|target_arch|target_env|target_pointer_width|target_endian|'
                           r'target_vendor)="([^"]*)"')


def _cfg_parts(predicate: str) -> List[str]:
    """The comma-separated parts of a normalized predicate at bracket depth 0, outside strings (an escaped \" or \\ in
    a string does not end it)"""
    parts, depth, start, quoted, escaped = [], 0, 0, False, False
    for index, ch in enumerate(predicate):
        if escaped:
            escaped = False
        elif quoted and ch == "\\":
            escaped = True
        elif ch == '"':
            quoted = not quoted
        elif quoted:
            continue
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(predicate[start:index].strip())
            start = index + 1
    parts.append(predicate[start:].strip())
    return [part for part in parts if part]


def _cfg_call(predicate: str, name: str) -> Optional[List[str]]:
    """The arguments of a normalized predicate name(...), or None when it is not that call"""
    if predicate.startswith(name + "(") and predicate.endswith(")"):
        return _cfg_parts(predicate[len(name) + 1:-1])
    return None


def _platform_value(predicate: str) -> Optional[Tuple[str, str]]:
    """(key, value) of a predicate that gives one single-valued platform key a value (unix and windows as
    target_family), None for any other"""
    if predicate in _PLATFORM_WORDS:
        return _PLATFORM_WORDS[predicate]
    found = _PLATFORM_KEY.fullmatch(predicate)
    return (found.group(1), found.group(2)) if found else None


def cfg_mutually_exclusive(first: str, second: str, depth: int = 0) -> bool:
    """Whether two cfg predicates (as cfg_predicate gives them; several attributes joined by ", " hold together, as
    all(...) does) are never true in one build: they give different values to one single-valued platform key
    (target_os, target_family with unix and windows read as its values, target_arch, target_env,
    target_pointer_width, target_endian, target_vendor), or one is not(X) and the other X; under any(...) every
    alternative must be exclusive of the other side, under all(...) one conjunct suffices. Two feature predicates
    can hold together (Cargo features add up), and so can predicates of different keys."""
    if not first or not second or first == second or depth > _SCOPE_DEPTH:
        return False
    if first == f"not({second})" or second == f"not({first})":
        return True
    for one, other in ((first, second), (second, first)):
        parts = _cfg_parts(one)
        if len(parts) > 1:
            return any(cfg_mutually_exclusive(part, other, depth + 1) for part in parts)
    for one, other in ((first, second), (second, first)):
        alternatives = _cfg_call(one, "any")
        if alternatives is not None:
            return bool(alternatives) and all(cfg_mutually_exclusive(alternative, other, depth + 1)
                                              for alternative in alternatives)
    for one, other in ((first, second), (second, first)):
        conjuncts = _cfg_call(one, "all")
        if conjuncts is not None:
            return any(cfg_mutually_exclusive(conjunct, other, depth + 1) for conjunct in conjuncts)
    first_value, second_value = _platform_value(first), _platform_value(second)
    return first_value is not None and second_value is not None and first_value[0] == second_value[0] \
        and first_value[1] != second_value[1]


_DOCTEST = re.compile(r"\bdoctest\b")


def is_doctest_cfg(predicate: str) -> bool:
    """Whether a cfg predicate (see cfg_predicate) holds only for rustdoc's doctests: it names doctest, not under
    not(...)"""
    return bool(_DOCTEST.search(predicate)) and "not(" not in predicate


# The extent of a plain string literal of a cfg text (kept for the names that re-export it: the tokens are read from
# the text the one lexer masks, _cfg_tokens)
_CFG_STRING = re.compile(r'"(?:[^"\\]|\\.)*"?')
_CFG_TOKEN = re.compile(r"[^\W\d]\w*|[(),=]")
_CFG_COMBINATORS = frozenset({"cfg", "all", "any"})
# Inline modules nested deeper than this keep the scope of the one at this depth (real code nests a few levels; the
# bound keeps the walk linear on any input)
_SCOPE_DEPTH = 32


def _cfg_tokens(text: str) -> List[str]:
    """The tokens of a cfg(...) attribute text, read from the text the one lexer masks: a word in a comment or in a
    string (plain or raw) is no token"""
    return _CFG_TOKEN.findall(mask_source(text, "rust"))


def _cfg_names_test(text: str) -> bool:
    """Whether a cfg(...) attribute text holds in test builds by naming test: a bare test predicate reached through
    cfg(...), all(...) and any(...) only, never one under not(...) or another call; comments and string literals
    are masked first (feature = "test-utils" and /* test */ name no test). One pass over the tokens."""
    tokens = _cfg_tokens(text)
    opened: List[bool] = []  # for each open (: whether it belongs to cfg, all or any
    other = 0  # how many of the open ( belong to anything else (not, or an unknown call)
    for index, token in enumerate(tokens):
        following = tokens[index + 1] if index + 1 < len(tokens) else ""
        if token == "(":
            combinator = index > 0 and tokens[index - 1] in _CFG_COMBINATORS
            opened.append(combinator)
            other += not combinator
        elif token == ")":
            if opened and not opened.pop():
                other -= 1
        elif token == "test" and opened and not other and following not in ("=", "(") \
                and (index == 0 or tokens[index - 1] != "="):
            return True
    return False


def cfg_requires_test(text: str) -> bool:
    """Whether a cfg(...) attribute text requires test, the strict reading of _cfg_names_test: a bare test, or
    all(...) with a conjunct that requires test; never any(...), not(...) or another call (comments and string literals
    masked).
    One pass over the tokens with a stack of the open calls."""
    tokens = _cfg_tokens(text)
    # For each open call: [its name, whether one of its arguments requires test]
    stack: List[List] = [["", False]]
    for index, token in enumerate(tokens):
        following = tokens[index + 1] if index + 1 < len(tokens) else ""
        if token == "(":
            stack.append([tokens[index - 1] if index > 0 else "", False])
        elif token == ")":
            if len(stack) > 1:
                name, required = stack.pop()
                stack[-1][1] = stack[-1][1] or (required and name in ("cfg", "all"))
        elif token == "test" and following not in ("=", "(") and (index == 0 or tokens[index - 1] != "="):
            stack[-1][1] = True
    return stack[0][1]
