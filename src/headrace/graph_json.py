"""
Generic graph.json reading and visualization

Reads graphs in NetworkX node-link format ({"nodes": [...], "links": [...]}; newer NetworkX versions may also
use "edges" as the key of the edge list), such as the .headrace/external-graph.json another program writes, and
generates Mermaid charts. Only JSON is parsed; no binary cache is ever loaded.
"""

import json
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .repository_files import (ABSENT as NO_FILE, FILE_KINDS, UNPARSED, as_text_mode, load_repository_file,
                               look_repository_file)
from .safe_io import path_is_file
from .project_place import contains, same_file
from .cycle_search import find_cycles  # noqa: F401  (re-exported: moved to cycle_search)
from .graph_json_format import FORMAT_KEY, GRAPH_JSON_FORMAT, format_note  # noqa: F401  (docs/GRAPH_JSON.md)
from .utils import PathOutsideProject, error_reason, resolve_in_project, write_log
from .visualization import mermaid_id, mermaid_label
from .visible import CONTROL_CLASS, count_noun, cut_shown

DEFAULT_GRAPH_JSON = Path(".headrace") / "external-graph.json"
# The default of earlier versions, read until the next tag while DEFAULT_GRAPH_JSON does not exist (the designer's
# answer 1.2 of 2026-11-29): the one place of the source that names it
OLD_GRAPH_JSON = Path("graphify-out") / "graph.json"
# The path_note of a reading without a path: only the old default exists, or both exist (in the form of the
# deprecation lines of rules check, config_deprecated and config_renamed)
OLD_DEFAULT_READ = "{old} is read until the next tag; move the file to {new}"
OLD_DEFAULT_NOT_READ = "{old} is not read: {new} is used"
# Headrace's own export (sync.EXPORT_GRAPH_JSON), which a reading of the default never takes for another program's graph
OWN_EXPORT = Path(".headrace") / "graph.json"
OWN_EXPORT_REFUSED = ("{path} is not read as the external graph.json: it leads to .headrace/graph.json, "
                      "Headrace's own export (remove the link, or give the path of the other program's graph)")


def graph_place(root, path) -> str:
    """Whether there is something to read at path (relative to the project root, or absolute): unsearchable.presence's
    second question (follow: is there something to read), the one every reader of the external graph asks. A symbolic
    link that leads nowhere or in a loop, the place itself or a directory on its way, is ABSENT (the lead's ruling of
    2026-12-05, IT-3 round 2), except a link to Headrace's own export not yet written, a place its readers refuse by
    name (dangling_export_refusal, review G3). Every other answer is presence's, CANNOT_TELL included"""
    from .unsearchable import ABSENT, PRESENT, presence
    root = os.path.abspath(str(root))
    told = presence(os.path.join(root, str(path)), root, follow=True).answer
    return PRESENT if told == ABSENT and dangling_export_refusal(root, Path(path)) else told


def default_graph_json(root) -> Tuple[Path, Optional[str]]:
    """The default a reading without a path reads, relative to the project root, and its path_note: the new one unless
    nothing is there to read (graph_place: a link that leads nowhere or in a loop is not there); then the old one when
    it is there (with the line that says where to move it) or when it cannot be told (no line: the reading answers the
    state by name, as on the base); else the new one. The line naming the old one as not read comes with the new one
    when the old one is there (review F1 of 2026-11-30)"""
    from .unsearchable import ABSENT, PRESENT
    new, old = (graph_place(root, path) for path in (DEFAULT_GRAPH_JSON, OLD_GRAPH_JSON))
    names = {"old": OLD_GRAPH_JSON.as_posix(), "new": DEFAULT_GRAPH_JSON.as_posix()}
    if new == ABSENT and old != ABSENT:
        return OLD_GRAPH_JSON, OLD_DEFAULT_READ.format(**names) if old == PRESENT else None
    return DEFAULT_GRAPH_JSON, OLD_DEFAULT_NOT_READ.format(**names) if old == PRESENT else None


