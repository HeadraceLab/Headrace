"""
Globs - the glob matchers without regular expressions: one name against *, ? and [...] (the component matcher), and
one path against the tokens of a manifest's glob (PathPattern)

The component matcher moved unchanged out of checkers/base.py (which imports these names from here) so that the layer
patterns and the .gitignore matcher share it. PathPattern is the one matcher of the manifest globs whose readers once
turned them into backtracking regular expressions (line R-D of 2026-12-12, findings 14-4, 16-2 and 17-6): each reader
keeps its reading of its tool's syntax and gives PathPattern its tokens, and matching takes time at most proportional
to the number of tokens times the length of the path, and memory proportional to the number of tokens, however many
wildcards the glob holds and however they follow each other. A leaf module that depends on nothing else in Headrace.

The glob dialects of the package, and where each is matched (a new dialect is a set of tokens and an end for
PathPattern, not another matcher):

| dialect | * | ** | ? | [...] | the match | matched by |
|---|---|---|---|---|---|---|
| Cargo workspace members and exclude (rust_crates._glob_regex) | within a segment, may be empty | any characters but a line feed, / included, also inside a segment | one character, not / | literal | the whole path | PathPattern |
| Composer exclude-from-classmap (php_composer._excluded_pattern) | within a segment, at least one character | at least one character, not a line feed, / included | literal | literal | from the start, ending at the path's end, before a final line feed, or before a / | PathPattern |
| JS workspaces: package.json, pnpm-workspace.yaml, lerna.json (js_workspaces._glob_regex) | within a segment, may be empty | **/ is zero or more whole segments; any other ** is any characters but a line feed | one character, not / | refused before (the glob names nothing) | the whole path | PathPattern |
| rules path globs: layers, scope, exemptions, ignore_patterns, overrides (checkers.path_globs) | within a component | zero or more whole components | one character, not / | fnmatch's sets, [^ negates | the whole path (a plain path is a prefix) | _PathGlob over _Component |
| name globs: naming.ignore, duplication.ignore, ignore_names, test_presence.patterns without / (name_glob_match) | within a name | none | one character | fnmatch's sets | the whole name | _NamePattern over _Component |
| .gitignore (gitignore_patterns) | gitignore(5) | gitignore(5) | one character | POSIX classes too | gitignore(5) | its own state machine over _Component |
| repository text matched as fnmatch reads it: Composer path-repository urls, NOLINT check lists (name_glob_match) | any characters but / | none | one character | fnmatch's sets | the whole name | _NamePattern over _Component |
"""
from functools import lru_cache
from typing import Sequence, Tuple


class _CharSet:
    """A character set [stuff] of a glob (see _char_set): matches one character, never /"""

    __slots__ = ("negated", "chars", "ranges")

    def __init__(self, negated: bool, chars: frozenset, ranges: tuple):
        self.negated = negated
        self.chars = chars
        self.ranges = ranges

    def __call__(self, ch: str) -> bool:
        if ch == "/":
            return False
        hit = ch in self.chars or any(low <= ch <= high for low, high in self.ranges)
        return hit is not self.negated


# Tokens of a compiled component: a one-character string is that character itself; _ANY is ? (or a set that holds
# only the negation sign); a _CharSet is [...]; _STAR is *
_ANY = _CharSet(True, frozenset(), ())
_STAR = object()


