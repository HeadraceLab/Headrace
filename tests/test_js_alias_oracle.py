"""The alias oracle (design of the JS/TS import aliases, section 2 "The oracle" and section 6): a project that imports
through its aliases gives the file edges, the cycles, the layer edges, the findings and the graph.json links of its
twin, the same project with each import that steps 1 to 3 give a file written as the relative path of that file. The
workspace oracle's generator writes both from one description (tests/_js_alias_cases.py), so nothing here resolves
an import. A project whose configuration files declare no alias gives main's outputs, recorded with main's source in
tests/_js_alias_main_outputs.json by the stream's kit (record_main_outputs.py, ~/Projects/claude-work/
Headrace-js-aliases-20261125/scripts; recorded on main edf61710).
"""
import json
from pathlib import Path

import pytest

from _js_alias_cases import DESCRIPTIONS, undeclared
from _js_workspace_projects import graph_outputs, outputs, write_pair, write_project

MAIN_OUTPUTS = json.loads(Path(__file__).with_name("_js_alias_main_outputs.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("description", DESCRIPTIONS, ids=[item.name for item in DESCRIPTIONS])
def test_a_project_gives_the_outputs_of_its_twin(description, tmp_path):
    project, twin = write_pair(description, tmp_path)
    expected = outputs(twin, description, twin=True)
    # The description is what the twin shows: every edge it states and no other
    assert expected["file_edges"] == description.edges
    found = outputs(project, description)
    for key, value in expected.items():
        assert found[key] == value, key


def test_the_twins_hold_findings_and_cycles_of_both_kinds(tmp_path):
    held = {"findings": 0, "file_cycles": 0, "layer_cycles": 0, "layer_edges": 0}
    for description in DESCRIPTIONS:
        _, twin = write_pair(description, tmp_path / description.name)
        expected = outputs(twin, description, twin=True)
        for key in held:
            held[key] += len([item for item in expected[key] if key != "findings" or item[1] == "dependency"])
    assert all(held.values()), held


@pytest.mark.parametrize("description", DESCRIPTIONS, ids=[item.name for item in DESCRIPTIONS])
def test_main_resolved_none_of_the_aliases(description):
    """What the change is measured against: on main no import an alias names reached its file (only the workspace
    names of the order trial did)"""
    recorded = MAIN_OUTPUTS[description.name]
    workspace = {("app/main.ts", "packages/shared/only-ws.ts"), ("app/main.ts", "packages/ghost/g.ts"),
                 ("app/main.ts", "packages/shared/index.ts"), ("app/main.ts", "packages/shared/x.ts")}
    relative = {(item.importer, item.target) for item in description.imports
                if item.target is not None and item.spec.startswith(".")}
    assert {tuple(edge) for edge in recorded["file_edges"]} - relative <= workspace


@pytest.mark.parametrize("description", DESCRIPTIONS, ids=[item.name for item in DESCRIPTIONS])
def test_a_project_without_aliases_gives_main_s_outputs(description, tmp_path):
    """Section 6: a project whose configuration files declare no alias sees nothing (the same configuration files
    without paths, baseUrl, references and imports)"""
    plain = undeclared(description)
    root = write_project(plain, tmp_path)
    assert graph_outputs(outputs(root, plain)) == MAIN_OUTPUTS[plain.name]
