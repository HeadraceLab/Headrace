"""The report part of the core checker (a mixin of CoreChecker): refactoring suggestions, the import edges of a file,
file cycles (and the HTML report's list of them), the dependency visualisations and the dependency report."""
from typing import Dict, List, Optional, Tuple
from .checkers.size import FILE_LIMIT_SUGGESTION, FUNCTION_LIMIT_SUGGESTION
from .visualization import DependencyVisualizer, with_diagram_notes
from .checkers.base import normalize_rel_path
from .languages import is_r_document
from .utils import count_noun
from .config_not_read import add_not_read_notes
from .source_decoding import read_source_file

# The diagrams of the dependency report, in the order of its keys (get_dependency_report's diagrams)
DEPENDENCY_DIAGRAMS = ("visualization", "cycle_visualization")


def html_cycle_list(suggestions, esc) -> str:
    """The HTML report's "Circular dependencies" list: the circular_dependency suggestions, the cycle lines the Markdown
    report lists among its refactoring suggestions, in their order and escaped by esc ("" for none; wishlist F25)"""
    items = "".join(f'        <li class="cycle">{esc(s["suggestion"])}</li>\n' for s in suggestions
                    if s.get("type") == "circular_dependency")
    return f"    <h2>Circular dependencies</h2>\n    <ul>\n{items}    </ul>\n" if items else ""


def names_file(suggestion: Dict, rel: str) -> bool:
    """Whether a refactoring suggestion names the file rel: a large file's or function's, or a file cycle through it"""
    return suggestion.get("file") == rel or (suggestion.get("kind") == "file" and rel in (suggestion.get("cycle") or ()))