def untold_refusal(project, path) -> Optional[str]:
    """"graph.json cannot be read: <path, project-relative, or as given outside> (<the state>)" when unsearchable.presence
    cannot tell whether it is there, asked before the path is resolved (IT-1, ruling (c)); None otherwise"""
    from .unsearchable import CANNOT_TELL, presence, too_long
    full = Path(os.path.abspath(Path(project) / path))
    told = presence(full, project)
    if told.answer != CANNOT_TELL or too_long(full):  # a path too long: the caller's refused name (Q12)
        return None
    try:
        shown = full.relative_to(os.path.abspath(project)).as_posix()
    except ValueError:
        shown = Path(path).as_posix()
    return f"graph.json cannot be read: {shown} ({told.reason})"


def own_export_refusal(root, resolved, shown: str) -> Optional[str]:
    """The sentence that refuses a default (shown, project-relative) whose resolved place is Headrace's own export
    (OWN_EXPORT): a link planted at the default would have sync_export, sync auto and the hook write a file that is
    then read back as the external graph (review G3 of 2026-11-30). Where both exist, the identity of the file decides
    (project_place.same_file: a symbolic or a hard link alike); where one does not, the two paths after links are
    resolved, as they are (the lead's ruling 9 on the review of followups-1130); None otherwise"""
    try:
        export = resolve_in_project(root, OWN_EXPORT.as_posix())
    except PathOutsideProject:
        return None
    try:
        same = same_file(export, resolved)  # one side does not exist (or cannot be examined): the resolved paths
    except (OSError, ValueError):
        same = str(export) == str(resolved)
    return OWN_EXPORT_REFUSED.format(path=shown) if same else None


def dangling_export_refusal(root, default: Path) -> Optional[str]:
    """own_export_refusal of a place with nothing to read there: a link to Headrace's own export not yet written (G3)"""
    try:
        return own_export_refusal(root, resolve_in_project(root, default.as_posix()), default.as_posix())
    except PathOutsideProject:
        return None


# By default cycle detection looks only at dependency edges; cycles formed by relations such as calls, uses,
# inherits and contains are not circular dependencies
DEPENDENCY_RELATIONS = ("imports", "imports_from")

# The cycle marks of graph.json links (ruling F22): Headrace's export marks each link that counts for no file cycle
# with {"skip": kind, "rule": name} under MARK_KEY. Kind "edge": the link counts for no cycle by itself (a Rust edge
# to the file of one of the importer's own ancestor modules, a Rust edge only test code makes); kind "with_reverse":
# it counts for none only together with its reverse (each link of a C++ pair of files that include each other only
# under exclusive #if conditions: a cycle holding both is not reported, any other cycle through one of them is). The
# reader honours them only in a file whose graph.generator is HEADRACE_GENERATOR and goes by the kind alone, so a later
# rule needs no new key and a kind it does not know leaves the link counting
MARK_KEY = "cycles"
HEADRACE_GENERATOR = "headrace"
SKIP_EDGE, SKIP_WITH_REVERSE = "edge", "with_reverse"

TITLE_MAX_LENGTH = 200
# The characters a node label and an edge label of a Mermaid diagram show (K6, C10-18): a node label is cut by its own
# rule (the first LABEL_CHARS, then "..."; silently in the circular diagram), an edge label through visible.cut_shown
LABEL_CHARS = 30

# Control characters and every character treated as a line break (the same separators as str.splitlines)
_LINE_BREAKS = re.compile(CONTROL_CLASS + "+")  # the control characters of visible's rule
_EDGE_LABEL_UNSAFE = re.compile(r"[^\w.\- ]")


def _one_line(text: Any) -> str:
    """Replace line breaks and control characters with spaces so the text takes up a single Mermaid line"""
    return _LINE_BREAKS.sub(" ", str(text))


def safe_title(title: Any, limit: int = TITLE_MAX_LENGTH) -> str:
    """Chart title inside a Mermaid comment: a single line, surrounding whitespace stripped, length limited."""
    return _one_line(title).strip()[:limit]


def _edge_label(edge_type: str) -> str:
    """Text on an edge (-->|text|): keep only letters, digits, underscores, dots, hyphens and spaces"""
    return _EDGE_LABEL_UNSAFE.sub("_", _one_line(edge_type)).strip()


