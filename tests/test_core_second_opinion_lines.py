"""rules check's silence is an allow-list (the lead's ruling M1 of round 6, class F, the fifth finding of that class
in this stream, inverted so that it cannot recur): a command is silent only for what Headrace knows to be harmless.
Each program Headrace knows names the options its documentation shows to be harmless; any other option of that
program, any NAME=value element (through a wrapper such as env, or standing alone before the program), any option
that names a path, and any wrapper program Headrace does not know give "cannot tell": one warning, never an error. The
open and established-safe answers are unchanged.

The harmless option of each program is declared here from its documentation, not read from the table under test.

rules check never runs a program: nothing here starts one."""
import os

import pytest
import yaml

from headrace.config_lint import lint_rules
from headrace.core_second_opinion_closed import INTERPRETERS

SCRIPT_ONLY = {"python", "pythonw", "py", "pypy", "ruby"}  # every other program loads from the project root
NODE_KIN = {"node", "nodejs", "bun", "ts-node", "tsx"}
WRAPPERS = {"env", "nice", "timeout", "nohup", "exec"}
PROTECTS = {"script": ["tools/**"], "all": ["**"]}

# One option each program's documentation shows to be harmless (it adds no place the program loads code from)
HARMLESS = {
    **dict.fromkeys(("python", "pythonw", "pypy"), ["-I"]), "py": ["-3"],
    **dict.fromkeys(NODE_KIN, ["--no-warnings"]),
    "deno": ["-q"], "ruby": ["-w"], "perl": ["-w"], "php": ["-n"],
    **dict.fromkeys(("sh", "bash", "zsh", "dash", "ksh"), ["-e"]), "fish": ["--no-config"],
    "pwsh": ["-NoProfile"], "powershell": ["-NoProfile"], "cmd": ["/q"], "lua": ["-W"], "luajit": ["-O3"],
    "julia": ["--startup-file=no"], "rscript": ["--vanilla"], "r": ["--vanilla"], "groovy": ["-d"],
    "scala": ["-deprecation"], "kotlin": ["-nowarn"], "java": ["-ea"], "osascript": ["-s", "h"],
    "dotnet": ["--diagnostics"], "tclsh": ["-encoding", "utf-8"], "npx": ["--yes"], "npm": ["--silent"],
    "uv": ["--offline"], "uvx": ["--offline"], "poetry": ["--no-interaction"], "pipenv": ["--quiet"],
    "conda": ["--no-capture-output"], "swift": ["-suppress-warnings"], "go": ["-race"], "cargo": ["--offline"],
    "make": ["-s"],
}
# An option of each program that names a path from which it may load code (the reviewer's -I lib among them)
PATH_OPTION = {
    **dict.fromkeys(("python", "pythonw", "py", "pypy"), ["-X", "pycache_prefix=lib"]),
    **dict.fromkeys(NODE_KIN, ["--env-file=lib/.env"]),
    "ruby": ["-I", "lib"], "perl": ["-I", "lib"], "php": ["-c", "lib/php.ini"], "make": ["-C", "lib"],
    "julia": ["--project=lib"], "java": ["-cp", "lib"],
}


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


def _closure(name):
    return "script" if name in SCRIPT_ONLY else "all"  # node and its kin load from the root (the lead's ruling, 02:05)


PROGRAMS = sorted(set(INTERPRETERS) - WRAPPERS)


def test_every_program_of_the_table_has_a_harmless_option_declared_here():
    assert sorted(set(PROGRAMS) - set(HARMLESS)) == []


def _cases():
    for name in PROGRAMS:
        harmless = HARMLESS.get(name, [])
        yield name, "harmless option", [name] + harmless + ["tools/review.x"], True
        yield name, "unknown option", [name, "--headrace-unknown", "tools/review.x"], False
        yield name, "NAME=value through env", ["env", "HEADRACE_PATH=lib", name, "tools/review.x"], False
        yield name, "NAME=value standing alone", ["HEADRACE_PATH=lib", name, "tools/review.x"], False
        yield name, "path option", [name] + PATH_OPTION.get(name, ["--path=lib"]) + ["tools/review.x"], False
        yield name, "unknown wrapper", ["headrace-wrap", name, "tools/review.x"], False
        yield name, "known wrapper, harmless", ["env", "-i", name] + harmless + ["tools/review.x"], True


