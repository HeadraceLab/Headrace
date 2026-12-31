"""
Visualization Tools - Mermaid diagrams

Mermaid diagrams of dependencies and circular dependencies, drawn from either of two data
sources: Headrace scan results or a graph.json.
"""

from pathlib import Path
from typing import Dict, Any
from ..core_result_json import REPORT_WAY, Warned
from ..guard import Headrace
from ..graph_json import (
    GraphJsonReader,
    GraphJsonVisualizer,
    safe_title,
)
from ..utils import count_noun
from ..visible import noun_for
from ..visualization import DIAGRAM_MAX_NODES, with_diagram_notes
from .argument_resolver import Arguments, input_schema, scanned_files, takes_arguments
from .argument_rows import BENCHMARK_MAX_ITERATIONS, DEFAULT_DEPENDENCY_TITLE, MAX_NODES_BOUND  # noqa: F401
from .base import MCPTool
from .scan_tools import fold_warnings, with_not_read_notes
from .sync_tools import graph_json_target

# The title CoreChecker.visualize_dependencies gives the diagram of dependency_report
DEFAULT_REPORT_TITLE = "Project dependencies"


_DIAGRAM_DESCRIPTION = (" A diagram that would hold more files than max_nodes (default {max_nodes}) is drawn per "
                        "directory (granularity and note say so); path narrows it to a part of the project")


def _diagram(guard: Headrace, title: str, path: str, max_nodes: int, tool_name: str) -> Dict:
    """The dependency diagram of the project (D12.3): mermaid, granularity and, per directory, the note; the note of a
    file path speaks of the file (rework RF3)"""
    mermaid, granularity, depth, drawn, left_out = guard.dependency_diagram(title, path, max_nodes)
    result = {"mermaid": mermaid, "granularity": granularity}
    if granularity != "directory":
        if left_out:
            result["note"] = (f"{drawn} files are more than max_nodes ({max_nodes}) and the directories of the part "
                              f"share no import, so the diagram shows the {count_noun(drawn - left_out, 'file')} under "
                              f"{path} with the most imports among them and leaves out {left_out} more; raise max_nodes "
                              "to see more")
        return result
    is_file = path != "." and path in scanned_files(guard)
    below = "" if path == "." else f" below the directory of {path}" if is_file else f" below {path}"
    if path == ".":
        advice = (f"for the file diagram of a part, call {tool_name} with path set to one of these directories, or "
                  "raise max_nodes")
    elif is_file:
        others = max_nodes - 1
        shown = (f"the directory of {path}" + (f" and the {others} other {_directories(others)} with the most files"
                                               if others else ""))
        advice = ((f"it shows {shown} and leaves out {left_out} more; " if left_out else "")
                  + f"raise max_nodes for the file diagram of {path} and the files it imports")
    elif left_out:
        advice = (f"it shows the {max_nodes} {_directories(max_nodes)} with the most files and leaves out {left_out} "
                  f"more, which a narrower path shows: call {tool_name} with path set to a directory under {path}, "
                  "or raise max_nodes")
    elif _has_subdirectory(guard, path):
        advice = (f"for the file diagram of a part, call {tool_name} with path set to one of these directories "
                  f"under {path}, or raise max_nodes")
    else:
        advice = f"no directory under {path} holds a file, so raise max_nodes for the file diagram"
    result["note"] = (f"{drawn} files are more than max_nodes ({max_nodes}), so the diagram has one node per "
                      f"directory (directories cut to depth {depth}{below}, edges labelled with the number of file "
                      f"imports); {advice}")
    return result


def _directories(count: int) -> str:
    """The noun directory for count of them"""
    return noun_for(count, "directory")


def _has_subdirectory(guard: Headrace, path: str) -> bool:
    """Whether a file of the project lies in a directory under path (a narrower path the note can name, RS2)"""
    prefix = path + "/"
    return any("/" in str(entry.get("path", ""))[len(prefix):] for entry in guard.project_map.get("files", [])
               if isinstance(entry, dict) and str(entry.get("path", "")).startswith(prefix))


class DependencyVisualizationTool(MCPTool):
    """Visualizes dependencies."""
    
    def get_tool_name(self) -> str:
        return "visualize_dependencies"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Generates a Mermaid diagram of the dependencies between project files."
                            + _DIAGRAM_DESCRIPTION.format(max_nodes=DIAGRAM_MAX_NODES)),
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        path, max_nodes = arguments["path"], arguments["max_nodes"]
        # The title goes into a Mermaid comment line; a line break would inject a new diagram statement
        title = safe_title(arguments["title"])
        diagram = _diagram(guard, title, path, max_nodes, self.get_tool_name())
        return with_not_read_notes(guard, {"title": title, "mermaid": diagram.pop("mermaid"),
                                           "total_files": len(guard.project_map.get("files", {})),
                                           "total_imports": sum(len(imp) for imp in
                                                                guard.project_map.get("imports", {}).values()),
                                           **diagram})


