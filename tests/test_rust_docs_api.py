"""docs/CONTRIBUTING.md, the statements on `mod` declarations and on edges to an ancestor module's file, and the
Python API of the Rust support in docs/API.md hold (split out of tests/test_rust_docs.py, which keeps the GUIDE
parts)."""
import _changelog
from headrace import Headrace
from headrace.checkers.base import is_code_file

from _rust_docs import ROOT, CONFIG, API, CONTRIBUTING, _section, _write, _unreleased
from test_rust_docs import _line


# ---------- docs/CONTRIBUTING.md and the code files ----------

def test_contributing_names_the_rust_modules():
    section = _section(CONTRIBUTING, "## Adding or changing language support")
    assert "`RUST_SUFFIXES`" in section and "`rust_symbols.py`" in section
    assert not is_code_file("Cargo.toml", "rust") and is_code_file("src/lib.rs", "rust")


def test_the_documents_say_mod_declarations_are_no_dependencies(tmp_path):
    """GUIDE "Rust recognition is approximate", CONFIG.md section 2 and the CHANGELOG resolution entry: only use paths
    are dependencies (design section 5), as the scan records them"""
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    config = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    changelog = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert ("Only `use` paths are dependencies: a `mod name;` declaration builds the module tree the paths resolve "
            "through and is no edge") in readme
    assert "A `mod name;` declaration builds the module tree that the paths resolve through and is not a dependency" in config
    assert "a `mod name;` declaration builds the module tree and is no dependency" in changelog
    for text in (readme, config, changelog):
        assert "declaration is a dependency of the declaring file" not in text
    from headrace import Headrace
    for rel, code in (("Cargo.toml", '[package]\nname = "app"\n'), ("src/lib.rs", "pub mod printer;\n"),
                      ("src/printer/mod.rs", "mod color;\npub struct Settings;\n"),
                      ("src/printer/color.rs", "use crate::printer::Settings;\n")):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(code, encoding="utf-8")
    guard = Headrace(str(tmp_path), language="rust")
    assert guard.project_map["imports"]["src/printer/mod.rs"] == []
    assert guard.get_dependency_report()["file_cycles"] == []


def _config_readme_and_api_state_the_ancestor_rule(readme, config, api, held, decl, glob, macro):
    assert ("In file-level cycles, a file's dependency on " + held + " (the `name.rs` or `name/mod.rs` of its parent "
            "or of a module further up, the crate root, or the file an inline ancestor module is written in") in config
    assert "counts for no cycle when every name the file takes from it is " + decl + " (`use super::slope;` with " \
           "`fn slope` in the parent; " + macro + ")" in config
    assert "or when the file " + glob + " (`use super::*;`, `use crate::parent;`)" in config
    assert "and so does a dependency that names the module of a file whose `use` paths reach other files" in config
    assert ("A dependency that carries a name the ancestor's file only passes on (through a glob re-export such as "
            "`pub use a::*;` whose globs lead to several defining modules or none, or a re-export inside an inline "
            "module) counts for cycles as any other") in config
    # The Rust wave (F23, W1, lens B ruling 6): test code counts for no file cycle and stays a dependency
    assert ("A Rust dependency whose every `use` is test code (a `use` whose `#[cfg(...)]`, on the `use` itself or on an "
            "enclosing module, block, or file, requires `test`") in config
    assert ("counts for no file-level cycle, and so does every dependency among the files of an integration-test "
            "crate, since each of their `use` paths is test code") in config
    assert "`test_code_edges`, the edges of Rust files whose every `use` that reaches the target is test code" in api
    assert ("Cycles read from a graph.json file that Headrace exported (`graph_json_cycles`, `visualize --source "
            "graph-json`) leave these dependencies out through the `cycles` mark of their links; in any other "
            "graph.json file every link counts.") in config
    row = next(line for line in readme.splitlines() if line.startswith("| Circular dependencies |"))
    assert "in Rust, a file's dependency on " + held + " (its parent's file, the crate root) counts for no " \
           "file-level cycle when every name it takes from that file is " + decl + " (" + macro + "), or it " + glob in row
    assert "a dependency that carries a name the ancestor's file only passes on (a glob re-export" in row
    assert ("a dependency whose every `use` is test code (under a `#[cfg(...)]` that requires `test`, inside a test "
            "function, or in a file of a test target) counts for none") in row
    assert ("A `use` that points to " + held + " (the crate root included) is an edge in `dependency_report`, the "
            "dependency graph, graph.json, and the layer check, and counts for no file-level cycle when every name it "
            "takes is " + decl + " (" + macro + "), or it " + glob) in readme
    assert ("a `use` that reaches a name the ancestor's file only passes on (`pub use a::*;` whose globs lead to several "
            "defining modules or none) counts for cycles; a `use` that only test code compiles") in readme
    assert "a link to " + held + " (its parent's file, a module further up, or the crate root) counts for no " \
           "file-level cycle when every name the importing file takes through it is " + decl + " (" + macro + "), or " \
           "the importing " \
           "file " + glob in readme
    assert "counts for no cycle when every name the importer takes through it is " + decl + " (" + macro + "), or " \
           "the importer " + \
        glob.replace("the importing file and its", "the importer and its") in api
    assert "`rust_cycles.ancestor_edges(edges, index, project_map)`, by `RustModuleIndex.holds_ancestor(importer, " \
           "target)`); an edge that carries a name the file only passes on counts as any other" in api
    assert "`build_dep_graph` sets `ancestor_edges`" in api