@dataclass
class GraphNode:
    """Graph node"""
    id: str
    label: str
    node_type: str = "code"
    file_type: str = ""
    source_file: str = ""
    community: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class GraphEdge:
    """Graph edge"""
    source: str
    target: str
    edge_type: str = ""
    weight: float = 1.0
    confidence: str = ""
    confidence_score: float = 0.0
    # The kind of the link's cycle mark (SKIP_EDGE or SKIP_WITH_REVERSE), read only from a file Headrace exported
    cycle_skip: Optional[str] = None


# The numeric fields (community, weight, confidence_score) are only supplementary: when one is missing, not a
# number, or a non-finite value such as NaN / Infinity / 1e400, the default is used instead of failing to read
# the whole graph (Python's json writes NaN and Infinity by default)
def _as_float(value: Any, default: float) -> float:
    try:
        number = float(value) if value is not None else default
    except (TypeError, ValueError, OverflowError):
        return default
    return number if math.isfinite(number) else default


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value) if value is not None else default
    except (TypeError, ValueError, OverflowError):
        return default


def read_node_link(path: Path, root=None) -> Dict[str, List[Dict[str, Any]]]:
    """Read and validate node-link JSON and return {"nodes": [...], "links": [...]}.

    "directed" is the directed flag declared in the file (None when not declared), "generator" the graph's
    generator as written (None when the file has no graph object), "format_note" the note of a file of Headrace's
    generator whose format this reader does not read (graph_json_format.format_note), else None, "notes" the notes
    the graph object of a file Headrace wrote in a format this reader reads carries (its strings: a search through
    Rust glob uses cut on the way to an edge, docs/GRAPH_JSON.md), else []. Raises ValueError / OSError
    when the file cannot be read or has the wrong structure; nesting too deep is reported as ValueError too.
    """
    # The repository's graph (root: its project) follows a link only inside the project; one a person names
    # (root None) wherever it leads (the designer's answer 3 of 2026-12-12)
    kind = FILE_KINDS["graph_json" if root is not None else "named_graph_json"]
    loaded = load_repository_file(root, path, kind, node_link, form="node-link JSON")
    if loaded.refusal is None:
        return loaded.value
    error = loaded.refusal.error
    if loaded.refusal.kind != UNPARSED:
        raise error
    if isinstance(error, RecursionError):
        raise ValueError("JSON nested too deeply") from None
    raise error if isinstance(error, ValueError) else ValueError(loaded.refusal.reason) from None


def node_link(data: bytes) -> Dict[str, Any]:
    """The model of a node-link JSON file (read_node_link): ValueError when its shape is wrong"""
    data = json.loads(as_text_mode(data, "utf-8-sig"))  # tools on Windows often write UTF-8 with a BOM
    if not isinstance(data, dict):
        raise ValueError("graph.json top level must be an object")
    nodes = data.get("nodes", [])
    links = data.get("links", data.get("edges", []))
    if not isinstance(nodes, list) or not isinstance(links, list):
        raise ValueError("nodes and links/edges must be arrays")
    if not all(isinstance(n, dict) for n in nodes) or not all(isinstance(e, dict) for e in links):
        raise ValueError("nodes and edges must be objects")
    directed = data.get("directed")
    graph = data.get("graph")
    generator = graph.get("generator") if isinstance(graph, dict) else None
    noted = format_note(graph, HEADRACE_GENERATOR)
    notes = graph.get("notes") if generator == HEADRACE_GENERATOR and not noted else None
    return {"nodes": nodes, "links": links, "directed": directed if isinstance(directed, bool) else None,
            "generator": generator, "format_note": noted,
            "notes": [note for note in notes if isinstance(note, str)] if isinstance(notes, list) else []}


def _resolved(path: Path) -> Optional[Path]:
    """Absolute path after resolving symlinks; None when it cannot be resolved (symlink loop, etc.)"""
    try:
        return path.resolve()
    except (OSError, RuntimeError, ValueError):
        return None


class RefusedDefault(PathOutsideProject):
    """The reader refused the repository's own graph file: the message is the reader's own words of the refusal
    (default_refused_words), the whole error of the road that cannot do its work without the file"""


