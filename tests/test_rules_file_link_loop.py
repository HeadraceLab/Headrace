"""A rules file that is a symbolic link that leads nowhere (to itself, a loop of two, or a file that does not exist)
answers as a rules file that exists and cannot be read (the queue's old item of 2026-11-28, stream tail-3): an error in
`rules check` (exit 1), the warning in `check`, the problems in enforcement_status, "could not be loaded" in the MCP
instructions, and `init` leaving it as it is with the enforcement warning. On main such a link read as "no rules
file", the built-in defaults replacing the project's rules without a word (the designer's principles: a mistake in a
gate setting never loosens the gate, and a silence never reads as a pass)."""
import errno
import json
import os
import sys

import pytest

from headrace import Headrace
from headrace.cli import main
from headrace.cli_init import init_project
from headrace.mcp_server import server_instructions
from headrace.tools.enforcement_tools import EnforcementStatusTool

RULES = "size:\n  max_file_lines: 1\n"
LINKS = {"self": ("rules.yaml",), "loop2": ("other.yaml", "rules.yaml"), "dangling": ("missing.yaml",)}
REASONS = {"self": os.strerror(errno.ELOOP), "loop2": os.strerror(errno.ELOOP), "dangling": os.strerror(errno.ENOENT)}

pytestmark = pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0,
                                reason="symbolic links and a mode that keeps the owner out (POSIX, not root)")


def _project(tmp_path, case):
    root = tmp_path / case
    (root / ".headrace").mkdir(parents=True)
    (root / ".git").mkdir()
    (root / "app.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    rules = root / ".headrace" / "rules.yaml"
    if case == "unreadable":
        rules.write_text(RULES, encoding="utf-8")
        rules.chmod(0)
    else:
        target = LINKS[case]
        os.symlink(target[0], rules)
        if len(target) > 1:
            os.symlink(target[1], root / ".headrace" / target[0])
    return root


@pytest.fixture
def projects(tmp_path):
    made = {case: _project(tmp_path, case) for case in ("unreadable", *LINKS)}
    yield made
    (made["unreadable"] / ".headrace" / "rules.yaml").chmod(0o600)


def _cli(root, monkeypatch, capsys, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    try:
        code = main()
    except SystemExit as stop:
        code = stop.code
    printed = capsys.readouterr()
    return code, printed.out.replace(str(root), "<p>"), printed.err.replace(str(root), "<p>")


def _as_unreadable(text, case):
    return text.replace(REASONS[case], "Permission denied")


@pytest.mark.parametrize("case", list(LINKS))
def test_rules_check_answers_a_link_that_leads_nowhere_as_an_unreadable_rules_file(projects, monkeypatch, capsys,
                                                                                 case):
    unreadable = _cli(projects["unreadable"], monkeypatch, capsys, "rules", "check")
    got = _cli(projects[case], monkeypatch, capsys, "rules", "check")
    assert unreadable[0] == 1 and "error: rules file cannot be read, using the default rules" in unreadable[1]
    assert (got[0], _as_unreadable(got[1], case), got[2]) == unreadable


@pytest.mark.parametrize("case", list(LINKS))
def test_check_warns_of_a_link_that_leads_nowhere_as_of_an_unreadable_rules_file(projects, monkeypatch, capsys, case):
    unreadable = _cli(projects["unreadable"], monkeypatch, capsys, "check", ".")
    got = _cli(projects[case], monkeypatch, capsys, "check", ".")
    assert "WARNING: rules file cannot be read, using the default rules" in unreadable[2]
    # the finding of the rules file names the reason on standard output too (the designer's answer 1.3 B)
    assert (got[0], _as_unreadable(got[1], case), _as_unreadable(got[2], case)) == unreadable


@pytest.mark.parametrize("case", list(LINKS))
def test_enforcement_status_and_the_instructions_name_the_link_as_an_unreadable_rules_file(projects, case):
    def answers(root):
        status = EnforcementStatusTool().execute_tool(Headrace(str(root)), {})
        first = server_instructions(Headrace(str(root))).splitlines()[0]
        return json.dumps({key: status.get(key) for key in ("config_path", "rules_problems")}), \
            first.split(") against ", 1)[1]  # the project's path is shortened in its middle

    unreadable = answers(projects["unreadable"])
    assert '"level": "error"' in unreadable[0] and "could not be loaded" in unreadable[1]
    status, first_line = answers(projects[case])
    assert (_as_unreadable(status, case), first_line) == unreadable


@pytest.mark.parametrize("case", list(LINKS))
def test_init_leaves_the_link_as_it_is_and_warns_as_for_an_unreadable_rules_file(projects, capsys, case):
    def run(root):
        code = init_project(root)
        printed = capsys.readouterr()
        return code, printed.out.replace(str(root), "<p>"), printed.err.replace(str(root), "<p>")

    unreadable = run(projects["unreadable"])
    assert "rules.yaml exists, left unchanged" in unreadable[1] and "cannot be read" in unreadable[2]
    got = run(projects[case])
    # the finding of the rules file names the reason on standard output too (the designer's answer 1.3 B)
    assert (got[0], _as_unreadable(got[1], case), _as_unreadable(got[2], case)) == unreadable
    assert os.readlink(projects[case] / ".headrace" / "rules.yaml") == LINKS[case][0]
