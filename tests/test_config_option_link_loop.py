"""`--config` and HEADRACE_CONFIG naming a symbolic link that loops (to itself, or a loop of two) say the true reason,
in the words a rules file that cannot be read gets ("rules file cannot be read, using the default rules: <path> (Too
many levels of symbolic links)"), and the rules answer as for such a file: the default rules (stream tail-4, item 3).
On main they said "specified rules file does not exist, using the project or default rules" and read the project's
rules file. A link to a file that does not exist is read too, and cannot be (its reason "No such file or directory"),
by the lead's ruling M1 of 2026-11-30 on stream rules-unloadable.

The project's cfg/ holds the four links of these cases, and the scan counts and names each as a symbolic link it did
not enter (queue row AZ14-2: a link that leads nowhere or loops is named with its state, whatever its name): `check`
says them, the same in the two runs a case compares; each is held exactly (LINKS_LINE, LINKS_JSON) and then set aside,
so that the comparison of the rules file's answers is the one it was (links-named, round 4, ruling 3)."""
import errno
import json
import os
import sys

import pytest

from _size_limits import limit
from headrace import Headrace
from headrace.cli import main
from headrace.mcp_server import server_instructions
from headrace.tools.enforcement_tools import EnforcementStatusTool

RULES = "size:\n  max_file_lines: 1\n"
LOOP = os.strerror(errno.ELOOP)
NOWHERE = os.strerror(errno.ENOENT)
# The links of the fixture's cfg/ the scan did not enter, in the order of their paths, with their targets and reasons
LINKS = (("cfg/b.yaml", "loop2.yaml", LOOP), ("cfg/dangling.yaml", "missing.yaml", NOWHERE),
         ("cfg/loop2.yaml", "b.yaml", LOOP), ("cfg/self.yaml", "self.yaml", LOOP))
LINKS_LINE = "the scan did not enter 4 symbolic links: " + ", ".join(
    f"{path} (a symbolic link that leads nowhere ({reason}))" for path, _, reason in LINKS)
LINKS_JSON = [{"path": path, "target": target, "state": "nowhere", "reason": reason} for path, target, reason in LINKS]
LINKS_COUNT = "4 symbolic links not checked (symlink 4)"

pytestmark = pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0,
                                reason="symbolic links and a mode that keeps the owner out (POSIX, not root)")


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "p"
    (root / ".headrace").mkdir(parents=True)
    (root / ".git").mkdir()
    (root / "cfg").mkdir()
    (root / "app.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    os.symlink("self.yaml", root / "cfg" / "self.yaml")
    os.symlink("b.yaml", root / "cfg" / "loop2.yaml")
    os.symlink("loop2.yaml", root / "cfg" / "b.yaml")
    os.symlink("missing.yaml", root / "cfg" / "dangling.yaml")
    unreadable = root / "cfg" / "unreadable.yaml"
    unreadable.write_text(RULES, encoding="utf-8")
    unreadable.chmod(0)
    yield root
    unreadable.chmod(0o600)


def _cli(root, monkeypatch, capsys, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    try:
        code = main()
    except SystemExit as stop:
        code = stop.code
    printed = capsys.readouterr()
    return code, printed.out.replace(str(root), "<p>"), printed.err.replace(str(root), "<p>")


def _links_set_aside(answer, argv):
    """answer with the links the scan did not enter set aside, after holding them exactly: `check` names the four in
    its output (the count and the line, or the JSON's count, key and list) and in the scan's warning; `rules check`
    does not scan"""
    code, out, err = answer
    if argv[0] != "check":
        assert LINKS_LINE not in out + err
        return answer
    assert err.count(LINKS_LINE) == 1, err
    err = err.replace(LINKS_LINE, "<the links>")
    if "--format" in argv:
        result = json.loads(out)
        assert result["links_not_entered"] == LINKS_JSON
        assert result["files_not_checked"] == {"total": 4, "by_kind": {"symlink": 4}}
        assert LINKS_COUNT in result["summary"]
        result["links_not_entered"] = "<the links>"
        return code, json.dumps(result, ensure_ascii=False, indent=2), err
    assert out.count(LINKS_LINE) == 1 and out.count(LINKS_COUNT) == 1, out
    return code, out.replace(LINKS_LINE, "<the links>"), err


def _as_unreadable(answer, case):
    return json.loads(json.dumps(answer).replace(f"cfg/{case}.yaml", "cfg/unreadable.yaml").replace(
        LOOP, "Permission denied"))


@pytest.mark.parametrize("argv", [("check", "."), ("rules", "check"), ("check", ".", "--format", "json")])
@pytest.mark.parametrize("case", ["self", "loop2"])
def test_config_naming_a_link_that_loops_answers_as_an_unreadable_rules_file(root, monkeypatch, capsys, case, argv):
    unreadable = _links_set_aside(_cli(root, monkeypatch, capsys, *argv, "--config", "cfg/unreadable.yaml"), argv)
    got = _links_set_aside(_cli(root, monkeypatch, capsys, *argv, "--config", f"cfg/{case}.yaml"), argv)
    assert "rules file cannot be read, using the default rules: cfg/unreadable.yaml (Permission denied)" in \
        unreadable[1] + unreadable[2]
    assert "does not exist" not in got[1] + got[2]
    assert _as_unreadable(got, case) == json.loads(json.dumps(unreadable))


@pytest.mark.parametrize("case", ["self", "loop2"])
def test_headrace_config_naming_a_link_that_loops_answers_as_an_unreadable_rules_file(root, monkeypatch, case):
    def answers(config):
        guard = Headrace(str(root), str(root / config))
        status = EnforcementStatusTool().execute_tool(guard, {})
        first = server_instructions(Headrace(str(root), str(root / config))).splitlines()[0]
        return [json.dumps({key: status.get(key) for key in ("config_path", "rules_problems")}),
                first.split(") against ", 1)[1], guard.size_checker.max_file_lines]

    unreadable = answers("cfg/unreadable.yaml")
    assert "rules file cannot be read" in unreadable[0] and unreadable[2] == limit("python")  # the built-in (A)
    assert _as_unreadable(answers(f"cfg/{case}.yaml"), case) == unreadable


def test_a_link_to_a_file_that_does_not_exist_is_a_rules_file_that_cannot_be_read(root, monkeypatch, capsys):
    # The designer's answer 1.3 ("a symbolic link that leads nowhere") and the lead's ruling M1 of 2026-11-30: a named
    # link that leads nowhere is in use and cannot be read, with its true reason; a named file that does not exist and
    # is no link still "does not exist" (tests/test_rules_unloadable_review.py)
    got = _cli(root, monkeypatch, capsys, "rules", "check", "--config", "cfg/dangling.yaml")
    assert ("error: rules file cannot be read, using the default rules: cfg/dangling.yaml "
            f"({os.strerror(errno.ENOENT)})") in got[1], got[1]
