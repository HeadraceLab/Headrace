"""
Scan Tools - project scanning and architecture analysis
"""

import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from .argument_resolver import Arguments, input_schema, takes_arguments
from .base import MCPTool
from ..config_not_read import add_not_read_notes
from ..core_result_json import SCAN_WAY, Warned, about_the_rules, bounded_skips, bounded_warnings
from ..core_report import suggestion_order_key
from ..guard import Headrace
from ..scanner import function_count as count_functions
from ..source_extensions import unread_sources
from ..utils import MissingPath, UncoveredPath  # noqa: F401  (still offered by scan_tools)

# The keys of scan_project's default result (D12.1), in this order
SUMMARY_KEYS = ("detail", "total_files", "total_lines", "languages", "project_languages", "subprojects", "warnings",
                "unread_sources", "functions_count", "classes_count", "imports_count", "directories", "largest_files",
                "omitted")
# The summary keys present only where the scan result has them: js_workspace_packages, the number of JS/TS workspace
# packages, where a workspace is declared (the lead's ruling of 2026-11-25), right after subprojects
SUMMARY_KEYS_WHERE_PRESENT = ("js_workspace_packages",)
# The summary's key beside project_languages when present (scan.detect_by_files true, the designer's answer 31)
SUMMARY_MARKS = ("language_marks",)
# The keys of the scan results that hold one row per file (narrowed by path; the warnings, a list of project lines
# and per-file lines, keep their project lines, rework RF8)
PER_FILE_KEYS = ("files", "functions", "classes", "imports", "import_lines", "python_import_candidates")
# The per-file maps nested in the language models ({file: fact}), narrowed by path as well; the other keys of the
# models are project-level facts and stay whole (follow-up ruling S2). rust_crates.modules, {crate root: {module:
# file}}, is narrowed to the module files under path (NESTED_MODULE_MAPS)
NESTED_PER_FILE_MAPS = (("csharp_projects", "files"), ("swift_packages", "files"), ("cpp_projects", "files"))
NESTED_MODULE_MAPS = (("rust_crates", "modules"),)
SUMMARY_MAX_DIRECTORIES = 30
SUMMARY_MAX_FILES = 20
# The sub-projects of each language the summary lists (claim fr-35); detail "full" lists every one
SUMMARY_MAX_SUBPROJECTS = 20
# The files a folded warning names (RS1)
FOLDED_MAX_FILES = 5
_NUMBER = re.compile(r"\d+")