class _CoreReport:
    """The report methods of CoreChecker: suggestions, import edges, cycles, visualisations and the dependency report"""

    def suggest_refactoring(self, project_map: Dict) -> List[Dict]:
        """Suggest refactoring targets. Each file and function is judged against its file's limits (size.overrides,
        SizeChecker.for_path); a suggestion for a file under an override carries its pattern (size_override)."""
        suggestions = []
        
        # Check large files, by the lines the file length check counts (an R document's chunks, _document_lines); a
        # generated file, whose length is not checked, gets no advice (the designer's answer 4.3 of 2026-11-29)
        for file_info in project_map.get("files", []):
            if file_info.get("generated"):
                continue
            sized, pattern = self.file_sizes.for_path(str(file_info.get("path", "")))
            max_file_lines = sized.max_file_lines
            lines = file_info.get("lines", 0)
            if lines > max_file_lines and is_r_document(str(file_info.get("path", ""))):
                lines = self._document_lines(str(file_info["path"]), lines)
            if lines > max_file_lines:
                suggestions.append({
                    "type": "large_file",
                    "file": file_info["path"],
                    "lines": lines,
                    "suggestion": (f"file exceeds {count_noun(max_file_lines, 'line')} "
                                   f"({count_noun(lines, 'line')}), {FILE_LIMIT_SUGGESTION}"),
                    **({"size_override": pattern} if pattern else {}),
                })
        
        # Check large functions file by file, as check_file measures each file: every long function of a name is
        # listed with its file, for the files of the families the function length check measures
        # (scanner.FUNCTION_LENGTH_FAMILIES). A leaf is judged by its lines, a container (a function that defines
        # nested functions) by its own lines and, when they are within the limit (or not recorded), by its lines in all;
        # each suggestion says its finding and ends with FUNCTION_LIMIT_SUGGESTION, one sentence for every form
        suggestions.extend(self._large_function_suggestions(project_map, self.file_sizes))
        # Each size suggestion carries the notes of the rules' settings not read, as a check result does (the
        # designer's answer 1c of 2026-12-07; config_not_read), in skipped_checks, last; none without such a note
        for item in suggestions if self.not_read_notes else ():
            add_not_read_notes(item.setdefault("skipped_checks", []), self.not_read_notes)
        
        # Check circular dependencies (file level and layer level), each with its length and the size of its group
        from .cycle_search import find_cycles_with_sizes
        for kind, cycles in (("file", self.detect_file_cycles_with_sizes(project_map)),
                             ("layer", find_cycles_with_sizes(self.dep_checker.layer_edges(project_map)))):
            suggestions.extend(_cycle_suggestion(kind, cycle, size) for cycle, size in cycles)
        # Each cycle carries the one note of the cuts of the edges it was found on (edge_notes), in skipped_checks
        for item in suggestions if self.edge_notes(project_map) else ():
            if item["type"] == "circular_dependency":
                item.setdefault("skipped_checks", []).extend(self.edge_notes(project_map))
        
        return suggestions

    def edge_notes(self, project_map: Dict) -> List[str]:
        """[The one note of every output that reads the dependency edges of project_map], when a cut leaves them short: a
        search through Rust glob uses stopped at its limit, a statement past its limit, a link not read
        (resolution.edge_cut, the one place that decides and says it); [] otherwise"""
        from .resolution import edge_cut_notes
        return edge_cut_notes(project_map, self.project_path)

    def _document_lines(self, rel: str, lines: int) -> int:
        """The lines of an R Markdown or Quarto document's R chunks, as the file length check counts them (decisions
        Addendum 8 (5), Addendum 13 (4)); the scan's count when the file cannot be read"""
        from .masking_r import r_chunk_text
        try:
            code = read_source_file(self.project_path, rel, "r")
        except (OSError, ValueError):
            return lines
        return len(r_chunk_text(code).splitlines())

    @staticmethod
    def _large_function_suggestions(project_map: Dict, size_checker) -> List[Dict]:
        """The large_function suggestions of suggest_refactoring, file by file, each function against the limit of its
        file (size_checker.for_path): one for each definition over the limit, a name a file defines more than once
        included (_definitions), as the function length check reports each one"""
        suggestions = []
        from .scanner import function_sizes_by_file
        entries = {str(entry.get("path", "")): entry
                   for entry in project_map.get("files") or [] if isinstance(entry, dict)}
        for path, func_name, lines, nested, own in function_sizes_by_file(project_map):
            sized, pattern = size_checker.for_path(str(path))
            entry = entries.get(path) or {}
            judged = (entry.get("function_definition_lines") or {}).get(func_name)
            # A function_definition_starts that is not a dict counts as absent, as _starts treats a malformed value
            starts = entry.get("function_definition_starts")
            starts = starts.get(func_name) if isinstance(starts, dict) else None
            for measured in _definitions(judged, starts, lines, nested, own):
                if measured[0] > sized.max_function_lines:
                    suggestions.append(_function_suggestion(path, func_name, measured, sized.max_function_lines,
                                                            pattern))
        return suggestions

    def file_import_edges(self, project_map: Dict) -> List[Tuple[str, str]]:
        """Import edges (importer, imported file) that resolve to project files, as project-relative POSIX paths. A Go
        import gives one edge to each non-test .go file of the package directory it names (through the Go modules of
        the scan results, or the go.mod files on disk when the scan results carry none), a Java or Kotlin import one
        edge to each file that declares what it names (through the package index of the scan results; see
        sync.ResolutionContext), a Rust use path the file the module index gives for the inline module it is written
        in, a C# using one edge to each file declaring a type the file references in the namespace it names, and a C#
        file one edge to each file its enclosing namespaces and its project's global usings give
        (sync.ImportResolver.implicit_targets), and a C++ include one edge to the file the project index gives it."""
        return self._file_import_edges(project_map, self._import_resolver(project_map))

    def _import_resolver(self, project_map: Dict):
        """The import resolver of scan results, over their resolution context (sync.ResolutionContext)"""
        from .sync import ImportResolver, ResolutionContext
        files = [normalize_rel_path(f.get("path", "")) for f in project_map.get("files", []) if isinstance(f, dict)]
        return ImportResolver([f for f in files if f],
                              context=ResolutionContext.from_project_map(project_map, self.project_path))

    @staticmethod
    def _file_import_edges(project_map: Dict, resolver) -> List[Tuple[str, str]]:
        from .sync import rust_import_scopes
        # Rust: the inline module each import is written in (import_scopes, by import index; "" at file level)
        scopes = rust_import_scopes(project_map)
        edges = []
        seen = set()
        for importer, imports in project_map.get("imports", {}).items():
            importer = normalize_rel_path(importer)
            held = scopes.get(importer)
            targets = [target for number, imp in enumerate(imports or [])
                       for target in resolver.resolve_targets(importer, imp,
                                                              None if held is None else held.get(number, ""))]
            for target in targets + resolver.implicit_targets(importer):
                if target != importer and (importer, target) not in seen:
                    seen.add((importer, target))
                    edges.append((importer, target))
        return edges
    
    def detect_file_cycles(self, project_map: Dict) -> List[List[str]]:
        """File-level circular dependencies (one shortest cycle per strongly connected component, without repeating
        the first node), detected on the full graph; a cycle that holds a pair of C++ files including each other
        only under exclusive #if conditions is not reported (cpp_projects.exclusive_include_pairs, R20), and another
        cycle of its component is when there is one (cpp_projects.cycles_without_exclusive_pairs); a Rust file's edge
        to the file that holds one of its own ancestor modules counts for no cycle (rust_cycles.ancestor_edges), nor
        does an edge that only test code makes (rust_cycles.edges_of_test_code)"""
        from .cpp_projects import cycles_without_exclusive_pairs
        return cycles_without_exclusive_pairs(*self._cycle_edges(project_map))

    def detect_file_cycles_with_sizes(self, project_map: Dict) -> List[Tuple[List[str], int]]:
        """The cycles of detect_file_cycles, in its order, each with the number of files of the strongly connected
        group it was taken from, in the graph the search ran on (the Rust edges that count for no cycle left out; a
        cycle reported in place of a C++ exclusive pair lies in the group of that pair; ruling R5)"""
        from .cpp_projects import cycles_without_exclusive_pairs
        from .cycle_search import group_sizes
        edges, pairs = self._cycle_edges(project_map)
        sizes = group_sizes(edges)
        return [(cycle, sizes.get(cycle[0], len(cycle))) for cycle in cycles_without_exclusive_pairs(edges, pairs)]

    def _cycle_edges(self, project_map: Dict) -> Tuple[List[Tuple[str, str]], set]:
        """(the file edges the cycle search runs on, the C++ exclusive pairs) of detect_file_cycles"""
        from .cpp_projects import exclusive_include_pairs
        from .rust_cycles import ancestor_edges, edges_of_test_code
        resolver = self._import_resolver(project_map)
        pairs = exclusive_include_pairs(project_map, resolver.resolve_targets)
        edges = self._file_import_edges(project_map, resolver)
        skipped = ancestor_edges(edges, resolver.context.rust_crates, project_map) | \
            edges_of_test_code(edges, resolver.context.rust_crates, project_map)
        return [edge for edge in edges if edge not in skipped], pairs
    
    def visualize_dependencies(self, project_map: Dict, 
                               title: str = "Project dependencies") -> str:
        """Build the dependency visualization"""
        visualizer = DependencyVisualizer()
        
        for file_info in project_map.get("files", []):
            file_path = normalize_rel_path(file_info.get("path", ""))
            layer = self.dep_checker.layer_of(file_path)
            visualizer.add_node(file_path, layer=layer, file=file_path)
        
        for source, target in self.file_import_edges(project_map):
            visualizer.add_edge(source, target)
        
        return with_diagram_notes(visualizer.generate_mermaid(title=title), self.edge_notes(project_map))
    
    def visualize_cycles(self, project_map: Dict) -> str:
        """Build the circular dependency visualization: file-level and layer-level cycles (layer nodes are marked with
        the "layer:" prefix)"""
        file_cycles = self.detect_file_cycles(project_map)
        layer_cycles = [[f"layer:{name}" for name in cycle] for cycle in self.dep_checker.detect_cycles(project_map)]
        labels = [f"File cycle {i + 1}" for i in range(len(file_cycles))] + \
                 [f"Layer cycle {i + 1}" for i in range(len(layer_cycles))]
        drawn = DependencyVisualizer().generate_cyclic_mermaid(file_cycles + layer_cycles, title="Circular dependencies",
                                                               cycle_labels=labels)
        return with_diagram_notes(drawn, self.edge_notes(project_map))
    
    def get_dependency_report(self, project_map: Dict, diagrams=None) -> Dict:
        """Build the dependency report: file_cycles holds file-level cycles, layer_cycles layer-level cycles,
        cycles both combined (files first), total_cycles = the sum of both counts, and warnings the warnings of the
        scan results, every one of them, then the one note of the cuts that leave the dependency edges short (edge_notes),
        which names some of the files and counts the rest; the whole of the cut is Headrace.edge_cut. diagrams names the
        diagrams
        drawn and returned (diagram_names: None, the default, for both of DEPENDENCY_DIAGRAMS, visualization, the whole
        project's, and cycle_visualization; one name, or a collection of names; ValueError for anything else); no other
        is drawn (rulings R2, RW13). With several project languages (the scan's project_languages), languages (the
        scan's counts per language) and subprojects (the number of sub-projects per family) follow"""
        diagrams = diagram_names(diagrams)
        file_cycles = self.detect_file_cycles(project_map)
        layer_cycles = self.dep_checker.detect_cycles(project_map)
        report = {
            # the scan's warnings, then the one note of the cuts of the edges the cycles were found on (edge_notes)
            "warnings": list(project_map.get("warnings", [])) + self.edge_notes(project_map),
            "total_files": len(project_map.get("files", {})),
            "total_imports": sum(len(imp) for imp in project_map.get("imports", {}).values()),
            "total_cycles": len(file_cycles) + len(layer_cycles),
            "file_cycles": file_cycles,
            "layer_cycles": layer_cycles,
            "cycles": file_cycles + layer_cycles,
        }
        if "visualization" in diagrams:
            report["visualization"] = self.visualize_dependencies(project_map)
        if "cycle_visualization" in diagrams:
            report["cycle_visualization"] = self.visualize_cycles(project_map)
        if len(project_map.get("project_languages") or ()) > 1:
            report["languages"] = dict(project_map.get("languages") or {})
            roots = (project_map.get("subprojects") or {}).get("roots") or {}
            report["subprojects"] = {family: len(entries) for family, entries in roots.items()}
            if project_map.get("language_marks") is not None:  # scan.detect_by_files true (answer 31)
                report["language_marks"] = dict(project_map["language_marks"])
        return report


