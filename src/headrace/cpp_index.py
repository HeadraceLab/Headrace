"""The include resolution of the C++ project model (cpp_projects.py): includes as the scan records them
(parse_include), the C and C++ standard headers, and CppProjectIndex, which resolves each include of a project's C++
files to the scanned file it names. Split out of cpp_projects.py unchanged; cpp_projects re-exports every name."""

import os
import posixpath
from typing import Dict, Iterable, List, Optional, Tuple

from .languages import CPP_SUFFIXES
from .project_paths import _rel, absolute_as_written, join_written


# The suffix of the files an #include names that are not scanned as C++ sources (abseil's spinlock_*.inc): the model
# lists them (inc_files) so that the index resolves an include of one like a header's (follow-up item 25)
INC_SUFFIX = ".inc"
# The conventional include roots, in search order after the database's; each counts only when it exists (the root
# always does)
CONVENTIONAL_ROOTS = ("include", "src", "source", "lib", ".")


def is_cpp_path(path: str) -> bool:
    """Whether a path names a C++ file by its extension (languages.CPP_SUFFIXES, in any case)"""
    return str(path).lower().endswith(CPP_SUFFIXES)


# The C and C++ standard header names (as written between < and >): an include of one is external whatever the
# project holds (R16: abseil's <time.h> beside its own absl/time/time.h)
CPP_STANDARD_HEADERS = frozenset((
    # C++ library headers
    "algorithm any array atomic barrier bit bitset charconv chrono codecvt compare complex concepts "
    "condition_variable contracts coroutine debugging deque exception execution expected filesystem flat_map "
    "flat_set format forward_list fstream functional future generator hazard_pointer hive initializer_list "
    "inplace_vector iomanip ios iosfwd iostream istream iterator latch limits linalg list locale map mdspan memory "
    "memory_resource meta mutex new numbers numeric optional ostream print queue random ranges ratio rcu regex "
    "scoped_allocator semaphore set shared_mutex simd source_location span spanstream sstream stack stacktrace "
    "stdexcept stdfloat stop_token streambuf string string_view strstream syncstream system_error text_encoding "
    "thread tuple type_traits typeindex typeinfo unordered_map unordered_set utility valarray variant vector version "
    # the C library through C++ names
    "cassert ccomplex cctype cerrno cfenv cfloat cinttypes ciso646 climits clocale cmath csetjmp csignal cstdalign "
    "cstdarg cstdbool cstddef cstdint cstdio cstdlib cstring ctgmath ctime cuchar cwchar cwctype "
    # the C library headers
    "assert.h complex.h ctype.h errno.h fenv.h float.h inttypes.h iso646.h limits.h locale.h math.h setjmp.h "
    "signal.h stdalign.h stdarg.h stdatomic.h stdbit.h stdbool.h stdckdint.h stddef.h stdint.h stdio.h stdlib.h "
    "stdnoreturn.h string.h tgmath.h threads.h time.h uchar.h wchar.h wctype.h").split())

LOCAL, SYSTEM = "local", "system"


def parse_include(include: str) -> Tuple[str, str]:
    """(kind, path) of an include as the scan entry records it (local:x, system:x) or as it is written ("x", <x>); a
    bare path is a quoted include"""
    text = str(include).strip()
    kind, separator, rest = text.partition(":")
    if separator and kind in (LOCAL, SYSTEM):
        return kind, rest.strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return LOCAL, text[1:-1].strip()
    if len(text) >= 2 and text[0] == "<" and text[-1] == ">":
        return SYSTEM, text[1:-1].strip()
    return LOCAL, text


def include_text(include: str) -> str:
    """An include as it is written, from the form the scan records: "x" for local:x, <x> for system:x"""
    kind, path = parse_include(include)
    return f"<{path}>" if kind == SYSTEM else f'"{path}"'


def _join(directory: str, path: str) -> Optional[str]:
    """A quoted include's path as written, joined to the includer's directory ("" or "." for the root) by the one judge
    of a written path (project_paths.join_written; a backslash read as a separator, as before); None above the root or
    for an absolute path, which the roots step reads (_through_roots)"""
    return join_written("" if directory in ("", ".") else directory, path.replace("\\", "/"))


def _plain(path: str) -> bool:
    """Whether a path has no . or .. segment (and no empty one): its candidates under a root are found through the
    suffix index"""
    return all(part not in ("", ".", "..") for part in path.split("/"))


