"""
Layer graph inference - the layers headrace init and generate_rules propose from the import graph (design A7 of
2026-11-13, option 2: one-way pins over the top-level units below the source root)

The files are the scanned sources of the primary language family that are no tests, outside the sub-projects of other
families. The source root is found by descending from the project root while one child directory holds at least 80 %
of the files below the current one. Each subdirectory of the source root (followed down while it has no files of its
own and one subdirectory) is a candidate layer, and so are the root's own files together; where the source root holds
at least two sub-projects of that family, those sub-projects are the candidate layers in place of the directories
that hold them (layer_graph_units). The edges between them are
those the layer check itself reports: the dependency check runs once with provisional layers (one per unit, each
forbidding every other) over every scanned file a unit matches, test files included, so an import the check counts
and the scan graph does not (if TYPE_CHECKING:, import type) is an edge too. Layer X then forbids Y exactly when Y
imports X and X never imports Y: every dependency that is one-way today stays one-way, and the proposal starts with
no layer violation on the tree it was read from. Pairs that import each other both ways get no rule and are listed.
"""
from typing import Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from .language_table import read_by_ast
from .repository_files import FILE_KINDS, read_repository_file
from .source_decoding import read_source
from .visible import bounded_names, count_noun, verb_for
from .config_infer_sentences import (GRAPH_DECLINED_CLAUSE, NAMES_FORBID_NOTHING_COMMENT,  # noqa: F401  (moved there)
                                     NAMES_FORBID_NOTHING_NOTE, NAMES_FORBID_NOTHING_STEP, NAMES_KEPT_COMMENT,
                                     NAMES_KEPT_NOTE, NAMES_KEPT_STEP, kept_name_values, kept_names_comment,
                                     kept_names_step, name_values, replaced_name_values)
from .layer_graph_units import (ROOT_SHARE, Unit, _children, _matches_exactly,  # noqa: F401  (moved there)
                                SUBPROJECT_UNITS_CLAUSE, UNNAMED_ROOT_FILES_NOTE, UNNAMED_UNIT_NOTE, LeftOutNote,
                                LeftOutUnit, candidate_units, inference_files, source_root, unit_subprojects)

# The values of layers_from (generate_rules, headrace init --layers-from): the name inference and then, when it infers no
# layer, the graph inference (auto, the default); the name inference alone (names); the graph inference alone (graph)
LAYERS_FROM = ("auto", "names", "graph")
DEFAULT_LAYERS_FROM = "auto"
# The fewest files from which layers are proposed and the number of both-ways pairs a result lists (the share of the
# files a child directory must hold to become the source root, ROOT_SHARE, is layer_graph_units')
MIN_FILES = 20
BOTH_WAYS_SHOWN = 10

DECLINED_FEW_FILES = f"fewer than {MIN_FILES} source files"
DECLINED_FEW_UNITS = "fewer than two candidate layers below {root}"
DECLINED_NO_IMPORTS = "no candidate layer below {root} imports another"
DECLINED_BOTH_WAYS = "every pair of candidate layers below {root} that import each other does so both ways"

# The note of generate_rules with a proposal (ruling 12)
PROPOSAL_NOTE = ("the layers are a proposal inferred from the import graph below {root}{units}: each forbidden dependency is "
                 "the reverse of a one-way dependency the code has today; {pairs}; review them before "
                 "relying on them")
# The pointer the note of the name inference gains when it found no layer (layers_from names; rulings 12 and A7.10b)
NAMES_POINTER = ('; generate_rules with layers_from "graph" (headrace init --layers-from graph) proposes layers from the '
                 'import graph')
# The notes when no layer was inferred and the graph inference declined: in auto both facts (ruling A7.10b), in graph
# the graph's own
AUTO_DECLINED_NOTE = ("no layers were inferred: no directory carries a name the inference knows (such as views, "
                      "services, repositories, or models), and the import graph gives no proposal ({reason}), so the "
                      "layer dependency check stays off until layers are written in the rules file; the layer syntax "
                      "is in CONFIG.md, section 2 (Layers)")
GRAPH_DECLINED_NOTE = ("no layers were inferred: the import graph gives no proposal ({reason}), so the layer "
                       "dependency check stays off until layers are written in the rules file; the layer syntax is in "
                       "CONFIG.md, section 2 (Layers)")
# The reason clauses of init's no-layers comment and step when the graph inference declined (ruling 13, A7.10b)
AUTO_DECLINED_CLAUSE = ("no directory carries a name the inference knows, and the import graph gives no proposal: "
                        "{reason}")

