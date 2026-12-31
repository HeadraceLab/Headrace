"""
Gitignore patterns - one .gitignore file parsed into its patterns, and Git's matching rules for one pattern

The per-chain and per-file caps, the pattern parser (wildcards, and character sets with their POSIX classes through
gitignore_sets, whose names it re-exports) and the matcher of a pattern, without regular expressions. Split out of
gitignore.py, which re-exports every name and keeps the loading, the cache and GitignoreIndex. Depends only on globs
and gitignore_sets.
"""

import sys
from typing import Dict, List, Optional, Tuple

from .globs import _ANY, _STAR, _Component
from .gitignore_sets import (MAX_EXPANDED_RANGE,  # noqa: F401  (re-exported: moved to gitignore_sets)
                             WIDE_RANGE_TOKENS, _POSIX_CLASSES, _Never, _char_set_at)


# Caps per ancestor chain (the .gitignore files from the project root to one directory, admitted root first)
MAX_CHAIN_FILES = 32          # .gitignore files on one chain; the deeper files are not read
MAX_PATTERNS = 2000           # patterns along one chain; a file that crosses the cap is read up to it
MAX_WILDCARD_CHARS = 8192     # characters of the patterns that hold a wildcard, along one chain
MAX_SET_TOKENS = 256          # ? and character-set tokens along one chain (a set counts one per range it holds)
# Caps per file
MAX_PATTERN_CHARS = 512       # a longer line is skipped and counted, never cut
MAX_FILE_BYTES = 65536        # a larger file is read up to its last line break within the limit

# ---------- Parsing ----------

def _trim_trailing_spaces(line: str) -> str:
    """Drop the trailing spaces that are not escaped with a backslash, as Git's trim_trailing_spaces does"""
    last_space = None
    i, n = 0, len(line)
    while i < n:
        c = line[i]
        if c == " ":
            if last_space is None:
                last_space = i
        elif c == "\\":
            i += 1
            if i >= n:
                return line
            last_space = None
        else:
            last_space = None
        i += 1
    return line if last_space is None else line[:last_space]


def _component_tokens(text: str, expand: bool = True) -> Tuple[list, int]:
    """Tokens of one component (see globs._CharSet): a backslash escapes the next character, ? is any one character,
    [...] a set (see _char_set_at), runs of * fold into one; and their tokens toward MAX_SET_TOKENS (one per ?, those
    of each set); raises _Never for a trailing lone backslash"""
    tokens, i, n = [], 0, len(text)
    cost = 0
    while i < n:
        c = text[i]
        if c == "\\":
            i += 1
            if i >= n:
                raise _Never()
            tokens.append(text[i])
        elif c == "*":
            if not tokens or tokens[-1] is not _STAR:
                tokens.append(_STAR)
        elif c == "?":
            tokens.append(_ANY)
            cost += 1
        elif c == "[":
            token, i, set_cost = _char_set_at(text, i, expand)
            tokens.append(token)
            cost += set_cost
        else:
            tokens.append(c)
        i += 1
    return tokens, cost


