"""
Project Tools - the verdict of the project, of a directory or of a file of it (check_project)

The designer's answer 14 of 2026-11-27, with the lead's rulings P1 to P9 and P-a of 2026-11-29: the directory result of
headrace check <dir>, built by the same builder (core_directory), never by one of the tool's own.
"""

from pathlib import Path
from typing import Any, Dict, List

from ..core_rules_file import with_reason
from ..core_directory import directory_result, directory_results, in_directory_form
from ..core_directory_counts import add_unread_sources
from ..core_directory_listing import directory_listing, unreadable_names
from ..core_directory_summary import add_not_checked, check_summary
from ..core_result_json import AT_TOP, answer, notes_at_top, notes_context
from ..guard import Headrace
from ..safe_io import path_exists, path_is_dir, path_is_file
from ..visible import count_noun, verb_for
from .argument_resolver import Arguments, input_schema, relative_path, takes_arguments
from .argument_rows import PROJECT_SUMMARY_FILES
from .base import MCPTool


class _OneFile:
    """check --base's selection, duck-typed, for one file of the project (ruling P4): the directory form over that file
    alone (select, keeps and deleted, as core_directory reads them)"""

    def __init__(self, rel: str):
        self.rel, self.deleted = rel, frozenset()

    def select(self, paths) -> List[str]:
        return [path for path in paths if path == self.rel]

    def keeps(self, file: str) -> bool:
        return file == self.rel


def failing_files(results) -> List:
    """The results of the files that do not pass as the summary lists them: the highest risk first, ties in path order,
    at most PROJECT_SUMMARY_FILES (the lead's ruling P3)"""
    failing = sorted((result for result in results if not result.go_ahead), key=lambda r: (-r.risk_score, r.file))
    return [with_reason(result) for result in failing[:PROJECT_SUMMARY_FILES]]


def omitted(results, shown: List, checked, moves: int = 0) -> str:
    """The summary's omitted: what it leaves out, each only when there is some (the counted findings, the entries of
    baseline.moved_from (moves), the checked files (checked, their paths) that pass, the entries of project findings
    that pass, the files no check ran for, the failing files beyond the bound) and how to get it (the review's L3)"""
    from ..baseline import counted
    from ..core_not_checked import is_not_checked
    passed = [result for result in results if result.go_ahead]
    unchecked = sum(1 for result in passed if is_not_checked(result))
    passing = sum(1 for result in passed if not is_not_checked(result) and result.file in checked)
    projects = len(passed) - unchecked - passing
    beyond = len(results) - len(passed) - len(shown)
    parts = (["violations"] if any(counted(item) for result in results for item in result.violations) else []) + (
        [f"baseline.moved_from ({count_noun(moves, 'entry')})"] if moves else [])
    parts += [f"the {count_noun(passing, 'file')} that {verb_for(passing, 'passes')}"] if passing else []
    parts += [f"the {count_noun(projects, 'entry')} of project findings that {verb_for(projects, 'passes')}"] \
        if projects else []
    parts += [f"the {count_noun(unchecked, 'file')} not checked"] if unchecked else []
    parts += [f"the {count_noun(beyond, 'failing file', plural='failing files')} beyond the {PROJECT_SUMMARY_FILES} of highest risk"] \
        if beyond else []
    if not parts:
        return "nothing is left out of the summary"
    listed = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + ", and " + parts[-1]
    return (f"left out of the summary: {listed}; call check_project with detail \"full\" to get them, narrowed with "
            "path (a directory or a file of the project) to keep the result small")


# The form a full answer says it holds (an answer to a path not checked as a directory is full whatever was asked)
FULL = {"detail": "full"}


class CheckProjectTool(MCPTool):
    """The verdict of the project or a directory."""

    def get_tool_name(self) -> str:
        return "check_project"

    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Checks the project, or a directory or a file of it (path), against the architecture rules "
                            "and gives its verdict, as headrace check <dir> --format json does: whether it passes "
                            "(go_ahead), the highest risk, the counts of the files checked and not checked, and the "
                            "notes; go_ahead is true when no file was checked, and risk_level and summary then say "
                            "not_checked. The summary (the default) lists the files that do not pass, the "
                            f"{PROJECT_SUMMARY_FILES} of highest risk; detail \"full\" lists every file and every new "
                            "or worsened finding, which is large for a large project"),
            "inputSchema": input_schema(self.get_tool_name()),
        }

    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        raw = arguments.separated("path")
        rel, problem = relative_path(guard, raw)
        root = Path(guard.project_path)
        if problem is not None or not path_exists(root / rel):
            # A verdict tool answers in its result (Q6 a): check_file's answer to the same path, its one finding (a
            # path outside the project, a NUL character, a refused name, a path that names nothing: ruling P5)
            return self._unusable(guard, root, guard.check_file(raw))
        directory = root / rel if path_is_dir(root / rel) else (root / rel).parent
        selection = None if path_is_dir(root / rel) else _OneFile(rel)  # a file: the directory form over it (P4)
        paths, unreadable = directory_listing(guard, root, directory, outside_scope=selection is None)
        paths = selection.select(paths) if selection else paths
        # A file the listing leaves out: check_file's answer, with its reason (the review's L1), and for a path that is
        # no regular file (a named pipe, which the listing names so that a directory's check gives it the file error)
        # its "not a file", as check <path> answers it (M1)
        if selection and (not paths or not path_is_file(root / rel)):
            return self._unusable(guard, root, guard.check_file(rel))
        reporter = getattr(getattr(guard, "_scanner", None), "progress", None)
        with guard.scan_snapshot() as scan:  # one walk, whose links the result names (as check <dir>)
            unread, checked, results = directory_results(guard, root, directory, rel, paths, "info", selection,
                                                         progress=getattr(reporter, "checked", None))
            result, summary = directory_result(guard, root, directory, rel, rel, results, checked, scan, unread)
        # the notes the top gives once, each entry counting them (the designer's answer 20 (c) of 2026-12-22)
        context = {"files": results, "unreadable_dirs": unreadable_names(unreadable), AT_TOP: notes_at_top(guard),
                   **notes_context(guard)}  # and the notes by kind, which the bound of the notes names a way for
        if arguments["detail"] == "full":
            return answer("mcp.check_project", result, computed=summary["json"], context=context, own=FULL)
        shown = failing_files(results)
        return answer("mcp.check_project.summary", result, computed=summary["json"], context={**context, "files": shown},
                      own={"detail": "summary", "omitted": omitted(
                          results, shown, {raw.file for raw in checked},
                          len((result.__dict__.get("baseline") or {}).get("moved_from") or {}))})

    @staticmethod
    def _unusable(guard: Headrace, root: Path, found) -> Dict:
        """The answer to a path the tool does not check as a directory, whole in both forms, check_file's result for
        it: its one finding and no file (an unusable path, one that names nothing or is not a file), or the file no
        check ran for with its reason, counted as such (L1); the counts made by the builder, and the fields typed by
        scope in a directory's form over the files it lists (the lead's ruling L2)"""
        from ..core_not_checked import is_not_checked
        sources = [found] if is_not_checked(found) else []
        counts = add_not_checked(add_unread_sources(check_summary(root, sources, ()), []), sources)
        return answer("mcp.check_project", in_directory_form(guard, found, sources), computed=counts["json"],
                      context={"files": sources, AT_TOP: notes_at_top(guard), **notes_context(guard)}, own=FULL)

