"""
Check Tools - the checking tools
"""

import re
from pathlib import Path
from types import SimpleNamespace
from typing import Dict, Any

from ..safe_io import path_is_file
from ..baseline import counted
from ..checkers.base import parse_error_recommendation
from ..checkers.dependency import target_choices
from ..checkers.layer_pair import tail_of_target
from ..config_not_read import add_not_read_notes
from ..core_findings import KIND, OWN_RECOMMENDATION, RECOMMENDATIONS
from ..core_result_json import answer, notes_context, value, violation
from ..core_scope import exempt_mark
from ..cpp_projects import INC_SUFFIX, is_cpp_path
from ..go_modules import go_package_dir, project_go_links, project_go_modules
from ..languages import CPP_HEADER_SUFFIXES, CPP_PART_SUFFIXES
from ..guard import Headrace
from ..guard_checks import left_out_said
from ..r_packages import is_r_path
from ..skip_notes import NOT_CHECKED_LEVEL
from .argument_resolver import Arguments, input_schema, relative_path, takes_arguments
from .base import MCPTool


def _violation_dict(v) -> Dict:
    """A finding as the MCP answers give it (core_result_json.violation)"""
    return violation(v)


def _listed(result) -> list:
    """The findings an MCP result lists: the new and worsened ones, not those the baseline knows (design ruling 6)"""
    return [v for v in result.violations if counted(v)]


def _check_new_code(guard, arguments: Arguments):
    """A verdict tool hands its path to the check as written (Q6 row a): a directory or a path outside the project is
    reported by guard.check_new_code itself as an error-level path violation (the cells of the rows)"""
    return guard.check_new_code(arguments["file_path"], arguments["code"])


def format_check_result(result, layout: str = "mcp.check_new_code", kinds=None, **own) -> Dict:
    """The answer of an MCP check tool (check_new_code, check_file, pre_flight_check) for a check result, by its layout
    (core_result_layouts): the new and worsened findings (design ruling 6), with the tool's own keys; kinds, the notes
    of the call by kind (core_result_json.notes_context), which the bound of its notes says where to find"""
    return answer(layout, result, own=own, context=kinds or {})


class CheckNewCodeTool(MCPTool):
    """Checks new code."""
    
    def get_tool_name(self) -> str:
        return "check_new_code"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Checks whether new code about to be written to a file follows the project's architecture rules "
                            "(naming, layer dependencies, new dependency cycles, size, duplicate code, tests)"),
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        result = _check_new_code(guard, arguments)
        return self._format_result(result, notes_context(guard))
    
    def _format_result(self, result, kinds=None) -> Dict:
        """Format a check result (kinds: the notes of the call by kind, core_result_json.notes_context)"""
        return format_check_result(result, kinds=kinds)


class CheckFileTool(MCPTool):
    """Checks an existing file."""
    
    def get_tool_name(self) -> str:
        return "check_file"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": "Checks whether an existing file in the project follows the architecture rules",
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        # A verdict tool (Q6 row a): the check answers an unusable path in its result; a backslash is a separator in
        # every tool argument (row c), so the API's reading of a file named with one (ruling V5b) is not the tool's
        result = guard.check_file(arguments.separated("file_path"))
        # The known findings too, when asked and the project has a baseline (decisions "Batch 3, A10" point 4)
        known = arguments.get("known") is True and value("baseline", result) is not None
        return format_check_result(result, "mcp.check_file", kinds=notes_context(guard), **({"known_violations": [
            _violation_dict(v) for v in result.violations if not counted(v)]} if known else {}))


