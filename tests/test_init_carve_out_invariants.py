"""The invariants of the carve-out (the lead's rulings on its review, 2026-11-30), over the grid of init_invariants:
(1) no file that has a layer under the layers main infers has another layer, or none, under the carve-out's; a file
that had none may gain one; (2) --layers-from auto consults the import graph exactly where main does. main's side is
init_invariants_main.json, written by main's code (see init_invariants); and the review's projects."""
import sys

import pytest

import init_invariants
from headrace import Headrace
from headrace.checkers.dependency import DependencyChecker
from headrace.cli import main
from headrace.config import ConfigManager

from test_layer_graph_infer import graph_project, write

GRID = init_invariants.grid()


@pytest.fixture(scope="module")
def main_records():
    return init_invariants.frozen()


def test_init_invariants_frozen_record_covers_the_grid(main_records):
    """a shape added to the grid needs main's record written again (the command is in init_invariants)"""
    assert sorted(main_records) == sorted(GRID)


@pytest.mark.parametrize("name", GRID)
def test_no_file_with_a_layer_under_main_changes_layer(tmp_path, main_records, name):
    head = init_invariants.inferred(init_invariants.make(tmp_path / "p", name))
    assert init_invariants.layers_changed(main_records[name], head, init_invariants.files(name), _language(name)) == {}


@pytest.mark.parametrize("name", GRID)
def test_auto_consults_the_graph_where_main_does(tmp_path, main_records, name):
    head = init_invariants.inferred(init_invariants.make(tmp_path / "p", name))
    assert init_invariants.auto_choice_changed(main_records[name], head) is None


def _language(name: str) -> str:
    return {"js": "javascript", "jvm": "java"}.get(name.split("/")[0], name.split("/")[0])


@pytest.mark.parametrize("name", GRID)
def test_every_sentence_about_layers_is_true_of_the_layers_it_speaks_of(tmp_path, monkeypatch, main_records, name):
    """invariant 3, widened by the third look (L5): written or not, with or without the carve-out as it says"""
    from headrace import cli_init
    monkeypatch.setenv("PATH", str(tmp_path / "no-path"))
    monkeypatch.setattr(cli_init, "_recorded_command", lambda name, windows: None)
    monkeypatch.setattr(cli_init, "_scripts_directory", lambda user: None)
    root = init_invariants.make(tmp_path / "p", name)
    given = init_invariants.inferred(root)["layers"]
    texts = init_invariants.init_texts(root)
    assert init_invariants.untrue_layer_sentences(*texts, given=given, without=main_records[name]["layers"]) == []


@pytest.mark.parametrize("name", init_invariants.generated())
def test_every_generated_shape_carves_out_or_names_why(tmp_path, main_records, name):
    """the ruling on L3 and L4: the carve-out is made wherever invariant 1 allows it, and a shape where it is not
    names its reason (both ways, or no order keeps every file's layer)"""
    head = init_invariants.inferred(init_invariants.make(tmp_path / "p", name))
    missing = init_invariants.carve_outs_not_made(name, main_records[name], head)
    assert {directory: reason for directory, reason in missing.items() if reason is None} == {}


@pytest.mark.parametrize("name", init_invariants.SAFE_CARVE_OUTS)
def test_a_carve_out_safe_for_every_header_is_made(tmp_path, main_records, name):
    head = init_invariants.inferred(init_invariants.make(tmp_path / "p", name))
    assert len(head["layers"]) > len(main_records[name]["layers"])


@pytest.mark.parametrize("family", sorted(init_invariants.FAMILIES))
def test_the_grid_is_not_vacuous_the_head_carves_out_in_every_family(tmp_path, main_records, family):
    name = f"{family}/one-level"
    head = init_invariants.inferred(init_invariants.make(tmp_path / "p", name))
    assert len(head["layers"]) > len(main_records[name]["layers"])


# ---------- The review's projects ----------

@pytest.fixture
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


@pytest.mark.parametrize("options", [("--layers-from", "names"), ()])
def test_a_header_of_a_nested_include_directory_keeps_its_layer_and_its_finding(
        tmp_path, monkeypatch, capsys, controlled_path, options):
    """the review's H1: the first check reports what it reports on main, exit 1"""
    root = write(tmp_path / "p", init_invariants.files("cpp/mirrors-both"))
    assert run(["init", str(root), *options], monkeypatch, capsys)[0] == 0
    code, out, _ = run(["check", "--no-baseline", str(root)], monkeypatch, capsys)
    assert code == 1
    assert ("(include/app/services/views/x.h:1) dependency from the 'presentation' layer on the 'repositories' layer "
            "is forbidden") in out


def test_auto_keeps_the_graph_where_the_kept_containing_layer_would_make_the_names_forbid_something(tmp_path):
    """the review's M1: main takes the graph's six layers; so does auto with the carve-out, through generate_rules and
    init alike"""
    files = {"src/pkg/top/Views/v.py": "x = 1\n", "src/pkg/top/Views/Models/m.py": "x = 2\n",
             "src/pkg/mid/services/s.py": "x = 3\n"}
    auto = Headrace(str(write(graph_project(tmp_path / "a"), files))).generate_rules(layers_from="auto")
    graph = Headrace(str(write(graph_project(tmp_path / "g"), files))).generate_rules(layers_from="graph")
    assert auto["layers"] == graph["layers"] and len(auto["layers"]) == 6
    assert auto["layer_inference"]["replaced_name_layers"] == ["services", "models"]


