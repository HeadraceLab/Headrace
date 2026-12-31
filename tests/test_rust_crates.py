"""The Rust crate model (headrace.rust_crates): each Cargo.toml of a project is read ([package] name, [lib] path and
name, [[bin]] / [[test]] / [[example]] / [[bench]] targets, [workspace] members and exclude, the dependency tables),
the crate roots of each package are found (the library, src/main.rs, src/bin, tests, examples, benches, build.rs, and
the path overrides), and the module tree of each crate root is built by following its mod declarations (with
#[path]), the file layout filling in what no declaration reaches. The scan records the model in
project_map["rust_crates"], as it records go_modules and jvm_builds."""
import time
from pathlib import Path

from headrace import Headrace
from headrace.rust_crates import (
    build_crate_model,
    empty_crate_model,
    find_cargo_manifests,
    parse_manifest,
    project_rust_crates,
)
from headrace.scanner import ProjectScanner
from headrace.rust_crates import RustModuleIndex
from headrace.sync import ResolutionContext
from _timing import fastest


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _entry(path: str, modules=(), classes=()) -> dict:
    return {"path": path, "language": "rust", "modules": [list(module) for module in modules],
            "classes": list(classes), "top_level_functions": [], "constants": []}


# ---------- Reading Cargo.toml ----------

MANIFEST = '''# A package with every kind of target
[package]
name = "my-app"   # the crate is my_app
version = "0.1.0"
description = """
[lib]
name = "not a table"
"""

[lib]
name = "my_lib"
path = "src/library.rs"

[[bin]]
name = "tool"
path = "cli/tool.rs"

[[bin]]
name = "other"

[[test]]
name = "it"
path = "checks/it.rs"

[dependencies]
serde = { version = "1", features = ["derive"] }
tokio-util = "0.7"
local = { path = "../local" }
renamed = { package = "real-name", version = "2" }
shared.workspace = true

[dependencies.dotted]
path = "crates/dotted"

[dev-dependencies]
proptest = "1"

[target.'cfg(unix)'.dependencies]
libc = "0.2"

[build-dependencies]
cc = "1"
'''


def test_a_manifest_gives_its_package_library_targets_and_dependencies():
    manifest = parse_manifest(MANIFEST)
    assert manifest["name"] == "my_app"
    assert manifest["lib_name"] == "my_lib" and manifest["lib_path"] == "src/library.rs"
    assert manifest["targets"] == [["bin", "tool", "cli/tool.rs"], ["bin", "other", ""], ["test", "it", "checks/it.rs"]]
    assert manifest["dependencies"] == ["cc", "dotted", "libc", "local", "proptest", "renamed", "serde", "shared",
                                        "tokio_util"]
    assert manifest["path_dependencies"] == {"dotted": "crates/dotted", "local": "../local"}
    assert manifest["inherited_dependencies"] == ["shared"]
    assert manifest["workspace"] is False


def test_a_workspace_manifest_gives_its_members_exclusions_and_dependencies():
    manifest = parse_manifest(
        '[workspace]\n'
        'resolver = "2"\n'
        'members = [\n'
        '    "crates/*",  # every crate\n'
        "    'tools/gen',\n"
        ']\n'
        'exclude = ["crates/broken"]\n'
        '\n'
        '[workspace.dependencies]\n'
        'core-types = { path = "crates/core-types" }\n'
        'anyhow = "1"\n')
    assert manifest["workspace"] is True
    assert manifest["members"] == ["crates/*", "tools/gen"]
    assert manifest["exclude"] == ["crates/broken"]
    assert manifest["workspace_path_dependencies"] == {"core_types": "crates/core-types"}
    assert manifest["name"] == "" and manifest["dependencies"] == []


def test_a_malformed_manifest_keeps_what_it_can_read():
    manifest = parse_manifest('[package\nname = "x"\n[package]\nname = "good"\nbroken = [1, 2\n[dependencies]\n'
                              'a = "1"\n')
    assert manifest["name"] == "good"
    assert parse_manifest("\ufeff[package]\nname = 'with-bom'\n")["name"] == "with_bom"


