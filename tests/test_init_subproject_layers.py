"""headrace init's layer inference stays out of the sub-projects of other language families (end-to-end campaign 1,
P-012): a directory that holds the root of a sub-project of another family (the build files the multi-language
detection reads: go.mod, Cargo.toml, pom.xml, ...) is no layer directory of the root language, nothing inside such a
sub-project is either, and the written rules file names those sub-projects in a comment, whose layers are added by
hand. A project of one language gets the rules file it got before.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli

import _changelog

PYTHON = {
    "pyproject.toml": "[project]\nname = 'shop'\n",
    "src/shop/__init__.py": "",
    "src/shop/views/catalog_view.py": "def show():\n    return 1\n",
    "src/shop/services/catalog_service.py": "def items():\n    return []\n",
    "src/shop/repositories/item_repository.py": "def fetch():\n    return []\n",
}
GO_MODULE = {
    "services/inventory/go.mod": "module example.com/inventory\n\ngo 1.21\n",
    "services/inventory/main.go": "package main\n\nfunc main() {}\n",
    "services/inventory/store/store.go": "package store\n\nfunc Count() int { return 1 }\n",
}
RUST_CRATE = {
    "crates/pricing/Cargo.toml": "[package]\nname = \"pricing\"\nversion = \"0.1.0\"\n",
    "crates/pricing/src/lib.rs": "pub fn price() -> u32 { 1 }\n",
}
COMMENT = ("# The inferred layers are those of python; add the layers of these sub-projects by hand: "
           "go services/inventory, rust crates/pricing")


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _patterns(root: Path):
    return {layer["name"]: layer["pattern"] for layer in Headrace(str(root)).generate_rules()["layers"]}


def test_a_go_module_below_a_layer_directory_is_left_out(tmp_path):
    """Fixture B's shape: the Go module under services/ no longer makes services/** a Python services layer, and the
    Python layers stay. Mutant: the sub-project roots not consulted by infer_layers"""
    root = _write(tmp_path, {**PYTHON, **GO_MODULE, **RUST_CRATE})
    assert _patterns(root) == {"presentation": "src/shop/views/**", "services": "src/shop/services/**",
                               "repositories": "src/shop/repositories/**"}


def test_the_readme_layout_keeps_the_go_module_out_of_presentation(tmp_path):
    """The GUIDE's example (a TypeScript application with a Go module in services/api/): the module's directory
    name api no longer makes it presentation, and services/ (which holds it) is no layer either. Mutant: only the
    root's own directory left out, not the directories that hold it"""
    root = _write(tmp_path, {"package.json": "{\"name\": \"app\"}\n", "src/views/page.ts": "export const p = 1;\n",
                             "src/services/data.ts": "export const d = 1;\n",
                             "services/api/go.mod": "module example.com/api\n\ngo 1.21\n",
                             "services/api/main.go": "package main\n\nimport \"example.com/api/store\"\n\n"
                                                     "func main() { store.Count() }\n",
                             "services/api/store/store.go": "package store\n\nfunc Count() int { return 1 }\n"})
    assert _patterns(root) == {"presentation": "src/views/**", "services": "src/services/**"}


def test_no_layer_is_inferred_inside_a_sub_project(tmp_path):
    """A layer-named directory inside the Go module (services/inventory/api/) is no layer of the Python project.
    Mutant: the walk entering the sub-project (only the directories that hold a root left out)"""
    root = _write(tmp_path, {**PYTHON, **GO_MODULE,
                             "services/inventory/api/handler.go": "package api\n\nfunc Handle() {}\n"})
    assert not any("services/" in pattern.replace("src/shop/services/", "") for pattern in _patterns(root).values())


def test_a_sub_project_of_the_root_family_stays_a_layer(tmp_path):
    """A nested Go module in a Go project is of the root's own family: its layer directory stays. Mutant: the family
    test dropped (every manifest a sub-project root)"""
    root = _write(tmp_path, {"go.mod": "module example.com/app\n\ngo 1.21\n",
                             "main.go": "package main\n\nfunc main() {}\n",
                             "services/go.mod": "module example.com/app/services\n\ngo 1.21\n",
                             "services/run.go": "package services\n\nfunc Run() {}\n"})
    assert _patterns(root) == {"services": "services/**"}


def test_a_family_that_is_no_project_language_is_no_sub_project(tmp_path):
    """With the project languages set to python alone, a go.mod is no sub-project of the project: services/, which
    holds Python code beside it, stays a layer. Mutant: the project-language test dropped"""
    root = _write(tmp_path, {**PYTHON, **GO_MODULE, "services/billing.py": "def bill():\n    return 1\n",
                             ".headrace/rules.yaml": "language: python\n"})
    assert _patterns(root)["services"] == "services/**, src/shop/services/**"


