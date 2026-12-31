"""rules check on what the second opinion's command could run (the designer's answer Q5 of 2026-11-30, and the lead's
rulings on the review: D3 changed, M4). Silence is the answer that must be established; every other command gets a
line. Three answers:

- open: the command names a file or directory inside the project that neither the floor nor second_opinion.protect
  closes, or its first element resolves (the search path included) to such a file: a warning, an error with
  required: true (the designer's case);
- established safe: no line; only when the list names paths inside the project and every one lies in a directory
  closed whole by the floor or protect, and no interpreter is given code or a module;
- cannot tell (an interpreter given -m, -c, -e or a module, or given nothing of the project, a file the floor closes
  whose directory stays open, an outside program given a project file, a program found nowhere): one warning, never
  an error;
- outside, naming nothing of the project (the lead's ruling on the second look's M2 and L3): one info line, with or
  without required, never silence: whether the program loads code of the project cannot be told.
A command that names the project directory itself closes the whole project, and rules check says so in one info line
(the designer's reply 12).

rules check never runs a program: nothing here starts one."""
import os
import stat
import sys

import pytest
import yaml

from _second_opinion_provider import consent
from conformance.entry_calls import cli
from headrace.config_lint import lint_rules
from test_second_opinion_protect import _link

PY = sys.executable
LINE = "second_opinion: "
OPEN, SAFE, CANNOT, INFO = "open", "established safe", "cannot tell", "outside, naming nothing"