def _char_set(stuff: str, caret_negates: bool = True) -> _CharSet:
    """The character set [stuff] (stuff is the part between [ and the closing ]), following fnmatch (3.10 and later) step
    by step. A leading ^ is first turned into ! ([^...] is the same as [!...]; fnmatch treats ^ as an ordinary character,
    so when caret_negates is False it is left alone, as in fnmatch). Then a leading ! negates; the set is split on - into
    chunks, each - between two chunks forming a range from the last character of one to the first of the next; a - that
    does not form a range is an ordinary character; reversed ranges (such as z-a) are dropped together with their two
    ends, and the chunks around them are joined; the negation sign is read from the joined set, so a set that starts with
    ! once its reversed ranges are gone is negated. An empty set matches no character, and a set holding only the
    negation sign matches any single character. Every other character, backslashes included, is an ordinary member. None
    of them match / (in a path glob a character set matches within one component)."""
    if caret_negates and stuff[:1] == "^":
        stuff = "!" + stuff[1:]
    if "-" not in stuff:
        chunks = [stuff]
    else:
        chunks, start, k = [], 0, 2 if stuff[0] == "!" else 1
        while True:
            k = stuff.find("-", k)
            if k < 0:
                break
            chunks.append(stuff[start:k])
            start, k = k + 1, k + 3
        if stuff[start:]:
            chunks.append(stuff[start:])
        else:
            chunks[-1] += "-"
        for k in range(len(chunks) - 1, 0, -1):
            if chunks[k - 1][-1] > chunks[k][0]:
                chunks[k - 1] = chunks[k - 1][:-1] + chunks[k][1:]
                del chunks[k]
    joined = "-".join(chunks)
    if not joined:
        return _CharSet(False, frozenset(), ())
    if joined == "!":
        return _ANY
    negated = joined[0] == "!"
    if negated:
        chunks[0] = chunks[0][1:]
    chars, ranges = set(), []
    for index, chunk in enumerate(chunks):
        first = 1 if index and chunks[index - 1] and chunk else 0
        last = len(chunk) - 1 if index + 1 < len(chunks) and chunk and chunks[index + 1] else len(chunk)
        chars.update(chunk[first:last])
        if index and chunks[index - 1] and chunk:
            ranges.append((chunks[index - 1][-1], chunk[0]))
        elif index:
            chars.add("-")
    return _CharSet(negated, frozenset(chars), tuple(ranges))


def _glob_tokens(text: str, caret_negates: bool = True) -> list:
    """Tokens of a glob without / semantics (see _CharSet for their kinds); runs of * are folded into one. Character-set
    boundaries are the same as in fnmatch: a ] right after [, [! or [^ is an ordinary member of the set, and a [ with no
    closing ] is an ordinary character. When caret_negates is False this is fnmatch mode: only [! negates, and the ^ in
    [^ is an ordinary member of the set (see name_glob_match)."""
    negations = "!^" if caret_negates else "!"
    tokens, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == "*":
            if not tokens or tokens[-1] is not _STAR:
                tokens.append(_STAR)
        elif c == "?":
            tokens.append(_ANY)
        elif c == "[":
            start = i + 2 if i + 1 < n and text[i + 1] in negations else i + 1
            if start < n and text[start] == "]":
                start += 1
            j = text.find("]", start)
            if j == -1:
                tokens.append(c)
            else:
                tokens.append(_char_set(text[i + 1:j], caret_negates))
                i = j
        else:
            tokens.append(c)
        i += 1
    return tokens


def _piece(tokens: list):
    """A run of tokens without *: a plain string when every token is a character, otherwise the tuple of tokens"""
    if all(isinstance(token, str) for token in tokens):
        return "".join(tokens)
    return tuple(tokens)


def _piece_at(piece, name: str, pos: int) -> bool:
    """Whether piece (see _piece) matches name at pos; the caller makes sure it fits"""
    if isinstance(piece, str):
        return name.startswith(piece, pos)
    for offset, token in enumerate(piece):
        ch = name[pos + offset]
        if not (ch == token if isinstance(token, str) else token(ch)):
            return False
    return True


def _find_piece(piece, name: str, start: int, end: int) -> int:
    """The leftmost position from start at which piece matches within name[:end]; -1 when there is none"""
    if isinstance(piece, str):
        return name.find(piece, start, end)
    for pos in range(start, end - len(piece) + 1):
        if _piece_at(piece, name, pos):
            return pos
    return -1


