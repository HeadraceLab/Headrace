"""
Guard analysis - the scanning and analysis of the Headrace class: the scan, refactoring suggestions, generated rules,
the dependency report, cycles and diagrams, and the benchmark (docs/API.md, "Scanning and analysis")

The methods are those of Headrace (guard.py), which lists _HeadraceAnalysis among its bases; they are moved here
unchanged, and every attribute they read is set in Headrace.__init__.
"""

import os
from typing import Dict, List, Optional, Tuple, Union

from .layer_graph_infer import DEFAULT_LAYERS_FROM
from .core_road import road  # one call of the API: operation, the opinion's budget, the notes
from .benchmark import BenchmarkSuite, benchmark_guard


class _HeadraceAnalysis:
    """The scanning and analysis of Headrace (docs/API.md, "Scanning and analysis"): a mixin of guard.Headrace"""

    def get_supported_extensions(self) -> List[str]:
        return self._scanner.get_supported_extensions()

    @property
    def language_marks(self):
        """language -> "named" or "detected" with scan.detect_by_files true (the designer's answer 31), None with it
        off; read from the detection, without a scan"""
        return self._scanner.language_marks

    def scan_project(self) -> Dict:
        with road():  # one call of the API (core_road)
            # Inside a scan snapshot, its scan results: the tree is not walked again (ruling RV10)
            result = self._snapshot if self._snapshot is not None else self._scanner.scan()
            if self._auto_sync_enabled and self._sync_manager:
                # Sync straight from this scan's result; calling auto_sync would run scan_project again and recurse
                try:
                    synced = self._sync_manager.scanned(self, result)  # asks the second opinion first (M1)
                    if not synced.success:  # said, never a silent pass (IT-3 round 2)
                        from .utils import write_log
                        write_log(f"auto sync failed: {synced.message}", "warning")
                except Exception as e:
                    from .utils import write_log
                    write_log(f"auto sync failed: {e}", "warning")
            return result

    def scan_incremental(self, force: bool = False) -> Dict:
        """Run an incremental scan and refresh the project's AST topology cache"""
        return self._scanner.scan(incremental=True)

    def suggest_refactoring(self) -> List[Dict]:
        """The refactoring suggestions of the scan results: the large files and functions of the files the checks
        cover (an exempt file, under exemptions or enforcement.ignore_patterns, gets none; Headrace.left_out_of_checks
        counts them), and the cycles, which keep every file of the graph. The notes of the rules' settings that are not
        read are on Headrace.not_read_notes (each size suggestion carries them in skipped_checks too, when there are any;
        the list itself carries no note, with no suggestion either)"""
        exempt = self._checker.exempt_kind
        with road():  # one call of the API (core_road)
            return [item for item in self._checker.suggest_refactoring(self.project_map)
                    if item.get("type") == "circular_dependency" or exempt(str(item.get("file", ""))) is None]

    def generate_rules(self, template: Optional[str] = None, layers_from: str = DEFAULT_LAYERS_FROM,
                       proposals: bool = True) -> Dict:
        """The rules inferred from the project; with template (a name of RuleUI.TEMPLATES), the template's rules
        written over them, naming as inferred (ValueError for an unknown name); a language's standard template in a
        project of several families, or of a family the project names alone, gives its family's rules in full under
        languages instead, and is refused (ValueError) when its family is none of the project's
        (config_infer_families.checked_template). layers_from (layer_graph_infer.
        LAYERS_FROM; ValueError for another value): the layers from the directory names (names), from the import graph
        (graph: layer_graph_infer.propose_layers, summarized in the layer_inference key), or from the directory names when
        one of the layers they give forbids another, else a proposal from the import graph (auto; DEFAULT_LAYERS_FROM). notes, the last key, lists what the
        caller should know about the result: the note of layer_graph_infer.layer_notes (the proposal note for a
        graph proposal; when the rules hold no layer, the decline note of the graph inference, or
        config_infer.NO_LAYERS_INFERRED_NOTE (decision D4 of 2026-11-12; with a pointer to the graph in names), or
        layer_subprojects.LEFT_OUT_NO_LAYERS_NOTE naming the layer directories found when the inference left out every
        one (rework RN1), or config_infer.UNNAMED_NO_LAYERS_NOTE (no_layers_note) when a layer directory found is one
        no glob of the rules file can name; nothing for layers from the names or a template), then one note per layer
        directory or unit of the import graph left out (config_infer.unnamed_layer_notes,
        layer_graph_infer.unnamed_unit_notes), each a layer_graph_units.LeftOutNote (a str that carries its record:
        the names from the project and the template), followed by the notes of the
        naming.override_bases it proposes (config_override_bases.propose_override_bases, ruling A9.15). languages
        (before notes) holds the size limits of each family the project holds (config_size_block, design D: the
        built-in values, a family's written values over them, none of a key the shared size writes), and in a project
        of several language families the rules of each family that differ from its built-in defaults
        (config_infer_families.family_rules_to_write); size holds range_percent beside what the rules write. With
        proposals (the default), the path proposals of config_proposals: the overrides entries for test files with a
        size finding and the exemptions for vendored files with a finding, each written only when
        needed, with a rules file only for a key it leaves unwritten; proposals (before notes, only when a proposal is
        made) lists them, and notes gains one sentence per proposal"""
        return generated_rules(self, template, layers_from, proposals=proposals)

    def visualize(self, chart_type: str = "dependencies", title: str = "Dependencies") -> str:
        if chart_type == "cycles":
            return self._checker.visualize_cycles(self.project_map)
        elif chart_type == "dep_graph":
            # Use this instance's own language and cached scan result (no language re-detection, no rescan)
            from .dep_graph import visualize_project_deps
            return visualize_project_deps(str(self.project_path), project_map=self.project_map, language=self.language,
                                          gitignore=self._gitignore)
        return self._checker.visualize_dependencies(self.project_map, title)

    def get_dependency_report(self, diagrams=None) -> Dict:
        """The dependency report (CoreChecker.get_dependency_report): diagrams names the diagrams drawn and returned:
        None (the default) for both of core_report.DEPENDENCY_DIAGRAMS, one name, or a collection of names (() for
        none); ValueError for anything else"""
        return self._checker.get_dependency_report(self.project_map, diagrams=diagrams)

    def unread_files(self, path: Union[str, os.PathLike] = ".") -> List[str]:
        """The source files under path (a path in the project, "." for the whole project; project-relative POSIX
        paths, sorted) that the scan walked past because no language of the project reads them: files whose extension
        is a source extension (source_extensions.SOURCE_EXTENSIONS) and none of the project's. Listed by the walk of
        the scan itself, which reading project_map makes (or by the walk of the scan snapshot); files ignored by
        .gitignore, outside the scope or under a skipped directory are not listed (follow-up ruling S1);
        source_extensions.unread_sources counts them"""
        from .unsearchable import within_or_refused
        from .utils import to_project_relpath
        within_or_refused(self.project_path, os.fspath(path))  # cannot be told: the state, alike (round 2, H1)
        base = to_project_relpath(self.project_path, os.fspath(path).replace("\\", "/"))
        self.project_map  # noqa: B018  (the read lists the tree, which lists these files)
        prefix = base + "/"
        return [rel for rel in self._scanner.unread_files if base == "." or rel == base or rel.startswith(prefix)]

    @property
    def _walked_links(self):
        """What the walk of the listing project_map answers from did not enter (source_links.WalkedLinks): inside
        scan_snapshot that of the walk the snapshot was taken by, with no walk of its own (one walk per command);
        outside, project_map is read first, whose freshness check lists the tree, and the record is that listing's
        (round 2, H1)"""
        if self._snapshot is not None:
            return self._snapshot_walk
        self._scanner.project_map  # noqa: B018  (the read lists the tree and rebuilds the warnings when it changed)
        return self._scanner._scanner.walked_links

    def links_not_entered(self, path: Union[str, os.PathLike] = "."):
        """The symbolic links under path (a path in the project, "." for the whole project) that the walk of the scan
        did not enter and counts (source_links.LinkNotEntered: a link to a directory, or one that leads nowhere;
        counted unless the scan enters its target, source_links.link_counted), in the order of their paths, without
        those under a directory the scan does not enter, ignored by .gitignore or outside the scope
        (scan_links.scanned_links); listed by the walk of the scan itself, as unread_files is (queue row AZ14-2): the
        walk of the listing project_map answers from (Headrace._walked_links: inside scan_snapshot the snapshot's own,
        outside a listing at the time of the answer, round 2, H1)"""
        from .scan_links import scanned_links
        from .unsearchable import within_or_refused
        from .utils import to_project_relpath
        within_or_refused(self.project_path, os.fspath(path))  # cannot be told: the state, alike (as unread_files)
        base = to_project_relpath(self.project_path, os.fspath(path).replace("\\", "/"))
        return scanned_links(self._scanner._scanner, base, self._walked_links)

    def directories_not_entered(self, path: Union[str, os.PathLike] = "."):
        """The reasons (source_walk.skip_reason, result_notes.Cut: covers the directory, source the file) of the
        directories at or under path (a path in the project, "." for the whole project) that the walk of the scan did
        not enter because a file switched them off (a marker inside, a build file beside), in the order of their paths,
        without those outside the scope (scan_links.switched_off_directories); from the walk of the listing
        project_map answers from, as links_not_entered (design K5, line L1)"""
        from .scan_links import switched_off_directories
        from .unsearchable import within_or_refused
        from .utils import to_project_relpath
        within_or_refused(self.project_path, os.fspath(path))
        base = to_project_relpath(self.project_path, os.fspath(path).replace("\\", "/"))
        return switched_off_directories(self._scanner._scanner, base, self._walked_links)

    @property
    def edge_notes(self) -> List[str]:
        """[The one note of the cuts that leave the dependency edges of the project short] (CoreChecker.edge_notes; [] when
        every edge is whole), which names some of the files cut and counts the rest; edge_cut gives every one. The outputs whose lists or diagrams read the edges
        (dependency_cycles, suggest_refactoring, the diagrams) are said to be cut here, besides in their own notes"""
        return self._checker.edge_notes(self.project_map)

    @property
    def edge_cut(self) -> Optional[Dict]:
        """The whole of the cut that leaves the dependency edges of the project short, for a program
        (resolution.edge_cut_value: the record, files, every cut file, and records, one per recorded cut with its file, line,
        rule and limit), as report --format json gives it under edges_cut; None when every edge is whole"""
        from .resolution import edge_cut_value
        return edge_cut_value(self.project_map, self._checker.project_path)

    def dependency_cycles(self) -> List[List[str]]:
        """The cycles of get_dependency_report: the file cycles (file paths), then the layer cycles (layer names); a
        cut of the edges they are found on is said by edge_notes"""
        project_map = self.project_map
        return self._checker.detect_file_cycles(project_map) + self._checker.dep_checker.detect_cycles(project_map)

    def dependency_diagram(self, title: str, path: Union[str, os.PathLike] = ".",
                           max_nodes: Optional[int] = None) -> Tuple[str, str, int, int, int]:
        """visualization.dependency_diagram of the project's files and import edges: (Mermaid text, granularity, depth
        counted from path, number of files of the diagram, number left out); path is a path in the project, relative to its root or absolute
        ("." for the whole project; PathOutsideProject for one outside it, utils.MissingPath, a ValueError, for one that
        does not exist, utils.UncoveredPath, a ValueError, for an existing one the scan does not cover), max_nodes defaults to
        visualization.DIAGRAM_MAX_NODES (ValueError below 1)"""
        from .checkers.base import normalize_rel_path
        from .utils import covered_project_relpath, existing_project_relpath
        from .visualization import DIAGRAM_MAX_NODES, dependency_diagram
        from .unsearchable import within_or_refused
        within_or_refused(self.project_path, os.fspath(path))  # cannot be told: the state, alike (round 2, H1)
        path = existing_project_relpath(self.project_path, os.fspath(path).replace("\\", "/"))
        if max_nodes is not None and max_nodes < 1:
            raise ValueError(f"max_nodes must be at least 1, got {max_nodes}")
        project_map = self.project_map
        files = [normalize_rel_path(entry.get("path", "")) for entry in project_map.get("files", [])
                 if isinstance(entry, dict)]
        # An existing path with no scanned file at or under it has a text of its own (follow-up ruling S4)
        path = covered_project_relpath(self.project_path, path, files)
        from .visualization import with_diagram_notes
        drawn = dependency_diagram(files, self._checker.file_import_edges(project_map),
                                   self._checker.dep_checker.layer_of, title, path,
                                   DIAGRAM_MAX_NODES if max_nodes is None else max_nodes)
        return (with_diagram_notes(drawn[0], self._checker.edge_notes(project_map)),) + tuple(drawn[1:])

    def benchmark(self, iterations: int = 5) -> BenchmarkSuite:
        return benchmark_guard(self, [], iterations)

    # Backward-compatible aliases
    def visualize_dependencies(self, title: str = "Project dependencies") -> str:
        return self.visualize("dependencies", title)

    def visualize_cycles(self) -> str:
        return self.visualize("cycles")


