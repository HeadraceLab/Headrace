"""Layers proposed from the import graph (design A7 of 2026-11-13, rulings 3-11): the files, the source root, the
candidate units and their names, the edges as the layer check sees them, the one-way rule, the order of the entries,
the declines, and the invariant that the proposal starts with no layer violation on the tree it was read from."""
import shutil
from pathlib import Path

import pytest
import yaml

from headrace import Headrace
from headrace.layer_graph_infer import (GraphProposal, candidate_units, propose_layers, source_root)


def write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def modules(directory: str, count: int = 5, text: str = "x = 1\n") -> dict:
    return {f"{directory}/m{i}.py": text for i in range(count)}


def graph_project(root: Path) -> Path:
    """src/pkg: low <- mid <- top <- the package's own files, and cyc1 <-> cyc2 (27 source files)"""
    files = {"pyproject.toml": "", "src/pkg/__init__.py": "", "src/pkg/app.py": "import pkg.top.m0\n"}
    files.update(modules("src/pkg/low"))
    files.update(modules("src/pkg/mid", text="import pkg.low.m0\n"))
    files.update(modules("src/pkg/top", text="import pkg.mid.m0\nimport pkg.low.m1\n"))
    files.update(modules("src/pkg/cyc1", text="import pkg.cyc2.m0\n"))
    files.update(modules("src/pkg/cyc2", text="import pkg.cyc1.m0\n"))
    return write(root, files)


def entries(proposal: GraphProposal) -> list:
    return [(layer["name"], layer["pattern"], layer["forbidden_dependencies"]) for layer in proposal.layers]


# ---------- Rulings 8 and 9: the one-way rule and the order of the entries ----------

def test_each_one_way_dependency_is_pinned_and_both_ways_pairs_are_listed(tmp_path):
    proposal = propose_layers(Headrace(str(graph_project(tmp_path / "p"))))
    assert proposal.declined is None and proposal.root == "src/pkg"
    assert entries(proposal) == [
        ("cyc1", "src/pkg/cyc1/**", []),
        ("cyc2", "src/pkg/cyc2/**", []),
        ("top", "src/pkg/top/**", ["pkg_files"]),
        ("mid", "src/pkg/mid/**", ["top"]),
        ("low", "src/pkg/low/**", ["mid", "top"]),
        ("pkg_files", "src/pkg/*", []),
    ]
    assert proposal.both_ways == (("cyc1", "cyc2"),)


def test_the_summary_caps_the_pairs_and_counts_them():
    pairs = tuple((f"a{i:02}", f"b{i:02}") for i in range(12))
    summary = GraphProposal([{"name": "x"}], "src", pairs).summary()
    assert summary == {"from": "graph", "root": "src", "both_ways": [list(p) for p in pairs[:10]],
                       "both_ways_count": 12}
    assert GraphProposal([], "src", declined="why").summary() == {"from": "graph", "root": "src", "declined": "why"}
    assert GraphProposal([], declined="why").summary() == {"from": "graph", "declined": "why"}


# ---------- Ruling 3: the files ----------

def test_test_files_do_not_count_toward_the_files(tmp_path):
    files = {"pyproject.toml": ""}
    files.update(modules("a", 9, "import b.m0\n"))
    files.update(modules("b", 10))
    files.update({f"tests/test_m{i}.py": "import a.m0\n" for i in range(10)})
    proposal = propose_layers(Headrace(str(write(tmp_path / "p", files))))
    assert proposal.layers == [] and proposal.declined == "fewer than 20 source files"
    write(tmp_path / "p", {"a/m9.py": "import b.m0\n"})
    assert propose_layers(Headrace(str(tmp_path / "p"))).declined is None


def test_a_sub_project_of_another_family_is_left_out(tmp_path):
    root = graph_project(tmp_path / "p")
    write(root, {"src/pkg/gotool/go.mod": "module example.com/gotool\n\ngo 1.21\n",
                 "src/pkg/gotool/main.go": "package main\n\nfunc main() {}\n",
                 "src/pkg/gotool/helper.py": "import pkg.low.m0\n",
                 "src/pkg/holder/inner/go.mod": "module example.com/inner\n\ngo 1.21\n",
                 "src/pkg/holder/inner/main.go": "package main\n\nfunc main() {}\n",
                 "src/pkg/holder/side.py": "import pkg.low.m0\n"})
    names = [layer["name"] for layer in propose_layers(Headrace(str(root))).layers]
    assert "gotool" not in names and "holder" not in names and "low" in names


# ---------- Ruling 4: the source root ----------

def test_the_source_root_descends_while_one_child_holds_most_files():
    assert source_root(["src/pkg/a/x.py", "src/pkg/b/x.py"]) == "src/pkg"
    eight = [f"a/m{i}.py" for i in range(8)]
    assert source_root(eight + ["b/x.py", "c/x.py"]) == "a"
    assert source_root(eight[:7] + ["b/x.py", "c/x.py"]) == "."
    assert source_root(["x.py", "y.py"]) == "."


