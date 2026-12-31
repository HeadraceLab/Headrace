"""A path into another crate of the workspace links only through a declared dependency (ruling R5 of the Rust wave):
the importing file's package declares that crate (any dependency table, a [target.*] one, workspace inheritance, a
path dependency, a renamed package with a path) or it is the package's own library; and a target a manifest declares
with a path ([[example]], [[test]], [[bench]], [[bin]]) belongs to the package that declares it."""
from pathlib import Path

from headrace import Headrace
from headrace.rust_module_index import RustModuleIndex
from headrace.sync import ResolutionContext

WORKSPACE = '[workspace]\nmembers = ["a", "b"]\n'
ALPHA = '[package]\nname = "alpha"\nversion = "0.1.0"\n'


def _index(root: Path, files: dict):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    guard = Headrace(str(root), language="rust")
    return guard, ResolutionContext.from_project_map(guard.project_map, guard.project_path).rust_crates


def _beta(manifest_tail: str = "") -> dict:
    return {"Cargo.toml": WORKSPACE, "a/Cargo.toml": ALPHA, "a/src/lib.rs": "pub struct Thing;\n",
            "b/Cargo.toml": '[package]\nname = "beta"\nversion = "0.1.0"\n' + manifest_tail,
            "b/src/lib.rs": "use alpha::Thing;\n"}


def test_a_member_the_package_does_not_declare_is_no_link(tmp_path):
    """tauri's template files and quote! bodies name a member their package does not depend on"""
    _, index = _index(tmp_path, _beta())
    assert index.targets("alpha::Thing", "b/src/lib.rs") == []
    assert index.is_external("alpha::Thing", "b/src/lib.rs")


def test_a_member_declared_in_any_dependency_table_links(tmp_path):
    for number, tail in enumerate(('[dependencies]\nalpha = "0.1"\n', '[dev-dependencies]\nalpha = "0.1"\n',
                                   '[build-dependencies]\nalpha = "0.1"\n',
                                   "[target.'cfg(unix)'.dependencies]\nalpha = \"0.1\"\n",
                                   '[dependencies]\nalpha = { workspace = true }\n')):
        _, index = _index(tmp_path / str(number), _beta(tail))
        assert index.targets("alpha::Thing", "b/src/lib.rs") == ["a/src/lib.rs"], tail


def test_a_renamed_path_dependency_links_under_its_new_name(tmp_path):
    files = _beta('[dependencies]\nal = { package = "alpha", path = "../a" }\n')
    files["b/src/lib.rs"] = "use al::Thing;\n"
    _, index = _index(tmp_path, files)
    assert index.targets("al::Thing", "b/src/lib.rs") == ["a/src/lib.rs"]


def test_the_package_s_own_library_links_without_a_declaration(tmp_path):
    files = _beta()
    files["b/src/main.rs"] = "use beta::Own;\n"
    files["b/src/lib.rs"] = "pub struct Own;\n"
    _, index = _index(tmp_path, files)
    assert index.targets("beta::Own", "b/src/main.rs") == ["b/src/lib.rs"]


def test_a_target_declared_with_a_path_belongs_to_the_package_that_declares_it(tmp_path):
    """tauri: [[example]] path = "../../examples/commands/main.rs" in crates/tauri; the root is a virtual workspace"""
    files = {"Cargo.toml": WORKSPACE, "a/Cargo.toml": ALPHA + '\n[[example]]\nname = "demo"\npath = "../examples/demo/main.rs"\n',
             "a/src/lib.rs": "pub struct Thing;\n", "b/Cargo.toml": '[package]\nname = "beta"\nversion = "0.1.0"\n',
             "b/src/lib.rs": "pub struct Other;\n",
             "examples/demo/main.rs": "mod util;\nuse alpha::Thing;\nuse beta::Other;\nfn main() {}\n",
             "examples/demo/util.rs": "use alpha::Thing;\n"}
    _, index = _index(tmp_path, files)
    assert index.targets("alpha::Thing", "examples/demo/main.rs") == ["a/src/lib.rs"]
    assert index.targets("alpha::Thing", "examples/demo/util.rs") == ["a/src/lib.rs"]
    assert index.targets("beta::Other", "examples/demo/main.rs") == []


def test_a_crate_model_without_dependency_names_links_every_member_as_before(tmp_path):
    guard, index = _index(tmp_path, _beta())
    model = {**index.model, "packages": {directory: {key: value for key, value in info.items() if key != "dependencies"}
                                         for directory, info in index.model["packages"].items()}}
    old = RustModuleIndex(model, guard.project_map["files"], guard.project_map["imports"])
    assert old.targets("alpha::Thing", "b/src/lib.rs") == ["a/src/lib.rs"]


def test_a_package_with_other_dependencies_still_does_not_name_an_undeclared_member(tmp_path):
    """Review lens B, F1 (m14): declaring serde does not declare alpha"""
    _, index = _index(tmp_path, _beta('[dependencies]\nserde = "1"\n'))
    assert index.targets("alpha::Thing", "b/src/lib.rs") == []