def generated_rules(guard, template: Optional[str], layers_from: str, named=None, proposals: bool = True,
                    records: Optional[List] = None, graphs: Optional[List] = None, beside_files=(),
                    shown=str) -> Dict:
    """Headrace.generate_rules with what the project names for the refusal of a language's standard template
    (config_infer_families.NamedLanguages; None for the guard's own): headrace init passes the language key of the
    rules file it keeps (the lead's ruling Q35). records, a list, receives the proposals made
    (config_proposals.Proposal), for the comments and lines of headrace init; graphs, a list, the graph proposal made
    (layer_graph_infer.GraphProposal, none when the graph inference did not run), for init's comment. While the rules file cannot be loaded no
    proposal is made (no key of the file can be known as held), and the notes end with the words of its finding.
    beside_files: the families whose family file is a source of their rules beside those the guard reads (init's guard
    reads no rules file: the family files on disk), whose size limits the block leaves out (config_size_block).
    A layer directory or a unit of the import graph left out because no glob can name it is said by a note that is
    its record (layer_graph_units.LeftOutNote), which init prints in its own escape. shown writes a name of the
    repository in a note: str (the API, init), visible.repository_name (the MCP tool; K12, line Q)"""
    from .config_infer import NO_LAYERS_INFERRED_NOTE, no_layers_note
    from .config_override_bases import propose_override_bases
    from .layer_subprojects import LEFT_OUT_NO_LAYERS_NOTE, left_out_directories
    from .layer_graph_infer import layer_notes, propose_layers, unnamed_unit_notes
    from .config_infer import unnamed_layer_notes
    from .config_infer_families import family_rules_to_write, template_placement, undecided_notes
    # the families written per family (D3; Q11, Q12; Q35) and where a language's template goes
    scanned, shared, pinned = template_placement(guard, template, named)
    made: List = []  # the graph proposal: its units may be sub-projects, which the note and init's comment say
    rules = guard._config_manager.generate_rules(template=shared, layers_from=layers_from,
                                                 graph=lambda: made.append(propose_layers(guard)) or made[-1])
    graphs is not None and graphs.extend(made)
    # naming.override_bases from the frameworks the Python files import, with one note per pattern (ruling A9.15)
    override_notes = propose_override_bases(guard._config_manager, rules["naming"], shown)
    # The rules of each family that differ from its built-in defaults, in a project of several (step D3)
    languages = family_rules_to_write(guard._config_manager, scanned, pinned, rules)
    if languages:
        rules["languages"] = languages
    # The size limits of each family the project holds, written by the one builder (design D)
    from .config_size_block import NO_LANGUAGE_NOTE, block_families, placed_block, writes_a_limit
    from .rule_ui import RuleUI
    written = next((item.config for item in RuleUI.TEMPLATES if item.name == shared), {})  # a preset states its limits
    rules = placed_block(rules, guard.config, block_families(scanned), written.get("size"),
                         set(guard._config_manager.family_files_replacing()) | set(beside_files))[0]
    left_out = left_out_directories(guard._config_manager.layers_left_out, shown)
    unnamed = guard._config_manager.layers_unnamed  # layer directories no glob can name: found, so not "nothing named"
    reason = next((made.reason(shown) for made in made if made.declined is not None), None)  # its root by shown
    names_note = no_layers_note(guard._config_manager.layers_left_out, unnamed, rules.get("layer_inference"),
                                layers_from, shown, reason) or (
        LEFT_OUT_NO_LAYERS_NOTE.format(directories=left_out) if left_out else NO_LAYERS_INFERRED_NOTE)
    from .core_rules_file import all_unloaded, finding, rules_unloaded_of_guard
    unloaded = rules_unloaded_of_guard(guard)  # no key of the file can be known as held: nothing proposed (the lead's G7)
    read_edges: List[str] = []  # the note of a cut of the edges the path proposals' measurement read
    found = _path_proposals(guard, rules, template, read_edges, shown) if proposals and unloaded is None else []
    if found:
        from .config_proposals import placed
        rules = placed(rules, found)
    skipped: List[str] = []  # the names lists a section that is not a mapping holds (class C)
    found += _names_proposals(guard, rules, scanned, skipped, shown) if proposals and unloaded is None else []
    if found:
        rules["proposals"] = [item.report() for item in found]
    records is not None and records.extend(found)
    from .config_proposals import proposal_sentence
    rules["notes"] = layer_notes(rules, layers_from, names_note, not left_out and not unnamed,
                                 any(made.subprojects for made in made), shown, made) + _said(unnamed_layer_notes(
        unnamed, rules.get("layers") or (), repository_layers=_graph_written(rules, made)) + unnamed_unit_notes(made),
        shown) + override_notes + (
        undecided_notes(scanned, template)) + [proposal_sentence(item, shown) for item in found] + skipped + (
        # the layers the import graph gave and the path proposals (vendored by directory) read the edges: a cut of
        # them is said (edge_note; H2 of 2026-12-12), once where the two scans are cut alike; the proposals'
        # from their own measurement's scan
        list(dict.fromkeys((edge_note(guard, shown) if made else []) + read_edges))) + (
        [finding(each, shown).message for each in all_unloaded(guard)]) + (
        [NO_LANGUAGE_NOTE] if not block_families(scanned) and not writes_a_limit(rules) else [])  # each of its two
    # facts only where true: no source file of a project language found, and no size limit in the answer (the third
    # look's M1; the second look's M3)
    return rules


