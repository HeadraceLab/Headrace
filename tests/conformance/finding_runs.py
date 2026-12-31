"""The runs of the finding projects shared by the test modules of list 1: each project built once per module, in its
plain form, with each case file exempt from its own kind's check, and with a baseline written by `headrace baseline`;
the result of each case through the Python API."""
from pathlib import Path
from typing import Dict

from conformance.entry_calls import cli, inside, quiet
from conformance.finding_projects import CASES, FAMILY_CASES, NEW_CODE, PROJECT_OF_FAMILY, PROJECTS, build, exempting

VARIANTS = ("plain", "exempt", "baseline")


def _check(guard, key, rel):
    """The check of a case: of its new code (NEW_CODE) or of the file on disk"""
    return quiet(guard.check_new_code, rel, NEW_CODE[key]) if key in NEW_CODE else quiet(guard.check_file, rel)


def _results(root: Path, project: str) -> Dict:
    from headrace import Headrace
    with inside(root):
        guard = quiet(Headrace, str(root))
        found = {kind: _check(guard, kind, rel) for kind, (case_project, rel, _) in CASES.items()
                 if case_project == project}
        found.update({key: _check(guard, key, rel) for key, (rel, _) in FAMILY_CASES.items()
                      if PROJECT_OF_FAMILY.get(key[1], key[1]) == project})
        return found


def run_all(base: Path) -> Dict[str, Dict]:
    """variant -> kind -> the CheckResult of the kind's case; and "roots" -> (variant, project) -> the root"""
    found: Dict[str, Dict] = {variant: {} for variant in VARIANTS}
    roots = {}
    for project in PROJECTS:
        for variant in VARIANTS:
            extra = exempting(project) if variant == "exempt" else None
            root = build(base / variant, project, extra)
            if variant == "baseline":
                found.setdefault("baseline_output", {})[project] = cli(root, "baseline")[1]
            roots[(variant, project)] = root
            found[variant].update(_results(root, project))
    found["roots"] = roots
    return found