class PreFlightCheckTool(MCPTool):
    """Pre-write gate."""
    
    def get_tool_name(self) -> str:
        return "pre_flight_check"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Gate check before code is written or committed: assesses the overall risk and gives whether the "
                            "code passes (go_ahead), the risk level, and recommendations"),
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        result = _check_new_code(guard, arguments)
        return self._build_gate_decision(result, notes_context(guard))
    
    def _build_gate_decision(self, result, kinds=None) -> Dict:
        """Build the gate decision (contract C4: go_ahead and risk_level come from the check result itself)."""
        level, listed = value("risk_level@derived", result), _listed(result)
        # One recommendation per kind of parse failure (a syntax error is handled differently from code too
        # complex or nesting too deep), deduplicated with order preserved: the kinds whose row recommends per finding
        # (core_findings: parse_error)
        recommendations = list(dict.fromkeys(
            parse_error_recommendation(v) for v in listed if v.type in OWN_RECOMMENDATION))
        if not result.go_ahead:
            recommendations.append("fix all error-level and warning-level violations before committing")
        # Then each violation's own suggestion, once, and the line a kind's row recommends only for a finding of it
        # (the test line for a missing test, end-to-end campaign 1, P-010); code that passes at low risk gets none
        if level != "low" or not result.go_ahead:
            recommendations += [s for s in dict.fromkeys(v.suggestion for v in listed
                                                         if v.type not in OWN_RECOMMENDATION and v.suggestion)
                                if s not in recommendations]
            recommendations += [text for kind, text in RECOMMENDATIONS.items() if any(v.type == kind for v in listed)]
        
        return format_check_result(result, "mcp.pre_flight_check", kinds=kinds, recommendations=recommendations)
    
    def _get_risk_level(self, score: int) -> str:
        """Return the risk level (kept for the older interface; gates should use the check result's risk_level)."""
        if score >= 60:
            return "high"
        elif score >= 30:
            return "medium"
        return "low"


class CheckNamingTool(MCPTool):
    """Checks naming."""
    
    def get_tool_name(self) -> str:
        return "check_naming"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": "Checks whether the names in the code follow the naming conventions",
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        # The path is a language name, never confined (Q6 ruling 2); when no naming check ran the answer carries the
        # not-checked mark of the other checking tools (S0 B-7, ruling 5): the summary and risk_level "not_checked"
        code, file_path = arguments["code"], arguments["file_path"]
        found = SimpleNamespace(violations=guard.check_naming(code, file_path),
                                skipped_checks=guard.naming_skips(code, file_path))
        core = getattr(guard, "_checker", None)
        found.skips = _named_cuts(core)
        mark = core.naming_target(code, file_path)[2] if hasattr(core, "naming_target") else None
        if mark is not None:
            found.summary, found.risk_level = mark[1], NOT_CHECKED_LEVEL
        return answer("mcp.check_naming", found, context=notes_context(guard))


def _is_project_file(guard: Headrace, target: str) -> bool:
    """Whether the target names a file of the project by its path (such a target is no package)"""
    if not ("/" in target or "\\" in target) or target.startswith("."):
        return False
    rel, error = relative_path(guard, target)
    return error is None and bool(rel) and path_is_file(Path(guard.project_path) / rel)


def _named_cuts(core) -> list:
    """The records of the cuts an answer of the call in hand names, as its notes name them (CoreChecker.named_cuts)"""
    return list(getattr(core, "named_cuts", None) or ())


def _dependency_mark(core, source: str, guard=None):
    """The one place check_dependency's not-checked mark of its source is decided: a source the checks leave out
    carries the mark the other checking tools give it (ruling W30, item 2), and when a FILE switched off the directory
    that leaves it out, the answer names that file and that directory, as the answer of one file does
    (core_skips._said_left_out, asked where the answer is made; design K5, line L1, the lead's ruling (a) of
    2026-12-20); a source exempt from the dependency check alone (a partial exemption, AZL-66) carries a mark naming
    that check and the exemption's reason; None otherwise"""
    mark = left_out_said(guard, source)
    if mark is None and hasattr(core, "left_out_mark"):  # a predicate: it hands no reason
        mark = core.left_out_mark(source)
    if mark is None and hasattr(core, "partly_exempt"):
        reason = core.partly_exempt(source).get(KIND.dependency)
        if reason is not None:
            mark = exempt_mark(source, reason, KIND.dependency)
    return mark


# The start of check_dependency's recommendation for a dependency an allowance of the source's layer allows
ALLOWED_ANSWER = "allowed_dependencies allow this dependency the layer rules forbid: "


def _no_layer_answer(source_layer, target_layer) -> str:
    """The recommendation of a dependency the layer rules do not forbid: which side is in no layer, so that no layer
    dependency rule applies (claim op-35), or that it follows the layer rules when both sides are in a layer"""
    sides = [side for side, layer in (("source", source_layer), ("target", target_layer)) if layer == "unknown"]
    if not sides:
        return "the dependency follows the layer rules"
    which = (f"the {sides[0]} is in no layer" if len(sides) == 1
             else "neither the source nor the target is in a layer")
    return f"no layer dependency rule applies: {which}"


