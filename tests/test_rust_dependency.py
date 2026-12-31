"""Rust dependencies.

Layer dependencies: a use path is resolved through the module index of the project's crates (see
test_rust_crates_resolution.py) to the file of the module it names, and its layer is that file's layer; the violation
reads as for the other languages, with the path as written. A mod name; declaration builds the module tree and is no
dependency, so a declaration of a module whose file lies in a forbidden layer is not reported (design section 5).
forbidden_packages entries match Rust paths by crate-name prefix on "::" segments, only for paths outside the project
(std, core, alloc and the dependencies; crate::, self::, super:: and the project's own crates never match). The
single-file paths resolve against the project's crate model too: from the scan results, or from disk when there are
none, and with a scope from every Rust file and Cargo.toml on disk."""
import os
from pathlib import Path


from headrace import Headrace
from headrace.checker import DependencyChecker
from headrace.rust_crates import RustModuleIndex, build_crate_model, parse_manifest
from headrace.sync import ResolutionContext

LAYER_RULES = """layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: [services]
  - name: services
    pattern: "src/services/**"
"""

VIEW = "src/views/mod.rs"
VIEW_CODE = (
    "use crate::services::S;\n"
    "use super::services::helper::{assist, Assist};\n"
    "use std::fmt;\n"
    "use tokio::net::TcpStream;\n"
    "use crate::views::page::Page;\n"
    "pub mod page;\n"
    '#[path = "../services/extra.rs"]\n'
    "mod extra;\n"
    "pub use crate::services::Reexported;\n"
)

LAYERED = {
    "Cargo.toml": '[package]\nname = "app"\n\n[dependencies]\ntokio = "1"\n',
    ".headrace/rules.yaml": LAYER_RULES,
    "src/lib.rs": "pub mod views;\npub mod services;\n",
    VIEW: VIEW_CODE,
    "src/views/page.rs": "pub struct Page;\n",
    "src/services/mod.rs": "pub mod helper;\npub struct S;\npub struct Reexported;\n",
    "src/services/helper.rs": "pub fn assist() {}\npub struct Assist;\n",
    "src/services/extra.rs": "",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _guard(tmp_path, files) -> Headrace:
    return Headrace(str(_write(tmp_path, files)), language="rust")


def _dependency(result):
    return [(v.line, v.message) for v in result.violations if v.type == "dependency"]


def _forbidden(imported: str) -> str:
    return f"dependency from the 'views' layer on the 'services' layer is forbidden ({imported})"


EXPECTED = [
    (1, _forbidden("crate::services::S")),
    (2, _forbidden("super::services::helper::assist")),
    (9, _forbidden("crate::services::Reexported")),
]


# ---------- Layer dependencies ----------

def test_rust_file_importing_a_forbidden_layer_is_reported(tmp_path):
    guard = _guard(tmp_path, LAYERED)
    assert _dependency(guard.check_file(VIEW)) == EXPECTED


def test_a_file_being_written_is_checked_against_the_scan_results(tmp_path):
    guard = _guard(tmp_path, LAYERED)
    code = "use super::super::services::S;\nuse crate::views::page::Page;\n"
    assert _dependency(guard.check_new_code("src/views/new.rs", code)) == [
        (1, _forbidden("super::super::services::S"))]


def test_without_scan_results_the_crate_model_is_read_from_disk(tmp_path):
    guard = _guard(tmp_path, LAYERED)
    assert _dependency(guard._checker.check_new_code(VIEW, VIEW_CODE, {})) == EXPECTED
    code = "use app::services::S;\n"
    assert _dependency(guard._checker.check_new_code("src/views/other.rs", code, {})) == [
        (1, _forbidden("app::services::S"))]


def test_dependency_checker_on_its_own_takes_a_resolution_context():
    layers = [{"name": "views", "pattern": "src/views/**", "forbidden_dependencies": ["services"]},
              {"name": "services", "pattern": "src/services/**"}]
    entries = [{"path": "src/lib.rs", "modules": [["views", "file", ""], ["services", "file", ""]]},
               {"path": "src/views.rs"}, {"path": "src/services/mod.rs"}]
    model = build_crate_model(entries, {"": parse_manifest('[package]\nname = "app"\n')})
    context = ResolutionContext(rust_crates=RustModuleIndex(model, entries))
    code = "use crate::services::S;\n"
    for resolution in (context, lambda: context):
        checker = DependencyChecker(layers, "rust", resolution=resolution)
        assert [(v.line, v.message) for v in checker.check("src/views/v.rs", code, {})] == [(1, _forbidden(
            "crate::services::S"))]
    assert DependencyChecker(layers, "rust").check("src/views/v.rs", code, {}) == []
    # Scan results without a crate model: their files, over the manifests of the context given
    checker = DependencyChecker(layers, "rust", resolution=context)
    assert [(v.line, v.message) for v in checker.check("src/views/v.rs", "use app::services::S;\n",
                                                        {"files": entries})] == [(1, _forbidden("app::services::S"))]


def test_imports_of_allowed_layers_external_crates_and_unresolved_paths_are_not_reported(tmp_path):
    files = {**LAYERED, VIEW: ("use crate::views::page::Page;\nuse serde::Serialize;\nuse crate::missing::X;\n"
                               "use super::super::Gone;\nuse self::page::Page as P;\n")}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file(VIEW)) == []


