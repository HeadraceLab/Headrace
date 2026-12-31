"""
Rust glob re-exports - where a path stops at a file only because the file holds a glob use, the file that defines the
name (row F24)

A mixin of RustModuleIndex. RustModuleIndex._settle keeps a path at a file that neither declares the path's next name
nor binds it with a named use when the file holds a glob use (or an item macro): the name may come in through the
glob. At that point (the glob fallback, and only there) _through_globs collects the defining files reachable through
the file's file-level globs (a glob written in an inline module of the file is not followed): a globbed module binds
the name when it is a pub (pub(...)) item or module at its top level, a name a pub use of its own binds, or a
#[macro_export] macro at a crate root; a globbed module that does not bind it passes on the names of its own pub globs
(nested globs). When exactly one defining file remains the path settles there (and follows that file's own re-exports
as usual); otherwise it stays at the file that holds the globs, as before: several candidates (cfg twins), none (a glob
of another crate, a name an item macro may generate, a private item), or scan entries without the names a module binds
at its top level (top_names, public_imports: an earlier scan, another tool). Two candidates of which one only
re-exports the other's item (a pub use that resolves, without following globs, to the facade or to another candidate)
are one item. The glob search of one look-up makes at most GLOB_SEARCH_BUDGET resolutions (finding 14-1): one that
would make more leaves the path at the file that holds the globs, and the look-up's importer is noted for its check's
skipped_checks (glob_search_cut). It imports only rust_entries from the package.
"""
import contextlib
import copy
import threading
from typing import Dict, Iterable, List, Optional, Set, Tuple

from .rust_entries import RUST_SUFFIX, _aliases_and_scopes, _entry_names, _normalize


class _Watch:
    """What a search touched: the (path, importer) pairs it resolved, whether a resolution was cut short (the hop
    limit, or a pair already being followed), and the highest hop count it reached"""
    __slots__ = ("pairs", "cut", "top")

    def __init__(self):
        self.pairs: Set[Tuple[str, str]] = set()
        self.cut = False
        self.top = 0


def _watch_on(view, watch: _Watch, limit: int) -> None:
    """Make view (a copy of an index) report every resolution and settle it runs to watch"""
    cls = type(view)

    def resolve(path, importer, hops, visited, scope=None):
        watch.pairs.add((path, importer))
        watch.top = max(watch.top, hops)
        watch.cut = watch.cut or hops > limit or (path, importer) in visited
        return cls._resolve(view, path, importer, hops, visited, scope)

    def settle(file, rest, hops, visited):
        watch.top = max(watch.top, hops)
        return cls._settle(view, file, rest, hops, visited)
    view._resolve, view._settle, view._watch = resolve, settle, watch


# The most resolutions (each glob path a search follows, and each use its dedupe reads) the glob search of one
# look-up makes, the searches nested in it included (finding 14-1, ruling C5 of 2026-12-12): at least one hundred times
# the most any look-up made on the Rust projects measured (STATE.md of repair/rd1-20261212). The lead moves it into
# budgets.py (line R-E) on the join.
GLOB_SEARCH_BUDGET = 1000
# The skipped_checks note of a Rust file one of whose look-ups was cut there (DependencyChecker.check, cut_notes):
# the checks that read the file's own look-ups, its layer dependencies and its forbidden packages (whose look-up,
# external_path, the budget cuts as well); {budget} is GLOB_SEARCH_BUDGET
GLOB_SEARCH_NOTE = ("layer dependencies and forbidden packages for Rust (the search through glob uses for a name of "
                    "one of this file's use paths stopped at its limit of {budget} steps: the path stays at the file "
                    "that holds the globs)")
# The words of the cut of the dependency edges of a project when it is one importer's look-up that the budget cut
# (resolution.edge_cut_files finds them once a load, resolution.edge_cut says them; edge_search_note writes it): {file}
# names the importer, {budget} is GLOB_SEARCH_BUDGET
EDGE_SEARCH_NOTE = ("dependency edges of Rust files and the dependency cycles found on them (the search through glob "
                    "uses for a name of a use path of {file} stopped at its limit of {budget} steps: the path stays at "
                    "the file that holds the globs, so an edge the search would have given, and a cycle through it, "
                    "may be missing)")


