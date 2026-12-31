"""Config python start - what the rules file states of where a Python import loads its file from: `import_roots`, the
directories from which Python starts, for the whole project or for a part of it, and `installed_names`, the first names of
imports that are installed (CONFIG.md, section 2; ledger row C07-5). Read and validated here, warned of here (rules check);
what they mean for an import is python_places' alone.

A root is a directory of the project: the loader asks whether it is there when it reads the rules, and not again. A
mistake in either list refuses the rules file, since a statement read wrongly could turn a finding into a pass
(config_keys.LOOSENS)."""
import os
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .config_keys import wrong
from .config_own_keys import without_own_keys
from .project_paths import absolute_as_written, drive_on_this_host, join_written
from .unsearchable import CANNOT_TELL, PRESENT, directory_presence, presence

ROOTS, NAMES = "import_roots", "installed_names"
FILES, PART_ROOTS = "files", "roots"  # the two keys of a part of the project
# What a right value looks like, as a refusal says it
A_LIST_OF_ROOTS = "a list of directories, such as [backend]"
A_ROOT = "a directory of the project, such as backend, or . for its top"
A_PART = "a mapping of files, a directory, and roots, a list of directories"
AN_OTHER_PART = "a directory that no other part names"
A_LIST_OF_NAMES = "a list of first names of imports, such as [redis]"
A_NAME = "the first name of an import, such as redis"
Twice = Dict[Tuple[str, str], None]  # the entries written again, (key, entry as shown), each once
_NOT_READ = "{key} is not read as written"  # the words of the log; the refusal has its own (config_not_read.refuse)


def _refuse(warn: Callable, place: tuple, value: Any, right: str, problem: Optional[str] = None) -> None:
    warn(wrong(_NOT_READ.format(key=place[0]), place[0], value, place, right, problem))


def _place(text: str) -> Tuple[Optional[str], Optional[str]]:
    """(the project-relative place a text names, "" for the project's top; why it names none), one of the two None: by the one
    rule of written paths, but that a text with a backslash is refused. The disk is not asked"""
    if not text:
        return None, "which names no directory"
    if "\\" in text:
        return None, "which holds a backslash (write /)"
    if absolute_as_written(text):
        return None, "which is absolute"
    found = join_written("", text)
    if found is None:
        return None, "which leads above the project"
    if drive_on_this_host(found):  # the loader looks for the directory: on Windows such a name leads to that disk
        return None, "which holds a part that this system reads as a drive"
    return found, None


def _directory(text: Any, place: tuple, warn: Callable, project_path) -> Optional[str]:
    """The project-relative directory a root or a part's files names ("" for the project's top), None where it is refused"""
    found, problem = _place(text) if isinstance(text, str) else (None, None)
    if found is not None:
        problem = _not_a_directory(project_path, found)
        if problem is None:
            return found
    _refuse(warn, place, text, A_ROOT, problem)
    return None


def _not_a_directory(project_path, found: str) -> Optional[str]:
    """Why the project holds no directory by this name, None where it holds one (a link to one counts)"""
    path = os.path.join(os.fspath(project_path), found)
    told, is_directory = directory_presence(path, project_path)
    if told == CANNOT_TELL:
        return f"which cannot be looked up: {presence(path, project_path).reason}"
    if told != PRESENT:
        return "which does not exist"
    return None if is_directory else "which is no directory"


def _roots(items: list, place: tuple, warn: Callable, project_path, twice: Twice) -> List[str]:
    """The directories a list of roots names, each once, in the order written; twice gets those written again"""
    found: Dict[str, None] = {}
    for position, item in enumerate(items):
        root = _directory(item, place + (position,), warn, project_path)
        if root is not None:
            _once(found, root, ROOTS, root or ".", twice)
    return list(found)


def _once(found: Dict[str, None], value: str, key: str, shown: str, twice: Twice) -> None:
    if value in found:
        twice.setdefault((key, shown))
    found.setdefault(value)


def _part(item: dict, place: tuple, warn: Callable, project_path, twice) -> Optional[Dict]:
    """A part of the project: {"files": directory, "roots": [directory]}, None where it is refused. The project's own keys
    (config_own_keys) are no keys of it"""
    own = without_own_keys(item)
    third = next((name for name in own if name not in (FILES, PART_ROOTS)), None)
    lacking = next((name for name in (FILES, PART_ROOTS) if own.get(name) in (None, [])), None)
    if third is not None or lacking is not None:
        _refuse(warn, place, item, A_PART, f"which holds the key '{third}' too" if third is not None else f"which has no {lacking}")
        return None
    files = _directory(own[FILES], place + (FILES,), warn, project_path)
    if not isinstance(own[PART_ROOTS], list):
        _refuse(warn, place + (PART_ROOTS,), own[PART_ROOTS], A_LIST_OF_ROOTS)
        return None
    roots = _roots(own[PART_ROOTS], place + (PART_ROOTS,), warn, project_path, twice)
    return None if files is None else {FILES: files, PART_ROOTS: roots}