class _IncludeLookup:
    """The include lookup of CppProjectIndex: the suffix index, the search through the roots and the resolution of
    one include (split out of the class body unchanged)"""

    # ---------- C++ sub-projects ----------

    def _init_subprojects(self, model: Dict) -> None:
        """The C++ sub-project roots other than the repository root, with their conventional roots, and the roots of
        the first database (the repository root's), which lead for a file of such a root without roots of its own"""
        self.subproject_roots: Dict[str, List[str]] = self._subprojects(model.get("roots"))
        databases = model.get("databases")
        first = next((held for held in databases.values() if isinstance(held, dict) and "root" not in held), None) \
            if isinstance(databases, dict) else None
        self.primary_roots: List[str] = self._dirs(first.get("roots")) if first else []
        self._subproject_of: Dict[str, str] = {}
        self._numbered_ranks: Dict[int, Dict[str, int]] = {}
        self._middle_ranks: Dict[str, Dict[str, int]] = {}

    @classmethod
    def _subprojects(cls, value) -> Dict[str, List[str]]:
        """{C++ sub-project root other than ".": its conventional roots} of the model's roots"""
        found: Dict[str, List[str]] = {}
        for item in value if isinstance(value, list) else ():
            if isinstance(item, dict) and item.get("kind") == "project" and isinstance(item.get("root"), str):
                rel = _rel(item["root"])
                if rel:
                    found[rel] = cls._dirs(item.get("include_roots"))
        return found

    def subproject_of(self, path: str) -> str:
        """The C++ sub-project root (other than the repository root) that holds a file; "" for none"""
        rel = _rel(path) or ""
        held = self._subproject_of.get(rel)
        if held is None:
            held = ""
            if self.subproject_roots:
                place = posixpath.dirname(rel)
                while place and place not in self.subproject_roots:
                    place = posixpath.dirname(place)
                held = place
            self._subproject_of[rel] = held
        return held

    def _middle(self, importer: str) -> Tuple[str, Dict[str, int]]:
        """(the importer's C++ sub-project root other than "." or "", the ranks of that root's conventional roots)"""
        sub = self.subproject_of(importer)
        if not sub:
            return "", {}
        held = self._middle_ranks.get(sub)
        if held is None:
            held = self._middle_ranks[sub] = self._ranks_of(self.subproject_roots[sub])
        return sub, held

    def _numbered(self, roots: Tuple[str, ...]) -> Tuple[int, Dict[str, int]]:
        """(the number of a root list, its ranks), numbered as the importers' own lists are"""
        number = self._own_numbers.setdefault(roots, len(self._own_numbers) + 1)
        held = self._numbered_ranks.get(number)
        if held is None:
            held = self._numbered_ranks[number] = self._ranks_of(roots)
        return number, held

    # ---------- resolution ----------

    def _suffix_index(self) -> Dict[str, List[str]]:
        """Every whole-component suffix of every scanned path -> the paths ending in it (the path itself included),
        in path order; built once, its size the total number of path components"""
        if self._suffixes is None:
            index: Dict[str, List[str]] = {}
            for path in sorted(self._known):
                index.setdefault(path, []).append(path)
                at = path.find("/")
                while at != -1:
                    index.setdefault(path[at + 1:], []).append(path)
                    at = path.find("/", at + 1)
            self._suffixes = index
        return self._suffixes

    def _through_roots(self, kind: str, number: int, own: Dict[str, int], shared: Dict[str, int], path: str,
                       tests: bool, sub: str = "", middle: Optional[Dict[str, int]] = None) -> Optional[str]:
        """The first scanned file (visible to the includer) at a root of the importer's root list joined with path, in
        root order (own roots first, then the middle ones: the conventional roots of the importer's C++ sub-project).
        The path is normalized first (robustness round 1, finding 6): one with no ..
        left is looked up in the suffix index once; one with leading .. components through the directories that many
        levels above each root; one that begins with a / names the same file under every root, the project's file of
        what is left, and none when that is absolute as written itself (/C:/x.h)"""
        if path.startswith("/"):
            candidate = _rel(path) if not absolute_as_written(path.lstrip("/")) else None
            return candidate if candidate and (own or shared) and self._visible(candidate, tests) else None
        normal = posixpath.normpath(path)
        levels = 0
        while normal == ".." or normal.startswith("../"):
            levels += 1
            normal = normal[3:] if normal != ".." else ""
        if not normal or normal == ".":
            return None
        middle = middle or {}
        if levels:
            own = self._ancestor_ranks(("own", number), own, levels) if own else own
            middle = self._ancestor_ranks(("middle", sub), middle, levels) if middle else middle
            shared = self._ancestor_ranks(("shared", number != 0, kind), shared, levels)
        best, best_rank = None, None
        for candidate in self._suffix_index().get(normal, ()):
            prefix = candidate[:len(candidate) - len(normal)].rstrip("/")
            rank = own.get(prefix)
            rank = (0, rank) if rank is not None else (1, middle[prefix]) if prefix in middle else \
                (2, shared[prefix]) if prefix in shared else None
            if rank is not None and (best_rank is None or rank < best_rank) and self._visible(candidate, tests):
                best, best_rank = candidate, rank
        return best

    def _suffix_match(self, path: str, tests: bool) -> Optional[str]:
        """The unique scanned file (visible to the includer) whose path ends in /path on whole components"""
        if not _plain(path):
            return None
        found = [candidate for candidate in self._suffix_index().get(path, ()) if self._visible(candidate, tests)]
        return found[0] if len(found) == 1 else None

    def _resolve(self, include: str, importer: str) -> Optional[str]:
        kind, path = parse_include(include)
        if not path or (absolute_as_written(path) and not path.startswith("/")):
            return None   # a drive or a leading backslash names no file at any step; a leading / is the roots' step
        importer = _rel(importer) or ""
        tests = self.is_test(importer) if importer else False
        if kind == SYSTEM and path in CPP_STANDARD_HEADERS:
            return None
        if kind == LOCAL:
            candidate = _join(posixpath.dirname(importer), path)
            if candidate and candidate != importer and self._visible(candidate, tests):
                return candidate
        number, own, shared = self._lists(importer, kind)
        sub, middle = self._middle(importer)
        if sub and not number:  # no roots of its own: the first database's roots lead (H4)
            number, own = self._numbered(tuple(self.primary_roots))
        key = (number, sub, kind, path, tests)
        if key in self._memo:
            found = self._memo[key]
        else:
            found = self._through_roots(kind, number, own, shared, path, tests, sub, middle)
            if found is None and (kind == LOCAL or "/" in path):
                found = self._suffix_match(path, tests)
            self._memo[key] = found
        return None if found == importer else found


