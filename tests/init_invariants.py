"""The invariants of what `headrace init` infers, over generated project shapes (systemic-guards plan of 2026-11-30,
guard 4; first used by the stream carve-out). A branch that changes init's inference calls the invariants with "what
main infers" and "what the head infers" for each project of the grid; the next streams add their shapes and
invariants beside these.

- The grid (grid()): every language family of proposal_projects.FAMILIES (their marker files and their way of writing
  a source file, so that a family is described once) times the layer shapes of LAYER_SHAPES (no nesting; nested
  directories of one layer; another layer one level and several levels deep, and two in one directory; a containing
  directory with no file of its own; names nested both ways, and in a circle through three layers; a directory left
  out by the both-ways rule inside a containing one; a second source root nesting the same way and the other way),
  and the C++ shapes of CPP_SHAPES (include/ trees whose mirrored include/**/<dir>/** patterns nest the other way;
  carve-outs that are safe for every header, SAFE_CARVE_OUTS; a second include root below lib/), and the C++ shapes
  generated() makes (one to three containing directories, each with one or two inner directories, each with or
  without its headers below include/). proposal_projects' own descriptions (sets of parts that give size findings)
  do not describe directory trees, so the layer shapes live here and reuse its families.
- What a project infers (inferred()): the layers of generate_rules(layers_from="names") and whether
  generate_rules(layers_from="auto") consults the import graph (its layer_inference key), with the program on the
  search path.
- The names proposal (stream init-names): its mixed projects and invariant live in tests/init_invariants_names.py
  beside this module (the size of this file).
- The invariants (functions over two such records and the project's files):
  1. layers_changed: no file that has a layer under main's layers has another layer, or none; a file that had none
     may gain the layer of a pattern main does not write (the files: the project's and probes(): one in each layer
     directory and each layer name below it, and for C++ a header in each pair and triple of names nested below
     include/, the names of the table's NAMES and those of the patterns of either side);
  2. auto_choice_changed: auto consults the graph exactly where main's does;
  3. untrue_layer_sentences (init_texts()): every sentence init writes into the rules file or prints, and every note
     of generate_rules, about layers is true of the layers it speaks of, written or not (the names' layers with the
     carve-out, the head's --layers-from names, or without it, main's record);
  and, for the generated shapes, carve_outs_not_made: the carve-out is made wherever invariant 1 allows it, and
  where it is not the reason is one the ruling names;
  4. other_family_files_in_layers, over the sub-project shapes of subproject_shapes() (the reach family's sub-projects
     with another family's sub-project inside one of them, inside two, beside them, or apart; stream subproject-units):
     no file of another family's sub-project is in a layer the import graph proposes (no main record: it holds on
     main, which makes no sub-project units).

"What main infers" is the program BEFORE the carve-out: the records in init_invariants_main.json beside this file,
one table per environment (with and without the tree-sitter extra), were written from main b8ddefe3 (a `git archive`
of it; 2281bc47 and 89d5a5b6 give the same bytes) by running this module with that program on the search path:

    PYTHONPATH=<a git archive of b8ddefe3>/src:<this checkout>/tests <python of each environment> \\
        tests/init_invariants.py tests/init_invariants_main.json

Main carves out since 1d045ef5, so the file is never written from a later main: that would compare the head with
itself. It changes only with an announcement (a shape added to the grid, written from b8ddefe3 as above);
test_init_invariants_frozen_record_covers_the_grid says when it lacks a project. Not a test module: the tests import
it.
"""
import itertools
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from proposal_projects import FAMILIES, write

FROZEN = Path(__file__).parent / "init_invariants_main.json"
# The layer names the probes use: one of each layer, the other names of the table, and the C++ names
NAMES = ("views", "services", "repositories", "models", "gui", "controllers", "ui", "core", "api", "web", "app",
         "engine")
# A directory of a shape that starts with this lies below a second source root (lib/ before the family's root)
SECOND = "~/"
# Where a family's layer directories lie, and the file suffix of its sources (from its own file)
_ROOTS = {"python": "", "go": "", "js": "src/", "jvm": "src/main/java/shop/", "rust": "src/", "php": "src/",
          "csharp": "src/Shop/", "swift": "Sources/Shop/", "cpp": "src/", "r": "R/"}