def _graph_written(rules: Dict, made: List) -> bool:
    """Whether the layers of rules are the import graph's proposal (made), each named after a directory of the
    repository, rather than the name inference's own (the look's k12q-1)"""
    return any(proposal.layers and proposal.layers == rules.get("layers") for proposal in made)


def edge_note(guard, shown=None) -> List[str]:
    """Headrace.edge_notes of guard, as the command line, the MCP tools and generate_rules say it (resolution.edge_cut_notes),
    each name of the repository through shown when it is given (the look's k12q-x1)"""
    from .resolution import edge_cut_notes
    return edge_cut_notes(guard.project_map, guard._checker.project_path, shown=shown)


def _said(notes: List, shown) -> List:
    """The records of notes (layer_graph_units.LeftOutNote) as they are for str (init writes each by its own rule), else
    each sentence with the names written by shown (the MCP tool: design K12, line Q)"""
    return list(notes) if shown is str else [note.sentence(shown) for note in notes]


def _names_proposals(guard, rules: Dict, scanned, skipped: List[str], shown=str) -> List:
    """config_proposal_names.propose_names for guard's project, measured under rules (the path proposals placed, N3),
    each list placed into rules (in place); skipped receives the sentence of each list a section that is not a mapping
    holds (class C), the rules file it names through shown"""
    from .config_infer_families import families_of
    from .config_proposal_names import placed_names, propose_names
    written = {key: value for key, value in rules.items() if key not in ("layer_inference", "notes", "proposals")}
    found = propose_names(guard, written, list(families_of(scanned)), skipped, shown)
    placed_names(rules, found)
    return found


def _path_proposals(guard, rules: Dict, template: Optional[str] = None, edge_notes: Optional[List[str]] = None,
                    shown=str) -> List:
    """config_proposals.propose for guard's project, with the candidates of template (RuleTemplate.candidates: none
    for no template or one without); without a rules file measured under rules (the rules being written, the
    families' under languages) held in memory (config.rules_in_memory, the lead's ruling L4); edge_notes receives the
    note of a cut of the edges the measurement read (config_proposals.propose), its names through shown"""
    from .config import rules_in_memory
    from .config_proposals import propose
    from .rule_ui import RuleUI
    used = next((item for item in RuleUI.TEMPLATES if item.name == template), None)

    def measuring():
        written = {key: value for key, value in rules.items() if key not in ("layer_inference", "notes")}
        with rules_in_memory(written):
            return type(guard)(str(guard.project_path))
    return propose(guard, measuring, template or "", used.candidates if used is not None else (), edge_notes,
                   shown=shown)
