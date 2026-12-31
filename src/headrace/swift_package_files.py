"""
Swift package files - what the module model reads from the file system: the manifests of a package directory, the
Xcode project files (read once per path, size and mtime, in a bounded memo), the targets of the Xcode projects with
the folders they own, and the path helpers the model and the module index share

Moved unchanged out of swift_packages, which re-exports every name and builds the model from what this reads. It
imports only languages, budgets, log, project_paths, project_place, repository_files, swift_manifest and swift_xcode
from Headrace.
"""
import os
import posixpath
import stat
from typing import Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Set, Tuple

from .languages import SWIFT_SUFFIXES, XCODE_PROJECT_FILE, is_swift_manifest
from .budgets import limit as _budget_limit, say_over_budget
from .log import write_log
from .project_paths import join_made, join_written
from .project_place import contains
from .repository_files import FILE_KINDS, read_repository_file
from .swift_xcode import _MAX_PBXPROJ_BYTES, read_pbxproj
from .swift_manifest import _empty_manifest, read_package_manifest


# The directory of an Xcode project, whose project file (XCODE_PROJECT_FILE) gives targets (swift_xcode)
_XCODE_PROJECT_SUFFIX = ".xcodeproj"


def _is_swift_source(rel: Optional[str]) -> bool:
    return bool(rel) and rel.endswith(SWIFT_SUFFIXES) and not is_swift_manifest(posixpath.basename(rel))


def _join(directory: str, rel: str) -> str:
    return posixpath.join(directory, rel) if directory else rel


def _under(path: str, directory: str) -> bool:
    """Whether path lies at or below directory ("" for the root holds everything)"""
    return not directory or path == directory or path.startswith(directory + "/")


def _package_key(directory: str) -> str:
    """The key of a package in the model: its directory, "." for the root"""
    return directory or "."


class _Directory(NamedTuple):
    """What one directory holds: its manifests (in the order they are read, _manifest_order), whether
    it holds Package.swift, whether it holds an .xcodeproj or .xcworkspace directory, and the names of its .xcodeproj
    directories (sorted)"""
    manifests: Tuple[str, ...]
    package: bool
    xcode: bool
    projects: Tuple[str, ...]


def _read_manifests(root, directory: str, manifests: Iterable[str]) -> Dict:
    """What the manifests of a package directory say together (follow-up item 10): each is read
    (read_package_manifest) in the order given (Package.swift, then the variants by descending version; see
    _manifest_order), and the union counts, the first declaration of a target or product, and the first name, winning"""
    union = _empty_manifest()
    for name in manifests:
        read = _read_manifest(root, _join(directory, name))
        if not union["name"]:
            union["name"] = read.get("name") or ""
        for product, targets in (read.get("products") or {}).items():
            union["products"].setdefault(product, targets)
        for target, record in (read.get("targets") or {}).items():
            union["targets"].setdefault(target, record)
        for item in read.get("local_dependencies") or ():
            if item not in union.setdefault("local_dependencies", []):
                union["local_dependencies"].append(item)
    return union


def _note_local_dependencies(record: Dict, directory: str, read: Dict, packages: Iterable[str]) -> None:
    """Enter into a package record the package keys its local dependencies name (local_dependencies, sorted) and the
    name: given to any of them (local_dependency_names, {name: package key}), each only when there is one; a path is
    relative to the package directory and names a package directory of packages, inside the repository"""
    held = set(packages)
    keys: Dict[str, str] = {}
    for name, path in read.get("local_dependencies") or ():
        target = join_written(directory, str(path).replace("\\", "/"))
        if target is not None and target in held and target != directory:
            keys[_package_key(target)] = name
    if keys:
        record["local_dependencies"] = sorted(keys)
        names = {name: key for key, name in keys.items() if name}
        if names:
            record["local_dependency_names"] = names


