"""
Refactor Tools - refactoring suggestions and rule generation
"""

from typing import Dict, Any
from .argument_resolver import Arguments, input_schema, takes_arguments
from .argument_rows import SUGGESTIONS_DEFAULT_LIMIT
from .base import MCPTool
from .scan_tools import under, unmeasured_warnings, with_not_read_notes
from ..core_report import suggestion_order_key
from ..guard import Headrace


class SuggestRefactoringTool(MCPTool):
    """Suggests refactorings."""
    
    def get_tool_name(self) -> str:
        return "suggest_refactoring"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Finds places worth refactoring (oversized files and functions, circular dependencies between "
                            "files and between layers) and gives suggestions: circular dependencies first, worst "
                            "first (by group_size, the files or layers of the group that depend on each other, then by "
                            "length, the files or layers of the cycle shown, both largest first), then the "
                            "files and functions by how far over their line limit they are (largest first, ties by "
                            "path). At most limit suggestions are shown (default "
                            f"{SUGGESTIONS_DEFAULT_LIMIT}, 0 for all), narrowed to the files under path; total counts "
                            "them all and by_type counts them per type. The files exempt from checks (exemptions, "
                            "ignore_patterns) get no size suggestions, as check leaves them out; left_out counts those "
                            "under path per kind"),
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        base = arguments["path"]
        suggestions = [item for item in guard.suggest_refactoring() if _concerns(item, base)]
        suggestions.sort(key=_order_key(guard.file_sizes))
        limit = arguments["limit"]
        shown = suggestions[:limit] if limit else suggestions
        by_type: Dict[str, int] = {}
        for item in suggestions:
            by_type[str(item.get("type"))] = by_type.get(str(item.get("type")), 0) + 1
        # The sentences of scan_project when function lengths were not measured under base (AZL-20, U3)
        return with_not_read_notes(guard, {
            "total": len(suggestions), "shown": len(shown), "by_type": dict(sorted(by_type.items())),
            "suggestions": shown, "left_out": guard.left_out_of_checks(base),
            "warnings": unmeasured_warnings(guard.scan_project(), base)})


def _concerns(item: Dict, base: str) -> bool:
    """Whether a suggestion concerns the files under base: its file, or one of the files of a file cycle; a layer
    cycle always"""
    if item.get("type") == "circular_dependency":
        return item.get("kind") != "file" or any(under(str(path), base) for path in item.get("cycle") or [])
    return under(str(item.get("file", "")), base)


# The sort key of the suggestions (moved to core_report, so that analyze_architecture's issues share it)
_order_key = suggestion_order_key


class GenerateRulesTool(MCPTool):
    """Generates rules."""
    
    def get_tool_name(self) -> str:
        return "generate_rules"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Infers architecture rules (layers, naming, size limits) from the project's existing structure, "
                            "as a starting point for a rules file; with a template, the template's rules (such as the "
                            "layers and the r section of r_package, r_targets or r_pipeline) are written over the "
                            "inferred ones and the inferred naming is kept; django, fastapi, laravel, "
                            "clean_architecture and go_layout write the layers of a framework's project layout; with "
                            "proposals (the default), an overrides entry for test files with size findings and "
                            "exemptions for vendored files with findings, each said in proposals and "
                            "notes"),
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        try:
            # its proposals are built from the scan's map: the notes, as the other results give them (w73 ruling 4);
            # Headrace.generate_rules' answer, each name of the repository in its notes quoted (the designer's answer
            # to question 17 of 2026-12-22, step one: visible.repository_name)
            from ..guard_analysis import generated_rules
            from ..visible import repository_name
            return with_not_read_notes(guard, generated_rules(guard, arguments["template"], arguments["layers_from"],
                                                              proposals=arguments["proposals"], shown=repository_name))
        except ValueError as e:  # the engine's own refusal (an unknown template or layers_from is refused before it)
            return {"error": str(e)}
