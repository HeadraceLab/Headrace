"""Units of the graph inference from sub-projects (stream subproject-units; the design's "Layers inside a monorepo",
F9 first part; the lead's rulings S1 to S4 and Q1 to Q5 of 2026-12-01): where the source root holds at least two
sub-projects of the family the shared rules reach, the candidate layers below it are those sub-projects (the outermost
of nested ones), each followed down as a directory is today and named by its path relative to the root; the files
outside every sub-project keep today's units, and a directory that is, holds or lies inside a sub-project gets none;
sub-projects of other families stay left out. Everything after the units is unchanged; the comment and the note say
the units are the sub-projects, and layer_inference gains no key."""
import sys
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.cli import main
from headrace.checkers.dependency import DependencyChecker
from headrace.layer_graph_infer import propose_layers

from test_layer_graph_infer import write

CLAUSE = ", with its sub-projects as layers"


@pytest.fixture(autouse=True)
def controlled_path(tmp_path_factory, monkeypatch):
    """init's output does not depend on the host (no headrace-mcp reachable)"""
    from headrace import cli_init
    monkeypatch.setenv("PATH", str(tmp_path_factory.mktemp("controlled-path")))
    monkeypatch.setattr(cli_init, "_recorded_command", lambda name, windows: None)
    monkeypatch.setattr(cli_init, "_scripts_directory", lambda user: None)


def entries(proposal) -> list:
    return [(layer["name"], layer["pattern"]) for layer in proposal.layers]


def names(proposal) -> list:
    return sorted(layer["name"] for layer in proposal.layers)


