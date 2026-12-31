"""The grid of one output syntax, a glob written into a rules file (design K12, line G; rows C04-1, C04-2, and the
unit layer_graph_units dropped with no word): every glob init and generate_rules write comes back as the same set of
paths when it is read, through every reader of such a pattern (design K12, section 1, the row "a glob written into a
rules file"); one function decides it (checkers.path_globs.literal_glob); several patterns become a YAML list only
when a pattern holds a comma (the lead's ruling 9), so an ordinary tree's rules file stays as it was; a directory or
a unit no glob can name is said, never dropped."""
import sys
from pathlib import Path

import pytest
import yaml

from headrace.checkers.path_globs import (glob_match, ignore_pattern_matches, names_nothing, path_in_scope,
                                          scope_parts, split_patterns)

POSIX = sys.platform != "win32"

# The trees of the design: (the directory, the files a wrong reading of its glob would take as well)
TREES = {
    "comma and stars": ("a,**,b/views", ["a/x.py", "b/views/x.py", "c/views/x.py", "x.py"]),
    "leading blank": (" a/vendor", ["a/vendor/evil.py"]),
    "leading bang": ("!x", ["x/v.py"]),
    "set": ("[x]", ["x/v.py"]),
    "trailing blank": ("a ", ["a/v.py"]),
    "glob characters": ("a*b?c", ["aXbYc/v.py"]),
    "inner bang and blank": ("p/!q/ r", ["p/q/r/v.py", "p/!q/r/v.py"]),
}


def _tree(root: Path, directory: str, decoys) -> Path:
    for rel in [f"{directory}/m.py", *decoys]:
        path = root / rel
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("VALUE = 1\n", encoding="utf-8")
        except OSError:
            pytest.skip(f"this file system holds no file {rel!r}")
    return root


def round_trip_failures(value, directory: str, decoys, root: Path):
    """The readers of the rules file that do not read value (a pattern as a rules file holds it: a string or a list)
    as directory and everything below it, and nothing of decoys: [] when every one does"""
    from headrace.checkers.dependency import DependencyChecker
    from headrace.config_scope import normalize_scope
    from headrace.core_second_opinion_closed import _matches, protect_of
    from headrace.rule_ui import dump_rules_yaml
    target = f"{directory}/m.py"
    failed = []
    globs = split_patterns(value)
    if len(globs) != 1:
        return [f"split_patterns reads {len(globs)} patterns"]
    glob = globs[0]
    if not glob_match(glob, target) or any(glob_match(glob, path) for path in decoys):
        failed.append("glob_match")
    checker = DependencyChecker([{"name": "u", "pattern": value}])
    if checker.layer_of(target) != "u" or any(checker.layer_of(path) == "u" for path in decoys):
        failed.append("the layer check")
    if not ignore_pattern_matches(glob, target) or any(ignore_pattern_matches(glob, path) for path in decoys):
        failed.append("ignore_patterns")
    scope = normalize_scope(value, lambda text: failed.append(f"scope warns: {text}"))
    if scope is None or scope_parts(scope)[1] or not path_in_scope(scope, target) \
            or any(path_in_scope(scope, path) for path in decoys):
        failed.append("scope")
    if names_nothing(glob, root) is not None or glob.startswith("!"):
        failed.append("rules check (names_nothing, the level of an exclusion)")
    protect = protect_of({"protect": [glob]}, root)
    if glob not in protect.globs or not _matches(protect.globs[glob], [target]):
        failed.append("second_opinion.protect")
    read = yaml.safe_load(dump_rules_yaml({"layers": [{"name": "u", "pattern": value}]}))["layers"][0]["pattern"]
    if read != value:
        failed.append("the YAML of the rules file")
    return failed


@pytest.mark.parametrize("tree", sorted(TREES))
def test_a_literal_glob_of_a_directory_reads_back_as_that_directory_through_every_reader(tmp_path, tree):
    from headrace.checkers.path_globs import literal_glob, path_of_literal_glob, pattern_value
    directory, decoys = TREES[tree]
    root = _tree(tmp_path / "p", directory, decoys)
    glob = literal_glob(directory)
    assert glob is not None and path_of_literal_glob(glob) == directory
    assert round_trip_failures(pattern_value([glob + "/**"]), directory, decoys, root) == []


# The trees whose directory, written as it is with /** after it, some reader takes for another set of paths (a trailing
# blank or an inner ! is no trouble there: the pattern goes on after it)
MISREAD = ("comma and stars", "glob characters", "leading bang", "leading blank", "set")


