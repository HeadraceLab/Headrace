"""
CLI R findings - the write-time artifact rule the pre-commit hook applies to the staged paths that are no source files
(check_other_staged_paths; decisions Addendum 17), its findings printed as those of a source file

The r section's findings of the directory mode of check and of report that no check of a source file gives (the
project requirements and the misplaced artifacts, _with_project_findings) moved with the directory result to
core_directory (stream dir-move of 2026-11-29); both names are re-exported here.
"""
from typing import List, Optional

from headrace.cli_report import _print_file_violations, print_pass_line
from headrace.core import severity_counts_text
from headrace.core_directory import REQUIREMENT_FILES, _with_project_findings  # noqa: F401  (re-exported: moved)
from headrace.visible import visible


def check_other_staged_paths(guard, files: List[str], code_files: List[str],
                             checked: Optional[List[str]] = None) -> List[str]:
    """The pre-commit check of the paths of files (the changed files Git lists) that code_files (the source files
    checked) leaves out, when R is a project language: the r section's write-time artifact rule, as check_new_code
    applies it (scope, exemptions, ignore_patterns and the .gitignore files included), each path judged by its name
    alone (its content is not read); the findings printed as those of a source file. Returns the paths denied the
    go-ahead (and appends to checked those a check ran for, ruling RV4); nothing is checked without R"""
    if "r" not in guard.languages:
        return []
    from headrace.cli_not_checked import is_not_checked, not_checked_marked, refusal_reason
    sources, blocked = set(code_files), []
    with guard.scan_snapshot():
        for path in (path for path in files if path not in sources):
            result = guard.check_bytes(path, b"")
            if checked is not None and not is_not_checked(result):
                checked.append(path)
            if result.violations:
                _print_file_violations(path, result.violations)
            if result.go_ahead:
                print_pass_line(path, result)  # the reading Q5, as for a source file
            else:
                blocked.append(not_checked_marked(path, result))
                print(visible(f"   ⛔ {path} does not pass ({result.risk_score}/100, "
                              f"{refusal_reason(result)}): "
                              f"{severity_counts_text(result.violations)}"))
    return blocked