class ScanProjectTool(MCPTool):
    """Scans the project."""
    
    def get_tool_name(self) -> str:
        return "scan_project"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Scans the project structure: files, functions, classes, and imports, with the number of "
                            "files per language; warnings notes when no file of the project language was found. Start "
                            "with the summary (the default): the counts, the directories directly under the root (or "
                            "under path) with their files and lines, the largest files, and the warnings, those of "
                            "several files of one kind folded into one entry with the count and the first five files, and "
                            "unread_sources, the source files no language of the project reads, per extension. "
                            "detail \"full\" returns every file, function, class, and import, and the warning of each "
                            "file, which is large for a large project: narrow it with path (a directory or a file of "
                            "the project); with path, the counts, languages, and warnings cover the files under it, "
                            "while project_languages and subprojects stay those of the whole project"),
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    # The entry fields the tool leaves out: the body hashes of the duplicate body check and the test-code mark that
    # goes with them, which the checks read from the scan results and which would make the response much larger; and
    # cuts, the scan cache's own form of the records of cuts, which the answer gives under their one name, skips
    # (with_not_read_notes; the lead's ruling on finding k3road-3)
    OMITTED_ENTRY_FIELDS = ("content_hashes", "content_hashes_truncated", "test_code", "cuts")

    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        # One read of the scan results, one walk of the tree, for the path, the scan and the unread source files
        # (ruling RV10)
        with guard.scan_snapshot():
            # its edges are built without a file the readers refused: the notes, as the other tools give them (the
            # lead's ruling C of 2026-12-18 on Q1 of the third look at line R-C)
            return with_not_read_notes(guard, self._answer(guard, arguments))

    def _answer(self, guard: Headrace, arguments: Arguments) -> Any:
        """The answer of execute_tool, inside one scan snapshot; a path of unread source files alone is answered, with
        their count (ruling S1a: the row accepts it)"""
        base = arguments["path"]
        full = self._full_result(guard)
        result = _narrowed(full, base)
        # The source files under base no language of the project reads, from the walk of this scan (ruling S1)
        result["unread_sources"] = unread_sources(guard.unread_files(base))
        if arguments["detail"] == "full":
            result["warnings"] = Warned(unmeasured_first(full.get("files"), result.get("warnings")), SCAN_WAY)
            return result
        summary = _summary(result, base)
        # The tree-sitter note names the languages of the files under base (RS4)
        warnings = unmeasured_first(result.get("files"), full.get("warnings"))
        summary["warnings"] = Warned(fold_warnings(warnings, full.get("files"), base), SCAN_WAY)
        return summary

    def _full_result(self, guard: Headrace) -> Dict:
        """The full result of before D12.1: the scan results without OMITTED_ENTRY_FIELDS, unmeasured lengths null; its
        warnings are the scan's, to which _answer adds the line of the lengths not measured (unmeasured_first)"""
        # The scan results carry their warnings; a new dict, so the cached results are not handed out for changes.
        # The files list is new as well, of new entry dicts without OMITTED_ENTRY_FIELDS, so the live scan results
        # keep them
        result = dict(guard.scan_project())
        files = result.get("files")
        if isinstance(files, list):
            result["files"] = [_unmeasured_as_null({key: value for key, value in entry.items()
                                                    if key not in self.OMITTED_ENTRY_FIELDS})
                               if isinstance(entry, dict) else entry for entry in files]
            # A length the scan did not measure (0 in the scan results) is null here, and the warnings of the answer say
            # once which languages need the tree-sitter extra (end-to-end campaign 1, P-011)
            result["functions"] = {name: {**info, "lines": info.get("lines") or None} if isinstance(info, dict)
                                   else info for name, info in (result.get("functions") or {}).items()}
        return result


def under(path: str, base: str) -> bool:
    """Whether the project-relative path is base or lies under it (whole path components)"""
    return base == "." or path == base or path.startswith(base + "/")


def fold_warnings(warnings: Iterable[str], files: Iterable, base: str = ".") -> List[str]:
    """The warnings of the scan results as the default results of the MCP tools give them (rework RS1): the per-file
    warnings ("<path>: <warning>" of a file entry that carries a warning) of the files under base only, and those of
    one kind (_kind) folded into one entry at the place of the first: the count of files, the sentence once (N for a
    number that differs between the files) and the first FOLDED_MAX_FILES files; a kind of
    one file keeps its line. The other warnings (about the project, naming no file) stay as they are."""
    per_file = {f"{entry.get('path')}: {entry.get('warning')}": (str(entry.get("path")), str(entry.get("warning")))
                for entry in files or [] if isinstance(entry, dict) and entry.get("warning")}
    kinds: Dict[str, List] = {}
    order: List = []
    for line in warnings or []:
        if line not in per_file:
            order.append(line)
            continue
        path, warning = per_file[line]
        if not under(path, base):
            continue
        kind = _kind(warning)
        if kind not in kinds:
            kinds[kind] = []
            order.append(kinds[kind])
        kinds[kind].append((path, warning))
    return [entry if isinstance(entry, str) else _folded(entry) for entry in order]


def _kind(warning: str) -> str:
    """The kind of a per-file warning: the warning without its numbers (each written N), the singular sentence of the
    unread-functions warning read as its plural sentence (rework RS8)"""
    from ..tree_sitter_parser import unreadable_warning
    if warning == unreadable_warning(1):
        warning = unreadable_warning(2)
    return _NUMBER.sub("N", warning)