# The R forms of a check_dependency target: pkg::name or pkg:::name, and a bare package name
_R_QUALIFIED = re.compile(r"([A-Za-z][A-Za-z0-9.]*)(:::?)(.+)")
_R_PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9.]*")


def _r_reference(target: str):
    """The import string the scan records for a target written from an R source: source:/package: as given,
    pkg::name as package:pkg::name and pkg:::name as package:pkg:::name, a path with an R suffix as source:<path>, a bare package name as
    package:<name>; None for any other target"""
    text = target.strip().replace("\\", "/")
    if text.startswith(("source:", "package:")):
        return text
    if is_r_path(text):
        return "source:" + text
    qualified = _R_QUALIFIED.fullmatch(text)
    if qualified is not None:
        return f"package:{qualified[1]}{qualified[2]}{qualified[3]}"
    return f"package:{text}" if _R_PACKAGE.fullmatch(text) else None


# The suffixes of a bare target (no /) that a C++ source names as an include: headers, parts, and .inc files
_BARE_INCLUDE_SUFFIXES = CPP_HEADER_SUFFIXES + CPP_PART_SUFFIXES + (INC_SUFFIX,)


def _is_cpp_include(target: str) -> bool:
    """Whether a target from a C++ source is an include: as the scan records it (local:x, system:x), as written ("x",
    <x>), or bare with a / or a header, part (.ipp, .inl, .tpp, .tcc) or .inc suffix and no backslash (boost/asio.hpp,
    sqlite3.h, detail.ipp, spin.inc: follow-up item 27), which resolves as a quoted include does"""
    text = target.strip()
    return text.startswith(("local:", "system:")) or (len(text) > 2 and (
        (text[0] == '"' and text[-1] == '"') or (text[0] == "<" and text[-1] == ">"))) or (
        bool(text) and "\\" not in text and ("/" in text or text.lower().endswith(_BARE_INCLUDE_SUFFIXES)))


