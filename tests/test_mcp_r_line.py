"""The MCP initialize instructions on an R project with an r section (decisions Addendum 11, D5): one line names the
checks the section turns on, the read-only directories, the entry points that alone may source() files, the allowed
artifact directories and the project requirements, bounded like the other lists (the checks since Addendum 15).
These are the tests of headrace.mcp_r_line, which writes that line (the file was tests/test_r_mcp.py).

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
from headrace import Headrace
from headrace.mcp_server import INSTRUCTIONS_MAX_CHARS, server_instructions

from _instructions_budget import budgeted_length
from test_r_surface import _templated


def test_the_instructions_name_the_r_section_of_a_pipeline(tmp_path):
    """r_pipeline: the line names data/**, run.R, data/** and output/**, renv.lock and output/. Mutant: the r line
    left out of the instruction lines"""
    root = _templated(tmp_path, "r_pipeline", "conforming")
    text = server_instructions(Headrace(str(root)))
    line = next(line for line in text.splitlines() if line.startswith("R structure (r section):"))
    assert line == ("R structure (r section): top-level code limited in 'R/**', 'scripts/**'; implicit globals "
                    "reported; side effects reported in 'R/**'; numbered file names reported in 'R/**'; read-only "
                    "'data/**'; only 'run.R' may source() files; artifacts in 'data/**', 'output/**'; a renv.lock at "
                    "the root; .gitignore ignores 'output/'.")
    # the path counts at the width, shown as its trailing part where longer (tests/_instructions_budget.py)
    assert budgeted_length(text, root) <= INSTRUCTIONS_MAX_CHARS


def test_no_r_line_without_the_section(tmp_path):
    """An R project without an r section, and a Python project, get no such line. Mutant: the line written for every
    project"""
    (tmp_path / "r").mkdir()
    (tmp_path / "r" / "renv.lock").write_text("{}\n", encoding="utf-8")
    (tmp_path / "r" / "run.R").write_text("x <- 1\n", encoding="utf-8")
    (tmp_path / "py").mkdir()
    (tmp_path / "py" / "a.py").write_text("x = 1\n", encoding="utf-8")
    for root in (tmp_path / "r", tmp_path / "py"):
        assert "R structure" not in server_instructions(Headrace(str(root)))


def test_a_package_names_what_its_template_turns_on(tmp_path):
    """r_package: no read-only directories, entry points or requirements; the artifacts line alone. Mutant: an empty
    part written as "none" """
    root = _templated(tmp_path, "r_package", "conforming")
    text = server_instructions(Headrace(str(root)))
    line = next(line for line in text.splitlines() if line.startswith("R structure (r section):"))
    assert line.startswith("R structure (r section): top-level code limited in 'R/**'; side effects reported in "
                           "'R/**'; numbered file names reported in 'R/**'; artifacts in 'data/**', 'data-raw/**', ")
    assert "read-only" not in line and "source()" not in line and "renv.lock" not in line
