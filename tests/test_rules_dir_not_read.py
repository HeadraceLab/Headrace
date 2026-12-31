"""A rules directory that nobody reads (the designer's reply of 2026-12-09, section 4): "a hidden directory at the
project root, other than the one the tool reads, that holds a file that looks like this tool's rules" ("a rules.yaml
whose top-level keys include at least two keys the table knows ..., or an enforcement.json of the shape of the
table's") is said "as a note in every result, by the one road the 'not read' facts already travel ... and as a
warning in rules check", in his sentence: `<directory>/rules.yaml looks like rules for this tool, but the directory it
reads is <directory it reads>: nothing in <directory> was read`. "A project with a single rules directory, the one it
reads, sees nothing."

The lead's rulings of 2026-12-10 (brief w61 and his answers to the builder): the entries directly in the project root
whose name begins with `.` and that are directories, a link not followed, other than `.git`, the tool's own directory
and the directory of a --config file; a file that is a link, too large, unreadable, not UTF-8 or not a mapping does not
look like rules and gives nothing; an enforcement.json is a JSON object with at least two keys the enforcement table
knows, counted at the top level and directly under a top-level key the table knows whose value is a mapping; one note
per directory, sorted by name, naming rules.yaml when it qualifies; in rules check a warning whose `file` is the found
file; nothing in the MCP server's instructions or in init. enforcement_status gives the warning in rules_problems, as
it gives every warning of rules check (the lead's correction of his ruling 4, 2026-12-10).

The directories of the tests are invented names (`.othertool`, `.earlier`): the code knows no name."""
import json
import os
import sys

import pytest

from conformance.entry_calls import cli, cli_json, git_staged, instructions, tool
from headrace import Headrace
from headrace.cli_rules import lint_rules


def said(directory: str, file: str = "rules.yaml", reads: str = ".headrace") -> str:
    return (f"{directory}/{file} looks like rules for this tool, but the directory it reads is {reads}: nothing in "
            f"{directory} was read")


NOTE = said(".othertool")
# Two keys of the table at the top level of a rules file, and one
TWO_KEYS = "layers: []\nsize:\n  max_file_lines: 10\n"
ONE_KEY = "size:\n  max_file_lines: 10\n"
OWN_RULES = "size:\n  max_file_lines: 300\n"
# A setting not read of the project's own rules: the road's witness (config_not_read)
# A setting not read whose fallback checks as much (a key that loosens would be a refusal: design K1, line A1)
WITNESS = "naming.ignore should be a string or a list of strings, ignored"
CODE = "x = 1\n" * 15


def _project(root, own: str = OWN_RULES, others=None):
    """A Python project whose rules are .headrace/rules.yaml (own; None: none), with others: {relative path: text}"""
    if own is not None:
        (root / ".headrace").mkdir(parents=True)
        (root / ".headrace" / "rules.yaml").write_text(own, encoding="utf-8")
    root.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src").mkdir()
    for name in ("src/one.py", "src/other.py"):
        (root / name).write_text("x = 1\n", encoding="utf-8")
    for name, text in (others or {}).items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    return root


def _notes(root, config=None):
    return [note for note in Headrace(str(root), config_path=config).check_file("src/other.py").skipped_checks
            if "looks like rules for this tool" in note]


def _count(output, words: str) -> int:
    return (output if isinstance(output, str) else json.dumps(output)).count(words)


# ---------- the note in every result, by the one road ----------

CLI_RUNS = [("check", "src/other.py"), ("check", "src"), ("check", "."), ("check", "src", "--format", "json"),
            ("check", "src/other.py", "--format", "json"), ("check", "src", "--format", "markdown"),
            ("check", "src", "--format", "sarif"), ("report",), ("report", "--format", "json"),
            ("report", "--format", "markdown"), ("report", "--format", "html"), ("baseline",)]
TOOL_CALLS = [("check_file", {"file_path": "src/other.py"}), ("check_new_code", {"file_path": "src/new.py", "code": CODE}),
              ("pre_flight_check", {"file_path": "src/new.py", "code": CODE}), ("check_project", {}),
              ("check_project", {"detail": "full"}), ("enforcement_check", {"file_path": "src/new.py", "content": CODE}),
              ("safe_write", {"file_path": "src/written.py", "content": CODE}),
              ("check_naming", {"code": CODE, "file_path": "src/other.py"}), ("suggest_refactoring", {}),
              ("analyze_architecture", {}), ("scan_project", {}), ("dependency_report", {}), ("generate_rules", {})]


