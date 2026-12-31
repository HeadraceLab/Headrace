"""
Gitignore - the repository's .gitignore files, read under per-chain caps and matched without regular expressions

A path's verdict depends only on the .gitignore files from the project root down to its directory (its ancestor
chain), admitted root first under the caps below, so every walk and every single-file lookup agree whatever their
order. Within one file the last matching pattern decides; among the files of a chain, the deepest file with a matching
pattern decides. Patterns follow Git's syntax (gitignore(5)); names are compared case-sensitively and as the file system
stores them. The index of Git is not read, nor .git/info/exclude, core.excludesFile, files above the project root or
symlinked .gitignore files.

Depends only on globs (the component-level matcher), log, gitignore_patterns (the pattern parser split out of it,
which depends only on globs and log) and repository_files (the one reader of a file the repository names, which
imports only log and safe_io), so the walks can use it without an import cycle.
"""

import hashlib
import os
import stat
import sys
import threading
import time
from collections import OrderedDict
from typing import Dict, List, Optional, Tuple

from .globs import _ANY, _STAR, _CharSet, _Component  # noqa: F401  (still offered by gitignore)
from .log import write_log
from .repository_files import FILE_KINDS, DIRECTORY, NOT_REGULAR, read_repository_file
from .gitignore_patterns import (MAX_CHAIN_FILES,  # noqa: F401  (re-exported: moved to gitignore_patterns)
                                 MAX_PATTERNS, MAX_WILDCARD_CHARS, MAX_SET_TOKENS, MAX_EXPANDED_RANGE,
                                 WIDE_RANGE_TOKENS, MAX_PATTERN_CHARS, MAX_FILE_BYTES, _POSIX_CLASSES, _Never,
                                 _trim_trailing_spaces, _char_set_at, _component_tokens, Pattern, _literal,
                                 _parse_pattern, IgnoreFile, _decode, parse_gitignore)

GITIGNORE_NAME = ".gitignore"

# A cached parse is trusted on its file fingerprint alone only when the file's modification time was already this
# many seconds old when it was read (the same window as incremental.RACY_WINDOW)
RACY_WINDOW = 2.0
PARSE_CACHE_SIZE = 4096
# Directories whose any-depth match states an index keeps (GitignoreIndex._dir_states); a directory's states are carried
# from its parent's, so a walk that enters directories from the top steps each pattern once per directory
STATE_CACHE_SIZE = 256

# Cap kinds, in the order limits_reached() reports them
_FILES, _PATTERNS, _WILDCARDS, _TOKENS, _SIZE, _LONG = "files", "patterns", "wildcards", "tokens", "size", "long"
_KINDS = (_FILES, _PATTERNS, _WILDCARDS, _TOKENS, _SIZE, _LONG)


# ---------- Reading, with a process-level parse cache ----------

class _Source:
    """One .gitignore read: its project-relative path, size, content digest and parse"""

    __slots__ = ("rel_path", "size", "digest", "parsed")

    def __init__(self, rel_path: str, size: int, digest: str, parsed: IgnoreFile):
        self.rel_path = rel_path
        self.size = size
        self.digest = digest
        self.parsed = parsed


class _CacheEntry:
    __slots__ = ("fingerprint", "mtime_ns", "read_ns", "size", "digest", "parsed")

    def __init__(self, fingerprint, mtime_ns, read_ns, size, digest, parsed):
        self.fingerprint = fingerprint
        self.mtime_ns = mtime_ns
        self.read_ns = read_ns
        self.size = size
        self.digest = digest
        self.parsed = parsed


_PARSE_CACHE: "OrderedDict[str, _CacheEntry]" = OrderedDict()
_PARSE_CACHE_LOCK = threading.Lock()


def _fingerprint(st) -> tuple:
    return (st.st_mtime_ns, st.st_size, st.st_ino, st.st_ctime_ns)


def _trusted(entry: _CacheEntry, st) -> bool:
    """The cached parse may be used without reading the file: its fingerprint is unchanged and its modification time
    lay outside RACY_WINDOW when it was read (as IncrementalScanner.is_changed decides)"""
    return entry.fingerprint == _fingerprint(st) and entry.mtime_ns < entry.read_ns - int(RACY_WINDOW * 1e9)


