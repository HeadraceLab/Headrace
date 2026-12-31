"""headrace init of an editable install run as `python -m headrace.cli` prints the headrace-mcp of that installation (last S2).

pip install -e leaves headrace in the source checkout: its RECORD lists the venv's headrace-mcp but no headrace/__init__.py,
and its direct_url.json marks it editable with the file: URL of the checkout. The RECORD step of the lookup
(cli_init._recorded_command) takes such a distribution as the running one when the checkout's directory contains the
running headrace, so init prints its headrace-mcp under the installation's label, as it does when run through the venv's
headrace script.
"""
import json
import stat
import sys
import sysconfig

import pytest

import headrace
from headrace import cli_init
from headrace.cli import main

PATH_LINE = "the MCP server of this installation: "
CONFIG_LINE = "an MCP client configuration for this project, with that absolute path as its command:"


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "views").mkdir(parents=True)
    (root / "src" / "views" / "page.py").write_text("def show():\n    return 1\n", encoding="utf-8")
    return root


@pytest.fixture
def empty_scripts(tmp_path, monkeypatch):
    """The scripts directory of every scheme and PATH hold no headrace-mcp"""
    empty = tmp_path / "empty-scripts"
    empty.mkdir()
    monkeypatch.setattr(sysconfig, "get_path", lambda name, *a, **k: str(empty) if name == "scripts" else None)
    monkeypatch.setenv("PATH", str(empty))
    return empty


def _editable(venv, checkout):
    """An editable headrace distribution in the venv's site-packages, as pip install -e writes it: a RECORD with the .pth
    file and the scripts in bin, no headrace/__init__.py, and a direct_url.json naming the checkout; the venv's
    headrace-mcp"""
    if sys.platform == "win32":
        pytest.skip("relies on shebang execution")
    dist_info = venv / "lib" / "python3.12" / "site-packages" / "headrace-0.1.1.dist-info"
    dist_info.mkdir(parents=True)
    (dist_info / "METADATA").write_text("Metadata-Version: 2.1\nName: headrace\nVersion: 0.1.1\n", encoding="utf-8")
    (dist_info / "RECORD").write_text("__editable__.headrace-0.1.1.pth,,\n../../../bin/headrace,,\n"
                                      "../../../bin/headrace-mcp,,\nheadrace-0.1.1.dist-info/RECORD,,\n", encoding="utf-8")
    direct = {"url": checkout.as_uri(), "dir_info": {"editable": True}}
    (dist_info / "direct_url.json").write_text(json.dumps(direct), encoding="utf-8")
    (venv / "bin").mkdir()
    command = venv / "bin" / "headrace-mcp"
    command.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    command.chmod(command.stat().st_mode | stat.S_IXUSR)
    return dist_info.parent, command


def test_an_editable_install_run_as_python_m_headrace_cli_prints_its_own_command(project, tmp_path, monkeypatch, capsys,
                                                                                 empty_scripts):
    """pip install -e from a checkout whose path holds a space, run as `python -m headrace.cli init` (argv[0] is the path
    of cli.py): the venv's headrace-mcp is neither beside argv[0] nor in the scripts directory of the interpreter's
    scheme, and the editable distribution's RECORD lists it, so init prints it under the installation's label; the
    editable distribution of another checkout, which does not contain the running headrace, names no command. Mutants:
    an editable distribution does not count (the RECORD is read only when its headrace/__init__.py is the running
    headrace); any editable headrace distribution counts, wherever its checkout lies"""
    checkout = tmp_path / "check out"
    site, expected = _editable(tmp_path / "venv", checkout)
    monkeypatch.syspath_prepend(str(site))
    monkeypatch.setattr(headrace, "__file__", str(checkout / "src" / "headrace" / "__init__.py"))
    monkeypatch.setattr(sys, "argv", [str(checkout / "src" / "headrace" / "cli.py"), "init", str(project)])
    assert main() == 0
    lines = capsys.readouterr().out.splitlines()
    assert [line for line in lines if line.startswith("the MCP server")] == [PATH_LINE + str(expected)]
    assert lines[lines.index(PATH_LINE + str(expected)) + 1] == CONFIG_LINE
    monkeypatch.setattr(headrace, "__file__", str(tmp_path / "other" / "src" / "headrace" / "__init__.py"))
    assert cli_init.labelled_mcp_command("-c", windows=False) == (None, None)