@pytest.mark.parametrize("tree", MISREAD)
def test_the_directory_written_as_it_is_does_not_read_back(tmp_path, tree):
    """the twin: the form init wrote before (the directory and /**) misreads each of these trees"""
    directory, decoys = TREES[tree]
    root = _tree(tmp_path / "p", directory, decoys)
    assert round_trip_failures(directory + "/**", directory, decoys, root) != []


def test_several_patterns_are_one_string_unless_one_holds_a_comma():
    from headrace.checkers.path_globs import pattern_value
    assert pattern_value(["src/views/**", "web/views/**"]) == "src/views/**, web/views/**"
    assert pattern_value(["src/views/**"]) == "src/views/**"
    assert pattern_value(["a,b/views/**", "c/views/**"]) == ["a,b/views/**", "c/views/**"]
    assert split_patterns(pattern_value(["a,b/views/**", "c/views/**"])) == ["a,b/views/**", "c/views/**"]


def test_no_glob_names_a_path_with_a_backslash_and_the_reason_says_why():
    from headrace.checkers.path_globs import literal_glob, why_unnamed
    assert literal_glob("a\\b") is None and literal_glob("") is None
    assert "backslash" in why_unnamed("a\\b")
    assert literal_glob("src/views") == "src/views"  # an ordinary path is its own glob, as written before
    assert literal_glob("!x", at_start=False) == "!x" and literal_glob("!x") == "/!x"


# ---------- the writers: generate_rules (the name inference), init, the proposals' cover, the graph's units ----------

def _write(root: Path, files) -> Path:
    for rel in files:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("VALUE = 1\n", encoding="utf-8")
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    return root


# (files, the layer each file must fall in, as the layer check reads the layers generate_rules writes)
NAMED_TREES = {
    "comma and stars": {"a,**,b/views/v.py": "presentation", "other/services/s.py": "services"},
    "set": {"[x]/views/v.py": "presentation", "x/services/w.py": "services"},
    "leading blank": {" a/views/v.py": "presentation", "a/services/s.py": "services"},
    "leading bang": {"!x/views/v.py": "presentation", "y/services/s.py": "services"},
}


@pytest.mark.parametrize("tree", sorted(NAMED_TREES))
def test_the_layers_generate_rules_writes_read_back_as_the_directories_found(tmp_path, tree):
    from headrace import Headrace
    from headrace.checkers.dependency import DependencyChecker
    files = NAMED_TREES[tree]
    root = _write(tmp_path / "p", files)
    layers = Headrace(str(root)).generate_rules(layers_from="names")["layers"]
    checker = DependencyChecker(layers)
    assert {path: checker.layer_of(path) for path in files} == files
    for layer in layers:
        for glob in split_patterns(layer["pattern"]):
            assert names_nothing(glob, root) is None and not glob.startswith("!"), glob


def test_an_ordinary_tree_s_layers_are_written_as_before(tmp_path):
    from headrace import Headrace
    root = _write(tmp_path / "p", ["src/views/v.py", "lib/views/w.py", "src/services/s.py"])
    layers = Headrace(str(root)).generate_rules(layers_from="names")["layers"]
    assert [(layer["name"], layer["pattern"]) for layer in layers] == [
        ("presentation", "lib/views/**, src/views/**"), ("services", "src/services/**")]


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_a_layer_directory_no_glob_can_name_is_left_out_and_said(tmp_path):
    from headrace import Headrace
    root = _write(tmp_path / "p", ["a\\b/views/v.py", "c/views/w.py", "c/services/s.py"])
    rules = Headrace(str(root)).generate_rules(layers_from="names")
    patterns = [glob for layer in rules["layers"] for glob in split_patterns(layer["pattern"])]
    assert patterns == ["c/views/**", "c/services/**"]
    assert any("a\\b/views" in note and "backslash" in note for note in rules["notes"]), rules["notes"]


def test_the_carve_out_comment_reads_the_directories_of_escaped_patterns():
    from headrace.config_infer import _plain_directories
    assert _plain_directories({"pattern": ["a,b/views/**", "[[]x]/views/**"]}) == ["a,b/views", "[x]/views"]
    assert _plain_directories({"pattern": "src/views/**, include/**/views/**"}) == ["src/views"]