class Pattern:
    """One pattern of a .gitignore file. kind is "name" (an unanchored literal name), "path" (an anchored literal
    path), "suffix" (an unanchored *literal), "prefix" (an unanchored literal*), "glob" (the rest) or "never" (it can
    match nothing). components holds a globs._Component per component, None for a ** component (runs collapsed).
    first is the literal first character of a glob's first component, or None; tail the literal characters that end
    its last component ("" when there are none, or when the last component is **), which every name it matches ends
    with.

    An anchored pattern matches a path name by name (start, step, accepts): the state is a bit mask whose bit i says
    that the names read so far match components[:i]; a ** component keeps its bit for every further name, and one that
    is not the last also sets the next bit at once (it matches no name at all); a trailing ** needs at least one name
    (a/** matches below a, not a itself). A state depends only on the names read, so a walk carries a directory's
    state to its children and an entry costs one step whatever its depth."""

    __slots__ = ("number", "text", "negated", "dir_only", "anchored", "kind", "components", "name", "path", "suffix",
                 "prefix", "first", "tail", "wildcard_chars", "set_tokens", "_stars", "_loops", "_tail", "_done")

    def __init__(self, number: int, text: str, negated: bool, dir_only: bool, anchored: bool):
        self.number = number
        self.text = text
        self.negated = negated
        self.dir_only = dir_only
        self.anchored = anchored
        self.kind = "glob"
        self.components: list = []
        self.name = self.path = self.suffix = self.prefix = self.first = None
        self.tail = ""
        self.wildcard_chars = 0
        self.set_tokens = 0

    def __repr__(self):
        return f"Pattern({self.text!r}, kind={self.kind!r})"

    def _prepare(self) -> None:
        """The masks of the ** components (_loops), of those that are not the last (_stars), the bit a trailing **
        reaches the end from (_tail, 0 without one) and the end bit (_done)"""
        last = len(self.components) - 1
        self._loops = self._stars = self._tail = 0
        for index, component in enumerate(self.components):
            if component is None:
                self._loops |= 1 << index
                if index < last:
                    self._stars |= 1 << index
                else:
                    self._tail = 1 << index
        self._done = 1 << (last + 1)

    def start(self) -> int:
        """The state of an anchored pattern before any name (see the class docstring)"""
        return 1 | (1 & self._stars) << 1

    def step(self, state: int, name: str) -> int:
        """The state after one more name; 0 when the pattern can no longer match"""
        reached = state & self._loops
        if state & self._tail:
            reached |= self._done
        rest = state & ~self._loops & (self._done - 1)
        index = 0
        while rest:
            if rest & 1 and self.components[index].match(name):
                reached |= 2 << index
            rest >>= 1
            index += 1
        return reached | (reached & self._stars) << 1

    def accepts(self, state: int) -> bool:
        return bool(state & self._done)

    def match(self, parts: List[str], name: str) -> bool:
        """Whether the pattern matches the entry name in the directory parts (relative to the .gitignore's directory),
        ignoring dir_only and negation"""
        if self.kind == "never":
            return False
        if not self.anchored:
            return self.components[0].match(name)
        state = self.start()
        for part in parts:
            state = self.step(state, part)
            if not state:
                return False
        return self.accepts(self.step(state, name))


def _literal(tokens: list) -> Optional[str]:
    return "".join(tokens) if all(isinstance(token, str) for token in tokens) else None


def _parse_pattern(number: int, line: str, expand: bool = True) -> Optional[Pattern]:
    """The pattern of one line after the line rules, or None when it yields nothing; expand: see _char_set_at"""
    negated = line.startswith("!")
    body = line[1:] if negated else line
    dir_only = body.endswith("/")
    if dir_only:
        body = body[:-1]
    if not body:
        return None
    anchored = body.startswith("/")
    if anchored:
        body = body[1:]
    if "/" in body:
        anchored = True
    pattern = Pattern(number, line, negated, dir_only, anchored)
    try:
        components, token_lists, set_tokens = _pattern_components(body.split("/"), expand)
    except _Never:
        pattern.kind = "never"
        return pattern
    if components == [None]:
        pattern.anchored = True
    pattern.components = components
    if pattern.anchored:
        pattern._prepare()
    last_tokens = token_lists[-1]
    if last_tokens is not None:
        count = len(last_tokens)
        while count and isinstance(last_tokens[count - 1], str):
            count -= 1
        pattern.tail = "".join(last_tokens[count:])
    wild = any(tokens is None or any(not isinstance(t, str) for t in tokens) for tokens in token_lists)
    if wild:
        pattern.wildcard_chars = len(body)
        pattern.set_tokens = set_tokens
    _set_kind(pattern, token_lists, wild)
    return pattern


