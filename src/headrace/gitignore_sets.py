"""
Gitignore character sets - the [...] of a .gitignore pattern, read as Git's wildmatch reads it

The twelve POSIX classes, the cap on an expanded range, _Never (the pattern can match nothing) and the parser of one
character set, with its two member forms that have a grammar of their own: a range (_range_end) and a POSIX class
(_class_end). Split out of gitignore_patterns.py, which re-exports every name (and gitignore.py through it). Depends
only on globs.
"""

from typing import Tuple

from .globs import _CharSet


# A range of a character set that spans at most this many code points is expanded into the set's members at parse
# time, so a set matches in constant time; a wider range stays a range test and counts WIDE_RANGE_TOKENS tokens
MAX_EXPANDED_RANGE = 256
WIDE_RANGE_TOKENS = 8

_POSIX_CLASSES = {
    "alnum": "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
    "alpha": "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
    "blank": " \t",
    "cntrl": "".join(chr(i) for i in range(32)) + "\x7f",
    "digit": "0123456789",
    "graph": "".join(chr(i) for i in range(33, 127)),
    "lower": "abcdefghijklmnopqrstuvwxyz",
    "print": "".join(chr(i) for i in range(32, 127)),
    "punct": "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~",
    "space": " \t\n\r",
    "upper": "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "xdigit": "0123456789ABCDEFabcdef",
}


class _Never(Exception):
    """The pattern can match nothing (an unclosed [, an unknown class, a trailing lone backslash, an empty component)"""


def _char_set_at(text: str, i: int, expand: bool = True) -> Tuple[_CharSet, int, int]:
    """The character set that opens with the [ at text[i], following Git's wildmatch: [! or [^ negates; the first
    character is a member even when it is ]; a - between two members forms a range from the previous member to the
    next character, and a reversed range adds nothing (its first end stays a member); a - right after a range, at the
    start or before the closing ] is a member; [:name:] is one of the twelve POSIX classes (ASCII), and a [: without
    its :] makes the [ a member. A backslash escapes the next character, which is then a member (an escaped ] does not
    close the set, an escaped - forms no range, and an escaped range end is that character), as Git reads it.
    A range of at most MAX_EXPANDED_RANGE code points is expanded into the members (unless expand is False), so the
    set matches in constant time; a wider range stays a range test. Returns the set, the index of its closing ] and
    its tokens toward MAX_SET_TOKENS: one per range (WIDE_RANGE_TOKENS for a wide one), at least one; raises _Never
    for an unclosed set or an unknown class."""
    n = len(text)
    p = i + 1
    negated = False
    if p < n and text[p] in "!^":
        negated = True
        p += 1
    chars, ranges = set(), []
    prev = ""
    first = True
    cost = 0
    while True:
        if p >= n:
            raise _Never()
        c = text[p]
        if c == "]" and not first:
            break
        first = False
        if c == "\\":
            p += 1
            if p >= n:
                raise _Never()
            c = text[p]
        elif c == "-" and prev and p + 1 < n and text[p + 1] != "]":
            p, tokens = _range_end(text, p, prev, chars, ranges, expand)
            cost += tokens
            prev = ""
            continue
        elif c == "[" and p + 1 < n and text[p + 1] == ":":
            after = _class_end(text, p, chars)
            if after != p:
                p, prev = after, ""
                continue
        chars.add(c)
        prev = c
        p += 1
    return _CharSet(negated, frozenset(chars), tuple(ranges)), p, max(cost, 1)


def _range_end(text: str, p: int, prev: str, chars: set, ranges: list, expand: bool) -> Tuple[int, int]:
    """The range from prev to the character after the - at text[p] (an escaped range end is the character after its
    backslash): (the index after the range, its tokens toward MAX_SET_TOKENS). A reversed range adds nothing and
    counts nothing; a range of at most MAX_EXPANDED_RANGE code points is added to chars as its members (kept as a
    range when expand is False) and counts one token; a wider one is added to ranges and counts WIDE_RANGE_TOKENS.
    Raises _Never for a backslash at the end of the text"""
    high = text[p + 1]
    p += 2
    if high == "\\":
        if p >= len(text):
            raise _Never()
        high = text[p]
        p += 1
    if prev > high:
        return p, 0
    if ord(high) - ord(prev) + 1 > MAX_EXPANDED_RANGE:
        ranges.append((prev, high))
        return p, WIDE_RANGE_TOKENS
    if expand:
        chars.update(map(chr, range(ord(prev), ord(high) + 1)))
    else:
        ranges.append((prev, high))
    return p, 1


def _class_end(text: str, p: int, chars: set) -> int:
    """text[p] is a [ followed by a colon: the index after the :] of the POSIX class it opens, its members added to
    chars, or p itself when the [: has no :] (the [ is then a member). Raises _Never when no ] follows or the class
    is unknown"""
    close = text.find("]", p + 2)
    if close < 0:
        raise _Never()
    if close - (p + 2) < 1 or text[close - 1] != ":":
        return p
    members = _POSIX_CLASSES.get(text[p + 2:close - 1])
    if members is None:
        raise _Never()
    chars.update(members)
    return close + 1