def default_refused_words(project_path, default: Path) -> Optional[str]:
    """The reader's own words of its refusal of the repository's own graph file (the default, default_graph_json),
    decided by its look (repository_files.look_repository_file: no open, no read), or None when the reader would read
    it. A link that leads outside the project among them (the designer's answer 3: "A manifest or graph file in the
    repository whose link leads outside is not used, with a warning that names the link"): the link by its
    project-relative path, never its target. Every graph road asks these words first and nothing else of "inside"
    (default_in_project for the readers and sync import, the MCP row; the lead's ruling 5 of w74), and they are its
    error, the one wording of the fact, with no note riding on it (the lead's ruling (a) of 2026-12-18); the sync
    roads ask them through DataSync.external_graph"""
    kind = FILE_KINDS["graph_json"]
    refusal = look_repository_file(project_path, default, kind)
    # absent (a link that leads nowhere among them) is no file, not a refusal: each road answers it as before
    return refusal.warning(kind.what) if refusal is not None and refusal.kind != NO_FILE else None


def default_in_project(project_path, default: Path) -> Path:
    """The repository's own graph file in the project, as the project is spelt, judged by the one reader's look alone
    (the lead's ruling 5 of w74: one judge of "inside" for every graph road; the reader judges again when it reads):
    RefusedDefault in the reader's words (default_refused_words) where the reader refuses it"""
    words = default_refused_words(project_path, default)
    if words is not None:
        raise RefusedDefault(words)
    spelt = Path(os.path.abspath(os.fspath(project_path)))  # absolute, as resolve_in_project gave it
    try:
        judged = contains(os.path.realpath(spelt), os.path.realpath(spelt / default))
    except (OSError, ValueError):  # the project cannot be examined: the default's own place
        return spelt / default
    # where the file lies, in the project's spelling, when its real path lies in the project (project_place: a link
    # inside to another place of the project is shown as that place, as before); else the default's own place
    return spelt / judged.rel if judged.inside else spelt / default