class CppProjectIndex(_IncludeLookup):
    """The include resolution of a project's C++ files over a project model (cpp_project_model; a missing or
    malformed model reads as one without roots, so only the includer's directory, the root and the suffix match
    resolve) and the scan entries of the project's files (entries; imports, the scan results' imports map, stands in
    for each entry's own), whose C++ paths are the files an include can name, with the model's inc_files (follow-up
    item 25: not scanned, so no member of files and never a header/source pair, but resolved like a header).

    Resolution (targets, D12, R16): local:x tries the includer's directory joined with x (normalized; ./ and ../
    follow the path, never above the root), then each root of roots(importer, "local") joined with x; the first
    candidate that is a scanned file wins (ambiguity: the first in root order); when none is, the suffix match: the
    scanned files whose path ends in /x on whole components, a unique one wins and several give nothing. system:x is
    external without lookup when x is a standard header name (CPP_STANDARD_HEADERS); otherwise the roots of
    roots(importer, "system") (no CMake-directory roots), then the suffix match only when x holds a /; never the
    includer's directory. In every clause a file that is not test code (is_test) never links to a test file: such a
    candidate is passed over. No target and no visibility model (D11): every file sees every other, the
    header/source pair is no edge, and implicit_targets is empty.

    The own rule (is_external, D12, P10): an include is own exactly when it resolves to a scanned file that is not
    vendored; a vendored target is still a target. Cost (R34): the roots step depends on the includer only through
    its per-file database roots, so it is memoized per root list (numbered once; the roots shared by every list are
    ranked once, never copied per file) as (kind, x, whether the includer is test code) -> target; x is normalized
    first (./ and ../ followed), and the step reads an index of every whole-component suffix of every scanned path
    (built once), so each distinct include costs the number of files it could name, not the number of roots, and
    only the includer's-directory step runs per include."""

    def __init__(self, model: Optional[Dict] = None, entries: Iterable = (),
                 imports: Optional[Dict[str, Iterable[str]]] = None):
        model = model if isinstance(model, dict) else {}
        self.model: Dict = model
        self.include_roots: List[str] = self._dirs(model.get("include_roots"))
        self.cmake_roots: List[str] = self._dirs(model.get("cmake_roots"))
        files = model.get("files")
        self.file_roots: Dict[str, List[str]] = {
            _rel(path): self._dirs(held) for path, held in files.items()
            if isinstance(path, str) and _rel(path)} if isinstance(files, dict) else {}
        self._init_subprojects(model)
        given = {_rel(key): value for key, value in (imports or {}).items() if isinstance(key, str)}
        self._entries: Dict[str, Dict] = {}
        for item in entries or ():
            raw = item.get("path") if isinstance(item, dict) else item
            if not isinstance(raw, (str, os.PathLike)):
                continue
            rel = _rel(raw)
            if not rel or not is_cpp_path(rel):
                continue
            entry = dict(item) if isinstance(item, dict) else {}
            if rel in given:
                entry["imports"] = list(given[rel] or ())
            self._entries[rel] = entry
        self.files = frozenset(self._entries)
        # The project's .inc files (the model's inc_files): no scanned files, but an include may name one
        held = model.get("inc_files")
        self.inc_files = frozenset(
            rel for rel in (_rel(item) for item in (held if isinstance(held, list) else ()) if isinstance(item, str))
            if rel and rel.lower().endswith(INC_SUFFIX)) - self.files
        # The headers the scan does not check (the .h rule): known like the .inc files
        held = model.get("unchecked_headers")
        unchecked = frozenset(rel for rel in (_rel(item) for item in (held if isinstance(held, list) else ())
                                              if isinstance(item, str)) if rel) - self.files
        self._known = self.files | self.inc_files | unchecked
        self._tests: Dict[str, bool] = {}
        self._suffixes: Optional[Dict[str, List[str]]] = None
        self._pairs = None
        # The roots step, memoized per root list (0: the include roots; n: the n-th distinct list of per-file
        # database roots) as (list, kind, path, tests) -> target or None (robustness round 1, finding 6)
        self._memo: Dict[Tuple[int, str, str, bool], Optional[str]] = {}
        # importer -> (its list number, the ranks of its own roots); the own root tuples by their number
        self._own: Dict[str, Tuple[int, Dict[str, int]]] = {}
        self._own_numbers: Dict[Tuple[str, ...], int] = {}
        # (whether the importer has roots of its own, kind) -> the ranks of the roots that follow (shared by every
        # importer, never copied per file); (that key or the own list number, levels) -> ancestor ranks
        self._shared: Dict[Tuple[bool, str], Dict[str, int]] = {}
        self._ancestors: Dict[tuple, Dict[str, int]] = {}
        self._root_lists: Dict[Tuple[str, str, str], Tuple[str, ...]] = {}

    @staticmethod
    def _dirs(value) -> List[str]:
        if not isinstance(value, list):
            return []
        found: Dict[str, None] = {}
        for item in value:
            if isinstance(item, str):
                rel = _rel(item)
                if rel is not None:
                    found.setdefault(rel or ".", None)
        return list(found)

    # ---------- the model's questions ----------

    def roots(self, importer: str, kind: str) -> List[str]:
        """The roots an include of the importer is looked up under, in order: the importer's own database roots
        followed by the conventional roots that exist (include, src, source, lib, the root; Addendum 6 item 6) when
        the model gives it roots of its own, else the include roots; for a file below a C++ sub-project root other
        than the repository root, its own database roots (else the repository root's database's), that root's
        conventional roots, then the rest (H4); followed by the CMake-directory roots for a quoted include"""
        return list(self._roots(_rel(importer) or "", kind))

    def _roots(self, importer: str, kind: str) -> Tuple[str, ...]:
        sub = self.subproject_of(importer)
        key = (importer if importer in self.file_roots else "", kind, sub)
        held = self._root_lists.get(key)
        if held is None:
            own = self.file_roots[importer] if key[0] else []
            if sub:  # the own roots (else the first database's), the sub-project's conventional roots, the rest
                first = list(own) if key[0] else list(self.primary_roots)
                own = first + [item for item in self.subproject_roots[sub] if item not in first]
            held = tuple(own) + self._tail(bool(key[0]), kind, own)
            self._root_lists[key] = held
        return held

    def _tail(self, has_own: bool, kind: str, own=()) -> Tuple[str, ...]:
        """The roots that follow an importer's own database roots (with none of its own: every include root), then
        the CMake-directory roots for a quoted include, each once and none of own"""
        # With roots of its own, the conventional roots among the include roots (only those that exist are there)
        base = [name for name in CONVENTIONAL_ROOTS if name in self.include_roots] if has_own else \
            list(self.include_roots)
        seen = set(own)
        tail: List[str] = []
        for item in base + (self.cmake_roots if kind == LOCAL else []):
            if item not in seen:
                seen.add(item)
                tail.append(item)
        return tuple(tail)

    def is_test(self, path: str) -> bool:
        """Whether a C++ file is test code: by its path, or by the content rule of its scan entry (a test head, an
        include of a test framework; cpp_symbols.is_cpp_test_file)"""
        from .cpp_symbols import is_cpp_test_file
        rel = _rel(path) or ""
        known = self._tests.get(rel)
        if known is None:
            entry = self._entries.get(rel)
            known = self._tests[rel] = is_cpp_test_file(rel, entry if entry else None)
        return known

    @staticmethod
    def is_vendored(path: str) -> bool:
        """Whether a file is vendored (source_walk.is_cpp_vendored_path): scanned, but external for the own rule"""
        from .source_walk import is_cpp_vendored_path
        return is_cpp_vendored_path(str(path))

    def pair_of(self, path: str) -> Optional[str]:
        """The header of a source or the source of a header among the scanned files (cpp_symbols.CppPairs: the
        header's directory, the include -> src/source/lib step, the unique source below a root src, source or lib;
        built once from a stem index), or None"""
        if self._pairs is None:
            from .cpp_symbols import CppPairs
            self._pairs = CppPairs(sorted(self.files))
        return self._pairs.pair_of(_rel(path) or "")

    def sees(self, a: str, b: str) -> bool:
        """Every scanned file sees every other (no target model, D11)"""
        return True

    def implicit_targets(self, importer: str) -> List[str]:
        """None: a C++ file reaches other files only through its includes (the header/source pair is no edge)"""
        return []

    def _visible(self, path: str, tests: bool) -> bool:
        return path in self._known and (tests or not self.is_test(path))

    @staticmethod
    def _ranks_of(roots: Iterable[str]) -> Dict[str, int]:
        """root ("" for the project root) -> its first place in roots"""
        ranks: Dict[str, int] = {}
        for number, item in enumerate(roots):
            ranks.setdefault("" if item == "." else item, number)
        return ranks

    def _lists(self, importer: str, kind: str) -> Tuple[int, Dict[str, int], Dict[str, int]]:
        """(the number of the importer's root list, the ranks of its own roots, the ranks of the roots that follow)"""
        held = self._own.get(importer) if importer in self.file_roots else (0, {})
        if held is None:
            own = tuple(self.file_roots[importer])
            number = self._own_numbers.setdefault(own, len(self._own_numbers) + 1)
            held = self._own[importer] = (number, self._ranks_of(own))
        has_own = held[0] != 0
        shared = self._shared.get((has_own, kind))
        if shared is None:
            shared = self._shared[(has_own, kind)] = self._ranks_of(self._tail(has_own, kind))
        return held[0], held[1], shared

    def _ancestor_ranks(self, key: tuple, ranks: Dict[str, int], levels: int) -> Dict[str, int]:
        """The directory levels levels above each root (one that many levels deep or deeper) -> the smallest rank of
        such a root: a path with levels leading .. components joined with a root lands below that directory"""
        held = self._ancestors.get((key, levels))
        if held is None:
            held = {}
            for item, rank in ranks.items():
                parts = item.split("/") if item else []
                if len(parts) >= levels:
                    above = "/".join(parts[:len(parts) - levels])
                    if rank < held.get(above, rank + 1):
                        held[above] = rank
            self._ancestors[(key, levels)] = held
        return held

    def targets(self, include: str, importer: str) -> List[str]:
        """The scanned file an include of the importer resolves to (see the class docstring), as a list; empty when it
        resolves to none (an external or missing header, a standard header name) or to the importer itself"""
        found = self._resolve(include, importer)
        return [found] if found else []

    def locate(self, include: str, importer: str = "") -> List[str]:
        """The files an include names for the importer (targets)"""
        return self.targets(include, importer)

    def is_external(self, include: str, importer: str = "") -> bool:
        """Whether an include is external (the own rule): it resolves to no scanned file, or to a vendored one"""
        found = self._resolve(include, importer)
        return found is None or self.is_vendored(found)
