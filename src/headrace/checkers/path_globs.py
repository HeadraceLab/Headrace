"""Project-relative paths and the path globs of the rules file: normalizing paths, matching layer patterns, scopes and
ignore patterns. Split out of checkers/base.py, which re-exports every name."""
import os
import posixpath
import re
import stat
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Tuple

from ..globs import _Component, _glob_tokens, name_glob_match


# Whether the platform's path separator is the backslash (Windows): only there is a backslash in the name of an
# existing file a separator; elsewhere it is a character of the name (ruling V5 of 2026-11-13)
BACKSLASH_SEPARATES = os.sep == "\\"


def platform_slashes(path) -> str:
    """The path with its backslashes turned into / only where the platform's separator is the backslash
    (BACKSLASH_SEPARATES); elsewhere as given"""
    text = "" if path is None else str(path)
    return text.replace("\\", "/") if BACKSLASH_SEPARATES else text


def normalize_rel_path(path) -> str:
    """POSIX form of a project-relative path: backslashes become /, and a leading ./ and redundant separators are removed.
    Does not touch the file system. Repeated separators are collapsed before the leading ./ is stripped ('.//a' is 'a',
    and must not become '/a')."""
    return _collapsed(str(path or "").replace("\\", "/"))


def normalize_name(path) -> str:
    """The POSIX form of a name the check already judged (C07-6, K2 line 2): backslashes are separators only where the
    platform's separator is the backslash (platform_slashes), so a name that holds one on macOS or Linux keeps it, and
    the name is never moved into another directory by its own characters; a leading ./ and repeated separators are
    removed. Does not touch the file system"""
    return _collapsed(platform_slashes(path or ""))


def listed_slashes(path, root) -> str:
    """The path of an existing file as given, with its backslashes turned into / unless they belong to the name
    (ruling V5b of 2026-11-13): where the platform's separator is not the backslash, a path that holds one names the
    file of exactly that name when such a file exists (relative to root, the project root, or absolute); otherwise,
    and always where the backslash separates (platform_slashes), a backslash is a separator"""
    text = "" if path is None else str(path)
    if "\\" not in text or BACKSLASH_SEPARATES:
        return platform_slashes(text)
    try:
        if os.path.isfile(text if os.path.isabs(text) else os.path.join(os.fspath(root), text)):
            return text
    except (OSError, ValueError):
        pass
    return text.replace("\\", "/")


def normalize_listed_path(path, root) -> str:
    """normalize_rel_path for the path of an existing file (the scan's file list, a single-file check of a file, the
    staged content of a commit), its backslashes read by listed_slashes, so a name that holds one on macOS or Linux
    keeps it"""
    return _collapsed(listed_slashes(path or "", root))


def _collapsed(text: str) -> str:
    """normalize_rel_path after the separators are slashes: repeated / collapsed, a leading ./ removed, normpath"""
    text = re.sub(r"/{2,}", "/", text)
    while text.startswith("./"):
        text = text[2:]
    if not text or text == ".":
        return ""
    return posixpath.normpath(text)


def directory_form(path) -> Optional[str]:
    """If the caller's path literally denotes a directory, return its trailing form ("/", "/.", "/.."), otherwise None;
    backslashes are treated as /.

    Lexical normalization turns "x.py/." into "x.py", yet the file system treats it as the directory x.py itself (likewise
    "newdir/."): such a path must not be written as a file. check_new_code and safe_write share this test."""
    text = "" if path is None else str(path).replace("\\", "/")
    if text.endswith("/"):
        return "/"
    last = text.rsplit("/", 1)[-1]
    if last in (".", ".."):
        return "/" + last if "/" in text else last
    return None


def non_directory_parent(root, rel: str) -> Optional[str]:
    """The first ancestor of the project-relative path rel that exists but is not a directory (e.g. a.py in a.py/x.py);
    None if there is none.

    No file can be created under such a path (platforms report it differently: "not a directory" on POSIX, "path not
    found" on Windows), so each level is stat'ed in turn (following symlinks); the walk stops at the first ancestor that
    does not exist or cannot be stat'ed."""
    parts = [part for part in str(rel).split("/") if part]
    current = os.fspath(root)
    for index, part in enumerate(parts[:-1]):
        current = os.path.join(current, part)
        try:
            mode = os.stat(current).st_mode
        except (OSError, ValueError):
            return None
        if not stat.S_ISDIR(mode):
            return "/".join(parts[:index + 1])
    return None


