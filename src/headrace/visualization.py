"""
Visualization - circular dependency diagrams

Generates Mermaid diagrams that show dependencies and circular dependencies.
"""

import hashlib
import re
from typing import Dict, List, Set, Tuple
from dataclasses import dataclass

from .visible import CONTROL_CLASS, count_noun


def mermaid_id(name: str) -> str:
    """Turn any string into a Mermaid node id: kept readable (every character other than a letter,
    digit or underscore becomes an underscore); whenever a replacement was made (or the result is the
    reserved word end), a short hash of the original string is appended, so that different names get
    different ids and the result is deterministic."""
    text = str(name)
    safe = re.sub(r"\W", "_", text) or "_"
    if safe != text or safe.lower() == "end":
        safe = f"{safe}_{hashlib.sha1(text.encode('utf-8')).hexdigest()[:8]}"
    return safe


# The characters that would break a Mermaid statement's line: the control characters of visible's rule (C0 and C1,
# the Unicode line separators, surrogates, U+FFFE and U+FFFF)
_CONTROL = re.compile(CONTROL_CLASS)


def mermaid_text(text: str) -> str:
    """Text for a Mermaid label or comment: each control character (a line break among them) written as its entity
    code (#10; for a line feed), so the statement keeps its line (rework RF2)"""
    return _CONTROL.sub(lambda match: f"#{ord(match.group())};", str(text))


def mermaid_label(text: str) -> str:
    """Mermaid node label: quoted, with inner double quotes turned into #quot; and control characters into their
    entity codes (mermaid_text), so that parentheses, square brackets, line breaks and the like cannot break the
    syntax."""
    return '["' + mermaid_text(str(text).replace('"', "#quot;")) + '"]'


# The name of the diagram group of the files that match no layer
NO_LAYER = "no layer"


@dataclass
class DependencyNode:
    """A node in the dependency graph."""
    name: str
    layer: str = "unknown"
    file: str = ""
    is_circular: bool = False


@dataclass
class DependencyEdge:
    """An edge in the dependency graph."""
    source: str
    target: str
    is_circular: bool = False
    weight: int = 1



def with_diagram_notes(mermaid: str, notes: List[str]) -> str:
    """A Mermaid diagram with each note as a comment line (%% Not checked: ...) after its title comment, or after its
    graph line when it has none; mermaid itself without notes. A drawn diagram shows no comment: every output that
    draws one also says the notes where a person reads them (the CLI's stderr, the MCP tools' notes)"""
    if not notes:
        return mermaid
    lines = mermaid.split("\n")
    graph = next((index for index, line in enumerate(lines) if line.startswith("graph ")), 0)
    at = graph + 2 if graph + 1 < len(lines) and lines[graph + 1].strip().startswith("%%") else graph + 1
    comments = ["    %% Not checked: " + mermaid_text(" ".join(note.split())) for note in notes]  # k2scanb-5
    return "\n".join(lines[:at] + comments + lines[at:])