def _folded(members: List) -> str:
    """One entry of fold_warnings for the (path, warning) pairs of one kind"""
    if len(members) == 1:
        return f"{members[0][0]}: {members[0][1]}"
    paths = [path for path, _ in members]
    sentences = {warning for _, warning in members}
    sentence = sentences.pop() if len(sentences) == 1 else _kind(members[0][1])
    if len(paths) <= FOLDED_MAX_FILES:
        return f"{len(paths)} files: {sentence}; the files: {', '.join(paths)}"
    return (f"{len(paths)} files: {sentence}; the first five: {', '.join(paths[:FOLDED_MAX_FILES])} (scan_project with "
            "detail \"full\" lists the warning of each file)")


def _narrowed(result: Dict, base: str) -> Dict:
    """The full result with its per-file keys holding only the files under base (the result itself for ".")"""
    if base == ".":
        return result
    narrowed = dict(result)
    narrowed["files"] = [entry for entry in result.get("files") or []
                         if isinstance(entry, dict) and under(str(entry.get("path", "")), base)]
    for key in ("functions", "classes"):
        narrowed[key] = {name: info for name, info in (result.get(key) or {}).items()
                         if isinstance(info, dict) and under(str(info.get("file", "")), base)}
    for key in ("imports", "import_lines", "python_import_candidates"):
        narrowed[key] = {path: found for path, found in (result.get(key) or {}).items() if under(str(path), base)}
    for model, key in NESTED_PER_FILE_MAPS + NESTED_MODULE_MAPS:
        facts = result.get(model)
        if isinstance(facts, dict) and isinstance(facts.get(key), dict):
            narrowed[model] = {**facts, key: _nested_narrowed(facts[key], base, (model, key) in NESTED_MODULE_MAPS)}
    per_file = {f"{entry.get('path')}: {entry.get('warning')}": str(entry.get("path"))
                for entry in result.get("files") or [] if isinstance(entry, dict) and entry.get("warning")}
    narrowed["warnings"] = [line for line in result.get("warnings") or []
                            if line not in per_file or under(per_file[line], base)]
    return narrowed


def _nested_narrowed(facts: Dict, base: str, modules: bool) -> Dict:
    """A per-file map of a language model with the files under base only; modules: a map {crate root: {module: file}},
    each crate root keeping the module files under base and left out when none is"""
    if not modules:
        return {path: fact for path, fact in facts.items() if under(str(path), base)}
    kept = {root: {name: path for name, path in files.items() if under(str(path), base)}
            for root, files in facts.items() if isinstance(files, dict)}
    return {root: files for root, files in kept.items() if files}


def _summary(full: Dict, base: str) -> Dict:
    """The default result of scan_project (D12.1) built from the (narrowed) full result"""
    files = [entry for entry in full.get("files") or [] if isinstance(entry, dict)]
    prefix = "" if base == "." else base + "/"
    directories: Dict[str, Dict] = {}
    for entry in files:
        path = str(entry.get("path", ""))
        if prefix and not path.startswith(prefix):
            continue  # path names one file: no directory under it
        rest = path[len(prefix):]
        if "/" in rest:
            name = prefix + rest.split("/", 1)[0]
            counts = directories.setdefault(name, {"path": name, "files": 0, "lines": 0})
            counts["files"] += 1
            counts["lines"] += entry.get("lines") or 0
    largest = sorted(({"path": str(entry.get("path", "")), "lines": entry.get("lines") or 0,
                       "functions": len(entry.get("functions") or [])} for entry in files),
                     key=lambda item: (-item["lines"], item["path"]))
    left_out = [key for key in full if key not in SUMMARY_KEYS + SUMMARY_KEYS_WHERE_PRESENT + SUMMARY_MARKS]
    return {
        "detail": "summary",
        "total_files": len(files),
        "total_lines": sum(entry.get("lines") or 0 for entry in files),
        "languages": full.get("languages") if base == "." else _languages(files),
        "project_languages": full.get("project_languages"),
        **({"language_marks": full["language_marks"]} if "language_marks" in full else {}),  # answer 31
        "subprojects": _capped_subprojects(full.get("subprojects")),
        **{key: full[key] for key in SUMMARY_KEYS_WHERE_PRESENT if key in full},
        "warnings": list(full.get("warnings") or []),
        "unread_sources": full["unread_sources"],
        "functions_count": count_functions(full),
        "classes_count": len(full.get("classes") or {}),
        "imports_count": sum(len(found) for found in (full.get("imports") or {}).values()
                             if isinstance(found, (list, tuple, set, dict))),
        "directories": sorted(directories.values(),
                              key=lambda item: (-item["files"], item["path"]))[:SUMMARY_MAX_DIRECTORIES],
        "largest_files": largest[:SUMMARY_MAX_FILES],
        "omitted": (f"left out of the summary: {', '.join(left_out)}; call scan_project with detail \"full\" to get "
                    "them, narrowed with path (a directory or a file of the project) to keep the result small"),
    }


