"""Every answer of check_project says which form it holds (the designer's entry 9 (A), queue row AZ13-9): detail is
"summary" or "full", an added key of the full form; a path it does not check as a directory is answered in the full
form, though the summary was asked, and says "full". detail is a row of the result table (an own key of both entry
points), so the schema of the tool requires it."""
import pytest

from conformance.entry_calls import tool
from conformance.result_projects import build


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    return build(tmp_path_factory.mktemp("detail") / "plain", "plain")


@pytest.mark.parametrize("arguments, detail", [({}, "summary"), ({"detail": "summary"}, "summary"),
                                               ({"detail": "full"}, "full"), ({"path": "src"}, "summary"),
                                               ({"path": "src", "detail": "full"}, "full")])
def test_every_answer_says_its_form(arguments, detail, project):
    """Mutant: the full form without detail"""
    assert tool(project, "check_project", arguments)["detail"] == detail


@pytest.mark.parametrize("path", ["../outside", "src/missing.py", "src/tool.rs", "docs"])
@pytest.mark.parametrize("asked", [None, "summary", "full"])
def test_a_path_answered_in_the_full_form_says_full(path, asked, project):
    """Mutant: the unusable path's answer says what was asked"""
    arguments = {"path": path, **({"detail": asked} if asked else {})}
    answer = tool(project, "check_project", arguments)
    assert answer["detail"] == "full" and "omitted" not in answer


def test_detail_is_a_row_of_the_result_table_and_required_by_the_schema():
    from headrace.core_result_fields import OWN_KEYS
    from headrace.core_result_layouts import LAYOUTS
    from headrace.mcp_answer import output_schema
    assert set(OWN_KEYS["detail"].entries) == {"mcp.check_project", "mcp.check_project.summary"}
    assert "detail" in LAYOUTS["mcp.check_project"] and LAYOUTS["mcp.check_project"][-1] == "detail"
    assert "detail" in output_schema("check_project")["required"]