class CycleVisualizationTool(MCPTool):
    """Visualizes circular dependencies."""
    
    def get_tool_name(self) -> str:
        return "visualize_cycles"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Detects circular dependencies in the project and generates a Mermaid diagram; cycles "
                            "lists them (each a list of file paths, then the layer cycles as lists of layer names, as "
                            "in dependency_report) and total_cycles counts them"),
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        visualization = guard.visualize("cycles")
        cycles = guard.dependency_cycles()
        return with_not_read_notes(guard, {"mermaid": visualization, "cycles": cycles, "total_cycles": len(cycles)})


class DependencyReportTool(MCPTool):
    """Produces the dependency report."""
    
    def get_tool_name(self) -> str:
        return "dependency_report"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Generates a full dependency report, including Mermaid diagrams, circular dependencies, "
                            "statistics, and the warnings of the scan results (those of several files of one kind folded "
                            "into one entry with the count and the first five files)."
                            + _DIAGRAM_DESCRIPTION.format(max_nodes=DIAGRAM_MAX_NODES)
                            + " (the cycles and the statistics stay those of the whole project, and with path it gives "
                            "the warnings of files under path only). With detail \"summary\" it returns the statistics, "
                            "the cycles, the warnings and, with several project languages, languages and subprojects, "
                            "without the diagrams"),
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        path, max_nodes = arguments["path"], arguments["max_nodes"]
        summary = arguments["detail"] == "summary"
        # Only the diagrams returned are drawn: the tool draws its own dependency diagram (ruling R2)
        report = guard.get_dependency_report(diagrams=() if summary else ("cycle_visualization",))
        # With several project languages: the files per language and the sub-projects per family
        several = {key: report[key] for key in ("languages", "subprojects") if key in report}
        counts = {key: report[key] for key in ("total_files", "total_imports", "total_cycles")}
        # The scan's warnings and the one note of the cut edges: the report of the API holds every one
        warnings = Warned(fold_warnings(report["warnings"], guard.project_map.get("files"), path), REPORT_WAY)
        if summary:
            return with_not_read_notes(guard, {"detail": "summary", **several, "summary": counts,
                                               "cycles": report["cycles"], "warnings": warnings,
                                               "omitted": REPORT_SUMMARY_OMITTED})
        diagram = _diagram(guard, DEFAULT_REPORT_TITLE, path, max_nodes, self.get_tool_name())
        return with_not_read_notes(guard, {**several, "summary": counts, "visualization": diagram.pop("mermaid"),
                                           **diagram, "cycle_visualization": report["cycle_visualization"],
                                           "cycles": report["cycles"], "warnings": warnings})


# The omitted sentence of dependency_report's summary (rulings R1, RW14; as scan_project's summary says what it left out)
REPORT_SUMMARY_OMITTED = ("left out of the summary: visualization, granularity, note and cycle_visualization (the "
                          "diagrams); call dependency_report with detail \"full\" to get them: path (a directory or a "
                          "file of the project) and max_nodes narrow the dependency diagram, path narrows the "
                          "warnings in the summary as well, and the cycle diagram is that of the whole project")


class BenchmarkTool(MCPTool):
    """Runs the performance benchmark."""
    
    def get_tool_name(self) -> str:
        return "benchmark"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Runs the Headrace performance benchmark on this project: scan_project and "
                            "suggest_refactoring are timed after three warm-up runs, so their rows time a repeat scan "
                            "that reads the in-process cache (a first scan with no cache takes longer); "
                            "check_new_code checks a built-in two-line Python sample and check_new_code_js a built-in "
                            "three-line JavaScript sample. Each row gives the average, minimum, and maximum time in "
                            "milliseconds"),
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        # The server is single-threaded and every other request waits while the benchmark runs, so the
        # iteration count is capped (a count outside the row's bounds is refused, in a direct call too)
        iterations = arguments["iterations"]
        
        suite = guard.benchmark(iterations=iterations)
        
        return {
            "suite_name": suite.name,
            "results": [
                {
                    "name": r.name,
                    "iterations": r.iterations,
                    "avg_time_ms": r.avg_time * 1000,
                    "min_time_ms": r.min_time * 1000,
                    "max_time_ms": r.max_time * 1000,
                    "ops_per_second": r.ops_per_second,
                    "memory_peak_mb": r.memory_peak / 1024 / 1024 if r.memory_peak else 0,
                }
                for r in suite.results
            ],
            "summary": suite.summary(),
        }


