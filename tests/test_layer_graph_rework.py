"""Rework A7R of 2026-11-13 (review of batch 3, lens 2): the proposed layers start with no layer violation in the
shapes the review found that they did not: a directory named like the checker's "no layer" (A7R-1), init --force over
a rules file with a scope (A7R-2), a backslash in a directory name (A7R-3); the edge pass reads test files and a `?`
is escaped (A7R-4); the decline when no candidate layer imports another (A7R-5)."""
import json
import sys
from pathlib import Path

import pytest
import yaml

from headrace import Headrace
from headrace.cli import main
from headrace.layer_graph_infer import candidate_units, propose_layers


def write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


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
    return code, captured.out


def layer_violations(root: Path) -> list:
    """the layer findings of a check of every scanned file with the rules file of root"""
    guard = Headrace(str(root))
    with guard.scan_snapshot() as project_map:
        return [f"{entry['path']}: {v.message}" for entry in project_map["files"]
                for v in guard.check_file(entry["path"]).violations
                if v.type == "dependency" and "layer is forbidden" in v.message]


# ---------- A7R-1: a reserved layer name ----------

def unknown_project(root: Path) -> Path:
    """the review's reproduction L2-1: pkg/unknown and pkg/other import pkg/core one way; core imports json and requests"""
    files = {"pyproject.toml": "[project]\nname='fx'\n", "pkg/__init__.py": ""}
    for unit in ("core", "unknown", "other"):
        files[f"pkg/{unit}/__init__.py"] = ""
        files.update({f"pkg/{unit}/m{i}.py": f"V={i}\n" for i in range(8)})
    files["pkg/unknown/m0.py"] += "from pkg.core import m0\n"
    files["pkg/other/m0.py"] += "from pkg.core import m0\n"
    files["pkg/core/ext.py"] = "import json\nimport requests\n"
    return write(root, files)


def test_a_directory_named_unknown_is_proposed_as_unknown_layer_and_starts_clean(tmp_path, monkeypatch, capsys):
    root = unknown_project(tmp_path / "p")
    code, _ = run(["init", "--no-enforcement", str(root)], monkeypatch, capsys)
    rules = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    names = {layer["name"]: layer["forbidden_dependencies"] for layer in rules["layers"]}
    assert code == 0 and "unknown" not in names
    assert names["core"] == ["other", "unknown_layer"]
    assert layer_violations(root) == []


def test_a_reserved_name_takes_the_suffix_before_the_clash_rule():
    units = candidate_units(["unknown/a.py", "unknown_layer/b.py", "x/c.py"], ".")
    assert [(u.name, u.pattern) for u in units] == [("unknown_layer", "unknown/**"), ("unknown_layer_2", "unknown_layer/**"),
                                                    ("x", "x/**")]


def test_every_reserved_name_of_the_checker_is_listed():
    from headrace.checkers.dependency import DependencyChecker, RESERVED_LAYER_NAMES
    checker = DependencyChecker([{"name": "a", "pattern": "a/**"}])
    assert checker.layer_of("elsewhere/x.py") in RESERVED_LAYER_NAMES
    assert RESERVED_LAYER_NAMES == ("unknown",)


def test_rules_check_reports_a_user_written_reserved_layer_name(tmp_path, monkeypatch, capsys):
    root = write(tmp_path / "p", {"pyproject.toml": "", "a/x.py": "x = 1\n", "b/y.py": "y = 1\n",
                                  ".headrace/rules.yaml": "layers:\n  - name: unknown\n    pattern: a/**\n"
                                                        "  - name: b\n    pattern: b/**\n"
                                                        "    forbidden_dependencies: [unknown]\n"})
    code, out = run(["rules", "check", str(root)], monkeypatch, capsys)
    assert code == 1
    assert "error: layer name 'unknown' is reserved: it stands for a file in no layer" in out.splitlines()
    code, out = run(["rules", "check", str(root), "--format", "json"], monkeypatch, capsys)
    assert {"level": "error", "message": "layer name 'unknown' is reserved: it stands for a file in no layer"} in [
        {k: f[k] for k in ("level", "message")} for f in json.loads(out)]


