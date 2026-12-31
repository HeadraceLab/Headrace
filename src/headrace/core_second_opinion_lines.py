"""
Core second opinion lines - what rules check says of what the second opinion's command could run (the designer's
answer Q5 of 2026-11-30 and the lead's rulings on its review), read from the table of programs and from what is
closed (core_second_opinion_closed).

Silence only for what Headrace knows to be harmless (round 6's M1). Open: the command names a path inside the project
that nothing closes, or its first element resolves there unclosed (a warning, an error with required: true).
Established safe: the program is one Headrace knows, every option, wrapper and NAME=value element of the command is
one Headrace knows to be harmless, the list names project paths and every place the program loads code from is closed
whole. Outside: the first element resolves outside, is no interpreter, and the list names nothing of the project: an
info line (the lead's ruling on the second look's M2), never silence. Cannot tell: everything else, one warning.
"""
import os
from typing import Dict, List, Optional, Tuple

from .core_second_opinion_closed import (_WILD, INTERPRETERS, ROOT, SCRIPT, THROUGH, Floor, Program, Protect, Root,
                                         _folded, _has_slash, _stem, floor_of, gives_code, is_interpreter, names,
                                         path_elements, protect_of, protect_reason, reading, root_of)
from .unsearchable import ABSENT, directory_presence
from .visible import shown_value

OPEN_LINE = ("second_opinion: the command names {path}, which lies inside the project and is closed neither by the "
             "argument list nor by second_opinion.protect, so an agent could change what the opinion runs: name it in "
             "second_opinion.protect, or run a program outside the project")
DIRECTORY_LINE = ("second_opinion: the command names {path}, which safe_write closes, but not the directory "
                  "{directory}/ that holds it, from which a program may load other files: name it in "
                  "second_opinion.protect ('{directory}/**'), or run a program outside the project")
ROOT_LINE = ("second_opinion: the command names {path} at the project root, which safe_write does not close as a "
             "whole, and a program may load other files from there: move it into a directory of its own named in "
             "second_opinion.protect, or run a program outside the project")
CANNOT_TELL = ("second_opinion: Headrace cannot tell which files of the project {program} loads for this command, so an "
               "agent could change them: name the directory of its code in second_opinion.protect, or run a program "
               "outside the project")
OUTSIDE_LINE = ("second_opinion: {program} lies outside the project and the command names nothing of the project; "
                "whether it loads code of the project cannot be told (a program that reads files from its working "
                "directory reads them from the project directory): if it does, name the directory of that code in "
                "second_opinion.protect")
NOT_TOLD_LINE = ("second_opinion: whether the command's program {program} is there cannot be told ({reason}), so "
                 "Headrace cannot tell what it runs: make its directory searchable for Headrace's user, or run a program "
                 "outside the project")
WHOLE_LINE = ("second_opinion: the command names the project directory itself ({item}), so safe_write closes every "
              "file of the project: name the program's own file or directory instead")
DOUBT_LINE = ("second_opinion: the command gives {program} {element}, which Headrace does not know to be harmless (it "
              "may add a place the program loads code from), so Headrace cannot tell which files of the project it "
              "loads: leave it out, or run a program outside the project")
OUTSIDE_GLOB = "second_opinion.protect: '{glob}' leads out of the project, so it closes nothing"
EXCLUSIONS_ONLY = ("second_opinion.protect holds exclusions only, so it closes every file of the project but those "
                   "they name")


_PROBES = ("~headrace-probe~", "~headrace-probe~/~headrace-probe~.py")  # names below a directory that only a whole glob takes


def _closed_itself(floor: Floor, protect: Protect, reached) -> bool:
    if any(any(_folded(name)[:len(place)] == place for place in floor.closed) for name in reached):
        return True
    return protect_reason(protect, ["/".join(_folded(name)) for name in reached if name], "") is not None


def _may_reach(exclusion_forms: List[str], directory: Tuple[str, ...]) -> bool:
    """Whether an exclusion could reopen a path below the directory: its fixed leading part leads into it or out of
    it, or it starts with a wildcard"""
    for form in exclusion_forms:
        fixed = tuple(part for part in form.split("/"))
        cut = next((index for index, part in enumerate(fixed) if _WILD & set(part)), len(fixed))
        fixed = fixed[:cut]
        if not fixed or fixed[:len(directory)] == directory[:len(fixed)]:
            return True
    return False


def closed_whole(floor: Floor, protect: Protect, directory: Tuple[str, ...]) -> bool:
    """Whether the floor or protect closes the directory (project-relative parts) with everything below it"""
    key = _folded(directory)
    if floor.whole is not None or any(key[:len(place)] == place and len(place) for place in floor.closed):
        return True
    rel = "/".join(key)
    if not all(protect_reason(protect, [f"{rel}/{probe}".lstrip("/")], "") for probe in _PROBES):
        return False
    return protect.wrong or not any(_may_reach(forms, key) for forms in protect.exclusions.values())