_GRAPH_JSON_HINT = ("generate .headrace/external-graph.json with a graph tool first, or point graph_json_path at a "
                    "node-link graph.json")


def _load_graph_json(guard: Headrace, arguments: Arguments):
    """Load graph.json as the MCP arguments specify (the path confined to the project by its row). Returns
    (visualizer, failure).

    On failure, "graph.json does not exist" is told apart from "graph.json cannot be parsed"; path is
    relative to the project root.
    """
    (target, shown), noted = graph_json_target(guard, arguments)
    reader = GraphJsonReader(str(Path(guard.project_path).resolve()))
    if reader.load(None if target is None else str(target)):  # None: the default, read as the command line reads it
        reader.path_note = noted.get("path_note")
        return GraphJsonVisualizer(reader), None
    if reader.last_error_kind == "not_found":
        return None, {"error": f"graph.json does not exist: {shown}", "path": shown, "hint": _GRAPH_JSON_HINT, **noted}
    said = reader.refusal or f"graph.json cannot be parsed: {reader.last_error}"  # a refusal says its own sentence
    return None, {"error": said, "path": shown, **noted}


def _noted(visualizer: GraphJsonVisualizer, answer: Dict) -> Dict:
    """The answer, with format_note when the file is Headrace's in a format this Headrace does not read, and path_note when
    the default read is the old one or names it (graph_json.default_graph_json); with the notes the graph object of a
    file Headrace wrote carries (a cut of its edges: GraphJsonReader.notes) in notes and in its diagram"""
    for key in ("format_note", "path_note"):
        if getattr(visualizer.reader, key):
            answer[key] = getattr(visualizer.reader, key)
    if visualizer.reader.notes:
        answer["notes"] = list(visualizer.reader.notes)
        answer["mermaid"] = with_diagram_notes(answer["mermaid"], visualizer.reader.notes)
    return answer


class GraphJsonVisualizationTool(MCPTool):
    """Visualizes dependencies from a graph.json."""

    def get_tool_name(self) -> str:
        return "graph_json_visualize"

    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Generates a Mermaid dependency diagram from a node-link graph.json; the answer carries "
                            "format_note when the file is Headrace's in a format this Headrace does not read"),
            "inputSchema": input_schema(self.get_tool_name()),
        }

    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        visualizer, failure = _load_graph_json(guard, arguments)
        if failure:
            return failure
        mermaid = visualizer.generate_mermaid(title=arguments["title"], show_edge_types=arguments["show_edge_types"],
                                              max_nodes=arguments["max_nodes"])
        return _noted(visualizer, {"mermaid": mermaid, "statistics": visualizer.reader.get_statistics()})


class GraphJsonCycleTool(MCPTool):
    """Visualizes circular dependencies from a graph.json."""

    def get_tool_name(self) -> str:
        return "graph_json_cycles"

    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Detects circular dependencies in a node-link graph.json and generates a Mermaid diagram; by "
                            "default it follows imports and imports_from edges; the answer carries format_note when "
                            "the file is Headrace's in a format this Headrace does not read"),
            "inputSchema": input_schema(self.get_tool_name()),
        }

    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        visualizer, failure = _load_graph_json(guard, arguments)
        if failure:
            return failure
        relations = sorted({str(r) for r in arguments["relations"]})  # the row's default when none is given
        cycles = visualizer.detect_cycles(relations)
        return _noted(visualizer, {
            "mermaid": visualizer.generate_circular_mermaid(relations=relations),
            "total_cycles": len(cycles),
            "cycles": cycles,
            "relations": relations,
            "directed": visualizer.reader.directed,
        })


class GraphJsonEdgeTypeTool(MCPTool):
    """Shows the edge type distribution of a graph.json."""

    def get_tool_name(self) -> str:
        return "graph_json_edge_types"

    def get_tool_schema(self) -> Dict:
        return {
            "description": ("Counts the edges of each type in a node-link graph.json and generates a Mermaid diagram; "
                            "the answer carries format_note when the file is Headrace's in a format this Headrace does "
                            "not read"),
            "inputSchema": input_schema(self.get_tool_name()),
        }

    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        visualizer, failure = _load_graph_json(guard, arguments)
        if failure:
            return failure
        stats = visualizer.reader.get_statistics()
        return _noted(visualizer, {"mermaid": visualizer.generate_edge_type_mermaid(),
                                   "edge_type_distribution": stats.get("edge_types", {})})


def get_visualization_tools() -> list:
    """Return all visualization tools."""
    return [
        DependencyVisualizationTool(),
        CycleVisualizationTool(),
        DependencyReportTool(),
        BenchmarkTool(),
        GraphJsonVisualizationTool(),
        GraphJsonCycleTool(),
        GraphJsonEdgeTypeTool(),
    ]