def test_the_manifests_on_the_way_from_each_rust_file_are_read(tmp_path):
    _write(tmp_path, {
        "Cargo.toml": '[workspace]\nmembers = ["crates/*"]\n',
        "crates/a/Cargo.toml": '[package]\nname = "a"\n',
        "crates/a/src/lib.rs": "",
        "crates/b/Cargo.toml": '[package]\nname = "b"\n',
        "docs/Cargo.toml": '[package]\nname = "docs"\n',
    })
    manifests = find_cargo_manifests(tmp_path, ["crates/a/src/lib.rs", "docs/readme.md"])
    assert sorted(manifests) == ["", "crates/a"]
    assert manifests["crates/a"]["name"] == "a" and manifests[""]["members"] == ["crates/*"]


# ---------- Crate roots and module trees ----------

def test_a_package_has_its_library_binaries_and_test_targets_as_crate_roots():
    manifests = {"": parse_manifest('[package]\nname = "app"\n\n[[bin]]\nname = "tool"\npath = "cli/tool.rs"\n')}
    paths = ["src/lib.rs", "src/main.rs", "src/bin/one.rs", "src/bin/two/main.rs", "src/bin/two/util.rs",
             "tests/it.rs", "examples/demo.rs", "benches/speed.rs", "build.rs", "cli/tool.rs", "src/a.rs"]
    model = build_crate_model([_entry(path) for path in paths], manifests)
    assert model["packages"][""]["roots"] == [
        ["lib", "app", "src/lib.rs"], ["bin", "app", "src/main.rs"], ["bin", "tool", "cli/tool.rs"],
        ["bin", "one", "src/bin/one.rs"], ["bin", "two", "src/bin/two/main.rs"], ["test", "it", "tests/it.rs"],
        ["example", "demo", "examples/demo.rs"], ["bench", "speed", "benches/speed.rs"], ["build", "build", "build.rs"]]
    assert model["packages"][""]["lib"] == "src/lib.rs"
    assert model["crates"] == {"app": [""]}


def test_target_discovery_switched_off_in_the_manifest_finds_only_the_declared_targets():
    manifest = parse_manifest('[package]\nname = "rg"\nautotests = false\nautobins = false\n\n'
                              '[[test]]\nname = "integration"\npath = "tests/tests.rs"\n')
    assert manifest["undiscovered"] == ["bin", "test"]
    entries = [_entry("src/lib.rs"), _entry("src/main.rs"), _entry("src/bin/extra.rs"), _entry("examples/demo.rs"),
               _entry("tests/tests.rs", [("hay", "file", "")]), _entry("tests/hay.rs")]
    model = build_crate_model(entries, {"": manifest})
    assert model["packages"][""]["roots"] == [["lib", "rg", "src/lib.rs"], ["test", "integration", "tests/tests.rs"],
                                              ["example", "demo", "examples/demo.rs"]]
    assert model["modules"]["tests/tests.rs"] == {"": "tests/tests.rs", "hay": "tests/hay.rs"}


def test_the_targets_discovered_by_layout_are_read_from_the_file_list():
    """_discovered_targets, lifted out of _package_roots (self-compliance design E-rest, section 5): a file directly in
    src/bin, tests, examples or benches, or a main.rs one directory below, is a target of that kind; deeper files and
    the kinds whose discovery is switched off are not. Planted change: the switched-off kinds read too"""
    from headrace import rust_crates
    rels = ["benches/speed.rs", "examples/demo/main.rs", "examples/demo/util.rs", "src/bin/a.rs", "src/bin/b/main.rs",
            "src/bin/c/d/e.rs", "src/lib.rs", "tests/it.rs", "x.rs"]
    assert rust_crates._discovered_targets(rels, "crates/a/", {"test"}) == {
        "bin": [("a", "crates/a/src/bin/a.rs"), ("b", "crates/a/src/bin/b/main.rs")], "test": [],
        "example": [("demo", "crates/a/examples/demo/main.rs")], "bench": [("speed", "crates/a/benches/speed.rs")]}
    assert rust_crates._discovered_targets(rels, "", set())["test"] == [("it", "tests/it.rs")]