def edge_search_note(file: str, shown=None) -> str:
    """EDGE_SEARCH_NOTE for the importer file, by its path, whole at any length (the designer's letter 8 (a) of 2026-12-24),
    written by shown when it is given (the notes of generate_rules: design K12, line Q). Several importers are said by the
    one note of every cut of the edges (resolution.edge_cut)"""
    return EDGE_SEARCH_NOTE.format(file=file if shown is None else shown(file), budget=GLOB_SEARCH_BUDGET)


# The glob search running in this thread: its _Budget (shared by the searches nested in it), and the importer of the
# look-up it serves; a thread's state, never the index's, so two threads on one index do not share them
_running = threading.local()


@contextlib.contextmanager
def searches_cut():
    """Within the block, the list given receives the importer of every look-up whose glob search this thread cut at
    GLOB_SEARCH_BUDGET (the searches of one check: DependencyChecker.check); a block inside another passes its cuts
    on to the outer one"""
    outer = getattr(_running, "seen", None)
    seen: List[str] = []
    _running.seen = seen
    try:
        yield seen
    finally:
        _running.seen = outer
        if outer is not None:
            outer.extend(seen)


def note_cut(importer: str) -> None:
    """Tell the searches_cut block running in this thread, if any, that a look-up of importer was cut (an answer kept
    from a cut look-up, read again)"""
    seen = getattr(_running, "seen", None)
    if seen is not None:
        seen.append(importer)


def cut_notes(cut: Iterable[str]) -> List[str]:
    """[GLOB_SEARCH_NOTE] when cut names a look-up whose glob search was cut, [] otherwise"""
    return [GLOB_SEARCH_NOTE.format(budget=GLOB_SEARCH_BUDGET)] if list(cut) else []


class _Budget:
    """The resolutions the outermost glob search of a look-up has made, and whether it wanted more than
    GLOB_SEARCH_BUDGET"""
    __slots__ = ("spent", "exhausted")

    def __init__(self):
        self.spent = 0
        self.exhausted = False


def _spend() -> bool:
    """Count one resolution of the glob search running in this thread; False when the budget is spent"""
    budget = getattr(_running, "budget", None)
    if budget is None:
        return True
    budget.spent += 1
    if budget.spent > GLOB_SEARCH_BUDGET:
        budget.exhausted = True
        return False
    return True


class _Unknown(Exception):
    """A module the search reaches has no top-level names recorded: what it binds cannot be told"""


def _visible_tables(entry: Dict, recorded: List, inline: set) -> Tuple[List, Optional[Tuple]]:
    """(the glob uses of a scan entry as (segments without the final *, the inline module they are written in),
    globs of the file's own inline modules left out; (the names it binds visibly at top level, the names its pub uses
    bind, the segments of its pub globs) or None when the entry records no top_names)"""
    aliases, scopes = _aliases_and_scopes(entry)
    public = set(entry.get("public_imports") or ())
    globs, pub_globs, pub_uses = [], [], set()
    for number, imported in enumerate(recorded):
        segments = tuple(str(imported).split("::"))
        scope = scopes.get(number, "")
        if segments[-1] == "*":
            if not (segments[0] == "self" and all(segment in inline for segment in segments[1:-1])):
                globs.append((segments[:-1], scope))
            if number in public and not scope:
                pub_globs.append(segments[:-1])
        elif segments[-1]:
            pending = aliases.get(str(imported))
            bound = pending.popleft() if pending else segments[-1]
            if number in public and not scope:
                pub_uses.add(bound[2:] if bound.startswith("r#") else bound)
    names = entry.get("top_names")
    if not isinstance(names, list):
        return globs, None
    items = {str(item[0]) for item in names if isinstance(item, (list, tuple)) and len(item) > 1 and item[1]}
    return globs, (frozenset(items | pub_uses), frozenset(pub_uses), pub_globs)