class GraphJsonReader:
    """graph.json reader"""

    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.nodes: Dict[str, GraphNode] = {}
        self.edges: List[GraphEdge] = []
        self.directed: Optional[bool] = None
        # The note of a file of Headrace's generator whose format this reader does not read (read_node_link)
        self.format_note: Optional[str] = None
        # The notes of the graph object of a file Headrace wrote (read_node_link): a cut of the edges it holds, which
        # every output of the file says (the MCP tools' notes and diagrams, the command line's stderr)
        self.notes: List[str] = []
        # The path_note of the most recent load without a path (default_graph_json), None after one with a path
        self.path_note: Optional[str] = None
        # Why the most recent load failed: kind is "not_found" (the file does not exist) or "invalid" (cannot be
        # read or has the wrong format)
        self.last_error: Optional[str] = None
        self.last_error_kind: Optional[str] = None
        # The sentence of the most recent load that refused its default as Headrace's own export (own_export_refusal; it
        # is last_error too, of kind "invalid"), None otherwise: the command line gives it as its own sentence
        self.refusal: Optional[str] = None

    def resolve(self, graph_json_path: Optional[str] = None) -> Path:
        """Resolve the graph.json path: the default (default_graph_json) when none is given; a relative path is
        relative to the project root."""
        if not graph_json_path:
            return self.project_path / default_graph_json(self.project_path)[0]
        path = Path(graph_json_path)
        return path if path.is_absolute() else self.project_path / path

    def load(self, graph_json_path: Optional[str] = None) -> bool:
        """Load graph.json; return True on success, or False when the file is missing or has the wrong format,
        leaving the existing data unchanged.

        The failure reason is recorded in last_error / last_error_kind, which callers use to tell "not found"
        from "cannot be parsed". Without a path, the default (default_graph_json) is read: after resolving
        symlinks it must still be inside the project directory (same as the MCP tools), otherwise (including
        paths that cannot be resolved, such as a symlink loop) it fails as "cannot be read"; an explicitly given
        path is the caller's responsibility.
        """
        default, self.path_note = (None, None) if graph_json_path else default_graph_json(self.project_path)
        if graph_json_path:
            self.refusal = untold_refusal(self.project_path, graph_json_path)
            path = None if self.refusal else self.resolve(graph_json_path)
            if self.refusal:
                self.last_error, self.last_error_kind = self.refusal, "invalid"
        else:
            path = self._default_path(default)
        if path is None:
            return False
        try:
            # The probe is part of the read: a path the file system refuses for its name, or one in a directory that
            # cannot be searched, is a file that cannot be read (AZL-46), where an absent one is "not_found"
            if not path_is_file(path):
                self.last_error, self.last_error_kind = "file does not exist", "not_found"
                return False
            data = read_node_link(path, None if graph_json_path else self.project_path)
            nodes, edges = self._parse(data)
        except (OSError, ValueError, OverflowError) as e:
            # Neither the log nor last_error carries an absolute path: the reason comes from error_reason (the
            # string form of an OSError includes the absolute file name)
            reason = error_reason(e)
            write_log(f"cannot read graph.json ({self._shown(path)}): {reason}")
            self.last_error, self.last_error_kind = reason, "invalid"
            return False
        self.nodes, self.edges, self.directed = nodes, edges, data["directed"]
        self.format_note, self.notes = data["format_note"], data["notes"]
        self.last_error = self.last_error_kind = None
        return True

    def _default_path(self, default: Path) -> Optional[Path]:
        """The default resolved inside the project, or None after last_error: nothing to read there (graph_place) is
        not_found; a state that cannot be told, a place outside or unresolvable, Headrace's own export are invalid"""
        from .unsearchable import ABSENT, own_directory_untold  # .headrace itself unreadable: said by name below
        if graph_place(self.project_path, default) == ABSENT and not own_directory_untold(self.project_path, default):
            self.last_error, self.last_error_kind = "file does not exist", "not_found"
            return None
        self.refusal = untold_refusal(self.project_path, default)
        try:
            path = None if self.refusal else default_in_project(self.project_path, default)
        except PathOutsideProject as e:
            # the reader's refusal of the file is the whole answer (RefusedDefault), as Headrace's own export's is
            self.refusal = str(e) if isinstance(e, RefusedDefault) else None
            self.last_error, self.last_error_kind = str(e), "invalid"
            return None
        self.refusal = self.refusal or own_export_refusal(self.project_path, path, default.as_posix())
        if self.refusal:
            self.last_error, self.last_error_kind = self.refusal, "invalid"
            return None
        return path

    def _shown(self, path: Path) -> str:
        """Path shown in the log: the project-relative (POSIX) path inside the project, only the file name
        outside it"""
        absolute = Path(os.path.abspath(path))
        root = Path(os.path.abspath(self.project_path))
        for base, target in ((root, absolute), (_resolved(root), _resolved(absolute))):
            if base is None or target is None:
                continue
            try:
                return target.relative_to(base).as_posix()
            except ValueError:
                continue
        return absolute.name

    @staticmethod
    def _parse(data: Dict[str, List[Dict[str, Any]]]) -> Tuple[Dict[str, GraphNode], List[GraphEdge]]:
        nodes: Dict[str, GraphNode] = {}
        for raw in data["nodes"]:
            node_id = str(raw.get("id", ""))
            nodes[node_id] = GraphNode(
                id=node_id,
                label=str(raw.get("label") or node_id),
                node_type=str(raw.get("file_type") or "code"),
                file_type=str(raw.get("file_type") or ""),
                source_file=str(raw.get("source_file") or ""),
                community=_as_int(raw.get("community")),
            )
        # The cycle marks are honoured only in a file Headrace exported (graph.generator "headrace", ruling F22) in a format
        # this reader reads (no format_note), and only on imports links, the only links Headrace marks
        own = data.get("generator") == HEADRACE_GENERATOR and not data.get("format_note")
        edges = [
            GraphEdge(
                source=str(raw.get("source", "")),
                target=str(raw.get("target", "")),
                edge_type=str(raw.get("relation") or raw.get("type") or ""),
                weight=_as_float(raw.get("weight"), 1.0),
                confidence=str(raw.get("confidence") or ""),
                confidence_score=_as_float(raw.get("confidence_score"), 0.0),
                cycle_skip=(mark_kind(raw.get(MARK_KEY))
                            if own and (raw.get("relation") or raw.get("type")) == "imports" else None),
            )
            for raw in data["links"]
        ]
        return nodes, edges

    def get_statistics(self) -> Dict:
        """Count the nodes and edges"""
        edge_types: Dict[str, int] = {}
        for edge in self.edges:
            edge_types[edge.edge_type] = edge_types.get(edge.edge_type, 0) + 1
        node_types: Dict[str, int] = {}
        for node in self.nodes.values():
            node_types[node.node_type] = node_types.get(node.node_type, 0) + 1
        return {
            "total_nodes": len(self.nodes),
            "total_edges": len(self.edges),
            "directed": self.directed,
            "node_types": node_types,
            "edge_types": edge_types,
        }