# A shape: the directories that hold one source file each, below the family's root
LAYER_SHAPES: Dict[str, Tuple[str, ...]] = {
    "no-nesting": ("views", "services", "models"),
    "same-layer": ("views", "views/admin/views", "services"),
    "one-level": ("app/views", "app/views/explore/models", "app/services"),
    "several-levels": ("ui", "ui/services", "ui/services/models"),
    "two-inner": ("web/views", "web/views/services", "web/views/models"),
    "no-own-file": ("app/views/explore/models", "app/services"),
    "both-ways": ("a/views", "a/views/models", "b/models", "b/models/views"),
    "circle": ("a/views", "a/views/services", "b/services", "b/services/models", "c/models", "c/models/views"),
    "both-ways-inside": ("views", "views/models", "views/models/services", "other/services",
                         "other/services/models"),
    "two-roots-same": ("views", "views/models", "services", "~/views", "~/views/models"),
    "two-roots-crossed": ("views", "views/models", "services", "~/models", "~/models/views"),
}
# C++ with include/ trees: the files of each shape (beside the family's markers)
CPP_SHAPES: Dict[str, Dict[str, str]] = {
    "mirrors-both": {"src/views/v.cc": "int v;\n", "src/views/services/s.cc": "int s;\n", "src/ui/u.cc": "int u;\n",
                     "src/repositories/r.cc": "int r;\n",
                     "include/app/services/views/x.h": "#include \"app/repositories/r.h\"\n",
                     "include/app/repositories/r.h": "int r();\n"},
    "mirrors-models": {"src/views/v.cc": "int v;\n", "src/views/models/m.cc": "int m;\n",
                       "include/app/models/views/x.h": "int x;\n", "include/app/views/y.h": "int y;\n"},
    "new-mirror-first": {"src/views/v.cc": "int v;\n", "src/views/services/s.cc": "int s;\n",
                         "src/repositories/r.cc": "int r;\n", "include/app/repositories/r.h": "int r();\n",
                         "include/app/views/v.h": "int v();\n", "include/app/services/s.h": "int s();\n"},
    "mirror-one": {"src/gui/g.cc": "int g;\n", "src/gui/models/m.cc": "int m;\n", "include/app/gui/g.h": "int g();\n"},
    # the second look's q1, q3, q5: carve-outs whose include trees do not nest, safe for every header
    "safe-q1": {"src/views/v.cc": "int v;\n", "src/views/models/m.cc": "int m;\n", "src/services/s.cc": "int s;\n",
                "include/app/views/v.h": "int v();\n", "include/app/services/s.h": "int s();\n",
                "include/app/models/m.h": "int m();\n"},
    "safe-q3": {"src/views/v.cc": "int v;\n", "src/views/services/s.cc": "int s;\n",
                "src/views/services/models/m.cc": "int m;\n", "src/repositories/r.cc": "int r;\n",
                "include/app/views/v.h": "int v();\n", "include/app/services/s.h": "int s();\n",
                "include/app/models/m.h": "int m();\n", "include/app/repositories/r.h": "int r();\n"},
    "safe-q5": {"src/gui/g.cc": "int g;\n", "src/gui/core/c.cc": "int c;\n", "src/models/m.cc": "int m;\n",
                "include/app/gui/g.h": "int g();\n", "include/app/core/c.h": "int c();\n",
                "include/app/models/m.h": "int m();\n"},
    # a second include-like root below lib/: its directories are plain layer directories
    "lib-include": {"src/views/v.cc": "int v;\n", "src/views/services/s.cc": "int s;\n",
                    "lib/include/app/services/views/x.h": "int x;\n", "include/app/services/s.h": "int s();\n"},
}
def _graph_project(extra: Dict[str, str]) -> Dict[str, str]:
    """A Python project the import graph gives a proposal for (27 files below src/pkg: low <- mid <- top <- app, and
    cyc1 <-> cyc2), with extra files"""
    found = {"pyproject.toml": "", "src/pkg/__init__.py": "", "src/pkg/app.py": "import pkg.top.m0\n"}
    for unit, text in (("low", "x = 1\n"), ("mid", "import pkg.low.m0\n"), ("top", "import pkg.mid.m0\nimport pkg.low.m1\n"),
                       ("cyc1", "import pkg.cyc2.m0\n"), ("cyc2", "import pkg.cyc1.m0\n")):
        found.update({f"src/pkg/{unit}/m{i}.py": text for i in range(5)})
    return {**found, **extra}