class _PathGlob:
    """A compiled path glob (see compile_glob); match takes "/" + the project-relative POSIX path. A glob without
    wildcards matches that path itself and everything under it. Otherwise the path is split into components: "**" spans
    zero or more non-empty components, and any other glob component matches exactly one component (see _Component).
    The components are walked once per glob component, keeping the set of places reached, so the time is bounded by the
    number of glob components times the number of path components times the cost of one component match."""

    __slots__ = ("literal", "components")

    def __init__(self, text: str):
        if not any(ch in text for ch in "*?["):
            self.literal, self.components = text, ()
        else:
            self.literal = None
            self.components = tuple(None if segment == "**" else _Component(_glob_tokens(segment))
                                    for segment in text.split("/"))

    def match(self, path: str) -> bool:
        if not path.startswith("/"):
            return False
        rel = path[1:]
        if self.literal is not None:
            return rel == self.literal or rel.startswith(self.literal + "/")
        names = rel.split("/")
        reached = [True] + [False] * len(names)
        for component in self.components:
            if component is None:
                for index, name in enumerate(names):
                    if reached[index] and name:
                        reached[index + 1] = True
            else:
                reached = [False] + [reached[index] and component.match(name) for index, name in enumerate(names)]
            if not any(reached):
                return False
        return reached[-1]


def compile_path_glob(pattern: str) -> Optional[_PathGlob]:
    """Compile a path glob (matched against "/" + the project-relative POSIX path) without regular expressions.

    - "**" as a whole component matches zero or more components;
    - "*", "?" and "[...]" match within a single component, following fnmatch from 3.10 on, with [^...] also read as
      negation (see _char_set);
    - a pattern without wildcards means that directory (or file) itself and everything under it.
    An empty pattern returns None. Matching takes time proportional to the pattern length times the path length at
    most, whatever the number of * (see _PathGlob). Uncached: for a caller that keeps what it compiles (the entries of
    size.overrides, compiled once when the rules are loaded: rework R2-3 of 2026-11-13); compile_glob is the cached
    form.
    """
    text = normalize_rel_path(str(pattern).strip()).strip("/")
    if not text:
        return None
    return _PathGlob(text)


# compile_path_glob behind a shared cache of 1,024 patterns
compile_glob = lru_cache(maxsize=1024)(compile_path_glob)


def match_rel_path(compiled: Optional[_PathGlob], path: str) -> bool:
    """Whether the compiled glob (compile_path_glob, compile_glob; None for an empty pattern) matches path, a
    project-relative path normalized as glob_match does"""
    rel = normalize_rel_path(path).strip("/")
    return bool(compiled and rel and compiled.match("/" + rel))


def glob_match(pattern: str, path: str) -> bool:
    """Path glob matching (on component boundaries; see compile_path_glob)."""
    return match_rel_path(compile_glob(pattern), path)


def scope_parts(scope) -> Tuple[List[str], List[str]]:
    """(the globs, the exclusions) of scope: an entry that starts with ! is an exclusion, the text after its first !
    stripped of blanks (an empty one is left out); every other entry is a glob (see split_patterns)"""
    patterns = split_patterns(scope)
    exclusions = [pattern[1:].strip() for pattern in patterns if pattern.startswith("!")]
    return [pattern for pattern in patterns if not pattern.startswith("!")], [glob for glob in exclusions if glob]


def path_in_scope(scope, rel: str) -> bool:
    """Whether the project-relative path rel is inside scope (the scope of the rules file, a list of globs, or one
    comma-separated string of them): always True without a scope (None or empty); otherwise True when no exclusion
    matches it and any of the globs does, or the scope holds exclusions only (see scope_parts and glob_match; the rule
    of the workspace globs: the order is free and an exclusion always wins). As with layer patterns (see split_patterns), only a single string is split on commas;
    each item of a list is one glob. Here rather than in config so that the scanner can use it without importing
    config."""
    if not scope:
        return True
    globs, exclusions = scope_parts(scope)
    if any(glob_match(pattern, rel) for pattern in exclusions):
        return False
    return any(glob_match(pattern, rel) for pattern in globs) if globs else bool(exclusions)


def directory_in_scope(scope, rel: str) -> bool:
    """Whether a file under the project-relative directory rel may lie inside scope (path_in_scope): always without a
    scope; otherwise not when an exclusion holds everything below rel, and yes when the scope holds exclusions only, a
    glob matches a path below rel, or a glob's fixed leading directories lie at, below or above rel (a glob with no
    fixed leading directory may reach any). It errs towards inside: what it calls outside, no file of the scope is"""
    if not scope:
        return True
    globs, exclusions = scope_parts(scope)
    below = rel.rstrip("/") + "/-"
    if any(glob_match(pattern, below) and glob_match(pattern, below + "/-") for pattern in exclusions):
        return False
    return not globs or any(glob_match(pattern, below) or _fixed_meets(pattern, rel) for pattern in globs)