class DependencyVisualizer:
    """Draws dependency diagrams."""
    
    # Layer colors
    LAYER_COLORS = {
        "views": "#4CAF50",
        "services": "#2196F3",
        "repositories": "#FF9800",
        "models": "#9C27B0",
        "controllers": "#F44336",
        "unknown": "#9E9E9E",
    }
    
    def __init__(self, layer_map: Dict[str, str] = None):
        self.layer_map = layer_map or {}
        self.nodes: Dict[str, DependencyNode] = {}
        self.edges: List[DependencyEdge] = []
    
    def add_node(self, name: str, layer: str = "unknown", file: str = ""):
        """Add a node."""
        self.nodes[name] = DependencyNode(name=name, layer=layer, file=file)
    
    def add_edge(self, source: str, target: str, is_circular: bool = False):
        """Add an edge."""
        self.edges.append(DependencyEdge(
            source=source,
            target=target,
            is_circular=is_circular,
        ))
        # Mark the nodes on a cycle
        if is_circular:
            if source in self.nodes:
                self.nodes[source].is_circular = True
            if target in self.nodes:
                self.nodes[target].is_circular = True
    
    def generate_mermaid(self, title: str = "Dependency graph", 
                         show_layers: bool = True,
                         highlight_cycles: bool = True, ids: Dict[str, str] = None,
                         labels: Dict[str, str] = None) -> str:
        """Generate a Mermaid diagram; ids and labels, when given, map each node name to its Mermaid id and label
        (by default mermaid_id of the name and the name itself)"""
        node_id = (lambda name: ids[name]) if ids else self._sanitize_id
        label_of = (lambda name: labels[name]) if labels else (lambda name: name)
        lines = ["```mermaid", "graph TD", f"    %% {title}", ""]
        
        if show_layers:
            layers: Dict[str, List[str]] = {}
            for name, node in self.nodes.items():
                layers.setdefault(node.layer, []).append(name)
            for layer_name, layer_nodes in layers.items():
                # The files of no layer ("unknown" in the checks) form the group "no layer", a Mermaid id with its
                # label (end-to-end campaign 1, P-014)
                head = f"{mermaid_id(NO_LAYER)}{mermaid_label(NO_LAYER)}" if layer_name == "unknown" else layer_name
                lines.append(f"    subgraph {head}")
                for node_name in layer_nodes:
                    node = self.nodes[node_name]
                    style = ":::circular" if node.is_circular and highlight_cycles else ""
                    lines.append(f"        {node_id(node_name)}{mermaid_label(label_of(node_name))}{style}")
                lines.extend(["    end", ""])
        
        lines.append("    %% Dependencies")
        for edge in self.edges:
            style = " ==> " if edge.is_circular else " --> "
            lines.append(f"    {node_id(edge.source)}{style}{node_id(edge.target)}")
        
        if highlight_cycles:
            lines.extend(["", "    %% Circular dependency highlight styles",
                          "    classDef circular fill:#ff6b6b,stroke:#c92a2a,stroke-width:2px,color:#fff"])
        
        lines.append("```")
        
        return "\n".join(lines)
    
    def generate_cyclic_mermaid(self, cycles: List[List[str]], 
                                 title: str = "Circular dependencies", cycle_labels: List[str] = None) -> str:
        """Generate a Mermaid diagram of circular dependencies.
        
        Args:
            cycles: list of circular dependencies
            title: diagram title
            
        Returns:
            Mermaid diagram code
        """
        if not cycles:
            return f"```mermaid\ngraph TD\n    %% {title}\n    A[No circular dependencies] --> B[✅]\n```"
        
        lines = ["```mermaid", "graph TD"]
        lines.append(f"    %% {title}")
        lines.append("")
        
        # A cycle is given as its list of nodes (first node not repeated); the older format that repeats
        # the first node at the end is also accepted, without drawing an extra self-loop
        cycles = [list(c[:-1]) if len(c) > 1 and c[0] == c[-1] else list(c) for c in cycles if c]
        
        # Emit the nodes (in order of first appearance, so the output is deterministic)
        lines.append("    %% Circular dependency nodes")
        for node in dict.fromkeys(node for cycle in cycles for node in cycle):
            lines.append(f"    {self._sanitize_id(node)}{mermaid_label(node)}:::cyclic")
        
        lines.append("")
        
        # Emit the edges (only the edges within a cycle)
        lines.append("    %% Circular dependency edges")
        for i, cycle in enumerate(cycles):
            label = cycle_labels[i] if cycle_labels and i < len(cycle_labels) else f"cycle_{i+1}"
            lines.append(f"    subgraph cycle_{i+1}{mermaid_label(label)}")
            for j in range(len(cycle)):
                # The last node links back to the first to close the cycle; a single node is a self-loop
                lines.append(f"        {self._sanitize_id(cycle[j])} ==> {self._sanitize_id(cycle[(j + 1) % len(cycle)])}")
            lines.append("    end")
        
        lines.append("")
        lines.append("    %% Circular dependency styles")
        lines.append("    classDef cyclic fill:#ff6b6b,stroke:#c92a2a,stroke-width:2px,color:#fff")
        lines.extend(f"    style cycle_{i + 1} fill:#fff3f3,stroke:#c92a2a" for i in range(len(cycles)))
        
        lines.append("```")
        
        return "\n".join(lines)
    
    def generate_dependency_table(self) -> str:
        """Generate a dependency table.
        
        Returns:
            a Markdown table
        """
        if not self.edges:
            return "| Source | Target | Type |\n|---|------|------|\n| No dependencies | - | - |"
        
        lines = ["| Source | Target | Type |", "|---|------|------|"]
        
        for edge in self.edges:
            edge_type = "🔴 Circular" if edge.is_circular else "✅ Normal"
            lines.append(f"| {edge.source} | {edge.target} | {edge_type} |")
        
        return "\n".join(lines)
    
    def _sanitize_id(self, name: str) -> str:
        """Sanitize an id (Mermaid does not support special characters)."""
        return mermaid_id(name)