def test_rules_check_has_nothing_to_say_about_an_ordinary_name(tmp_path, monkeypatch, capsys):
    root = write(tmp_path / "p", {"pyproject.toml": "", "a/x.py": "x = 1\n",
                                  ".headrace/rules.yaml": "layers:\n  - name: Unknown\n    pattern: a/**\n"})
    code, out = run(["rules", "check", str(root)], monkeypatch, capsys)
    assert code == 0 and "reserved" not in out


# ---------- A7R-2: init --force reads the project as without a rules file ----------

SCOPED_RULES = 'scope:\n  - "pkg/a/**"\n  - "pkg/b/m*"\n  - "pkg/c/**"\nnaming:\n  functions: PascalCase\n'


def scoped_project(root: Path, rules: bool) -> Path:
    """the review's reproduction L2-2: a and c import b; pkg/b/late.py (outside the old scope) imports a"""
    files = {"pyproject.toml": "[project]\nname='fx'\n", "pkg/__init__.py": "", "pkg/b/late.py": "from pkg.a import m0\n"}
    for unit in "abc":
        files[f"pkg/{unit}/__init__.py"] = ""
        files.update({f"pkg/{unit}/m{i}.py": f"V={i}\n" for i in range(8)})
    files["pkg/a/m0.py"] += "from pkg.b import m0\n"
    files["pkg/c/m0.py"] += "from pkg.b import m0\n"
    if rules:
        files[".headrace/rules.yaml"] = SCOPED_RULES
    return write(root, files)


