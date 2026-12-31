"""The workspace oracle (design of the JS/TS workspaces, section 2 and section 6): a project that imports its
workspace packages by name gives the file edges, the cycles, the layer edges, the findings and the graph.json links
of its twin, the same project with each such import written as the relative path of the file the rule names. The
generator writes both from one description (tests/_js_workspace_projects.py), so nothing here resolves an import.
"""
import pytest

from _js_workspace_cases import DESCRIPTIONS
from _js_workspace_projects import outputs, write_pair


@pytest.mark.parametrize("description", DESCRIPTIONS, ids=[item.name for item in DESCRIPTIONS])
def test_a_project_gives_the_outputs_of_its_twin(description, tmp_path):
    project, twin = write_pair(description, tmp_path)
    expected = outputs(twin, description, twin=True)
    # The description is what the twin shows: every edge it states and no other
    assert expected["file_edges"] == description.edges
    found = outputs(project, description)
    for key, value in expected.items():
        assert found[key] == value, key


@pytest.mark.parametrize("description", DESCRIPTIONS, ids=[item.name for item in DESCRIPTIONS])
def test_the_descriptions_state_findings_and_cycles_worth_comparing(description, tmp_path):
    """No description is empty of what the oracle compares: each twin has a file edge and a layer edge, and
    between them the twins hold findings and cycles of both kinds"""
    _, twin = write_pair(description, tmp_path)
    expected = outputs(twin, description, twin=True)
    assert expected["file_edges"] and expected["layer_edges"] and expected["links"]


def test_the_twins_hold_findings_and_cycles_of_both_kinds(tmp_path):
    held = {"findings": 0, "file_cycles": 0, "layer_cycles": 0}
    for description in DESCRIPTIONS:
        _, twin = write_pair(description, tmp_path / description.name)
        expected = outputs(twin, description, twin=True)
        for key in held:
            held[key] += len([item for item in expected[key] if key != "findings" or item[1] == "dependency"])
    assert all(held.values()), held