# The comment line init writes for each set of proposed layers that depend on each other in a circle today (ruling T4
# (b) of 2026-11-15): its layers, and the dependency each rule among them keeps one-way (at most BOTH_WAYS_SHOWN)
CIRCLE_COMMENT = ("# {members} depend on each other in a circle today; each rule among them keeps the direction the "
                  "code has: {kept}")


def checked_layers_from(value) -> str:
    """value when it is one of LAYERS_FROM; ValueError otherwise (ruling A7.2)"""
    if isinstance(value, str) and value in LAYERS_FROM:
        return value
    raise ValueError(f"unknown layers_from '{value}' (one of: {', '.join(LAYERS_FROM)})")


class GraphProposal(NamedTuple):
    """The result of the graph inference: the proposed layers ([] when it declined), the source root (None when it was
    not reached), the pairs of layer names that import each other both ways (sorted), the decline reason, and the sets
    of layers that depend on each other in a circle while a rule keeps one of their dependencies one-way (circles);
    in auto, the names of the layers the directory names gave, none of which forbids anything, when the proposal
    takes their place (replaced_name_layers, ruling 8 of the init-proposals design); whether its units are the
    sub-projects below the root and differ from the directories' (subprojects, layer_graph_units.unit_subprojects;
    said by the comment and the note, not by the summary: the lead's ruling S3); and the directories below the root
    with files that are no candidate layer because no glob of the rules file can name them, each with why (unnamed,
    said by a note of generate_rules and init, unnamed_unit_notes: design K12, line G); declined_as, the reason's
    sentence before the root is put in (one of the DECLINED_* sentences), so that a note can name the root by its own
    output's rule (reason)"""
    layers: List[Dict]
    root: Optional[str] = None
    both_ways: Tuple[Tuple[str, str], ...] = ()
    declined: Optional[str] = None
    circles: Tuple[Tuple[str, ...], ...] = ()
    replaced_name_layers: Tuple[str, ...] = ()
    subprojects: bool = False
    unnamed: Tuple[LeftOutUnit, ...] = ()
    declined_as: Optional[str] = None

    def reason(self, shown=str) -> Optional[str]:
        """The decline reason with the source root through shown (declined itself for str, or when the reason was
        given whole); None when the inference did not decline"""
        if self.declined_as is None or self.root is None:
            return self.declined
        return self.declined_as.format(root=bounded_names([self.root], shown))

    def summary(self) -> Dict:
        """The layer_inference key of generate_rules: from, root, and both_ways (at most BOTH_WAYS_SHOWN pairs) with
        both_ways_count, circles when there is one (each a sorted list of layer names) and replaced_name_layers when
        the proposal takes the place of the names' layers, or declined with the reason (ruling 16: no weights, no
        sizes); generate_rules adds names_without_carve_out (config_infer)"""
        summary: Dict = {"from": "graph"}
        if self.root is not None:
            summary["root"] = self.root
        if self.declined is not None:
            summary["declined"] = self.declined
            return summary
        summary["both_ways"] = [list(pair) for pair in self.both_ways[:BOTH_WAYS_SHOWN]]
        summary["both_ways_count"] = len(self.both_ways)
        if self.circles:
            summary["circles"] = [list(members) for members in self.circles]
        if self.replaced_name_layers:
            summary["replaced_name_layers"] = list(self.replaced_name_layers)
        return summary


def pairs_text(count: int) -> str:
    """'<n> pairs import each other both ways and get no rule' (in the singular for one pair)"""
    return f"{count_noun(count, 'pair', 'imports')} each other both ways and {verb_for(count, 'gets')} no rule"


def units_clause(proposals: Sequence[GraphProposal]) -> str:
    """SUBPROJECT_UNITS_CLAUSE when one of proposals (the graph proposal made, if any) has sub-projects as its units,
    else "" (the clause of init's comment and of the note, the lead's ruling S3)"""
    return SUBPROJECT_UNITS_CLAUSE if any(proposal.subprojects for proposal in proposals) else ""


