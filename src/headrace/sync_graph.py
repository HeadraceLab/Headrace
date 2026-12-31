"""The graph.json conversion of the data sync (a mixin of DataSync): the scan written as a node-link graph, and an
external node-link graph read back into nodes and import edges."""
import os
import posixpath
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .graph_json import FORMAT_KEY, GRAPH_JSON_FORMAT, HEADRACE_GENERATOR, MARK_KEY, SKIP_EDGE, SKIP_WITH_REVERSE
from .r_packages import is_r_path
from .resolution import ImportResolver, ResolutionContext, edge_cut_notes, edge_cut_value, rust_import_scopes


IMPORT_RELATIONS = {"imports", "imports_from"}


def is_import_relation(relation) -> bool:
    """Whether a link's relation, as the file gives it, is an import relation: one of IMPORT_RELATIONS, a string. Any
    other value is none, whatever its type (null, a number, true/false, as main reads them, and a list or an object,
    which made sync import raise TypeError: ledger row C10-8, the designer's rule 1 of 2026-12-05); the one place sync
    asks it"""
    return isinstance(relation, str) and relation in IMPORT_RELATIONS


GENERATOR = HEADRACE_GENERATOR


# Node kinds: an explicit kind (or a file_type that happens to be a kind name) takes precedence
NODE_KINDS = {
    "file": "file", "module": "file",
    "function": "function", "method": "method",
    "class": "class", "struct": "class", "interface": "class", "enum": "class", "trait": "class",
}


def _node_kind(node: Dict, source_file: str, label: str) -> Optional[str]:
    """Node kind: file / function / method / class; None for non-code nodes.

    With a kind, go by the kind (an unknown kind counts as a non-code node); a file_type that happens to be a
    kind name is used as such; a file_type other than code (documents, images, etc.) is skipped; otherwise the
    kind is inferred from the label: equal to the file name or path means a file, ending in "()" means a
    function (a method if it starts with "."), and anything else is a class.
    """
    kind = str(node.get("kind") or "").strip().lower()
    if kind:
        return NODE_KINDS.get(kind)
    file_type = str(node.get("file_type") or "").strip().lower()
    if file_type in NODE_KINDS:
        return NODE_KINDS[file_type]
    if file_type not in ("", "code"):
        return None
    if label in (source_file, posixpath.basename(source_file)):
        return "file"
    if label.endswith("()"):
        return "method" if label.startswith(".") else "function"
    return "class"


def _symbol_name(label: str) -> str:
    """"f()" -> f, ".render()" -> render, "Widget.render()" -> render"""
    return label.split("(")[0].strip().rsplit(".", 1)[-1].strip()


def cycle_marks(scan_result: Dict, resolver: ImportResolver,
                edges: List[Tuple[str, str]]) -> Dict[Tuple[str, str], Dict[str, str]]:
    """The cycle mark (graph_json.MARK_KEY) of each file edge of edges that counts for no cycle, computed as the cycle
    detection computes it (core_report._CoreReport.detect_file_cycles); an edge both Rust rules leave out is named
    by the ancestor rule"""
    from .cpp_cycles import exclusive_include_pairs
    from .rust_cycles import ancestor_edges, edges_of_test_code
    index = resolver.context.rust_crates
    return marks_of(exclusive_include_pairs(scan_result, resolver.resolve_targets),
                    edges_of_test_code(edges, index, scan_result), ancestor_edges(edges, index, scan_result))


def marks_of(exclusive_pairs, test_code_edges, ancestor_edges) -> Dict[Tuple[str, str], Dict[str, str]]:
    """The cycle mark of each edge of the three sets the cycle detection leaves out (the export's and the dependency
    graph's, dep_graph.DepGraph): an edge in both Rust sets is named by the ancestor rule"""
    marks: Dict[Tuple[str, str], Dict[str, str]] = {}
    for edge in exclusive_pairs:
        marks[edge] = {"skip": SKIP_WITH_REVERSE, "rule": "cpp_exclusive_if"}
    for edge in test_code_edges:
        marks[edge] = {"skip": SKIP_EDGE, "rule": "rust_test_only"}
    for edge in ancestor_edges:
        marks[edge] = {"skip": SKIP_EDGE, "rule": "rust_ancestor"}
    return marks