@pytest.fixture(scope="module")
def road(tmp_path_factory):
    """A project with a setting not read of its own rules (the witness) and a second hidden directory whose rules.yaml
    looks like rules"""
    return _project(tmp_path_factory.mktemp("road") / "p", "naming:\n  ignore: 5\n",
                    {".othertool/rules.yaml": TWO_KEYS})


@pytest.mark.parametrize("argv", CLI_RUNS, ids=" ".join)
def test_every_command_and_format_gives_the_note_wherever_it_gives_a_setting_not_read(road, argv):
    _, output = cli(road, *argv)
    assert _count(output, NOTE) == _count(output, WITNESS), output
    if argv[0] in ("check", "report"):
        assert _count(output, NOTE) >= 1, output


@pytest.mark.parametrize("name, arguments", TOOL_CALLS, ids=[f"{name} {arguments.get('detail', '')}".strip()
                                                              for name, arguments in TOOL_CALLS])
def test_every_mcp_tool_gives_the_note_wherever_it_gives_a_setting_not_read(road, name, arguments):
    answer = tool(road, name, arguments)
    assert _count(answer, NOTE) == _count(answer, WITNESS), answer


@pytest.mark.parametrize("name", ["check_file", "check_new_code", "pre_flight_check", "check_project",
                                  "enforcement_check", "safe_write", "check_naming", "suggest_refactoring",
                                  "analyze_architecture"])
def test_each_mcp_tool_that_returns_a_result_says_it(road, name):
    arguments = dict(TOOL_CALLS)[name]
    assert _count(tool(road, name, arguments), NOTE) >= 1


def test_the_api_s_check_file_says_it_once(tmp_path):
    root = _project(tmp_path / "p", others={".othertool/rules.yaml": TWO_KEYS})
    assert _notes(root) == [NOTE]
    assert Headrace(str(root)).not_read_notes.count(NOTE) == 1


def test_pre_commit_says_it_once_in_a_skipped_line(tmp_path):
    root = _project(tmp_path / "p", others={".othertool/rules.yaml": TWO_KEYS})
    git_staged(root, "src/one.py", "src/other.py")
    _, output = cli(root, "pre-commit", "--staged")
    assert [line for line in output.splitlines() if NOTE in line] == [f"Skipped: {NOTE}"], output


# ---------- the warning in rules check ----------

def test_rules_check_gives_it_as_a_warning_in_text_and_json_with_the_exit_status_of_a_warning(tmp_path):
    root = _project(tmp_path / "p", others={".othertool/rules.yaml": TWO_KEYS})
    code, output = cli(root, "rules", "check")
    assert code == 0, output
    assert [line for line in output.splitlines() if NOTE in line] == [f"warning: {NOTE}"], output
    found = [f for f in cli_json(root, "rules", "check", "--format", "json") if NOTE in f["message"]]
    assert found == [{"level": "warning", "message": NOTE, "file": ".othertool/rules.yaml"}], found


def test_rules_check_names_the_enforcement_file_when_it_is_the_one_that_looks_like(tmp_path):
    root = _project(tmp_path / "p", others={".othertool/enforcement.json": '{"enforcement": {"enabled": true}}'})
    found = [f for f in lint_rules(root) if "looks like rules" in f["message"]]
    assert found == [{"level": "warning", "message": said(".othertool", "enforcement.json"),
                      "file": ".othertool/enforcement.json"}], found


# ---------- what looks like rules ----------

@pytest.mark.parametrize("text, noted", [(ONE_KEY, False), (TWO_KEYS, True), ("version: 1\nscope: [src]\n", True),
                                         ("layers: []\nbogus: 1\n", False), ("x-one: 1\nx-two: 2\n", False)],
                         ids=["one known key", "two known keys", "two others", "one known and one unknown",
                              "own keys"])
def test_a_rules_yaml_looks_like_rules_with_at_least_two_known_top_level_keys(tmp_path, text, noted):
    root = _project(tmp_path / "p", others={".othertool/rules.yaml": text})
    assert _notes(root) == ([NOTE] if noted else [])