def unnamed_unit_notes(proposals: Sequence[GraphProposal], shown=None) -> List[str]:
    """UNNAMED_UNIT_NOTE for each directory a proposal of proposals (the graph proposal made, if any) left out as no
    candidate layer (GraphProposal.unnamed, with why), each the record layer_graph_units.LeftOutNote (design K12, line
    G: said, never dropped); with shown, the sentences with the names from the project written by shown"""
    notes = [LeftOutNote.made(UNNAMED_ROOT_FILES_NOTE, {"directory": left.directory}, {"why": left.why})
             if left.root_files  # the source root's own files (Unit.of_root_files, layer_graph_units.LeftOutUnit)
             else LeftOutNote.made(UNNAMED_UNIT_NOTE, {"directory": left.directory, "root": proposal.root},
                                   {"why": left.why})
             for proposal in proposals for left in proposal.unnamed]
    return notes if shown is None else [note.sentence(shown) for note in notes]


def layer_notes(rules: Dict, layers_from: str, names_note: str, nothing_named: bool,
                subprojects: bool = False, shown=str, proposals: Sequence[GraphProposal] = ()) -> List[str]:
    """The layer notes of generate_rules for rules (its result with layer_inference): the proposal note (ruling 12);
    when no layer was inferred, the decline note of graph, or of auto when no directory carries a name the inference
    knows (nothing_named; ruling A7.10b), else names_note, the note of the name inference, which gains the pointer to
    the graph inference in names when nothing_named; NAMES_KEPT_NOTE when the graph declined behind names' layers
    that forbid nothing (auto); [] when the layers come from the names or a template. The proposal note says
    SUBPROJECT_UNITS_CLAUSE when the proposal's units are sub-projects (subprojects). The source root of the proposal
    note and of a decline reason (GraphProposal.reason of the graph proposal made, proposals) through shown (design
    K12, line Q)"""
    inference = rules.get("layer_inference")
    reason = next((made.reason(shown) for made in proposals if made.declined is not None),
                  (inference or {}).get("declined"))
    if inference is not None and "declined" not in inference:
        names = replaced_name_values(inference)
        return [(NAMES_FORBID_NOTHING_NOTE.format(**names) if names else "") + PROPOSAL_NOTE.format(
            root=bounded_names([inference["root"]], shown), units=SUBPROJECT_UNITS_CLAUSE if subprojects else "",
            pairs=pairs_text(inference["both_ways_count"]))]
    if rules.get("layers"):
        names = kept_name_values(inference, rules["layers"])
        return [NAMES_KEPT_NOTE.format(reason=reason, **names)] if names else []
    if inference is not None and (layers_from == "graph" or nothing_named):
        template = GRAPH_DECLINED_NOTE if layers_from == "graph" else AUTO_DECLINED_NOTE
        return [template.format(reason=reason)]
    return [names_note + (NAMES_POINTER if layers_from == "names" and nothing_named else "")]


def inferred_layers(inference, layers_from: str, graph: Optional[Callable[[], GraphProposal]],
                    template_layers: bool) -> Tuple[List[Dict], Optional[GraphProposal]]:
    """The layers generate_rules writes for layers_from (checked_layers_from) and the graph proposal behind them (None
    when the graph inference did not run): the name inference of inference
    (a _ConfigInfer) in names and auto, the graph inference (graph(), a GraphProposal) in graph and in auto when no
    layer of the names forbids anything (ruling 8 of the init-proposals design: the proposal then names those layers
    in replaced_name_layers, and the names' layers stay, with the declined proposal, when the graph declines); never when a template writes its
    own layers (template_layers, ruling 14)"""
    layers = inference.infer_layers(gitignore=inference.gitignore) if layers_from != "graph" else []
    if (layers_from == "names" or template_layers or graph is None
            or any(layer["forbidden_dependencies"] for layer in layers)):
        return layers, None
    proposal = graph()
    if layers and proposal.declined is not None:
        return layers, proposal
    if layers:
        proposal = proposal._replace(replaced_name_layers=tuple(layer["name"] for layer in layers))
    return proposal.layers, proposal


# ---------- The inference ----------