def _named(items: List[str], root: Root, project_path) -> List[Tuple[str, list, bool]]:
    """(the element, the names that reach it, whether it is a directory) of every project path the list names: the
    first element as it is started, and the elements the floor reads that are there or hold a separator"""
    from .core_second_opinion_run import program_of
    base = os.sep.join(root.given) or os.sep
    found = []
    first = items[0]
    start = (first if os.path.isabs(first) else os.path.join(base, first)) if _has_slash(first) or \
        os.path.isabs(first) else program_of([first], os.sep.join(root.real) or os.sep)
    if start and names(root, start):
        found.append((first, names(root, start), directory_presence(start, base)[1]))  # cannot tell: a file, the holder above
    for element in path_elements([""] + items[1:]):  # the first element is taken above, as it is started
        value = element[1:] if element.startswith("=") else element
        absolute = value if os.path.isabs(value) else os.path.join(base, value)
        told, is_dir = directory_presence(absolute, base)  # cannot tell counts as named, and as a file (its holder stays)
        if (_has_slash(value) or told != ABSENT) and names(root, value):
            found.append((value, names(root, value), is_dir))
    return found


def program_line(command: Optional[List[str]], settings: Dict, project_path) -> Optional[Tuple[str, str]]:
    """rules check's answer on what the command could run: None (established safe), ("open", line), ("cannot", line),
    ("outside", line) (an outside program naming nothing of the project: an info, never silence) or ("whole", line)"""
    from .config_second_opinion import opinion_text
    items = [item for item in command or () if isinstance(item, str)]
    floor, protect, root = floor_of(items, project_path), protect_of(settings, project_path), root_of(project_path)
    if floor.whole is not None:
        return "whole", WHOLE_LINE.format(item=opinion_text(floor.whole))
    from .core_second_opinion_run import cannot_tell
    told = cannot_tell(items, project_path) if items else None  # IT-1: is it there? cannot tell is a warning
    if told:
        return "cannot", NOT_TOLD_LINE.format(program=opinion_text(items[0]), reason=told)
    named = _named(items, root, project_path)
    for element, reached, _ in named:
        if not _closed_itself(floor, protect, reached):
            return "open", OPEN_LINE.format(path=opinion_text(element))
    index, doubt = reading(items, [element for element, _, _ in named])
    row = INTERPRETERS.get(_stem(items[index])) if index < len(items) else None
    if row is None or THROUGH in row.loads:  # a program Headrace does not know: never silent (the third look's M1)
        if not named and not is_interpreter(items[0]) and _outside(items[0], root):
            return "outside", OUTSIDE_LINE.format(program=opinion_text(items[0]))
        return "cannot", CANNOT_TELL.format(program=opinion_text(items[0]))
    if doubt is not None:  # silence only for what Headrace knows to be harmless (round 6's M1)
        return "cannot", DOUBT_LINE.format(program=opinion_text(items[index]), element=shown_value(opinion_text(doubt)))
    return _loads_line(row, items, named, floor, protect)


def _loads_line(row: Program, items: List[str], named, floor: Floor, protect: Protect) -> Optional[Tuple[str, str]]:
    """rules check's answer for a program of the table: silent only when every place it loads code from is closed
    whole (the script's directory, the root for ROOT and for code given by an option); a program given nothing of
    the project is never silent"""
    from .config_second_opinion import opinion_text
    program = opinion_text(items[0])
    for element, reached, is_dir in named if SCRIPT in row.loads else ():
        for holder in (tuple(name if is_dir else name[:-1]) for name in reached):
            if not closed_whole(floor, protect, holder):
                if not holder:
                    return "cannot", ROOT_LINE.format(path=opinion_text(element))
                return "cannot", DIRECTORY_LINE.format(path=opinion_text(element),
                                                       directory=opinion_text("/".join(holder)))
    if not named or ROOT in row.loads or gives_code(items):
        if not named or not closed_whole(floor, protect, ()):
            return "cannot", CANNOT_TELL.format(program=program)
    return None


def _outside(first: str, root: Root) -> bool:
    """Whether the first element resolves, as it is started (a slash: in the project directory, an absolute path as
    it is, a bare name on the search path), to a program outside the project"""
    from .core_second_opinion_run import program_of
    start = program_of([first], os.sep.join(root.real) or os.sep)
    return bool(start) and not names(root, start)


def protect_lines(settings: Dict, project_path) -> List[str]:
    """rules check's warnings on protect: a glob that leads out of the project, and a protect of exclusions only"""
    protect = protect_of(settings, project_path)
    lines: List[str] = []  # a glob that leads out of the project: config_lint_globs says it, as of every glob key
    if protect.exclusions and not protect.globs and not protect.wrong:
        lines.append(EXCLUSIONS_ONLY)
    return lines