def test_a_crate_path_that_names_nothing_in_the_crate_root_is_judged_by_no_layer(tmp_path):
    """The crate root in a layer: crate::missing::X names nothing lib.rs declares or re-exports, so it reaches no
    file (no violation, no graph.json link), while crate::Root still reaches lib.rs"""
    rules = ('layers:\n  - name: root\n    pattern: "src/lib.rs"\n  - name: views\n    pattern: "src/views/**"\n'
             '    forbidden_dependencies: [root]\n')
    files = {"Cargo.toml": '[package]\nname = "app"\n', ".headrace/rules.yaml": rules,
             "src/lib.rs": "pub mod views;\npub struct Root;\n",
             VIEW: "pub mod page;\nuse crate::missing::X;\n", "src/views/page.rs": "use crate::Root;\n"}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file(VIEW)) == []
    assert _dependency(guard.check_file("src/views/page.rs")) == [
        (1, "dependency from the 'views' layer on the 'root' layer is forbidden (crate::Root)")]
    assert guard.dep_checker.layer_of_import(VIEW, "crate::missing::X", guard.project_map) == "unknown"
    from headrace.sync import SyncManager
    assert SyncManager(str(guard.project_path)).export(guard).success
    import json
    graph = json.loads((guard.project_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))
    links = sorted((link["source"], link["target"]) for link in graph["links"] if link["relation"] == "imports")
    assert links == [("src/views/page.rs", "src/lib.rs")]


def test_layer_of_import_and_layer_cycles_for_rust(tmp_path):
    files = {**LAYERED, "src/services/mod.rs": "pub mod helper;\nuse crate::views::page::Page;\npub struct S;\n"}
    guard = _guard(tmp_path, files)
    checker = guard.dep_checker
    assert checker.layer_of_import(VIEW, "crate::services::S", guard.project_map) == "services"
    assert checker.layer_of_import(VIEW, "super::services::helper::assist", guard.project_map) == "services"
    assert checker.layer_of_import(VIEW, "self::page", guard.project_map) == "views"
    assert checker.layer_of_import(VIEW, "tokio::net::TcpStream", guard.project_map) == "unknown"
    assert ("services", "views") in checker.layer_edges(guard.project_map)
    assert guard.get_dependency_report()["layer_cycles"] == [["services", "views"]]


def test_the_layer_check_supports_rust():
    assert DependencyChecker.supports("rust")


def test_a_workspace_member_importing_a_forbidden_layer_of_another_member(tmp_path):
    rules = ("layers:\n  - name: core\n    pattern: \"crates/core/**\"\n    forbidden_dependencies: [web]\n"
             "  - name: web\n    pattern: \"crates/web/**\"\n")
    files = {
        "Cargo.toml": '[workspace]\nmembers = ["crates/*"]\n',
        ".headrace/rules.yaml": rules,
        "crates/core/Cargo.toml": '[package]\nname = "core-types"\n\n[dependencies]\nweb = { path = "../web" }\n',
        "crates/core/src/lib.rs": "use web::Handler;\npub struct User;\n",
        "crates/web/Cargo.toml": '[package]\nname = "web"\n\n[dependencies]\ncore-types = { path = "../core" }\n',
        "crates/web/src/lib.rs": "use core_types::User;\npub struct Handler;\n",
    }
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("crates/core/src/lib.rs")) == [
        (1, "dependency from the 'core' layer on the 'web' layer is forbidden (web::Handler)")]


# ---------- Forbidden packages ----------

PACKAGE_RULES = LAYER_RULES.replace(
    "    forbidden_dependencies: [services]\n",
    "    forbidden_dependencies: [services]\n    forbidden_packages: [std::process]\n",
) + "forbidden_packages: [tokio, crate, app, services, std::proc]\n"