def _changelog_states_the_ancestor_rule(config, unreleased, u1_decl, u1_glob, macro):
    assert "- Rust file cycles leave out the edge from a file to the file of one of its own ancestor modules" in unreleased
    assert "steps down once, at the first scan after the upgrade" in unreleased
    assert "when every name the file takes from it is " + u1_decl + " (" + macro + "), or the file " + u1_glob in unreleased
    # U1b: the holes (M1, M2), the name-by-name rule (E1 without its two optional pieces), raw identifiers in use paths
    assert ("- Rust file cycles keep a parent/child pair when the parent's module may hold more than the parent "
            "declares") in unreleased
    assert "- Rust file cycles read the edge from a file to the file of one of its own ancestor modules name by name" \
        in unreleased
    assert "steps down once more, at the first scan after the upgrade" in unreleased
    assert "- Rust `use` paths written with raw identifiers (`crate::r#async::Dispatcher`" in unreleased
    assert "and so does an edge that names the module of a file whose `use` paths reach other files" in unreleased
    assert "and a parent that glob-re-exports other modules keeps its parent/child pairs in the cycle search" in unreleased
    assert "so a parent that glob-re-exports other modules keeps its parent/child pairs in the cycle search" in config
    assert "so a cycle between sibling modules through such a dependency keeps its group of files in the cycle " \
           "report" in unreleased
    assert ("a cycle between sibling modules that runs through such a dependency keeps its group of files in the cycle "
            "report (one cycle is reported per group)") in config


def _an_edge_to_the_parents_file_counts_for_no_cycle(tmp_path):
    from headrace.dep_graph import build_dep_graph
    from headrace.graph_json import GraphJsonReader, GraphJsonVisualizer
    from headrace.rust_cycles import ancestor_edges
    from headrace.sync import SyncManager
    for rel, code in (("Cargo.toml", '[package]\nname = "app"\n'), ("src/lib.rs", "pub mod drift;\n"),
                      ("src/drift.rs", "mod cochange;\npub use cochange::finish;\npub fn slope() {}\n"),
                      ("src/drift/cochange.rs", "use super::slope;\npub fn finish() {}\n")):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(code, encoding="utf-8")
    guard = Headrace(str(tmp_path), language="rust")
    pair = [("src/drift.rs", "src/drift/cochange.rs"), ("src/drift/cochange.rs", "src/drift.rs")]
    assert sorted(guard._checker.file_import_edges(guard.project_map)) == pair
    assert guard.dependency_cycles() == [] and guard.get_dependency_report()["total_cycles"] == 0
    graph = build_dep_graph(str(tmp_path), project_map=guard.project_map, gitignore=None)
    assert graph.ancestor_edges == {pair[1]} and graph.to_json()["cycles"] == []
    index = guard._checker._import_resolver(guard.project_map).context.rust_crates
    assert ancestor_edges(pair, index, guard.project_map) == {pair[1]} and index.holds_ancestor(*pair[1])
    assert SyncManager(str(tmp_path)).export(guard).success
    reader = GraphJsonReader(str(tmp_path))
    assert reader.load(str(tmp_path / ".headrace" / "graph.json"))
    assert GraphJsonVisualizer(reader).detect_cycles() == []


