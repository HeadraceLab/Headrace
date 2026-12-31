"""
CLI base - `headrace check [<path>] --base <ref>`: the files that differ from a git revision (cli_git.changed_since),
as the selection of check <dir> narrows them, and the stated fact of the run (the revision and the number of files: a
line of the text and Markdown outputs, the key `base` of the structured ones); and what every road that judges a commit
asks of a changed path, pre-commit's too: what the working tree holds there (_in_worktree, _gone_from_worktree), and
whether it is a regular file (no_regular_files, which reads the index for a staged commit)
"""

import os
import sys
from pathlib import Path
from typing import Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Tuple

from headrace.project_place import contains
from headrace.safe_io import path_is_file, path_is_symlink
from headrace.utils import count_noun
from headrace.visible import visible


class BaseSelection(NamedTuple):
    revision: str  # as typed: every sentence names it so
    commit: str  # the full id of the commit it names (cli_git.commit_named): git is asked with it
    changed: FrozenSet[str]  # the project-relative POSIX paths of the files that differ from the revision
    target: str  # the project-relative path the command names ("." for the root)
    is_dir: bool
    deleted: FrozenSet[str] = frozenset()  # those of the files deleted since the revision

    def keeps(self, rel: str) -> bool:
        """Whether a project-relative path is one of the changed files within the target"""
        return rel in self.changed and (self.is_dir or rel == self.target)

    def select(self, paths: Iterable[str]) -> List[str]:
        return [rel for rel in paths if self.keeps(rel)]


def base_selection(revision: str, root: Path, target: Path, shown: str, is_dir: bool) -> Optional[BaseSelection]:
    """The changed files of the project for --base; None when git cannot answer, after one sentence on standard
    error (the command then ends as for a wrong argument)"""
    from headrace.cli_git import changed_since
    changes, error = changed_since(target if is_dir else target.parent, revision, shown)
    if changes is None:
        print(visible(error), file=sys.stderr)
        return None
    # A changed path that is a symlink is not checked, as pre-commit checks no staged symlink: what changed is the
    # link, and its target is checked when the target changes
    files = [path for path in changes.changed if not _in_worktree(path)[0]]
    changed, named = _relative(files, root), target.relative_to(root).as_posix()
    if not is_dir and _named_changed(named, target, root, changes.changed, changed):
        changed = changed | {named}
    return BaseSelection(revision, changes.commit, changed, named, is_dir, _relative(changes.deleted, root))


def _in_worktree(path: Path) -> Tuple[bool, Optional[bool]]:
    """(whether path is itself a symbolic link, whether a regular file is there, links followed: None when that cannot be
    told); raises when path itself cannot be looked at. What the working tree holds at a changed path, asked here alone"""
    link = path_is_symlink(path)
    try:
        return link, path_is_file(path)
    except (OSError, ValueError):
        return link, None


def _gone_from_worktree(path: Path) -> bool:
    """Skip when the path is no longer a file in the working tree (deleted, turned into a directory); a failed
    probe (no permission, etc.) is not skipped but left to check_file, which reports an error and withholds the
    go-ahead (pre-commit's worktree form, cli_commands)"""
    try:
        return _in_worktree(path)[1] is False
    except (OSError, ValueError):
        return False


def no_regular_files(root: Path, changed: Iterable[str], index: Optional[Dict] = None) -> FrozenSet[str]:
    """Those of the changed paths, relative to root, that are no regular file, whatever their names: a symbolic link, a
    submodule. The one question of every road that judges a commit: such a path is no file of the run's own, so by itself
    it places no finding of the cycle step (cli_cycles.place_not_run). index: the staged entries
    (cli_git._read_staged_blobs: None for a link or a submodule), which alone say it for a staged commit; without it the
    working tree does. A path of which it cannot be told is not among them: nothing is taken away on a question that was
    not answered"""
    if index is not None:
        return frozenset(name for name in changed if index.get(name, b"") is None)
    return frozenset(name for name in changed if _no_file_there(root / name))


def _no_file_there(path: Path) -> bool:
    """Whether a path of the working tree is known to be no regular file itself"""
    try:
        link, file = _in_worktree(path)
    except (OSError, ValueError):
        return False
    return link or file is False


def _named_changed(named: str, target: Path, root: Path, every: Iterable[Path], changed: FrozenSet[str]) -> bool:
    """Whether the file a person names changed since the revision: its own name (a file that is a link stands under
    its own name, project_place.named_place, and the link itself may have changed) or the place it reaches (main
    selected the place reached, k2-1)"""
    if named in changed or named in _relative(every, root):
        return True
    try:
        return bool(_relative([target.resolve()], root) & changed)
    except (OSError, RuntimeError):
        return False


def _relative(paths: Iterable[Path], root: Path) -> FrozenSet[str]:
    """The project-relative POSIX paths of those under root (the others are outside the project). Whether a path lies
    under root, and under which name, is asked of the one judge of inside (project_place.contains) for its directory,
    links resolved, its last component kept as git names it: git's spelling of the disk and the spelling a person typed
    (another letter case, a link on the way) give one answer (the lead's ruling of 2026-12-22)"""
    top, found, judged = os.path.realpath(root), set(), {}
    for path in paths:
        directory = os.fspath(path.parent)
        if directory not in judged:
            try:
                judged[directory] = contains(top, os.path.realpath(directory))
            except (OSError, ValueError):
                judged[directory] = None
        inside = judged[directory]
        if inside is not None and inside.inside:
            found.add(path.name if inside.rel == "." else f"{inside.rel}/{path.name}")
    return frozenset(found)


def no_changed_file(base: BaseSelection, shown: str) -> None:
    """Standard error's line when none of the files check would check under the path changed (of a file path: the file
    did not change)"""
    if base.is_dir:
        print(visible(f"note: no file under {shown} that check selects changed since {base.revision}; nothing was "
                      "checked"), file=sys.stderr)
    else:
        print(visible(f"note: {unchanged_file(base, shown)}; nothing was checked"), file=sys.stderr)


def unchanged_file(base: BaseSelection, shown: str) -> str:
    """The words for a file path that is no changed file check selects (it did not change, or the scan does not see
    it, as a file .gitignore ignores)"""
    return f"{shown} did not change since {base.revision}, or check does not select it"


def file_summary(base: BaseSelection) -> dict:
    """The summary of check <file> --base for a changed file: no part of a directory's, the stated fact alone"""
    summary: dict = {"text": [], "markdown": [], "json": {}}
    add_base(summary, base, 1)
    return summary


def add_base(summary: dict, base: BaseSelection, files: int) -> None:
    """The summary of check <dir> with the stated fact of --base: the revision and the number of files"""
    from headrace.cli_check_counts import add_counts
    counted = count_noun(files, "file")
    summary["text"] = list(summary.get("text") or []) + [visible(f"Changed since {base.revision}: {counted}")]
    summary["markdown"] = list(summary.get("markdown") or []) + [
        visible(f"**Changed since**: {base.revision}, {counted}") + "\n"]
    add_counts(summary, base={"revision": base.revision, "files": files})
