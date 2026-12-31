"""
DepGraph - dependency graph visualization

Builds the project's dependency graph and renders it as Mermaid or JSON.

The graph is built on top of the scan result (project_map): nodes are project files, imports are resolved
with ImportResolver and only edges that point at project files are kept; cycles are detected with
graph_json.find_cycles (iterative, deterministic result).
"""

import posixpath
from pathlib import Path
from typing import Dict, List, Set, Optional
from collections import defaultdict
from dataclasses import dataclass

from .cpp_projects import cycles_without_exclusive_pairs, exclusive_include_pairs
from .rust_cycles import ancestor_edges, edges_of_test_code
from .scanner import ProjectScanner
from .sync import ImportResolver, ResolutionContext, rust_import_scopes
from .resolution import edge_cut_notes, edge_cut_value
from .utils import detect_language  # noqa: F401  (stays importable from here)
from .detected_languages import detect_languages
from .visualization import mermaid_id, mermaid_label, with_diagram_notes


@dataclass
class DepNode:
    """Dependency node"""
    name: str
    type: str  # module, class, function
    file: str
    line: int = 0


@dataclass
class DepEdge:
    """Dependency edge"""
    source: str
    target: str
    edge_type: str  # imports, calls, inherits
    weight: int = 1


class DepGraph:
    """Dependency graph"""
    
    def __init__(self):
        self.nodes: Dict[str, DepNode] = {}
        self.edges: List[DepEdge] = []
        self._adjacency: Dict[str, Set[str]] = defaultdict(set)
        # The edges that form no cycle with their reverse (C++ files including each other only under exclusive #if
        # conditions, cpp_projects.exclusive_include_pairs): drawn, and a cycle holding both edges of a pair is not
        # reported
        self.exclusive_pairs: Set[tuple] = set()
        # The edges of Rust files to the file of one of their own ancestor modules (rust_cycles.ancestor_edges): drawn,
        # and left out before the cycles are searched
        self.ancestor_edges: Set[tuple] = set()
        # The edges of Rust files that only test code makes (rust_cycles.edges_of_test_code): drawn, and left out
        # before the cycles are searched
        self.test_code_edges: Set[tuple] = set()
        # The one note of the cuts that leave the edges short (resolution.edge_cut_notes), said in the diagram and in the
        # JSON's graph object
        self.edge_notes: List[str] = []
        # and the whole of the cut, in the JSON's graph object (resolution.edge_cut_value; None when every edge is whole)
        self.edges_cut: Optional[Dict] = None
    
    def add_node(self, name: str, node_type: str, file: str, line: int = 0):
        """Add a node"""
        self.nodes[name] = DepNode(
            name=name,
            type=node_type,
            file=file,
            line=line,
        )
    
    def add_edge(self, source: str, target: str, edge_type: str = "imports", weight: int = 1):
        """Add an edge"""
        self.edges.append(DepEdge(
            source=source,
            target=target,
            edge_type=edge_type,
            weight=weight,
        ))
        self._adjacency[source].add(target)
    
    def get_fan_in(self, node: str) -> int:
        """Return the fan-in"""
        return sum(1 for e in self.edges if e.target == node)
    
    def get_fan_out(self, node: str) -> int:
        """Return the fan-out"""
        return len(self._adjacency.get(node, set()))
    
    def detect_cycles(self) -> List[List[str]]:
        """Detect cycles on the full graph: one cycle per strongly connected component (a node list that does not
        repeat the first node), sorted by first node; a cycle holding an exclusive pair is not reported, another cycle
        of its component is when there is one (cpp_projects.cycles_without_exclusive_pairs); the ancestor edges and
        the test code edges count for no cycle"""
        return cycles_without_exclusive_pairs(((edge.source, edge.target) for edge in self.edges
                                               if (edge.source, edge.target) not in self.ancestor_edges
                                               and (edge.source, edge.target) not in self.test_code_edges),
                                              self.exclusive_pairs)

    def _mermaid_ids(self) -> Dict[str, str]:
        """Node name -> Mermaid id; names that sanitize to the same id (a_b.py and a/b.py) get a numeric suffix"""
        ids: Dict[str, str] = {}
        used: Set[str] = set()
        names = list(self.nodes) + [n for e in self.edges for n in (e.source, e.target)]
        for name in names:
            if name in ids:
                continue
            base = mermaid_id(name)
            candidate, n = base, 2
            while candidate in used:
                candidate, n = f"{base}_{n}", n + 1
            ids[name] = candidate
            used.add(candidate)
        return ids
    
    def to_mermaid(self, title: str = "Dependency graph") -> str:
        """Render a Mermaid diagram"""
        lines = ["```mermaid", "graph TD"]
        lines.append(f"    %% {title}")
        lines.append("")
        
        ids = self._mermaid_ids()

        # Nodes
        lines.append("    %% Nodes")
        # Labels are always quoted and inner double quotes become #quot;, so parentheses, brackets, pipes and quotes in file names cannot break the syntax
        for name, node in self.nodes.items():
            safe_id = ids[name]
            quoted = mermaid_label(name)[1:-1]  # "..."
            if node.type == "module":
                lines.append(f"    {safe_id}[{quoted}]")
            elif node.type == "class":
                lines.append(f"    {safe_id}{{{quoted}}}")
            elif node.type == "function":
                lines.append(f"    {safe_id}({quoted})")
        
        lines.append("")
        
        # Edges
        lines.append("    %% Dependencies")
        for edge in self.edges:
            safe_source = ids[edge.source]
            safe_target = ids[edge.target]
            
            if edge.edge_type == "imports":
                lines.append(f"    {safe_source} --> {safe_target}")
            elif edge.edge_type == "calls":
                lines.append(f"    {safe_source} -.-> {safe_target}")
            elif edge.edge_type == "inherits":
                lines.append(f"    {safe_source} ==> {safe_target}")
        
        lines.append("```")
        
        return "\n".join(lines)
    
    def to_json(self) -> Dict:
        """Render JSON: nodes, edges, cycles and stats, and, since the graph.json readers read it too, the graph object
        naming Headrace and on each edge that counts for no cycle its cycle mark (ruling F22, sync_graph.marks_of)"""
        from ._version import __version__
        from .sync_graph import GENERATOR, MARK_KEY, marks_of
        cycles = self.detect_cycles()
        marks = marks_of(self.exclusive_pairs, self.test_code_edges, self.ancestor_edges)
        return {
            "nodes": [
                {
                    "id": name,
                    "type": node.type,
                    "file": node.file,
                    "line": node.line,
                }
                for name, node in self.nodes.items()
            ],
            "edges": [
                {
                    "source": edge.source,
                    "target": edge.target,
                    "type": edge.edge_type,
                    "weight": edge.weight,
                    **({MARK_KEY: dict(marks[(edge.source, edge.target)])}
                       if (edge.source, edge.target) in marks else {}),
                }
                for edge in self.edges
            ],
            "cycles": cycles,
            "stats": {
                "total_nodes": len(self.nodes),
                "total_edges": len(self.edges),
                "cycles": len(cycles),
            },
            "graph": {"generator": GENERATOR, "version": __version__,
                      **({"notes": list(self.edge_notes)} if self.edge_notes else {}),
                      **({"edges_cut": self.edges_cut} if self.edges_cut else {})},
        }


