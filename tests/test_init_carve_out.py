"""The carve-out (design of init's proposals, section 5; stream carve-out): where a layer directory of one layer holds a
layer directory of another, the containing pattern is kept and the inner layer's entry is written before it, so that
the first matching layer gives the inner directory's files to the inner layer and the other files of the containing
directory to the containing one. Today's drop stays where the layers nest in each other both ways, and where the
containing pattern has no scanned file of its own. Where the order departs from the table's, a comment line above
layers says so (ruling K1)."""
import sys
from pathlib import Path

import pytest
import yaml

from headrace import Headrace
from headrace.checkers.dependency import DependencyChecker
from headrace.cli import main

from test_layer_graph_infer import graph_project, write

COMMENT = ("# models: App/Views/Explore/Models is written before App/Views/**, which holds it (the first matching layer "
           "wins)\n")
WWDC = {
    "pyproject.toml": "",
    "App/Views/root_view.py": "x = 1\n",
    "App/Views/tab_view.py": "x = 2\n",
    "App/Views/Explore/explore_view.py": "x = 3\n",
    "App/Views/Explore/Models/session.py": "x = 4\n",
    "App/Views/Explore/Models/track.py": "x = 5\n",
}
CARVED = [{"name": "models", "pattern": "App/Views/Explore/Models/**", "forbidden_dependencies": []},
          {"name": "presentation", "pattern": "App/Views/**", "forbidden_dependencies": []}]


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