# A .gitignore is read by the one reader of repository files, without following a link and without blocking, up to
# MAX_FILE_BYTES and one byte more (the head: a larger file is cut at its last line break within the limit)
_GITIGNORE = FILE_KINDS["gitignore"]


def _load(path: str, rel_path: str, st) -> Optional[_Source]:
    """The parse of the regular file at path (st its lstat), through the parse cache; None when it cannot be read"""
    with _PARSE_CACHE_LOCK:
        entry = _PARSE_CACHE.get(path)
        if entry is not None:
            _PARSE_CACHE.move_to_end(path)
    if entry is not None and _trusted(entry, st):
        return _Source(rel_path, entry.size, entry.digest, entry.parsed)
    read_ns = time.time_ns()
    read = read_repository_file(os.path.dirname(path), os.path.basename(path), _GITIGNORE)
    refusal = read.refusal
    if refusal is not None:
        if refusal.kind not in (NOT_REGULAR, DIRECTORY):  # no regular file is passed over in silence
            error = refusal.error
            reason = (error.strerror or type(error).__name__) if isinstance(error, OSError) else refusal.reason
            write_log(f"cannot read {rel_path}: {reason}", "debug")
        return None
    # the stamp is the lstat of the look before the read (st): a file changed since then has another stamp at the
    # next look, so its parse is read again and never trusted
    fst, data = st, read.data
    digest = hashlib.blake2b(data, digest_size=16).hexdigest()
    if entry is not None and entry.size == fst.st_size and entry.digest == digest:
        parsed = entry.parsed
    else:
        parsed = parse_gitignore(data)
    with _PARSE_CACHE_LOCK:
        _PARSE_CACHE[path] = _CacheEntry(_fingerprint(fst), fst.st_mtime_ns, read_ns, fst.st_size, digest, parsed)
        _PARSE_CACHE.move_to_end(path)
        while len(_PARSE_CACHE) > PARSE_CACHE_SIZE:
            _PARSE_CACHE.popitem(last=False)
    return _Source(rel_path, fst.st_size, digest, parsed)


# ---------- The chain records and the index ----------

class _Record:
    """A directory's place on its ancestor chain: the parent's record, its own admitted patterns (an IgnoreFile, or
    None) and the totals along the chain that the caps bound"""

    __slots__ = ("rel_dir", "parent", "source", "file", "offset", "depth", "files", "patterns", "wildcards", "tokens",
                 "full")

    def __init__(self, rel_dir: str, parent: "Optional[_Record]"):
        self.rel_dir = rel_dir
        self.parent = parent
        self.source: Optional[_Source] = None
        self.file: Optional[IgnoreFile] = None
        self.offset = len(rel_dir) + 1 if rel_dir else 0
        self.depth = rel_dir.count("/") + 1 if rel_dir else 0
        if parent is None:
            self.files = self.patterns = self.wildcards = self.tokens = 0
            self.full = False
        else:
            self.files, self.patterns = parent.files, parent.patterns
            self.wildcards, self.tokens, self.full = parent.wildcards, parent.tokens, parent.full


_LOOKUP = object()
_REPORTED: set = set()
_REPORTED_LOCK = threading.Lock()


def _parent_dir(rel_dir: str) -> str:
    return rel_dir.rpartition("/")[0]


def _join(rel_dir: str, name: str) -> str:
    return f"{rel_dir}/{name}" if rel_dir else name