def _read_manifest(root, rel: str) -> Dict:
    """What one manifest (project-relative path) says (read_package_manifest); a manifest above the size cap or one
    that cannot be read reads as empty, with a warning naming its project-relative path"""
    read = read_repository_file(root, rel, FILE_KINDS["swift_manifest"])  # a refusal is said by the one reader
    if read.refusal is not None:
        if read.absent:  # listed by the walk and gone since
            write_log(read.refusal.warning(FILE_KINDS["swift_manifest"].what), "warning")
        return _empty_manifest()
    found = read_package_manifest(read.data.decode("utf-8", errors="replace"))
    if found.get("over_budget"):
        # As a manifest above the size cap: what its bound arrays give its targets is more than it could hold written
        # out (budgets.TABLE, "swift bound arrays"; repair line R-E, 15-2)
        say_over_budget(rel, "swift bound arrays", "its targets are not used to resolve Swift imports",
                        held=FILE_KINDS["swift_manifest"].cap)
        return _empty_manifest()
    return found


# The project files read (read_pbxproj) by (absolute path, size, mtime_ns), each with the characters of its result,
# the oldest evicted while more than _PBXPROJ_MEMO_SIZE are kept or their results hold more than
# _PBXPROJ_MEMO_CHARACTERS characters in all (a larger result is not kept): each model build stats a project file and
# parses it once per change (M7)
_PBXPROJ_MEMO: Dict[Tuple[str, int, int], Tuple[Dict, int]] = {}
_PBXPROJ_MEMO_SIZE = 64
_PBXPROJ_MEMO_CHARACTERS = 64 << 20
# The characters the model may produce from one project file (folder keys, exclusions, additions), per byte of the
# file (H2): a row of the one table of what may be built (budgets.TABLE, "xcode model")
_MODEL_OUTPUT_FACTOR = _budget_limit("xcode model")


def _result_characters(found: Dict) -> int:
    """The characters of the strings a read_pbxproj result holds (names, paths, folders, entries)"""
    total = 0
    for name, target in (found.get("targets") or {}).items():
        total += len(name) + len(target.get("module_name") or "") + len(target.get("product_type") or "")
        total += sum(len(item) for item in target.get("files") or ())
        total += sum(len(item) for item in target.get("dependencies") or ())
        for table in (target.get("folders") or {}, target.get("additions") or {}):
            for folder, entries in table.items():
                total += len(folder) + sum(len(item) for item in entries)
    return total


def _remember_pbxproj(key: Tuple[str, int, int], found: Dict) -> None:
    """Keep a result in the memo within its bounds (_PBXPROJ_MEMO_SIZE entries, _PBXPROJ_MEMO_CHARACTERS
    characters), the oldest evicted first; a result larger than the character bound is not kept"""
    size = _result_characters(found)
    if size <= _PBXPROJ_MEMO_CHARACTERS:
        _PBXPROJ_MEMO[key] = (found, size)
    held = sum(item[1] for item in _PBXPROJ_MEMO.values())
    while _PBXPROJ_MEMO and (len(_PBXPROJ_MEMO) > _PBXPROJ_MEMO_SIZE or held > _PBXPROJ_MEMO_CHARACTERS):
        oldest = next(iter(_PBXPROJ_MEMO))
        held -= _PBXPROJ_MEMO.pop(oldest)[1]


def _over_budget_warning(rel: str) -> None:
    say_over_budget(rel, "xcode model", "its targets are not used to resolve Swift imports")