def _fixed_meets(pattern: str, rel: str) -> bool:
    """Whether the leading directories of pattern without a wildcard lie at, below or above rel (none: any)"""
    fixed = []
    for part in pattern.strip("/").split("/")[:-1]:
        if any(char in part for char in "*?["):
            break
        fixed.append(part)
    path, rel = "/".join(fixed), rel.strip("/")
    return not path or path == rel or path.startswith(rel + "/") or rel.startswith(path + "/")


def name_matches(pattern: str, name: str) -> bool:
    """Whether a name (without /) matches pattern: shared by the file-name branch of ignore_patterns, naming.ignore,
    duplication.ignore and test_presence.patterns without /; the same as name_glob_match (the verdict of
    fnmatch.fnmatchcase from 3.10 on, for example [z-a]* matches no name and [a--c]* is the same as [c]*)."""
    return name_glob_match(pattern, name)


def ignore_pattern_matches(pattern, rel: str) -> bool:
    """Whether an item of enforcement.ignore_patterns matches the project-relative path rel: glob matching on the
    POSIX path (the rule of layer patterns, see glob_match); a pattern without "/" is also matched against the file
    name itself (see name_matches). An empty pattern matches no file. Shared by the entry points
    (CoreChecker._should_ignore) and headrace rules check."""
    pattern = str(pattern).strip()
    if not pattern:
        return False
    rel = normalize_rel_path(rel)
    if glob_match(pattern, rel):
        return True
    return "/" not in pattern.replace("\\", "/") and name_matches(pattern, rel.rsplit("/", 1)[-1])


def split_patterns(value) -> list:
    """Layer patterns may be given as a comma-separated string or as a list (each item of a list is one pattern, and
    commas in it are not split)."""
    if isinstance(value, (list, tuple)):
        items = [str(v) for v in value]
    else:
        items = str(value or "").split(",")
    return [item.strip() for item in items if item and item.strip()]


_WILDCARDS = frozenset("*?[")


def literal_glob(path, at_start: bool = True) -> Optional[str]:
    """path (project-relative, as the scan lists it) as the glob every reader of the rules file reads as that path
    alone: the one escape of a glob written into a rules file (design K12, Fact B). *, ? and [ are each written as a
    set of one character ([*], [?], [[]); a blank at either end, which the readers strip, as a set of one character
    too ([ ]); and, at_start (the glob begins with path), a leading ! behind a / (a leading / is the project root,
    while scope, protect and rules check read a leading ! as an exclusion). A path no glob can name gives None: one
    that holds a backslash (every reader takes it for a separator, why_unnamed), is empty, or, at_start, that its
    readers would normalize into another (with ./, // or ..; a piece of a glob, not at_start, is not a path). A comma
    is no glob character: a writer of several patterns writes a list where one holds a comma (pattern_value).
    path_of_literal_glob reads the glob back"""
    text = "" if path is None else str(path)
    if not text or "\\" in text or (at_start and normalize_rel_path(text) != text):
        return None
    shown = [f"[{char}]" if char in _WILDCARDS else char for char in text]
    for index in (0, len(text) - 1):
        if text[index].isspace():
            shown[index] = f"[{text[index]}]"
    if at_start and text[0] == "!":
        shown[0] = "/!"
    return "".join(shown)


def path_of_literal_glob(glob) -> Optional[str]:
    """The path a glob of literal_glob names (its inverse, so the round trip is testable): a leading / before ! left
    out and each set of one character read as that character; None for a glob that holds a wildcard (it names more
    than one path)"""
    text = str(glob or "")
    text = text[1:] if text.startswith("/!") else text
    found, index = [], 0
    while index < len(text):
        char = text[index]
        if char == "[" and text[index + 2:index + 3] == "]" and text[index + 1:index + 2] not in ("", "!", "^"):
            found.append(text[index + 1])
            index += 3
            continue
        if char in _WILDCARDS:
            return None
        found.append(char)
        index += 1
    return "".join(found)


def why_unnamed(path) -> str:
    """Why no glob of the rules file can name path (literal_glob gives None for it)"""
    text = "" if path is None else str(path)
    if "\\" in text:
        return "it holds a backslash, which every reader of a glob of the rules file takes for a separator"
    return "every reader of a glob of the rules file would read it as another path"


def pattern_value(globs):
    """Several globs as a key of the rules file that takes one or a list (a layer's pattern) holds them, so that
    split_patterns reads back these globs: one string joined by ", ", the form init has always written, unless a glob
    holds a comma, which a string is split on: then the list (the lead's ruling 9 of design K12)"""
    globs = [str(glob) for glob in globs]
    return globs if any("," in glob for glob in globs) else ", ".join(globs)