# Python shapes with a graph proposal: under auto the graph takes the place of the names' layers, which the carve-out
# changes (the first look's M1, the third look's L5)
PYTHON_SHAPES: Dict[str, Dict[str, str]] = {
    "graph-carve": _graph_project({"src/pkg/top/Views/v.py": "x = 1\n", "src/pkg/top/Views/Models/m.py": "x = 2\n",
                                   "src/pkg/mid/services/s.py": "x = 3\n"}),
}
# The C++ shapes where the carve-out is safe for every header: it is made (the second look's L3)
SAFE_CARVE_OUTS = ("cpp/safe-q1", "cpp/safe-q3", "cpp/safe-q5")


# The containing directories of the generated C++ shapes (generated()): the holder below src/ and its inner
# directories, in two variants (one inner directory, two)
_CONTAINERS = {"A": ("views", (("models",), ("models", "services"))),
               "B": ("services", (("repositories",), ("repositories", "models"))),
               "C": ("dao", (("entities",), ("entities", "controllers")))}


# The containing directories of the second generated set (generated(), cpp/gen2-...): a layer (presentation) with two
# or three containing directories, views and ui and gui, and P, a plain presentation directory web with its header
_SAME_LAYER = {"A": ("views", ("models",)), "U": ("ui", ("services",)), "W": ("gui", ("repositories",))}


def generated() -> List[str]:
    """The generated C++ shapes, named cpp/gen-<part>[-<part>...]: one to three containing directories of
    _CONTAINERS, each in its variant 1 or 2 and with (m) or without its headers below include/app/ (each name of the
    holder and its inner directories mirrored)"""
    names = []
    for count in (1, 2, 3):
        for keys in itertools.combinations(sorted(_CONTAINERS), count):
            for choice in itertools.product(("1", "2", "1m", "2m"), repeat=count):
                names.append("cpp/gen-" + "-".join(key + part for key, part in zip(keys, choice)))
    for count in (2, 3):
        for keys in itertools.combinations(sorted(_SAME_LAYER), count):
            for choice in itertools.product(("1", "1m"), repeat=count):
                for plain in ("", "-P"):
                    names.append("cpp/gen2-" + "-".join(key + part for key, part in zip(keys, choice)) + plain)
    return names


def _parts(shape: str):
    """(holder, inner directories, mirrored) of each containing directory of a generated shape, and whether it has P"""
    second = shape.startswith("gen2-")
    parts = shape.split("-", 1)[1].split("-")
    found = [(*_SAME_LAYER[part[0]], part.endswith("m")) if second else
             (_CONTAINERS[part[0]][0], _CONTAINERS[part[0]][1][int(part[1]) - 1], part.endswith("m"))
             for part in parts if part != "P"]
    return found, "P" in parts


def _generated_files(shape: str) -> Dict[str, str]:
    found = {}
    parts, plain = _parts(shape)
    if plain:
        found.update({"src/web/web_own.cc": "int web_own;\n", "include/app/web/web.h": "int web();\n"})
    for holder, inners, mirrored in parts:
        found[f"src/{holder}/{holder}_own.cc"] = f"int {holder}_own;\n"
        for inner in inners:
            found[f"src/{holder}/{inner}/{inner}_in_{holder}.cc"] = f"int {inner}_in_{holder};\n"
        if mirrored:
            for name in (holder, *inners):
                found[f"include/app/{name}/{name}.h"] = f"int {name}();\n"
    return found


def containing_directories(name: str) -> List[str]:
    """The containing directories of a generated shape (generated()), as written below src/"""
    return [f"src/{holder}" for holder, _, _ in _parts(name.split("/", 1)[1])[0]]


