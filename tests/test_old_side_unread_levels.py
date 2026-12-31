"""Where the finding of a cycle stands decides its level, so an old side that holds a file the scan cannot read can move an exit
status in both directions, in a project of several language families and with no setting of the severity (ledger row N-439;
docs/CHANGELOG.md names the moves). At a commit, and since a revision."""
import pytest

from cycle_commits import git, git_env  # noqa: F401  (git_env: a fixture)
from old_side_unread import BASE, CANNOT, CLOSES, STAGED, judged, project
from test_old_side_unread_layers import PACKAGES, RULES, uses

pytestmark = pytest.mark.usefixtures("git_env")
both = pytest.mark.parametrize("road", (STAGED, BASE))


def _answer(repo, monkeypatch, capsys, road):
    """(exit code, [(file, level, message)] of the findings of a cycle): of the command, and of the function that it asks"""
    from headrace import Headrace
    from headrace.cli_cycles import base_findings, commit_findings, place_unread
    code, _ = judged(monkeypatch, capsys, repo, road)
    guard = Headrace(str(repo))
    found = commit_findings(guard, repo, True) if road == STAGED else base_findings(
        guard, repo, "HEAD", git(repo, "rev-parse", "HEAD").strip())
    place_unread(guard, found)
    return code, [(each.file, each.severity, each.message) for held in found.values() for each in held]


PHP = b"<?php\n$x = 1;\n"
INCLUDES = b"<?php\ninclude './a.js';\n$x = 1;\n"
OTHER_WAY = ("languages:\n  js:\n    dependency_cycles:\n      severity: warning\n"
             "  php:\n    dependency_cycles:\n      severity: error\n")


def _js(bad=b"", more=b""):
    return b"import './b.php';\nexport const one" + bad + b" = 1;\n" + more


@both
@pytest.mark.parametrize("bad", [b"\xff", b""], ids=["HEAD unread", "HEAD read"])
@pytest.mark.parametrize("levels, level, status", [("", "warning", 0), (OTHER_WAY, "error", 1)],
                         ids=["the defaults", "set the other way round"])
def test_a_new_cycle_has_the_level_of_the_file_with_the_new_import(tmp_path, monkeypatch, capsys, road, bad, levels, level, status):
    """The import of src/a.js stood in HEAD, whether it can be read there or not; that of src/b.php is new"""
    repo = project(tmp_path, {"src/a.js": _js(bad), "src/b.php": PHP}, language="[javascript, php]", rules=levels,
                   change={"src/a.js": _js(more=b"// c\n"), "src/b.php": INCLUDES})
    code, [(file, given, message)] = _answer(repo, monkeypatch, capsys, road)
    assert (file, given, code) == ("src/b.php", level, status) and CLOSES.search(message), message


@both
def test_what_cannot_be_determined_is_an_error_on_a_file_whose_family_warns(tmp_path, monkeypatch, capsys, road):
    """one/A.java comes first among the changed files of layer one; no severity is set"""
    java = "package one;\n\npublic class A {{{}}}\n"
    head = {**PACKAGES, "one/A.java": java.format(""), "one/d.py": "X = 1\n", "two/b.py": "X = 1\n",
            "two/c.py": "from one import d\n", "one/a.py": uses("f", "two.b", broken=True)}
    repo = project(tmp_path, head, language="[python, java]", rules=RULES,
                   change={"one/a.py": uses("f", "two.b"), "one/A.java": java.format(" ")})
    code, [(file, level, message)] = _answer(repo, monkeypatch, capsys, road)
    assert (file, level, code) == ("one/A.java", "error", 1) and CANNOT in message, message