def test_the_cover_of_a_vendored_directory_with_a_leading_blank_names_it_alone():
    """C04-2: the directory ' a/vendor' is named by its own glob, not by the one of a/vendor"""
    from headrace.config_proposal_cover import cover, matched
    files = [" a/vendor/lib.py", "a/vendor/evil.py", "a/main.py"]
    marked = {" a/vendor/lib.py"}
    found = cover(files, marked, marked, [], ["**/vendor/**"])
    assert found.globs and found.not_named == 0
    for glob in found.globs:
        assert set(matched(glob, files)) <= marked, glob


def test_a_single_file_with_a_leading_blank_is_named_by_itself():
    from headrace.config_proposal_cover import cover, matched
    files = [" x.py", "x.py", "y.py"]
    found = cover(files, {" x.py"}, {" x.py"}, [], [])
    assert found.not_named == 0 and [matched(glob, files) for glob in found.globs] == [[" x.py"]]


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_a_marked_file_no_glob_can_name_is_counted_as_not_named():
    from headrace.config_proposal_cover import cover
    files = ["a\\b/t.py", "c/main.py"]
    found = cover(files, {"a\\b/t.py"}, {"a\\b/t.py"}, [], [])
    assert found.globs == () and found.not_named == 1


def test_the_graph_s_units_are_named_by_their_globs_a_comma_by_a_list():
    from headrace.checkers.dependency import DependencyChecker
    from headrace.layer_graph_units import candidate_units
    files = ["a,b/m.py", "c/n.py", "[d]/o.py", "d/p.py"]
    units = candidate_units(files, ".")
    assert sorted(unit.name for unit in units) == ["[d]", "a,b", "c", "d"]
    for unit in units:
        checker = DependencyChecker([{"name": "u", "pattern": unit.pattern}])
        assert [path for path in files if checker.layer_of(path) == "u"] == list(unit.files), unit


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_a_unit_no_glob_can_name_is_said(tmp_path):
    from headrace.layer_graph_units import candidate_units
    unnamed = []
    units = candidate_units(["a\\b/m.py", "c/n.py", "d/o.py"], ".", unnamed=unnamed)
    assert sorted(unit.name for unit in units) == ["c", "d"]
    assert [entry.directory for entry in unnamed] == ["a\\b"] and "backslash" in unnamed[0][1]


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_init_prints_the_note_of_a_layer_directory_no_glob_can_name(tmp_path, monkeypatch, capsys):
    from headrace import cli_init
    from headrace.cli import main
    monkeypatch.setenv("PATH", str(tmp_path / "no-commands"))
    monkeypatch.setattr(cli_init, "_recorded_command", lambda name, windows: None)
    monkeypatch.setattr(cli_init, "_scripts_directory", lambda user: None)
    root = _write(tmp_path / "p", ["a\\b/views/v.py", "c/views/w.py", "c/services/s.py"])
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement"])
    assert main() == 0
    out = capsys.readouterr().out
    notes = [line for line in out.splitlines() if line.startswith("note: the directory ")]
    assert len(notes) == 1 and "is left out of layer presentation: no glob of the rules file can name it" in notes[0]
    # in init's escape of a name (shown_name: a backslash doubled), not the record's text as it is (the second look)
    assert notes[0].startswith("note: the directory a\\\\b/views is left out"), notes
    assert "\\" not in yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))["layers"][0][
        "pattern"]


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_generate_rules_says_a_unit_of_the_graph_no_glob_can_name(tmp_path):
    from headrace import Headrace
    from test_layer_graph_rework import backslash_project
    root = backslash_project(tmp_path / "p")
    notes = Headrace(str(root)).generate_rules(layers_from="graph")["notes"]
    assert any(note.startswith("the directory src/a\\b below src is no candidate layer of the import graph: ")
               and "backslash" in note for note in notes), notes


def test_a_unit_the_layer_check_would_not_read_as_its_files_is_said(monkeypatch):
    """the twin of the units named: both ways, a glob that would take another directory's files is no unit, and said"""
    from headrace import layer_graph_units
    unnamed = []
    real = layer_graph_units._unit_pattern
    monkeypatch.setattr(layer_graph_units, "_unit_pattern",
                        lambda directory, tail: "**" if directory == "a" else real(directory, tail))
    units = layer_graph_units.candidate_units(["a/m.py", "c/n.py", "d/o.py"], ".", unnamed=unnamed)
    assert sorted(unit.name for unit in units) == ["c", "d"]
    assert unnamed == [("a", layer_graph_units.NOT_READ_AS_ITS_FILES, False)]


