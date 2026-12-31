"""headrace rules check on the items of scope. Split out of cli_rules (then at its size limit; with it now in config_lint) when scope took `!` entries (the
designer's answer 36 of 2026-11-27): a `!` entry that takes no file out of the scope is a warning (reply 8 item 7: what
a project writes and nothing applies gets a line), with a hint when the scan or the .gitignore files leave its
directory out already."""
import re
from pathlib import Path
from typing import List, Optional, Tuple

from headrace.checkers.base import glob_match, path_in_scope, scope_parts
from headrace.config_lint_globs import glob_names_nothing

# The rules check finding for a scope item that starts with ! and matches no file the scope's globs keep
TAKES_NOTHING_OUT = "scope item '{item}' takes no file out of the scope{hint}"
# Its hint when the scan's skip list names the directory the exclusion starts with (str.format with name)
SCAN_SKIPS_HINT = " (the scan skips the directory {name} already)"
# The characters that end the literal start of a glob
_WILDCARD = re.compile(r"[*?\[]")


def lint_scope_items(scope: Optional[List[str]], every_file: List[str], files: List[str], add, words: Tuple[str, str],
                     dropped: Optional[List[str]] = None, root: Optional[Path] = None) -> None:
    """The findings on the items of scope (files: the scanned files in scope, out of every_file): an item that holds a
    comma and matches no file (in scope or not; an exclusion by its glob) is named with the comma finding; a scope that
    keeps none of every_file gets empty_scope_problem's finding (an error when every_file holds a file, else the
    warning); an exclusion that matches no file the globs keep (every file when
    there is none) takes nothing out (TAKES_NOTHING_OUT), with SCAN_SKIPS_HINT when the scan skips the directory it
    starts with, or the gitignore hint when it matches a file the .gitignore files left out (dropped). words: the
    comma finding and the gitignore hint of config_lint"""
    comma, gitignore = words
    for item in scope or []:
        glob = item[1:].strip()  # an exclusion's glob may itself start with !
        matched = (glob_match(glob, path) if item.startswith("!") else path_in_scope([item], path) for path in every_file)
        if "," in item and not any(matched):
            add("warning", f"scope item '{item}': {comma}")
    if scope and not files and (every_file or not all(glob_names_nothing(glob, root, "scope")
                                                               for glob in scope_parts(scope)[0])):
        add(*empty_scope_problem(scope, every_file, root))  # a scope that names nothing, in no source file: one warning
    globs, _ = scope_parts(scope or [])
    kept = [path for path in every_file if not globs or path_in_scope(globs, path)]
    for item in scope or []:
        glob = item[1:].strip()
        if not item.startswith("!") or any(glob_match(glob, path) for path in kept) or glob_names_nothing(glob, root,
                                                                                                         "scope"):
            continue  # an exclusion that names nothing: config_lint_globs says it
        ignored = any(glob_match(glob, path) for path in dropped or ())
        add("warning", TAKES_NOTHING_OUT.format(item=item, hint=_hint(glob, root) or (gitignore if ignored else "")))


def _hint(glob: str, root: Optional[Path]) -> str:
    """SCAN_SKIPS_HINT when the scan's skip list names the directory an exclusion starts with; "" otherwise"""
    from headrace.core_scope import skipped_directory
    start = []
    for part in glob.strip("/").split("/"):  # a glob without wildcards names a directory too
        if _WILDCARD.search(part):
            break
        start.append(part)
    name = skipped_directory(root, "/".join(start + ["-"])) if root is not None and start else None
    return SCAN_SKIPS_HINT.format(name=name) if name is not None else ""


# A scope that keeps no source file (the designer's answer 1.1 B of 2026-11-29, the lead's rulings on milestone 0 of
# stream scope-empty): a warning in a project without source files; otherwise an error, worded by state, in this order
NO_SCANNED_FILE = "scope '{items}' matches no scanned source file"
EXCLUSIONS_TAKE_ALL = ("the '!' entries of scope '{items}' take out every source file {which} ({files}), so no file is "
                       "checked")
MATCHES_NONE = "scope '{items}' matches no source file of the project (it has {count}), so no file is checked"


def empty_scope_problem(scope: List[str], every_file: List[str], root: Optional[Path]) -> Tuple[str, str]:
    """(level, message) of rules check for a scope that keeps none of every_file (the project's source files): a
    warning when there is none; otherwise an error: EXCLUSIONS_TAKE_ALL when the `!` entries take out every file the
    other entries match (every file without other entries), else MATCHES_NONE (an entry that names nothing that exists
    is said by config_lint_globs, with its hint)"""
    from headrace.utils import count_noun
    items = ", ".join(scope)
    if not every_file:
        return "warning", NO_SCANNED_FILE.format(items=items)
    globs, _ = scope_parts(scope)
    kept = [path for path in every_file if not globs or path_in_scope(globs, path)]
    if kept:
        which = "the other entries match" if globs else "the scan found"
        return "error", EXCLUSIONS_TAKE_ALL.format(items=items, which=which, files=count_noun(len(kept), "file"))
    # an entry that names nothing that exists: config_lint_globs's warning says it, with the hint (the lead, 12-01)
    return "error", MATCHES_NONE.format(items=items, count=len(every_file))


