"""layers_from (design A7 of 2026-11-13, ruling A7.2 and rulings 1, 12-16): auto, names and graph for the Python API,
the MCP tool generate_rules and headrace init; an unknown value is refused at every entry point; the proposal is marked
as one in the notes, the layer_inference key, the comment above layers: and the next step of init."""
import sys
from pathlib import Path

import pytest
import yaml

from headrace import Headrace
from headrace.cli import main
from headrace.config import ConfigManager
from headrace.tools.base import validate_arguments
from headrace.tools.refactor_tools import GenerateRulesTool

from test_layer_graph_infer import graph_project, modules, write

UNKNOWN = "unknown layers_from 'x' (one of: auto, names, graph)"


@pytest.fixture(autouse=True)
def controlled_path(tmp_path_factory, monkeypatch):
    """init's output does not depend on the host (no headrace-mcp reachable)"""
    from headrace import cli_init
    monkeypatch.setenv("PATH", str(tmp_path_factory.mktemp("controlled-path")))
    monkeypatch.setattr(cli_init, "_recorded_command", lambda name, windows: None)
    monkeypatch.setattr(cli_init, "_scripts_directory", lambda user: None)


def run(argv, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def layered(root: Path) -> Path:
    files = {"pyproject.toml": ""}
    files.update(modules("src/views", 12, "import src.services.m0\n"))
    files.update(modules("src/services", 12))
    return write(root, files)


# ---------- A7.2: the values and their refusal ----------

def test_graph_gives_the_proposal_and_names_the_name_inference(tmp_path):
    root = graph_project(tmp_path / "p")
    guard = Headrace(str(root))
    graph = guard.generate_rules(layers_from="graph")
    assert [layer["name"] for layer in graph["layers"]] == ["cyc1", "cyc2", "top", "mid", "low", "pkg_files"]
    assert list(graph)[-3:] == ["layer_inference", "languages", "notes"]  # the families' size limits (design D)
    assert graph["layer_inference"] == {"from": "graph", "root": "src/pkg", "both_ways": [["cyc1", "cyc2"]],
                                        "both_ways_count": 1}
    names = guard.generate_rules(layers_from="names")
    assert names["layers"] == [] and "layer_inference" not in names


def test_auto_takes_the_names_when_they_give_layers(tmp_path):
    root = layered(tmp_path / "p")
    guard = Headrace(str(root))
    assert guard.generate_rules(layers_from="auto") == guard.generate_rules(layers_from="names")
    assert [layer["name"] for layer in guard.generate_rules(layers_from="graph")["layers"]] == ["views", "services"]


def test_auto_takes_the_graph_when_the_names_give_none(tmp_path):
    guard = Headrace(str(graph_project(tmp_path / "p")))
    assert guard.generate_rules(layers_from="auto") == guard.generate_rules(layers_from="graph")


def test_names_is_the_name_inference_alone(tmp_path):
    root = graph_project(tmp_path / "p")
    rules = Headrace(str(root)).generate_rules(layers_from="names")
    manager = ConfigManager(root, language="python")
    assert rules["layers"] == manager.infer_layers(gitignore=None) == []


@pytest.mark.parametrize("value", ["x", "", "Graph", None, 1])
def test_an_unknown_value_is_a_value_error(tmp_path, value):
    with pytest.raises(ValueError) as error:
        Headrace(str(graph_project(tmp_path / "p"))).generate_rules(layers_from=value)
    assert str(error.value) == f"unknown layers_from '{value}' (one of: auto, names, graph)"


def test_the_mcp_tool_takes_the_argument_and_refuses_an_unknown_value(tmp_path):
    tool = GenerateRulesTool()
    schema = tool.get_tool_schema()["inputSchema"]["properties"]["layers_from"]
    assert schema["enum"] == ["auto", "names", "graph"] and schema["type"] == "string"
    guard = Headrace(str(graph_project(tmp_path / "p")))
    answer, api = tool.execute_tool(guard, {"layers_from": "graph"}), guard.generate_rules(layers_from="graph")
    # the same answer, but that the tool's notes quote the names of the repository (design K12, line Q)
    assert {key: value for key, value in answer.items() if key != "notes"} == {
        key: value for key, value in api.items() if key != "notes"}
    root = api["layer_inference"]["root"]
    assert answer["notes"] == [note.replace(f"below {root}", f"below '{root}'") for note in api["notes"]]
    assert tool.execute_tool(guard, {"layers_from": "names"})["layers"] == []
    # a direct call is validated as the server validates it (A-6d of 2026-11-24)
    assert tool.execute_tool(guard, {"layers_from": "x"}) == {
        "error": "invalid arguments: argument layers_from must be one of: 'auto', 'names', 'graph'"}
    # the server validates the arguments against the schema before the tool runs
    assert validate_arguments(tool.get_tool_schema()["inputSchema"], {"layers_from": "x"}, "generate_rules") == (
        "argument layers_from must be one of: 'auto', 'names', 'graph'")


def test_init_refuses_an_unknown_value_and_writes_nothing(tmp_path, monkeypatch, capsys):
    root = graph_project(tmp_path / "p")
    code, out, err = run(["init", str(root), "--layers-from", "x"], monkeypatch, capsys)
    assert code == 2 and err == f"error: {UNKNOWN}\n" and out == ""
    assert not (root / ".headrace" / "rules.yaml").exists() and not (root / ".headrace" / "enforcement.json").exists()


def test_init_takes_each_value(tmp_path, monkeypatch, capsys):
    for value, names in (("names", []), ("graph", ["cyc1", "cyc2", "top", "mid", "low", "pkg_files"])):
        root = graph_project(tmp_path / value)
        code, _, _ = run(["init", str(root), "--layers-from", value], monkeypatch, capsys)
        rules = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
        assert code == 0 and [layer["name"] for layer in rules["layers"]] == names
        assert "layer_inference" not in rules and "notes" not in rules


# ---------- Ruling 12 and A7.10b: the notes ----------

D4_NOTE = ("no layers were inferred: no directory carries a name the inference knows (such as views, services, "
           "repositories, or models), so the layer dependency check stays off until layers are written in the "
           "rules file; the layer syntax is in CONFIG.md, section 2 (Layers)")
POINTER = ('; generate_rules with layers_from "graph" (headrace init --layers-from graph) proposes layers from the '
           'import graph')
PROPOSAL_NOTE = ("the layers are a proposal inferred from the import graph below src/pkg: each forbidden dependency is "
                 "the reverse of a one-way dependency the code has today; 1 pair imports each other both ways and gets "
                 "no rule; review them before relying on them")
AUTO_DECLINED = ("no layers were inferred: no directory carries a name the inference knows (such as views, services, "
                 "repositories, or models), and the import graph gives no proposal (fewer than 20 source files), so "
                 "the layer dependency check stays off until layers are written in the rules file; the layer syntax "
                 "is in CONFIG.md, section 2 (Layers)")
GRAPH_DECLINED = ("no layers were inferred: the import graph gives no proposal (fewer than 20 source files), so the "
                  "layer dependency check stays off until layers are written in the rules file; the layer syntax is "
                  "in CONFIG.md, section 2 (Layers)")


def flat(root: Path) -> Path:
    return write(root, {"pyproject.toml": "", "pkg/__init__.py": "", "pkg/core.py": "x = 1\n"})


@pytest.mark.parametrize("layers_from", ["auto", "graph"])
def test_a_proposal_is_marked_as_one_in_the_notes(tmp_path, layers_from):
    rules = Headrace(str(graph_project(tmp_path / "p"))).generate_rules(layers_from=layers_from)
    assert rules["notes"] == [PROPOSAL_NOTE]


def test_the_note_counts_the_pairs():
    from headrace.layer_graph_infer import pairs_text
    assert pairs_text(0) == "0 pairs import each other both ways and get no rule"
    assert pairs_text(3) == "3 pairs import each other both ways and get no rule"


def test_names_points_to_the_graph_when_it_finds_nothing(tmp_path):
    rules = Headrace(str(flat(tmp_path / "p"))).generate_rules(layers_from="names")
    assert rules["notes"] == [D4_NOTE + POINTER] and "layer_inference" not in rules


def test_auto_says_both_facts_when_the_graph_declines(tmp_path):
    rules = Headrace(str(flat(tmp_path / "p"))).generate_rules(layers_from="auto")
    assert rules["layers"] == [] and rules["notes"] == [AUTO_DECLINED]
    assert rules["layer_inference"] == {"from": "graph", "declined": "fewer than 20 source files"}


def test_graph_says_its_own_reason_when_it_declines(tmp_path):
    rules = Headrace(str(flat(tmp_path / "p"))).generate_rules(layers_from="graph")
    assert rules["layers"] == [] and rules["notes"] == [GRAPH_DECLINED]


@pytest.mark.parametrize("layers_from", ["auto", "names"])
def test_layers_from_the_names_need_no_note(tmp_path, layers_from):
    rules = Headrace(str(layered(tmp_path / "p"))).generate_rules(layers_from=layers_from)
    assert rules["layers"] and rules["notes"] == [] and "layer_inference" not in rules


# ---------- Ruling 13: the comment above layers: and the next step of init ----------

REVIEW_STEP = "  - review the layers in .headrace/rules.yaml, then run headrace rules check"
PROPOSAL_STEP = ("  - review the proposed layers in .headrace/rules.yaml (inferred from the import graph), then run "
                 "headrace rules check")
PROPOSAL_COMMENT = ("# Proposed layers, inferred from the import graph below src/pkg (headrace init --layers-from graph): "
                    "review them before relying on them.\n"
                    "# Each forbidden dependency keeps a dependency one-way as the code has it today; these pairs "
                    "import each other both ways and have no rule: cyc1<->cyc2\nlayers:\n")
AUTO_CLAUSE = ("no directory carries a name the inference knows, and the import graph gives no proposal: fewer than 20 "
               "source files")
NO_LAYER_COMMENT = ("# No layers were inferred (no directory carries a name the inference knows): the layer check "
                    "stays off\n# until layers are written here by hand (CONFIG.md, section 2)\nlayers: []\n")
NO_LAYER_STEP = ("  - no layers were inferred: write them by hand in .headrace/rules.yaml for the layer check to run, "
                 "then run headrace rules check")


def init_text(root: Path, monkeypatch, capsys, *options):
    code, out, err = run(["init", str(root), *options], monkeypatch, capsys)
    assert code == 0 and err == ""
    return out.splitlines(), (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")


@pytest.mark.parametrize("options", [("--layers-from", "graph"), ("--layers-from", "auto")])
def test_init_marks_the_proposal_above_the_layers_and_in_its_step(tmp_path, monkeypatch, capsys, options):
    lines, text = init_text(graph_project(tmp_path / "p"), monkeypatch, capsys, *options)
    assert PROPOSAL_COMMENT in text
    assert PROPOSAL_STEP in lines and REVIEW_STEP not in lines


def test_init_names_the_first_ten_pairs_and_counts_the_rest(tmp_path, monkeypatch, capsys):
    files = {"pyproject.toml": ""}
    names = [f"u{i}" for i in range(6)]
    for name in names:
        imports = "".join(f"import {other}.m0\n" for other in names if other != name)
        files.update(modules(name, 3, imports + ("import base.m0\n" if name == "u0" else "")))
    files.update(modules("base", 3))
    lines, text = init_text(write(tmp_path / "p", files), monkeypatch, capsys, "--layers-from", "graph")
    pairs = [f"{a}<->{b}" for i, a in enumerate(names) for b in names[i + 1:]]
    assert ("these pairs import each other both ways and have no rule: " + ", ".join(pairs[:10]) + ", and 5 more\n"
            ) in text


def test_init_without_both_ways_pairs_says_only_what_the_rules_keep(tmp_path, monkeypatch, capsys):
    files = {"pyproject.toml": ""}
    files.update(modules("a", 10, "import b.m0\n"))
    files.update(modules("b", 10))
    _, text = init_text(write(tmp_path / "p", files), monkeypatch, capsys, "--layers-from", "graph")
    assert ("# Proposed layers, inferred from the import graph below . (headrace init --layers-from graph): review them "
            "before relying on them.\n# Each forbidden dependency keeps a dependency one-way as the code has it "
            "today.\nlayers:\n") in text


@pytest.mark.parametrize("layers_from, clause", [
    ("auto", AUTO_CLAUSE), ("graph", "the import graph gives no proposal: fewer than 20 source files")])
def test_init_says_why_the_graph_gave_nothing(tmp_path, monkeypatch, capsys, layers_from, clause):
    lines, text = init_text(flat(tmp_path / "p"), monkeypatch, capsys, "--layers-from", layers_from)
    assert (f"# No layers were inferred ({clause}): the layer check stays off\n# until layers are written here by "
            f"hand (CONFIG.md, section 2)\nlayers: []\n") in text
    assert (f"  - no layers were inferred ({clause}): write them by hand in .headrace/rules.yaml for the layer check "
            f"to run, then run headrace rules check") in lines
    assert NO_LAYER_STEP not in lines and REVIEW_STEP not in lines


def test_init_with_names_keeps_the_comment_and_step_of_d4(tmp_path, monkeypatch, capsys):
    lines, text = init_text(flat(tmp_path / "p"), monkeypatch, capsys, "--layers-from", "names")
    assert NO_LAYER_COMMENT in text and NO_LAYER_STEP in lines and "import graph" not in text


def odd_project(root: Path, odd: str) -> Path:
    """a project whose source root and one unit carry the name odd: the unit imports c both ways"""
    files = {"pyproject.toml": ""}
    files.update(modules(f"{odd}/{odd}", 7, "x = 1\n"))
    files.update(modules(f"{odd}/c", 7, "x = 2\n"))
    files.update(modules(f"{odd}/low", 7, "x = 3\n"))
    return write(root, files)


def test_a_line_break_in_a_directory_name_stays_inside_the_comment(tmp_path, monkeypatch, capsys):
    from headrace.layer_graph_infer import GraphProposal
    from headrace import layer_graph_infer
    odd = "we\nird x"
    proposals = {}
    for label, name in (("plain", "weirdx"), ("odd", odd)):
        root = odd_project(tmp_path / label, name)
        pairs = ((name, "c"),)
        proposal = GraphProposal([{"name": name, "pattern": f"{name}/{name}/**", "forbidden_dependencies": []},
                                  {"name": "c", "pattern": f"{name}/c/**", "forbidden_dependencies": []},
                                  {"name": "low", "pattern": f"{name}/low/**", "forbidden_dependencies": ["c"]}],
                                 name, pairs)
        monkeypatch.setattr(layer_graph_infer, "propose_layers", lambda guard, p=proposal: p)
        lines, text = init_text(root, monkeypatch, capsys, "--layers-from", "graph")
        proposals[label] = (lines, text, yaml.safe_load(text))
    lines, text, rules = proposals["odd"]
    plain = proposals["plain"][2]
    assert list(rules) == list(plain)
    assert [list(layer) for layer in rules["layers"]] == [list(layer) for layer in plain["layers"]]
    assert rules["layers"][0]["name"] == odd
    assert "below we\\nird\\u2028x (headrace init" in text and "we\\nird\\u2028x<->c" in text
    head = text[:text.index("\nlayers:\n")]
    assert all(line.startswith("#") for line in head.splitlines() if line)
    assert PROPOSAL_STEP in lines


def test_the_real_inference_over_a_directory_with_a_line_break(tmp_path, monkeypatch, capsys):
    """the source root and a unit carry a line break; the files import each other relatively"""
    texts = {}
    for label, name in (("plain", "oddname"), ("odd", "odd\nname")):
        files = {"pyproject.toml": ""}
        files.update(modules(f"{name}/{name}", 7, "from ..c import m0\n"))
        files.update(modules(f"{name}/c", 7, "from ..top import m0\n"))
        files.update(modules(f"{name}/top", 7, "from ..c import m1\n"))
        files.update({f"{name}/__init__.py": "", f"{name}/{name}/__init__.py": "", f"{name}/c/__init__.py": "",
                      f"{name}/top/__init__.py": ""})
        lines, text = init_text(write(tmp_path / label, files), monkeypatch, capsys, "--layers-from", "graph")
        texts[label] = text
    odd, plain = yaml.safe_load(texts["odd"]), yaml.safe_load(texts["plain"])
    assert list(odd) == list(plain)
    assert [sorted(layer) for layer in odd["layers"]] == [sorted(layer) for layer in plain["layers"]]
    assert [layer["forbidden_dependencies"] for layer in odd["layers"]] == [
        [n.replace("oddname", "odd\nname") for n in layer["forbidden_dependencies"]] for layer in plain["layers"]]
    assert "below odd\\nname (headrace init" in texts["odd"] and "c<->top" in texts["odd"]
    head = texts["odd"][:texts["odd"].index("\nlayers:\n")]
    assert all(line.startswith("#") for line in head.splitlines() if line)
    assert PROPOSAL_STEP in lines


# ---------- Ruling 14: a template with layers wins; one without keeps the proposal ----------

@pytest.mark.parametrize("layers_from", ["auto", "graph"])
def test_a_template_with_layers_wins_and_no_inference_runs(tmp_path, monkeypatch, layers_from):
    from headrace import layer_graph_infer
    from headrace.rule_ui import RuleUI

    def fail(guard):
        raise AssertionError("the graph inference ran")

    monkeypatch.setattr(layer_graph_infer, "propose_layers", fail)
    rules = Headrace(str(graph_project(tmp_path / "p"))).generate_rules(template="r_package", layers_from=layers_from)
    template = next(t for t in RuleUI.TEMPLATES if t.name == "r_package")
    assert rules["layers"] == template.config["layers"] and "layer_inference" not in rules
    assert rules["notes"] == []


def test_a_template_without_layers_keeps_the_proposal(tmp_path, monkeypatch, capsys):
    root = graph_project(tmp_path / "p")
    rules = Headrace(str(root)).generate_rules(template="strict", layers_from="graph")
    assert rules["layers"] == Headrace(str(root)).generate_rules(layers_from="graph")["layers"]
    assert rules["layer_inference"]["root"] == "src/pkg" and rules["notes"] == [PROPOSAL_NOTE]
    lines, text = init_text(root, monkeypatch, capsys, "--template", "strict", "--layers-from", "graph")
    assert PROPOSAL_COMMENT in text and PROPOSAL_STEP in lines


# ---------- Ruling 15: rules check reads a proposal as ordinary layers ----------

def test_rules_check_accepts_the_written_proposal(tmp_path, monkeypatch, capsys):
    root = graph_project(tmp_path / "p")
    init_text(root, monkeypatch, capsys, "--layers-from", "graph")
    code, out, _ = run(["rules", "check", str(root)], monkeypatch, capsys)
    assert code == 0
    # After the version line (ruling A12 of 2026-11-20), and the line without the extra (class-methods-check, NS4)
    from test_rules_check_version import _extra_lines
    lines = out.splitlines(True)
    assert [line.rstrip("\n") for line in lines[1:1 + len(_extra_lines())]] == _extra_lines()
    out = "".join(lines[:1] + lines[1 + len(_extra_lines()):])
    assert out.split("\n", 1)[1] == ("info: rules file: .headrace/rules.yaml\n"
                                     "info: enforcement configuration: .headrace/enforcement.json\n"
                                     # the family whose size limits init writes (design D, announced)
                                     "info: family python: rules from .headrace/rules.yaml: languages.python; the view: "
                                     "rules check --families\n"
                                     # the fallback sentence of the block's comment (the designer's later third
                                     # version, section 3, part 3)
                                     "info: A language with nothing written here and no rules file of its own takes "
                                     "the limits the shared size section writes, else the built-in defaults\n")


# ---------- Ruling 16: the MCP result stays small ----------

def test_the_mcp_result_holds_no_weights_or_sizes(tmp_path):
    result = GenerateRulesTool().execute_tool(Headrace(str(graph_project(tmp_path / "p"))), {"layers_from": "graph"})
    assert set(result["layer_inference"]) == {"from", "root", "both_ways", "both_ways_count"}
    assert all(set(layer) == {"name", "pattern", "forbidden_dependencies"} for layer in result["layers"])


def test_every_entry_point_has_the_one_default():
    import inspect
    from headrace.cli_init import _init_rules_text, init_project
    from headrace.layer_graph_infer import DEFAULT_LAYERS_FROM
    for function in (Headrace.generate_rules, init_project, _init_rules_text):
        assert inspect.signature(function).parameters["layers_from"].default == DEFAULT_LAYERS_FROM


# ---------- T3-2 (the integrator of batch 3): the documents say when generate_rules scans ----------

API_SCAN = ("with `proposals` true (the default), for its proposals, and with `layers_from` `graph`, and with `auto` (the "
            "default) when the directory names give no layer that forbids anything, it scans the project first, whether or not it then proposes layers: the scan creates `.headrace/cache/`, appends one "
            "snapshot to the size trend (`history.jsonl`) unless it equals the last one in every field but `timestamp`, "
            "and takes about as long as a check of the project")
CONFIG_SCAN = ("In `auto`, `generate_rules` and `headrace init` scan the project whenever the directory names give no "
               "layer that forbids anything, also when the import graph then gives no proposal, and for their proposals (section 10) "
               "they scan it always (unless `proposals` is false, `headrace init --no-proposals`); the scan writes `.headrace/cache/` and one "
               "size-trend snapshot (none when it equals the last one), and takes about as long as a check of the project.")


def test_the_documents_say_when_generate_rules_scans(tmp_path):
    root = Path(__file__).resolve().parents[1]
    assert API_SCAN in (root / "docs" / "API.md").read_text(encoding="utf-8")
    assert CONFIG_SCAN in (root / "CONFIG.md").read_text(encoding="utf-8")
    # What the sentences say: a decline in auto scans too (cache and one trend snapshot); names without proposals never
    # scans, and the proposals scan
    declined = write(tmp_path / "small", {"pyproject.toml": "", **modules("a", 3), **modules("b", 3)})
    assert "declined" in Headrace(str(declined)).generate_rules()["layer_inference"]
    history = declined / ".headrace" / "cache" / "history.jsonl"
    # two snapshots: the scan of the decline, and the scan of the proposals under the rules being written, whose size
    # limits under languages.python give the snapshot a by_family (design D), so it equals the first in no field
    assert len(history.read_text(encoding="utf-8").splitlines()) == 2
    plain = write(tmp_path / "names", {"pyproject.toml": "", **modules("a", 3)})
    Headrace(str(plain)).generate_rules(layers_from="names", proposals=False)
    assert not (plain / ".headrace").exists()
    Headrace(str(plain)).generate_rules(layers_from="names")
    assert (plain / ".headrace" / "cache").is_dir()
