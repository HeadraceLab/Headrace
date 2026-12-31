"""The MCP instructions take nothing from outside the rules: a rules file outside the project (set with
HEADRACE_CONFIG) is not named, readable or not; one given inside the project is named by its relative path; and no
source code or absolute path reaches the summary, even after a scan. Moved from tests/test_mcp_instructions.py, whose
helpers they use, to keep that file under the size limit.
"""
import os

from headrace import Headrace
from headrace.mcp_server import server_instructions

from test_mcp_instructions import (SAMPLE_ENFORCEMENT, SAMPLE_RULES, SAMPLE_TEXT, SOURCE_MARKER, instructions_for,
                                   make_project, unbound)


def test_a_rules_file_outside_the_project_is_not_named(tmp_path):
    root = make_project(tmp_path / "p")
    outside = tmp_path / "elsewhere" / "team-rules.yaml"
    outside.parent.mkdir()
    outside.write_text(SAMPLE_RULES, encoding="utf-8")
    text = instructions_for(root, str(outside))
    assert text.splitlines()[0] == ("Headrace checks this project against the rules in a rules file outside the "
                                    "project (set with HEADRACE_CONFIG).")
    assert "elsewhere" not in text and "team-rules" not in text and str(tmp_path) not in text
    assert text.splitlines()[1:3] == SAMPLE_TEXT.splitlines()[1:3]


def test_an_unreadable_rules_file_outside_the_project_is_not_named(tmp_path):
    root = make_project(tmp_path / "p")
    outside = tmp_path / "elsewhere" / "team-rules.yaml"
    outside.parent.mkdir()
    outside.write_text("layers: [\n", encoding="utf-8")
    text = instructions_for(root, str(outside))
    assert text.splitlines()[0] == ("Headrace checks this project against the built-in default rules: a rules file "
                                    "outside the project (set with HEADRACE_CONFIG) could not be loaded "
                                    "(headrace rules check tells why).")
    assert "elsewhere" not in text and "team-rules" not in text and str(tmp_path) not in text


def test_a_rules_file_given_inside_the_project_is_named_relative(tmp_path):
    root = make_project(tmp_path / "p")
    (root / "config").mkdir()
    (root / "config" / "headrace.yaml").write_text(SAMPLE_RULES, encoding="utf-8")
    text = instructions_for(root, str(root / "config" / "headrace.yaml"))
    assert text.splitlines()[0] == "Headrace checks this project against the rules in 'config/headrace.yaml'."
    assert str(tmp_path) not in text


def test_no_source_code_and_no_absolute_paths(tmp_path):
    root = make_project(tmp_path / "p", SAMPLE_RULES, SAMPLE_ENFORCEMENT)
    guard = Headrace(str(root))
    guard.scan_project()
    text = unbound(server_instructions(guard), root)
    assert text == SAMPLE_TEXT, "a scan adds nothing to the summary"
    assert SOURCE_MARKER not in text and "app.py" not in text
    assert str(tmp_path) not in text and os.sep + "p" + os.sep not in text
