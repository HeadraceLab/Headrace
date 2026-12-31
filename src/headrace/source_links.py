"""
Source links - the symbolic links the scan's walk does not enter, and the words that name them (queue row AZ14-2, the
designer's entry 2 B of 2026-12-04: "a silence never reads as a pass")

The walk of the scan (source_walk.walk_source_files) enters no directory that is a symbolic link. Each such link in a
directory it enters, under a name it does not skip, is classified here once: where it leads (inside the project,
outside it) or that it leads nowhere (a link the system cannot follow: it leads to nothing, or in a loop). The walk
cannot tell what a link that leads nowhere was meant for, so every such link is named, whatever its name (reading 5:
the state is said without "the directory"). A link to a file is no link not entered: the walk lists it as a file,
inside the project and outside it, and the scan's map reads it only while its real path lies inside the project (one
that leads outside is named as a link not read: the row "source" of repository_files.FILE_KINDS and not_held_record, the
designer's letter 8 (a) of 2026-12-22). The designer's predicate (reading 8 of 2026-12-05), link_counted: a link is counted
unless the scan enters its target; a link to a directory of the project the scan enters is neither counted nor named
(its files are checked under their own path), one to a directory the scan does not enter (ignored, under a default
exclusion, outside the scope) is. Every output names the counted links in the words of links_line and counts them
under SYMLINK_KIND among the files not checked; the files behind such a link were not read through it.
"""
import os
import stat
from typing import Callable, Dict, Iterable, List, NamedTuple, Optional, Set

from .safe_io import error_reason, is_lexically_within
from .visible import count_noun, first_named

# The kind of a link not entered in the counts of the files not checked (files_not_checked.by_kind)
SYMLINK_KIND = "symlink"
# Where a link not entered leads: to a directory inside the project, to one outside it, or nowhere
INSIDE, OUTSIDE, NOWHERE = "inside", "outside", "nowhere"
# The state of a link the system cannot follow, the one source of its words (reading 5 says it of a path a person
# names, unsearchable; this module of a link the walk did not enter)
LEADS_NOWHERE = "a symbolic link that leads nowhere ({reason})"


class LinkNotEntered(NamedTuple):
    """A symbolic link the scan's walk did not enter: its project-relative POSIX path, where it leads as it is written
    (os.readlink), its state (INSIDE, OUTSIDE or NOWHERE), for NOWHERE the system's reason, and for INSIDE the
    project-relative POSIX path of the directory it leads to with every link resolved ("" the project root), which
    link_counted asks of the walk (not in the JSON outputs)"""
    path: str
    target: str
    state: str
    reason: str = ""
    resolved: str = ""

    def as_json(self) -> Dict[str, str]:
        """The link as the JSON outputs give it (links_not_entered): path, target, state, and reason for NOWHERE"""
        found = {"path": self.path, "target": self.target, "state": self.state}
        return {**found, "reason": self.reason} if self.state == NOWHERE else found


def leads_nowhere(reason: str) -> str:
    """"a symbolic link that leads nowhere (<reason>)": the words of a link the system cannot follow"""
    return LEADS_NOWHERE.format(reason=reason)


class WalkedLinks:
    """What the scan's walk records of what it did not enter: found, each link not entered in a directory it entered
    (in the order the walk met them), entered, the project-relative POSIX path of every directory it entered ("" the
    root), and switched_off, the reason (source_walk.skip_reason, a result_notes.Cut) of each directory it did not
    enter because a FILE switched it off (a marker inside it, a build file beside it; design K5, line L1), in the order
    the walk met them; a directory skipped by its own name or by .gitignore is not recorded there"""

    def __init__(self) -> None:
        self.found: List[LinkNotEntered] = []
        self.entered: Set[str] = set()
        self.switched_off: list = []


# How many directories a file switched off are named, one line each, before the rest are counted (the lead's ruling
# of 2026-12-19 on K5: "where one project shows many, the lines are bounded by 'and N more'")
SWITCHED_OFF_NAMED = 5