def _capped_subprojects(subprojects):
    """The scan key subprojects with the first SUMMARY_MAX_SUBPROJECTS roots of each language; when it leaves some
    out, "total" gives the number per language and "more" says how to get them all"""
    roots = (subprojects or {}).get("roots") if isinstance(subprojects, dict) else None
    if not isinstance(roots, dict) or all(len(found or ()) <= SUMMARY_MAX_SUBPROJECTS for found in roots.values()):
        return subprojects
    total = {family: len(found or ()) for family, found in roots.items()}
    counts = ", ".join(f"{family} {count}" for family, count in total.items())
    more = (f"the first {SUMMARY_MAX_SUBPROJECTS} sub-projects of each language are listed, {sum(total.values())} "
            f"in all ({counts}); call scan_project with detail \"full\" to get them all")
    return {**subprojects, "roots": {family: list(found or ())[:SUMMARY_MAX_SUBPROJECTS]
                                     for family, found in roots.items()}, "total": total, "more": more}


def _languages(files) -> Dict[str, int]:
    """The number of files per language of the files entries, as the scan results' languages counts them"""
    counts: Dict[str, int] = {}
    for entry in files:
        if entry.get("language"):
            counts[entry["language"]] = counts.get(entry["language"], 0) + 1
    return dict(sorted(counts.items()))


def _unmeasured_as_null(entry: Dict) -> Dict:
    """A files entry with each function length of 0 (a length the scan did not measure) given as None"""
    lengths = entry.get("function_lines")
    if isinstance(lengths, dict):
        entry["function_lines"] = {name: lines or None for name, lines in lengths.items()}
    return entry


def unmeasured_lengths_warning(files) -> str:
    """The warning line UNMEASURED_FUNCTION_LENGTHS for the languages of files whose functions tree-sitter measures
    and whose grammar is not installed, in the order of the function length notes; "" for none. The one maker of the
    sentence for scan_project, suggest_refactoring and analyze_architecture (queue row AZL-20, ruling U3)"""
    from ..skip_notes import FUNCTION_LENGTH_LABELS, FUNCTION_LENGTH_SKIPS, UNMEASURED_FUNCTION_LENGTHS
    from ..tree_sitter_parser import NOT_INSTALLED, function_lengths_unavailable
    found, seen = set(), set()
    for entry in files:
        path = str(entry.get("path", "")) if isinstance(entry, dict) else ""
        label = FUNCTION_LENGTH_LABELS.get(entry.get("language")) if path else None
        suffix = Path(path).suffix.lower()
        if label in FUNCTION_LENGTH_SKIPS and label not in found and suffix not in seen:
            seen.add(suffix)
            if function_lengths_unavailable(path, "") == NOT_INSTALLED:
                found.add(label)
    labels = [label for label in FUNCTION_LENGTH_SKIPS if label in found]
    if not labels:
        return ""
    shown = labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " and " + labels[-1]
    return UNMEASURED_FUNCTION_LENGTHS.format(labels=shown)