@pytest.mark.parametrize("value, noted", [
    ({"enforcement": {"enabled": True}}, True), ({"enforcement": {"enabled": True, "rules": []}}, True),
    ({"enforcement": {}, "safe_write": {}}, True), ({"safe_write": {"allow_extensions": [".x"]}}, True),
    ({}, False), ({"enforcement": {}}, False), ({"enforcement": True}, False), ({"enforcement": {"other": 1}}, False),
    ({"name": "x", "version": "1"}, False), ({"other": {"enabled": True, "rules": []}}, False)],
    ids=["enforcement with one key", "enforcement with two keys", "two top-level keys", "safe_write with one key",
         "empty", "empty enforcement", "enforcement not a mapping", "an unknown key under enforcement", "a stranger's",
         "known keys under an unknown key"])
def test_an_enforcement_json_of_the_table_s_shape_looks_like_rules(tmp_path, value, noted):
    root = _project(tmp_path / "p", others={".othertool/enforcement.json": json.dumps(value)})
    assert _notes(root) == ([said(".othertool", "enforcement.json")] if noted else [])


def test_both_files_in_one_directory_give_one_note_naming_the_rules_file(tmp_path):
    root = _project(tmp_path / "p", others={".othertool/rules.yaml": TWO_KEYS,
                                            ".othertool/enforcement.json": '{"enforcement": {"enabled": true}}'})
    assert _notes(root) == [NOTE]


def test_an_enforcement_json_beside_a_rules_yaml_that_does_not_look_like_is_named(tmp_path):
    root = _project(tmp_path / "p", others={".othertool/rules.yaml": ONE_KEY,
                                            ".othertool/enforcement.json": '{"enforcement": {"enabled": true}}'})
    assert _notes(root) == [said(".othertool", "enforcement.json")]


def test_two_such_directories_give_two_notes_sorted_by_name(tmp_path):
    root = _project(tmp_path / "p", others={".zzz/rules.yaml": TWO_KEYS, ".earlier/rules.yaml": TWO_KEYS})
    assert _notes(root) == [said(".earlier"), said(".zzz")]
    assert [f["message"] for f in lint_rules(root) if "looks like rules" in f["message"]] == [said(".earlier"),
                                                                                               said(".zzz")]


def test_a_project_without_rules_of_its_own_is_told_too(tmp_path):
    root = _project(tmp_path / "p", own=None, others={".earlier/rules.yaml": TWO_KEYS})
    assert _notes(root) == [said(".earlier")]


# ---------- what gives nothing, and never an error ----------

def _quiet_cases():
    cases = {
        "git": {".git/rules.yaml": TWO_KEYS},
        "not hidden": {"othertool/rules.yaml": TWO_KEYS},
        "nested": {".othertool/deeper/rules.yaml": TWO_KEYS},
        "other name": {".othertool/rules.yml": TWO_KEYS},
        "malformed yaml": {".othertool/rules.yaml": "layers: [\nsize: {"},
        "malformed json": {".othertool/enforcement.json": '{"enforcement": {"enabled": tr'},
        "not a mapping": {".othertool/rules.yaml": "- layers\n- size\n"},
        "json not an object": {".othertool/enforcement.json": '[{"enforcement": {"enabled": true}}]'},
        "not utf-8": {".othertool/rules.yaml": b"layers: []\nsize: {}\n# \xff\xfe\n"},
        "too large": {".othertool/rules.yaml": TWO_KEYS + "# " + "x" * (1 << 20) + "\n"},
        "empty": {".othertool/rules.yaml": ""},
    }
    return cases


@pytest.mark.parametrize("case", list(_quiet_cases()))
def test_nothing_and_no_error_for(tmp_path, case):
    root = _project(tmp_path / "p", others=_quiet_cases()[case])
    assert _notes(root) == []
    assert not [f for f in lint_rules(root) if "othertool" in f["message"] or "looks like" in f["message"]]


def test_a_hidden_file_gives_nothing(tmp_path):
    root = _project(tmp_path / "p")
    (root / ".othertool").write_text(TWO_KEYS, encoding="utf-8")
    assert _notes(root) == []