def test_a_directory_left_out_by_the_both_ways_rule_hands_its_files_to_the_containing_layer(tmp_path):
    """the review's L1, ruled to stay: views/models/f1.py had no layer on main and gains presentation"""
    root = init_invariants.make(tmp_path / "p", "python/both-ways-inside")
    checker = DependencyChecker(ConfigManager(root, language="python").infer_layers(gitignore=None))
    assert [checker.layer_of(rel) for rel in ("views/models/f1.py", "views/models/services/f2.py", "views/f0.py",
                                               "other/services/f3.py")] == [
        "presentation", "services", "presentation", "unknown"]


# ---------- The value of names_without_carve_out and the order of the names (the third look's L6) ----------

P1 = {"pyproject.toml": "", "App/Views/root_view.py": "x = 1\n", "App/Views/Explore/explore_view.py": "x = 2\n",
      "App/Views/Explore/Models/session.py": "x = 3\n", "App/Services/sync.py": "x = 4\n"}
M1 = {"src/pkg/top/Views/v.py": "x = 1\n", "src/pkg/top/Views/Models/m.py": "x = 2\n",
      "src/pkg/mid/services/s.py": "x = 3\n"}


def test_the_key_holds_the_layers_auto_decided_on_in_their_order(tmp_path):
    rules = Headrace(str(write(tmp_path / "p", P1))).generate_rules()
    assert rules["layer_inference"]["names_without_carve_out"] == ["services", "models"]
    assert rules["notes"][0].startswith("the layers the directory names give without the carve-out (services, models) "
                                        "forbid nothing, and the import graph gives no proposal (fewer than 20 source "
                                        "files), so the layers of the directory names stay, with the carve-out;")


def test_the_comment_and_the_step_name_the_layers_auto_decided_on_in_their_order(tmp_path, monkeypatch, capsys,
                                                                                 controlled_path):
    root = write(tmp_path / "p", P1)
    code, out, _ = run(["init", str(root)], monkeypatch, capsys)
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert code == 0
    assert ("# The layers the directory names give without the carve-out (services, models) forbid nothing, and the "
            "import graph gives no proposal: fewer than 20 source files.\n# The layers stay as the directory names "
            "give them, with the carve-out: review them before relying on them.\n") in text
    assert ("  - review the layers in .headrace/rules.yaml (the layers the directory names give without the carve-out "
            "forbid nothing, and the import graph gives no proposal: fewer than 20 source files), then run headrace "
            "rules check") in out.splitlines()


def test_where_the_graph_takes_their_place_the_sentences_say_without_the_carve_out(tmp_path, monkeypatch, capsys,
                                                                                  controlled_path):
    """the third look's L5: the names give three layers with the carve-out, one of which forbids another"""
    root = write(graph_project(tmp_path / "p"), M1)
    rules = Headrace(str(root)).generate_rules()
    assert rules["layer_inference"]["replaced_name_layers"] == ["services", "models"]
    assert rules["layer_inference"]["names_without_carve_out"] == ["services", "models"]
    assert rules["notes"][0].startswith("the layers the directory names give without the carve-out (services, models) "
                                        "forbid nothing, so the import graph was read instead; ")
    code, out, _ = run(["init", str(root)], monkeypatch, capsys)
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert ("# The layers the directory names give without the carve-out (services, models) forbid nothing, so the "
            "layers are taken from the import graph instead.\n") in text
    assert ("  - review the proposed layers in .headrace/rules.yaml (inferred from the import graph, since the layers "
            "the directory names give without the carve-out forbid nothing), then run headrace rules check"
            ) in out.splitlines()


# ---------- An answer depends on its arguments and the project, never on an earlier call (the look's M3) ----------

LEFT_OUT = {"pyproject.toml": "", "src/shop/views/v.py": "x = 1\n", "src/shop/views/inventory/go.mod": "module x\n\ngo 1.21\n",
            "src/shop/views/inventory/main.go": "package main\n\nfunc main() {}\n", "src/shop/services/s.py": "x = 2\n"}
CALLS = [(layers_from, template) for layers_from in ("auto", "names", "graph") for template in (None, "strict",
                                                                                                "clean_architecture")]


def _answer(root, layers_from, template, instance=None):
    return (instance or Headrace(str(root))).generate_rules(template=template, layers_from=layers_from)


@pytest.mark.parametrize("name", ["python/graph-carve", "cpp/mirrors-both", "cpp/gen-A1m-B1m", "left-out"])
def test_every_answer_of_a_used_instance_equals_a_fresh_instances(tmp_path, name):
    root = write(tmp_path / "p", LEFT_OUT) if name == "left-out" else init_invariants.make(tmp_path / "p", name)
    fresh = {call: _answer(root, *call) for call in CALLS}
    differ = []
    for first in CALLS:
        for second in CALLS:
            instance = Headrace(str(root))
            _answer(root, *first, instance=instance)
            if _answer(root, *second, instance=instance) != fresh[second]:
                differ.append((first, second))
    assert differ == []