def _the_review_examples_are_reported_as_the_sentences_say(tmp_path):
    # The review's F1 example: b.rs takes A, which lib.rs only passes on through its glob re-export of a
    facade = tmp_path / "facade"
    for rel, code in (("Cargo.toml", '[package]\nname = "app"\n'),
                      ("src/lib.rs", "mod a;\nmod b;\npub use a::*;\npub use b::*;\n"),
                      ("src/a.rs", "use crate::b::B;\npub struct A;\n"), ("src/b.rs", "use crate::A;\npub struct B;\n")):
        (facade / rel).parent.mkdir(parents=True, exist_ok=True)
        (facade / rel).write_text(code, encoding="utf-8")
    # Since the Rust wave (ruling R3, row F24) b's crate::A follows lib.rs's glob to a.rs: the sibling cycle itself
    assert Headrace(str(facade), language="rust").dependency_cycles() == [["src/a.rs", "src/b.rs"]]
    # R1: b names the module p, whose file passes a's A on; R2: A is declared only inside an inline module of lib.rs
    for name, files, cycles in (
            ("r1", (("src/lib.rs", "mod p;\n"), ("src/p.rs", "mod a;\nmod b;\npub use self::a::*;\npub use self::b::*;\n"),
                    ("src/p/a.rs", "use crate::p::b::B;\npub struct A;\n"),
                    ("src/p/b.rs", "use crate::p;\npub struct B;\npub fn fb(_: p::A) {}\n")), [["src/p.rs", "src/p/b.rs"]]),
            ("r2", (("src/lib.rs", "mod a;\nmod b;\npub use a::*;\npub use b::*;\n#[cfg(test)]\nmod tests {\n    struct A;\n}\n"),
                    ("src/a.rs", "use crate::b::B;\npub struct A;\n"), ("src/b.rs", "use crate::A;\npub struct B;\n")),
             [["src/a.rs", "src/b.rs", "src/lib.rs"]]),
            # H1: lib.rs glob-re-exports consts and has an associated const MAX; user.rs takes consts' MAX
            ("h1", (("src/lib.rs", "mod consts;\nmod user;\npub use consts::*;\npub struct Limits;\n"
                                   "impl Limits { pub const MAX: u32 = 10; }\n"),
                    ("src/consts.rs", "use crate::user::User;\npub const MAX: u32 = 5;\npub fn check(_: &User) {}\n"),
                    ("src/user.rs", "use crate::MAX;\npub struct User;\npub fn cap() -> u32 { MAX }\n")),
             [["src/consts.rs", "src/user.rs", "src/lib.rs"]]),
            # X1: util.rs takes the macro log_it, which macros.rs exports and the crate root only names
            ("x1", (("src/lib.rs", "mod macros;\nmod util;\nuse macros::helper;\n"),
                    ("src/macros.rs", "use crate::util::Thing;\n#[macro_export]\nmacro_rules! log_it {\n    () => {};\n}\n"
                                      "pub fn helper(_: Thing) {}\n"),
                    ("src/util.rs", "use crate::log_it;\npub struct Thing;\n")),
             [["src/lib.rs", "src/macros.rs", "src/util.rs"]])):
        for rel, code in (("Cargo.toml", '[package]\nname = "app"\n'),) + files:
            (tmp_path / name / rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / name / rel).write_text(code, encoding="utf-8")
        assert Headrace(str(tmp_path / name), language="rust").dependency_cycles() == cycles