@pytest.mark.skipif(not hasattr(os, "symlink") or sys.platform == "win32", reason="symbolic links")
def test_a_link_to_a_directory_is_not_followed(tmp_path):
    root = _project(tmp_path / "p", others={"kept/rules.yaml": TWO_KEYS})
    os.symlink(root / "kept", root / ".othertool")
    assert _notes(root) == []


@pytest.mark.skipif(not hasattr(os, "symlink") or sys.platform == "win32", reason="symbolic links")
def test_a_rules_file_that_is_a_link_gives_nothing(tmp_path):
    root = _project(tmp_path / "p", others={"kept.yaml": TWO_KEYS})
    (root / ".othertool").mkdir()
    os.symlink(root / "kept.yaml", root / ".othertool" / "rules.yaml")
    assert _notes(root) == []


@pytest.mark.skipif(sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="file modes (and root reads every file)")
@pytest.mark.parametrize("what", ["file", "directory"])
def test_an_unreadable_file_or_directory_gives_nothing_and_no_error(tmp_path, what):
    root = _project(tmp_path / "p", others={".othertool/rules.yaml": TWO_KEYS})
    target = root / ".othertool" / "rules.yaml" if what == "file" else root / ".othertool"
    target.chmod(0)
    try:
        assert _notes(root) == []
        assert not [f for f in lint_rules(root) if "othertool" in f["message"]]
    finally:
        target.chmod(0o755)


# ---------- the directory it reads ----------

def test_the_directory_a_config_file_lies_in_is_the_one_read_and_gives_no_note(tmp_path):
    root = _project(tmp_path / "p", others={".othertool/rules.yaml": TWO_KEYS, ".earlier/rules.yaml": TWO_KEYS})
    config = str(root / ".othertool" / "rules.yaml")
    assert _notes(root, config) == [said(".earlier", reads=".othertool")]


def test_a_config_file_elsewhere_in_the_project_is_named_by_its_project_relative_directory(tmp_path):
    root = _project(tmp_path / "p", others={"config/team/rules.yaml": OWN_RULES, ".earlier/rules.yaml": TWO_KEYS})
    assert _notes(root, str(root / "config" / "team" / "rules.yaml")) == [said(".earlier", reads="config/team")]


def test_a_config_file_outside_the_project_is_named_without_a_path_of_the_machine(tmp_path):
    root = _project(tmp_path / "p", others={".earlier/rules.yaml": TWO_KEYS})
    (tmp_path / "shared").mkdir()
    (tmp_path / "shared" / "rules.yaml").write_text(OWN_RULES, encoding="utf-8")
    notes = _notes(root, str(tmp_path / "shared" / "rules.yaml"))
    assert notes == [said(".earlier", reads="the directory of the rules file")]
    assert str(tmp_path) not in str(notes)


# ---------- a project with the one rules directory sees nothing ----------

def _outputs(root):
    outputs = {}
    for argv in (("check", "src/other.py"), ("check", "src", "--format", "json"), ("rules", "check"),
                 ("rules", "check", "--format", "json")):
        outputs[argv] = cli(root, *argv)
    for name, arguments in (("check_file", {"file_path": "src/other.py"}), ("enforcement_status", {}),
                            ("check_new_code", {"file_path": "src/new.py", "code": CODE})):
        outputs[name] = tool(root, name, arguments)
    outputs["instructions"] = instructions(root)
    return outputs


def _added(root, others):
    for name, text in others.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")


def test_a_hidden_directory_that_does_not_look_like_rules_changes_no_output(tmp_path):
    root = _project(tmp_path / "p")
    _outputs(root)  # the caches made
    before = _outputs(root)
    _added(root, {".othertool/rules.yaml": ONE_KEY, ".venv/x.txt": "x", ".othertool/enforcement.json": "{}"})
    assert _outputs(root) == before


def test_not_in_the_instructions(tmp_path):
    root = _project(tmp_path / "p")
    instructions(root)
    before = instructions(root)
    _added(root, {".othertool/rules.yaml": TWO_KEYS})
    assert instructions(root) == before
    assert _notes(root) == [NOTE]  # while the results say it