def names_nothing(pattern, root, anywhere: bool = False, folded: bool = False) -> Optional[str]:
    """Why the fixed leading part of a path glob of the rules file names nothing in the project at root, or None (the
    lead's ruling of 2026-12-01 on so-answers: one answer for every glob key, which rules check says once). The fixed
    part is the components before the first wildcard, read as every glob of the rules file is (a leading / is the
    project root; an exclusion's leading ! is not part of it), with .. folded; a glob without a fixed part names no
    place and is not judged, nor a bare name where the key reads it as a file name anywhere (anywhere). Each component
    is compared in the key's comparison (config_keys.GLOB_COMPARISON): its exact case and Unicode form
    (NFC), as glob matching compares, or folded (protect), so the answer is the same on every file system. The
    reason names the first path that is not there, with DID_YOU_MEAN when exactly one directory there has a close
    name (the hint scope's error gave before)."""
    text = str(pattern or "").strip()
    text = normalize_rel_path(text[1:].strip() if text.startswith("!") else text)  # as glob_match reads it
    if "/" not in text and anywhere:  # a file name at any depth (the key's comparison: ignore_patterns)
        return None
    given = [part for part in text.split("/") if part]
    parts: List[str] = []
    for part in given:
        if _WILDCARDS & set(part):
            break
        if part == "..":
            if not parts:
                return "it leads out of the project"
            parts.pop()
        elif part != ".":
            parts.append(part)
    place = Path(root)
    for index in range(len(parts)):
        found = _named_there(place, parts[index], root, folded)
        if found is _UNTOLD:
            return None  # whether it names something cannot be told: not judged (IT-1, invariant C)
        if found is None:
            plain = "." not in given and ".." not in given  # the hint rebuilds the entry as written
            close = _close_directories(place, parts[index]) if plain else []
            hint = DID_YOU_MEAN.format(entry="/".join(given[:index] + close + given[index + 1:])) \
                if len(close) == 1 else ""
            leading = " (a leading / is the project root, not this machine's)" if text.startswith("/") else ""
            return f"{'/'.join(parts[:index + 1])} is not in the project{leading}{hint}"
        place = place / found  # the entry as it is on disk: a folded name walks on by its real one (Linux)
    return None


DID_YOU_MEAN = " (did you mean '{entry}'?)"


_UNTOLD = object()  # _named_there's answer when the directory cannot be listed


def _named_there(parent: Path, name: str, root, folded: bool = False):
    """The entry of parent that name names in the comparison (its real name on disk), None when there is none (also
    when parent is a file: nothing is there), or _UNTOLD when whether it is there cannot be told
    (unsearchable.listing, the one answer to "can this directory be listed")"""
    from ..unsearchable import CANNOT_TELL, listing

    def form(text: str) -> str:
        text = unicodedata.normalize("NFC", text)
        return text.casefold() if folded else text
    told = listing(parent, root)
    if told.answer == CANNOT_TELL:
        return _UNTOLD
    return next((entry for entry in sorted(told.names) if form(entry) == form(name)), None)


def _close_directories(parent: Path, name: str) -> List[str]:
    """The directories in parent (no hidden one, no symbolic link) within one edit of name, two for a name of six
    characters or more (a swap of two neighbours counts one)"""
    limit = 2 if len(name) >= 6 else 1
    try:
        entries = list(os.scandir(parent))
    except OSError:
        return []
    return sorted(entry.name for entry in entries if not entry.name.startswith(".") and not entry.is_symlink()
                  and entry.is_dir() and _within(entry.name, name, limit))


def _within(a: str, b: str, limit: int) -> bool:
    """Whether at most limit edits turn a into b: insertions, deletions, substitutions and swaps of neighbours
    (optimal string alignment). Only the cells within limit of the diagonal are computed (a cell farther away costs
    more than limit), so the work is the names' length times the limit, not the product of their lengths (C07-12)"""
    if abs(len(a) - len(b)) > limit:
        return False
    over = limit + 1
    before: dict = {}
    previous = {j: j for j in range(min(len(b), limit) + 1)}
    for i in range(1, len(a) + 1):
        row = {}
        for j in range(max(0, i - limit), min(len(b), i + limit) + 1):
            if j == 0:
                row[j] = i
                continue
            cost = 0 if a[i - 1] == b[j - 1] else 1
            value = min(previous.get(j, over) + 1, row.get(j - 1, over) + 1, previous.get(j - 1, over) + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                value = min(value, before.get(j - 2, over) + 1)
            row[j] = min(value, over)
        before, previous = previous, row
    return previous.get(len(b), over) <= limit