def unmeasured_first(files, warnings) -> List[str]:
    """warnings (of the scan) as the MCP answers list them: the line of the languages of files whose function lengths are
    not measured (unmeasured_lengths_warning), when there is one, then the scan's lines in their order. That line stands
    first so that it survives the bound of the answer (the designer's suggestion of 2026-12-24, Told 8: left out,
    it "leaves a real check unannounced"); the one place that decides where it stands"""
    note = unmeasured_lengths_warning(files or [])
    return ([note] if note else []) + list(warnings or [])


def unmeasured_warnings(project_map: Dict, base: str = ".") -> Warned:
    """The warnings of scan_project that say function lengths were not measured, for the files under base, as
    suggest_refactoring gives them (AZL-20, U3): the per-file warnings of the scan results (each says that tree-sitter
    could not measure the file's functions: a failure, or functions it could not read) and unmeasured_lengths_warning
    of those files, which stands first (unmeasured_first), folded as scan_project folds them; with the place that gives
    every line past the bound of the answer (core_result_json.Warned)"""
    files = [entry for entry in project_map.get("files") or []
             if isinstance(entry, dict) and under(str(entry.get("path", "")), base)]
    per_file = {f"{entry.get('path')}: {entry.get('warning')}" for entry in files if entry.get("warning")}
    lines = unmeasured_first(files, [line for line in project_map.get("warnings") or [] if line in per_file])
    return Warned(fold_warnings(lines, files, base), SCAN_WAY)


# The cut-offs of analyze_architecture's deprecated quality (the designer's answer of 2026-11-28, item 1: a frozen copy
# of today's rule by count for one tag, replaced by suggestions_per_100_files): good under QUALITY_GOOD_BELOW
# refactoring suggestions, needs_improvement under QUALITY_NEEDS_IMPROVEMENT_BELOW, poor otherwise (docs/API.md states
# them)
QUALITY_GOOD_BELOW = 5
QUALITY_NEEDS_IMPROVEMENT_BELOW = 10


def checked_files(guard: Headrace, project_map: Dict) -> int:
    """The scanned files check <dir> checks (its files_checked): those the checks do not leave out whole (exempt from
    every check, matched by ignore_patterns, ...); a file exempt from some checks only is checked"""
    core = getattr(guard, "_checker", None)
    paths = [str(entry.get("path", "")) for entry in project_map.get("files") or [] if isinstance(entry, dict)]
    return sum(1 for rel in paths if core is None or core.left_out_mark(rel) is None)


def per_100_files(suggestions: int, files: int) -> Optional[float]:
    """Suggestions per 100 checked files, as the measurement of 2026-11-28 took it, rounded to two decimals; None with
    no checked file: the ratio is undefined, and 0.0 would read as a pass for a project nothing looked at (the lead's
    ruling of 2026-11-28)"""
    return round(100 * suggestions / files, 2) if files else None


def with_not_read_notes(guard: Headrace, answer: Dict) -> Dict:
    """answer (of a tool whose answer is a result built from the scan's map or from detection: suggest_refactoring,
    analyze_architecture, scan_project, generate_rules, visualize_dependencies, visualize_cycles, dependency_report,
    sync_export, sync_auto) with skipped_checks last, Headrace.not_read_notes of the call: the rules' settings not read
    (config_not_read) and the files of the project not used (result_notes), whenever there are any, with no suggestion
    too (the designer's answer 1c of 2026-12-07; the lead's Q5; brief w73, ruling 4); answer itself without a note.
    Then the records of the cuts among them (design K3), as every MCP answer gives them: skips, the first of them,
    skips_count and, when it holds fewer than there are, skips_omitted (core_result_json.bounded_skips); the notes
    as every MCP answer gives them (the designer's answer 21 (a) of 2026-12-22): the first of them, skipped_checks_count
    and, when it lists fewer than there are, skipped_checks_omitted, which names headrace rules check for the notes
    about the rules files and check --format json and --format sarif for the others (on disk)"""
    notes = guard.not_read_notes
    if notes:
        skipped: List[str] = []
        add_not_read_notes(skipped, notes)
        answer.update(bounded_skips({"skipped_checks": skipped}, rules=about_the_rules(guard)))
    cuts = list(getattr(getattr(guard, "_checker", None), "named_cuts", None) or ())
    if cuts:
        answer.update(bounded_skips({"skips": cuts}))
    return with_warnings_count(answer)


