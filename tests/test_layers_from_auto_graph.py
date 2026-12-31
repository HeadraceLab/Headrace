"""layers_from auto with names that forbid nothing (ruling 8 of the init-proposals design, 2026-11-25) and the graph
inference over the family the shared rules reach (the lead's ruling L8 of 2026-11-29, the repair of the designer's
reply 8, item 7 (ii), for the layers): where the directory names give layers none of which forbids anything, auto
takes the layers from the import graph, as a step the note, the layer_inference key, init's comment and its next step
name; where the graph then gives no proposal, the names' layers stay as before."""
import sys
from pathlib import Path

import pytest
import yaml

from headrace import Headrace
from headrace.cli import main

from test_layer_graph_infer import graph_project, modules, write


@pytest.fixture(autouse=True)
def controlled_path(tmp_path_factory, monkeypatch):
    """init's output does not depend on the host (no headrace-mcp reachable)"""
    from headrace import cli_init
    monkeypatch.setenv("PATH", str(tmp_path_factory.mktemp("controlled-path")))
    monkeypatch.setattr(cli_init, "_recorded_command", lambda name, windows: None)
    monkeypatch.setattr(cli_init, "_scripts_directory", lambda user: None)


def init_text(root: Path, monkeypatch, capsys, *options, warnings: bool = False):
    """init's console lines and rules text; stderr empty, or only the scan's warnings with warnings"""
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), *options])
    code = main()
    captured = capsys.readouterr()
    assert code == 0 and all(line.startswith("[headrace] WARNING: ") for line in captured.err.splitlines())
    assert warnings or captured.err == ""
    return captured.out.splitlines(), (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")


def with_models(root: Path) -> Path:
    """graph_project with a directory src/pkg/models that low imports: the names give the one layer models, which
    forbids nothing"""
    graph_project(root)
    write(root, {**modules("src/pkg/models"), "src/pkg/low/m0.py": "import pkg.models.m0\n"})
    return root


def with_views_and_models(root: Path) -> Path:
    """with_models and a directory src/pkg/views that imports nothing: presentation forbids repositories only, which
    the names do not give, so neither of the two layers forbids anything"""
    with_models(root)
    return write(root, modules("src/pkg/views"))


def small_with_models(root: Path) -> Path:
    """a project of 8 source files with a directory models: the names give it, the graph declines (fewer than 20)"""
    return write(root, {"pyproject.toml": "", **modules("models", 4), **modules("other", 4, "import models.m0\n")})


# ---------- Ruling 8: auto takes the graph when no layer of the names forbids anything ----------

def test_auto_takes_the_graph_when_the_names_forbid_nothing(tmp_path):
    guard = Headrace(str(with_models(tmp_path / "p")))
    assert guard.generate_rules(layers_from="names")["layers"] == [
        {"name": "models", "pattern": "src/pkg/models/**", "forbidden_dependencies": []}]
    auto, graph = guard.generate_rules(layers_from="auto"), guard.generate_rules(layers_from="graph")
    assert auto["layers"] == graph["layers"] and "models" in [layer["name"] for layer in auto["layers"]]
    assert auto["layer_inference"] == {**graph["layer_inference"], "replaced_name_layers": ["models"]}


def test_two_name_layers_that_forbid_nothing_are_named_in_order(tmp_path):
    rules = Headrace(str(with_views_and_models(tmp_path / "p"))).generate_rules()
    assert rules["layer_inference"]["replaced_name_layers"] == ["presentation", "models"]


KEPT_NOTE = ("the layer the directory names give (models) forbids nothing, and the import graph gives no proposal "
             "(fewer than 20 source files), so the layers of the directory names stay; review them before relying on "
             "them")


def test_the_names_stay_when_the_graph_declines_and_the_note_says_why(tmp_path):
    guard = Headrace(str(small_with_models(tmp_path / "p")))
    names = guard.generate_rules(layers_from="names")
    assert names["layers"] == [{"name": "models", "pattern": "models/**", "forbidden_dependencies": []}]
    auto = guard.generate_rules(layers_from="auto")
    assert auto["layers"] == names["layers"] and auto["notes"] == [KEPT_NOTE]
    # the graph's own summary of its decline, as layers_from graph gives it
    assert auto["layer_inference"] == guard.generate_rules(layers_from="graph")["layer_inference"] == {
        "from": "graph", "declined": "fewer than 20 source files"}


def test_graph_alone_says_nothing_of_the_names(tmp_path):
    rules = Headrace(str(with_models(tmp_path / "p"))).generate_rules(layers_from="graph")
    assert "replaced_name_layers" not in rules["layer_inference"]
    assert not rules["notes"][0].startswith("the layer the directory names give")


def test_names_that_forbid_something_run_no_graph(tmp_path, monkeypatch):
    from headrace import layer_graph_infer

    def fail(guard):
        raise AssertionError("the graph inference ran")

    monkeypatch.setattr(layer_graph_infer, "propose_layers", fail)
    root = write(tmp_path / "p", {"pyproject.toml": "", **modules("src/views", 3), **modules("src/models", 3),
                                  **modules("src/services", 3)})
    rules = Headrace(str(root)).generate_rules()
    assert [layer["name"] for layer in rules["layers"]] == ["presentation", "services", "models"]
    assert "layer_inference" not in rules


NOTE = ("the layer the directory names give (models) forbids nothing, so the import graph was read instead; the layers "
        "are a proposal inferred from the import graph below src/pkg: each forbidden dependency is the reverse of a "
        "one-way dependency the code has today; 1 pair imports each other both ways and gets no rule; review them "
        "before relying on them")


def test_the_note_names_the_step(tmp_path):
    rules = Headrace(str(with_models(tmp_path / "p"))).generate_rules()
    assert rules["notes"] == [NOTE]
    plural = Headrace(str(with_views_and_models(tmp_path / "q"))).generate_rules()
    assert plural["notes"][0].startswith("the layers the directory names give (presentation, models) forbid nothing, "
                                         "so the import graph was read instead; the layers are a proposal")


COMMENT = ("# Proposed layers, inferred from the import graph below src/pkg (headrace init --layers-from graph): review "
           "them before relying on them.\n# The layer the directory names give (models) forbids nothing, so the "
           "layers are taken from the import graph instead.\n# Each forbidden dependency keeps a dependency one-way as "
           "the code has it today; these pairs import each other both ways and have no rule: cyc1<->cyc2\nlayers:\n")
STEP = ("  - review the proposed layers in .headrace/rules.yaml (inferred from the import graph, since the layers the "
        "directory names give forbid nothing), then run headrace rules check")
PLAIN_STEP = ("  - review the proposed layers in .headrace/rules.yaml (inferred from the import graph), then run "
              "headrace rules check")


def test_init_names_the_step_in_the_comment_and_the_next_step(tmp_path, monkeypatch, capsys):
    lines, text = init_text(with_models(tmp_path / "p"), monkeypatch, capsys)
    assert COMMENT in text
    assert STEP in lines and PLAIN_STEP not in lines
    rules = yaml.safe_load(text)
    assert "layer_inference" not in rules and "notes" not in rules
    assert "models" in [layer["name"] for layer in rules["layers"]]


def test_init_with_graph_alone_keeps_its_comment_and_step(tmp_path, monkeypatch, capsys):
    lines, text = init_text(with_models(tmp_path / "p"), monkeypatch, capsys, "--layers-from", "graph")
    assert "directory names give" not in text and PLAIN_STEP in lines and STEP not in lines


KEPT_COMMENT = ("# The layer the directory names give (models) forbids nothing, and the import graph gives no proposal: "
                "fewer than 20 source files.\n# The layers stay as the directory names give them: review them before "
                "relying on them.\nlayers:\n")
KEPT_STEP = ("  - review the layers in .headrace/rules.yaml (the layers the directory names give forbid nothing, and the "
             "import graph gives no proposal: fewer than 20 source files), then run headrace rules check")


def test_init_keeps_the_names_when_the_graph_declines_and_says_why(tmp_path, monkeypatch, capsys):
    lines, text = init_text(small_with_models(tmp_path / "p"), monkeypatch, capsys)
    _, names = init_text(small_with_models(tmp_path / "q"), monkeypatch, capsys, "--layers-from", "names")
    assert KEPT_COMMENT in text and text.replace(KEPT_COMMENT, "layers:\n") == names
    assert KEPT_STEP in lines and "  - review the layers in .headrace/rules.yaml, then run headrace rules check" not in lines


# ---------- Ruling L8: the graph inference reads the family the shared rules reach ----------

def go_tree(root: Path, package_json: bool) -> Path:
    """a Go module of 24 files in three packages (c imports b, b imports a); with package_json, a root package.json
    and no JavaScript file (the probe t_reach of the refresh, 1.4 b)"""
    files = {"go.mod": "module example.com/m\n\ngo 1.21\n"}
    for package, imported in (("a", None), ("b", "a"), ("c", "b")):
        for index in range(8):
            body = f"package {package}\n\n"
            body += (f'import "example.com/m/{imported}"\n\nvar V{index} = {imported}.V0\n' if imported
                     else f"var V{index} = {index}\n")
            files[f"{package}/f{index}.go"] = body
    if package_json:
        files["package.json"] = '{"name": "x"}\n'
    return write(root, files)


def test_a_go_tree_beside_a_root_package_json_gets_its_layers(tmp_path):
    plain = Headrace(str(go_tree(tmp_path / "plain", False)))
    marked = Headrace(str(go_tree(tmp_path / "marked", True)))
    assert marked.language == "javascript" and marked.reach_language == "go"
    expected = plain.generate_rules()
    assert [layer["name"] for layer in expected["layers"]] == ["c", "b", "a"]
    rules = marked.generate_rules()
    assert rules["layers"] == expected["layers"]
    assert rules["layer_inference"] == expected["layer_inference"]


def test_the_reach_decides_the_files_of_the_inference(tmp_path):
    from headrace.layer_graph_infer import inference_files
    guard = Headrace(str(go_tree(tmp_path / "p", True)))
    with guard.scan_snapshot() as project_map:
        files, roots = inference_files(guard, project_map)
    assert len(files) == 24 and all(path.endswith(".go") for path in files) and roots == []


# ---------- The documents say what auto takes ----------

CONFIG_AUTO = ("`auto`, the default of `headrace init`, of the MCP tool `generate_rules` and of the Python API, takes the "
               "directory names when at least one of the layers they give forbids another, and the import graph "
               "otherwise, where the graph's proposal takes the place of the layers of the directory names (when the "
               "graph gives no proposal, those layers stay)")
CONFIG_STEP = ("When the proposal takes the place of layers of the directory names, the comment of `headrace init` names "
               "them in a second line, `# The layers the directory names give (presentation, models) forbid nothing, "
               "so the layers are taken from the import graph instead.`, its next step says so, the note of "
               "`generate_rules` starts with the same fact, and `layer_inference` lists them in "
               "`replaced_name_layers`.")
CONFIG_REACH = ("The proposal reads the scanned source files of the language family the shared rules reach (the primary "
                "language's, or, when the project has no file of it, the one other family that has files)")


def test_config_says_what_auto_takes_and_how_the_step_is_named():
    text = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    assert CONFIG_AUTO in text and CONFIG_STEP in text and CONFIG_REACH in text


def test_api_and_readme_say_what_auto_takes():
    root = Path(__file__).resolve().parents[1]
    api = (root / "docs" / "API.md").read_text(encoding="utf-8")
    assert ("with `layers_from=\"auto\"`, inferred from directory names and, when none of the layers they give forbids "
            "another, proposed from the import graph") in api
    assert "`replaced_name_layers` (the layers of the directory names the proposal took the place of)" in api
    readme = (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert "when no directory carries such a name, or none of the layers the names give forbids another, the layers " \
           "are proposed from the import graph" in readme


# ---------- Ruling L8, the sub-project half: the sub-projects of the families other than the reach's ----------

def go_tree_with_tools(root: Path, package_json: bool) -> Path:
    """go_tree and a nested Go module tools/ (its own go.mod, 4 files importing c)"""
    go_tree(root, package_json)
    files = {"tools/go.mod": "module example.com/m/tools\n\ngo 1.21\n"}
    for index in range(4):
        files[f"tools/t{index}.go"] = (f'package tools\n\nimport "example.com/m/c"\n\nvar T{index} = c.V0\n')
    return write(root, files)


def test_a_nested_module_of_the_reach_family_is_a_unit(tmp_path):
    plain = Headrace(str(go_tree_with_tools(tmp_path / "plain", False))).generate_rules()
    marked = Headrace(str(go_tree_with_tools(tmp_path / "marked", True))).generate_rules()
    assert "tools" in [layer["name"] for layer in plain["layers"]]
    assert marked["layers"] == plain["layers"]


def test_the_subproject_comment_follows_the_reach(tmp_path, monkeypatch, capsys):
    _, plain = init_text(go_tree_with_tools(tmp_path / "plain", False), monkeypatch, capsys)
    _, marked = init_text(go_tree_with_tools(tmp_path / "marked", True), monkeypatch, capsys, warnings=True)
    assert "sub-projects" not in marked and "javascript" not in marked
    # the size limits end both (design D): the marked tree's primary language is JavaScript (its package.json) with no
    # file, which is no family (Q12): go's block alone, in the shared file (a project of one family)
    from headrace.config_size_block import BLOCK_COMMENT
    head = BLOCK_COMMENT.splitlines()[0]
    assert marked[marked.index("\nlayers:\n"):marked.index(head)] == plain[plain.index("\nlayers:\n"):plain.index(head)]
    languages = yaml.safe_load(marked)["languages"]
    assert list(languages) == ["go"] and languages == yaml.safe_load(plain)["languages"]


# ---------- M1: one wording of auto in every text that describes it ----------

AUTO_WORDING = ("the directory names when one of the layers they give forbids another, else a proposal from the import "
                "graph")


def test_every_text_describes_auto_one_way():
    import inspect
    import argparse
    from headrace.cli import create_parser
    from headrace.guard_analysis import _HeadraceAnalysis
    from headrace.tools.refactor_tools import GenerateRulesTool
    root = Path(__file__).resolve().parents[1]
    commands = next(a for a in create_parser()._actions if isinstance(a, argparse._SubParsersAction))
    init = commands.choices["init"]
    help_text = next(action.help for action in init._actions if "--layers-from" in action.option_strings)
    schema = GenerateRulesTool().get_tool_schema()["inputSchema"]["properties"]["layers_from"]["description"]
    docstring = " ".join(inspect.getdoc(_HeadraceAnalysis.generate_rules).split())
    readme = (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    for text in (help_text, schema, docstring):
        assert AUTO_WORDING in text and "when they give none" not in text
    assert ("layer_graph_infer.py   # The layers proposed from the import graph when the directory names give no "
            "layer that forbids another") in readme


CONFIG_KEPT = ("When the import graph gives no proposal behind layers of the directory names that forbid nothing, those "
               "layers stay, and the note of `generate_rules` (whose `layer_inference` then holds `declined`), the "
               "comment of `headrace init` above them and its next step say so with the graph's reason: `# The layers the "
               "directory names give (presentation, models) forbid nothing, and the import graph gives no proposal: "
               "fewer than 20 source files.`")
CHANGELOG_TEMPLATES = ("A template without layers of its own (`strict`, `relaxed`, a language's standard template) "
                       "takes the import graph in the same case")


def test_the_documents_say_what_happens_when_the_graph_declines_behind_the_names():
    root = Path(__file__).resolve().parents[1]
    config = (root / "CONFIG.md").read_text(encoding="utf-8")
    assert CONFIG_KEPT in config
    assert "otherwise `layers` stays empty (in `auto` behind layers of the directory names, those layers)" in config
    api = (root / "docs" / "API.md").read_text(encoding="utf-8")
    assert ("`the layers the directory names give (presentation, models) forbid nothing, and the import graph gives no "
            "proposal (fewer than 20 source files), so the layers of the directory names stay; review them before "
            "relying on them`") in api
    changelog = (root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert CHANGELOG_TEMPLATES in changelog and "`replaced_name_layers`" in changelog
    assert "names_forbid_nothing" not in changelog + config + api
