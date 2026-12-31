"""The guard over guard 1's own state table (the second look at d70c56cf, M1 and L4, one class: a column of the table
typed by hand that no cell can hold): which files a state reaches, read from the program's answers, never typed; a
state that closes the gate refuses a write by itself; the two states of a pair meet in a file.

A file is reached by a part of a project when the program's answer about it (check_file) shows the part: a file
outside the scope by the scope's note; an exempt file by an exemption of the project's rules that matches it (the
answer cannot show it where the file is outside the scope too: it counts as outside, the designer's reading 1);
every file of a project with a required opinion by the result's field second_opinion (answered, not checked or not
asked: an exempt file or one outside the scope is "not asked", which is where the two states meet); and every file by
the states of the whole project (a rules file that cannot be loaded, enforcement off, a rule at threshold 0)."""
import fnmatch
from typing import Dict, List

from conformance.state_grid import WRITERS
from conformance.state_readers import written
from conformance.states import PROJECTS, called

WHOLE = ("unloadable", "enforcement-off", "threshold-0", "enforcement-unloadable")


def reaches(run: Dict, part: str, rel: str, name: str) -> bool:
    """Whether the part's state reaches rel in the project name"""
    answer = run["file"].get(("api.check_file", rel)) or {}
    notes = [str(note) for note in answer.get("skipped_checks") or []]
    if part in WHOLE:
        return True
    if part in ("scope-some", "scope-none"):
        from headrace.core_scope import OUTSIDE_SCOPE_NOTE
        return any(note.startswith(OUTSIDE_SCOPE_NOTE) for note in notes)
    if part == "exempt":
        rules = PROJECTS[name].rules
        return isinstance(rules, dict) and any(fnmatch.fnmatch(rel, entry["pattern"])
                                               for entry in rules.get("exemptions") or [])
    if part == "opinion":
        return isinstance(answer.get("second_opinion"), dict)
    raise ValueError(f"no reading of the part {part}")


def meeting(run: Dict, name: str) -> List[str]:
    """The files of the project name that both parts of a pair reach"""
    one, two = name.split("+")
    return [rel for rel in called(name) if reaches(run, one, rel, name) and reaches(run, two, rel, name)]


def refused_alone(run: Dict, plain: Dict, name: str) -> List[str]:
    """The writes (entry point and file) the project refuses that the project with the plain rules makes; a write
    closed because the rules file cannot be loaded is refused by the state (the ruling on k1a1-2: closed_by_rules)"""
    from conformance.state_readers import closed_by_rules
    return [f"{entry} {rel}" for entry in WRITERS for rel in called(name)
            if (written(run["file"].get((entry, rel))) is False or closed_by_rules(run["file"].get((entry, rel))))
            and written(plain["file"].get((entry, rel))) is True]