def build_dep_graph(project_path: str, language: Optional[str] = None,
                    project_map: Optional[Dict] = None, *, gitignore) -> DepGraph:
    """Build the file-level dependency graph
    
    Args:
        project_path: Project path
        language: Language, or a comma-separated list of the project's languages (primary first); the set is
            detected from the project when omitted (detected_languages.detect_languages)
        project_map: An existing scan result; project_path is scanned when omitted
        gitignore: The project's .gitignore index (headrace.gitignore.GitignoreIndex) or None, which the scan and the
            detection read when there is no project_map
        
    Returns:
        Dependency graph: nodes are project files, edges are imports that resolve to project files (weight = number of imports)
    """
    if project_map is None:
        root = Path(project_path)
        # The project's languages: the language given (one name or a comma-separated list), else the detected set
        names = (tuple(name.strip() for name in language.split(",") if name.strip()) if language
                 else detect_languages(root, gitignore=gitignore).languages)
        project_map = ProjectScanner(root, languages=names, gitignore=gitignore).scan()

    def norm(path) -> str:
        return posixpath.normpath(str(path).replace("\\", "/"))

    graph = DepGraph()
    files = sorted({norm(f["path"]) for f in project_map.get("files", []) if f.get("path")})
    for path in files:
        graph.add_node(path, "module", path)

    resolver = ImportResolver(files, context=ResolutionContext.from_project_map(project_map, project_path))
    imports = {norm(k): v for k, v in project_map.get("imports", {}).items()}
    scopes = rust_import_scopes(project_map)
    for importer in sorted(imports):
        counts: Dict[str, int] = {}
        held = scopes.get(importer)
        for number, imp in enumerate(imports[importer]):
            # A Go import reaches every non-test .go file of its package directory, and a Java or Kotlin import every
            # file that declares what it names: one edge to each
            for target in resolver.resolve_targets(importer, imp, None if held is None else held.get(number, "")):
                if target != importer:
                    counts[target] = counts.get(target, 0) + 1
        # A C# file also reaches the files its enclosing namespaces and its project's global usings give
        for target in resolver.implicit_targets(importer):
            if target != importer:
                counts[target] = counts.get(target, 0) + 1
        for target in sorted(counts):
            graph.add_edge(importer, target, "imports", weight=counts[target])
    _set_cycle_exceptions(graph, project_map, resolver)
    graph.edge_notes = edge_cut_notes(project_map, project_path)
    graph.edges_cut = edge_cut_value(project_map, project_path)
    return graph


def _set_cycle_exceptions(graph: DepGraph, project_map: Dict, resolver: ImportResolver) -> None:
    """The edges of the graph that count for no cycle (part of build_dep_graph): the C++ exclusive pairs and the edges
    of Rust files to the file of one of their own ancestor modules, and those only test code makes"""
    graph.exclusive_pairs = exclusive_include_pairs(project_map, resolver.resolve_targets)
    graph.ancestor_edges = ancestor_edges(((edge.source, edge.target) for edge in graph.edges),
                                          resolver.context.rust_crates, project_map)
    graph.test_code_edges = edges_of_test_code([(edge.source, edge.target) for edge in graph.edges],
                                               resolver.context.rust_crates, project_map)


def visualize_project_deps(project_path: str, output_format: str = "mermaid",
                           project_map: Optional[Dict] = None, language: Optional[str] = None, *,
                           gitignore) -> str:
    """Visualize project dependencies
    
    Args:
        project_path: Project path
        output_format: Output format (mermaid, json)
        project_map: An existing scan result; project_path is scanned when omitted
        language: Language; auto-detected from the project when omitted
        gitignore: The project's .gitignore index or None (see build_dep_graph)
        
    Returns:
        Visualization result
    """
    graph = build_dep_graph(project_path, language=language, project_map=project_map, gitignore=gitignore)
    
    if output_format == "json":
        import json
        return json.dumps(graph.to_json(), indent=2, ensure_ascii=False)
    else:
        return with_diagram_notes(graph.to_mermaid("Project dependencies"), graph.edge_notes)