def _init(monkeypatch, capsys, root: Path, *extra) -> str:
    monkeypatch.setattr(sys, "argv", ["headrace", "init", *extra, str(root)])
    assert cli.main() == 0
    capsys.readouterr()
    return (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")


def test_the_rules_file_names_the_sub_projects(tmp_path, monkeypatch, capsys):
    """headrace init writes the comment right before the layers, naming each sub-project by its language and root.
    Mutant: the comment left out of _init_rules_text"""
    text = _init(monkeypatch, capsys, _write(tmp_path, {**PYTHON, **GO_MODULE, **RUST_CRATE}))
    assert f"{COMMENT}\nlayers:\n" in text


def test_a_one_language_project_gets_no_comment(tmp_path, monkeypatch, capsys):
    """Without a sub-project of another language the rules file is as before (the regression rule): the header, then
    the rules. Mutant: the comment written with an empty list"""
    from headrace.cli_init import RULES_YAML_HEADER
    text = _init(monkeypatch, capsys, _write(tmp_path, PYTHON))
    assert text.startswith(RULES_YAML_HEADER + "\nlayers:\n")
    assert "sub-projects" not in text


@pytest.mark.parametrize("template, comment", [("strict", True), ("r_pipeline", False)])
def test_a_template_with_layers_gets_no_comment(tmp_path, monkeypatch, capsys, template, comment):
    """A template that writes its own layers (r_pipeline) replaces the inferred ones, so the comment, which describes
    them, is left out; a template without layers (strict) keeps it. Mutant: the comment written whatever the
    template"""
    text = _init(monkeypatch, capsys, _write(tmp_path, {**PYTHON, **GO_MODULE, **RUST_CRATE}), "--template", template)
    assert (COMMENT in text) is comment


def test_the_documents_describe_the_sub_projects():
    """CONFIG.md section 1 quotes the comment as the code writes it, the GUIDE's paragraph on several languages
    says what init writes, and the CHANGELOG has the line; CONFIG.md and the CHANGELOG quote the line of a left-out
    layer directory as well (final check K1). Mutant: the comment's wording changed in the code alone"""
    from headrace.layer_subprojects import SUBPROJECTS_COMMENT
    root = Path(__file__).resolve().parents[1]
    config = (root / "CONFIG.md").read_text(encoding="utf-8")
    readme = (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    changelog = (root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert SUBPROJECTS_COMMENT.format(primary="python", roots="go services/inventory, rust crates/pricing") == COMMENT
    assert f"`{COMMENT}`" in config
    from headrace.layer_subprojects import LEFT_OUT_COMMENT
    left_out = LEFT_OUT_COMMENT.format(layer="services", directory="src/shop/services",
                                       roots="go src/shop/services/inventory", primary="python")
    assert left_out == MIXED_COMMENT.splitlines()[1]
    assert f"`{left_out}`" in config and f"`{left_out}`" in changelog
    assert "In a repository of several languages, the inferred layers are those of the primary language: a " \
           "sub-project of a project language of another family" in config
    assert "`headrace init` infers the layers of the primary language and names the sub-projects of the other " \
           "languages in a comment of the rules file; their layers are added by hand." in readme
    unreleased = _changelog.since("internal 0.1.1")
    assert "- `headrace init` in a repository of several languages infers the layers of the primary language only" \
        in unreleased


MIXED_GO_MODULE = {
    "src/shop/services/inventory/go.mod": "module example.com/inventory\n\ngo 1.21\n",
    "src/shop/services/inventory/main.go": "package main\n\nfunc main() {}\n",
    "src/shop/services/inventory/store/store.go": "package store\n\nfunc Count() int { return 1 }\n",
}
MIXED_COMMENT = ("# The inferred layers are those of python; add the layers of these sub-projects by hand: "
                 "go src/shop/services/inventory\n"
                 "# services: src/shop/services left out because it holds go src/shop/services/inventory; "
                 "add its python layer by hand\n")


def test_a_layer_directory_holding_python_sources_and_a_sub_project_is_named(tmp_path, monkeypatch, capsys):
    """Final check K1: src/shop/services holds Python sources beside the Go module src/shop/services/inventory. The
    services layer is left out with the module, and the rules file names that layer and its directory on a line of its
    own after the sub-projects. Mutant: the line of the left-out layer not written"""
    text = _init(monkeypatch, capsys, _write(tmp_path, {**PYTHON, **MIXED_GO_MODULE}))
    assert f"{MIXED_COMMENT}layers:\n" in text
    assert _patterns(tmp_path) == {"presentation": "src/shop/views/**", "repositories": "src/shop/repositories/**"}


def test_a_directory_holding_only_the_sub_project_is_not_named(tmp_path, monkeypatch, capsys):
    """Final check K1: services/ holds the Go module and no Python source, so it is no layer of the Python project and
    the rules file names the sub-project alone. Mutant: every layer directory that holds a sub-project named,
    whatever it holds beside it"""
    text = _init(monkeypatch, capsys, _write(tmp_path, {**PYTHON, **GO_MODULE,
                                                         "services/README.md": "The inventory service\n"}))
    assert ("# The inferred layers are those of python; add the layers of these sub-projects by hand: "
            "go services/inventory\nlayers:\n") in text


def test_a_nested_build_file_inside_a_sub_project_is_not_named(tmp_path, monkeypatch, capsys):
    """Final check K7: a go.mod nested in the Go module (services/inventory/tools/gen/) and a Cargo.toml inside it
    belong to the outer sub-project: other_family_subprojects gives the outermost root only, and so does the comment
    headrace init writes. Mutant C5: the `dirs[:] = []` after a found root removed"""
    from headrace.layer_subprojects import other_family_subprojects
    root = _write(tmp_path, {**PYTHON, **GO_MODULE,
                             "services/inventory/tools/gen/go.mod": "module example.com/gen\n\ngo 1.21\n",
                             "services/inventory/tools/gen/main.go": "package main\n\nfunc main() {}\n",
                             "services/inventory/tools/price/Cargo.toml": "[package]\nname = \"price\"\n"
                                                                          "version = \"0.1.0\"\n",
                             "services/inventory/tools/price/src/lib.rs": "pub fn price() -> u32 { 1 }\n"})
    guard = Headrace(str(root))
    assert other_family_subprojects(root, guard.language, guard.languages, gitignore=guard.gitignore_index) == [
        ("go", "services/inventory")]
    text = _init(monkeypatch, capsys, root)
    assert ("# The inferred layers are those of python; add the layers of these sub-projects by hand: "
            "go services/inventory\nlayers:\n") in text


def test_a_build_file_in_a_gitignored_directory_makes_no_sub_project(tmp_path, monkeypatch, capsys):
    """Final check K8: a go.mod in src/shop/services/scratch/, which .gitignore lists, makes no sub-project: the walk
    reads the .gitignore files, so generate_rules keeps src/shop/services/** and the comment names the real Go module
    alone. Mutants C21: infer_layers calls other_family_subprojects with gitignore=None; the same in the comment of
    _init_rules_text"""
    root = _write(tmp_path, {**PYTHON, **GO_MODULE, ".gitignore": "src/shop/services/scratch/\n",
                             "src/shop/services/scratch/go.mod": "module example.com/scratch\n\ngo 1.21\n",
                             "src/shop/services/scratch/main.go": "package main\n\nfunc main() {}\n"})
    assert _patterns(root)["services"] == "src/shop/services/**"
    text = _init(monkeypatch, capsys, root)
    assert ("# The inferred layers are those of python; add the layers of these sub-projects by hand: "
            "go services/inventory\nlayers:\n") in text


def test_a_build_file_at_the_project_root_makes_no_sub_project(tmp_path, monkeypatch, capsys):
    """Final check K9: go.mod and main.go at the root of a Python project make no sub-project (a sub-project root lies
    below the project root), so the walk goes on to the Rust crate in crates/pricing, whose services/ directory is no
    Python layer, and the comment names that crate and no empty Go root. Mutant C29: `if rel else ""` removed from the
    family test of other_family_subprojects"""
    root = _write(tmp_path, {**PYTHON, **RUST_CRATE, "go.mod": "module example.com/shop\n\ngo 1.21\n",
                             "main.go": "package main\n\nfunc main() {}\n",
                             "crates/pricing/src/services/rate.rs": "pub fn rate() -> u32 { 1 }\n"})
    assert Headrace(str(root)).languages == ("python", "go", "rust")
    assert _patterns(root) == {"presentation": "src/shop/views/**", "services": "src/shop/services/**",
                               "repositories": "src/shop/repositories/**"}
    text = _init(monkeypatch, capsys, root)
    assert ("# The inferred layers are those of python; add the layers of these sub-projects by hand: "
            "rust crates/pricing\nlayers:\n") in text


SERVICES_COMMENT = ("# The inferred layers are those of python; add the layers of these sub-projects by hand: "
                    "go services/inventory\n")
JAVASCRIPT = {"package.json": "{\"name\": \"app\"}\n", "src/views/page.js": "export const p = 1;\n",
              "src/services/data.js": "export const d = 1;\n",
              "services/api/go.mod": "module example.com/api\n\ngo 1.21\n",
              "services/api/main.go": "package main\n\nfunc main() {}\n"}


@pytest.mark.parametrize("files, comment", [
    ({**PYTHON, **GO_MODULE, "services/billing.py": "def bill():\n    return 1\n"}, SERVICES_COMMENT
     + "# services: services left out because it holds go services/inventory; add its python layer by hand\n"),
    ({**PYTHON, **GO_MODULE, "services/inventory/tools/gen.py": "def gen():\n    return 1\n"}, SERVICES_COMMENT),
    ({**PYTHON, **GO_MODULE, "services/test_inventory_api.py": "def test_api():\n    assert True\n"}, SERVICES_COMMENT),
    ({**JAVASCRIPT, "services/vendor.min.js": "var v=1;\n"},
     "# The inferred layers are those of javascript; add the layers of these sub-projects by hand: go services/api\n"),
], ids=["python-source-beside-the-module", "python-file-inside-the-module", "python-test-file-beside-it",
        "minified-javascript-beside-the-module"])
def test_only_primary_sources_outside_the_sub_project_name_the_holder(tmp_path, monkeypatch, capsys, files, comment):
    """Last S3, S4: services/ holds a Go module; the left-out line names services/ when services/ holds, outside every
    sub-project, a primary-language source that is no test file and no minified JavaScript, and only then: a Python
    file inside the module, a Python test file beside it, and (JavaScript primary) a .min.js file beside it leave the
    comment ending after the sub-projects line. Mutants M1 (K1b): `and not any(path.startswith(root + "/") for root in
    roots)` removed in left_out_layers; M2 (K1c): `and not is_test_path(rel)` removed in config_infer._left_out; K1f:
    `and not is_minified_js(rel)` removed there"""
    text = _init(monkeypatch, capsys, _write(tmp_path, files))
    assert f"{comment}layers:\n" in text


ROOT_GO_MODULE = {"src/shop/services/go.mod": "module example.com/services\n\ngo 1.21\n",
                  "src/shop/services/main.go": "package main\n\nfunc main() {}\n"}
ROOT_COMMENT = ("# The inferred layers are those of python; add the layers of these sub-projects by hand: "
                "go src/shop/services\n")
ROOT_LINE = "# services: src/shop/services left out because it is go src/shop/services; add its python layer by hand"
DEEPER = {**{rel: text for rel, text in PYTHON.items() if rel != "src/shop/services/catalog_service.py"},
          "src/shop/services/tools/gen.py": "def gen():\n    return 1\n"}


@pytest.mark.parametrize("files, left_out", [({**PYTHON, **ROOT_GO_MODULE}, ROOT_LINE + "\n"),
                                             ({**DEEPER, **ROOT_GO_MODULE}, "")],
                         ids=["python-sources-directly-in-the-root", "python-sources-deeper-in-the-root"])
def test_a_layer_directory_that_is_the_sub_project_root_is_named(tmp_path, monkeypatch, capsys, files, left_out):
    """Last T1: go.mod and main.go placed directly in src/shop/services beside catalog_service.py make that layer
    directory the Go sub-project's root, so the services layer is left out with it; the rules file names the layer and
    its directory on a line of its own after the sub-projects, as for a directory that holds a sub-project, while a
    root whose Python files lie deeper only (src/shop/services/tools/gen.py) gets no such line. CONFIG.md and the
    CHANGELOG quote the line. Mutants: left_out_roots not added in config_infer._left_out; the sources held at any
    depth of the root"""
    text = _init(monkeypatch, capsys, _write(tmp_path, files))
    assert f"{ROOT_COMMENT}{left_out}layers:\n" in text
    assert _patterns(tmp_path) == {"presentation": "src/shop/views/**", "repositories": "src/shop/repositories/**"}
    from headrace.layer_subprojects import LEFT_OUT_ROOT_COMMENT
    assert LEFT_OUT_ROOT_COMMENT.format(layer="services", directory="src/shop/services", roots="go src/shop/services",
                                        primary="python") == ROOT_LINE
    root = Path(__file__).resolve().parents[1]
    unreleased = _changelog.since("internal 0.1.1")
    assert f"`{ROOT_LINE}`" in (root / "CONFIG.md").read_text(encoding="utf-8") and f"`{ROOT_LINE}`" in unreleased