def propose_layers(guard) -> GraphProposal:
    """The graph inference on a Headrace instance: one scan (its cached results) and one dependency-check pass"""
    with guard.scan_snapshot() as project_map:
        files, subprojects = inference_files(guard, project_map)
        if len(files) < MIN_FILES:
            return GraphProposal([], declined=DECLINED_FEW_FILES)
        root = source_root(files)
        own = unit_subprojects(guard, project_map, files, root)
        unnamed: List[LeftOutUnit] = []
        units = candidate_units(files, root, subprojects, own, unnamed)
        # said only where the sub-projects change the units (the lead's Q1: where they are today's, nothing changes)
        own = own and units != candidate_units(files, root, subprojects)
        said = tuple(unnamed)
        if len(units) < 2:
            return GraphProposal([], root, declined=DECLINED_FEW_UNITS.format(root=root), unnamed=said,
                                 declined_as=DECLINED_FEW_UNITS)
        edges = unit_edges(guard, units, project_map)
    if not edges:
        return GraphProposal([], root, declined=DECLINED_NO_IMPORTS.format(root=root), unnamed=said,
                             declined_as=DECLINED_NO_IMPORTS)
    layers, both_ways = one_way_layers(units, edges)
    if not any(layer["forbidden_dependencies"] for layer in layers):
        return GraphProposal([], root, both_ways, declined=DECLINED_BOTH_WAYS.format(root=root), unnamed=said,
                             declined_as=DECLINED_BOTH_WAYS)
    return GraphProposal(layers, root, both_ways, circles=layer_circles(layers, both_ways), subprojects=bool(own),
                         unnamed=said)


def layer_circles(layers: List[Dict], both_ways: Sequence[Tuple[str, str]]) -> Tuple[Tuple[str, ...], ...]:
    """The sets of layers (each sorted, in the order of their first layer) that depend on each other in a circle and
    hold a rule between two of them: the strongly connected sets of the dependencies the rules keep one-way (X forbids
    Y: Y imports X) together with the pairs of both_ways, which import each other both ways and have no rule"""
    imported: Dict[str, set] = {layer["name"]: set() for layer in layers}
    for layer in layers:
        for other in layer["forbidden_dependencies"]:
            imported[other].add(layer["name"])
    for a, b in both_ways:
        imported[a].add(b)
        imported[b].add(a)
    found = []
    for members in _strongly_connected(imported):
        inside = set(members)
        if len(members) > 1 and any(set(layer["forbidden_dependencies"]) & inside
                                    for layer in layers if layer["name"] in inside):
            found.append(tuple(sorted(members)))
    order = {layer["name"]: index for index, layer in enumerate(layers)}
    return tuple(sorted(found, key=lambda members: min(order[name] for name in members)))


def circles_comment(comment: Callable[..., str], inference: Optional[Dict], layers: Sequence[Dict]) -> str:
    """The lines of CIRCLE_COMMENT for the circles of the summary inference (generate_rules' layer_inference), written
    by comment (cli_init.rules_comment): per circle its layers, and each rule among them in the order of layers as
    "Y imports X (X forbids Y)", at most BOTH_WAYS_SHOWN, then "and <k> more"; "" without circles"""
    lines = []
    for members in (inference or {}).get("circles") or ():
        inside = set(members)
        kept = [f"{other} imports {layer['name']} ({layer['name']} forbids {other})" for layer in layers
                if layer["name"] in inside for other in layer.get("forbidden_dependencies") or () if other in inside]
        more = len(kept) - BOTH_WAYS_SHOWN
        lines.append(comment(CIRCLE_COMMENT, members=", ".join(members[:-1]) + " and " + members[-1],
                             kept=", ".join(kept[:BOTH_WAYS_SHOWN]) + (f", and {more} more" if more > 0 else "")))
    return "".join(lines)


def unit_edges(guard, units: Sequence[Unit], project_map: Dict) -> Dict[Tuple[str, str], int]:
    """Ruling 7: (importer unit, imported unit) -> the number of layer violations the dependency check reports with
    provisional layers (one per unit, each forbidding every other, the <root>/* unit last) over every scanned file a
    unit matches, test files included, read as check_file reads them"""
    from .checkers.base import decode_python_source, parse_python, strip_bom
    from .languages import is_minified_js
    from .checkers.package_names import check_operation
    ids = {f"u{index}": unit.name for index, unit in enumerate(units)}
    ordered = sorted(enumerate(units), key=lambda item: item[1].of_root_files())
    provisional = [{"name": f"u{index}", "pattern": unit.pattern,
                    "forbidden_dependencies": [other for other in ids if other != f"u{index}"]}
                   for index, unit in ordered]
    core = _provisional_core(guard, provisional)
    edges: Dict[Tuple[str, str], int] = {}
    paths = [entry.get("path") for entry in project_map.get("files") or () if isinstance(entry, dict)]
    core.hold_disk_signature(True)
    try:
        with check_operation():
            for rel in paths:
                language = core.language_of(rel) if rel else None
                if language is None or is_minified_js(rel) or core.dep_checker.layer_of(rel) == "unknown":
                    continue
                try:
                    data = read_repository_file(guard.project_path, rel, FILE_KINDS["source"]).raise_for_refusal()
                except (OSError, ValueError):
                    continue
                tree = None
                if read_by_ast(language):
                    code, error = decode_python_source(data, rel)
                    if error is not None:
                        continue
                    tree, error = parse_python(strip_bom(code), rel)
                    if error is not None:
                        continue
                    code = strip_bom(code)
                else:
                    source = read_source(data, language, rel)
                    if source.problem is not None:  # cannot be decoded as its language reads it: a parse_error
                        continue
                    code = strip_bom(source.text)
                for violation in core.checker_for(rel).check(rel, code, project_map, tree=tree):
                    pair = _layer_pair(violation.message, ids)
                    if pair is not None:
                        edges[pair] = edges.get(pair, 0) + 1
    finally:
        core.hold_disk_signature(False)
    return edges