def test_the_documents_say_an_edge_to_an_ancestor_modules_file_counts_for_no_cycle(tmp_path):
    """CONFIG.md section 2, GUIDE (the cycles row, "Rust recognition is approximate", "Recognition of dependencies
    between files"), docs/API.md and the CHANGELOG (wishlist U1): a Rust file's edge to the file that holds one of its
    own ancestor modules counts for no file cycle when every name it takes from that file is declared there while that
    file binds it with no use, invokes no item macro and holds no glob of another file (or one reaching nothing), a
    #[macro_export] macro counting as declared in the file that defines it, or it globs that
    file or names its module while that file's uses stay in the importer's subtree; it stays a dependency; an edge that
    carries a passed-on name, or names the module of a file that uses other files, counts (the review's F1, R1 and R2
    examples, H1 and X1 are reported, each as the sentences say); cycles read from Headrace's own graph.json export
    leave the edge out through its cycles mark (ruling F22)"""
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    config = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    api = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    unreleased = _changelog.since("internal 0.1.1")
    held = "the file that holds one of its own ancestor modules in the same crate"
    decl = ("declared at that file's top level, test code aside, while no `use` at that file's level binds the name "
            "unless it names another crate, no `extern crate` binds it, that file invokes no item macro, and no glob "
            "`use` at that file's level can bring it (a glob can bring any name when it reaches nothing, or reaches a "
            "module declared twice with `#[path]`, a module whose file `#[cfg_attr(..., path = ...)]` chooses, the "
            "variants of an enum, or a module that invokes an item macro or binds the name itself)")
    glob = ("globs that file or names its module while that file invokes no item macro and its `use` paths, inside "
            "its inline modules too, reach only the importing file and its descendants")
    u1_decl = ("declared in that file while that file binds the name with no `use`, invokes no item macro, and holds no "
               "glob `use` that reaches another file or reaches nothing")
    u1_glob = ("globs that file or names its module while that file's `use` paths reach only the importing file and its "
               "descendants")
    macro = "a `#[macro_export]` macro counts as declared in the file that defines it"
    _config_readme_and_api_state_the_ancestor_rule(readme, config, api, held, decl, glob, macro)
    _changelog_states_the_ancestor_rule(config, unreleased, u1_decl, u1_glob, macro)
    _an_edge_to_the_parents_file_counts_for_no_cycle(tmp_path)
    _the_review_examples_are_reported_as_the_sentences_say(tmp_path)


# ---------- docs/API.md: the Python API of the Rust support ----------

def _api():
    return (ROOT / "docs" / "API.md").read_text(encoding="utf-8")


def test_api_documents_the_rust_crate_model_and_its_index():
    from headrace.rust_crates import RustModuleIndex, build_crate_model, parse_manifest
    from headrace.sync import ResolutionContext
    api = _api()
    block = api[api.index("### ImportResolver"):api.index("## Enforcement layer")]
    paragraph = next(line for line in block.splitlines() if line.startswith("`headrace.rust_crates` holds"))
    for phrase in ("`parse_manifest(text)`", "`rust_crate_model(root, entries)`", "`build_crate_model(entries, manifests)`",
                   "`project_rust_crates(project_map, root)`", "`manifests`, `packages`, `crates`, and `modules`",
                   "`RustModuleIndex(model, entries, imports)`", "`targets(path, importer, scope=None)`",
                   "`is_external(path, importer, scope=None)`",
                   "`ResolutionContext.rust_crates`"):
        assert phrase in paragraph, phrase
    # The example of the block, run as written
    facts = parse_manifest('[package]\nname = "my-app"\n\n[dependencies]\nserde = "1"\n')
    assert (facts["name"], facts["dependencies"]) == ("my_app", ["serde"])
    entries = [{"path": "src/lib.rs", "modules": [["model", "file", ""]]}, {"path": "src/model.rs", "modules": []}]
    model = build_crate_model(entries, {"": facts})
    assert model["crates"] == {"my_app": [""]}
    assert model["modules"] == {"src/lib.rs": {"": "src/lib.rs", "model": "src/model.rs"}}
    index = RustModuleIndex(model, entries)
    assert index.targets("crate::model::User", "src/lib.rs") == ["src/model.rs"]
    assert index.targets("serde::Serialize", "src/lib.rs") == [] and index.is_external("serde::Serialize", "src/lib.rs")
    assert ResolutionContext(rust_crates=index).rust_crates is index
    for line in ('facts = parse_manifest(\'[package]\\nname = "my-app"\\n\\n[dependencies]\\nserde = "1"\\n\')',
                 'model = build_crate_model(entries, {"": facts})',
                 'index.targets("crate::model::User", "src/lib.rs")   # ["src/model.rs"]',
                 'index.is_external("serde::Serialize", "src/lib.rs") # True: a dependency of the package'):
        assert line in block, line