def _project(tmp_path, section, files=(), links=()):
    root = tmp_path / "p"
    for rel in files:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("VALUE = 1\n", encoding="utf-8")
    for rel, target in links:
        _link(root / rel, target)
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    rules = {"second_opinion": {"name": "reviewer", **section}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    (root / "src").mkdir(exist_ok=True)
    return root


def _executable(path):
    if sys.platform == "win32":
        pytest.skip("a shebang script: the suite has not yet been run on Windows (docs/TESTING.md)")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def _said(root):
    """The lines of rules check on what the command could run (not the line that names the command)"""
    return [(item["level"], item["message"]) for item in lint_rules(root) if item["message"].startswith(LINE)
            and "the rules name " not in item["message"]]


def _answer(said):
    if not said:
        return SAFE
    assert len(said) == 1, said
    level, message = said[0]
    if "lies outside the project and the command names nothing of the project" in message:
        assert level == "info" and "cannot be told" in message, said
        return INFO
    return OPEN if "closed neither by the argument list nor by second_opinion.protect" in message else CANNOT


# The table: the command, its files and links, protect, the answer (the brief's five, the review's six, D3's two,
# and the T1 rows)
TABLE = [
    # the brief's five forms
    ([PY, "tools/review.py"], ["tools/review.py"], [], None, CANNOT),
    ([PY, "tools/review.py"], ["tools/review.py"], [], ["tools/**"], SAFE),
    ([PY, "-m", "tools.review"], ["tools/review.py"], [], None, CANNOT),
    ([PY, "-m", "tools.review"], ["tools/review.py"], [], ["tools/**"], CANNOT),  # an interpreter's module
    ([PY, "-m", "tools.review", "tools/conf.toml"], ["tools/conf.toml"], [], ["tools/**"], CANNOT),  # and a file
    (["tools/review"], ["tools/review"], [], None, CANNOT),  # the floor closes the file, not its directory
    (["tools/review"], ["tools/review"], [], ["tools/**"], CANNOT),  # a program Headrace does not know (M1, 3rd)
    (["OUTSIDE"], [], [], None, INFO),  # an absolute path outside, no interpreter, no project path (M2)
    (["OUTSIDE", "--strict"], [], [], None, INFO),
    (["../rev", "--strict"], [], [], None, INFO),  # a relative first element that leaves the project (L3)
    ([PY, "-I", "OUTSIDE"], [], [], None, CANNOT),  # an interpreter given nothing of the project
    # the review's six
    ([PY, "."], ["__main__.py"], [], None, "whole"),
    (["venv/bin/python", "tools/review.py"], ["venv/bin/python", "tools/review.py"], [], ["venv/**"], CANNOT),
    ([PY, "-Im", "tools.review"], ["tools/review.py"], [], None, CANNOT),
    ([PY, "-m", "reviewer"], ["src/reviewer/__main__.py"], [], None, CANNOT),
    (["/usr/bin/python3", "--script=tools/review.py"], ["tools/review.py"], [], None, CANNOT),
    ([PY, "-c", "import review"], ["review.py"], [], None, CANNOT),
    # D3's two: a file the floor names in a directory that stays open, and an outside program given a project file
    ([PY, "-I", "tools/opinion/run.py"], ["tools/opinion/run.py"], [], None, CANNOT),
    (["OUTSIDE", "--config", "conf/review.toml"], ["conf/review.toml"], [], None, CANNOT),
    (["OUTSIDE", "--config", "conf/review.toml"], ["conf/review.toml"], [], ["conf/**"], CANNOT),  # unknown
    # the rest of T1
    ([PY, "-I", "tools"], ["tools/__main__.py"], [], None, SAFE),  # a named directory is closed whole
    ([PY, "bin/review.py"], ["impl/review.py"], [("bin/review.py", "../impl/review.py")], None, CANNOT),
    ([PY, "t2/review.py"], ["tools/review.py"], [("t2", "tools")], ["t2/**"], SAFE),  # every name of tools
    ([PY, "review.py"], ["review.py"], [], ["*.py"], CANNOT),  # the root is never closed whole by a glob of files
    # a NAME=value element is never known harmless, even when the floor closes its value (round 6's M1)
    (["env", "PYTHONPATH=lib", PY, "tools/review.py"], ["tools/review.py", "lib/x.py"], [], ["tools/**"], CANNOT),
    ([PY, "-I", "-c", "exec(open('tools/review.py').read())"], ["tools/review.py"], [], None, CANNOT),
    (["/bin/sh", "-c", "python3 tools/review.py"], ["tools/review.py"], [], ["tools/**"], CANNOT),
]


def _command(command, tmp_path):
    outside = tmp_path / "elsewhere" / "review"
    _executable(outside)
    _executable(tmp_path / "rev")
    return [str(outside) if item == "OUTSIDE" else item for item in command]


@pytest.mark.parametrize("command, files, links, protect, answer", TABLE)
@pytest.mark.parametrize("required", [False, True])
def test_the_table_of_command_forms(tmp_path, command, files, links, protect, answer, required):
    section = {"command": _command(command, tmp_path), "required": required,
               **({"protect": protect} if protect else {})}
    root = _project(tmp_path, section, files, links)
    said = _said(root)
    if answer == "whole":
        assert [level for level, _ in said] == ["info"] and "the project directory itself" in said[0][1], said
        return
    assert _answer(said) == answer, said
    if answer == CANNOT:
        assert [level for level, _ in said] == ["warning"], said  # never an error, required or not


def test_a_file_the_floor_names_with_required_is_a_warning_and_exit_0(tmp_path):
    root = _project(tmp_path, {"command": [PY, "-I", "tools/opinion/run.py"], "required": True},
                    ["tools/opinion/run.py"])
    code, out = cli(root, "rules", "check")
    assert "warning: second_opinion: the command names tools/opinion/run.py" in out, out
    assert "('tools/opinion/**')" in out and code == 0, out


def test_a_file_the_search_path_finds_inside_the_project_is_open_and_an_error_with_required(tmp_path, monkeypatch):
    root = _project(tmp_path, {"command": ["review-tool"], "required": True})
    _executable(root / "bin" / "review-tool")
    monkeypatch.setenv("PATH", str(root / "bin"))
    said = _said(root)
    assert _answer(said) == OPEN and said[0][0] == "error", said
    assert "a required opinion that an agent can replace decides nothing" in said[0][1]
    assert cli(root, "rules", "check")[0] == 1
    rules = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    rules["second_opinion"]["protect"] = ["bin/**"]
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
    assert _answer(_said(root)) == CANNOT  # closed now, and a program Headrace does not know (the third look's M1)


def test_the_line_is_given_whether_or_not_the_host_enabled_external_commands(tmp_path, monkeypatch):
    root = _project(tmp_path, {"command": [PY, "tools/review.py"]}, ["tools/review.py"])
    before = _said(root)
    monkeypatch.setenv("HEADRACE_EXTERNAL_COMMANDS", consent(root))
    assert _said(root) == before and _answer(before) == CANNOT


def test_an_unusable_command_or_no_opinion_says_nothing(tmp_path):
    assert _said(_project(tmp_path, {"command": "tools/review.py", "required": True}, ["tools/review.py"])) == []
    root = tmp_path / "plain"
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text("size:\n  max_file_lines: 400\n", encoding="utf-8")
    assert _said(root) == []


@pytest.mark.parametrize("protect", [["tools/*.py"], ["tools/*"], ["tools/review.py"], ["tools/**", "!tools/x/**"],
                                     ["tools/**", "!**/docs"], ["other/**"]])
def test_protect_that_does_not_close_the_directory_whole_leaves_the_line(tmp_path, protect):
    root = _project(tmp_path, {"command": [PY, "-I", "tools/review.py"], "protect": protect}, ["tools/review.py"])
    assert _answer(_said(root)) == CANNOT, protect


@pytest.mark.parametrize("protect", [["tools"], ["tools/**"], ["**"], ["**/tools/**"], ["tools/**", "!other/**"]])
def test_protect_that_closes_the_directory_whole_silences_it(tmp_path, protect):
    root = _project(tmp_path, {"command": [PY, "-I", "tools/review.py"], "protect": protect}, ["tools/review.py"])
    assert _said(root) == [], protect


# ---------- the property: an interpreter given a project file by any spelling is never established safe ----------

def _file_spellings(root):
    other = root.parent / root.name.upper() / "tools" / "review.py"
    found = ["tools/review.py", "./tools/review.py", "src/../tools/review.py", f"../{root.name}/tools/review.py",
             str(root / "tools" / "review.py"), "t2/review.py", "--script=tools/review.py", "-mtools.review"]
    return found + ([str(other)] if os.path.exists(other) else [])


@pytest.mark.parametrize("interpreter", ["python3", "/usr/bin/python3", "node", "ruby", "env", "bash", "python3.12"])
def test_an_interpreter_given_a_project_file_by_any_spelling_is_never_established_safe(tmp_path, interpreter):
    count = len(_file_spellings(_project(tmp_path / "probe", {"command": [PY]}, ["tools/review.py"])))
    for index in range(count):
        root = _project(tmp_path / f"case{index}", {"command": [PY]}, ["tools/review.py"], [("t2", "tools")])
        spelled = _file_spellings(root)[index]
        rules = {"second_opinion": {"name": "reviewer", "command": [interpreter, "-I", spelled], "required": True}}
        (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
        assert _answer(_said(root)) != SAFE, (interpreter, spelled)


# ---------- the second look's M2 and L3: a program outside, naming nothing of the project, is never silence ----------

@pytest.mark.parametrize("required", [False, True])
@pytest.mark.parametrize("arguments", [[], ["-c", "import review"], ["-m", "review"], ["--strict"]])
def test_an_unknown_program_on_the_search_path_naming_nothing_gets_the_info_line(tmp_path, monkeypatch, required,
                                                                                  arguments):
    """judge: a program Headrace does not know, outside the project (the second look's run used an interpreter under
    another name): its own options are none Headrace reads, so it gets the info line, never silence"""
    _executable(tmp_path / "bin" / "judge")
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    root = _project(tmp_path, {"command": ["judge", *arguments], "required": required}, ["review.py"])
    assert _answer(_said(root)) == INFO
    code, out = cli(root, "rules", "check")
    assert "info: second_opinion: judge lies outside the project" in out and code == 0, out


def test_a_bare_name_found_nowhere_is_cannot_tell(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    root = _project(tmp_path, {"command": ["no-such-judge", "--strict"]})
    assert _answer(_said(root)) == CANNOT


def test_the_same_program_by_its_absolute_relative_and_bare_names_gets_the_same_answer(tmp_path, monkeypatch):
    _executable(tmp_path / "rev")
    monkeypatch.setenv("PATH", str(tmp_path))
    answers = set()
    for index, first in enumerate([str(tmp_path / "rev"), "../rev", "rev"]):
        root = _project(tmp_path / f"case{index}", {"command": [first, "--strict"]})
        _executable(root.parent / "rev")  # what ../rev names from this project
        answers.add(_answer(_said(root)))
    assert answers == {INFO}, answers


# ---------- the second look's L1: each interpreter's own code options, a table, not a pattern over letters ----------

def _closed_tools_line(tmp_path, command):
    root = _project(tmp_path, {"command": command, "required": True, "protect": ["tools/**"]},
                    ["tools/review.py", "tools/review.js", "tools/setup.js"])
    return _answer(_said(root))


@pytest.mark.parametrize("option", ["-Werror", "-Wignore", "-Wdefault", "-Xdev", "-Xfrozen_modules=off",
                                    "-Xtracemalloc", "-Ximporttime", "-E", "-OO", "-u", "-B"])
def test_a_python_option_that_gives_no_code_leaves_the_command_established(tmp_path, option):
    assert _closed_tools_line(tmp_path, [PY, "-I", option, "tools/review.py"]) == SAFE, option


@pytest.mark.parametrize("command", [
    [PY, "-c", "print()"], [PY, "-I", "-c", "print()"], [PY, "-Ic", "print()"], [PY, "-m", "tools.review"],
    [PY, "-mtools.review"], [PY, "-Im", "tools.review"], [PY, "-"],
    ["node", "-e", "1"], ["node", "-p", "1"], ["node", "--eval", "1"], ["node", "--print=1"],
    ["node", "--require", "tools/setup.js", "tools/review.js"], ["node", "-r", "x", "tools/review.js"],
    ["ruby", "-e", "1"], ["perl", "-e", "1"], ["perl", "-E", "1"], ["php", "-r", "1;"],
    ["/bin/sh", "-c", "python3 tools/review.py"], ["bash", "-ec", "true"],
    ["env", "PYTHONPATH=lib", "python3", "-c", "1"], ["node.exe", "-e", "1"],
    # the wrappers read through: the inner interpreter's code option, beside a project file closed whole
    ["env", "PYTHONPATH=lib", "python3", "-c", "import x", "tools/review.py"],
    ["nice", "-n", "5", "python3", "-m", "tools.review", "tools/review.py"],
    ["timeout", "30s", "node", "--eval", "1", "tools/review.js"],
])
def test_an_interpreter_s_own_code_option_is_cannot_tell(tmp_path, command):
    assert _closed_tools_line(tmp_path, command) == CANNOT, command


@pytest.mark.parametrize("command", [
    ["node", "--inspect", "tools/review.js"], ["node", "--no-warnings", "tools/review.js"],
    ["ruby", "-w", "tools/review.py"], ["perl", "-w", "tools/review.py"], ["php", "-l", "tools/review.py"],
    ["bash", "-e", "tools/review.py"], ["env", "-i", "python3", "-I", "-Werror", "tools/review.py"],
    ["powershell", "-File", "tools/review.py"], ["cmd", "/q", "tools/review.py"],
])
def test_an_option_that_is_no_code_for_that_interpreter_gives_no_code(command):
    """the code options are read per program (the second look's L1); where a program loads from is
    test_second_opinion_loads_from's"""
    from headrace.core_second_opinion_closed import gives_code
    assert gives_code(command) is False, command


@pytest.mark.parametrize("command", [["powershell", "-COMMAND", "x"], ["pwsh", "-Command", "x"], ["cmd", "/C", "x"],
                                     ["powershell", "-EncodedCommand", "x"]])
def test_powershell_and_cmd_options_are_read_in_any_case(command):
    """r-17: the table says, per program, whether its options are compared in any case"""
    from headrace.core_second_opinion_closed import gives_code
    assert gives_code(command) is True, command


@pytest.mark.parametrize("command", [["python3", "-C", "x"], ["node", "-E", "1"]])
def test_other_programs_options_are_read_in_their_case(command):
    from headrace.core_second_opinion_closed import gives_code
    assert gives_code(command) is False, command


# ---------- the second look's L4: the reviewer's mutants r-12 to r-15 ----------

@pytest.mark.parametrize("name, known", [("node.exe", True), ("Python3", True), ("PYTHON3.12.EXE", True),
                                         ("bin\\Node.exe", True), ("/usr/bin/Ruby", True), ("judge", False),
                                         ("python-judge", False)])
def test_an_interpreter_is_known_by_its_file_name_in_any_case_without_an_ending_or_a_version(name, known):
    """r-12 (the .exe ending) and r-15 (the case)"""
    from headrace.core_second_opinion_closed import is_interpreter
    assert is_interpreter(name) is known


@pytest.mark.parametrize("first", ["node.exe", "Node", "NODE.EXE"])
def test_a_spelling_of_an_interpreter_given_its_code_option_is_cannot_tell(tmp_path, first):
    assert _closed_tools_line(tmp_path, [first, "--require", "tools/setup.js", "tools/review.js"]) == CANNOT

