"""The runs that show which kinds each level key moves (review of S2, finding F2): the finding projects of
conformance.finding_projects with two more case files (a container function, a call a custom pattern names), checked
once with base rules and once with each level key set to a level other than its default; the kinds whose findings
change level are the kinds the key sets (core_findings.Kind.level_keys)."""
import copy
from pathlib import Path
from typing import Dict, List, Tuple

import yaml

from conformance.entry_calls import inside, quiet
from conformance.finding_projects import CASES, FAMILY_CASES, NEW_CODE, PY_RULES, R_BASE, R_RULES

EXTRA_FILES = {
    "src/container_case.py": ("def outer(value):\n    def first():\n        return value + 1\n\n"
                              "    def second():\n        return value + 2\n\n    return first() + second()\n"),
    "src/print_case.py": "def show(value):\n    print(value)\n",
    # above both soft thresholds and within both limits: a file notice and a function notice, info whatever is set
    "src/soft_case.py": ("def soft(value):\n    first = value\n    second = first + 1\n    return second\n\n\n"
                         + "".join(f"VALUE_{i} = {i}\n" for i in range(20))),
}
_CUSTOM = {"id": "no_print", "regex": r"print\(", "message": "no print calls"}
PY_BASE = {**copy.deepcopy(PY_RULES), "size": {"max_file_lines": 40, "warn_file_lines": 20, "max_function_lines": 5,
                                                "warn_function_lines": 3},
           "forbidden_patterns": {"dangerous_calls": True, "custom": [dict(_CUSTOM)]}}
R_LEVEL_BASE = copy.deepcopy(R_RULES)


def _set(rules: Dict, key: str) -> Dict:
    """rules with the level key set to error (info for a key whose default is error: dependency_cycles.severity)"""
    rules = copy.deepcopy(rules)
    if key == "size.overrides[].severity":
        rules["size"]["overrides"] = [{"pattern": "src/**", "severity": "error"}]
    elif key == "size.overrides[].container_severity":
        rules["size"]["overrides"] = [{"pattern": "src/**", "container_severity": "error"}]
    elif key in ("overrides[].severity", "overrides[].container_severity"):  # the top-level list (answer 41)
        rules["overrides"] = [{"pattern": "src/**", key.split(".")[1]: "error"}]
    elif key == "forbidden_patterns.custom[].severity":
        rules["forbidden_patterns"]["custom"] = [dict(_CUSTOM, severity="error")]
    else:
        *parents, name = key.split(".")
        node = rules
        for part in parents:
            node = node.setdefault(part, {})
        node[name] = "info" if key in _DEFAULT_ERROR else "error"
    return rules


# key -> the project whose findings it can move
KEYS: Dict[str, str] = {
    "size.severity": "py", "size.container_severity": "py", "size.overrides[].severity": "py",
    "size.overrides[].container_severity": "py", "overrides[].severity": "py", "overrides[].container_severity": "py",
    "duplication.severity": "py", "duplication.content.severity": "py",
    "test_presence.severity": "py", "forbidden_patterns.severity": "py", "forbidden_patterns.custom[].severity": "py",
    "unused_imports.severity": "py", "r.implicit_globals.severity": "r", "dependency_cycles.severity": "py",
}
# The level keys whose default is error (the table of keys)
_DEFAULT_ERROR = ("dependency_cycles.severity",)
# The new code each case path is checked with, where its kind is made only for code about to be written
_NEW_CODE_OF = {rel: NEW_CODE[kind] for kind, (_, rel, _) in CASES.items() if kind in NEW_CODE}


def _write(root: Path, project: str, rules: Dict) -> List[str]:
    files = {".headrace/rules.yaml": yaml.safe_dump(rules, sort_keys=False), **(R_BASE if project == "r" else {}),
             **(EXTRA_FILES if project == "py" else {})}
    paths = list(EXTRA_FILES) if project == "py" else []
    for case_project, rel, case_files in CASES.values():
        if case_project == project and not rel.startswith(".."):
            files.update(case_files)
            paths.append(rel)
    for (_, family), (rel, case_files) in FAMILY_CASES.items():
        if family == project:
            files.update(case_files)
            paths.append(rel)
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return [p for p in dict.fromkeys(paths) if (root / p).exists()]


def levels(base: Path, project: str, rules: Dict) -> Dict[Tuple[str, str, str], str]:
    """(file, kind, message) -> level of every finding of the project's case files under rules"""
    from headrace import Headrace
    base.mkdir(parents=True)
    paths = _write(base, project, rules)
    with inside(base):
        guard = quiet(Headrace, str(base))
        # a message under an override ends by naming it ("; set by size.overrides ..."): the finding is the same
        checked = {rel: quiet(guard.check_new_code, rel, _NEW_CODE_OF[rel]) if rel in _NEW_CODE_OF
                   else quiet(guard.check_file, rel) for rel in paths}
        return {(rel, v.type, v.message.split("; set by size.overrides")[0].split("; set by overrides")[0]): v.severity
                for rel, result in checked.items() for v in result.violations}


def moved(base: Path, key: str) -> Dict[str, set]:
    """kind -> the levels its findings moved to when the key is set (only the kinds that moved)"""
    project = KEYS[key]
    rules = PY_BASE if project == "py" else R_LEVEL_BASE
    before, after = levels(base / "before", project, rules), levels(base / "after", project, _set(rules, key))
    found: Dict[str, set] = {}
    for finding, level in after.items():
        if finding in before and before[finding] != level:
            found.setdefault(finding[1], set()).add(level)
    return found
