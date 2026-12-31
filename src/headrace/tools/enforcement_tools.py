"""
MCP tools for the enforcement layer: pre-write check, safe write, and viewing the enforcement
layer's status and configuration.
"""

from types import SimpleNamespace
from typing import Dict, Any
from ..guard import Headrace
from ..core_result_json import PROJECT, RULES, answer, bounded_skips, counted_items, merged, notes_context
from ..enforcement import get_enforcement
from .argument_resolver import Arguments, input_schema, takes_arguments
from .base import MCPTool


class EnforcementCheckTool(MCPTool):
    """Pre-write check (checks only; does not write the file)."""
    
    def get_tool_name(self) -> str:
        return "enforcement_check"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Before a file is written, checks the content about to be written against the enforcement layer "
                            "rules: returns whether it passes, the risk score, the violations, and the action taken "
                            "(blocked, warned, passed, or not_checked for a file no check runs for). Checks only and "
                            "does not write files; use safe_write to write"),
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        # Strings by the validation; the path confined to the project by its row (a directory is the check's to answer)
        file_path, content = arguments["file_path"], arguments["content"]
        enforcement = get_enforcement(str(guard.project_path), guard=guard)
        result = enforcement.check_before_write(file_path, content)
        # The checks that did not run, as check_file lists them (decision D8), and the verdict check_file gives for the
        # same content and path (ruling V2 of 2026-11-13), by the layout of the answer (core_result_layouts)
        return answer("mcp.enforcement_check", result, context=notes_context(guard), own={
            "passed": result.passed, "message": result.message, "action_taken": result.action_taken})


class SafeWriteTool(MCPTool):
    """Safe write."""
    
    def get_tool_name(self) -> str:
        return "safe_write"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Writes the file after the check passes (when the enforcement layer is disabled, it warns and "
                            "writes anyway, and pre_check in the result states why it would have blocked). Writes "
                            "regular code files inside the project directory (judged by extension); hidden paths "
                            "(files or directories starting with .), executables, and the configuration of Git and of "
                            "this tool are not written; other extensions can be allowed by hand in "
                            ".headrace/enforcement.json. Where Git is there and cannot say which files it runs or "
                            "reads, every write is rejected, and the message names the failure and what to do. The "
                            "guarded caller cannot skip the check"),
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        # Strings by the validation; the path is the enforcement layer's to answer
        file_path, content = arguments["file_path"], arguments["content"]
        # The MCP caller is the party being guarded, so force is not accepted; use the server's Headrace
        # instance (same configuration and language)
        enforcement = get_enforcement(str(guard.project_path), guard=guard)
        result = enforcement.safe_write(file_path, content, force=False)
        if isinstance(result, dict):
            # The counted findings, as every MCP check tool lists them (CONFIG.md section 15); the API lists every
            # finding with its mark (the designer's answer 4 A)
            for part in (result, result.get("check")):
                if isinstance(part, dict) and isinstance(part.get("violations"), list):
                    part["violations"] = counted_items(part["violations"])
            # the records of cuts bounded, with their count (answer 10 (c)); the bound names a command that gives the
            # rest only for a written file, whose content is on disk (k3road-15)
            written = result.get("action") == "written"
            if isinstance(result.get("check"), dict):
                kinds = notes_context(guard)
                result["check"] = bounded_skips(result["check"], on_disk=written, rules=kinds[RULES],
                                                project=kinds[PROJECT])
            # The checks that did not run and the records of the cuts among them are the API's answer's own, bounded and
            # counted (an empty list for a write that was not checked)
            result = merged(result, answer("mcp.safe_write", SimpleNamespace(
                skipped_checks=result.get("skipped_checks") or [], skips=result.get("skips") or [],
                action=result.get("action")),
                context=notes_context(guard)))
        return result


class EnforcementStatusTool(MCPTool):
    """Enforcement layer status."""
    
    def get_tool_name(self) -> str:
        return "enforcement_status"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Shows the enforcement layer status: the active rules (name, check timing, threshold, whether "
                            "they block) and the configuration file in use, and rules_problems, the errors and warnings "
                            "headrace rules check reports, when there are any"),
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        enforcement = get_enforcement(str(guard.project_path), guard=guard)
        from ..config_lint import rules_problems_key  # beside config_path, only with a problem (answer 11)
        status = {**enforcement.get_status(), **rules_problems_key(guard)}
        from ..config_family import guard_families_with_rules  # only when some family has rules of its own (R3-03)
        from ..config_deviations import deviations_key  # only when some key is away from its default (Q9)
        families = guard_families_with_rules(guard)
        status = {**status, "families": families, **family_notes(guard, families)} if families else status
        from ..config_infer_families import size_limits_read  # each family's size limits, where they differ (design A)
        limits = size_limits_read(guard)
        status = {**status, "size_limits": limits} if limits else status
        marks = guard.language_marks  # scan.detect_by_files true (answer 31), beside families
        from ..core_second_opinion import status_key  # only where the rules name a second opinion (D3.6)
        return {**status, **({"language_marks": dict(marks)} if marks is not None else {}), **deviations_key(guard),
                **status_key(guard)}


# The mark of a family with rules of its own whose files the project does not read (the designer's Part B 6, D4 point 8)
NOT_READ = "not read in this project"


def family_notes(guard: Headrace, families: Dict[str, str]) -> Dict[str, Dict[str, str]]:
    """{"family_notes": {family: NOT_READ}} for the families (with rules of their own) outside the families the project
    reads, in their order; {} when the project reads them all (an additive key: families keeps its shape). The
    families read are those of the walk the server's instructions use (config_infer_families.walked_families: no
    parse, no write), the same set as config_family.project_families, which the baseline and the size snapshot
    record"""
    from ..config_infer_families import walked_families
    read = set(walked_families(guard))
    notes = {family: NOT_READ for family in families if family not in read}
    return {"family_notes": notes} if notes else {}


class EnforcementConfigTool(MCPTool):
    """Enforcement layer configuration (read-only)."""
    
    def get_tool_name(self) -> str:
        return "enforcement_config"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Shows the enforcement layer configuration (read-only; rules can only be changed by hand in "
                            ".headrace/enforcement.json)"),
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        # The one action is get (the schema's one choice: rules are changed only by hand)
        action = arguments["action"]  # noqa: F841
        return get_enforcement(str(guard.project_path), guard=guard).get_status()


def get_enforcement_tools() -> list:
    """All enforcement layer tools."""
    return [
        EnforcementCheckTool(),
        SafeWriteTool(),
        EnforcementStatusTool(),
        EnforcementConfigTool(),
    ]