def _read_pbxproj(root, rel: str) -> Tuple[Dict, int]:
    """The targets of one Xcode project file (project-relative path; read_pbxproj, relative to the directory holding
    the .xcodeproj) and its size in bytes: none, silently, for a file that is missing; none, refused by the one reader
    (which names it in the result) and said in a warning, for one that is no regular file (os.stat: a FIFO is never
    opened) or whose real path lies outside the root; none, with a warning naming it, for one above the size cap or
    one that cannot be read (H4), or one whose read stops at the reader's budget (Addendum 5, H2);
    memoised by (absolute path, size, mtime_ns) (M7) within the memo's bounds (_remember_pbxproj); a memoised result
    read under the budget says it again at each asking, without reading the file again (the third look at line R-E,
    F4)"""
    nothing: Dict = {"targets": {}}
    base = os.fspath(root)
    path = os.path.abspath(os.path.join(base, *rel.split("/")))
    try:
        status = os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return nothing, 0
    except OSError as error:
        write_log(f"cannot read {rel}: {error.strerror or error.__class__.__name__}; its targets are not used to "
                  f"resolve Swift imports", "warning")
        return nothing, 0
    if not stat.S_ISREG(status.st_mode) or not _lies_inside(base, path):
        # odd, or a link out: the one reader refuses and names it; said as a refused project file is (below)
        read = read_repository_file(root, rel, FILE_KINDS["pbxproj"])
        if read.refusal is not None:
            write_log(read.refusal.warning(FILE_KINDS["pbxproj"].what), "warning")
        return nothing, 0
    if status.st_size > _MAX_PBXPROJ_BYTES:
        write_log(f"{rel} is larger than {_MAX_PBXPROJ_BYTES} bytes; its targets are not used to resolve Swift "
                  f"imports", "warning")
        return nothing, 0
    key = (path, status.st_size, status.st_mtime_ns)
    known = _PBXPROJ_MEMO.get(key)
    if known is not None:
        if known[0].get("over_budget"):  # the memo keeps the refusal with the result: said at every asking
            _over_budget_warning(rel)
        return known[0], status.st_size
    read = read_repository_file(root, rel, FILE_KINDS["pbxproj"])
    if read.refusal is not None:  # a file that changed after the look: said as one that cannot be read
        write_log(read.refusal.warning(FILE_KINDS["pbxproj"].what), "warning")
        return nothing, 0
    data = read.data
    text = data.decode("utf-8", errors="replace")
    found = read_pbxproj(text[1:] if text.startswith("\ufeff") else text)
    if found.get("over_budget"):
        _over_budget_warning(rel)
    _remember_pbxproj(key, found)
    return found, len(data)


def _lies_inside(base: str, path: str) -> bool:
    """Whether the real path of path lies in the project at base (project_place.contains, K2); one that cannot be
    examined does not, and the one reader then names it"""
    try:
        return contains(os.path.realpath(base), os.path.realpath(path)).inside
    except (OSError, ValueError):
        return False


def _in_project(directory: str, path) -> Optional[str]:
    """A path of the reader (relative to the directory holding the .xcodeproj) made project-relative ("" for the
    root), None for none or for one leaving the root. The reader judged each text as it was written and joined them
    (swift_xcode._place), so what it hands over is a made name (project_paths.join_made)"""
    return join_made(directory, path) if isinstance(path, str) else None


def _relative_entries(entries) -> List[str]:
    """The exclusions or additions of a folder as the reader gives them (relative to the folder, never leaving it),
    each once, in order; anything else dropped"""
    return list(dict.fromkeys(item for item in entries or () if isinstance(item, str) and
                              not item.startswith("/") and item != ".." and not item.startswith("../")))


def _below(path: str, folder: str) -> str:
    """The path relative to a folder at or above it ("" for the folder itself)"""
    if not folder:
        return path
    return path[len(folder) + 1:]


# The distinct exclusion sets kept per synchronized folder; the owners of further sets are ignored (H3)
_MAX_FOLDER_SETS = 64


