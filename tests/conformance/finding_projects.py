"""The scratch projects in which every kind of finding of conformance.findings is made for real: a Python project and
an R project, each case file holding a finding of its kind and one of another kind (so that an exemption can be seen
to leave the other one in place), and a project of each other family whose cases (FAMILY_CASES) need one. A kind made
only when code is about to be written (dependency_cycle) is checked with the new code NEW_CODE gives for its path."""
from pathlib import Path
from typing import Dict, Tuple

import yaml

from cycle_projects import BASES, probe

PY_RULES = {
    "layers": [{"name": "views", "pattern": "src/views/**", "forbidden_dependencies": ["repositories"]},
               {"name": "repositories", "pattern": "src/repositories/**"}],
    "size": {"max_file_lines": 40},
    "forbidden_patterns": {"dangerous_calls": True},
    "unused_imports": {"enabled": True},
}
# A project whose rules name a second opinion that is required, on a host that has enabled nothing: Headrace's own
# finding of the kind is made for every checked file, without any program (the designer's answer 40)
OPINION_RULES = {"second_opinion": {"command": ["tools/second-opinion", "--strict"], "name": "reviewer",
                                    "required": True}}
R_RULES = {
    "language": "r",
    "r": {"top_level": [{"paths": ["analysis/**"], "max_ratio": 0.0}], "implicit_globals": {"enabled": True},
          "side_effects": [{"paths": ["R/**"], "scope": "anywhere"}], "artifacts": {"allowed": ["output/**"]},
          "numbered_files": ["analysis/**"], "read_only": ["data/**"], "entry_points": ["run.R"]},
}
_R_OTHER = "BadName <- function() {\n  1\n}\n"  # a naming finding beside the R case
_BODY = ("".join(f"    x{i} = value + {i}\n" for i in range(9))
         + "    return x0 + x1 + x2 + x3 + x4 + x5 + x6 + x7 + x8\n")
_THREE_NAMES = "".join(f"def shared_{name}(a):\n    return a + {n}\n\n\n" for n, name in enumerate(("a", "b", "c")))

# kind -> (project, the path checked, the files of the case: path -> text)
CASES: Dict[str, Tuple[str, str, Dict[str, str]]] = {
    "naming": ("py", "src/naming_case.py", {"src/naming_case.py": "def BadName():\n    return 1\n"}),
    "dependency": ("py", "src/views/dependency_case.py", {
        "src/repositories/store.py": "def load():\n    return 1\n",
        "src/views/dependency_case.py": ("from src.repositories.store import load\n\n\n"
                                         "def show():\n    return load()\n")}),
    "size": ("py", "src/size_case.py", {"src/size_case.py": "".join(f"VALUE_{i} = {i}\n" for i in range(45))}),
    "duplication": ("py", "src/duplication_case.py", {
        "src/duplication_case.py": _THREE_NAMES, "src/duplication_other.py": _THREE_NAMES.replace("+", "*")}),
    "duplicate_content": ("py", "src/content_case.py", {
        "src/content_case.py": "def first_copy(value):\n" + _BODY,
        "src/content_other.py": "def second_copy(value):\n" + _BODY}),
    "test_presence": ("py", "src/coverage_case.py", {"src/coverage_case.py": "def BadName():\n    return 1\n"}),
    "pattern": ("py", "src/pattern_case.py", {"src/pattern_case.py": "def run(text):\n    return eval(text)\n"}),
    "unused_import": ("py", "src/unused_import_case.py", {"src/unused_import_case.py": "import os\n\nVALUE = 1\n"}),
    "parse_error": ("py", "src/parse_error_case.py", {"src/parse_error_case.py": "def broken(:\n    return 1\n"}),
    "file": ("py", "src/missing_case.py", {}),
    "path": ("py", "../outside/outside_case.py", {"../outside/outside_case.py": "VALUE = 1\n"}),
    # A project of its own, whose rules file cannot be loaded (its top level is not a mapping): the defaults' naming
    # finding beside it
    "rules_file": ("rules", "src/rules_case.py", {"src/rules_case.py": "def BadName():\n    return 1\n"}),
    "script_structure": ("r", "analysis/load.R", {"analysis/load.R": "raw_counts <- read.csv('in.csv')\n" + _R_OTHER}),
    "implicit_global": ("r", "analysis/use.R", {
        "analysis/use.R": "summary_of <- function() {\n  nrow(raw_counts)\n}\n" + _R_OTHER}),
    "side_effect": ("r", "R/side.R", {"R/side.R": "save_it <- function(d) {\n  write.csv(d, 'x.csv')\n}\n" + _R_OTHER}),
    "artifact_placement": ("r", "data/stray.csv", {"data/stray.csv": "a,b\n1,2\n"}),
    "dependency_cycle": ("py", "src/cycle_case.py", {
        "src/cycle_case.py": "def BadCycle():\n    return 1\n",
        "src/cycle_other.py": "from src import cycle_case\n\n\ndef other():\n    return cycle_case\n"}),
    "second_opinion": ("opinion", "src/opinion_case.py", {"src/opinion_case.py": "def BadName():\n    return 1\n"}),
}
# (kind, family) -> the path checked and the files of a finding of the kind at the family's own severity
# (conformance.findings.Kind.severity_by_family)
FAMILY_CASES: Dict[Tuple[str, str], Tuple[str, Dict[str, str]]] = {
    ("dependency", "r"): ("R/use.R", {"R/use.R": "library(dplyr)\nuse_it <- function() {\n  1\n}\n"}),
    ("naming", "r"): ("analysis/02_clean.R", {"analysis/02_clean.R": "clean_up <- function() {\n  1\n}\n"}),
    # The cases of the R kinds at a level other than their default (review of stream small, finding 7)
    ("script_structure", "r"): ("analysis/src.R", {
        "run.R": "run_all <- function() {\n  1\n}\n",
        "analysis/src.R": "do_it <- function() {\n  source('analysis/load.R')\n}\n"}),
    ("implicit_global", "r"): ("analysis/val.R", {
        "analysis/consts.R": "cutoff <- 3\n",
        "analysis/val.R": "source('analysis/consts.R')\nk <- function() {\n  cutoff + 1\n}\n"}),
    ("side_effect", "r"): ("analysis/ro.R", {
        "analysis/ro.R": "dump_it <- function(d) {\n  write.csv(d, 'data/out.csv')\n}\n"}),
}
# The cases of the dependency_cycle finding in every family, at each family's own default (its cell in the row): the
# probe of cycle_projects under cyc/<family>/, in the Python project, the R project or a project of the family
for _family in BASES:
    _files, _rel, _text = probe(_family, f"cyc/{_family}/")
    FAMILY_CASES[("dependency_cycle", _family)] = (_rel, _files)