PACKAGE_CODE = (
    "use tokio::net::TcpStream;\n"
    "use tokio;\n"
    "use ::tokio::sync::{mpsc, oneshot};\n"
    "use tokio_util::codec;\n"
    "use std::process::Command;\n"
    "use std::process;\n"
    "use std::fmt;\n"
    "use crate::services::S;\n"
    "use app::services::S as Other;\n"
    "extern crate tokio;\n"
)


def test_forbidden_packages_match_rust_paths_on_crate_name_segments(tmp_path):
    files = {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES, "src/views/repo.rs": PACKAGE_CODE}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("src/views/repo.rs")) == [
        # The layer dependencies first, then the packages (as for every language); crate::, services (no external
        # crate) and the project's own crate app are no packages
        (8, _forbidden("crate::services::S")),
        (9, _forbidden("app::services::S")),
        (1, "no file may import the package 'tokio' (imported as 'tokio::net::TcpStream')"),
        (2, "no file may import the package 'tokio' (imported as 'tokio')"),
        (3, "no file may import the package 'tokio' (imported as '::tokio::sync::mpsc')"),
        (5, "layer 'views' must not import the package 'std::process' (imported as 'std::process::Command')"),
        (6, "layer 'views' must not import the package 'std::process' (imported as 'std::process')"),
        (10, "no file may import the package 'tokio' (imported as 'tokio')"),
    ]


def test_top_level_forbidden_packages_apply_to_rust_files_in_no_layer(tmp_path):
    files = {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES, "src/tools.rs": "use std::process::Command;\n"
             "use tokio::fs;\n"}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("src/tools.rs")) == [
        (2, "no file may import the package 'tokio' (imported as 'tokio::fs')")]


def test_forbidden_packages_apply_to_a_file_being_written(tmp_path):
    files = {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES}
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_new_code("src/views/new.rs", "use std::process::Child;\n")) == [
        (1, "layer 'views' must not import the package 'std::process' (imported as 'std::process::Child')")]


# ---------- The check_dependency tool ----------

def _tool():
    from headrace.tools import get_all_tools
    return next(t for t in get_all_tools() if t.get_name() == "check_dependency")


def test_check_dependency_tool_accepts_rust_paths(tmp_path):
    guard = _guard(tmp_path, {**LAYERED, ".headrace/rules.yaml": PACKAGE_RULES})
    for target, layer, forbidden in (("crate::services::S", "services", True),
                                     ("super::services::helper", "services", True),
                                     ("app::services::S", "services", True),
                                     ("crate::views::page::Page", "views", False),
                                     ("tokio::net::TcpStream", "unknown", True),
                                     ("std::process::Command", "unknown", True),
                                     ("std::fmt", "unknown", False),
                                     ("src/services/mod.rs", "services", True)):
        result = _tool().execute_tool(guard, {"source": VIEW, "target": target})
        assert (result["target"], result["target_layer"], result["is_forbidden"]) == (target, layer, forbidden), \
            target
    result = _tool().execute_tool(guard, {"source": VIEW, "target": "tokio::net::TcpStream"})
    assert result["recommendation"] == "no file may import the package 'tokio' (imported as 'tokio::net::TcpStream')"


# ---------- Scope ----------

SCOPED = {**LAYERED, ".headrace/rules.yaml": LAYER_RULES + 'scope: ["src/views/**"]\n'}


def test_imports_of_files_outside_scope_resolve(tmp_path):
    guard = _guard(tmp_path, SCOPED)
    assert {entry["path"] for entry in guard.project_map["files"]} == {VIEW, "src/views/page.rs"}
    assert _dependency(guard.check_file(VIEW)) == EXPECTED
    assert _dependency(guard.check_new_code("src/views/new.rs", "use crate::services::S;\n")) == [
        (1, _forbidden("crate::services::S"))]