def grid() -> List[str]:
    """The names of the projects: <family>/<shape>, and the generated C++ shapes"""
    return [f"{family}/{shape}" for family in FAMILIES for shape in LAYER_SHAPES] + [
        f"cpp/{shape}" for shape in CPP_SHAPES] + [f"python/{shape}" for shape in PYTHON_SHAPES] + generated()


def files(name: str) -> Dict[str, str]:
    """The files of the project name (grid()), its family's marker files among them"""
    family, shape = name.split("/", 1)
    layout = FAMILIES[family]
    found = dict(layout.markers)
    if shape in CPP_SHAPES:
        return {**found, **CPP_SHAPES[shape]}
    if family == "python" and shape in PYTHON_SHAPES:
        return {**found, **PYTHON_SHAPES[shape]}
    if shape.startswith(("gen-", "gen2-")):
        return {**found, **_generated_files(shape)}
    suffix = "." + layout.own.rsplit(".", 1)[1]
    for position, directory in enumerate(LAYER_SHAPES[shape]):
        where = "lib/" + _ROOTS[family] + directory[len(SECOND):] if directory.startswith(SECOND) else (
            _ROOTS[family] + directory)
        found[f"{where}/f{position}{suffix}"] = layout.write(1)
    return found


def make(root: Path, name: str) -> Path:
    for rel, text in files(name).items():
        write(root, rel, text)
    return root


def inferred(root: Path) -> Dict:
    """What the program on the search path infers for the project at root: the layers of --layers-from names as
    [name, pattern] pairs, and whether auto consults the import graph"""
    from headrace import Headrace
    names = Headrace(str(root)).generate_rules(layers_from="names")["layers"]
    auto = Headrace(str(root)).generate_rules(layers_from="auto")
    return {"layers": [[layer["name"], layer["pattern"]] for layer in names], "graph": "layer_inference" in auto}


def probes(project_files, patterns) -> List[str]:
    """The project's source files and probe files: one in each layer directory of patterns and in each layer name
    below it, and for each include/ directory (include/, lib/include/) a header in each pair and each triple of names
    nested below it"""
    sources = [rel for rel in project_files if "/" in rel and not rel.endswith((".toml", ".json", ".xml", ".csproj"))]
    suffix = "." + sources[0].rsplit(".", 1)[1]
    directories = {p[:-3] for p in patterns if p.endswith("/**") and "*" not in p[:-3]}
    names = tuple(dict.fromkeys(NAMES + tuple(p[:-3].rsplit("/", 1)[-1] for p in patterns if p.endswith("/**"))))
    found = set(sources)
    for directory in directories:
        found |= {f"{directory}/probe{suffix}"} | {f"{directory}/{name}/probe{suffix}" for name in names}
    for include in {rel.split("include/")[0] + "include" for rel in project_files if "include/" in rel}:
        found |= {f"{include}/app/{a}/{b}/probe.h" for a, b in itertools.permutations(names, 2)}
        found |= {f"{include}/app/{a}/{b}/{c}/probe.h" for a, b, c in itertools.permutations(names, 3)}
        found |= {f"{include}/app/{a}/probe.h" for a in names}
    return sorted(found)


def _checker(layers, language):
    from headrace.checkers.dependency import DependencyChecker
    return DependencyChecker([{"name": n, "pattern": p, "forbidden_dependencies": []} for n, p in layers],
                             language=language)


def layers_changed(main: Dict, head: Dict, project_files, language: str) -> Dict[str, Tuple[str, str]]:
    """Invariant 1: the files (probes()) whose layer under main's layers is not their layer under the head's, where
    main gave them one, or that gain a layer by a pattern main also writes; {} when it holds"""
    main_patterns = [p for _, pattern in main["layers"] for p in pattern.split(", ")]
    head_patterns = [p for _, pattern in head["layers"] for p in pattern.split(", ")]
    before, after = _checker(main["layers"], language), _checker(head["layers"], language)
    new = [(n, ", ".join(p for p in pattern.split(", ") if p not in main_patterns)) for n, pattern in head["layers"]]
    gained = _checker([(n, p) for n, p in new if p], language)
    changed = {}
    for rel in probes(project_files, main_patterns + head_patterns):
        was, now = before.layer_of(rel), after.layer_of(rel)
        if (was != "unknown" and now != was) or (was == "unknown" and now not in ("unknown", gained.layer_of(rel))):
            changed[rel] = (was, now)
    return changed