def _provisional_core(guard, layers: List[Dict]):
    """A CoreChecker of guard's project, languages and rules with layers in place of the rules' layers (the class of
    guard's own checker, so this module imports no core module: config_infer imports it)"""
    return type(guard._checker)(guard.project_path, guard.language, {**guard.config, "layers": layers},
                       gitignore=guard.gitignore_index, languages=guard.languages, cpp_roots=guard.cpp_roots,
                       reach_language=guard._checker.reach_language)


def _layer_pair(message: str, ids: Dict[str, str]) -> Optional[Tuple[str, str]]:
    """(importer unit, imported unit) of a violation message of the provisional layers; None for another message"""
    prefix = "dependency from the '"
    if not message.startswith(prefix):
        return None
    importer, _, rest = message[len(prefix):].partition("' layer on the '")
    imported = rest.partition("' layer is forbidden")[0]
    if importer in ids and imported in ids:
        return ids[importer], ids[imported]
    return None


def one_way_layers(units: Sequence[Unit], edges: Dict[Tuple[str, str], int]
                   ) -> Tuple[List[Dict], Tuple[Tuple[str, str], ...]]:
    """Rulings 8 and 9: the layer entries in topological order of the units' condensation (importers first, sinks
    last, ties by name, the <root>/* unit last), each forbidding the sorted names Y with an edge Y->X and none X->Y;
    and the sorted pairs that import each other both ways"""
    importers: Dict[str, set] = {unit.name: set() for unit in units}
    imported: Dict[str, set] = {unit.name: set() for unit in units}
    for (a, b) in edges:
        if a != b:
            imported[a].add(b)
            importers[b].add(a)
    both_ways = tuple(sorted((a, b) for a in imported for b in imported[a] if a < b and a in imported[b]))
    rest = [unit for unit in units if unit.of_root_files()]
    order = [name for name in _topological(imported) if name not in {unit.name for unit in rest}]
    order += [unit.name for unit in rest]
    patterns = {unit.name: unit.pattern for unit in units}
    layers = [{"name": name, "pattern": patterns[name],
               "forbidden_dependencies": sorted(y for y in importers[name] if y not in imported[name])}
              for name in order]
    return layers, both_ways


def _topological(imported: Dict[str, set]) -> List[str]:
    """The names of imported (name -> the names it imports) in topological order of its strongly connected sets,
    importers first and sinks last, the members of a set and the sets that are ready together by name"""
    components = _strongly_connected(imported)
    component_of = {name: index for index, members in enumerate(components) for name in members}
    waiting = {index: set() for index in range(len(components))}
    for name, targets in imported.items():
        for target in targets:
            if component_of[target] != component_of[name]:
                waiting[component_of[target]].add(component_of[name])
    order: List[str] = []
    done: set = set()
    while len(done) < len(components):
        ready = [index for index in waiting if index not in done and waiting[index] <= done]
        index = min(ready, key=lambda i: min(components[i]))
        done.add(index)
        order.extend(sorted(components[index]))
    return order


def _strongly_connected(imported: Dict[str, set]) -> List[List[str]]:
    """The strongly connected sets of the graph imported (visualization.CycleDetector's Tarjan), single nodes included"""
    from .visualization import CycleDetector
    detector = CycleDetector()
    detector.graph = {name: set(targets) for name, targets in imported.items()}
    components = [sorted(members) for members in detector.get_strongly_connected_components()]
    inside = {name for members in components for name in members}
    return components + [[name] for name in sorted(imported) if name not in inside]
