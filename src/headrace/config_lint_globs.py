"""
Config lint globs - rules check on the globs of the rules file that name nothing in the project (the lead's ruling
of 2026-12-01 18:35 on so-answers, class F/H): every key of the key table whose kind is a path glob or a list of
them is walked, and each glob whose fixed leading part names nothing (checkers.path_globs.names_nothing: a path that
is not there, an absolute path of this machine read from the project root, a leading ..) gets one line that names
the key and the glob, at the level the key table gives the consequence (config_keys.GLOB_COMPARISON: an info where
it loosens nothing, a warning for protect and scope); never an error, since a glob may be written for a directory
that will exist. The checks that said a part of this before (a pattern that matches no scanned file, an exclusion
that takes nothing out, a protect glob that leads out of the project) leave such a glob to this line
(glob_names_nothing).
"""
from typing import Callable, Dict, Iterator, List, Optional

from headrace.checkers.path_globs import names_nothing, split_patterns
from headrace.config_keys import GLOB_COMPARISON, ROWS

# The kinds of the key table whose values are path globs of the project (one glob, a list, or one string split on
# commas), and the kinds that hold patterns of another sort, with the reason the walk leaves them out
GLOB_KINDS = ("glob", "globs", "globs with exclusions", "layer pattern")
NOT_PATH_GLOBS: Dict[str, str] = {
    "test patterns": "file-name templates of the test-file check, matched against a file's own name (a test file "
                     "named after its source), not a place of the project",
}
NAMES_NOTHING = "{key} '{glob}' names nothing in the project: {reason}"


def _values(node, parts: List[str]) -> Iterator:
    """The values at the key path parts (a part ending in [] walks a list's entries) in the rules as written"""
    if not parts:
        yield node
        return
    head, rest = parts[0], parts[1:]
    listed = head.endswith("[]")
    child = node.get(head[:-2] if listed else head) if isinstance(node, dict) else None
    for item in (child if isinstance(child, list) else []) if listed else [child]:
        if item is not None:
            yield from _values(item, rest)


def _globs(value, kind: str) -> List[str]:
    """The globs of a value as its kind reads them: a glob is one string, never split; the other kinds split one
    string on its commas (split_patterns)"""
    if isinstance(value, str):
        return [value.strip()] if kind == "glob" and value.strip() else [] if kind == "glob" else split_patterns(value)
    return [item.strip() for item in value if isinstance(item, str) and item.strip()] if isinstance(value, list) else []


def lint_globs(raw: dict, ignore_patterns: Optional[list], root, add: Callable, add_ignore: Callable = None) -> None:
    """The warning for each glob of a shared key that names nothing, in the order of the key table. raw: the rules
    file as written; ignore_patterns: enforcement.ignore_patterns as the enforcement configuration in effect holds it
    (it may come from .headrace/enforcement.json, whose findings add_ignore takes)"""
    for row in ROWS:
        if row.kind not in GLOB_KINDS or row.scope != "shared":
            continue
        if row.path == "enforcement.ignore_patterns":
            values = [ignore_patterns or []]
        else:
            values = list(_values(raw, [part for part in row.path.replace("[].", "[] ").replace(".", " ").split()]))
        for value in values:
            for glob in _globs(value, row.kind):
                reason = _reason(glob, root, row.path)
                if reason is not None:  # at the level of its consequence (the key table; the ruling of 03:10)
                    to = add_ignore or add if row.path == "enforcement.ignore_patterns" else add
                    to(_level(glob, row.path), NAMES_NOTHING.format(key=row.path, glob=glob, reason=reason))


def _level(glob: str, key: str) -> str:
    """The level of the line on a glob of key that names nothing: the key table's, for an exclusion its
    exclusion_level (an exclusion that names nothing reopens or excludes nothing)"""
    comparison = GLOB_COMPARISON[key]
    return comparison.exclusion_level if glob.startswith("!") else comparison.level


def _reason(glob, root, key: str) -> Optional[str]:
    """names_nothing in the comparison the key table gives the key"""
    comparison = GLOB_COMPARISON[key]
    return names_nothing(glob, root, anywhere=comparison.anywhere, folded=comparison.folded)


def glob_names_nothing(glob, root, key: str) -> bool:
    """Whether lint_globs says glob of key names nothing (the older checks leave it to that one line)"""
    return root is not None and _reason(glob, root, key) is not None