# The most files a dependency diagram draws one node each for before it is drawn per directory (D12.3)
DIAGRAM_MAX_NODES = 150


def _is_under(path: str, base: str) -> bool:
    """Whether the project-relative path is base or lies under it (whole path components; "." is the root)"""
    return base == "." or path == base or path.startswith(base + "/")


def _directory(path: str, depth: int) -> str:
    """The directory of a project-relative file path cut to its first depth components ("." for the root)"""
    return "/".join(path.split("/")[:-1][:depth]) or "."


def _cut_depth(files: List[str], max_nodes: int, base: int = 0) -> int:
    """The deepest depth below base (a number of path components) at which the directories of files number at most
    max_nodes, counted from the root; base + 1 when none does, so a part is never drawn as its path alone"""
    deepest = max(max((path.count("/") for path in files), default=1), base + 1)
    for depth in range(deepest, base, -1):
        if len({_directory(path, depth) for path in files}) <= max_nodes:
            return depth
    return base + 1


def _path_depth(path: str, files: List[str]) -> int:
    """The number of components of the directory path names (of its directory when it names one of files)"""
    if path == ".":
        return 0
    return path.count("/") + (0 if path in files else 1)


def _directory_counts(files: List[str], depth: int) -> Dict[str, int]:
    """The number of files of each directory, the directories cut to depth"""
    counts: Dict[str, int] = {}
    for path in files:
        name = _directory(path, depth)
        counts[name] = counts.get(name, 0) + 1
    return counts


def _directory_weights(edges: List[Tuple[str, str]], depth: int) -> Dict[Tuple[str, str], int]:
    """The number of file imports between each pair of directories cut to depth (imports within one left out)"""
    weights: Dict[Tuple[str, str], int] = {}
    for source, target in edges:
        pair = (_directory(source, depth), _directory(target, depth))
        if pair[0] != pair[1]:
            weights[pair] = weights.get(pair, 0) + 1
    return weights


def _directory_mermaid(counts: Dict[str, int], weights: Dict[Tuple[str, str], int], title: str,
                       base: str = ".") -> str:
    """The directory diagram: one node per directory of counts (ids d1, d2, ... in the order of the names) labelled
    with its number of files, one edge per pair of weights labelled with the number of file imports between them;
    with base (the directory of a path) other than ".", the labels relative to it (_relative)"""
    names = sorted(counts)
    ids = {name: f"d{number}" for number, name in enumerate(names, 1)}
    lines = ["```mermaid", "graph TD", f"    %% {title}", "", "    %% Directories"]
    for name in names:
        files_text = count_noun(counts[name], "file")
        shown = f"{name}/" if base == "." else _relative(name, base, directory=True)
        lines.append(f"    {ids[name]}{mermaid_label(f'{shown} ({files_text})')}")
    lines.extend(["", "    %% Dependencies (number of file imports)"])
    for (source, target), weight in sorted(weights.items()):
        lines.append(f"    {ids[source]} -->|{weight}| {ids[target]}")
    lines.append("```")
    return "\n".join(lines)


def _relative(name: str, base: str, directory: bool = False) -> str:
    """The label of a file or directory name in a diagram drawn for the path whose directory is base: relative to
    base ("./" for base itself), or, outside base, from the project root with a leading "/" (rework RS12)"""
    suffix = "/" if directory else ""
    if name == base:
        return "./"
    if _is_under(name, base):
        return (name if base == "." else name[len(base) + 1:]) + suffix
    return "/" + ("" if name == "." else name + suffix)