class _FolderOwners:
    """Synchronized folder -> its owners, built once (Addendum 5, H3): the owners collapsed by exclusion set (the
    first owner of a set, in the order they are added, decides for every later owner of that set), at most
    _MAX_FOLDER_SETS distinct sets per folder (the owners of later sets are ignored). Both the scan's claims and
    owner() for a new file ask it, so a file costs its depth, not the number of owners."""

    def __init__(self):
        self._owners: Dict[str, List[Tuple[Tuple[int, str], FrozenSet[str]]]] = {}
        self._sets: Dict[str, Set[FrozenSet[str]]] = {}

    def __bool__(self) -> bool:
        return bool(self._owners)

    def add(self, folder: str, owner: Tuple[int, str], exclusions: FrozenSet[str]) -> None:
        """Add an owner of a folder, (its rank in decision 3's order, its module key), with its exclusions (relative
        to the folder); owners are added in rank order"""
        sets = self._sets.setdefault(folder, set())
        if exclusions in sets or len(sets) >= _MAX_FOLDER_SETS:
            return
        sets.add(exclusions)
        self._owners.setdefault(folder, []).append((owner, exclusions))

    def at(self, place: str, path: str) -> Tuple[bool, Optional[Tuple[int, str]]]:
        """(whether place is an owned synchronized folder, the first of its owners whose exclusions do not hold the
        file at path, at or under, else None)"""
        owners = self._owners.get(place)
        if owners is None:
            return False, None
        below = _below(path, place)
        return True, next((owner for owner, exclusions in owners if not _at_or_under_one(below, exclusions)), None)


def _project_records(directory: str, project: str, targets: Dict, size: int) -> Tuple[Dict[str, Dict], int]:
    """(the records of the targets of one project file, its folders placed in the project, the characters left
    of the model's budget for the file: below zero when it ran out, after the warning); _xcode_targets, per
    project"""
    left = _MODEL_OUTPUT_FACTOR * size
    records: Dict[str, Dict] = {}
    for target, found in targets.items():
        folders: Dict[str, List[str]] = {}
        for place, exclusions in (found.get("folders") or {}).items():
            place = _in_project(directory, place)
            if place is not None:
                folders[place] = sorted(_relative_entries(exclusions))
                left -= len(place) + sum(len(item) + 1 for item in folders[place])
        additions: Dict[str, List[str]] = {}
        for place, entries in (found.get("additions") or {}).items():
            place = _in_project(directory, place)
            if place is not None:
                additions[place] = sorted(_relative_entries(entries))
                left -= len(place) + sum(len(item) + 1 for item in additions[place])
        if left < 0:
            _over_budget_warning(_join(project, XCODE_PROJECT_FILE))
            break
        records[target] = {"product_type": found.get("product_type") or "", "test": found.get("test") is True,
                           "module_name": found.get("module_name") or target, "folder": None,
                           "folders": dict(sorted(folders.items())),
                           "dependencies": list(found.get("dependencies") or ())}
        if additions:
            records[target]["additions"] = dict(sorted(additions.items()))
    return records, left


def _claim_targets(directory: str, project: str, targets: Dict, records: Dict[str, Dict], rank: int,
                   scanned: Set[str], explicit: Dict[str, Tuple[int, str]],
                   added: Dict[str, Dict[str, Tuple[int, str]]], owned: _FolderOwners) -> int:
    """Enter the claims of the targets of one project file, the non-test targets first, each with the next rank:
    the scanned files its Sources phases list (explicit), the entries its exception sets add (added) and the
    folders it owns (owned); the next free rank. _xcode_targets, per project"""
    for target in sorted(targets, key=lambda item: records[item]["test"]):
        candidate = (rank, f"{project}/{target}")
        rank += 1
        for item in targets[target].get("files") or ():
            rel = _in_project(directory, item)
            if rel in scanned:
                explicit.setdefault(rel, candidate)
        additions = targets[target].get("additions")
        for place, entries in (additions.items() if isinstance(additions, dict) else ()):
            place = _in_project(directory, place)
            if place is not None:
                into = added.setdefault(place, {})
                for entry in _relative_entries(entries):
                    into.setdefault(entry, candidate)
        for place, exclusions in records[target]["folders"].items():
            owned.add(place, candidate, frozenset(exclusions))
    return rank