def test_api_documents_the_rust_checker_parameters():
    from headrace.checker import DependencyChecker
    from headrace.checkers.duplication import DuplicationChecker
    from headrace.rust_crates import RustModuleIndex, build_crate_model
    from headrace.sync import ResolutionContext
    import inspect
    api = _api()
    item = next(line for line in api.splitlines()
                if line.startswith('- `DependencyChecker(layers, language="rust", resolution=...)`'))
    assert "`rust_crates` (a `headrace.rust_crates.RustModuleIndex`" in item and "`use` paths" in item
    assert ("`dependency from the 'root' layer on the 'model' layer is forbidden (crate::model::User)`" in item)
    assert "a `mod name;` declaration is no dependency" in item
    entries = [{"path": "src/lib.rs", "modules": [["model", "file", ""]]}, {"path": "src/model.rs", "modules": []}]
    index = RustModuleIndex(build_crate_model(entries, {}), entries)
    layers = [{"name": "model", "pattern": "src/model.rs"},
              {"name": "root", "pattern": "src/lib.rs", "forbidden_dependencies": ["model"]}]
    checker = DependencyChecker(layers, "rust", resolution=ResolutionContext(rust_crates=index))
    assert [(v.line, v.message) for v in checker.check("src/lib.rs", "mod model;\nuse crate::model::User;\n", {})] == [
        (2, "dependency from the 'root' layer on the 'model' layer is forbidden (crate::model::User)")]
    dup = next(line for line in api.splitlines()
               if line.startswith('- `DuplicationChecker(language="python", config=None, project_root=None)`'))
    assert "the module and crate of a Rust file" in dup
    assert list(inspect.signature(DuplicationChecker).parameters) == ["language", "config", "project_root"]


def test_api_documents_the_rust_tree_sitter_names():
    from headrace import core, tree_sitter_parser
    api = _api()
    block = api[api.index("### Tree-sitter (`headrace.tree_sitter_parser`)"):api.index("### Benchmarks")]
    assert "`declared_function_report(file_path, content, declared, parser=None)`" in block
    assert "`TSFileResult.token_tree_lines`" in block and "`tree_sitter_parser.UNREADABLE`" in block
    assert '`core.FUNCTION_LENGTH_SKIPS["Rust"]`' in block
    assert set(core.FUNCTION_LENGTH_SKIPS["Rust"]) == set(core.FUNCTION_LENGTH_SKIPS["Kotlin"])
    assert tree_sitter_parser.UNREADABLE in core.FUNCTION_LENGTH_SKIPS["Rust"]