def test_mod_declarations_build_the_module_tree_of_a_crate_root():
    entries = [
        _entry("src/lib.rs", [("a", "file", ""), ("b", "file", ""), ("inline", "inline", ""),
                              ("inline::deep", "file", "")]),
        _entry("src/a.rs", [("child", "file", "")]),        # a non-mod.rs file: its children live in src/a/
        _entry("src/a/child.rs"),
        _entry("src/b/mod.rs", [("leaf", "file", "")]),     # a mod.rs file: its children live next to it
        _entry("src/b/leaf.rs"),
        _entry("src/inline/deep.rs"),
    ]
    model = build_crate_model(entries, {"": parse_manifest('[package]\nname = "lib"\n')})
    assert model["modules"]["src/lib.rs"] == {"": "src/lib.rs", "a": "src/a.rs", "a::child": "src/a/child.rs",
                                              "b": "src/b/mod.rs", "b::leaf": "src/b/leaf.rs",
                                              "inline::deep": "src/inline/deep.rs"}


def test_a_path_attribute_names_the_file_of_a_module():
    entries = [_entry("src/lib.rs", [("platform", "file", "sys/unix.rs")]),
               _entry("src/sys/unix.rs", [("helpers", "file", "")]),
               # A file loaded through #[path] holds its children next to it, as a mod.rs file does
               _entry("src/sys/helpers.rs")]
    model = build_crate_model(entries, {"": parse_manifest('[package]\nname = "p"\n')})
    assert model["modules"]["src/lib.rs"] == {"": "src/lib.rs", "platform": "src/sys/unix.rs",
                                              "platform::helpers": "src/sys/helpers.rs"}


def test_a_binary_with_a_custom_path_has_a_module_tree_of_its_own():
    entries = [_entry("src/lib.rs"), _entry("cli/tool.rs", [("args", "file", "")]), _entry("cli/args.rs")]
    manifests = {"": parse_manifest('[package]\nname = "p"\n\n[[bin]]\nname = "tool"\npath = "cli/tool.rs"\n')}
    model = build_crate_model(entries, manifests)
    assert model["modules"]["cli/tool.rs"] == {"": "cli/tool.rs", "args": "cli/args.rs"}


def test_a_library_with_a_custom_path_and_name_is_the_crate_of_that_name():
    entries = [_entry("lib/core.rs", [("parts", "file", "")]), _entry("lib/parts.rs", [("inner", "file", "")]),
               _entry("lib/parts/inner.rs")]
    manifests = {"": parse_manifest('[package]\nname = "pkg"\n\n[lib]\nname = "engine"\npath = "lib/core.rs"\n')}
    model = build_crate_model(entries, manifests)
    assert model["packages"][""]["lib"] == "lib/core.rs"
    assert model["crates"] == {"engine": [""]}
    assert model["modules"]["lib/core.rs"] == {"": "lib/core.rs", "parts": "lib/parts.rs",
                                               "parts::inner": "lib/parts/inner.rs"}


def test_a_module_shared_by_integration_tests_is_in_each_test_crate():
    entries = [_entry("tests/one.rs", [("common", "file", "")]), _entry("tests/two.rs", [("common", "file", "")]),
               _entry("tests/common/mod.rs")]
    model = build_crate_model(entries, {"": parse_manifest('[package]\nname = "p"\n')})
    assert model["modules"]["tests/one.rs"]["common"] == "tests/common/mod.rs"
    assert model["modules"]["tests/two.rs"]["common"] == "tests/common/mod.rs"


def test_files_no_declaration_reaches_take_their_module_from_the_file_layout():
    """A mod declaration the recognizer cannot see (cfg-dependent or generated by a macro) still leaves the file in
    the tree of its crate root, at the module path of its place"""
    entries = [_entry("src/lib.rs"), _entry("src/hidden.rs"), _entry("src/deep/inner.rs"),
               _entry("src/bin/tool/main.rs"), _entry("src/bin/tool/opts.rs")]
    model = build_crate_model(entries, {"": parse_manifest('[package]\nname = "p"\n')})
    assert model["modules"]["src/lib.rs"] == {"": "src/lib.rs", "hidden": "src/hidden.rs",
                                              "deep::inner": "src/deep/inner.rs"}
    assert model["modules"]["src/bin/tool/main.rs"] == {"": "src/bin/tool/main.rs", "opts": "src/bin/tool/opts.rs"}