# ---------- the independent look of 2026-12-22 (k12g-1 to k12g-3) ----------

def _units_written_and_read(root: Path, files, source_root: str):
    """The graph's units of files below source_root written as layers (each forbidding every other) into the rules file
    of root, and the layers the loader reads back; the units left out with why"""
    from headrace.config import ConfigManager
    from headrace.layer_graph_units import candidate_units
    from headrace.rule_ui import dump_rules_yaml
    unnamed = []
    units = candidate_units(files, source_root, unnamed=unnamed)
    layers = [{"name": unit.name, "pattern": unit.pattern,
               "forbidden_dependencies": [other.name for other in units if other is not unit]} for unit in units]
    _write(root, files)
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(dump_rules_yaml({"layers": layers}), encoding="utf-8")
    return units, unnamed, ConfigManager(root).get_layers_config()


@pytest.mark.parametrize("files, source_root, left", [
    ([" a/m.py", "a/n.py", "c/o.py"], ".", " a"),
    ([" src/main.py", " src/a/m.py", " src/b/n.py"], " src", " src"),
    (["a /m.py", "b/n.py", "c/o.py"], ".", "a "),
])
def test_a_unit_whose_layer_name_the_rules_file_would_trim_is_no_unit_and_said(tmp_path, files, source_root, left):
    """k12g-1: what init writes means what it says: every unit proposed loads back with its name and its directory,
    and every rule names a layer as written; a unit whose name the loader would read without a blank at its start or
    end is not proposed, and is said with why"""
    from headrace.checkers.dependency import DependencyChecker
    units, unnamed, read = _units_written_and_read(tmp_path / "p", files, source_root)
    assert any(directory == left and "without the blank" in why for directory, why, _ in unnamed), unnamed
    assert [layer["name"] for layer in read] == [unit.name for unit in units]
    names = {layer["name"] for layer in read}
    assert all(set(layer["forbidden_dependencies"]) == names - {layer["name"]} for layer in read)
    checker = DependencyChecker(read)
    for unit in units:
        assert all(checker.layer_of(path) == unit.name for path in unit.files), unit


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
@pytest.mark.parametrize("layers_from", ["auto", "names"])
def test_layer_directories_no_glob_can_name_are_said_and_no_false_sentence_stands(tmp_path, layers_from):
    """k12g-2: the notes of the directories left out stay in auto too, and no note says no directory carries a name"""
    from headrace import Headrace
    root = _write(tmp_path / "p", ["a\\b/views/v.py", "a\\b/services/s.py"])
    notes = Headrace(str(root)).generate_rules(layers_from=layers_from)["notes"]
    assert sum(note.startswith("the directory a\\b/") and "is left out of layer" in note for note in notes) == 2, notes
    assert not any("no directory carries a name" in note for note in notes), notes
    assert any(note.startswith("no layers were inferred: each directory found that carries a name the inference knows is "
                               "one no glob of the rules file can name") for note in notes), notes
    # the second look's k12gb-2: the graph's reason where it was tried (auto), the pointer to it in names
    said = next(note for note in notes if note.startswith("no layers were inferred: "))
    if layers_from == "auto":
        assert "and the import graph gives no proposal (fewer than 20 source files)" in said, said
    else:
        assert said.endswith('generate_rules with layers_from "graph" (headrace init --layers-from graph) proposes '
                             "layers from the import graph"), said


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_the_note_of_a_directory_inside_a_written_layer_names_that_layer(tmp_path):
    """k12g-3: the sentence is true: the files of the directory left out belong to the layer whose pattern holds it"""
    from headrace import Headrace
    from headrace.checkers.dependency import DependencyChecker
    root = _write(tmp_path / "p", ["src/web/a.py", "src/web/x\\y/services/s.py", "app/repositories/r.py"])
    rules = Headrace(str(root)).generate_rules(layers_from="names")
    assert DependencyChecker(rules["layers"]).layer_of("src/web/x\\y/services/s.py") == "presentation"
    said = [note for note in rules["notes"] if note.startswith("the directory src/web/x\\y/services ")]
    assert len(said) == 1 and said[0].endswith("so its files belong to the layer presentation, whose pattern holds "
                                               "the directory"), said