def mark_kind(mark) -> Optional[str]:
    """The kind of a link's cycle mark when the reader knows it (SKIP_EDGE, SKIP_WITH_REVERSE), else None"""
    kind = mark.get("skip") if isinstance(mark, dict) else None
    return kind if kind in (SKIP_EDGE, SKIP_WITH_REVERSE) else None


def marked_cycles(edges: Iterable[Tuple[str, str, Optional[str]]]) -> List[List[str]]:
    """The cycles of (source, target, mark kind) edges: an edge all of whose links are SKIP_EDGE is left out, and one
    all of whose links are SKIP_WITH_REVERSE forms an exclusive pair with its reverse when that is one too
    (cpp_cycles.cycles_without_exclusive_pairs); without marks, find_cycles of all edges"""
    from .cpp_cycles import cycles_without_exclusive_pairs
    kinds: Dict[Tuple[str, str], set] = {}
    for source, target, kind in edges:
        kinds.setdefault((source, target), set()).add(kind)
    kept = [edge for edge, held in kinds.items() if held != {SKIP_EDGE}]
    paired = {edge for edge, held in kinds.items() if held == {SKIP_WITH_REVERSE}}
    return cycles_without_exclusive_pairs(kept, {(a, b) for a, b in paired if (b, a) in paired})


def _safe_id(node_id: str) -> str:
    return mermaid_id(node_id)