class _Component:
    """A glob that matches one name as a whole (never a name holding /): the pieces between its * (see _piece). Without
    *, the name has the length of the single piece and matches it; with *, the first piece matches at the start, the
    last at the end, and every piece in between at its leftmost place after the previous one. Each piece has a fixed length, so the
    leftmost place leaves the most room for the rest and no choice is ever revisited: the time is at most proportional
    to the length of the pattern times the length of the name."""

    __slots__ = ("pieces", "starred")

    def __init__(self, tokens: list):
        pieces, run = [], []
        for token in tokens:
            if token is _STAR:
                pieces.append(_piece(run))
                run = []
            else:
                run.append(token)
        pieces.append(_piece(run))
        self.pieces = tuple(pieces)
        self.starred = len(pieces) > 1

    def match(self, name: str) -> bool:
        if "/" in name:
            return False
        pieces = self.pieces
        if not self.starred:
            return len(name) == len(pieces[0]) and _piece_at(pieces[0], name, 0)
        head, tail = pieces[0], pieces[-1]
        low, high = len(head), len(name) - len(tail)
        if high < low or not _piece_at(head, name, 0) or not _piece_at(tail, name, high):
            return False
        for piece in pieces[1:-1]:
            found = _find_piece(piece, name, low, high)
            if found < 0:
                return False
            low = found + len(piece)
        return True


class _NamePattern:
    """A pattern matched against a whole name (see name_glob_match). No wildcard matches /, so every / of the name is
    matched by a / of the pattern, in order: the pattern and the name are split there, and each part is matched on its
    own (see _Component)."""

    __slots__ = ("parts",)

    def __init__(self, pattern: str):
        parts, run = [], []
        for token in _glob_tokens(pattern, caret_negates=False):
            if token == "/":
                parts.append(_Component(run))
                run = []
            else:
                run.append(token)
        parts.append(_Component(run))
        self.parts = tuple(parts)

    def match(self, name: str) -> bool:
        names = name.split("/")
        return len(names) == len(self.parts) and all(part.match(text) for part, text in zip(self.parts, names))


@lru_cache(maxsize=1024)
def _compile_name_glob(pattern: str) -> _NamePattern:
    return _NamePattern(pattern)


def name_glob_match(pattern: str, name: str) -> bool:
    """Match a name against pattern as a whole, following the rules of fnmatch.fnmatchcase from 3.10 on,
    case-sensitively: only [! negates, a leading ^ in a set is an ordinary character, reversed ranges are dropped, and an
    empty set matches no character. No wildcard matches /. It does not use regular expressions or the interpreter's
    fnmatch, so the verdict is the same on every supported version, and the time is at most proportional to the length
    of the pattern times the length of the name, however many * the pattern holds (see _Component)."""
    return _compile_name_glob(pattern).match(name)


# ---------- PathPattern: one path against the tokens of a manifest glob ----------


class AnyChar:
    """A token of a PathPattern that matches one character: / only when cross is true, a line feed only when newline
    is true (a regular expression's . takes / but not a line feed; [^/] takes a line feed but not /)"""

    __slots__ = ("cross", "newline")

    def __init__(self, cross: bool, newline: bool):
        self.cross = cross
        self.newline = newline

    def __call__(self, ch: str) -> bool:
        return (self.cross or ch != "/") and (self.newline or ch != "\n")


class Star:
    """A token of a PathPattern that matches any number of characters, none included, each one that one (an AnyChar
    of the same cross and newline) takes; a wildcard that needs at least one character is written as an AnyChar
    followed by a Star"""

    __slots__ = ("one",)

    def __init__(self, cross: bool, newline: bool):
        self.one = AnyChar(cross, newline)


class Segments:
    """A token of a PathPattern that matches zero or more whole segments, each one or more characters other than /
    followed by a / (what the regular expression (?:[^/]+/)* matches)"""

    __slots__ = ()


SEGMENTS = Segments()

# The ends of a PathPattern: the whole path (WHOLE); or a prefix of it that ends where the path ends, right before a
# final line feed, or right before a / (SEGMENT_END: a regular expression's (?:$|/) after a match from the start)
WHOLE = "whole"
SEGMENT_END = "segment"


def _same_skip(first, second) -> bool:
    """Whether two tokens are the same token that may match nothing: both SEGMENTS, or two Stars of one cross and
    newline"""
    if isinstance(first, Segments) and isinstance(second, Segments):
        return True
    return (isinstance(first, Star) and isinstance(second, Star) and first.one.cross == second.one.cross
            and first.one.newline == second.one.newline)