def _mark_cycles(scan_result: Dict, resolver: ImportResolver, links: List[Dict]) -> None:
    """Add to each import link between two project files that counts for no file cycle its mark (ruling F22,
    cycle_marks); the other links stay as they are"""
    def norm(path) -> str:
        return posixpath.normpath(str(path).replace("\\", "/"))

    files = {norm(entry.get("path")) for entry in scan_result.get("files", []) if entry.get("path")}
    edges = list(dict.fromkeys((norm(link["source"]), link["target"]) for link in links
                               if link["target"] in files and link["target"] != norm(link["source"])))
    marks = cycle_marks(scan_result, resolver, edges)
    for link in links:
        mark = marks.get((norm(link["source"]), link["target"]))
        if mark:
            link[MARK_KEY] = dict(mark)


class _SyncGraph:
    """The graph.json methods of DataSync: the scan as a node-link graph, and an external graph read back"""

    def _to_graph_json(self, scan_result: Dict) -> Dict:
        """Convert the scan result to node-link format. Node ids: the relative path for files, "path::function
        name" for functions. Each function of each file (the functions of its scan entry) is one function node,
        linked from its file node by a contains edge, so functions with the same name in different files are
        different nodes; an entry of the scan result's functions whose file lists no functions is added the same
        way."""
        from ._version import __version__
        nodes, links = [], []
        seen = set()

        def add_node(node_id: str, label: str, source_file: str, kind: str):
            if node_id in seen:
                return
            seen.add(node_id)
            nodes.append({"id": node_id, "label": label, "file_type": "code", "kind": kind,
                          "source_file": source_file, "community": 0, "norm_label": label.lower()})

        def add_function(path: str, func_name: str):
            func_id = f"{path}::{func_name}"
            if func_id in seen:
                return
            add_node(func_id, func_name, path, "function")
            if path:
                add_node(path, path, path, "file")
                links.append({"source": path, "target": func_id, "relation": "contains",
                              "confidence": "EXTRACTED", "confidence_score": 1.0, "weight": 1.0,
                              "source_file": path})

        for file_info in scan_result.get("files", []):
            path = str(file_info.get("path", ""))
            if path:
                add_node(path, path, path, "file")

        for file_info in scan_result.get("files", []):
            path = str(file_info.get("path", ""))
            if path:
                for func_name in file_info.get("functions") or []:
                    add_function(path, str(func_name))

        for func_name, func_info in scan_result.get("functions", {}).items():
            add_function(str(func_info.get("file", "")), func_name)

        # One link per file each import reaches
        links.extend(self._import_links(scan_result))

        # The one note of the cuts that leave the edges short (resolution.edge_cut_notes) goes in the graph object, whose
        # format takes more keys than its three
        notes = edge_cut_notes(scan_result, self._root)
        # and the whole of the cut beside it, for the program that reads the file (the designer's letter 7 (a) of 2026-12-24)
        whole = edge_cut_value(scan_result, self._root)
        return {"directed": True, "multigraph": False,
                "graph": {"generator": GENERATOR, "version": __version__, FORMAT_KEY: GRAPH_JSON_FORMAT,
                          **({"notes": notes} if notes else {}), **({"edges_cut": whole} if whole else {})},
                "nodes": nodes, "links": links}

    def _normalize_source(self, source_file: str) -> str:
        """Normalize a node's source_file to a project-relative POSIX path (absolute paths outside the project
        are kept as is)"""
        path = posixpath.normpath(source_file.replace("\\", "/"))
        if posixpath.isabs(path) or os.path.isabs(source_file):
            try:
                return Path(os.path.abspath(source_file)).relative_to(self._root).as_posix()
            except ValueError:
                return path
        return path

    def _from_graph_json(self, graph_data: Dict) -> Dict:
        """Convert node-link format to the scan result structure (the shape of contract C2).

        Nodes are classified by kind / file_type / label into files, functions, methods and classes; a function
        or class name that occurs more than once belongs to the lexicographically smallest file. An import edge
        whose source node has no source_file is skipped (no files are made up); so is one whose target node
        exists but has no source_file; a target that is not a node (an unresolved import string exported by
        this tool) is kept as is.
        """
        files: Dict[str, Dict] = {}
        functions: Dict[str, Dict] = {}
        classes: Dict[str, Dict] = {}
        imports: Dict[str, list] = {}
        node_file: Dict[str, str] = {}
        known_ids = set()

        def file_entry(path: str) -> Dict:
            return files.setdefault(path, {"path": path, "lines": 0, "functions": [], "classes": [],
                                           "top_level_functions": [], "function_lines": {}})

        held: Dict[int, set] = {}  # each list's values, beside it (each once without a list search: repair line R-E)

        def add_unique(items: list, value: str) -> None:
            values = held.setdefault(id(items), set(items))
            if value not in values:
                values.add(value)
                items.append(value)

        # Each node with a source file: its file entry, and the functions, methods and classes it names
        self._read_nodes(graph_data, known_ids, node_file, file_entry, add_unique, classes, functions)

        for link in graph_data.get("links", []):
            if not is_import_relation(link.get("relation")):
                continue
            source_file = node_file.get(str(link.get("source")))
            if not source_file:
                continue
            target_id = str(link.get("target"))
            if target_id in node_file:
                target = node_file[target_id]
            elif target_id in known_ids:
                continue
            else:
                target = target_id
            add_unique(imports.setdefault(source_file, []), target)

        return {"files": [files[path] for path in sorted(files)], "functions": functions, "classes": classes,
                "imports": imports, "modules": {}}

    def _import_links(self, scan_result: Dict) -> List[Dict]:
        """The import links of _to_graph_json: one per project file each import of the scan result reaches"""
        links = []
        resolver = ImportResolver([f.get("path") for f in scan_result.get("files", [])],
                                  context=ResolutionContext.from_project_map(scan_result, self._root))
        scopes = rust_import_scopes(scan_result)
        for path, imports in scan_result.get("imports", {}).items():
            held = scopes.get(posixpath.normpath(str(path).replace("\\", "/")))
            # The string targets an R file links already: its references to two members of one package link
            # package:<pkg> once (the other languages record each import string once and keep it as it is)
            linked = set()
            for number, imp in enumerate(imports):
                scope = None if held is None else held.get(number, "")
                # One link per file the import reaches (a Go package has several); an import that reaches no
                # project file keeps the import string as its target when ImportResolver.keeps_unresolved says so
                # (every Python, JavaScript/TypeScript and Go import and every C++ include, the project's own among
                # them; an R reference but a run-time or self source; in Java, Kotlin, Rust, PHP, C# and Swift an
                # external import only), in the form external_name gives it (an R
                # pkg::member reference as package:<pkg>)
                targets = resolver.resolve_targets(path, imp, scope)
                if not targets and not resolver.keeps_unresolved(path, imp, scope):
                    continue
                if not targets and is_r_path(path):
                    if resolver.external_name(path, imp) in linked:
                        continue
                    linked.add(resolver.external_name(path, imp))
                for target in targets or [resolver.external_name(path, imp)]:
                    links.append({"source": str(path), "target": target, "relation": "imports",
                                  "confidence": "EXTRACTED", "confidence_score": 0.9, "weight": 1.0,
                                  "source_file": str(path)})
            # A C# file also links to the files its enclosing namespaces and its project's global usings give, which
            # no import string of its own names
            for target in resolver.implicit_targets(path):
                links.append({"source": str(path), "target": target, "relation": "imports",
                              "confidence": "EXTRACTED", "confidence_score": 0.9, "weight": 1.0,
                              "source_file": str(path)})
        _mark_cycles(scan_result, resolver, links)
        return links

    def _read_nodes(self, graph_data: Dict, known_ids: set, node_file: Dict[str, str], file_entry, add_unique,
                    classes: Dict[str, Dict], functions: Dict[str, Dict]) -> None:
        """Record the nodes of graph_data in known_ids, node_file, the file entries, classes and functions (part of
        _from_graph_json)"""
        for node in graph_data.get("nodes", []):
            node_id = str(node.get("id"))
            known_ids.add(node_id)
            raw_source = str(node.get("source_file") or "")
            if not raw_source:
                continue
            source_file = self._normalize_source(raw_source)
            node_file[node_id] = source_file
            label = str(node.get("label") or "").strip()
            # A path-like label (for example Windows' pkg\\mod.py) is compared with source_file after
            # normalization
            kind_label = label
            if "\\" in label or "/" in label:
                if self._normalize_source(label) in (source_file, posixpath.basename(source_file)):
                    kind_label = source_file
            kind = _node_kind(node, source_file, kind_label)
            if kind is None:
                continue
            entry = file_entry(source_file)
            if kind == "file":
                continue
            name = _symbol_name(label) if kind in ("function", "method") else label
            if not name:
                continue
            if kind == "class":
                add_unique(entry["classes"], name)
                if name not in classes or source_file < classes[name]["file"]:
                    classes[name] = {"file": source_file}
                continue
            add_unique(entry["functions"], name)
            if kind == "function":
                add_unique(entry["top_level_functions"], name)
            if name not in functions or source_file < functions[name]["file"]:
                functions[name] = {"file": source_file, "lines": 0}