def _relative_title(title: str, base: str) -> str:
    """The title comment of a diagram drawn for a path: it names the directory the labels are relative to, its
    control characters written as entity codes (mermaid_text)"""
    return mermaid_text(f"{title} (paths relative to {base}/; a path starting with / is relative to the project root)")


def dependency_diagram(files: List[str], edges: List[Tuple[str, str]], layer_of, title: str, path: str = ".",
                       max_nodes: int = DIAGRAM_MAX_NODES) -> Tuple[str, str, int, int, int]:
    """The dependency diagram of files (project-relative paths) and their import edges, as (Mermaid text, granularity,
    depth, number of files of the diagram, number left out). With path other than ".", the files under it and the
    files they import directly, with the edges of the files under it. Up to max_nodes files: the file diagram of
    CoreChecker.visualize_dependencies (granularity "file", depth 0); more: the directory diagram (granularity
    "directory") at the deepest common depth below path whose directories number at most max_nodes, or, with path,
    when that diagram would have no edge while files under path import each other, the file diagram of the max_nodes
    files under path with the most edges among them (ties by path, granularity "file", the other files counted as left
    out); when no depth fits, depth 1 below path with the max_nodes directories that hold the most files (ties by name;
    for a file path its own directory first, the others counted as left out; for a directory path the directories under
    it first, only those not drawn counted as left out) and the edges among them (for "." every directory at depth 1). The depth returned is counted from
    path (from the root for ".")"""
    base = _path_depth(path, files)
    folder = "." if path == "." else (path if path not in files else (path.rpartition("/")[0] or "."))
    if path != ".":
        title = _relative_title(title, folder)
        inside = [name for name in files if _is_under(name, path)]
        kept = set(inside)
        edges = [(source, target) for source, target in edges if source in kept]
        files = list(dict.fromkeys(inside + [target for _, target in edges]))
    if len(files) <= max_nodes:
        return _file_mermaid(files, edges, layer_of, title, folder, path != "."), "file", 0, len(files), 0
    depth = _cut_depth(files, max_nodes, base)
    counts, weights = _directory_counts(files, depth), _directory_weights(edges, depth)
    inner = [(source, target) for source, target in edges if source != target and _is_under(target, path)]
    if path != "." and not weights and inner:
        # The files import each other within one directory only: the best-connected files of the part (RS10)
        shown = _best_connected(inner, [name for name in files if _is_under(name, path)], max_nodes)
        kept = [(source, target) for source, target in inner if source in shown and target in shown]
        return (_file_mermaid([name for name in files if name in shown], kept, layer_of, title, folder, True), "file",
                0, len(files), len(files) - len(shown))
    left_out = 0
    if path != "." and len(counts) > max_nodes:
        # A file path keeps its own directory among the drawn ones (rework RF3); a directory path ranks the
        # directories under it first, and only they count as left out (follow-up ruling S3): the places they leave
        # free go to the directories of the imported files outside it
        own = _directory(path, depth) if path in files else None
        ranked = {name for name in counts if own is not None or _is_under(name, path)}
        shown = set(sorted(counts, key=lambda name: (name != own, name not in ranked, -counts[name], name))[:max_nodes])
        left_out = len([name for name in ranked if name not in shown]) if own is None else len(counts) - len(shown)
        counts = {name: count for name, count in counts.items() if name in shown}
        weights = {pair: weight for pair, weight in weights.items() if pair[0] in shown and pair[1] in shown}
    return _directory_mermaid(counts, weights, title, folder), "directory", depth - base, len(files), left_out


def _best_connected(edges: List[Tuple[str, str]], files: List[str], count: int) -> Set[str]:
    """The count files with the most edges (as source or target), ties by path"""
    degree = {name: 0 for name in files}
    for source, target in edges:
        for name in (source, target):
            if name in degree:
                degree[name] += 1
    return set(sorted(degree, key=lambda name: (-degree[name], name))[:count])