def _claim_files(paths: List[str], explicit: Dict[str, Tuple[int, str]],
                 added: Dict[str, Dict[str, Tuple[int, str]]], owned: _FolderOwners, claims: Dict[str, str]) -> None:
    """Enter into claims the module key of each path that a target claims, the claim of the lowest rank winning
    (_xcode_targets, last phase)"""
    for path in paths:
        best = explicit.get(path)
        place = posixpath.dirname(path)
        while True:
            entries = added.get(place)
            if entries:
                below = _below(path, place)
                while True:
                    found = entries.get(below)
                    if found is not None and (best is None or found < best):
                        best = found
                    if not below:
                        break
                    below = posixpath.dirname(below)
            decided, found = owned.at(place, path)
            if found is not None and (best is None or found < best):
                best = found
            if decided or not place:
                break
            place = posixpath.dirname(place)
        if best is not None:
            claims[path] = best[1]


def _xcode_targets(root, facts: Dict[str, _Directory], paths: List[str]) -> Tuple[Dict, Dict[str, str]]:
    """(the model's projects: {project path: {"name", "targets": {target: record}}}, {path: module key} of the scanned
    files the targets claim). The project files of the .xcodeproj directories on the way from the files up to the
    root are read (_read_pbxproj), the deepest directory first, then by path; within a project the non-test targets
    come first, in the project's order: that order ranks every target (decision 3). A file goes to the target of the
    lowest rank among those that list it in their Sources phases, those an exception set adds it to (an entry at or
    above it, in a synchronized folder on the way up from the file), and the owner of the innermost owned
    synchronized folder at or above it, the first whose exclusions (relative to the folder, at or under) do not hold
    the file (_FolderOwners: owners collapsed by exclusion set, at most _MAX_FOLDER_SETS sets per folder) (H1, H3);
    else no target claims it. Exclusions and additions stay relative to their folder and are joined only
    here, per file (Addendum 5, H2); the characters the model produces from a project file (its folder keys,
    exclusions and additions) count against _MODEL_OUTPUT_FACTOR times the file's size, above which the project gives
    no targets."""
    projects: Dict[str, Dict] = {}
    scanned = set(paths)
    # Each candidate is (its rank in decision 3's order, its module key); the lowest rank wins (H1)
    explicit: Dict[str, Tuple[int, str]] = {}
    owned = _FolderOwners()
    added: Dict[str, Dict[str, Tuple[int, str]]] = {}
    rank = 0
    order = sorted(((directory, name) for directory, held in facts.items() for name in held.projects),
                   key=lambda item: (-(item[0].count("/") + 1 if item[0] else 0), _join(item[0], item[1])))
    for directory, name in order:
        project = _join(directory, name)
        read, size = _read_pbxproj(root, _join(project, XCODE_PROJECT_FILE))
        targets = read.get("targets") or {}
        if not targets:
            continue
        records, left = _project_records(directory, project, targets, size)
        if left < 0:
            continue
        projects[project] = {"name": name[:-len(_XCODE_PROJECT_SUFFIX)], "targets": records}
        rank = _claim_targets(directory, project, targets, records, rank, scanned, explicit, added, owned)
    claims: Dict[str, str] = {}
    if not projects:
        return projects, claims
    _claim_files(paths, explicit, added, owned, claims)
    return projects, claims


def _at_or_under_one(path: str, places: FrozenSet[str]) -> bool:
    """Whether the path lies at or below one of the places (_under for each; the root "" holds everything): the path
    and its directories are looked up in the set, so the cost is the path's depth, not the number of places (RB-9)"""
    if not places:
        return False
    if "" in places:
        return True
    place = path
    while place:
        if place in places:
            return True
        place = posixpath.dirname(place)
    return False


def _holds(exclude: FrozenSet[str], sources: Optional[FrozenSet[str]], path: str) -> bool:
    """Whether a target whose path holds the file keeps it: not under one of its exclude: paths, and under one of its
    sources: paths when it gives them"""
    if _at_or_under_one(path, exclude):
        return False
    return sources is None or _at_or_under_one(path, sources)