def test_a_left_out_note_is_one_record_each_road_writes_in_its_escape():
    """the note in generate_rules' notes is the record; init writes the same sentence with its own escape"""
    from headrace.config_infer import unnamed_layer_notes
    note = unnamed_layer_notes([("presentation", "a\\b/views")])[0]
    assert note == note.sentence() and note.names == {"directory": "a\\b/views"} and note.layer == "presentation"
    assert note.sentence(lambda name: f"<{name}>").startswith("the directory <a\\b/views> is left out")
    import copy
    import pickle
    assert copy.deepcopy(note).sentence() == pickle.loads(pickle.dumps(note)).sentence() == str(note)


# ---------- the second look (k12gb-1 to k12gb-5, k12gb-x1): the one rule of a directory no glob can name ----------

def _files(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _init_text(root: Path, monkeypatch, capsys):
    """(the rules text headrace init writes, the lines it prints)"""
    from headrace import cli_init
    from headrace.cli import main
    monkeypatch.setenv("PATH", str(root.parent / "no-commands"))
    monkeypatch.setattr(cli_init, "_recorded_command", lambda name, windows: None)
    monkeypatch.setattr(cli_init, "_scripts_directory", lambda user: None)
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement"])
    assert main() == 0
    return (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"), capsys.readouterr().out.splitlines()


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_one_rule_for_a_directory_no_glob_can_name(tmp_path):
    """The rule in the account of line G, walked with one project: a C++ layer whose only directory outside include/
    no glob can name (presentation), its mirrored header directory, a second layer (repositories), and a layer
    directory beside a Go sub-project (services). What is written loads and means the directories it names; each
    directory left out reaches the result once with its true reason; no forbidden list is emptied (k12gb-1, k12gb-x1)"""
    from headrace.checkers.dependency import DependencyChecker
    from headrace.config import ConfigManager
    from headrace.config_infer import _LayerInference, unnamed_layer_notes
    from headrace.rule_ui import dump_rules_yaml
    root = _files(tmp_path / "p", {
        "CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\nproject(app CXX)\n",
        "src/a\\b/views/v.cpp": "int v() { return 1; }\n", "include/app/views/v.h": "int v();\n",
        "src/repositories/r.cpp": "int r() { return 1; }\n", "include/app/repositories/r.h": "int r();\n",
        "src/services/s.cpp": "int s() { return 1; }\n",
        "src/services/inventory/go.mod": "module example.com/inv\n\ngo 1.21\n",
        "src/services/inventory/f.go": "package inv\n\nfunc F() int { return 1 }\n"})
    inference = _LayerInference(root, ("cpp", "go"))
    layers = inference.infer_layers(gitignore=None)
    by = {layer["name"]: layer for layer in layers}
    assert sorted(by) == ["presentation", "repositories"]
    assert split_patterns(by["presentation"]["pattern"]) == ["include/**/views/**"]
    assert by["presentation"]["forbidden_dependencies"] == ["repositories"]
    assert by["repositories"]["forbidden_dependencies"] == ["presentation"]
    # each directory left out once, with its reason: the sub-project's and the glob's
    assert [directory for _, directory, _ in inference.layers_left_out] == ["src/services"]
    assert inference.layers_unnamed == (("presentation", "src/a\\b/views"),)
    notes = unnamed_layer_notes(inference.layers_unnamed, layers)
    assert len(notes) == 1 and notes[0].endswith("so its files belong to no layer"), notes
    # what is written loads and means the directories it names
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(dump_rules_yaml({"layers": layers}), encoding="utf-8")
    read = ConfigManager(root, language="cpp").get_layers_config()
    assert [(layer["name"], layer["forbidden_dependencies"]) for layer in read] == [
        (layer["name"], layer["forbidden_dependencies"]) for layer in layers]
    checker = DependencyChecker(read)
    assert {path: checker.layer_of(path) for path in ("include/app/views/v.h", "include/app/repositories/r.h",
                                                      "src/repositories/r.cpp", "src/a\\b/views/v.cpp")} == {
        "include/app/views/v.h": "presentation", "include/app/repositories/r.h": "repositories",
        "src/repositories/r.cpp": "repositories", "src/a\\b/views/v.cpp": "unknown"}


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_a_directory_beside_a_sub_project_and_one_no_glob_names_are_both_said(tmp_path):
    """k12gb-x1: the directory left out beside a sub-project is named with its reason beside the one no glob names"""
    from headrace import Headrace
    root = _files(tmp_path / "p", {"pyproject.toml": "", "src/services/s.py": "VALUE = 1\n",
                                   "src/services/inventory/go.mod": "module example.com/inv\n\ngo 1.21\n",
                                   "src/services/inventory/f.go": "package inv\n\nfunc F() int { return 1 }\n",
                                   "src/services/a\\b/views/v.py": "VALUE = 1\n"})
    notes = Headrace(str(root)).generate_rules(layers_from="names")["notes"]
    said = [note for note in notes if note.startswith("no layers were inferred: ")]
    assert len(said) == 1 and said[0].startswith(
        "no layers were inferred: each layer directory found was left out: src/services because it holds a sub-project "
        "of another language or is one, the others because no glob of the rules file can name them"), notes
    assert sum(note.startswith("the directory src/services/a\\b/views ") for note in notes) == 1, notes


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_init_says_the_directories_and_the_graph_s_reason_when_no_layer_is_left(tmp_path, monkeypatch, capsys):
    """k12gb-2 and k12gb-4: init's comment and step name the directories no glob names and the graph's reason"""
    root = _write(tmp_path / "p", ["a\\b/views/v.py", "a\\b/services/s.py"])
    text, out = _init_text(root, monkeypatch, capsys)
    said = ("each layer directory found was left out: a\\\\b/views, a\\\\b/services; the import graph gives no "
            "proposal: fewer than 20 source files")
    assert f"# No layers were inferred ({said}): the layer check stays off" in text, text
    assert any(line.startswith(f"  - no layers were inferred ({said}): write them by hand") for line in out), out
    assert sum(line.startswith("note: the directory a\\\\b/") for line in out) == 2, out


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_init_prints_the_note_that_names_the_layer_holding_the_directory(tmp_path, monkeypatch, capsys):
    """k12gb-4: init prints the held note in its own escape"""
    root = _write(tmp_path / "p", ["src/web/a.py", "src/web/x\\y/services/s.py", "app/repositories/r.py"])
    _, out = _init_text(root, monkeypatch, capsys)
    # the layers are the name inference's own words, bare (design K12, line Q)
    assert ("note: the directory src/web/x\\\\y/services is left out of layer services: no glob of the rules file can "
            "name it (it holds a backslash, which every reader of a glob of the rules file takes for a separator), so "
            "its files belong to the layer presentation, whose pattern holds the directory") in out, out


def test_the_note_of_a_source_root_s_own_files_says_they_are_the_files_directly_in_it():
    """k12gb-3: the files directly in the source root left out are said as such"""
    from headrace.layer_graph_infer import GraphProposal, unnamed_unit_notes
    from headrace.layer_graph_units import NAME_NOT_READ_BACK, candidate_units
    unnamed = []
    candidate_units([" src/main.py", " src/a/m.py", " src/b/n.py"], " src", unnamed=unnamed)
    assert [(entry.directory, entry.root_files) for entry in unnamed] == [(" src", True)]  # Unit.of_root_files
    notes = unnamed_unit_notes([GraphProposal([], " src", unnamed=tuple(unnamed))])
    assert [str(note) for note in notes] == [
        f"the files directly in  src are no candidate layer of the import graph: {NAME_NOT_READ_BACK}"]


# ---------- the third look (k12gc-1, k12gc-3): the sub-project decision first; one holder of its words ----------

@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
@pytest.mark.parametrize("inside", ["tools/a\\b/views", "tools/ab/views"])
def test_a_layer_directory_inside_a_sub_project_is_left_alone_with_or_without_a_glob(tmp_path, inside):
    """k12gc-1: a directory inside a sub-project of another family is not the project's to name: neither written nor
    said, and its layer is not found by it, so main's answer stands, with or without a backslash in its name"""
    from headrace.config_infer import _LayerInference
    root = _files(tmp_path / "p", {
        "CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\nproject(app CXX)\n",
        "src/repositories/r.cpp": "int r() { return 1; }\n", "include/app/repositories/r.h": "int r();\n",
        "include/app/views/v.h": '#include "app/repositories/r.h"\n',
        "tools/go.mod": "module example.com/t\n\ngo 1.21\n", "tools/main.go": "package main\n\nfunc main() {}\n",
        f"{inside}/v.cpp": "int v() { return 1; }\n"})
    inference = _LayerInference(root, ("cpp", "go"))
    layers = inference.infer_layers(gitignore=None)
    assert layers == [{"name": "repositories", "pattern": "include/**/repositories/**, src/repositories/**",
                       "forbidden_dependencies": []}]
    assert inference.layers_unnamed == ()


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
@pytest.mark.parametrize("inside", ["tools/a\\b/views", "tools/ab/views"])
def test_generate_rules_says_nothing_of_a_directory_inside_a_sub_project(tmp_path, inside):
    """k12gc-1, the Python form: the note is main's "no layers were inferred" with the pointer, and no note names it"""
    from headrace import Headrace
    from headrace.config_infer import NO_LAYERS_INFERRED_NOTE
    root = _files(tmp_path / "p", {"pyproject.toml": "", "app/x.py": "VALUE = 1\n",
                                   "tools/go.mod": "module example.com/t\n\ngo 1.21\n",
                                   "tools/main.go": "package main\n\nfunc main() {}\n", f"{inside}/v.py": "VALUE = 1\n"})
    notes = Headrace(str(root)).generate_rules(layers_from="names")["notes"]
    assert any(note.startswith(NO_LAYERS_INFERRED_NOTE) for note in notes), notes
    assert not any(note.startswith("the directory tools/") for note in notes), notes


def test_the_reason_of_a_directory_left_out_beside_a_sub_project_is_held_once_and_reads_for_several():
    """k12gc-3: the words are LEFT_OUT_NO_LAYERS_NOTE's; one directory, or several each with the reason"""
    from headrace.config_infer import no_layers_note
    reason = "because it holds a sub-project of another language or is one, the others because no glob"
    one = no_layers_note([("services", "src/a", [])], [("presentation", "x\\y")], None, "auto")
    several = no_layers_note([("services", "src/a", []), ("models", "src/b", [])], [("presentation", "x\\y")], None,
                             "auto")
    assert f"left out: src/a {reason}" in one, one
    assert f"left out: src/a, src/b, each {reason}" in several, several


# ---------- the second reader of b6083901f (k12gd-1 to k12gd-3): the four positions to a sub-project ----------

GO_MOD, GO_MAIN = "module example.com/m\n\ngo 1.21\n", "package main\n\nfunc main() {}\n"


def _said(root: Path, monkeypatch, capsys):
    """(generate_rules' layers and notes in names, init's rules text and printed lines) for the project at root"""
    from headrace import Headrace
    rules = Headrace(str(root)).generate_rules(layers_from="names")
    text, out = _init_text(root, monkeypatch, capsys)
    return rules["layers"], [str(note) for note in rules["notes"]], text, out


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
@pytest.mark.parametrize("name", ["a\\b", "ab"])
def test_a_layer_directory_inside_a_sub_project_is_said_nowhere(tmp_path, monkeypatch, capsys, name):
    """row 1 of the lead's table: inside a sub-project, main's silence, with or without the backslash"""
    from headrace.config_infer import NO_LAYERS_INFERRED_NOTE
    root = _files(tmp_path / "p", {"pyproject.toml": "", "app/x.py": "VALUE = 1\n", "tools/go.mod": GO_MOD,
                                   "tools/main.go": GO_MAIN, f"tools/{name}/views/v.py": "VALUE = 1\n"})
    layers, notes, text, out = _said(root, monkeypatch, capsys)
    assert layers == [] and any(note.startswith(NO_LAYERS_INFERRED_NOTE) for note in notes), notes
    assert not any(f"tools/{name}" in note for note in notes) and f"tools/{name}".replace("\\", "\\\\") not in text
    assert not any("tools/a" in line for line in out), out


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
@pytest.mark.parametrize("name", ["x\\y", "xy"])
def test_a_layer_directory_that_is_a_sub_project_s_root_is_said_with_main_s_reason(tmp_path, monkeypatch, capsys,
                                                                                    name):
    """row 2 (k12gd-1): it is a sub-project's root: main's left-out line and note, never the no-glob reason"""
    from headrace.layer_subprojects import LEFT_OUT_NO_LAYERS_NOTE
    directory = f"{name}/services"
    shown = directory.replace("\\", "\\\\")
    root = _files(tmp_path / "p", {"pyproject.toml": "", "app/x.py": "VALUE = 1\n", f"{directory}/go.mod": GO_MOD,
                                   f"{directory}/main.go": GO_MAIN, f"{directory}/s.py": "VALUE = 1\n"})
    layers, notes, text, out = _said(root, monkeypatch, capsys)
    assert layers == [] and LEFT_OUT_NO_LAYERS_NOTE.format(directories=directory) in notes, notes
    assert f"# services: {shown} left out because it is go {shown}; add its python layer by hand" in text, text
    assert not any("no glob" in note for note in notes) and not any("no glob" in line for line in out)


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
@pytest.mark.parametrize("name", ["a\\b", "ab"])
def test_a_layer_directory_that_holds_a_sub_project_is_said_with_main_s_reason(tmp_path, monkeypatch, capsys, name):
    """row 3 (k12gd-2): it holds a sub-project: main's left-out line and note, never the no-glob reason"""
    from headrace.layer_subprojects import LEFT_OUT_NO_LAYERS_NOTE
    directory = f"{name}/views"
    shown = directory.replace("\\", "\\\\")
    root = _files(tmp_path / "p", {"pyproject.toml": "", "app/x.py": "VALUE = 1\n", f"{directory}/v.py": "VALUE = 1\n",
                                   f"{directory}/inv/go.mod": GO_MOD, f"{directory}/inv/main.go": GO_MAIN})
    layers, notes, text, out = _said(root, monkeypatch, capsys)
    assert layers == [] and LEFT_OUT_NO_LAYERS_NOTE.format(directories=directory) in notes, notes
    assert f"# presentation: {shown} left out because it holds go {shown}/inv; add its python layer by hand" in text
    assert not any("no glob" in note for note in notes) and not any("no glob" in line for line in out)


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
@pytest.mark.parametrize("name", ["a\\b", "ab"])
def test_a_cpp_layer_whose_directory_holds_a_sub_project_is_not_found_by_it(tmp_path, monkeypatch, capsys, name):
    """row 3 in C++ (k12gd-2): the holder does not make its layer found, so no header pattern nor rule main lacks"""
    from headrace.config_infer import _LayerInference
    root = _files(tmp_path / "p", {
        "CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\nproject(app CXX)\n",
        "src/repositories/r.cpp": "int r() { return 1; }\n", "include/app/repositories/r.h": "int r();\n",
        "include/app/views/v.h": '#include "app/repositories/r.h"\n', f"{name}/views/v.cpp": "int v() { return 1; }\n",
        f"{name}/views/inv/go.mod": GO_MOD, f"{name}/views/inv/main.go": GO_MAIN})
    inference = _LayerInference(root, ("cpp", "go"))
    assert inference.infer_layers(gitignore=None) == [
        {"name": "repositories", "pattern": "include/**/repositories/**, src/repositories/**",
         "forbidden_dependencies": []}]
    assert inference.layers_unnamed == ()
    assert [directory for _, directory, _ in inference.layers_left_out] == [f"{name}/views"]
    # and init says it with main's line (k12ge-2)
    shown = f"{name}/views".replace("\\", "\\\\")
    text, _ = _init_text(root, monkeypatch, capsys)
    assert f"# presentation: {shown} left out because it holds go {shown}/inv; add its cpp layer by hand" in text, text


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
@pytest.mark.parametrize("name", ["a\\b", "ab"])
def test_a_directory_inside_a_sub_project_root_does_not_decide_whether_the_root_is_said(tmp_path, monkeypatch, capsys,
                                                                                       name):
    """k12gd-3: a directory inside a sub-project root that is a layer directory leaves main's answer for the root"""
    root = _files(tmp_path / "p", {"pyproject.toml": "", "app/x.py": "VALUE = 1\n", "svc/services/go.mod": GO_MOD,
                                   "svc/services/main.go": GO_MAIN, "svc/services/s.py": "VALUE = 1\n",
                                   f"svc/services/{name}/views/v.py": "VALUE = 1\n"})
    layers, notes, text, out = _said(root, monkeypatch, capsys)
    assert "# services: svc/services left out because it is go" not in text, text
    assert not any("svc/services" in note for note in notes), notes


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_a_layer_directory_in_play_is_said_with_the_no_glob_reason(tmp_path, monkeypatch, capsys):
    """row 4: beside no sub-project, the rule of line G: said once, with the no-glob reason"""
    root = _files(tmp_path / "p", {"pyproject.toml": "", "app/x.py": "VALUE = 1\n", "a\\b/views/v.py": "VALUE = 1\n"})
    layers, notes, text, out = _said(root, monkeypatch, capsys)
    assert layers == [] and sum(note.startswith("the directory a\\b/views is left out") for note in notes) == 1
    assert sum(line.startswith("note: the directory a\\\\b/views is left out") for line in out) == 1, out
    assert "each layer directory found was left out: a\\\\b/views" in text, text
