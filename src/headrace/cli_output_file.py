"""
CLI output file - the file a command's --output names (report, visualize): written, or refused with one line that says
why; a directory on its way whose contents cannot be told (no search permission, a symbolic link that leads nowhere or
in a loop) is named with its state, alike in the three ways, and nothing is written (IT-2; Headrace's own writers do not
write through such a link). A symbolic link at the file itself is replaced by the file (finding 02-3, line R-B of
2026-12-12): a repository that commits architecture_report.md as a link to a file outside it cannot have report -o
write there. On POSIX the open never follows a link (O_NOFOLLOW); Windows has no such flag, so there a newly made file
is made exclusively (O_EXCL) and a link put back between its removal and the open makes the write fail, while a link
made over an existing file in that moment would be followed (docs/GUIDE.md, Known limitations).

A directory on the way does not lead outside either (the review's M1 of 2026-12-12, the second look's M1 of
2026-12-17 and the short look's F4 and F5 of 2026-12-18, the lead's rulings; what the repository holds may not lead
outside it, what a person names is followed, as the designer's answer 3 of 2026-12-12 rules for the files Headrace
reads). One rule, whatever the spelling: where a directory on the way lies, read as text, says what holds it: under
the project's root (the root found from its markers, alike for report and visualize), the root; otherwise under the
current directory, the current directory. A directory on the way that is a symbolic link whose real place lies
outside what holds it refuses the write, also when the path goes on to name a place outside; a path whose way stays
outside both is written as given, the links on its way included. The refusal names the directory as written, never
what it leads to.

Split out of cli_report.py, which re-exports write_output and _output_report.
"""
import os
import sys
from pathlib import Path
from typing import List, Optional, Tuple

from headrace.project_place import NO_IDENTITY, Project, is_project, project
from headrace.safe_io import path_is_symlink
from headrace.unsearchable import refused_write
from headrace.utils import error_reason
from headrace.visible import visible


OUTSIDE = "the directory {directory} leads outside the project"
OUTSIDE_HERE = "the directory {directory} leads outside the current directory"


def _root(base) -> Project:
    """The directory base as project_place judges it: its real path and its identity (device and inode, links
    followed; None on a file system that gives no inode numbers, where a directory is base only by the text of its
    real path, the designer's answer 9 of 2026-12-19); base already judged is taken as it is. Raises OSError when
    base itself cannot be examined"""
    return base if isinstance(base, Project) else project(base)


def _is_base(root: Optional[Project], place: str) -> bool:
    return root is not None and is_project(root, place) is not None


def _ancestry(place: str, root: Optional[Project]) -> List[Tuple[str, bool]]:
    """place and every directory above it by its text, the top first, each with whether it or one above it is the
    directory root (project_place.is_project: the same text as its real path, or the same identity)"""
    chain = [place]
    while os.path.dirname(chain[-1]) != chain[-1]:
        chain.append(os.path.dirname(chain[-1]))
    walked, inside = [], False
    for step in reversed(chain):
        inside = inside or _is_base(root, step)
        walked.append((step, inside))
    return walked


def _down(walked: List[Tuple[str, bool]], part: str, root: Optional[Project]) -> None:
    """walked taken one component further down by its text (. stays, .. goes up)"""
    if part == os.curdir:
        return
    if part == os.pardir:
        if len(walked) > 1:
            walked.pop()
        return
    place = os.path.join(walked[-1][0], part)
    walked.append((place, walked[-1][1] or _is_base(root, place)))


def in_project(place: str, project_path) -> bool:
    """Whether place, or a directory above it by its text, is the project directory, as project_place judges a
    directory (the same text as the project's real path, or the same identity: device and inode, links followed),
    never by a prefix of its spelling: a sibling that shares the project's name as a prefix (/p2 beside /p) is not the
    project; a component that is not there yet is judged by the directories above it; a spelling that reaches the
    project through a link, in another letter case or through /tmp -> /private/tmp is the project where the file
    system gives an identity. Raises OSError when the project directory itself cannot be examined"""
    return _ancestry(place, _root(project_path))[-1][1]