def test_files_and_manifests_outside_scope_are_read_again_when_they_change(tmp_path):
    guard = _guard(tmp_path, SCOPED)
    code = "use crate::services::S;\nuse engine::Run;\n"
    assert _dependency(guard.check_new_code("src/views/new.rs", code)) == [(1, _forbidden("crate::services::S"))]
    # services moves out of the module tree (lib.rs declares it no more, and its file goes) ...
    lib = tmp_path / "src/lib.rs"
    lib.write_text("pub mod views;\n", encoding="utf-8")
    for rel in ("src/services/mod.rs", "src/services/helper.rs", "src/services/extra.rs"):
        (tmp_path / rel).unlink()
    assert _dependency(guard.check_new_code("src/views/new.rs", code)) == []
    # ... and a new workspace member named engine appears, with only its Cargo.toml making it a crate
    # (app declares engine, so the member named engine is a crate app may name)
    _write(tmp_path, {"Cargo.toml": '[package]\nname = "app"\n\n[dependencies]\nengine = "0.1"\n\n[workspace]\n'
                                    'members = ["src/services/engine"]\n',
                      "src/services/engine/Cargo.toml": '[package]\nname = "engin"\n',
                      "src/services/engine/src/lib.rs": "pub struct Run;\n"})
    assert _dependency(guard.check_new_code("src/views/new.rs", code)) == []
    manifest = tmp_path / "src/services/engine/Cargo.toml"
    manifest.write_text('[package]\nname = "engine"\n', encoding="utf-8")
    os.utime(manifest, ns=(manifest.stat().st_atime_ns, manifest.stat().st_mtime_ns + 5_000_000_000))
    assert _dependency(guard.check_new_code("src/views/new.rs", code)) == [(2, _forbidden("engine::Run"))]


# ---------- skipped_checks ----------

def _layer_notes(result):
    return [note for note in result.skipped_checks if note.startswith("layer dependencies")]


def test_rust_file_in_a_layer_has_no_layer_note(tmp_path):
    assert _layer_notes(_guard(tmp_path, LAYERED).check_file(VIEW)) == []


def test_rust_file_in_no_layer_has_the_no_match_note(tmp_path):
    assert _layer_notes(_guard(tmp_path, LAYERED).check_file("src/lib.rs")) == [
        "layer dependencies (the file matches no layer)"]


def test_a_rust_path_is_a_valid_forbidden_packages_item(tmp_path, caplog):
    """The names that are no Rust path make a refusal of the rules file (design K1, line A1), which names each, where
    they were dropped; the Rust paths are kept"""
    import logging
    from headrace.config import ConfigManager
    _write(tmp_path / "valid", {".headrace/rules.yaml": "forbidden_packages: [std::process, tokio]\n"})
    assert ConfigManager(tmp_path / "valid").config["forbidden_packages"] == ["std::process", "tokio"]
    rules = ("forbidden_packages: [std::process, tokio, 'a:b', '::x', 'x::', 'a::::b', 'a::b.c', 'a:::b', "
             "'r#async::x', 'std::process::*']\n")
    _write(tmp_path / "invalid", {".headrace/rules.yaml": rules})
    with caplog.at_level(logging.WARNING, logger="headrace"):
        manager = ConfigManager(tmp_path / "invalid")
        manager.config
    refused = [r.getMessage() for r in caplog.records if "a mistake in it would loosen the gate" in r.getMessage()]
    assert manager.loaded_from is None and len(refused) == 1, refused
    assert ("which holds what names no package: 'a:b', '::x', 'x::', 'a::::b', 'a::b.c', 'a:::b', 'r#async::x', "
            "'std::process::*'; " in refused[0]), refused


def test_the_disk_fallback_of_a_scoped_project_follows_the_rule_of_a_full_scan(tmp_path):
    """With a scope, the files outside it are read from disk together with their use paths: a name the file of the
    module prefix neither declares nor re-exports reaches no file, and a re-exported one reaches the file that defines
    it, as with a full scan"""
    services = "pub mod helper;\npub struct S;\npub use crate::views::page::Page;\n"
    code = "use crate::services::Missing;\nuse crate::services::Page;\nuse crate::services::S;\n"
    expected = [(3, _forbidden("crate::services::S"))]
    for rules, where in ((LAYER_RULES + 'scope: ["src/views/**"]\n', "scoped"), (LAYER_RULES, "full")):
        files = {**LAYERED, ".headrace/rules.yaml": rules, "src/services/mod.rs": services}
        guard = _guard(tmp_path / where, files)
        assert _dependency(guard.check_new_code("src/views/new.rs", code)) == expected, where


# ---------- Review round 2: the extern prelude ----------

PRELUDE_RULES = """layers:
  - name: views
    pattern: "src/views/**"
    forbidden_packages: [{entry}]
"""

PRELUDE = {
    "Cargo.toml": '[package]\nname = "p3"\n\n[dependencies]\ntokio = "1"\n',
    "src/lib.rs": "extern crate tokio as tk;\npub mod views;\n",
    "src/views/mod.rs": "pub mod w;\n",
    "src/views/w.rs": ("use tk::sync::Mutex;\nuse crate::tk::net::TcpStream;\nuse p3::tk::time::sleep;\n"
                       "use tokio::fs;\nuse crate::views;\n"),
}