def _import_roots(value: Any, warn: Callable, project_path, twice) -> List:
    """import_roots as read: the directories for the whole project and the parts, in the order written"""
    if not isinstance(value, list):
        _refuse(warn, (ROOTS,), value, A_LIST_OF_ROOTS)
        return []
    found: List = []
    whole: Dict[str, None] = {}  # the roots for the whole project met so far
    parts: Dict[str, int] = {}  # the directory of a part: its position in the list
    for position, item in enumerate(value):
        place = (ROOTS, position)
        if not isinstance(item, dict):
            root = _directory(item, place, warn, project_path)
            if root is not None:
                found += [root] if root not in whole else []
                _once(whole, root, ROOTS, root or ".", twice)
            continue
        part = _part(item, place, warn, project_path, twice)
        if part is None:
            continue
        if part[FILES] in parts:
            _refuse(warn, place + (FILES,), item[FILES], AN_OTHER_PART,
                    f"which another part names too ({ROOTS}[{parts[part[FILES]] + 1}])")
            continue
        parts[part[FILES]] = position
        found.append(part)
    return found


def _installed_names(value: Any, warn: Callable, twice) -> List[str]:
    """installed_names as read: the first names, each once, in the order written"""
    if not isinstance(value, list):
        _refuse(warn, (NAMES,), value, A_LIST_OF_NAMES)
        return []
    found: Dict[str, None] = {}
    for position, item in enumerate(value):
        if isinstance(item, str) and item.isidentifier():
            _once(found, item, NAMES, item, twice)
            continue
        first = item.split(".")[0] if isinstance(item, str) else ""
        dotted = isinstance(item, str) and "." in item and first.isidentifier()
        _refuse(warn, (NAMES, position), item, first if dotted else A_NAME,
                "which is no first name of an import" if isinstance(item, str) else None)
    return list(found)


def normalize_python_start(config: Dict, warn: Callable, project_path) -> List[Tuple[str, str]]:
    """The two keys of config replaced by what is read of them (in place), and left out where nothing is stated; the
    entries written twice, (key, entry as shown)"""
    twice: Twice = {}
    for key, read in ((ROOTS, lambda value: _import_roots(value, warn, project_path, twice)),
                      (NAMES, lambda value: _installed_names(value, warn, twice))):
        if key in config:
            found = read(config.pop(key))
            if found:
                config[key] = found
    return list(twice)


def stated_start(config: Dict) -> Optional[Dict]:
    """What the rules in effect state, as the scan results and a resolution context carry it: the keys that state something;
    None where neither does"""
    return {key: config[key] for key in (ROOTS, NAMES) if config.get(key)} or None


# ---------- the warnings of rules check ----------

def _stated_roots(roots: Sequence) -> List[str]:
    """Every directory stated as a root, of the whole project and of each part, each once"""
    return list(dict.fromkeys(root for item in roots for root in (item[PART_ROOTS] if isinstance(item, dict) else [item])))


def lint_python_start(config: Dict, twice: Sequence[Tuple[str, str]], files: Sequence[str], add: Callable) -> None:
    """A warning for each entry that is written twice, for a root that holds no scanned Python file, and for an installed name
    that takes nothing away: a name of the standard library's, or one that a package or a module of the project stops
    (python_places: K1). files: the source files in scope"""
    from .languages import PYTHON_SUFFIXES
    from .python_places import PythonPlaces
    from .resolution import ImportResolver
    for key, shown in twice:
        add("warning", f"{key} names '{shown}' more than once: it counts once")
    roots, names = config.get(ROOTS) or [], config.get(NAMES) or []
    python = [path for path in files if path.endswith(PYTHON_SUFFIXES)]
    for root in _stated_roots(roots):
        if root and not any(path.startswith(f"{root}/") for path in python):
            add("warning", f"{ROOTS} '{root}' holds no scanned Python file: no import is read from it")
    standard_library = ImportResolver.stdlib_modules()
    places = PythonPlaces(set(files), standard_library, {ROOTS: roots, NAMES: names})
    for name in names:
        if name in standard_library:
            add("warning", f"{NAMES} '{name}' has no effect: it is a module of the standard library, which no import takes for "
                           "a file of the project")
            continue
        stopped = places.stopped_somewhere(name, python)
        if stopped is not None:
            add("warning", f"{NAMES} '{name}' {stopped}")