class PathPattern:
    """A path glob as tokens: a one-character string matches that character, an AnyChar or a _CharSet one character
    it takes, a Star or SEGMENTS what their docstrings say; end is WHOLE or SEGMENT_END. match runs every token
    position at once over the path (the states reachable after each character, computed once per character), so no
    choice is ever tried again. The states a state reaches without reading a character (through Star and SEGMENTS
    tokens, which may match nothing) are a range of positions, stored as its last position, and each state enters the
    set of a character at most once: the work is at most proportional to the number of tokens times the length of the
    path, the memory to the number of tokens, and run counts all the work (the states taken and the states the
    closure adds). Without any wildcard the path is compared as a string."""

    __slots__ = ("tokens", "end", "literal", "_reach_end")

    def __init__(self, tokens: Sequence, *, end: str = WHOLE):
        if end not in (WHOLE, SEGMENT_END):
            raise ValueError(f"unknown end {end!r}")
        # A run of equal tokens that may match nothing (SEGMENTS SEGMENTS, two Stars of the same cross and newline)
        # matches what one of them matches: kept as one, so a glob of many such wildcards costs what one costs
        kept: list = []
        for token in tokens:
            if not (kept and _same_skip(kept[-1], token)):
                kept.append(token)
        self.tokens = tuple(kept)
        self.end = end
        self.literal = "".join(self.tokens) if all(isinstance(token, str) for token in self.tokens) else None
        # The states a state reaches without reading a character (a Star or SEGMENTS may match nothing) are a range:
        # from the state itself up to the first position after it that holds neither (reach_end), computed once,
        # backwards, one integer a position
        reach_end = [len(self.tokens)] * (len(self.tokens) + 1)
        for index in range(len(self.tokens) - 1, -1, -1):
            skips = isinstance(self.tokens[index], (Star, Segments))
            reach_end[index] = reach_end[index + 1] if skips else index
        self._reach_end = tuple(reach_end)

    def match(self, path: str) -> bool:
        return self.run(path)[0]

    def _ends_here(self, path: str, at: int) -> bool:
        """Whether a match of the tokens that ends at position at of path matches the pattern (see end)"""
        if at == len(path):
            return True
        return self.end == SEGMENT_END and (path[at] == "/" or (at == len(path) - 1 and path[at] == "\n"))

    def _literal_run(self, path: str) -> Tuple[bool, int]:
        literal = self.literal
        if self.end == WHOLE:
            return path == literal, 1
        return path.startswith(literal) and self._ends_here(path, len(literal)), 1

    def run(self, path: str) -> Tuple[bool, int]:
        """(whether path matches, the number of steps taken: one for each state taken on each character and one for
        each state the closure puts into the next set, so the count is all the work)"""
        if self.literal is not None:
            return self._literal_run(path)
        tokens, reach_end, accept = self.tokens, self._reach_end, len(self.tokens)

        def close(into: set, start: int) -> int:
            """Put start and the states it reaches without reading a character into into; the steps taken. A state
            already there has its whole range there (every range ends at the same reach_end as the ranges that hold
            it), so the sweep stops at it: each state enters a set at most once"""
            end, at = reach_end[start], start
            while at <= end and at not in into:
                into.add(at)
                at += 1
            return at - start + 1

        # A state is a token position, or -(i + 1) for the inside of a segment that SEGMENTS at position i has begun
        states: set = set()
        steps = close(states, 0)
        for at, ch in enumerate(path):
            if accept in states and self.end == SEGMENT_END and self._ends_here(path, at):
                return True, steps
            following: set = set()
            for state in states:
                steps += 1
                if state < 0:
                    if ch == "/":
                        steps += close(following, -state - 1)
                    elif state not in following:
                        following.add(state)
                        steps += 1
                    continue
                if state == accept:
                    continue
                token = tokens[state]
                if isinstance(token, str):
                    if ch == token:
                        steps += close(following, state + 1)
                elif isinstance(token, Star):
                    if token.one(ch):
                        steps += close(following, state)
                elif isinstance(token, Segments):
                    if ch != "/" and -state - 1 not in following:
                        following.add(-state - 1)
                        steps += 1
                elif token(ch):
                    steps += close(following, state + 1)
            if not following:
                return False, steps
            states = following
        return accept in states, steps