def switched_off_lines(reasons: Iterable) -> List[str]:
    """The lines that name the directories a file switched off, one each (the reason's sentence, its note(): "<file>:
    marks <directory> as <what>, a directory the scan does not enter; no file under it is checked"), the first
    SWITCHED_OFF_NAMED of them in the order given, then "and N more directories ..." for the rest; [] for none"""
    reasons = list(reasons)
    lines = [reason.note() for reason in reasons[:SWITCHED_OFF_NAMED]]
    more = len(reasons) - SWITCHED_OFF_NAMED
    if more > 0:
        lines.append(f"and {count_noun(more, 'more directory', plural='more directories')} the scan does not enter, "
                     "each marked by a file in or beside it")
    return lines


def link_counted(link: LinkNotEntered, enters: Callable[[str], bool]) -> bool:
    """The designer's predicate (reading 8 of 2026-12-05), the one place of the choice: a link is counted (and named)
    unless the scan enters its target. enters(rel) is the scan's own decision for the project directory rel (the
    walk's record of the directories it entered, and the scope); a link outside the project, one that leads nowhere
    and a loop are counted"""
    return link.state != INSIDE or not enters(link.resolved)


def link_not_entered(path: str, rel: str, root) -> Optional[LinkNotEntered]:
    """The link at path (absolute; rel its project-relative POSIX path) when it is one the walk does not enter: a
    symbolic link to a directory, or one that leads nowhere; None for anything else (a link to a file, which the walk
    reads as the file, and what is no link). Whether it is counted is link_counted's, once the walk is done. It never
    raises"""
    try:
        if not stat.S_ISLNK(os.lstat(path).st_mode):
            return None
        target = os.readlink(path)
    except (OSError, ValueError):
        return None
    try:
        mode = os.stat(path).st_mode
    except OSError as e:
        state, reason = NOWHERE, error_reason(e)
    else:
        if not stat.S_ISDIR(mode):
            return None
        base, resolved = os.path.realpath(root), os.path.realpath(path)
        if is_lexically_within(base, resolved):
            inside = os.path.relpath(resolved, base)
            inside = "" if inside == os.curdir else inside.replace(os.sep, "/")
            return LinkNotEntered(rel, target, INSIDE, resolved=inside)
        state, reason = OUTSIDE, ""
    return LinkNotEntered(rel, target, state, reason)


def link_words(link: LinkNotEntered) -> str:
    """"src (leads to real)", "ext (leads outside the project: ../ext)", "gone (a symbolic link that leads nowhere
    (No such file or directory))\""""
    if link.state == NOWHERE:
        return f"{link.path} ({leads_nowhere(link.reason)})"
    if link.state == OUTSIDE:
        return f"{link.path} (leads outside the project: {link.target})"
    return f"{link.path} (leads to {link.target})"


def links_line(links: Iterable[LinkNotEntered]) -> str:
    """The one line that names the links not entered: "the scan did not enter 1 directory symbolic link: src (leads
    outside the project: ../src)" ("symbolic link" when one of them leads nowhere, since what it was meant for cannot be
    told), the first five named as the unreadable directories' warning names its directories (visible.first_named);
    "" for none"""
    links = list(links)
    if not links:
        return ""
    noun = "directory symbolic link" if all(link.state != NOWHERE for link in links) else "symbolic link"
    counted = count_noun(len(links), noun, plural=noun + "s")
    return f"the scan did not enter {counted}: " + first_named(link_words(link) for link in links)


def links_under(links: Iterable[LinkNotEntered], base: str) -> List[LinkNotEntered]:
    """The links that lie under the project-relative POSIX directory base ("." for every one)"""
    prefix = base.rstrip("/") + "/"
    return [link for link in links if base in (".", "") or link.path.startswith(prefix)]


def from_json(entries: Iterable[Dict]) -> List[LinkNotEntered]:
    """The links of a JSON answer's links_not_entered (as_json), for the outputs written from an answer (SARIF)"""
    return [LinkNotEntered(entry["path"], entry["target"], entry["state"], entry.get("reason", "")) for entry in entries]