@pytest.mark.parametrize("name, column, command, silent", list(_cases()),
                         ids=[f"{name}-{column}" for name, column, _, _ in _cases()])
def test_silence_only_for_what_headrace_knows_to_be_harmless(tmp_path, name, column, command, silent):
    said = _said(tmp_path, command, PROTECTS[_closure(name)])
    if silent:
        assert said == [], (command, said)
    else:
        assert [level for level, _ in said] == ["warning"], (command, said)  # cannot tell: never an error


@pytest.mark.parametrize("command, protect", [
    (["env", "PYTHONPATH=lib", "python3", "tools/review.py"], ["tools/**"]),
    (["ruby", "-I", "lib", "tools/review.rb"], ["tools/**"]),
    (["ruby", "-Ilib", "tools/review.rb"], ["tools/**"]),
    (["env", "NODE_PATH=mods", "node", "tools/review.js"], ["tools/**", "node_modules/**"]),
    (["python3", "-Xpresite=lib.x", "tools/review.py"], ["tools/**"]),
    (["python3", "-i", "tools/review.py"], ["tools/**"]),  # interactive: reads the request as code
    (["bash", "-s", "tools/review.sh"], ["**"]),  # commands from standard input: the request
    (["env", "-S", "python3 -c 1", "tools/review.py"], ["tools/**"]),  # split string: a program Headrace cannot read
    (["env", "-C", "lib", "python3", "tools/review.py"], ["tools/**"]),  # another working directory
    (["xargs", "python3", "tools/review.py"], ["tools/**"]),  # the arguments come from the request
    (["python3", "-X", "frozen_modules=lib/x", "tools/review.py"], ["tools/**"]),  # a known key whose value is a path
    (["nice", "-n", "../lib", "python3", "tools/review.py"], ["tools/**"]),  # a wrapper's value that names a path
])
def test_the_reviewer_s_cases_are_cannot_tell(tmp_path, command, protect):
    said = _said(tmp_path, command, protect)
    assert [level for level, _ in said] == ["warning"], (command, said)


@pytest.mark.parametrize("command", [
    ["python3", "-I", "-E", "-s", "-B", "-u", "-O", "-q", "-Werror", "-W", "ignore", "-Xdev", "-X", "utf8",
     "tools/review.py"],
    ["python3", "-IEsBuq", "tools/review.py"], ["python3", "-OO", "tools/review.py"],
    ["python3", "-I", "tools/review.py", "--json", "-x"],  # after the script: the script's own arguments
    ["python3", "-I", "--", "tools/review.py"],
    ["env", "-i", "python3", "-I", "tools/review.py"], ["env", "-u", "PYTHONPATH", "python3", "tools/review.py"],
    ["nice", "-n", "5", "python3", "tools/review.py"], ["nice", "-10", "python3", "tools/review.py"],
    ["timeout", "30s", "python3", "tools/review.py"], ["timeout", "-s", "KILL", "30", "python3", "tools/review.py"],
    ["nohup", "python3", "tools/review.py"],
])
def test_the_established_safe_answers_stay_silent(tmp_path, command):
    assert _said(tmp_path, [c.replace("review.x", "review.py") for c in command], ["tools/**"]) == [], command


def test_the_line_names_the_element_headrace_does_not_know():
    """the warning says which element is not known to be harmless, so that a person can leave it out"""
    import tempfile
    with tempfile.TemporaryDirectory() as directory:
        from pathlib import Path
        said = _said(Path(directory), ["ruby", "-I", "lib", "tools/review.rb"], ["tools/**"])
    assert len(said) == 1 and "'-I'" in said[0][1] and "harmless" in said[0][1], said


def test_config_md_and_the_changelog_say_the_rule():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    config = " ".join(open(os.path.join(root, "CONFIG.md"), encoding="utf-8").read().split())
    assert "is silent only for what Headrace knows to be harmless" in config
    changelog = " ".join(open(os.path.join(root, "docs", "CHANGELOG.md"), encoding="utf-8").read().split())
    assert "silence only for what Headrace knows to be harmless" in changelog