def test_enforcement_status_gives_it_in_rules_problems_as_rules_check_json_gives_it(tmp_path):
    """enforcement_status carries every error and warning of rules check in rules_problems, as rules check --format
    json gives them (docs/API.md; the designer's answer 11: absence means none): this warning too (the lead's
    correction of ruling 4, 2026-12-10)"""
    root = _project(tmp_path / "p", others={".othertool/rules.yaml": TWO_KEYS})
    problems = tool(root, "enforcement_status", {})["rules_problems"]
    expected = [f for f in cli_json(root, "rules", "check", "--format", "json") if f["level"] in ("error", "warning")]
    assert problems == expected
    assert {"level": "warning", "message": NOTE, "file": ".othertool/rules.yaml"} in problems


def test_a_project_with_the_one_rules_directory_has_no_rules_problems_from_it(tmp_path):
    root = _project(tmp_path / "p", others={".othertool/rules.yaml": ONE_KEY})
    assert "rules_problems" not in tool(root, "enforcement_status", {})


def test_not_in_init(tmp_path):
    plain = _project(tmp_path / "p", own=None)
    beside = _project(tmp_path / "q", own=None, others={".othertool/rules.yaml": TWO_KEYS})
    first, second = cli(plain, "init"), cli(beside, "init")
    assert NOTE not in second[1]
    assert second == (first[0], first[1].replace(str(plain), str(beside)))


def test_the_root_is_listed_once_per_load_of_the_rules(tmp_path, monkeypatch):
    from headrace import unsearchable
    root = _project(tmp_path / "p", others={".othertool/rules.yaml": TWO_KEYS})
    listed = []
    real = unsearchable.listing
    monkeypatch.setattr(unsearchable, "listing", lambda directory, base=None: (listed.append(str(directory)),
                                                                                real(directory, base))[1])
    from headrace.config import ConfigManager
    manager = ConfigManager(root)
    manager.config, manager.get_scan_config(), manager.config
    assert listed.count(str(root)) == 1, listed
    assert manager.not_read_notes == [NOTE]


@pytest.mark.parametrize("config", [False, True], ids=["its own rules", "a --config file elsewhere"])
def test_the_own_directory_under_a_name_that_differs_in_case_is_the_one_read_where_case_is_ignored(tmp_path, config):
    """On a file system that ignores case (macOS, Windows), .Headrace is the tool's own directory, and gives no note,
    also when --config names a file elsewhere; where case counts, it is another directory, which nobody reads"""
    root = _project(tmp_path / "p", own=None, others={".Headrace/rules.yaml": TWO_KEYS, "config/rules.yaml": OWN_RULES})
    same = (root / ".headrace" / "rules.yaml").exists()
    notes = _notes(root, str(root / "config" / "rules.yaml") if config else None)
    assert notes == ([] if same else [said(".Headrace", reads="config" if config else ".headrace")])


@pytest.mark.parametrize("name", [".git", ".GIT"])
def test_git_s_directory_is_never_looked_at(tmp_path, name):
    root = _project(tmp_path / "p", others={f"{name}/rules.yaml": TWO_KEYS})
    git_is_it = (root / ".git" / "rules.yaml").exists()
    assert _notes(root) == ([] if git_is_it else [said(name)])


@pytest.mark.parametrize("config", [False, True], ids=["its own rules", "a --config file elsewhere"])
def test_the_tool_s_own_directory_never_gives_a_note(tmp_path, config):
    root = _project(tmp_path / "p", own=TWO_KEYS, others={"config/team/rules.yaml": OWN_RULES})
    assert _notes(root, str(root / "config" / "team" / "rules.yaml") if config else None) == []


HOSTILE = {"a line feed": ".a\nb", "a carriage return": ".a\rb", "a tab": ".a\tb",
           "the sentence's words": ".x looks like rules for this tool, but",
           "a colon and the sentence's end": ".c: nothing in .d", "the whole sentence's middle":
           ".e/rules.yaml looks like rules for this tool, but the directory it reads is .headrace: nothing in .e"}