def diagram_names(diagrams) -> Tuple[str, ...]:
    """The names of DEPENDENCY_DIAGRAMS that the diagrams argument of get_dependency_report gives: None for both, one
    name as a string, or a list, tuple, set or frozenset of names; ValueError naming the value and the known names for
    anything else (ruling RW13)"""
    if diagrams is None:
        return DEPENDENCY_DIAGRAMS
    names = (diagrams,) if isinstance(diagrams, str) else \
        tuple(diagrams) if isinstance(diagrams, (list, tuple, set, frozenset)) else None
    if names is None or any(name not in DEPENDENCY_DIAGRAMS for name in names):
        raise ValueError(f"diagrams {diagrams!r} is not a diagram name ({', '.join(DEPENDENCY_DIAGRAMS)}), a "
                         "collection of them, or None for both")
    return names


def suggestion_order_key(size_checker):
    """The sort key of the suggestions of the MCP tools (suggest_refactoring, analyze_architecture's issues): cycles
    first, worst first: by group_size, then length, both descending (rulings R7, RW12), then by lines over the file or function limit of the file
    (size_checker.for_path: its own under size.overrides; largest ratio first), ties by path (a stable sort keeps the
    order found after that)"""
    def key(item: Dict):
        if item.get("type") == "circular_dependency":
            return (0, -(item.get("group_size") or 0), -(item.get("length") or 0))
        sized = size_checker.for_path(str(item.get("file", "")))[0]
        limits = {"large_file": sized.max_file_lines, "large_function": sized.max_function_lines}
        limit = limits.get(item.get("type")) or 0
        ratio = (item.get("lines") or 0) / limit if limit > 0 else 0.0
        return (1, -ratio, str(item.get("file", "")))
    return key