def _pattern_components(raw: List[str], expand: bool) -> Tuple[list, list, int]:
    """The components of a pattern split at its slashes: (a globs._Component per component, None for a ** component
    with runs collapsed; the tokens of each, None for **; their tokens toward MAX_SET_TOKENS). Raises _Never for an
    empty component and for what _component_tokens raises it for"""
    components: list = []
    token_lists = []
    set_tokens = 0
    for text in raw:
        if text == "**":
            if not components or components[-1] is not None:
                components.append(None)
                token_lists.append(None)
            continue
        if not text:
            raise _Never()
        tokens, cost = _component_tokens(text, expand)
        set_tokens += cost
        components.append(_Component(tokens))
        token_lists.append(tokens)
    return components, token_lists, set_tokens


def _set_kind(pattern: Pattern, token_lists: list, wild: bool) -> None:
    """Set the kind of a parsed pattern and what its fast path matches by (see Pattern): the name, suffix or prefix of
    an unanchored one, the path of an anchored literal one, and the literal first character of any other glob"""
    if not pattern.anchored:
        tokens = token_lists[0]
        literal = _literal(tokens)
        if literal is not None:
            pattern.kind, pattern.name = "name", literal
        elif len(tokens) > 1 and tokens[0] is _STAR and _literal(tokens[1:]) is not None:
            pattern.kind, pattern.suffix = "suffix", _literal(tokens[1:])
        elif len(tokens) > 1 and tokens[-1] is _STAR and _literal(tokens[:-1]) is not None:
            pattern.kind, pattern.prefix = "prefix", _literal(tokens[:-1])
        elif isinstance(tokens[0], str):
            pattern.first = tokens[0]
    elif not wild:
        pattern.kind, pattern.path = "path", "/".join(_literal(tokens) for tokens in token_lists)
    elif token_lists[0] is not None and isinstance(token_lists[0][0], str):
        pattern.first = token_lists[0][0]


class IgnoreFile:
    """The patterns of one .gitignore file (in file order) and the tables of the fast paths"""

    __slots__ = ("patterns", "long_lines", "truncated", "by_name", "by_path", "by_suffix", "suffix_any", "by_prefix",
                 "globs", "slots", "anchored", "starts", "wildcard_chars", "set_tokens")

    def __init__(self, patterns: List[Pattern], long_lines: int = 0, truncated: bool = False):
        self.patterns = patterns
        self.long_lines = long_lines
        self.truncated = truncated
        self.by_name: Dict[str, list] = {}
        self.by_path: Dict[str, list] = {}
        self.by_suffix: Dict[str, list] = {}
        self.suffix_any: list = []
        self.by_prefix: Dict[str, list] = {}
        self.globs: list = []
        # every list holds the patterns in reverse file order, so the first one that applies is the last match
        for pattern in reversed(patterns):
            kind = pattern.kind
            if kind == "name":
                self.by_name.setdefault(pattern.name, []).append(pattern)
            elif kind == "path":
                self.by_path.setdefault(pattern.path, []).append(pattern)
            elif kind == "suffix":
                if "." in pattern.suffix:
                    self.by_suffix.setdefault(pattern.suffix.rpartition(".")[2], []).append(pattern)
                else:
                    self.suffix_any.append(pattern)
            elif kind == "prefix":
                self.by_prefix.setdefault(pattern.prefix[0], []).append(pattern)
            elif kind == "glob":
                self.globs.append(pattern)
        # the anchored globs match through their states (Pattern.step): slots[k] is the place of globs[k] among them
        self.anchored = [pattern for pattern in self.globs if pattern.anchored]
        self.starts = tuple(pattern.start() for pattern in self.anchored)
        places = {id(pattern): place for place, pattern in enumerate(self.anchored)}
        self.slots = [places.get(id(pattern), -1) for pattern in self.globs]
        self.wildcard_chars = sum(p.wildcard_chars for p in patterns)
        self.set_tokens = sum(p.set_tokens for p in patterns)

    def step_states(self, states: tuple, name: str) -> tuple:
        """The states of the anchored globs (see starts) after one more name"""
        return tuple(pattern.step(state, name) if state else 0 for pattern, state in zip(self.anchored, states))

    def last_match(self, parts: List[str], name: str, is_dir: bool) -> Optional[bool]:
        """True when the last pattern that matches the entry ignores it, False when it re-includes it, None when no
        pattern matches. parts is the entry's directory relative to the file's directory."""
        rel = "/".join(list(parts) + [name])
        states = self.starts
        for part in parts:
            states = self.step_states(states, part)
        return self._last_match(rel, name, is_dir, lambda: states)

    def _last_match(self, rel: str, name: str, is_dir: bool, states_of) -> Optional[bool]:
        """See last_match; states_of() gives the states of the anchored globs for the entry's directory (None when
        none of them can match there)"""
        best = None

        def consider(candidates, test=None):
            nonlocal best
            for pattern in candidates:
                if best is not None and pattern.number <= best.number:
                    return
                if (is_dir or not pattern.dir_only) and (test is None or test(pattern)):
                    best = pattern
                    return

        if self.by_name:
            consider(self.by_name.get(name, ()))
        if self.by_path:
            consider(self.by_path.get(rel, ()))
        if self.by_suffix:
            consider(self.by_suffix.get(name.rpartition(".")[2], ()), lambda p: name.endswith(p.suffix))
        if self.suffix_any:
            consider(self.suffix_any, lambda p: name.endswith(p.suffix))
        if self.by_prefix:
            consider(self.by_prefix.get(name[:1], ()), lambda p: name.startswith(p.prefix))
        if self.globs:
            floor = -1 if best is None else best.number
            states = None
            for pattern, slot in zip(self.globs, self.slots):
                if pattern.number <= floor:
                    break
                if pattern.dir_only and not is_dir:
                    continue
                first = pattern.first
                if first is not None and first != (rel[0] if pattern.anchored else name[0]):
                    continue
                if not name.endswith(pattern.tail):
                    continue
                if slot < 0:
                    if not pattern.match((), name):
                        continue
                else:
                    if states is None:
                        states = states_of() or ()
                    if not states or not states[slot] or not pattern.accepts(pattern.step(states[slot], name)):
                        continue
                best = pattern
                break
        return None if best is None else not best.negated