def leads_outside(path: Path, base, here: Optional[str], beside=None) -> Optional[str]:
    """The first directory on the way to path, as the person wrote it, that lies inside base by its text (and not
    inside beside, when given) and whose real path leads outside base (None when there is none): each directory taken
    in turn as written, .. after a link included, as the system walks it. Linear in the way: the text and the real
    place are carried down one component at a time, and the real path is asked only where a component is a symbolic
    link. here: the current directory, where a relative path starts (None for an absolute path when it is gone).
    base and beside: a directory, or one already judged (project_place.Project). Raises OSError when base or beside
    cannot be examined"""
    root = _root(base)
    other = _root(beside) if beside is not None else None
    parts = path.parts[:-1]
    anchored = bool(parts) and os.path.isabs(parts[0])
    start = parts[0] if anchored else here
    text, real = _ancestry(start, root), _ancestry(os.path.realpath(start), root)
    held = _ancestry(start, other) if other is not None else None
    for end in range(1 if anchored else 0, len(parts)):
        part = parts[end]
        _down(text, part, root)
        if held is not None:
            _down(held, part, other)
        if part == os.pardir or part == os.curdir:
            _down(real, part, root)
        elif os.path.islink(os.path.join(real[-1][0], part)):
            real = _ancestry(os.path.realpath(os.path.join(real[-1][0], part)), root)
        else:
            _down(real, part, root)
        if text[-1][1] and not (held is not None and held[-1][1]) and not real[-1][1]:
            return os.path.join(*parts[:end + 1])
    return None


def _here(needed: bool) -> Optional[str]:
    """The current directory; None when it no longer exists and is not needed (an absolute path, the short look's F1
    of 2026-12-18). Raises OSError when it is needed and gone"""
    try:
        return os.getcwd()
    except OSError:
        if needed:
            raise
        return None


def outside_on_the_way(path: Path, project) -> Optional[str]:
    """Why the way to path leads outside what holds it (OUTSIDE or OUTSIDE_HERE, the directory named as written), or
    None. One rule for every spelling of a path, relative or absolute (the lead's rulings of 2026-12-18): where a
    directory on the way lies, read as text (made absolute against the current directory, . and .. folded, no link
    followed), says what holds it: under the project's root, the root; otherwise under the current directory, the
    current directory. A directory on the way whose real place lies outside what holds it refuses the write, whatever
    the path goes on to name: the system walks into a link before it takes a .. after it. A path whose way stays
    outside both is followed as given. Raises OSError when the project, or the current directory a relative path
    needs, cannot be examined. The refusal names the first such directory on the way"""
    here = _here(not path.is_absolute())
    root = _root(project)
    found = [(OUTSIDE, leads_outside(path, root, here), root)]
    if here is not None:
        current = _root(here)
        found.append((OUTSIDE_HERE, leads_outside(path, current, here, beside=root), current))
    found = [(len(Path(directory).parts), words, directory, base) for words, directory, base in found
             if directory is not None]
    if not found:
        return None
    _, words, directory, base = min(found, key=lambda item: item[0])  # the first on the way; the root's when both are one
    words = words.format(directory=directory)
    # where the file system gives no identity, the text alone placed it (the designer's answer 9: the reason is named)
    return f"{words}; {NO_IDENTITY}" if base.identity is None else words


def _opened(path: Path, replaced: bool) -> int:
    """The output file opened for writing, never through a link where the system can say so (O_NOFOLLOW): made anew
    exclusively (O_EXCL), so that a link put back where one was removed, or one that appears where nothing was, fails
    the open also where the system has no O_NOFOLLOW (Windows); an existing file is written in place, its mode kept"""
    common = os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        return os.open(path, common | os.O_CREAT | os.O_EXCL, 0o666)
    except FileExistsError:
        if replaced:
            raise
    return os.open(path, common | os.O_TRUNC)


def write_output(text: str, output_path, done_label: str, plain: bool = True, *, project) -> bool:
    """Write to the file given by --output (print when none is given); print an error and return False when it
    cannot be written (a directory, its parent a file, no permission, a directory on its way inside the project that
    leads outside it, etc.). plain: whether the text follows the plain mode (cli_plain; not an HTML report or a
    Mermaid diagram); project: the root of the project the command read, found from its markers"""
    from headrace.cli_plain import print_as_is, written_text
    if output_path:
        path = Path(output_path)
        try:
            untold = refused_write(path)  # a directory that cannot be told: its state, nothing written (IT-2)
            if untold is not None:
                raise ValueError(untold)
            outside = outside_on_the_way(path, project)  # a committed link on the way (the looks' M1)
            if outside is not None:
                raise ValueError(outside)
            path.parent.mkdir(parents=True, exist_ok=True)
            replaced = path_is_symlink(path)
            if replaced:  # a link at the output is replaced (finding 02-3, line R-B)
                os.unlink(path)
            with open(_opened(path, replaced), "w", encoding="utf-8") as f:
                f.write(written_text(text, plain))
        except (OSError, ValueError) as e:
            reason = error_reason(e) if isinstance(e, OSError) else (str(e) or type(e).__name__)
            print(visible(f"error: cannot write the output file: {output_path} ({reason})"), file=sys.stderr)
            return False
        print(visible(f"{done_label}: {path}"))
    elif plain:
        print(text)
    else:
        print_as_is(text)
    return True


def _output_report(report, output_path, plain: bool = True, *, project) -> bool:
    """Output the report; print an error and return False when the output file cannot be written"""
    return write_output(report, output_path, "report generated", plain, project=project)