def test_init_force_over_a_scoped_rules_file_writes_what_a_fresh_init_writes(tmp_path, monkeypatch, capsys):
    forced, fresh = scoped_project(tmp_path / "forced", True), scoped_project(tmp_path / "fresh", False)
    code, forced_out = run(["init", "--no-enforcement", "--force", str(forced)], monkeypatch, capsys)
    assert code == 0
    code, fresh_out = run(["init", "--no-enforcement", str(fresh)], monkeypatch, capsys)
    assert code == 0
    text = (forced / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert text == (fresh / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert forced_out.replace(str(forced), "<P>").replace("overwrote", "created") == fresh_out.replace(str(fresh), "<P>")
    assert "functions: PascalCase" not in text and "scope" not in yaml.safe_load(text)
    assert layer_violations(forced) == []


def test_init_without_force_leaves_the_file_and_is_not_changed_by_the_rule(tmp_path, monkeypatch, capsys):
    root = scoped_project(tmp_path / "p", True)
    code, out = run(["init", "--no-enforcement", str(root)], monkeypatch, capsys)
    assert code == 0 and ".headrace/rules.yaml exists, left unchanged" in out
    assert (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8") == SCOPED_RULES


# ---------- A7R-3: a backslash in a directory name ----------

def backslash_project(root: Path, odd: str = "src/a\\b") -> Path:
    """the review's reproduction L2-3: src/a/b imports base, top imports src/a/b, a directory a\\b imports nothing"""
    files = {"package.json": '{"name":"fx","type":"module"}'}
    files.update({f"src/base/b{i}.js": f"export const b{i} = {i};\n" for i in range(16)})
    for j in range(2):
        files[f"src/a/b/m{j}.js"] = f"import {{ b0 }} from '../../base/b0.js';\nexport const m{j} = b0;\n"
        files[f"{odd}/q{j}.js"] = f"export const q{j} = {j};\n"
    files["src/top/t0.js"] = "import { m0 } from '../a/b/m0.js';\nexport const t = m0;\n"
    files["src/top/t1.js"] = "export const t1 = 1;\n"
    return write(root, files)


def test_a_unit_whose_name_holds_a_backslash_is_left_out(tmp_path):
    root = backslash_project(tmp_path / "p")
    proposal = propose_layers(Headrace(str(root)))
    assert all("\\" not in layer["name"] and "\\" not in layer["pattern"] for layer in proposal.layers)
    assert {layer["name"] for layer in proposal.layers} == {"a", "base", "top"}
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump({"layers": proposal.layers}), encoding="utf-8")
    assert layer_violations(root) == []
    # a later breach of a's rule is reported
    with open(root / "src/a/b/m1.js", "a", encoding="utf-8") as f:
        f.write("import { t } from '../../top/t0.js';\n")
    assert len(layer_violations(root)) == 1


def test_a_source_root_with_a_backslash_declines(tmp_path):
    files = {"pyproject.toml": ""}
    files.update({f"r\\s/{unit}/m{i}.py": "x = 1\n" for unit in ("a", "b") for i in range(12)})
    files["r\\s/main.py"] = "x = 1\n"  # the root's own files: one unit at most, so no proposal
    proposal = propose_layers(Headrace(str(write(tmp_path / "p", files))))
    assert proposal.layers == [] and proposal.declined == "fewer than two candidate layers below r\\s"


# ---------- A7R-4: the edge pass reads test files; a ? is escaped ----------

def test_a_test_file_inside_a_unit_makes_an_edge(tmp_path):
    """the review's fx/tin: pkg/a imports pkg.b, and a test file in pkg/b imports pkg.a: no rule between a and b"""
    files = {"pyproject.toml": "", "pkg/__init__.py": ""}
    for unit in ("a", "b", "c"):
        files[f"pkg/{unit}/__init__.py"] = ""
        files.update({f"pkg/{unit}/m{i}.py": f"V={i}\n" for i in range(7)})
    files["pkg/a/m0.py"] += "from pkg.b import m0\n"
    files["pkg/c/m0.py"] += "from pkg.a import m0\n"
    files["pkg/b/test_b.py"] = "from pkg.a import m0\n"
    root = write(tmp_path / "p", files)
    proposal = propose_layers(Headrace(str(root)))
    rules = {layer["name"]: layer["forbidden_dependencies"] for layer in proposal.layers}
    assert rules["b"] == [] and rules["a"] == ["c"] and ("a", "b") in proposal.both_ways


def test_a_question_mark_is_escaped():
    units = candidate_units(["a?/x.py", "ab/y.py", "c/z.py"], ".")
    assert [(u.name, u.pattern, u.files) for u in units] == [
        ("a?", "a[?]/**", ("a?/x.py",)), ("ab", "ab/**", ("ab/y.py",)), ("c", "c/**", ("c/z.py",))]


# ---------- A7R-5: nothing imports anything ----------

def test_no_import_between_candidate_layers_says_so(tmp_path):
    files = {"pyproject.toml": "", "pkg/__init__.py": ""}
    files.update({f"pkg/{unit}/m{i}.py": "import json\n" for unit in "abc" for i in range(8)})
    guard = Headrace(str(write(tmp_path / "p", files)))
    proposal = propose_layers(guard)
    assert proposal.layers == [] and proposal.declined == "no candidate layer below pkg imports another"
    rules = guard.generate_rules(layers_from="graph")
    assert rules["layer_inference"]["declined"] == "no candidate layer below pkg imports another"
    assert "(no candidate layer below pkg imports another)" in rules["notes"][0]


# ---------- Layers that depend on each other in a circle (row F14, review of batch 3 lens 2 L2-9; ruling T4 (b) of
# 2026-11-15) ----------

def ring_project(root: Path, units) -> Path:
    """pkg/<unit> for each of units, eight files each; each unit imports the next one, the last the first"""
    files = {"pyproject.toml": "[project]\nname='fx'\n", "pkg/__init__.py": ""}
    for index, unit in enumerate(units):
        files[f"pkg/{unit}/__init__.py"] = ""
        files.update({f"pkg/{unit}/m{i}.py": f"V={i}\n" for i in range(8)})
        files[f"pkg/{unit}/m1.py"] += f"from pkg.{units[(index + 1) % len(units)]} import m0\n"
    return write(root, files)


CIRCLE_LINE = ("# a, b and c depend on each other in a circle today; each rule among them keeps the direction the code "
               "has: c imports a (a forbids c), a imports b (b forbids a), b imports c (c forbids b)\n")


def test_a_circle_of_three_is_named_above_its_rules(tmp_path, monkeypatch, capsys):
    root = ring_project(tmp_path / "cyc3", ["a", "b", "c"])
    rules = Headrace(str(root)).generate_rules()
    assert rules["layer_inference"]["circles"] == [["a", "b", "c"]]
    code, _ = run(["init", "--no-enforcement", str(root)], monkeypatch, capsys)
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert code == 0 and CIRCLE_LINE + "layers:\n" in text
    assert [(layer["name"], layer["forbidden_dependencies"]) for layer in yaml.safe_load(text)["layers"]][:3] == [
        ("a", ["c"]), ("b", ["a"]), ("c", ["b"])]
    assert layer_violations(root) == []


def test_a_long_circle_names_ten_of_its_rules(tmp_path, monkeypatch, capsys):
    units = [f"u{i:02d}" for i in range(12)]
    root = ring_project(tmp_path / "ring", units)
    run(["init", "--no-enforcement", str(root)], monkeypatch, capsys)
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    line = next(line for line in text.splitlines() if "in a circle today" in line)
    assert line.startswith("# u00, u01, u02, u03, u04, u05, u06, u07, u08, u09, u10 and u11 depend on each other ")
    assert line.count(" imports ") == 10 and line.endswith(", and 2 more")


def test_no_circle_no_line(tmp_path, monkeypatch, capsys):
    root = unknown_project(tmp_path / "plain")
    assert "circles" not in Headrace(str(root)).generate_rules()["layer_inference"]
    run(["init", "--no-enforcement", str(root)], monkeypatch, capsys)
    assert "in a circle today" not in (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")


def test_a_circle_through_a_both_ways_pair_is_named(tmp_path, monkeypatch, capsys):
    """a and b import each other (no rule), b imports c and c imports a one way: the three still depend on each
    other in a circle, and the two rules among them are named. Mutant: the both-ways pairs left out of the circles"""
    root = ring_project(tmp_path / "pair", ["a", "b", "c"])
    (root / "pkg" / "b" / "m2.py").write_text("from pkg.a import m0\n", encoding="utf-8")
    assert Headrace(str(root)).generate_rules()["layer_inference"]["circles"] == [["a", "b", "c"]]
    run(["init", "--no-enforcement", str(root)], monkeypatch, capsys)
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert ("# a, b and c depend on each other in a circle today; each rule among them keeps the direction the code "
            "has: c imports a (a forbids c), b imports c (c forbids b)\n") in text


# ---------- A vendored directory is no source root (row F14, review of batch 3 lens 2 L2-7; ruling T4 (c) of
# 2026-11-15) ----------

def test_a_vendored_directory_is_left_out_of_the_count_of_the_source_root():
    from headrace.layer_graph_infer import source_root
    own = ["app/a0.py", "app/a1.py", "app/a2.py", "lib/l0.py", "lib/l1.py", "lib/l2.py"]
    vendored = [f"third_party/{unit}/m{i}.py" for unit in ("x", "y") for i in range(15)]
    assert source_root(own + vendored) == "."
    assert source_root(own + [path.replace("third_party", "vendor") for path in vendored]) == "."
    # a directory of that name further down is no vendored directory for the scan either
    assert source_root([f"src/{path}" for path in own + vendored]) == "src/third_party"
    # when every file is vendored, the count is as before
    assert source_root(vendored) == "third_party"


def test_the_project_s_own_directories_get_their_layers_beside_a_vendored_one(tmp_path, monkeypatch, capsys):
    """the review's fixture fx/vend: app imports lib one way, third_party holds 30 of the 38 files"""
    files = {"pyproject.toml": "[project]\nname='fx'\n"}
    files.update({f"app/a{i}.py": "from lib import l0\n" for i in range(3)})
    files.update({f"lib/l{i}.py": f"V={i}\n" for i in range(3)})
    files.update({f"third_party/x/m{i}.py": "from third_party.y import m0\n" for i in range(15)})
    files.update({f"third_party/y/m{i}.py": f"V={i}\n" for i in range(15)})
    root = write(tmp_path / "vend", files)
    rules = Headrace(str(root)).generate_rules(layers_from="graph")
    assert rules["layer_inference"]["root"] == "."
    layers = {layer["name"]: layer["forbidden_dependencies"] for layer in rules["layers"]}
    assert layers["lib"] == ["app"]