class GitignoreIndex:
    """The .gitignore files of one project, read as the walks enter directories, with the verdict for each entry.

    The walks call begin_listing() once per listing and enter(rel_dir, gitignore_entry) for every directory they
    enter (gitignore_entry is the DirEntry of the directory's .gitignore from the listing, or None when there is
    none), then ignores_entry(rel_dir, name, is_dir) for each child. Single-file lookups call ignores_path(rel_path),
    which validates every ancestor's .gitignore through the parse cache and stops reading at the first ancestor that
    is not a real directory. signature() lists (path, size, digest) of every .gitignore the last listing read."""

    def __init__(self, root):
        self.root = None if root is None else os.path.abspath(os.fspath(root))
        self._texts: Optional[Dict[str, _Source]] = None
        self._records: Dict[str, _Record] = {}
        self._lock = threading.Lock()
        self._limits: Dict[str, list] = {}
        self._limited: Dict[str, set] = {}  # the paths of each list of _limits, each once (repair line R-E)
        self._long_count: Dict[str, int] = {}
        self._listed: Dict[str, _Record] = {}
        # {record: its _dir_states}, the most recently used STATE_CACHE_SIZE directories; _last_states is the last one
        self._states: "OrderedDict[_Record, dict]" = OrderedDict()
        self._last_states: tuple = (None, None)

    @classmethod
    def from_texts(cls, texts: dict) -> "GitignoreIndex":
        """An index over the given .gitignore texts (str or bytes) keyed by project-relative directory ("" for the
        root), without reading the file system; every ancestor counts as a real directory"""
        index = cls(None)
        index._texts = {}
        for rel_dir, data in texts.items():
            rel_dir = rel_dir.strip("/")
            raw = data if isinstance(data, bytes) else str(data).encode(sys.getfilesystemencoding(), "surrogateescape")
            index._texts[rel_dir] = _Source(_join(rel_dir, GITIGNORE_NAME), len(raw),
                                            hashlib.blake2b(raw[:MAX_FILE_BYTES + 1], digest_size=16).hexdigest(),
                                            parse_gitignore(raw[:MAX_FILE_BYTES + 1]))
        return index

    # ----- sources -----

    def _source(self, rel_dir: str, entry=_LOOKUP) -> Optional[_Source]:
        """The current .gitignore of rel_dir: from the texts, from the listing's entry, or by one lstat"""
        rel_path = _join(rel_dir, GITIGNORE_NAME)
        if self._texts is not None:
            return self._texts.get(rel_dir)
        if self.root is None or entry is None:
            return None
        path = os.path.join(self.root, *rel_path.split("/"))
        try:
            if entry is _LOOKUP:
                st = os.lstat(path)
            else:
                if not entry.is_file(follow_symlinks=False):
                    return None
                st = entry.stat(follow_symlinks=False)
        except OSError as error:
            if not isinstance(error, FileNotFoundError):
                write_log(f"cannot read {rel_path}: {error.strerror or type(error).__name__}", "debug")
            return None
        if not stat.S_ISREG(st.st_mode):
            return None
        return _load(path, rel_path, st)

    # ----- records -----

    def _build(self, rel_dir: str, parent: Optional[_Record], source: Optional[_Source]) -> _Record:
        existing = self._records.get(rel_dir)
        if existing is not None and existing.parent is parent and existing.source is source:
            return existing
        if existing is not None and source is not None and existing.parent is parent and existing.source is not None \
                and existing.source.parsed is source.parsed:
            return existing
        record = _Record(rel_dir, parent)
        if source is not None:
            self._admit(record, source)
        with self._lock:
            self._records[rel_dir] = record
        return record

    def _admit(self, record: _Record, source: _Source) -> None:
        """Admit the patterns of source to record under the caps of its chain"""
        record.source = source
        parsed = source.parsed
        if record.full:
            if parsed.patterns:
                self._limit(_PATTERNS if record.patterns >= MAX_PATTERNS else
                            _WILDCARDS if record.wildcards >= MAX_WILDCARD_CHARS else _TOKENS, source.rel_path)
            return
        if record.files >= MAX_CHAIN_FILES:
            self._limit(_FILES, source.rel_path)
            return
        record.files += 1
        if parsed.truncated:
            self._limit(_SIZE, source.rel_path)
        if parsed.long_lines:
            self._limit(_LONG, source.rel_path, parsed.long_lines)
        count = len(parsed.patterns)
        if (record.patterns + count <= MAX_PATTERNS and record.wildcards + parsed.wildcard_chars <= MAX_WILDCARD_CHARS
                and record.tokens + parsed.set_tokens <= MAX_SET_TOKENS):
            record.file = parsed if parsed.patterns else None
            record.patterns += count
            record.wildcards += parsed.wildcard_chars
            record.tokens += parsed.set_tokens
            return
        admitted, kind = [], None
        for pattern in parsed.patterns:
            if record.patterns + 1 > MAX_PATTERNS:
                kind = _PATTERNS
            elif record.wildcards + pattern.wildcard_chars > MAX_WILDCARD_CHARS:
                kind = _WILDCARDS
            elif record.tokens + pattern.set_tokens > MAX_SET_TOKENS:
                kind = _TOKENS
            if kind is not None:
                break
            admitted.append(pattern)
            record.patterns += 1
            record.wildcards += pattern.wildcard_chars
            record.tokens += pattern.set_tokens
        record.full = True
        self._limit(kind, source.rel_path)
        record.file = IgnoreFile(admitted) if admitted else None

    def _record(self, rel_dir: str) -> _Record:
        """The record of rel_dir: the one the listing entered, or one built by looking at every ancestor"""
        record = self._records.get(rel_dir)
        if record is not None:
            return record
        return self._chain(rel_dir.split("/") if rel_dir else [])[0]

    def _chain(self, parts: List[str]) -> Tuple[_Record, bool]:
        """The record of the directory parts, every ancestor validated; and whether all of them are real directories
        (reading stops at the first one that is not: its records and those below it hold no file of their own)"""
        record = self._build("", None, self._source(""))
        real = True
        rel_dir = ""
        for name in parts:
            rel_dir = _join(rel_dir, name)
            if real and self.root is not None:
                try:
                    real = stat.S_ISDIR(os.lstat(os.path.join(self.root, *rel_dir.split("/"))).st_mode)
                except OSError:
                    real = False
            if real:
                record = self._build(rel_dir, record, self._source(rel_dir))
            else:
                record = _Record(rel_dir, record)
        return record, real

    # ----- the walks -----

    def begin_listing(self) -> dict:
        """Start a listing: returns the listing's own record of the directories it enters (pass it to enter and
        signature, so that concurrent listings never mix their entries); signature() without it describes the
        listing begun last"""
        listing: dict = {}
        with self._lock:
            self._listed = listing
        return listing

    def enter(self, rel_dir: str, gitignore_entry=_LOOKUP, listing: Optional[dict] = None) -> None:
        """Record the directory rel_dir that a walk enters; gitignore_entry is the DirEntry of its .gitignore from the
        listing, or None when the listing holds none (omitted: one lstat); listing is the record begin_listing
        returned (omitted: the listing begun last)"""
        rel_dir = rel_dir.strip("/")
        parent = None if not rel_dir else self._record(_parent_dir(rel_dir))
        record = self._build(rel_dir, parent, self._source(rel_dir, gitignore_entry))
        with self._lock:
            (self._listed if listing is None else listing)[rel_dir] = record

    def signature(self, listing: Optional[dict] = None) -> List[tuple]:
        """(project-relative path, size, blake2b digest) of every .gitignore that a listing read (the one begin_listing
        returned, or the listing begun last), sorted"""
        with self._lock:
            records = list((self._listed if listing is None else listing).values())
        return sorted((r.source.rel_path, r.source.size, r.source.digest) for r in records if r.source is not None)

    # ----- verdicts -----

    def ignores_entry(self, rel_dir: str, name: str, is_dir: bool) -> bool:
        """Whether the entry name of the directory rel_dir is ignored by the .gitignore files of its chain (the deepest
        file with a matching pattern decides; within a file, the last match). Exclusion of an ancestor is not
        examined: the walks never enter an excluded directory, and ignores_path examines the ancestors first."""
        rel_dir = rel_dir.strip("/")
        return self._verdict(self._record(rel_dir), rel_dir, name, is_dir)

    def _verdict(self, record: _Record, rel_dir: str, name: str, is_dir: bool) -> bool:
        full = _join(rel_dir, name)
        directory, states = record, None
        while record is not None:
            ignore_file = record.file
            if ignore_file is not None:

                def states_of(owner=record):
                    nonlocal states
                    if states is None:
                        states = self._dir_states(directory)
                    return states.get(owner)

                found = ignore_file._last_match(full[record.offset:], name, is_dir, states_of)
                if found is not None:
                    return found
            record = record.parent
        return False

    def _dir_states(self, record: _Record) -> dict:
        """{each record of the chain whose file holds anchored globs: their states (IgnoreFile.starts) after the names
        from that record's directory down to record's}, leaving out the records none of whose globs can still match.
        Carried from the nearest ancestor whose states are cached, so a walk that enters directories from the top
        steps each pattern once per directory."""
        last = self._last_states
        if last[0] is record:
            return last[1]
        chain, states = [], None
        with self._lock:
            ancestor = record
            while ancestor is not None:
                states = self._states.get(ancestor)
                if states is not None:
                    self._states.move_to_end(ancestor)
                    break
                chain.append(ancestor)
                ancestor = ancestor.parent
        computed = []
        for current in reversed(chain):
            if current.parent is None:
                states = {}
            else:
                name = current.rel_dir.rpartition("/")[2]
                stepped = {}
                for owner, masks in states.items():
                    masks = owner.file.step_states(masks, name)
                    if any(masks):
                        stepped[owner] = masks
                states = stepped
            if current.file is not None and current.file.anchored:
                states[current] = current.file.starts
            computed.append((current, states))
        with self._lock:
            for current, found in computed:
                self._states[current] = found
            while len(self._states) > STATE_CACHE_SIZE:
                self._states.popitem(last=False)
        self._last_states = (record, states)
        return states

    def ignores_path(self, rel_path: str, is_dir: bool = False) -> bool:
        """Whether the project-relative path is ignored: an ignored ancestor ignores everything below it (Git cannot
        re-include a path below an excluded directory). The ancestors are matched as directories and the path itself
        as is_dir says. The .gitignore of each ancestor is validated; at the first ancestor that is not a real
        directory (a symlink, a file, a missing directory) no further .gitignore is read."""
        parts = [part for part in str(rel_path).split("/") if part not in ("", ".")]
        if not parts:
            return False
        record = self._build("", None, self._source(""))
        real = True
        rel_dir = ""
        for index, name in enumerate(parts):
            last = index == len(parts) - 1
            if self._verdict(record, rel_dir, name, is_dir if last else True):
                return True
            if last:
                break
            rel_dir = _join(rel_dir, name)
            if real and self.root is not None:
                try:
                    real = stat.S_ISDIR(os.lstat(os.path.join(self.root, *rel_dir.split("/"))).st_mode)
                except OSError:
                    real = False
            record = self._build(rel_dir, record, self._source(rel_dir)) if real else _Record(rel_dir, record)
        return False

    # ----- caps reached -----

    def _limit(self, kind: Optional[str], rel_path: str, count: int = 0) -> None:
        if kind is None:
            return
        with self._lock:
            paths = self._limits.setdefault(kind, [])
            listed = self._limited.setdefault(kind, set())
            first = not paths
            if rel_path not in listed:
                listed.add(rel_path)
                paths.append(rel_path)
                self._long_count[kind] = self._long_count.get(kind, 0) + count
        if first:
            key = (self.root, kind)
            with _REPORTED_LOCK:
                seen = key in _REPORTED
                _REPORTED.add(key)
            write_log(self._limit_text(kind), "debug" if seen else "warning")

    def _limit_text(self, kind: str) -> str:
        with self._lock:
            paths = list(self._limits.get(kind, ()))
            count = self._long_count.get(kind, 0)
        shown = ", ".join(paths[:5]) + (", ..." if len(paths) > 5 else "")
        if kind == _FILES:
            return f"more than {MAX_CHAIN_FILES} .gitignore files on one path; the deeper files were not read: {shown}"
        if kind == _PATTERNS:
            return (f"the .gitignore files on one path hold more than {MAX_PATTERNS} patterns; the rest were not read: "
                    f"{shown}")
        if kind == _WILDCARDS:
            return (f"the .gitignore files on one path hold more than {MAX_WILDCARD_CHARS // 1024} KB of wildcard "
                    f"patterns; the rest were not read: {shown}")
        if kind == _TOKENS:
            return (f"the .gitignore files on one path hold more than {MAX_SET_TOKENS} ? and character-set tokens; the "
                    f"rest were not read: {shown}")
        if kind == _SIZE:
            return f".gitignore files larger than {MAX_FILE_BYTES // 1024} KB were read up to the limit: {shown}"
        return f"patterns longer than {MAX_PATTERN_CHARS} characters were not read: {count} in {shown}"

    def limits_reached(self) -> List[str]:
        """The texts of the caps this index reached, one per kind"""
        with self._lock:
            kinds = [kind for kind in _KINDS if self._limits.get(kind)]
        return [self._limit_text(kind) for kind in kinds]