@pytest.mark.skipif(sys.platform == "win32", reason="these names are not names on Windows")
@pytest.mark.parametrize("name", list(HOSTILE.values()), ids=list(HOSTILE))
def test_a_hostile_name_gives_one_warning_never_an_error_with_its_file_and_one_note(tmp_path, name):
    """Recognising the sentence in rules check does not depend on the characters of the directory's name (the
    independent look's HIGH on 1100c6f4: a line feed made it an error, exit 1)"""
    if "/" in name:  # a name cannot hold a slash: the sentence's middle without it
        name = name.replace("/", " ")
    root = _project(tmp_path / "p", others={f"{name}/rules.yaml": TWO_KEYS})
    assert _notes(root) == [said(name)]
    found = [f for f in lint_rules(root) if "looks like rules for this tool" in f["message"]]
    assert found == [{"level": "warning", "message": said(name), "file": f"{name}/rules.yaml"}], found
    code, output = cli(root, "rules", "check")
    assert code == 0, output
    lines = [line for line in output.splitlines() if "looks like rules for this tool" in line]
    assert len(lines) == 1 and lines[0].startswith("warning: "), output
    _, checked = cli(root, "check", "src/other.py")
    assert len([line for line in checked.splitlines() if "looks like rules for this tool" in line]) == 1, checked


# ---------- the limit of a rules file, a byte order mark, HEADRACE_CONFIG (the look's r04, r03, its LOW 3) ----------

LIMIT = 1 << 20  # the limit of a rules file (safe_io.MAX_CONFIG_BYTES)


def test_a_rules_yaml_of_a_few_kilobytes_whose_second_key_comes_late_looks_like_rules(tmp_path):
    text = "layers: []\n" + "# a long comment line of the project's own, kept by the file\n" * 100 + "size: {}\n"
    assert len(text.encode()) > 4096
    root = _project(tmp_path / "p", others={".othertool/rules.yaml": text})
    assert _notes(root) == [NOTE]


@pytest.mark.parametrize("size, noted", [(LIMIT, True), (LIMIT + 1, False)], ids=["at the limit", "one byte over"])
def test_the_limit_of_a_rules_file_on_its_two_sides(tmp_path, size, noted):
    head = TWO_KEYS + "# "
    text = head + "x" * (size - len(head) - 1) + "\n"
    assert len(text.encode()) == size
    root = _project(tmp_path / "p", others={".othertool/rules.yaml": text})
    assert _notes(root) == ([NOTE] if noted else [])


def test_the_loader_s_limit_is_the_same(tmp_path):
    """The real rules file at the same sizes: at the limit it loads, one byte over it cannot be read"""
    from headrace.config import ConfigManager
    for size, loads in ((LIMIT, True), (LIMIT + 1, False)):
        root = tmp_path / str(size)
        text = TWO_KEYS + "# " + "x" * (size - len(TWO_KEYS) - 3) + "\n"
        _project(root, own=text)
        manager = ConfigManager(root)
        manager.config
        assert (manager.loaded_from is not None) is loads


@pytest.mark.parametrize("file, text, said_file", [
    ("rules.yaml", "﻿" + TWO_KEYS, "rules.yaml"),
    ("enforcement.json", "﻿" + '{"enforcement": {"enabled": true}}', "enforcement.json")],
    ids=["rules.yaml", "enforcement.json"])
def test_a_file_that_begins_with_a_byte_order_mark_is_read_as_the_loader_reads_one(tmp_path, file, text, said_file):
    """The loader of the real rules files reads UTF-8 with a byte order mark as without it
    (config_loaded_files.read_config_text, utf-8-sig): so does the look at another directory"""
    root = _project(tmp_path / "p", others={f".othertool/{file}": text})
    assert _notes(root) == [said(".othertool", said_file)]
    own = _project(tmp_path / "q", own=None, others={f".headrace/{file}": text})
    from headrace.config import ConfigManager
    manager = ConfigManager(own)
    if file == "rules.yaml":
        manager.config
        assert manager.loaded_from is not None  # the loader reads it too
    else:
        assert manager.get_enforcement_config() == {"enabled": True}


def test_a_rules_file_named_by_headrace_config_is_the_one_read_as_with_config(tmp_path, monkeypatch):
    from headrace import mcp_server
    root = _project(tmp_path / "p", others={".othertool/rules.yaml": TWO_KEYS, ".earlier/rules.yaml": TWO_KEYS})
    monkeypatch.setenv("HEADRACE_CONFIG", str(root / ".othertool" / "rules.yaml"))
    guard = mcp_server._guard_at(str(root))
    notes = [note for note in guard.check_file("src/other.py").skipped_checks if "looks like rules" in note]
    assert notes == [said(".earlier", reads=".othertool")]