def _file_mermaid(files: List[str], edges: List[Tuple[str, str]], layer_of, title: str, base: str = ".",
                  short: bool = False) -> str:
    """The file diagram of CoreChecker.visualize_dependencies for files and edges; short (a diagram drawn for a path):
    ids f1, f2, ... in the order of files and the labels relative to base (rework RS12)"""
    visualizer = DependencyVisualizer()
    for name in files:
        visualizer.add_node(name, layer=layer_of(name), file=name)
    for source, target in edges:
        visualizer.add_edge(source, target)
    if not short:
        return visualizer.generate_mermaid(title=title)
    return visualizer.generate_mermaid(title=title, ids={name: f"f{number}" for number, name in enumerate(files, 1)},
                                       labels={name: _relative(name, base) for name in files})


_DONE = object()


def _ordered(nodes) -> list:
    """Order in which neighbors are visited: sorted when they can be sorted (deterministic result),
    otherwise as given."""
    try:
        return sorted(nodes)
    except TypeError:
        return list(nodes)


class CycleDetector:
    """Detects circular dependencies.

    Both methods are iterative (explicit stack), so even a chain of tens of thousands of nodes does not
    raise RecursionError; neighbors are visited in sorted order, so the result is deterministic.
    Cycle detection inside the project uses graph_json.find_cycles; this class is kept as a public
    interface.
    """
    
    def __init__(self):
        self.graph: Dict[str, Set[str]] = {}
    
    def add_edge(self, source: str, target: str):
        """Add an edge."""
        if source not in self.graph:
            self.graph[source] = set()
        self.graph[source].add(target)
    
    def detect_cycles(self) -> List[List[str]]:
        """Detect circular dependencies: a depth-first traversal from each unvisited node (in the order
        they were added), recording a cycle for every edge that points back into the current path.

        Returns:
            a list of cycles, each a list of nodes with the first node repeated at the end
            (e.g. ["A", "B", "A"])
        """
        cycles: List[List[str]] = []
        visited = set()
        for start in list(self.graph):
            if start in visited:
                continue
            visited.add(start)
            path = [start]
            position = {start: 0}  # node on the current path -> its index in the path
            stack = [iter(_ordered(self.graph.get(start, ())))]
            while stack:
                neighbor = next(stack[-1], _DONE)
                if neighbor is _DONE:
                    stack.pop()
                    del position[path.pop()]
                    continue
                if neighbor in position:
                    cycles.append(path[position[neighbor]:] + [neighbor])
                    continue
                if neighbor in visited:
                    continue
                visited.add(neighbor)
                position[neighbor] = len(path)
                path.append(neighbor)
                stack.append(iter(_ordered(self.graph.get(neighbor, ()))))
        return cycles
    
    def get_strongly_connected_components(self) -> List[Set[str]]:
        """Strongly connected components (Tarjan's algorithm, iterative); only components with more
        than one node are returned."""
        index: Dict[str, int] = {}
        lowlink: Dict[str, int] = {}
        on_stack = set()
        stack: List[str] = []
        sccs: List[Set[str]] = []
        counter = 0
        for root in list(self.graph):
            if root in index:
                continue
            index[root] = lowlink[root] = counter
            counter += 1
            stack.append(root)
            on_stack.add(root)
            work = [(root, iter(_ordered(self.graph.get(root, ()))))]
            while work:
                node, neighbors = work[-1]
                neighbor = next(neighbors, _DONE)
                if neighbor is not _DONE:
                    if neighbor not in index:
                        index[neighbor] = lowlink[neighbor] = counter
                        counter += 1
                        stack.append(neighbor)
                        on_stack.add(neighbor)
                        work.append((neighbor, iter(_ordered(self.graph.get(neighbor, ())))))
                    elif neighbor in on_stack:
                        lowlink[node] = min(lowlink[node], index[neighbor])
                    continue
                work.pop()
                if work:
                    parent = work[-1][0]
                    lowlink[parent] = min(lowlink[parent], lowlink[node])
                if lowlink[node] == index[node]:
                    scc = set()
                    while True:
                        w = stack.pop()
                        on_stack.discard(w)
                        scc.add(w)
                        if w == node:
                            break
                    if len(scc) > 1:  # return only components that contain a cycle
                        sccs.append(scc)
        return sccs
