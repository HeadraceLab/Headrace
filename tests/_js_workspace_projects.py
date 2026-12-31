"""The generator of the workspace oracle (design of the JS/TS workspaces, section 2, "The oracle").

One description gives a project and its twin. The project writes each import by the workspace package's name; the
twin writes the same import as the relative path from the importer to the file the description says the rule names,
and leaves it as written where the description says it names none. Everything else is the same in both: the
manifests, the files, the rules. The outputs a project is compared by (outputs) are read through the program's own
entry points, so the tests that compare a project with its twin hold no resolver of their own: the targets are part
of the description, written by hand from the rule.
"""
import json
import posixpath
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple

# How an import is written, by the name the description gives it
FORMS = {
    "import": 'import v{n} from "{spec}";',
    "side": 'import "{spec}";',
    "require": 'const v{n} = require("{spec}");',
    "export": 'export * from "{spec}";',
    "dynamic": 'const v{n} = import("{spec}");',
    "type": 'import type {{ T{n} }} from "{spec}";',
    "type_export": 'export type {{ T{n} }} from "{spec}";',
}
# The forms of a TypeScript type-only import, which the file graph leaves out (section 2: "Type-only imports stay as
# they are in each path")
TYPE_ONLY_FORMS = ("type", "type_export")


class Import(NamedTuple):
    """One import of the description: the importing file, the import as the project writes it, the file the rule
    names (None: it names none, and the twin keeps the import as written), and the form it is written in"""
    importer: str
    spec: str
    target: Optional[str]
    form: str = "import"


class Layer(NamedTuple):
    name: str
    pattern: str
    forbidden: Tuple[str, ...] = ()


class Description(NamedTuple):
    """A project and its twin: the manifests ({path: a JSON value, or the text of a file that is no JSON}), the
    imports, the source files that import nothing (others), and the layers of the rules file"""
    name: str
    manifests: Dict[str, object]
    imports: Tuple[Import, ...]
    others: Tuple[str, ...] = ()
    layers: Tuple[Layer, ...] = ()

    @property
    def sources(self) -> List[str]:
        """Every source file of the project: the importers, the files the imports name, and the others"""
        found = {item.importer for item in self.imports} | set(self.others)
        found |= {item.target for item in self.imports if item.target is not None}
        return sorted(found)

    @property
    def edges(self) -> List[Tuple[str, str]]:
        """The file edges the description states: (importer, the file the rule names), an import of the file
        itself and a type-only import left out as the graph leaves them out"""
        return sorted({(item.importer, item.target) for item in self.imports
                       if item.target is not None and item.target != item.importer
                       and item.form not in TYPE_ONLY_FORMS})


def relative(importer: str, target: str) -> str:
    """The relative import of target (a project-relative path) as importer's twin writes it: the whole file name,
    so that it is read as written"""
    path = posixpath.relpath(target, posixpath.dirname(importer) or ".")
    return path if path.startswith("../") else "./" + path


def written(item: Import, twin: bool) -> str:
    """The import as the project (or its twin) writes it"""
    return relative(item.importer, item.target) if twin and item.target is not None else item.spec