# The new code a case's path is checked with (check_new_code), by kind or (kind, family); every other case is checked
# as the file on disk (check_file)
NEW_CODE: Dict = {"dependency_cycle": "from src import cycle_other\n\n\ndef BadCycle():\n    return cycle_other\n",
                  **{("dependency_cycle", family): probe(family, f"cyc/{family}/")[2] for family in BASES}}
# The project each family's cases are made in: the Python and the R project, else a project of the family's own
PROJECT_OF_FAMILY = {family: {"python": "py", "r": "r"}.get(family, family) for family in BASES}
PROJECTS = ("py", "r", *(name for name in PROJECT_OF_FAMILY.values() if name not in ("py", "r")), "opinion", "rules")
UNLOADABLE_RULES = "- the top level of these rules is not a mapping\n"  # the rules file of the project "rules"
R_BASE = {"DESCRIPTION": "Package: demo\nVersion: 0.1\n"}


def build(base: Path, project: str, extra_rules: dict = None) -> Path:
    """The project ("py" or "r") under base/<project>, its rules with extra_rules added at the top level"""
    root = base / project
    own = {"py": PY_RULES, "r": R_RULES, "opinion": OPINION_RULES, "rules": {}}.get(project)
    own = {"language": BASES[project][0]} if own is None else own
    rules = dict(own, **(extra_rules or {}))
    text = UNLOADABLE_RULES if project == "rules" else yaml.safe_dump(rules, sort_keys=False)
    files = {".headrace/rules.yaml": text, **(R_BASE if project == "r" else {})}
    for case_project, _, case_files in CASES.values():
        if case_project == project:
            files.update(case_files)
    for (_, family), (_, case_files) in FAMILY_CASES.items():
        files.update(case_files if project == PROJECT_OF_FAMILY.get(family, family) else {})
    for rel, text in files.items():
        path = (root / rel).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def exempting(project: str) -> dict:
    """The exemptions that exempt each case file of project from its own kind's check, where it can be named"""
    from conformance.findings import exemption_name
    entries = [{"pattern": rel, "reason": f"case {kind}", "checks": [exemption_name(kind)]}
               for kind, (case_project, rel, _) in CASES.items()
               if case_project == project and exemption_name(kind) is not None]
    return {"exemptions": entries}


def project_of(kind: str) -> str:
    return CASES[kind][0]


def path_of(kind: str) -> str:
    return CASES[kind][1]