def test_config_forbidden_packages_examples_with_rust_paths_are_real_messages(tmp_path):
    block = _section(CONFIG, "### Forbidden packages")
    examples = ("layer 'views' must not import the package 'tokio' (imported as 'tokio::sync::mpsc')",
                "no file may import the package 'std::process' (imported as 'std::process::Command')")
    for line in examples:
        assert f"\n{line}\n" in block, line
    from headrace import Headrace
    _write(tmp_path, {
        "Cargo.toml": '[package]\nname = "app"\n\n[dependencies]\ntokio = "1"\n',
        ".headrace/rules.yaml": ('forbidden_packages: [std::process]\nlayers:\n  - name: views\n    pattern: "src/views/**"\n'
                               '    forbidden_packages: [tokio]\n  - name: services\n    pattern: "src/services/**"\n'),
        "src/lib.rs": "pub mod views;\n",
        "src/views/mod.rs": "use tokio::sync::{mpsc, oneshot};\nuse std::process::Command;\n"})
    result = Headrace(str(tmp_path), language="rust").check_file("src/views/mod.rs")
    assert [v.message for v in result.violations if v.type == "dependency"] == list(examples)


def test_changelog_duplicate_entry_gives_the_rust_rules():
    entry = _line(_unreleased("Added"), "- Rust duplicate detection:")
    for phrase in ("(`struct`, `enum`, `union`, `trait`, and type aliases)", "across the library crates of one workspace",
                   "a package without a library is compared within itself",
                   "separate workspaces of one repository are not compared",
                   "sibling modules under mutually exclusive `#[cfg(...)]` predicates, different values of one "
                   "platform key (`target_os`, `target_family` with `unix` and `windows`, `target_arch`, and the other "
                   "single-valued `target_*` keys",
                   "a predicate and its `not(...)`", "sibling modules under different Cargo features are compared",
                   "which the test-file check takes as test code needing no test of their own",
                   "items of inline modules that are not `pub`, `pub(crate)`, or `pub(super)`",
                   "`#[cfg(doctest)]` items", "the files a `mod name;` declaration whose `#[cfg(...)]` requires `test` puts in the tests"):
        assert phrase in entry, phrase
    assert "`gated_modules`" in _line(_unreleased("Changed"), "- Rust scan entries")


def test_changelog_names_the_rust_scan_results_key_and_api(tmp_path):
    """L12: the scan results of every project carry rust_crates, and the public names the Rust support adds"""
    modules = _line(_unreleased("Added"), "- Rust modules:")
    for phrase in ("scan results of every project carry `rust_crates`",
                   "the empty model (`manifests`, `packages`, `crates`, and `modules` all empty) when it holds no `.rs` file",
                   "`ResolutionContext.rust_crates`", "`RustModuleIndex(model, entries, imports)`",
                   "`DependencyChecker(layers, \"rust\", resolution=...)`",
                   "`NamingChecker(config, language, project_root)`", "`DuplicationChecker(language, config, project_root)`",
                   "`tree_sitter_parser.declared_function_report`", "`TSFileResult.token_tree_lines`",
                   "a Rust function written inside a macro invocation or definition (such as `cfg_if! { ... }`)",
                   "`ImportResolver.keeps_unresolved`"):
        assert phrase in modules, phrase
    (tmp_path / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    assert Headrace(str(tmp_path)).scan_project()["rust_crates"] == {"manifests": {}, "packages": {}, "crates": {},
                                                                    "modules": {}}


def test_api_scan_results_list_rust_crates_and_the_rust_resolution():
    """L13, L17: the structure of the scan results shows rust_crates; L14: resolve_targets gives the Rust case"""
    block = API[API.index("Structure of the scan results:"):]
    block = block[:block.index("```", block.index("```python") + 9)]
    assert '"rust_crates": {' in block and "# Rust: the crate model" in block
    paragraph = _line(API, "`rust_crates` is the crate model of the scanned `.rs` files")
    assert "the empty model, its four maps empty, when the scan holds no `.rs` file" in paragraph
    resolve = _line(API, "`resolve_targets(importer, imp)` returns every project file an import reaches")
    for phrase in ("for a Rust importer, the file the `use` path reaches through the module index of "
                   "`ResolutionContext.rust_crates` (`RustModuleIndex.targets`",
                   "and the module index of their Rust crates (`rust_crates`, over their `rust_crates` and `imports`)"):
        assert phrase in resolve, phrase
    rust = _line(API, "`headrace.rust_crates` holds")
    assert "`RustModuleIndex(model, entries, imports)`" in rust