def _write(root: Path, rel: str, content) -> None:
    path = root.joinpath(*rel.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    text = content if isinstance(content, str) else json.dumps(content, indent=1) + "\n"
    path.write_text(text, encoding="utf-8")


def write_files(root: Path, files: Dict[str, object]) -> Path:
    """Write files ({path: text, or a JSON value}) below root and return root"""
    for rel, content in files.items():
        _write(root, rel, content)
    return root


def tool(guard, name: str, **arguments):
    """The answer of the MCP tool called name for guard, as the server calls it"""
    from headrace.tools import get_all_tools
    return {item.get_tool_name(): item for item in get_all_tools()}[name].execute(guard, arguments)


def rules_text(layers: Tuple[Layer, ...]) -> str:
    """The rules file of the layers (.headrace/rules.yaml)"""
    lines = ["layers:"]
    for layer in layers:
        lines += [f"  - name: {layer.name}", f'    pattern: "{layer.pattern}"',
                  f"    forbidden_dependencies: [{', '.join(layer.forbidden)}]"]
    return "\n".join(lines) + "\n"


def write_project(description: Description, root: Path, twin: bool = False) -> Path:
    """Write the project of the description (or its twin) below root and return root"""
    for rel, content in description.manifests.items():
        _write(root, rel, content)
    for rel in description.sources:
        lines = [FORMS[item.form].format(n=number, spec=written(item, twin))
                 for number, item in enumerate(description.imports) if item.importer == rel]
        _write(root, rel, "\n".join(lines + [f"export const value = {len(lines)};"]) + "\n")
    if description.layers:
        _write(root, ".headrace/rules.yaml", rules_text(description.layers))
    return root


def write_pair(description: Description, base: Path) -> Tuple[Path, Path]:
    """(the project, its twin), each in a directory of its own below base"""
    return write_project(description, base / "project"), write_project(description, base / "twin", twin=True)


def _quoted(description: Description, twin: bool) -> Dict[Tuple[str, str], str]:
    """{(file, the import as written): what stands for it}: the file the rule names, or the import itself"""
    return {(item.importer, written(item, twin)): item.target or item.spec for item in description.imports}


def _finding(violation, quoted: Dict[Tuple[str, str], str]) -> tuple:
    """A finding without the import its message quotes: the quoted import, in parentheses at the end of a layer
    finding's message, is replaced by what stands for it in the description"""
    message = str(violation.message)
    for (path, text), token in quoted.items():
        if path == violation.file and message.endswith(f"({text})"):
            message = message[:-len(text) - 1] + f"<{token}>)"
            break
    return violation.file, violation.type, violation.severity, violation.line, message


def outputs(root: Path, description: Description, twin: bool = False) -> Dict[str, object]:
    """What a project and its twin are compared by: the file edges, the file cycles, the layer edges, the layer
    cycles, the findings of every source file (the quoted import aside) and the import links of graph.json"""
    from headrace import Headrace
    from headrace.sync import DataSync
    guard = Headrace(str(root))
    scan = guard.scan_project()
    core = guard._checker
    quoted = _quoted(description, twin)
    findings = sorted(_finding(violation, quoted) for rel in description.sources
                      for violation in guard.check_file(rel).violations)
    links = DataSync(str(root))._import_links(scan)
    return {"file_edges": sorted(core.file_import_edges(scan)),
            "file_cycles": sorted(sorted(cycle) for cycle in core.detect_file_cycles(scan)),
            "layer_edges": sorted(core.dep_checker.layer_edges(scan)),
            "layer_cycles": sorted(sorted(cycle) for cycle in core.dep_checker.detect_cycles(scan)),
            "findings": findings,
            "links": sorted((link["source"], link["target"]) for link in links)}


def graph_outputs(found: Dict[str, object]) -> Dict[str, object]:
    """The part of outputs() that the switch's comparison with main holds (tests/_js_workspace_main_outputs.json):
    the file edges, file cycles, layer edges, layer cycles and graph.json links, and the dependency findings, as JSON
    reads them back"""
    keys = ("file_edges", "file_cycles", "layer_edges", "layer_cycles", "links")
    kept = {key: found[key] for key in keys}
    kept["dependency_findings"] = [item for item in found["findings"] if item[1] == "dependency"]
    return json.loads(json.dumps(kept))


def chain(packages: int, files: int) -> Description:
    """A workspace of packages whose files each import the package before theirs by name, and its entry a file of
    its own package by a relative path"""
    manifests = {"package.json": {"workspaces": ["packages/*"]}}
    imports = []
    for number in range(packages):
        manifests[f"packages/pkg{number}/package.json"] = {"name": f"@chain/pkg{number}", "main": "dist/index.js"}
        for part in range(files):
            importer = f"packages/pkg{number}/src/lib/part{part}.ts"
            imports.append(Import(f"packages/pkg{number}/src/index.ts", f"./lib/part{part}", None, "export"))
            if number:
                imports.append(Import(importer, f"@chain/pkg{number - 1}", f"packages/pkg{number - 1}/src/index.ts"))
    return Description("chain", manifests, tuple(imports), others=tuple(
        f"packages/pkg0/src/lib/part{part}.ts" for part in range(files)))