# ---------- Rulings 5 and 6: the units and their names ----------

def test_units_follow_single_child_chains_and_take_their_first_name():
    files = ["crates/cli/src/a.rs", "crates/cli/src/b.rs", "crates/core/lib.rs", "crates/core/x/y.rs",
             "crates/main.rs"]
    units = candidate_units(files, "crates")
    assert [(u.name, u.pattern, len(u.files)) for u in units] == [
        ("cli", "crates/cli/src/**", 2), ("core", "crates/core/**", 2), ("crates_files", "crates/*", 1)]


def test_the_root_files_unit_of_the_project_root_and_name_clashes():
    units = candidate_units(["a/x.py", "root_files/y.py", "top.py"], ".")
    assert [(u.name, u.pattern) for u in units] == [("a", "a/**"), ("root_files", "root_files/**"),
                                                    ("root_files_2", "*")]


def test_glob_characters_in_a_directory_name_are_escaped_and_a_comma_makes_a_list():
    """design K12, line G (the lead's ruling 9): a pattern holding a comma is written as a list, read as one glob"""
    units = candidate_units(["[id]/x.py", "a,b/y.py", "c/z.py"], ".")
    assert [(u.name, u.pattern) for u in units] == [("[id]", "[[]id]/**"), ("a,b", ["a,b/**"]), ("c", "c/**")]


# ---------- Ruling 7: the edges are those the layer check sees ----------

def test_an_import_under_type_checking_is_an_edge(tmp_path):
    files = {"pyproject.toml": ""}
    files.update(modules("app/a", 10))
    files.update(modules("app/b", 10))
    files["app/a/m0.py"] = "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from app.b import m1\n"
    files["app/__init__.py"] = ""
    files["app/a/__init__.py"] = ""
    files["app/b/__init__.py"] = ""
    proposal = propose_layers(Headrace(str(write(tmp_path / "p", files))))
    assert proposal.declined is None
    assert {layer["name"]: layer["forbidden_dependencies"] for layer in proposal.layers}["b"] == ["a"]


# ---------- Ruling 10: the declines ----------

def test_a_root_with_one_unit_declines(tmp_path):
    files = {"pyproject.toml": ""}
    files.update(modules("lib", 25))
    proposal = propose_layers(Headrace(str(write(tmp_path / "p", files))))
    assert proposal.layers == [] and proposal.root == "lib"
    assert proposal.declined == "fewer than two candidate layers below lib"


def test_only_both_ways_pairs_decline(tmp_path):
    files = {"pyproject.toml": ""}
    files.update(modules("a", 10, "import b.m0\n"))
    files.update(modules("b", 10, "import a.m0\n"))
    proposal = propose_layers(Headrace(str(write(tmp_path / "p", files))))
    assert proposal.layers == [] and proposal.root == "."
    assert proposal.declined == "every pair of candidate layers below . that import each other does so both ways"
    assert proposal.both_ways == (("a", "b"),)


# ---------- Ruling 11: the proposal starts with no layer violation ----------

def layer_violations(root: Path, layers: list) -> int:
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump({"layers": layers}, sort_keys=False),
                                                 encoding="utf-8")
    guard = Headrace(str(root))
    with guard.scan_snapshot() as project_map:
        return sum(1 for entry in project_map["files"] for v in guard.check_file(entry["path"]).violations
                   if v.type == "dependency" and "layer is forbidden" in v.message)


def typescript_project(root: Path) -> Path:
    files = {"package.json": "{}", "tsconfig.json": "{}"}
    files.update({f"src/ui/v{i}.ts": "import { s } from '../core/c0';\nexport const v = s;\n" for i in range(8)})
    files.update({f"src/core/c{i}.ts": "export const s = 1;\n" for i in range(8)})
    files["src/core/c1.ts"] = "import type { T } from '../types/t0';\nexport const s = 1;\n"
    files.update({f"src/types/t{i}.ts": "export type T = number;\n" for i in range(6)})
    return write(root, files)


@pytest.mark.parametrize("make", [graph_project, typescript_project], ids=["python", "typescript"])
def test_the_proposal_starts_clean_on_the_fixture(tmp_path, make):
    root = make(tmp_path / "p")
    proposal = propose_layers(Headrace(str(root)))
    assert proposal.declined is None and any(layer["forbidden_dependencies"] for layer in proposal.layers)
    assert layer_violations(root, proposal.layers) == 0


def test_the_proposal_starts_clean_on_headrace_itself(tmp_path):
    source = Path(__file__).resolve().parent.parent
    root = tmp_path / "headrace"
    shutil.copytree(source / "src", root / "src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(source / "pyproject.toml", root / "pyproject.toml")
    proposal = propose_layers(Headrace(str(root)))
    assert proposal.root == "src/headrace" and proposal.declined is None
    assert {layer["name"] for layer in proposal.layers} >= {"checkers", "tools", "scan_entries", "headrace_files"}
    assert layer_violations(root, proposal.layers) == 0