def init_text(root: Path, monkeypatch, capsys, *options) -> str:
    code, _, err = run(["init", str(root), *options], monkeypatch, capsys)
    assert code == 0 and err == ""
    return (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")


def written_layers(text: str) -> list:
    return yaml.safe_load(text)["layers"]


def with_services(root: Path) -> Path:
    """the WWDC shape and a services directory: services forbids presentation, so the names forbid something"""
    return write(root, {**WWDC, "App/Services/sync_service.py": "import os\n"})


# ---------- 1. The WWDC shape ----------

def test_names_write_the_inner_layer_before_the_containing_one_with_both_patterns(tmp_path, monkeypatch, capsys):
    text = init_text(write(tmp_path / "p", WWDC), monkeypatch, capsys, "--layers-from", "names")
    assert written_layers(text) == CARVED


def test_every_file_below_the_containing_directory_is_in_a_layer(tmp_path, monkeypatch, capsys):
    text = init_text(write(tmp_path / "p", WWDC), monkeypatch, capsys, "--layers-from", "names")
    checker = DependencyChecker(written_layers(text))
    assert {rel: checker.layer_of(rel) for rel in WWDC if rel.startswith("App/Views/")} == {
        "App/Views/root_view.py": "presentation", "App/Views/tab_view.py": "presentation",
        "App/Views/Explore/explore_view.py": "presentation", "App/Views/Explore/Models/session.py": "models",
        "App/Views/Explore/Models/track.py": "models"}


def test_a_comment_line_above_layers_names_the_inner_layer_its_directory_and_the_containing_pattern(
        tmp_path, monkeypatch, capsys):
    text = init_text(write(tmp_path / "p", WWDC), monkeypatch, capsys, "--layers-from", "names")
    assert COMMENT + "layers:\n" in text and text.count("is written before") == 1


def test_rules_check_finds_nothing_to_say_about_the_carved_out_layers(tmp_path, monkeypatch, capsys):
    root = write(tmp_path / "p", WWDC)
    init_text(root, monkeypatch, capsys, "--layers-from", "names")
    code, out, err = run(["rules", "check", str(root)], monkeypatch, capsys)
    assert code == 0
    assert "warning" not in out + err and "error" not in out + err


def test_the_comment_shows_a_line_break_of_a_directory_name_inside_the_comment(tmp_path, monkeypatch, capsys):
    odd = {rel.replace("App/", "A\npp/"): text for rel, text in WWDC.items()}
    text = init_text(write(tmp_path / "p", odd), monkeypatch, capsys, "--layers-from", "names")
    line = next(line for line in text.splitlines() if "is written before" in line)
    assert line.startswith("# models: A") and "pp/Views/Explore/Models is written before A" in line
    assert [layer["name"] for layer in written_layers(text)] == ["models", "presentation"]


# ---------- 2. auto ----------

def test_auto_carves_out_where_the_names_forbid_something(tmp_path, monkeypatch, capsys):
    text = init_text(with_services(tmp_path / "p"), monkeypatch, capsys)
    assert written_layers(text) == CARVED + [
        {"name": "services", "pattern": "App/Services/**", "forbidden_dependencies": ["presentation"]}]
    assert COMMENT + "layers:\n" in text


def test_auto_keeps_the_graph_proposal_untouched_where_the_names_forbid_nothing(tmp_path, monkeypatch, capsys):
    files = {"src/pkg/top/Views/v.py": "x = 1\n", "src/pkg/top/Views/Models/m.py": "x = 2\n"}
    auto = init_text(write(graph_project(tmp_path / "a"), files), monkeypatch, capsys)
    graph = init_text(write(graph_project(tmp_path / "g"), files), monkeypatch, capsys, "--layers-from", "graph")
    assert written_layers(auto) == written_layers(graph) and "is written before" not in auto


# ---------- 3, 4. Today's drop where it stays ----------

def test_layers_nesting_in_each_other_both_ways_keep_todays_drop(tmp_path, monkeypatch, capsys):
    root = write(tmp_path / "p", {"pyproject.toml": "", "a/views/v.py": "x = 1\n", "a/views/models/m.py": "x = 2\n",
                                  "b/models/m.py": "x = 3\n", "b/models/views/v.py": "x = 4\n"})
    text = init_text(root, monkeypatch, capsys, "--layers-from", "names")
    assert written_layers(text) == [
        {"name": "presentation", "pattern": "b/models/views/**", "forbidden_dependencies": []},
        {"name": "models", "pattern": "a/views/models/**", "forbidden_dependencies": []}]
    assert "is written before" not in text


def test_layers_nesting_in_a_circle_through_three_layers_keep_todays_drop(tmp_path, monkeypatch, capsys):
    root = write(tmp_path / "p", {"pyproject.toml": "", "a/views/v.py": "x = 1\n", "a/views/services/s.py": "x = 2\n",
                                  "b/services/s.py": "x = 3\n", "b/services/models/m.py": "x = 4\n",
                                  "c/models/m.py": "x = 5\n", "c/models/views/v.py": "x = 6\n"})
    text = init_text(root, monkeypatch, capsys, "--layers-from", "names")
    assert [(layer["name"], layer["pattern"]) for layer in written_layers(text)] == [
        ("presentation", "c/models/views/**"), ("services", "a/views/services/**"), ("models", "b/services/models/**")]
    assert "is written before" not in text


def test_a_containing_pattern_without_a_file_of_its_own_keeps_todays_drop(tmp_path, monkeypatch, capsys):
    root = write(tmp_path / "p", {"pyproject.toml": "", "App/Views/Explore/Models/session.py": "x = 1\n"})
    text = init_text(root, monkeypatch, capsys, "--layers-from", "names")
    assert written_layers(text) == [
        {"name": "models", "pattern": "App/Views/Explore/Models/**", "forbidden_dependencies": []}]
    assert "is written before" not in text


def test_a_test_file_of_the_containing_directory_is_a_scanned_file_of_its_own(tmp_path, monkeypatch, capsys):
    root = write(tmp_path / "p", {"pyproject.toml": "", "App/Views/Explore/Models/session.py": "x = 1\n",
                                  "App/Views/test_views.py": "x = 2\n"})
    text = init_text(root, monkeypatch, capsys, "--layers-from", "names")
    assert written_layers(text) == CARVED


# ---------- 5. Projects without a carve-out ----------

def test_the_table_order_stays_where_the_inner_layer_comes_first_in_it(tmp_path, monkeypatch, capsys):
    root = write(tmp_path / "p", {"pyproject.toml": "", "core/models/m.py": "x = 1\n",
                                  "core/models/views/v.py": "x = 2\n", "site/views/w.py": "x = 3\n"})
    text = init_text(root, monkeypatch, capsys, "--layers-from", "names")
    assert written_layers(text) == [
        {"name": "presentation", "pattern": "core/models/views/**, site/views/**", "forbidden_dependencies": []},
        {"name": "models", "pattern": "core/models/**", "forbidden_dependencies": []}]
    assert "is written before" not in text


def test_three_nested_layers_are_written_innermost_first(tmp_path, monkeypatch, capsys):
    root = write(tmp_path / "p", {"pyproject.toml": "", "ui/u.py": "x = 1\n", "ui/services/s.py": "x = 2\n",
                                  "ui/services/models/m.py": "x = 3\n"})
    text = init_text(root, monkeypatch, capsys, "--layers-from", "names")
    assert [(layer["name"], layer["pattern"]) for layer in written_layers(text)] == [
        ("models", "ui/services/models/**"), ("services", "ui/services/**"), ("presentation", "ui/**")]
    assert ("# models: ui/services/models is written before ui/services/**, which holds it (the first matching layer "
            "wins)\n# services: ui/services is written before ui/**, which holds it (the first matching layer wins)\n"
            "layers:\n") in text


def test_a_containing_layer_moves_no_further_than_right_after_its_inner_layers(tmp_path, monkeypatch, capsys):
    root = write(tmp_path / "p", {"pyproject.toml": "", "src/views/v.py": "x = 1\n", "src/services/s.py": "x = 2\n",
                                  "src/services/models/m.py": "x = 3\n"})
    text = init_text(root, monkeypatch, capsys, "--layers-from", "names")
    assert [layer["name"] for layer in written_layers(text)] == ["presentation", "models", "services"]


def test_nested_directories_of_one_layer_and_separate_layers_stay_as_they_were(tmp_path):
    root = write(tmp_path / "p", {"pyproject.toml": "", "src/views/v.py": "x = 1\n",
                                  "src/views/admin/views/a.py": "x = 2\n", "src/services/s.py": "x = 3\n",
                                  "src/models/m.py": "x = 4\n"})
    assert Headrace(str(root)).generate_rules(layers_from="names")["layers"] == [
        {"name": "presentation", "pattern": "src/views/**, src/views/admin/views/**",
         "forbidden_dependencies": []},
        {"name": "services", "pattern": "src/services/**", "forbidden_dependencies": ["presentation"]},
        {"name": "models", "pattern": "src/models/**", "forbidden_dependencies": []}]


# ---------- 6. The first check after init ----------

def test_the_files_that_were_in_no_layer_are_checked_by_their_layers_rules(tmp_path, monkeypatch, capsys):
    root = with_services(tmp_path / "p")
    (root / "App/Services/sync_service.py").write_text("from App.Views import root_view\n", encoding="utf-8")
    init_text(root, monkeypatch, capsys)
    code, out, _ = run(["check", "--no-baseline", "--format", "json", str(root)], monkeypatch, capsys)
    import json
    found = [(v["file"], v["severity"], v["message"]) for v in json.loads(out)["violations"]
             if v["type"] == "dependency"]
    assert found and all(file == "App/Services/sync_service.py" and "presentation" in message
                         for file, _, message in found)
