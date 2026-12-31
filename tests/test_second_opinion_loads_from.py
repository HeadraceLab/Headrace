"""rules check's silence is a table, not an order of checks (the lead's ruling on the third look's M1, class F): a
command is silent only when its program is known (a row of INTERPRETERS, read through the wrappers env, nice, ...),
every path it names is closed, and every place the program loads code from is closed whole. The places, as each
program documents them, are declared here independently of the table: the script's directory (python, ruby); the
project root for node and its kin, which read package.json and tsconfig.json in every directory up to the root and
node_modules there (the lead's ruling of round 6: no naming of configuration files by path); the current directory,
which is the project root (every other program, and any program given a code option or a module). A program Headrace
does not know is never silent beside a project file: one warning, never an error.

rules check never runs a program: nothing here starts one."""
import os
import stat
import sys

import pytest
import yaml

from headrace.config_lint import lint_rules
from headrace.core_second_opinion_closed import INTERPRETERS

SCRIPT_ONLY = {"python", "pythonw", "py", "pypy", "ruby"}
NODE_KIN = {"node", "nodejs", "bun", "ts-node", "tsx"}
WRAPPERS = {"env", "nice", "timeout", "nohup", "exec"}  # xargs is no known wrapper: its arguments are the request
PROTECTS = {"script": ["tools/**"], "node": ["tools/**", "node_modules/**"], "all": ["**"]}


def _said(tmp_path, command, protect):
    root = tmp_path / "p"
    for rel in ("tools/review.x", "review.py"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("VALUE = 1\n", encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    rules = {"second_opinion": {"name": "reviewer", "command": command, "required": True, "protect": protect}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    return [(item["level"], item["message"]) for item in lint_rules(root)
            if item["message"].startswith("second_opinion: ") and "the rules name " not in item["message"]]


def _expected_silent(name, closed):
    if name in SCRIPT_ONLY:
        return True
    return closed == "all"


@pytest.mark.parametrize("closed", sorted(PROTECTS))
@pytest.mark.parametrize("name", sorted(set(INTERPRETERS) - WRAPPERS))
def test_a_known_program_given_a_closed_script_is_silent_only_where_it_loads_from_is_closed(tmp_path, name, closed):
    said = _said(tmp_path, [name, "tools/review.x"], PROTECTS[closed])
    if _expected_silent(name, closed):
        assert said == [], (name, closed, said)
    else:
        assert [level for level, _ in said] == ["warning"], (name, closed, said)  # cannot tell: never an error


def _code_option(row):
    flags, letters, whole, longs = row[:4]
    return ("-" + letters[0]) if letters else whole[0] if whole else longs[0] if longs else None


@pytest.mark.parametrize("name", sorted(name for name in set(INTERPRETERS) - WRAPPERS
                                        if _code_option(INTERPRETERS[name])))
def test_a_code_option_loads_from_the_project_root_and_is_never_silent_while_it_is_open(tmp_path, name):
    option = _code_option(INTERPRETERS[name])
    for closed in ("script", "node"):
        said = _said(tmp_path / closed, [name, option, "import review", "tools/review.x"], PROTECTS[closed])
        assert [level for level, _ in said] == ["warning"], (name, option, said)


@pytest.mark.skipif(sys.platform == "win32", reason="a shebang script: not yet run on Windows (docs/TESTING.md)")
@pytest.mark.parametrize("command", [
    ["judge", "-c", "import review; review.main()", "tools/review.x"], ["judge", "-m", "review", "tools/review.x"],
    ["judge", "tools/review.x"], ["/usr/bin/true", "tools/review.x"], ["tools/review.x"],
])
@pytest.mark.parametrize("closed", ["script", "all"])
def test_a_program_headrace_does_not_know_is_never_silent_beside_a_project_file(tmp_path, monkeypatch, command,
                                                                             closed):
    """the third look's M1: judge -c ... beside tools/review.py with protect tools/** was silent with required"""
    judge = tmp_path / "bin" / "judge"
    judge.parent.mkdir(parents=True)
    judge.write_text("#!/bin/sh\n", encoding="utf-8")
    judge.chmod(judge.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", str(judge.parent) + os.pathsep + os.environ.get("PATH", ""))
    said = _said(tmp_path, command, PROTECTS[closed])
    assert [level for level, _ in said] == ["warning"], (command, said)


@pytest.mark.parametrize("name", sorted(NODE_KIN))
@pytest.mark.parametrize("protect, silent", [(["tools/**"], False), (["tools/**", "node_modules/**"], False),
                                             (["tools/**", "node_modules/**", "package.json", "tsconfig.json"], False),
                                             (["**"], True)])
def test_node_and_its_kin_load_from_the_project_root(tmp_path, name, protect, silent):
    """package.json and tsconfig.json of every directory up to the root are read (imports, paths, require): only the
    project closed whole establishes silence (the lead's ruling of round 6)"""
    said = _said(tmp_path, [name, "tools/review.x"], protect)
    assert (said == []) is silent, said
    if not silent:
        assert [level for level, _ in said] == ["warning"], said


def test_config_md_and_the_changelog_say_the_rule():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    config = " ".join(open(os.path.join(root, "CONFIG.md"), encoding="utf-8").read().split())
    assert ("is silent only for what Headrace knows to be harmless: when its program is one Headrace knows, every "
            "option, wrapper and environment element of the command is one Headrace knows to be harmless, every path "
            "inside the project the argument list names is closed, and every place the program loads code from is "
            "closed whole") in config
    changelog = " ".join(open(os.path.join(root, "docs", "CHANGELOG.md"), encoding="utf-8").read().split())
    assert "nothing only when the program is one Headrace knows" in changelog
    assert "package.json" in config and "Node's `node_modules` up to the project root" not in changelog


@pytest.mark.parametrize("name, option", [(name, option) for name in sorted(NODE_KIN) for option in (
    "--eval", "--print", "--require", "--import", "--loader", "--experimental-loader")] + [
    ("julia", "--eval"), ("fish", "--command"), ("java", "--module"), ("deno", "--eval")])
def test_a_long_code_option_loads_from_the_project_root(tmp_path, name, option):
    """r-13 (the reviewer's, ported): the long options give code too, also where every other place is closed; the
    options are the programs' documented ones, written here, not read from the table under test"""
    said = _said(tmp_path, [name, option, "x", "tools/review.x"], PROTECTS["node"])
    assert [level for level, _ in said] == ["warning"], (name, option, said)
    # read as code, not as an option Headrace does not know: with the whole project closed, code is silent (round 6)
    assert _said(tmp_path / "all", [name, option, "x", "tools/review.x"], PROTECTS["all"]) == [], (name, option)