class _GlobFollow:
    """The glob tables of RustModuleIndex and the search at its glob fallback (see the module docstring)"""

    # How many re-exports a path is followed through (RustModuleIndex sets it to its own limit)
    _HOP_LIMIT = 8

    def _index_globs(self, entries: Iterable, imports: Optional[Dict[str, Iterable[str]]],
                     exported: Dict[str, List[str]]) -> None:
        """The glob uses of each file, what each file binds visibly at its top level, and the #[macro_export] macros
        each crate root holds (part of RustModuleIndex.__init__)"""
        self._glob_uses: Dict[str, List[Tuple[Tuple[str, ...], str]]] = {}
        self._visible: Dict[str, Tuple[frozenset, frozenset, List[Tuple[str, ...]]]] = {}
        # (facade, name) -> (the defining files a search that started fresh found, the (path, importer) pairs it
        # touched, what it recorded); None in a view that keeps no memo
        self._glob_memo: Optional[Dict[Tuple[str, str], tuple]] = {}
        self._watch: Optional[_Watch] = None
        # The importers (or, for a search no look-up started, the files holding the globs) whose glob search was cut
        # at GLOB_SEARCH_BUDGET
        self._glob_cuts: Set[str] = set()
        for entry in entries or ():
            if not isinstance(entry, dict) or not str(entry.get("path", "")).endswith(RUST_SUFFIX):
                continue
            path = _normalize(entry["path"])
            recorded = (imports or {}).get(entry["path"], entry.get("imports"))
            if recorded is None:
                continue
            globs, visible = _visible_tables(entry, list(recorded), _entry_names(entry, path, {})[1])
            if globs:
                self._glob_uses[path] = globs
            if visible is not None:
                self._visible[path] = visible
        self._exported_at: Dict[str, Set[str]] = {}
        for path, names in exported.items():
            for root, _ in self._locations.get(path, ()):
                self._exported_at.setdefault(root, set()).update(names)

    def _binds(self, module_file: str, name: str) -> bool:
        visible = self._visible.get(module_file)
        if visible is None:
            raise _Unknown(module_file)
        return name in visible[0] or name in self._exported_at.get(module_file, ())

    def _globs_of(self, file: str, nested: bool) -> List[Tuple[Tuple[str, ...], str]]:
        """The glob uses that bring names into file's namespace (all its glob uses), or, for a globbed module, those
        it passes on to a glob of it (its pub globs at file level)"""
        if not nested:
            return self._glob_uses.get(file, [])
        visible = self._visible.get(file)
        if visible is None:
            raise _Unknown(file)
        return [(segments, "") for segments in visible[2]]

    def _candidates(self, file: str, name: str, hops: int, visited: frozenset, seen: Set[str],
                    depth: int, cut: List[bool]) -> Dict[str, int]:
        """{defining file: glob depth} reachable through the file-level globs of file, nested globs followed; cut
        records a glob path the hop limit or a re-export cycle stopped (the result then holds for this look-up only)"""
        found: Dict[str, int] = {}
        for segments, scope in self._globs_of(file, depth > 1):
            if scope or not segments or segments == ("",):
                continue
            if not _spend():
                cut.append(True)
                continue
            result = self._resolve("::".join(segments), file, hops + 1, visited, scope)
            if result is None:
                cut.append(True)
                continue
            if not result[0] or not result[1]:
                continue
            for module_file in result[1]:
                if module_file == file or module_file in seen:
                    continue
                seen.add(module_file)
                if self._binds(module_file, name):
                    found.setdefault(module_file, depth)
                elif self._open.get(module_file) and self._globs_of(module_file, True):
                    for key, value in self._candidates(module_file, name, hops + 1, visited, seen, depth + 1,
                                                       cut).items():
                        found.setdefault(key, value)
        return found

    def _dedupe(self, file: str, name: str, found: Dict[str, int], hops: int, visited: frozenset,
                cut: List[bool]) -> List[str]:
        """The candidates without those that only re-export the name with a use that resolves (globs not followed)
        to the facade or to another candidate: the same item reached twice. The uses are read through a view of
        the index that follows no glob (a copy that shares the tables: the index itself is not changed)"""
        view = copy.copy(self)
        if self._watch is not None:
            _watch_on(view, self._watch, self._HOP_LIMIT)
        view._glob_memo, view._through_globs = None, lambda file, rest, hops, visited: ([file], None)
        kept = []
        for module_file in found:
            names, pub_uses, _ = self._visible[module_file]
            if (name in names and name not in pub_uses) or name in self._exported_at.get(module_file, ()):
                kept.append(module_file)
                continue
            same = False
            for segments, bound, scope in self._uses.get(module_file, ()):
                if bound != name or scope:
                    continue
                if not _spend():
                    cut.append(True)
                    continue
                result = view._resolve("::".join(segments), module_file, hops + 1, visited, "")
                cut.extend([True] if result is None else [])
                if result is not None and any(target == file or target in found for target in result[1]):
                    same = True
            if not same:
                kept.append(module_file)
        return kept or list(found)

    def _search(self, file: str, name: str, hops: int, visited: frozenset) -> Tuple[str, ...]:
        """The defining files the glob search finds for name at file (_search_within); the outermost search of a
        look-up opens the budget its nested searches share, and when the budget runs out it finds none (the path
        stays at file, as at a cut) and notes the look-up's importer (glob_search_cut)"""
        if getattr(_running, "budget", None) is not None:
            return self._search_within(file, name, hops, visited)
        budget = _running.budget = _Budget()
        try:
            found = self._search_within(file, name, hops, visited)
        finally:
            _running.budget = None
        if budget.exhausted:
            importer = getattr(_running, "importer", None) or file
            self._glob_cuts.add(importer)
            note_cut(importer)
            return ()
        return found

    def _look_up(self, path: str, importer: str, scope: Optional[str]):
        """_resolve of a top-level look-up of the importer (RustModuleIndex.resolve and external_path), whose glob
        searches note the importer when they are cut"""
        outer = getattr(_running, "importer", None)
        _running.importer = importer
        try:
            return self._resolve(path, importer, 0, frozenset(), scope)
        finally:
            _running.importer = outer

    def glob_search_cuts(self) -> frozenset:
        """The importers (or, for a search no look-up started, the files that hold the globs) whose glob search this
        index cut at GLOB_SEARCH_BUDGET so far"""
        return frozenset(self._glob_cuts)

    def glob_search_cut(self, importer: str) -> bool:
        """Whether a look-up of the importer had its glob search cut at GLOB_SEARCH_BUDGET (so a path of it may stay
        at a file that holds globs)"""
        return _normalize(importer) in self._glob_cuts

    def _search_within(self, file: str, name: str, hops: int, visited: frozenset) -> Tuple[str, ...]:
        """The defining files the glob search finds for name at file (several, one or none). The memo serves only a
        search that starts fresh (hop count 0) and keeps only a search that nothing cut short; a kept answer is read
        again only by a look-up whose paths in progress (visited) hold none of the pairs the search touched, so the
        answer is the one the search itself would give, in any order of look-ups"""
        memo = self._glob_memo
        if memo is None or hops:
            return self._search_once(file, name, hops, visited)[0]
        held = memo.get((file, name))
        if held is not None and not (held[1] & visited):
            self._replay(held[2])
            return held[0]
        view = copy.copy(self)
        view._glob_memo, watch = None, _Watch()
        _watch_on(view, watch, self._HOP_LIMIT)
        mark = self._mark()
        found, cut = view._search_once(file, name, hops, visited)
        if not (cut or watch.cut) and watch.top < self._HOP_LIMIT:
            memo[(file, name)] = (found, frozenset(watch.pairs), self._since(mark))
        return found

    def _mark(self):
        """Where the records of a search start (the settle trace of rust_cycles records settles)"""
        return None

    def _since(self, mark):
        """What a search recorded since mark"""
        return None

    def _replay(self, recorded) -> None:
        """Record again what a kept search recorded"""

    def _search_once(self, file: str, name: str, hops: int, visited: frozenset) -> Tuple[Tuple[str, ...], bool]:
        """(the defining files the glob search finds, whether a glob path was cut short), without the memo"""
        cut: List[bool] = []
        try:
            found = list(self._candidates(file, name, hops, visited, {file}, 1, cut))
            if len(found) > 1:
                found = self._dedupe(file, name, dict.fromkeys(found, 1), hops, visited, cut)
        except _Unknown:
            found = []
        return tuple(found), bool(cut)

    def _through_globs(self, file: str, rest: Tuple[str, ...], hops: int,
                       visited: frozenset) -> Tuple[List[str], Optional[str]]:
        """What a path that reaches file's glob fallback settles on: the one defining file's result, or file"""
        if file not in self._visible:
            return [file], None
        found = self._search(file, rest[0], hops, visited)
        if len(found) == 1 and hops < self._HOP_LIMIT:
            followed = self._from_module_of(found[0], rest, hops + 1, visited)
            if followed[0] or followed[1]:
                return followed
        return [file], None

    def _from_module_of(self, file: str, rest: Tuple[str, ...], hops: int,
                        visited: frozenset) -> Tuple[List[str], Optional[str]]:
        """What rest reaches read from the module whose file is file, as self::rest there: through a module of file
        that has a file of its own (pub mod deep;) to that file, then the rest of the path settles as usual"""
        for root, module in self._locations.get(file, ()):
            full = module + tuple(rest)
            found = self._deepest(root, full, len(module))
            if found is not None:
                return self._settle(found[0], full[found[1]:], hops, visited)
        return self._settle(file, rest, hops, visited)