def test_a_declaration_cycle_through_path_attributes_ends():
    entries = [_entry("src/lib.rs", [("a", "file", "a.rs")]), _entry("src/a.rs", [("back", "file", "lib.rs")])]
    model = build_crate_model(entries, {"": parse_manifest('[package]\nname = "p"\n')})
    assert model["modules"]["src/lib.rs"] == {"": "src/lib.rs", "a": "src/a.rs"}


def test_without_a_manifest_the_project_root_is_a_package_by_the_file_layout():
    model = build_crate_model([_entry("src/lib.rs", [("a", "file", "")]), _entry("src/a.rs")], {})
    assert model["packages"][""]["roots"] == [["lib", "", "src/lib.rs"]]
    assert model["modules"]["src/lib.rs"] == {"": "src/lib.rs", "a": "src/a.rs"}
    assert model["crates"] == {}


# ---------- Workspaces ----------

WORKSPACE = {
    "Cargo.toml": ('[workspace]\nmembers = ["crates/*", "tools/gen"]\nexclude = ["crates/old"]\n\n'
                   '[workspace.dependencies]\nbase = { path = "crates/base" }\n'),
    "crates/base/Cargo.toml": '[package]\nname = "base"\n',
    "crates/base/src/lib.rs": "",
    "crates/web-api/Cargo.toml": '[package]\nname = "web-api"\n\n[dependencies]\nbase.workspace = true\n',
    "crates/web-api/src/lib.rs": "",
    "crates/old/Cargo.toml": '[package]\nname = "old"\n',
    "crates/old/src/lib.rs": "",
    "tools/gen/Cargo.toml": '[package]\nname = "gen"\n\n[dependencies]\nfar = { path = "../../far" }\n',
    "tools/gen/src/main.rs": "",
    "far/Cargo.toml": '[package]\nname = "far"\n',
    "far/src/lib.rs": "",
}


def test_workspace_members_follow_the_globs_and_exclusions(tmp_path):
    guard = Headrace(str(_write(tmp_path, WORKSPACE)), language="rust")
    packages = guard.project_map["rust_crates"]["packages"]
    assert {directory: package["workspace"] for directory, package in packages.items()} == {
        "": "", "crates/base": "", "crates/web-api": "", "tools/gen": "",
        # excluded, and outside the workspace's member globs but a path dependency of a member below its directory
        "crates/old": "crates/old", "far": ""}
    assert guard.project_map["rust_crates"]["crates"] == {"base": ["crates/base"], "far": ["far"],
                                                          "old": ["crates/old"], "web_api": ["crates/web-api"]}


# ---------- project_map ----------