def _decode(data) -> Tuple[str, bool]:
    """The text of a .gitignore (bytes decoded as file names are, so a pattern matches the byte-identical name the
    file system gives), cut at the last line break within MAX_FILE_BYTES; and whether it was cut"""
    if isinstance(data, str):
        data = data.encode(sys.getfilesystemencoding(), "surrogateescape")
    truncated = len(data) > MAX_FILE_BYTES
    if truncated:
        data = data[:data.rfind(b"\n", 0, MAX_FILE_BYTES) + 1]
    text = data.decode(sys.getfilesystemencoding(), "surrogateescape")
    if text.startswith("\ufeff"):
        text = text[1:]
    return text, truncated


def parse_gitignore(data) -> IgnoreFile:
    """Parse the text (str) or contents (bytes) of one .gitignore file with Git's rules: each line is cut at its first
    NUL, a trailing CR is dropped, then the trailing spaces that are not escaped; blank lines and lines starting with #
    yield nothing; a line longer than MAX_PATTERN_CHARS is skipped and counted (long_lines). A text longer than
    MAX_FILE_BYTES is read up to its last line break within the limit (truncated)."""
    text, truncated = _decode(data)
    patterns, long_lines, set_tokens = [], 0, 0
    for line in text.split("\n"):
        line = line.split("\0", 1)[0]
        if not line or line[0] == "#":
            continue
        if line.endswith("\r"):
            line = line[:-1]
        line = _trim_trailing_spaces(line)
        if not line:
            continue
        if len(line) > MAX_PATTERN_CHARS:
            long_lines += 1
            continue
        # Past the token cap no chain admits a pattern of this file, so its ranges are not expanded (bounded memory)
        pattern = _parse_pattern(len(patterns), line, set_tokens <= MAX_SET_TOKENS)
        if pattern is not None:
            patterns.append(pattern)
            set_tokens += pattern.set_tokens
    return IgnoreFile(patterns, long_lines, truncated)