# A sentence init writes or prints about the names' layers: the layers it names (or none), whether it speaks of them
# without the carve-out, and what follows "forbid nothing"
_SENTENCE = re.compile(r"[Tt]he (?:layer|layers) the directory names give( without the carve-out)?(?: \(([^)]*)\))? "
                       r"(?:forbid|forbids) nothing(, so the|, and the|\))")


def init_texts(root: Path) -> Tuple[str, str, List[str]]:
    """What init (auto) writes and prints for the project at root, and the notes of generate_rules (auto): the rules
    file, the console and the notes"""
    import contextlib
    import io
    from headrace import Headrace
    from headrace.cli import main as cli_main
    out = io.StringIO()
    argv = sys.argv
    sys.argv = ["headrace", "init", str(root)]
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            cli_main()
    finally:
        sys.argv = argv
    notes = Headrace(str(root)).generate_rules(layers_from="auto").get("notes") or []
    return (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"), out.getvalue(), notes


def _forbid_among(names) -> bool:
    """Whether the table's forbidden dependencies hold between any two of the layer names"""
    from headrace.config_infer import _ConfigInfer
    return any(f in names for name in names for f in _ConfigInfer.LAYER_FORBIDDEN.get(name, ()))


def untrue_layer_sentences(rules_text: str, console: str, notes: List[str], given: Optional[List] = None,
                           without: Optional[List] = None) -> List[str]:
    """Invariant 3: the sentences about the names' layers in the rules file, the console and the notes that are not
    true of the layers they speak of, written or not. given: the layers the names give ([name, pattern] pairs, the
    head's --layers-from names); without: those they give without the carve-out (main's record). A sentence without
    "without the carve-out" speaks of the given layers: those it names are they, and they forbid nothing; one with it
    speaks of the layers without the carve-out: those it names are they, they forbid nothing, and the carve-out
    changed them. A sentence that the names' layers stay (", and the") also speaks of the layers written: without the
    clause they are exactly the layers named, none of which forbids anything. With given and without left out, the
    names a sentence lists are judged among themselves"""
    import yaml
    written = yaml.safe_load(rules_text).get("layers") or []
    names = sorted(layer["name"] for layer in written)
    forbids = any(layer.get("forbidden_dependencies") for layer in written)
    sides = {"": sorted(n for n, _ in given) if given is not None else None,
             "without": sorted(n for n, _ in without) if without is not None else None}
    untrue = []
    for text in [rules_text, console, *notes]:
        for found in _SENTENCE.finditer(text):
            before, named, kind = found.group(1), found.group(2), found.group(3)
            listed = sorted(named.split(", ")) if named else None
            spoken = sides["without" if before else ""]
            claimed = listed if listed is not None else spoken
            ok = claimed is None or not _forbid_among(claimed)
            ok = ok and (spoken is None or listed is None or listed == spoken)
            if before and sides[""] is not None and sides["without"] is not None:
                ok = ok and sides[""] != sides["without"]
            if before and listed is not None and kind == ", and the":
                ok = ok and listed != names
            if not before and kind == ", and the":
                ok = ok and not forbids and (listed is None or listed == names)
            if not ok:
                untrue.append(found.group(0))
    return untrue


def _layer_of_name(name: str) -> Optional[str]:
    from headrace.config_infer import _ConfigInfer
    for layer, names in list(_ConfigInfer.LAYER_DIR_NAMES.items()) + list(_ConfigInfer.CPP_LAYER_DIR_NAMES.items()):
        if name.lower() in names:
            return layer
    return None


def carve_outs_not_made(name: str, main: Dict, head: Dict) -> Dict[str, Optional[str]]:
    """For a generated shape: each containing directory whose pattern the head does not write, with the reason the
    ruling allows ("both ways": its layer and an inner layer nest in each other, through any number of layers; "no
    order": no order of the head's layers with the pattern added, the layer's mirrored patterns with it when the
    layer is new, keeps every file that has a layer under main in it, layers_changed over probes()) or None when the
    carve-out was allowed and is not made"""
    project = files(name)
    head_patterns = {p for _, pattern in head["layers"] for p in pattern.split(", ")}
    directories = sorted({rel.rsplit("/", 1)[0] for rel in project if rel.startswith("src/")})
    edges = {(_layer_of_name(d.split("/")[-1]), _layer_of_name(e.split("/")[-1]))
             for d in directories for e in directories if e.startswith(d + "/")}
    reach = {a: {b for x, b in edges if x == a} for a, _ in edges}
    for _ in range(4):
        reach = {a: targets | {c for b in targets for c in reach.get(b, ())} for a, targets in reach.items()}
    missing = {}
    for directory in containing_directories(name):
        if directory + "/**" in head_patterns:
            continue
        layer = _layer_of_name(directory.split("/")[-1])
        inners = {_layer_of_name(e.split("/")[-1]) for e in directories if e.startswith(directory + "/")}
        if any(layer in reach.get(inner, ()) for inner in inners):
            missing[directory] = "both ways"
            continue
        layers = {n: pattern.split(", ") for n, pattern in head["layers"]}
        mirrors = [f"include/**/{rel.split('/')[2]}/**" for rel in project if rel.startswith("include/app/")
                   and _layer_of_name(rel.split("/")[2]) == layer]
        layers[layer] = layers.get(layer, []) + [directory + "/**"] + ([] if layer in layers else sorted(set(mirrors)))
        allowed = any(not layers_changed(main, {"layers": [[n, ", ".join(layers[n])] for n in order]}, project, "cpp")
                      for order in itertools.permutations(layers))
        missing[directory] = None if allowed else "no order"
    return missing


def auto_choice_changed(main: Dict, head: Dict) -> Optional[str]:
    """Invariant 2: None when auto consults the graph on the head exactly where it does on main, else what differs"""
    if main["graph"] == head["graph"]:
        return None
    return f"auto consults the graph on {'main' if main['graph'] else 'the head'} only"


# ---------- The sub-project units (stream subproject-units; the review's M1, guard 4) ----------

# The reach family of a sub-project shape: its root files and the directory below which its three sub-projects a, b, c
# lie (b uses a, c uses b); the other family's sub-project is placed inside unit a (inside), inside a and b with the
# first using the second (two-inside: the review's js_rust_cross), beside the units in their directory (beside), or in
# a plain directory at the root (plain)
SUBPROJECT_REACHES = {"js": ("packages", {"package.json": '{"name": "root", "private": true, "workspaces": '
                                                          '["packages/*"]}\n'}),
                      "rust": ("crates", {"Cargo.toml": '[workspace]\nmembers = ["crates/a", "crates/b", "crates/c"]\n'
                                                        'resolver = "2"\n'})}
SUBPROJECT_OTHERS = {"js": ("rust", "go"), "rust": ("go",)}
SUBPROJECT_PLACES = ("inside", "two-inside", "beside", "plain")


def subproject_shapes() -> List[str]:
    """The names of the sub-project shapes: <reach>/<other>-<place>"""
    return [f"{reach}/{other}-{place}" for reach in SUBPROJECT_REACHES for other in SUBPROJECT_OTHERS[reach]
            for place in SUBPROJECT_PLACES]


def _reach_unit(reach: str, directory: str, name: str, used: Optional[str]) -> Dict[str, str]:
    """One sub-project of the reach family: a JS workspace package or a Cargo package of 7 sources using used"""
    if reach == "js":
        body = (f'import {{ v }} from "{used}";\n' if used else "") + "export const v = 1;\n"
        found = {f"{directory}/package.json": f'{{"name": "{name}", "version": "1.0.0", "main": "index.js"}}\n'}
        found.update({f"{directory}/{stem}.js": body for stem in ("index", "m1", "m2", "m3", "m4", "m5", "m6")})
        return found
    deps = f'{used} = {{ path = "../{used}" }}\n' if used else ""
    body = (f"use {used}::m1::V as U;\n" if used else "") + "pub const V: i32 = 1;\n"
    found = {f"{directory}/Cargo.toml": f'[package]\nname = "{name}"\nversion = "0.1.0"\n\n[dependencies]\n{deps}',
             f"{directory}/src/lib.rs": "".join(f"pub mod m{i};\n" for i in range(1, 7))}
    found.update({f"{directory}/src/m{i}.rs": body for i in range(1, 7)})
    return found


def _other_project(other: str, directory: str, name: str, used: Optional[str]) -> Dict[str, str]:
    """One sub-project of the other family: a Cargo package or a Go module of two sources using used"""
    if other == "rust":
        deps = f'{used} = {{ path = "../../{used[1]}/native" }}\n' if used else ""
        body = (f"use {used}::V as U;\n" if used else "") + "pub const V: i32 = 1;\n"
        return {f"{directory}/Cargo.toml": f'[package]\nname = "{name}"\nversion = "0.1.0"\n\n[dependencies]\n{deps}',
                f"{directory}/src/lib.rs": body, f"{directory}/src/util.rs": body}
    body = f"package {name}\n\n" + (f'import "example.com/{used}"\n\nvar W = {used}.W\n' if used else "var W = 1\n")
    return {f"{directory}/go.mod": f"module example.com/{name}\n\ngo 1.21\n", f"{directory}/a.go": body,
            f"{directory}/b.go": body}


def subproject_files(name: str) -> Dict[str, str]:
    """The files of a sub-project shape (subproject_shapes)"""
    reach, rest = name.split("/", 1)
    other, place = rest.split("-", 1)
    base, found = SUBPROJECT_REACHES[reach]
    found = dict(found)
    for unit, used in (("a", None), ("b", "a"), ("c", "b")):
        found.update(_reach_unit(reach, f"{base}/{unit}", unit, used))
    if place == "two-inside":
        found.update(_other_project(other, f"{base}/a/native", "na", "nb"))
        found.update(_other_project(other, f"{base}/b/native", "nb", None))
    else:
        directory = {"inside": f"{base}/a/native", "beside": f"{base}/native", "plain": "tools/native"}[place]
        found.update(_other_project(other, directory, "native", None))
    return found


def other_family_files_in_layers(root: Path) -> List[str]:
    """The invariant of the review's M1: no file of another family's sub-project (layer_subprojects.
    other_family_subprojects, the outermost) is in a layer of the graph proposal for root
    (generate_rules(layers_from="graph")); each such file as "<path>: <layer>", [] when it holds"""
    from headrace import Headrace
    from headrace.layer_subprojects import other_family_subprojects
    guard = Headrace(str(root))
    layers = guard.generate_rules(layers_from="graph").get("layers") or []
    checker = _checker([(layer["name"], layer["pattern"]) for layer in layers], guard.reach_language)
    roots = [sub for _, sub in other_family_subprojects(guard.project_path, guard.reach_language, guard.languages,
                                                        gitignore=guard.gitignore_index)]
    inside = sorted(path.relative_to(root).as_posix() for sub in roots for path in (root / sub).rglob("*")
                    if path.is_file())
    return [f"{path}: {checker.layer_of(path)}" for path in inside if checker.layer_of(path) != "unknown"]


def environment() -> str:
    from conformance.base_outputs import environment as named
    return named()


def frozen() -> Dict[str, Dict]:
    """main's records of this environment (init_invariants_main.json)"""
    return json.loads(FROZEN.read_text(encoding="utf-8"))[environment()]


def main(argv) -> int:
    for name in ("HEADRACE_PROJECT", "HEADRACE_CONFIG", "HEADRACE_LANGUAGE", "HEADRACE_AUTO_SENSING"):
        os.environ.pop(name, None)
    records = {}
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as directory:
        for name in grid():
            records[name] = inferred(make(Path(directory) / name.replace("/", "-"), name))
    out = Path(argv[1])
    tables = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    tables[environment()] = records
    out.write_text(json.dumps(tables, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{len(records)} projects of the environment {environment()!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