class CheckDependencyTool(MCPTool):
    """Checks a dependency."""
    
    def get_tool_name(self) -> str:
        return "check_dependency"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Determines whether the layer rules forbid the dependency of a source file on a target: "
                            "a project file in a forbidden layer, or an external package that forbidden_packages "
                            "names (at the top level or for the source's layer)"),
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        source, target = arguments["source"], arguments["target"]
        # The layer dependency checker of the source's own language (a Go file of a TypeScript project included)
        checker = guard.checker_for(source)
        
        source_layer, tail = checker.layer_of(source), ""
        # Go modules only for a Go source (the other languages need none here)
        if source.endswith(".go") and self._go_package_dir(guard, source, target) is not None:
            # A Go import path under one of the project's modules: decide by the package directory it names
            target_layer = checker.layer_of_import(source, target, guard.project_map)
        elif (source.endswith(".php") and "\\" in target and "/" not in target
              and not target.lower().endswith(".php")):
            # A PHP name (App\\Http\\Controller, function:App\\helper; not a path to a .php file): decide by import
            # resolution, as written
            target_layer = checker.layer_of_import(source, target, guard.project_map)
        elif is_cpp_path(source) and _is_cpp_include(target):
            # A C++ include as the scan records it (local:x, system:x), as written ("x", <x>), or bare (x/y.h, y.h):
            # decide by the include resolution of the C++ project index
            target_layer = checker.layer_of_import(source, target, guard.project_map)
        elif is_r_path(source) and _r_reference(target) is not None:
            # An R reference as a user writes it (DBI, httr::GET, ui.R) or as the scan records it (package:x,
            # source:x): decide by the R package index, a path inside the project by its layer when no source()
            # lookup reaches it (decisions Addendum 12 B1)
            reference = _r_reference(target)
            layers = checker.layers_of_import(source, reference, guard.project_map)
            forbidden = [layer for layer in layers if layer in checker.forbidden_layers(source_layer, source)]
            target_layer = (forbidden or layers)[0]
            if target_layer == "unknown" and _is_project_file(guard, target):
                target = arguments.confined("target", target)
                target_layer = checker.layer_of(target)
            else:
                target = reference
        elif checker.names_by_declaration(source, target, guard.project_map):
            # The name of a JS/TS workspace package, with or without a subpath (@acme/ui, shared/x), or an import an
            # alias reads (@/lib/db, #db): decide by import resolution, as written
            target_layer = checker.layer_of_import(source, target, guard.project_map)
        elif ("/" in target or "\\" in target) and not target.startswith("."):
            # A path inside the project: normalize it, then classify it directly by the layer globs
            target = arguments.confined("target", target)
            target_layer = checker.layer_of(target)
        else:
            # A module name or relative import: decide by import resolution (relative imports use / as the separator)
            target = target.replace("\\", "/")
            layers = checker.layers_of_import(source, target, guard.project_map)
            forbidden = [layer for layer in layers if layer in checker.forbidden_layers(source_layer, source)]
            target_layer = (forbidden or [layer for layer in layers if layer != "unknown"] or layers)[0]
            if target_layer != layers[0]:
                tail = tail_of_target(checker, source, target_choices(target), target_layer, guard.project_map)
        # The verdict: the layer rules, then forbidden_packages for an external package
        return self._verdict(guard, checker, source, source_layer, target, target_layer, tail)

    @staticmethod
    def _go_package_dir(guard: Headrace, source: str, target: str):
        """The package directory a Go import path names for this importer: the modules it sees through go.work and
        the local replace directives (go_links), as the checks resolve it"""
        modules = project_go_modules(guard.project_map, guard.project_path)
        return go_package_dir(target, modules, importer=source,
                              links=project_go_links(guard.project_map, guard.project_path, modules))

    def _verdict(self, guard: Headrace, checker, source: str, source_layer, target: str, target_layer,
                 tail: str = "") -> Dict:
        """execute_tool's result: whether the layer rules or forbidden_packages forbid the dependency, with the
        recommendation; tail: what it adds where the layer is that of a place above the source (layer_pair.tail_of_target)"""
        forbidden = checker.forbidden_layers(source_layer)
        is_forbidden = target_layer in forbidden
        recommendation = (f"the layer rules forbid this dependency; decouple through an interface{tail}" if is_forbidden
                          else _no_layer_answer(source_layer, target_layer))
        allowance = checker.allowance(source, target_layer) if is_forbidden else None
        if allowance is not None:  # allowed_dependencies, looked up before the forbidden pair (answer 39)
            from ..config_layers import allowance_words
            is_forbidden, recommendation = False, ALLOWED_ANSWER + allowance_words(source_layer, allowance)
        if not is_forbidden and not _is_project_file(guard, target):
            # An external package: forbidden_packages decide, with the message of the check itself
            violation = checker.forbidden_package(source, target, guard.project_map)
            if violation is not None:
                is_forbidden, recommendation = True, violation.message
        
        mark = _dependency_mark(getattr(guard, "_checker", None), source, guard)
        found = SimpleNamespace()
        if mark is not None:
            # A not-checked answer states no verdict (AZL-60): not forbidden, and the recommendation says what the
            # mark says (no layer rule was looked at for it); the same for every left-out kind
            is_forbidden, recommendation = False, mark[1]
            found = SimpleNamespace(summary=mark[1], skipped_checks=[mark[0]], risk_level=NOT_CHECKED_LEVEL)
        # The notes of the rules' settings not read, which can change this verdict (a layer skipped), as every answer
        # they can change ends with them (config_not_read; the lead's ruling of 2026-12-08)
        notes = list(getattr(found, "skipped_checks", []))
        add_not_read_notes(notes, getattr(guard, "not_read_notes", ()))
        # what an entry of import_roots or installed_names made of the dependency asked about (row C07-5)
        from ..checkers.stated_imports import records_of_target
        stated = [] if "/" in target else records_of_target(checker, source, target, guard.project_map)
        notes += [record.line() for record in stated]
        if notes:
            found.skipped_checks, found.skips = notes, [*_named_cuts(getattr(guard, "_checker", None)), *stated]
        # Contract C1: output project-relative POSIX paths (module names are returned as is)
        return answer("mcp.check_dependency", found, context=notes_context(guard), own={
            "source": source, "target": target, "source_layer": source_layer, "target_layer": target_layer,
            "is_forbidden": is_forbidden, "recommendation": recommendation})