def test_the_scan_records_the_crate_model(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n', "src/lib.rs": "mod a;\n", "src/a.rs": ""})
    project_map = ProjectScanner(root, "rust", gitignore=None).scan()
    model = project_map["rust_crates"]
    assert model["modules"] == {"src/lib.rs": {"": "src/lib.rs", "a": "src/a.rs"}}
    assert model["manifests"][""]["name"] == "p"
    assert project_rust_crates(project_map, None) == model
    without = {key: value for key, value in project_map.items() if key != "rust_crates"}
    assert project_rust_crates(without, root) == model
    assert project_rust_crates(without, None)["modules"] == {"src/lib.rs": {"": "src/lib.rs", "a": "src/a.rs"}}


def test_a_project_without_rust_files_has_an_empty_crate_model(tmp_path):
    root = _write(tmp_path, {"Cargo.toml": '[package]\nname = "p"\n', "app.py": "x = 1\n"})
    assert ProjectScanner(root, "python", gitignore=None).scan()["rust_crates"] == empty_crate_model()


# ---------- Linear time ----------

def _generated(count: int) -> tuple:
    """count modules declared by lib.rs, each declaring a child, and count / 10 workspace member packages"""
    entries = [_entry("src/lib.rs", [(f"m{i}", "file", "") for i in range(count)], ["x0"])]
    for i in range(count):
        entries.append(_entry(f"src/m{i}.rs", [("child", "file", "")]))
        entries.append(_entry(f"src/m{i}/child.rs", classes=["X"]))
    manifests = {"": parse_manifest('[package]\nname = "root"\n\n[workspace]\nmembers = ["crates/*"]\n')}
    for i in range(count // 10):
        manifests[f"crates/c{i}"] = parse_manifest(f'[package]\nname = "c{i}"\n\n[dependencies]\nroot = {{ path = "../.." }}\n')
        entries.append(_entry(f"crates/c{i}/src/lib.rs"))
    return entries, manifests


def test_the_crate_model_takes_linear_time_in_the_number_of_files():
    entries, manifests = _generated(3000)
    best = None
    for _ in range(3):
        started = time.perf_counter()
        model = build_crate_model(entries, manifests)
        took = time.perf_counter() - started
        best = took if best is None else min(best, took)
    assert len(model["modules"]["src/lib.rs"]) == 6001 and len(model["crates"]) == 301
    assert best < 1.0, f"{best:.2f}s"


def test_reading_a_long_manifest_takes_linear_time():
    """Four times the dependencies take at most eight times as long, the fastest of five runs each, with the baseline
    counted as at least 100 milliseconds"""
    def manifest(count: int) -> str:
        return "[package]\nname = \"p\"\n[dependencies]\n" + "".join(
            f'd{i} = {{ version = "1", features = ["a", "b"] }}\n' for i in range(count))

    def best(text: str) -> float:
        return fastest(parse_manifest, text)

    assert len(parse_manifest(manifest(20000))["dependencies"]) == 20000
    small, large = best(manifest(5000)), best(manifest(20000))
    assert large < 8 * max(small, 0.1), f"5,000 took {small:.3f}s, 20,000 took {large:.3f}s"


PACKAGE = {
    "Cargo.toml": '[package]\nname = "my-app"\n\n[dependencies]\ntokio = { version = "1", features = ["full"] }\n',
    "src/lib.rs": "pub mod a;\npub mod b;\nmod quiet;\npub use a::Y;\npub struct Root;\n",
    "src/a.rs": ("use crate::b::X;\nuse super::b;\nuse tokio::net::TcpStream;\npub struct Y;\n"
                 "pub mod nested;\nmod inner { use super::Y; }\n"),
    "src/a/nested.rs": "use super::super::b::X;\nuse super::super::super::x::Gone;\n",
    "src/b.rs": "use super::a::Y;\npub struct X;\n#[cfg(test)]\nmod tests;\n",
    "src/b/tests.rs": "use super::*;\n",
    "src/quiet.rs": "",
    "src/main.rs": "mod cli;\nuse my_app::a::Y;\nuse crate::cli::Opts;\nuse crate::Thing;\nstruct Thing;\n",
    "src/cli.rs": "pub struct Opts;\n",
}


def _index(tmp_path, files=PACKAGE):
    guard = Headrace(str(_write(tmp_path, files)), language="rust")
    return guard, ResolutionContext.from_project_map(guard.project_map, guard.project_path).rust_crates


def test_resolution_takes_linear_time_in_the_number_of_files_and_the_length_of_the_paths():
    entries, manifests = _generated(3000)
    index = RustModuleIndex(build_crate_model(entries, manifests), entries, {entry["path"]: [] for entry in entries})
    paths = [(f"src/m{i}.rs", f"crate::m{(i + 1) % 3000}::child::X") for i in range(3000)]
    paths += [(f"src/m{i}/child.rs", f"super::super::m{i}") for i in range(3000)]
    paths += [("crates/c1/src/lib.rs", "root::" + "::".join(f"x{i}" for i in range(100000)))]
    best = None
    for _ in range(3):
        started = time.perf_counter()
        found = [index.targets(path, importer) for importer, path in paths]
        took = time.perf_counter() - started
        best = took if best is None else min(best, took)
    assert found[0] == ["src/m1/child.rs"] and found[3000] == ["src/m0.rs"] and found[-1] == ["src/lib.rs"]
    assert best < 1.0, f"{best:.2f}s"