def _cycle_suggestion(kind: str, cycle: List[str], group_size: int) -> Dict:
    """The circular_dependency suggestion of a file or layer cycle (kind) taken from a group of group_size files or
    layers: its length and group size, and a sentence that names a group larger than the cycle (rulings R5, R6)"""
    label = "file-level" if kind == "file" else "layer-level"
    text = f"{label} circular dependency detected: {' -> '.join(cycle + cycle[:1])}"
    text += group_sentence(kind, group_size, len(cycle))
    return {"type": "circular_dependency", "kind": kind, "cycle": cycle, "length": len(cycle),
            "group_size": group_size, "suggestion": text}


def group_sentence(kind: str, group_size: int, length: int) -> str:
    """The words that name a group of group_size files or layers (kind "file" or "layer") larger than its cycle of
    length, after the cycle ("" when the cycle is the whole group; rulings R5, R6)"""
    if group_size <= length:
        return ""
    return f" (one cycle of a group of {group_size} {'files' if kind == 'file' else 'layers'} that depend on each other)"


def _definitions(judged, starts, lines: int, nested: int, own) -> List[Tuple[int, int, object, Optional[int]]]:
    """(lines, nested functions, own lines, first line) of each definition of a function name in one file, in source
    order. judged lists the lines each definition is judged by (function_definition_lines) when the file defines the
    name more than once, and starts their first lines and that of the one described in full
    (function_definition_starts); the scan results describe only the longest one in full (lines, nested, own), so it
    keeps that description and each other one is given by its judged lines (a container's own lines), as a leaf.
    Without starts (scan results of an earlier format), the first definition judged as long as the longest is taken
    as the one described and no first line is known. Without judged, the name's one description"""
    if not isinstance(judged, list) or not judged:
        return [(lines, nested, own, None)]
    longest = own if nested and own is not None else lines
    lines_of = _starts(starts, len(judged))
    found, described = [], False
    for index, value in enumerate(judged):
        line = lines_of[0][index] if lines_of else None
        if not described and value == longest and (not lines_of or line == lines_of[1]):
            found.append((lines, nested, own, line))
            described = True
        elif isinstance(value, int):
            found.append((value, 0, value, line))
    return found