def init(root: Path, monkeypatch, capsys, *options) -> str:
    """the rules text headrace init writes (exit 0)"""
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--force", *options])
    assert main() == 0
    capsys.readouterr()
    return (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")


def layer_violations(root: Path) -> list:
    """the layer findings of a check of every scanned file with the rules file of root (the first check)"""
    guard = Headrace(str(root))
    with guard.scan_snapshot() as project_map:
        return [f"{entry['path']}: {v.message}" for entry in project_map["files"]
                for v in guard.check_file(entry["path"]).violations
                if v.type == "dependency" and "layer is forbidden" in v.message]


def matches_exactly(root: Path, proposal) -> bool:
    """every scanned file below a proposed layer's directory is read by the layer check as that layer"""
    from headrace.checkers.path_globs import path_of_literal_glob, split_patterns
    checker = DependencyChecker(proposal.layers)
    for layer in proposal.layers:
        globs = split_patterns(layer["pattern"])
        if len(globs) != 1 or not globs[0].endswith("/**"):
            continue
        directory = path_of_literal_glob(globs[0][:-3])
        below = [p.relative_to(root).as_posix() for p in (root / directory).rglob("*.rs")]
        if not below or any(checker.layer_of(path) != layer["name"] for path in below):
            return False
    return True


# ---------- The shapes ----------

def crate(directory: str, name: str, uses=(), count: int = 8, dependencies=()) -> dict:
    """a Cargo package at directory: Cargo.toml, src/lib.rs declaring count - 1 modules, each using uses"""
    deps = "".join(f'{dep} = {{ path = "{path}" }}\n' for dep, path in dependencies)
    files = {f"{directory}/Cargo.toml": f'[package]\nname = "{name}"\nversion = "0.1.0"\nedition = "2021"\n\n'
                                        f"[dependencies]\n{deps}",
             f"{directory}/src/lib.rs": "".join(f"pub mod m{i};\n" for i in range(1, count))}
    body = "".join(f"use {used}::m1::V as V_{used};\n" for used in uses) + "pub const V: i32 = 1;\n"
    files.update({f"{directory}/src/m{i}.rs": body for i in range(1, count)})
    return files


def cargo_workspace(root: Path, extra: dict = None) -> Path:
    """crates/core/a <- crates/core/b <- crates/c (one way), members at two depths: today's units are core and c"""
    files = {"Cargo.toml": '[workspace]\nmembers = ["crates/core/a", "crates/core/b", "crates/c"]\nresolver = "2"\n'}
    files.update(crate("crates/core/a", "a"))
    files.update(crate("crates/core/b", "b", ["a"], dependencies=[("a", "../a")]))
    files.update(crate("crates/c", "c", ["a", "b"], dependencies=[("a", "../core/a"), ("b", "../core/b")]))
    files.update(extra or {})
    return write(root, files)


def dotnet_solution(root: Path) -> Path:
    """src/Core/Core.csproj <- src/Web/Api/Api.csproj and src/Web/Ui/Ui.csproj (projects at two depths)"""
    files = {"App.sln": "\n", "src/Core/Core.csproj": '<Project Sdk="Microsoft.NET.Sdk">\n</Project>\n'}
    files.update({f"src/Core/C{i}.cs": f"namespace Core;\n\npublic class C{i} {{ }}\n" for i in range(8)})
    for project in ("Api", "Ui"):
        files[f"src/Web/{project}/{project}.csproj"] = (
            '<Project Sdk="Microsoft.NET.Sdk">\n  <ItemGroup>\n    <ProjectReference Include="../../Core/Core.csproj" />\n'
            "  </ItemGroup>\n</Project>\n")
        files.update({f"src/Web/{project}/{project}{i}.cs":
                      f"using Core;\n\nnamespace {project};\n\npublic class {project}{i} {{ public C0 Value; }}\n"
                      for i in range(8)})
    return write(root, files)


def js_workspaces(root: Path, packages=("a", "b"), extra: dict = None) -> Path:
    """npm workspaces packages/* and tools/*: packages/b imports a, tools/t imports b (8 files each); today's units are
    packages and tools"""
    files = {"package.json": '{"name": "root", "private": true, "workspaces": ["packages/*", "tools/*"]}\n'}
    previous = None
    for directory in [f"packages/{name}" for name in packages] + ["tools/t"]:
        name = directory.rsplit("/", 1)[1]
        files[f"{directory}/package.json"] = f'{{"name": "{name}", "version": "1.0.0", "main": "index.js"}}\n'
        body = (f'import {{ v }} from "{previous}";\n' if previous else "") + "export const v = 1;\n"
        files.update({f"{directory}/{stem}.js": body for stem in ("index", "m1", "m2", "m3", "m4", "m5", "m6", "m7")})
        previous = name
    files.update(extra or {})
    return write(root, files)


def go_modules(root: Path) -> Path:
    """Go modules mods/core/a <- mods/core/b <- mods/c of one go.work, beside a root package.json and no JavaScript file
    (L8)"""
    files = {"package.json": '{"name": "x"}\n',
             "go.work": "go 1.21\n\nuse (\n\t./mods/core/a\n\t./mods/core/b\n\t./mods/c\n)\n"}
    for directory, module, imported in (("mods/core/a", "a", None), ("mods/core/b", "b", "a"), ("mods/c", "c", "b")):
        files[f"{directory}/go.mod"] = f"module example.com/{module}\n\ngo 1.21\n"
        for index in range(8):
            body = f"package {module}\n\n"
            body += (f'import "example.com/{imported}"\n\nvar V{index} = {imported}.V0\n' if imported
                     else f"var V{index} = {index}\n")
            files[f"{directory}/f{index}.go"] = body
    return write(root, files)


# ---------- Test 1: a Cargo workspace ----------

def test_the_crates_of_a_cargo_workspace_are_the_units(tmp_path):
    proposal = propose_layers(Headrace(str(cargo_workspace(tmp_path / "p"))))
    assert proposal.declined is None and proposal.root == "crates"
    assert sorted(entries(proposal)) == [("c", "crates/c/src/**"), ("core/a", "crates/core/a/src/**"),
                                         ("core/b", "crates/core/b/src/**")]
    rules = {layer["name"]: layer["forbidden_dependencies"] for layer in proposal.layers}
    assert rules == {"c": [], "core/b": ["c"], "core/a": ["c", "core/b"]}


def test_sub_projects_that_are_today_s_units_change_nothing(tmp_path, monkeypatch, capsys):
    """crates/a, crates/b, crates/c: the crates are the directories below the root, so the units, the rules file and
    the note are today's (the lead's Q1: such a project sees no change)"""
    files = {"Cargo.toml": '[workspace]\nmembers = ["crates/a", "crates/b", "crates/c"]\nresolver = "2"\n'}
    files.update(crate("crates/a", "a"))
    files.update(crate("crates/b", "b", ["a"], dependencies=[("a", "../a")]))
    files.update(crate("crates/c", "c", ["b"], dependencies=[("b", "../b")]))
    root = write(tmp_path / "p", files)
    proposal = propose_layers(Headrace(str(root)))
    assert sorted(entries(proposal)) == [("a", "crates/a/src/**"), ("b", "crates/b/src/**"), ("c", "crates/c/src/**")]
    assert not proposal.subprojects and CLAUSE not in init(root, monkeypatch, capsys)


# ---------- Test 2: a .NET solution with projects at different depths ----------

def test_the_projects_of_a_solution_are_the_units_not_the_first_level_directories(tmp_path):
    proposal = propose_layers(Headrace(str(dotnet_solution(tmp_path / "p"))))
    assert proposal.declined is None and proposal.root == "src"
    assert sorted(entries(proposal)) == [("Core", "src/Core/**"), ("Web/Api", "src/Web/Api/**"),
                                         ("Web/Ui", "src/Web/Ui/**")]
    assert {layer["name"]: layer["forbidden_dependencies"] for layer in proposal.layers}["Core"] == ["Web/Api",
                                                                                                   "Web/Ui"]


# ---------- Test 3: JavaScript workspaces ----------

def test_the_packages_of_js_workspaces_are_the_units(tmp_path):
    proposal = propose_layers(Headrace(str(js_workspaces(tmp_path / "p"))))
    assert proposal.declined is None and proposal.root == "."
    assert sorted(entries(proposal)) == [("packages/a", "packages/a/**"), ("packages/b", "packages/b/**"),
                                         ("tools/t", "tools/t/**")]
    rules = {layer["name"]: layer["forbidden_dependencies"] for layer in proposal.layers}
    assert rules == {"tools/t": [], "packages/b": ["tools/t"], "packages/a": ["packages/b"]}


# ---------- Test 4: one sub-project only, or none: today's units ----------

def test_one_sub_project_below_the_root_keeps_today_s_units(tmp_path):
    root = js_workspaces(tmp_path / "p", packages=(), extra={
        **{f"lib/l{i}.js": 'import { v } from "../app/a0.js";\nexport const w = 1;\n' for i in range(8)},
        **{f"app/a{i}.js": "export const v = 1;\n" for i in range(8)}})
    proposal = propose_layers(Headrace(str(root)))
    assert sorted(entries(proposal)) == [("app", "app/**"), ("lib", "lib/**"), ("tools", "tools/t/**")]


def test_a_tree_without_sub_projects_keeps_today_s_units(tmp_path):
    from test_layer_graph_infer import graph_project
    proposal = propose_layers(Headrace(str(graph_project(tmp_path / "p"))))
    assert names(proposal) == ["cyc1", "cyc2", "low", "mid", "pkg_files", "top"]


# ---------- Test 5: sub-projects of another family; the reach family's sub-projects (L8) ----------

def test_a_sub_project_of_another_family_stays_left_out(tmp_path):
    root = js_workspaces(tmp_path / "p", packages=("a", "b", "gotool"), extra={
        "packages/gotool/go.mod": "module example.com/gotool\n\ngo 1.21\n",
        "packages/gotool/main.go": "package main\n\nfunc main() {}\n"})
    (root / "packages" / "gotool" / "package.json").unlink()
    proposal = propose_layers(Headrace(str(root)))
    assert names(proposal) == ["packages/a", "packages/b", "tools/t"]


def test_the_go_modules_beside_a_root_package_json_are_the_units(tmp_path):
    guard = Headrace(str(go_modules(tmp_path / "p")))
    assert guard.language == "javascript" and guard.reach_language == "go"
    proposal = propose_layers(guard)
    assert proposal.root == "mods"
    assert sorted(entries(proposal)) == [("c", "mods/c/**"), ("core/a", "mods/core/a/**"),
                                         ("core/b", "mods/core/b/**")]


# ---------- Test 6: files outside every sub-project, nesting, names that need escaping ----------

def test_files_outside_every_sub_project_keep_today_s_units(tmp_path):
    root = js_workspaces(tmp_path / "p", extra={
        **{f"scripts/s{i}.js": 'import { v } from "b";\nexport const s = 1;\n' for i in range(4)},
        "packages/loose.js": "export const l = 1;\n", "root.js": "export const r = 1;\n"})
    proposal = propose_layers(Headrace(str(root)))
    assert sorted(entries(proposal)) == [("packages/a", "packages/a/**"), ("packages/b", "packages/b/**"),
                                         ("root_files", "*"), ("scripts", "scripts/**"), ("tools/t", "tools/t/**")]


def candidate_units_of(root: Path) -> list:
    """the candidate units propose_layers reads for root, in their order"""
    from headrace.layer_graph_units import candidate_units, inference_files, source_root, unit_subprojects
    guard = Headrace(str(root))
    with guard.scan_snapshot() as project_map:
        files, others = inference_files(guard, project_map)
        top = source_root(files)
        return candidate_units(files, top, others, unit_subprojects(guard, project_map, files, top))


def test_a_sub_project_beside_directories_that_are_today_s_units_changes_nothing(tmp_path):
    """crates/x and crates/y are crates, crates/core is the root package's directory outside them: the units, in
    today's order, are today's, and nothing says they are sub-projects (ripgrep's shape)"""
    files = {"Cargo.toml": '[package]\nname = "r"\nversion = "0.1.0"\n\n[[bin]]\nname = "r"\npath = "crates/core/main.rs"\n'
                           '\n[dependencies]\nx = { path = "crates/x" }\n\n[workspace]\nmembers = ["crates/x", "crates/y"]\n',
             "crates/core/main.rs": "".join(f"mod c{i};\n" for i in range(6)) + "fn main() {}\n"}
    files.update(crate("crates/x", "x"))
    files.update(crate("crates/y", "y", ["x"], dependencies=[("x", "../x")]))
    files.update({f"crates/core/c{i}.rs": "use x::m1::V;\npub const W: i32 = V;\n" for i in range(6)})
    proposal = propose_layers(Headrace(str(write(tmp_path / "p", files))))
    assert proposal.declined is None and proposal.root == "crates"
    assert [(unit.name, unit.pattern) for unit in candidate_units_of(tmp_path / "p")] == [
        ("core", "crates/core/**"), ("x", "crates/x/src/**"), ("y", "crates/y/src/**")]
    assert not proposal.subprojects


def test_nested_sub_projects_give_the_outermost(tmp_path):
    root = cargo_workspace(tmp_path / "p", crate("crates/c/inner", "inner", ["c"], 4,
                                                 dependencies=[("c", "..")]))
    proposal = propose_layers(Headrace(str(root)))
    assert sorted(entries(proposal)) == [("c", "crates/c/**"), ("core/a", "crates/core/a/src/**"),
                                         ("core/b", "crates/core/b/src/**")]


def test_a_sub_project_path_with_a_glob_character_is_escaped_and_one_with_a_comma_is_a_list(tmp_path):
    """design K12, line G (the lead's ruling 9): the unit whose path holds a comma is no longer dropped with no word"""
    root = cargo_workspace(tmp_path / "p", {
        **crate("crates/x[1]", "x", ["a"], dependencies=[("a", "../core/a")]),
        **crate("crates/y,2", "y", ["a"], dependencies=[("a", "../core/a")])})
    text = (root / "Cargo.toml").read_text(encoding="utf-8").replace('"crates/c"]', '"crates/c", "crates/x[1]", '
                                                                     '"crates/y,2"]')
    (root / "Cargo.toml").write_text(text, encoding="utf-8")
    proposal = propose_layers(Headrace(str(root)))
    assert ("x[1]", "crates/x[[]1]/src/**") in entries(proposal)
    assert ("y,2", ["crates/y,2/src/**"]) in entries(proposal)
    assert matches_exactly(root, proposal)


# ---------- Test 8 and the comment, the note, the key (S3) ----------

@pytest.mark.parametrize("shape", [cargo_workspace, dotnet_solution, js_workspaces, go_modules])
def test_the_first_check_after_init_finds_no_layer_violation(tmp_path, monkeypatch, capsys, shape):
    root = shape(tmp_path / "p")
    text = init(root, monkeypatch, capsys)
    assert CLAUSE in text
    assert layer_violations(root) == []


def test_the_comment_and_the_note_say_the_units_are_the_sub_projects(tmp_path, monkeypatch, capsys):
    root = js_workspaces(tmp_path / "p")
    text = init(root, monkeypatch, capsys, "--layers-from", "graph")
    assert "# Proposed layers, inferred from the import graph below ., with its sub-projects as layers (headrace init " \
           "--layers-from graph): review them before relying on them." in text
    rules = Headrace(str(root)).generate_rules(layers_from="graph")
    assert any(note.startswith("the layers are a proposal inferred from the import graph below ., with its "
                               "sub-projects as layers: ") for note in rules["notes"])
    assert set(rules["layer_inference"]) == {"from", "root", "both_ways", "both_ways_count"}


def test_without_sub_project_units_the_comment_and_the_note_are_today_s(tmp_path, monkeypatch, capsys):
    from test_layer_graph_infer import graph_project
    root = graph_project(tmp_path / "p")
    assert CLAUSE not in init(root, monkeypatch, capsys, "--layers-from", "graph")
    assert not any(CLAUSE in note for note in Headrace(str(root)).generate_rules(layers_from="graph")["notes"])


# ---------- The review of 32af651d: M1 (another family inside a unit), L1 (the three surviving mutants) ----------

def test_a_sub_project_holding_another_family_s_sub_project_is_no_unit(tmp_path):
    """M1: a Rust crate inside the JS package packages/a: packages/a is left out as main leaves out a directory that
    holds another family's sub-project, so the crate's files are in no JavaScript layer and make no edge"""
    import init_invariants
    root = write(tmp_path / "p", init_invariants.subproject_files("js/rust-inside"))
    proposal = propose_layers(Headrace(str(root)))
    assert sorted(entries(proposal)) == [("b", "packages/b/**"), ("c", "packages/c/**")]
    assert init_invariants.other_family_files_in_layers(root) == []


def subproject_shapes():
    import init_invariants
    return init_invariants.subproject_shapes()


@pytest.mark.parametrize("name", subproject_shapes())
def test_no_file_of_another_family_s_sub_project_is_in_a_layer(tmp_path, name):
    """invariant 4 of init_invariants over its sub-project shapes (guard 4 of the plan, for the class of M1)"""
    import init_invariants
    root = write(tmp_path / "p", init_invariants.subproject_files(name))
    assert init_invariants.other_family_files_in_layers(root) == []


def test_the_sub_project_shapes_are_not_vacuous(tmp_path):
    """the shapes with the other family apart give a proposal of the reach family's three sub-projects"""
    import init_invariants
    for name in ("js/rust-plain", "rust/go-beside"):
        proposal = propose_layers(Headrace(str(write(tmp_path / name.replace("/", "-"),
                                                   init_invariants.subproject_files(name)))))
        assert sorted(layer["name"] for layer in proposal.layers) == ["a", "b", "c"], name


def test_a_sub_project_without_a_file_of_the_reach_family_does_not_count(tmp_path):
    """L1, r-2: packages/a and packages/empty (test files only): one sub-project with inference files, so the units are
    today's directories"""
    root = write(tmp_path / "p", {
        "package.json": '{"name": "root", "private": true, "workspaces": ["packages/*"]}\n',
        "packages/a/package.json": '{"name": "a", "version": "1.0.0"}\n',
        "packages/empty/package.json": '{"name": "empty", "version": "1.0.0"}\n',
        "packages/empty/__tests__/e.test.js": 'import { v } from "a";\n',
        **{f"packages/a/m{i}.js": "export const v = 1;\n" for i in range(6)},
        **{f"app/a{i}.js": "export const w = 1;\n" for i in range(8)},
        **{f"lib/l{i}.js": 'import { w } from "../app/a0.js";\nimport { v } from "a";\n' for i in range(8)}})
    proposal = propose_layers(Headrace(str(root)))
    assert not proposal.subprojects
    assert sorted(entries(proposal)) == [("app", "app/**"), ("lib", "lib/**"), ("packages", "packages/a/**")]


def test_a_sub_project_outside_the_source_root_is_no_unit(tmp_path):
    """L1, r-3: the source root is src (over 80 % of the files); the two workspace packages below tools lie outside
    it and give no unit"""
    root = write(tmp_path / "p", {
        "package.json": '{"name": "root", "private": true, "workspaces": ["tools/*"]}\n',
        **{f"tools/{name}/package.json": f'{{"name": "{name}", "version": "1.0.0"}}\n' for name in ("x", "y")},
        "tools/x/x.js": "export const x = 1;\n", "tools/y/y.js": 'import { x } from "x";\n',
        **{f"src/a/a{i}.js": "export const a = 1;\n" for i in range(10)},
        **{f"src/b/b{i}.js": 'import { a } from "../a/a0.js";\n' for i in range(10)}})
    proposal = propose_layers(Headrace(str(root)))
    assert proposal.root == "src" and not proposal.subprojects
    assert sorted(entries(proposal)) == [("a", "src/a/**"), ("b", "src/b/**")]


def test_a_sub_project_whose_path_holds_a_backslash_is_no_unit(tmp_path):
    """L1, r-4: the scan writes sub-project roots with forward slashes, so a backslash reaches a unit's path only by
    the descent: packages/b holds its sources in one directory named lib\\x, and it gives no unit, as a directory
    followed down to such a name gives none today (rework A7R-3): the layer check reads a backslash in a pattern as a
    separator"""
    root = js_workspaces(tmp_path / "p", packages=("a", "b", "c"))
    for path in sorted((root / "packages" / "b").glob("*.js")):
        target = root / "packages" / "b" / "lib\\x" / path.name
        target.parent.mkdir(exist_ok=True)
        path.rename(target)
    (root / "packages" / "b" / "package.json").write_text(
        '{"name": "b", "version": "1.0.0", "main": "lib\\\\x/index.js"}\n', encoding="utf-8")
    proposal = propose_layers(Headrace(str(root)))
    assert not any("\\" in layer["pattern"] or "\\" in layer["name"] for layer in proposal.layers)
    assert sorted(names(proposal)) == ["packages/a", "packages/c", "tools/t"]


# ---------- The review's L2 to L5 and N1: the documents say the clause and its condition (one test) ----------

CONDITION = "where the sub-projects change the candidate layers"


def test_the_documents_say_the_clause_word_for_word_and_when(tmp_path, monkeypatch, capsys):
    from headrace.cli_init import PROPOSED_LAYERS_COMMENT
    from headrace.layer_graph_units import SUBPROJECT_UNITS_CLAUSE
    docs = Path(__file__).resolve().parents[1]
    said = f"`{SUBPROJECT_UNITS_CLAUSE[2:]}`"
    for name in ("CONFIG.md", "docs/API.md", "docs/CHANGELOG.md"):
        text = (docs / name).read_text(encoding="utf-8")
        assert said in text and CONDITION in text, name
    api = (docs / "docs" / "API.md").read_text(encoding="utf-8")
    # the comment as the source holds it (the guard tests/test_doc_quotes_match_source.py), then the clause after <root>
    assert PROPOSED_LAYERS_COMMENT.split("\n")[0].format(root="<root>", units="") in api
    assert f"`<root>` is followed by `{SUBPROJECT_UNITS_CLAUSE}`" in api
    readme = (docs / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert "two or more sub-projects of the language family the shared rules reach" in readme
    changelog = (docs / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "a directory that holds a sub-project gives none" in changelog
    assert "Xcode projects" in (docs / "CONFIG.md").read_text(encoding="utf-8").split("Where the source root holds")[1]
    # the condition, from runs: the units change (the clause), the sub-projects are today's units (no clause)
    assert SUBPROJECT_UNITS_CLAUSE in init(cargo_workspace(tmp_path / "changed"), monkeypatch, capsys)
    files = {"Cargo.toml": '[workspace]\nmembers = ["crates/a", "crates/b"]\nresolver = "2"\n'}
    files.update(crate("crates/a", "a"))
    files.update(crate("crates/b", "b", ["a"], dependencies=[("a", "../a")]))
    files.update({f"crates/m{i}.rs": "pub const W: i32 = 1;\n" for i in range(8)})
    assert SUBPROJECT_UNITS_CLAUSE not in init(write(tmp_path / "same", files), monkeypatch, capsys)