def test_forbidden_packages_see_the_crate_an_extern_crate_alias_of_the_crate_root_names(tmp_path):
    guard = _guard(tmp_path, {**PRELUDE, ".headrace/rules.yaml": PRELUDE_RULES.format(entry="tokio")})
    expected = [(line, f"layer 'views' must not import the package 'tokio' (imported as '{written}')")
                for line, written in ((1, "tk::sync::Mutex"), (2, "crate::tk::net::TcpStream"),
                                      (3, "p3::tk::time::sleep"), (4, "tokio::fs"))]
    assert _dependency(guard.check_file("src/views/w.rs")) == expected
    assert _dependency(guard.check_new_code("src/views/n.rs", PRELUDE["src/views/w.rs"])) == expected
    violation = guard.dep_checker.forbidden_package("src/views/mod.rs", "crate::tk::net::TcpStream",
                                                    guard.project_map)
    assert violation is not None and "'tokio'" in violation.message


def test_forbidden_packages_do_not_match_the_alias_name_itself(tmp_path):
    guard = _guard(tmp_path, {**PRELUDE, ".headrace/rules.yaml": PRELUDE_RULES.format(entry="tk")})
    assert _dependency(guard.check_file("src/views/w.rs")) == []


def test_forbidden_packages_do_not_see_an_extern_crate_alias_written_in_a_function_body_of_the_crate_root(tmp_path):
    files = {**PRELUDE, ".headrace/rules.yaml": PRELUDE_RULES.format(entry="tokio"),
             "src/lib.rs": "pub mod views;\nfn f() {\n    extern crate tokio as tk;\n}\n",
             "src/views/w.rs": "use tk::sync::Mutex;\n"}
    assert _dependency(_guard(tmp_path, files).check_file("src/views/w.rs")) == []


def test_a_path_written_in_an_inline_module_is_judged_by_the_use_of_that_module(tmp_path):
    rules = """layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: [services]
  - name: services
    pattern: "src/services/**"
  - name: models
    pattern: "src/models/**"
"""
    files = {
        "Cargo.toml": '[package]\nname = "app"\n',
        ".headrace/rules.yaml": rules,
        "src/lib.rs": "pub mod views;\npub mod services;\npub mod models;\n",
        "src/models/mod.rs": "pub struct Thing;\n",
        "src/services/mod.rs": "pub struct Thing;\n",
        "src/views/mod.rs": ("use crate::models as x;\nuse x::Thing;\n#[cfg(test)]\nmod tests {\n"
                             "    use crate::services as x;\n    use x::Thing;\n}\n"),
    }
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file("src/views/mod.rs")) == [
        (5, _forbidden("crate::services")), (6, _forbidden("x::Thing"))]


def test_the_layer_edges_resolve_each_occurrence_in_the_inline_module_it_is_written_in(tmp_path):
    """x::t::T is written at file level (x = crate::models) and in mod inner (x = crate::services): the layer check,
    the file edges, the layer edges and the dependency report agree on each occurrence, so the inline-module
    occurrence closes the layer cycle views -> services -> views"""
    rules = """layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: [services]
  - name: services
    pattern: "src/services/t.rs"
  - name: models
    pattern: "src/models/t.rs"
"""
    files = {
        "Cargo.toml": '[package]\nname = "app"\n',
        ".headrace/rules.yaml": rules,
        "src/lib.rs": "pub mod views;\npub mod services;\npub mod models;\n",
        "src/models/mod.rs": "pub mod t;\n",
        "src/models/t.rs": "pub struct T;\n",
        "src/services/mod.rs": "pub mod t;\n",
        "src/services/t.rs": "use crate::views::V;\npub struct T;\n",
        VIEW: ("pub struct V;\nuse crate::models as x;\nuse x::t::T;\nmod inner {\n"
               "    use crate::services as x;\n    use x::t::T;\n}\n"),
    }
    guard = _guard(tmp_path, files)
    assert _dependency(guard.check_file(VIEW)) == [(6, _forbidden("x::t::T"))]
    edges = guard._checker.file_import_edges(guard.project_map)
    assert (VIEW, "src/models/t.rs") in edges and (VIEW, "src/services/t.rs") in edges
    layer_edges = guard.dep_checker.layer_edges(guard.project_map)
    assert ("views", "models") in layer_edges and ("views", "services") in layer_edges
    report = guard.get_dependency_report()
    assert report["file_cycles"] == [["src/services/t.rs", VIEW]]
    assert report["layer_cycles"] == [["services", "views"]]