def _starts(starts, count: int) -> Optional[Tuple[List[int], int]]:
    """(first lines, first line of the definition described in full) of a function_definition_starts value that
    holds count first lines and names one of them as described, None otherwise"""
    if not isinstance(starts, dict) or not isinstance(starts.get("starts"), list):
        return None
    lines = starts["starts"]
    if len(lines) != count or starts.get("described") not in lines:
        return None
    return lines, starts["described"]


def _function_suggestion(path: str, func_name: str, measured, max_function_lines: int, pattern) -> Dict:
    """The large_function suggestion of one definition, measured as (lines, nested functions, own lines): what a leaf,
    a container whose own lines exceed the limit, or any other container exceeds, each followed by the sentence of a
    function over its limit (checkers.size.FUNCTION_LIMIT_SUGGESTION), as the finding gives it"""
    lines, nested, own, line = measured
    if own is not None and own > max_function_lines and nested:
        text = (f"function '{func_name}' has {count_noun(own, 'line')} of its own "
                f"({count_noun(lines, 'line')} in all, {count_noun(nested, 'nested function', plural='nested functions')}) and "
                f"exceeds {count_noun(max_function_lines, 'line')}, {FUNCTION_LIMIT_SUGGESTION}")
    elif nested:
        text = (f"container function '{func_name}' spans {count_noun(lines, 'line')} and defines "
                f"{count_noun(nested, 'nested function', plural='nested functions')}, {FUNCTION_LIMIT_SUGGESTION}")
    else:
        text = (f"function '{func_name}' exceeds {count_noun(max_function_lines, 'line')} "
                f"({count_noun(lines, 'line')}), {FUNCTION_LIMIT_SUGGESTION}")
    return {
        "type": "large_function",
        "function": func_name,
        "file": path,
        **({"line": line} if line is not None else {}),
        "lines": lines,
        "function_kind": "container" if nested else "leaf",
        "nested_functions": nested,
        "own_lines": own,
        "suggestion": text,
        **({"size_override": pattern} if pattern else {}),
    }