class GraphJsonVisualizer:
    """graph.json visualizer"""

    EDGE_COLORS = {
        "calls": "#4CAF50",
        "imports_from": "#2196F3",
        "imports": "#2196F3",
        "co_modified": "#FF9800",
        "contains": "#9C27B0",
        "method": "#F44336",
        "uses": "#00BCD4",
        "rationale_for": "#795548",
        "reference": "#607D8B",
    }

    def __init__(self, reader: GraphJsonReader):
        self.reader = reader

    def generate_mermaid(self, title: str = "Dependencies", show_edge_types: bool = True,
                         filter_edge_types: Optional[List[str]] = None, max_nodes: int = 50) -> str:
        """Generate the dependency Mermaid chart: an edge between kept nodes is drawn once per source, target and
        shown label (its edge type through visible.cut_shown at LABEL_CHARS), and a comment line counts the repeats
        drawn once"""
        lines = ["```mermaid", "graph TD", f"    %% {safe_title(title)}", ""]
        filtered_edges = [e for e in self.reader.edges
                          if not filter_edge_types or e.edge_type not in filter_edge_types]
        max_nodes = max(0, int(max_nodes))
        kept: Dict[str, None] = {}
        for edge in filtered_edges[:max_nodes * 2]:
            for node_id in (edge.source, edge.target):
                if len(kept) < max_nodes and node_id not in kept:
                    kept[node_id] = None

        lines.append("    %% Nodes")
        for node_id in kept:
            node = self.reader.nodes.get(node_id)
            if node:
                text = _one_line(node.label)
                label = text[:LABEL_CHARS] + "..." if len(text) > LABEL_CHARS else text
                lines.append(f"    {_safe_id(node_id)}{mermaid_label(label)}")

        lines.extend(["", "    %% Dependencies"])
        drawn: Dict[Tuple[str, str, str], None] = {}
        repeated = 0
        for edge in filtered_edges:
            if edge.source in kept and edge.target in kept:
                text = cut_shown(_edge_label(edge.edge_type), LABEL_CHARS) if show_edge_types else ""
                if (edge.source, edge.target, text) in drawn:  # a link is drawn once per pair and shown label
                    repeated += 1
                    continue
                drawn[(edge.source, edge.target, text)] = None
                arrow = f"-->|{text}|" if text else "-->"
                lines.append(f"    {_safe_id(edge.source)} {arrow} {_safe_id(edge.target)}")
        if repeated:  # nothing dropped in silence: how many repeats were drawn once
            lines.append(f"    %% {count_noun(repeated, 'repeated link', plural='repeated links')} drawn once")
        lines.append("```")
        return "\n".join(lines)

    def generate_circular_mermaid(self, title: str = "Circular dependencies",
                                  relations: Optional[Iterable[str]] = None) -> str:
        """Generate the circular dependency Mermaid chart; relations has the same meaning as in detect_cycles."""
        cycles = self.detect_cycles(relations)
        title = safe_title(title)
        if not cycles:
            return f"```mermaid\ngraph TD\n    %% {title}\n    A[No circular dependencies] --> B[✅]\n```"

        lines = ["```mermaid", "graph TD", f"    %% {title}", ""]
        cycle_nodes = list(dict.fromkeys(node_id for cycle in cycles for node_id in cycle))  # dedupe preserving order, linear time

        lines.append("    %% Circular dependency nodes")
        for node_id in cycle_nodes:
            node = self.reader.nodes.get(node_id)
            label = _one_line(node.label if node else node_id)[:LABEL_CHARS]
            lines.append(f"    {_safe_id(node_id)}{mermaid_label(label)}:::cyclic")

        lines.extend(["", "    %% Circular dependency edges"])
        for i, cycle in enumerate(cycles):
            lines.append(f"    subgraph cycle_{i + 1}")
            for j in range(len(cycle) - 1):
                lines.append(f"        {_safe_id(cycle[j])} ==> {_safe_id(cycle[j + 1])}")
            lines.append(f"        {_safe_id(cycle[-1])} ==> {_safe_id(cycle[0])}")
            lines.append("    end")

        lines.extend(["", "    %% Circular dependency styles",
                      "    classDef cyclic fill:#ff6b6b,stroke:#c92a2a,stroke-width:2px,color:#fff",
                      "```"])
        return "\n".join(lines)

    def generate_edge_type_mermaid(self, title: str = "Edge type distribution") -> str:
        """Generate the edge type distribution Mermaid chart"""
        counts: Dict[str, int] = {}
        for edge in self.reader.edges:
            counts[edge.edge_type] = counts.get(edge.edge_type, 0) + 1
        lines = ["```mermaid", "graph LR", f"    %% {safe_title(title)}", ""]
        for edge_type, count in sorted(counts.items(), key=lambda x: (-x[1], x[0])):
            lines.append(f"    {_safe_id(edge_type or 'untyped')}{mermaid_label(_one_line(f'{edge_type}: {count}'))}")
        lines.append("```")
        return "\n".join(lines)

    def detect_cycles(self, relations: Optional[Iterable[str]] = None) -> List[List[str]]:
        """Detect circular dependencies and return the node sequence of each cycle (the first node is not
        repeated).

        Only edges whose relation is in relations are considered; the default is DEPENDENCY_RELATIONS (imports,
        imports_from). The cycle marks of a file Headrace exported are honoured (marked_cycles): the cycles are then
        those Headrace reports; without marks every edge counts.
        """
        if relations is None:
            relations = DEPENDENCY_RELATIONS
        elif isinstance(relations, str):
            relations = [relations]
        wanted = set(relations)
        return marked_cycles((edge.source, edge.target, edge.cycle_skip) for edge in self.reader.edges
                             if edge.edge_type in wanted)


def create_visualization_from_graph_json(project_path: str,
                                         graph_json_path: Optional[str] = None) -> Optional[GraphJsonVisualizer]:
    """Create a visualizer from graph.json; None when the file is missing or has the wrong format."""
    reader = GraphJsonReader(project_path)
    return GraphJsonVisualizer(reader) if reader.load(graph_json_path) else None