def with_warnings_count(answer: Dict) -> Dict:
    """answer with its warnings bounded, when it has some (scan_project in both forms, analyze_architecture,
    suggest_refactoring and dependency_report hand them with the place that gives every line past the bound,
    core_result_json.Warned; a plain list is one whose tool names no place): the first lines of the whole list,
    warnings_count right after, the number of every line of the list (after the folding), those left out included, and
    warnings_omitted when some are left out (core_result_json.bounded_warnings; the designer's Ruled 13 of 2026-12-22,
    agreed: the MCP answers bound their warnings as his answer 10 (c) bounds the records; line N of design K6); answer
    itself, in place"""
    given = answer.get("warnings")
    if not isinstance(given, (list, Warned)):
        return answer
    items = list(answer.items())
    answer.clear()
    for key, item in items:
        if key == "warnings":
            answer.update(bounded_warnings(given if isinstance(given, Warned) else Warned(given)))
        else:
            answer[key] = item
    return answer


class AnalyzeArchitectureTool(MCPTool):
    """Analyzes the architecture."""
    
    def get_tool_name(self) -> str:
        return "analyze_architecture"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Analyzes the project architecture and gives an overall assessment: counts of files, functions "
                            "(per language family, added up), and classes, the main issues (the first five, in the "
                            "order of suggest_refactoring), the warnings of the scan results (those of several files "
                            "of one kind folded into one entry with the count and the first five files), and "
                            "suggestions_per_100_files, the number of refactoring suggestions per 100 checked files "
                            "(null when no file was checked; size, dependencies, and size debt: long files, long functions, and dependency cycles). "
                            "The issues and the suggestions leave out the files exempt from checks (exemptions, "
                            "ignore_patterns), as check does; left_out counts them per kind. quality is deprecated "
                            "(today's rule by the number of suggestions, kept unchanged; removed in the next release; "
                            "replaced by suggestions_per_100_files)"),
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        project_map = guard.scan_project()
        # In the order of suggest_refactoring: the cycles first, graded, then the size suggestions (ruling R7)
        suggestions = sorted(guard.suggest_refactoring(), key=suggestion_order_key(guard.file_sizes))
        
        # Counts: functions are the (file, function) pairs within each language family, as graph.json has function
        # nodes, so a name declared in two files counts twice
        file_count = len(project_map.get("files", []))
        function_count = count_functions(project_map)
        class_count = len(project_map.get("classes", {}))
        
        # The refactoring suggestions cover size, dependencies and size debt
        issues = []
        if suggestions:
            issues = [s["suggestion"] for s in suggestions[:5]]
        
        # The warnings of the scan with the sentence of the unmeasured lengths, as scan_project gives them (U3)
        files = project_map.get("files")
        warnings = fold_warnings(unmeasured_first(files, project_map.get("warnings")), files)
        return with_not_read_notes(guard, {
            "file_count": file_count,
            "function_count": function_count,
            "class_count": class_count,
            "issues_count": len(suggestions),
            "issues": issues,
            "quality": self._assess_quality(len(suggestions)),
            "warnings": Warned(warnings, SCAN_WAY),
            "left_out": guard.left_out_of_checks(),
            # Appended (the designer's rule 4): the suggestions per 100 checked files, replacing quality
            "suggestions_per_100_files": per_100_files(len(suggestions), checked_files(guard, project_map)),
        })
    
    def _assess_quality(self, issues_count: int) -> str:
        """The deprecated quality: today's rule by the number of refactoring suggestions, frozen until the next release"""
        if issues_count < QUALITY_GOOD_BELOW:
            return "good"
        elif issues_count < QUALITY_NEEDS_IMPROVEMENT_BELOW:
            return "needs_improvement"
        else:
            return "poor"
