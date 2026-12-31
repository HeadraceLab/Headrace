"""The lists at the top of a safe_write's answer are those of the checks the write made: safe_write makes no list after the
write, but for the other name of a write through a link, of which no check in the answer speaks (the designer's answer I2 (a)
of 2026-12-25; ledger rows N-350 and N-292). The MCP answer and the Python API's have the same lines, first to last."""
import inspect
import json
import os

import pytest

import _lines_of_skipped_checks as table
from _mcp_client import INITIALIZED, Client, call, close_all, initialize
from _second_opinion_provider import Provider, consent
from headrace import Headrace, core_second_opinion_host as host
from headrace.core_scope import names_as_written
from headrace.enforcement import EnforcementLayer
from headrace.tools.enforcement_tools import SafeWriteTool
from test_heavy_neighbour import READERS
from test_name_weight import CASES
from test_php_statement_and_if_depth_said import PADDING

STOPPED = "all checks that need the code's syntax (not made: the code has a parse_error)"
OFF = "enforcement:\n  enabled: false\n"
links = pytest.mark.skipif(os.name == "nt", reason="symbolic links need a privilege on Windows")


def _project(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _tool(root, rel, code, language=None):
    return SafeWriteTool().execute_tool(Headrace(str(root), language=language), {"file_path": rel, "content": code})


def _api(root, rel, code, language=None, **named):
    return EnforcementLayer(str(root), guard=Headrace(str(root), language=language)).safe_write(rel, code, **named)


# ---------- code too heavy to walk, by a real session of the server (ledger row N-350) ----------

@pytest.fixture
def session():
    yield lambda guard, rel, code: _asked(guard, rel, code)
    close_all()


def _asked(guard, rel, code):
    client = Client(guard)
    client.send(initialize(roots=False))
    client.recv(60)
    client.send(INITIALIZED, call(2, "safe_write", {"file_path": rel, "content": code}))
    message = client.recv(60)
    while message.get("id") != 2:
        message = client.recv(60)
    return message["result"]


@pytest.mark.parametrize("enabled", [True, False], ids=["on", "off"])
@pytest.mark.parametrize("name", [*table.HEAVY, "go"])
def test_a_write_of_code_too_heavy_to_walk_is_answered(tmp_path, session, name, enabled):
    """The tool gave an error in place of the answer; with the enforcement off the file was on disk all the same. Mutant:
    a list made after the write"""
    language, rel, code = CASES["go"] if name == "go" else table.HEAVY[name]
    root = _project(tmp_path / "p", {} if enabled else {".headrace/rules.yaml": OFF})
    root.mkdir(exist_ok=True)
    result = session(Headrace(str(root), language=language), rel, code)
    answer = json.loads(result["content"][0]["text"])
    assert result.get("isError") is not True and answer["action"] == ("blocked" if enabled else "written"), answer
    assert (root / rel).exists() is not enabled
    found = answer["violations"] if enabled else answer["check"]["violations"]
    assert [v["type"] for v in found][:1] == ["parse_error"] and "code too complex" in found[0]["message"]
    assert answer["skipped_checks"] == answer["check"]["skipped_checks"] and STOPPED in answer["skipped_checks"]
    assert ("pre_check" in answer) is not enabled


def test_a_write_asks_for_no_list_after_it(tmp_path, monkeypatch):
    """One name: the answer has its check already. Mutant: a list that raises after the write"""
    def raising(self, *given):
        raise AssertionError("a list was asked for")
    monkeypatch.setattr(Headrace, "_skipped_checks_and_skips", raising)
    root = _project(tmp_path, {"src/b.py": "x = 1\n"})
    answer = _tool(root, "src/a.py", "y = 1\n")
    assert answer["action"] == "written" and answer["skipped_checks"] == answer["check"]["skipped_checks"] != []


def test_the_write_takes_no_list_from_its_caller():
    assert list(inspect.signature(EnforcementLayer.safe_write).parameters) == ["self", "file_path", "content", "force"]


# ---------- the lists are the check's (ledger row N-292) ----------

@pytest.mark.parametrize("rules, action", [("", "written"), ("size:\n  max_file_lines: 1\n  severity: error\n", "blocked")])
def test_the_mcp_answer_has_the_lines_and_records_of_the_api_s(tmp_path, rules, action):
    """The code's own cut, a PHP use past its limit, which the list worked out after the write lacked"""
    files = {"src/A.php": "<?php\nnamespace App;\nclass A {}\n", ".headrace/rules.yaml": "layers: []\n" + rules}
    code = f"<?php\nnamespace App;\nuse App\\A {PADDING};\nclass B {{}}\n"
    by_tool = _tool(_project(tmp_path / "tool", files), "src/B.php", code, "php")
    by_api = _api(_project(tmp_path / "api", files), "src/B.php", code, "php")
    assert by_tool["action"] == by_api["action"] == action
    assert by_tool["skipped_checks"] == by_api["skipped_checks"] == by_api["check"]["skipped_checks"]
    assert by_tool["skips"] == by_api["skips"] == by_api["check"]["skips"] != []


def test_the_counted_line_of_a_blocked_write_has_its_record_in_a_project_with_rust_files(tmp_path):
    """Six Rust files cut and a blocked write: the line stood at the top without its record"""
    from _cut_edges import many_files
    rules = "forbidden_patterns:\n  custom:\n    - id: no-bad\n      regex: 'BlockMe'\n      severity: error\n"
    root = _project(tmp_path, {**many_files(6), ".headrace/rules.yaml": rules})
    answer = _tool(root, "src/n.rs", "use crate::x::X;\npub struct BlockMe;\n", "rust")
    assert answer["action"] == "blocked"
    [line] = [note for note in answer["skipped_checks"] if note.startswith("dependency edges and the dependency cycles")]
    assert [record["note"] for record in answer["skips"]].count(line) == 1
    assert answer["skipped_checks"] == answer["check"]["skipped_checks"]


# ---------- a write through a link: the lines of the other name too ----------

LAYERS = "layers:\n  - name: low\n    pattern: 'low/**'\n    forbidden_dependencies: []\n"
EXEMPT_EACH = ("exemptions:\n  - pattern: 'src/**'\n    reason: the name written\n    checks: [naming]\n"
               "  - pattern: 'low/**'\n    reason: the place reached\n    checks: [naming]\n")
BLOCK_WRITTEN = ("layers:\n  - name: low\n    pattern: 'low/**'\n    forbidden_dependencies: []\n"
                 "exemptions:\n  - pattern: 'low/**'\n    reason: the place reached\n    checks: [naming]\n")


# Ten names against the naming rules: blocked where the naming check runs
BAD_NAMES = "\n".join(f"def Bad{i}Name():\n    return {i}\n" for i in range(10))


def _listed(root, name, code, language=None):
    """The lines and records of the list for the name written, its link not followed"""
    with names_as_written():
        return Headrace(str(root), language=language)._skipped_checks_and_skips(name, code)


def _linked(root, files):
    """src/a.py is a link to low/b.py"""
    _project(root, {"low/b.py": "x = 1\n", "src/c.py": "x = 1\n", **files})
    os.symlink("../low/b.py", root / "src" / "a.py")
    return root


@links
@pytest.mark.parametrize("write", [_tool, _api], ids=["mcp", "api"])
def test_a_written_link_has_the_lines_of_the_name_written_then_those_of_the_place_reached(tmp_path, write):
    root = _linked(tmp_path, {".headrace/rules.yaml": LAYERS + EXEMPT_EACH})
    answer = write(root, "src/a.py", "y = 2\n")
    written = _listed(root, "src/a.py", "y = 2\n")[0]
    reached = answer["check"]["skipped_checks"]
    assert answer["action"] == "written" and (root / "low" / "b.py").read_text(encoding="utf-8") == "y = 2\n"
    assert "naming (file exempt from this check: the name written)" in written
    assert "naming (file exempt from this check: the place reached)" in reached and reached[-1] not in written
    assert answer["skipped_checks"] == list(dict.fromkeys([*written, *reached]))


@links
@pytest.mark.parametrize("write", [_tool, _api], ids=["mcp", "api"])
def test_a_link_blocked_under_the_name_written_keeps_that_order(tmp_path, write):
    """The check of the answer is then the name written's, and the place reached was never checked: its lines follow"""
    root = _linked(tmp_path, {".headrace/rules.yaml": BLOCK_WRITTEN})
    code = BAD_NAMES
    answer = write(root, "src/a.py", code)
    assert answer["action"] == "blocked" and answer["check"]["file"] == "src/a.py", answer
    reached = Headrace(str(root)).skipped_checks("low/b.py", code)
    assert "naming (file exempt from this check: the place reached)" in reached
    assert answer["skipped_checks"] == list(dict.fromkeys([*answer["check"]["skipped_checks"], *reached]))


@links
@pytest.mark.parametrize("write", [_tool, _api], ids=["mcp", "api"])
def test_a_link_blocked_under_the_place_reached_has_the_name_written_first(tmp_path, write):
    """The name written passed; the check of the answer is the place reached's, and the other lines stand before it"""
    root = _linked(tmp_path, {".headrace/rules.yaml": LAYERS + "[test_presence]".join(EXEMPT_EACH.rsplit("[naming]", 1))})
    answer = write(root, "src/a.py", BAD_NAMES)
    assert answer["action"] == "blocked" and answer["check"]["file"] == "low/b.py", answer
    written = _listed(root, "src/a.py", BAD_NAMES)[0]
    assert "naming (file exempt from this check: the name written)" in written
    own = "test_presence (file exempt from this check: the place reached)"
    assert own in answer["check"]["skipped_checks"] and own not in written
    assert answer["skipped_checks"] == list(dict.fromkeys([*written, *answer["check"]["skipped_checks"]]))


@links
def test_the_public_list_of_a_link_is_the_place_reached_s(tmp_path):
    """docs/API.md: Headrace.skipped_checks follows the link, so it does not give the lines of the name written"""
    root = _linked(tmp_path, {".headrace/rules.yaml": LAYERS + EXEMPT_EACH})
    lines = Headrace(str(root)).skipped_checks("src/a.py", "y = 2\n")
    assert lines == Headrace(str(root)).skipped_checks("low/b.py", "y = 2\n")
    assert "naming (file exempt from this check: the place reached)" in lines


NOT_KNOWN = "second opinion of 'reviewer' (only a check of this code starts its command; whether it answers is not known here)"


@links
@pytest.mark.parametrize("write", [_tool, _api], ids=["mcp", "api"])
@pytest.mark.parametrize("code, blocked", [("y = 2\n", False), (BAD_NAMES, True)], ids=["written", "blocked"])
def test_a_link_and_a_second_opinion(tmp_path, monkeypatch, write, code, blocked):
    """Blocked under the name written, no check asked about the place reached: the line says so, last, and no program is
    started for it. In a write that takes place both names were asked, and no such line stands"""
    provider = Provider(tmp_path / "provider")
    opinion = f"second_opinion:\n  name: reviewer\n  command: {json.dumps(provider.command)}\n"
    root = _linked(tmp_path / "p", {".headrace/rules.yaml": BLOCK_WRITTEN + opinion})
    monkeypatch.setenv(host.ENV, consent(root))
    host.reset()
    answer = write(root, "src/a.py", code)
    assert answer["action"] == ("blocked" if blocked else "written"), answer
    assert [start["request"]["file"] for start in provider.starts] == ["src/a.py"] + ["low/b.py"] * (not blocked)
    assert answer["skipped_checks"].count(NOT_KNOWN) == (1 if blocked else 0)
    if blocked:
        reached = Headrace(str(root)).skipped_checks("low/b.py", code)
        assert NOT_KNOWN in reached and answer["skipped_checks"] == list(dict.fromkeys(
            [*answer["check"]["skipped_checks"], *reached]))


@links
def test_a_write_through_a_link_of_code_too_heavy_to_walk_is_answered(tmp_path):
    language, _, code = CASES["php"]
    root = _project(tmp_path, {"low/b.php": "<?php\n", "src/c.php": "<?php\n", ".headrace/rules.yaml": OFF})
    os.symlink("../low/b.php", root / "src" / "a.php")
    for answer in (_tool(root, "src/a.php", code, language), _api(root, "src/a.php", code, language, force=True)):
        assert answer["action"] == "written" and answer["skipped_checks"].count(STOPPED) == 1, answer


@links
@pytest.mark.parametrize("write", [_tool, _api], ids=["mcp", "api"])
def test_a_cut_the_name_written_still_meets_stands_once_among_its_lines(tmp_path, write):
    """The Swift module of the name written holds a file too heavy to walk; the module of the place reached holds none, so
    the check after the write does not name it. It is true of the file as it stands: not carried from the check before the
    write, but said in the list of the name written. Mutant: the carried records are chosen before that list is made"""
    files, checked, neighbour, words = READERS["swift"]
    root = _project(tmp_path, {**files, "Sources/Low/x.swift": "func work() -> Int {\n    return 1\n}\n"})
    os.remove(root / checked)
    os.symlink("../Low/x.swift", root / checked)
    code = "func work() -> Int {\n    return 2\n}\n"
    answer = write(root, checked, code, "swift")
    assert answer["action"] == "written", answer
    written = _listed(root, checked, code, "swift")[0]
    [line] = [note for note in written if words in note]
    assert line not in answer["check"]["skipped_checks"]
    assert answer["skipped_checks"].count(line) == 1 and [r["note"] for r in answer["skips"]].count(line) == 1
    assert answer["skipped_checks"] == list(dict.fromkeys([*written, *answer["check"]["skipped_checks"]]))


@links
def test_a_guard_that_gives_no_list_has_none_for_the_other_name(tmp_path):
    """A stand-in guard without the method: the answer is made of the checks alone"""
    root = _linked(tmp_path, {".headrace/rules.yaml": LAYERS + EXEMPT_EACH})
    guard = Headrace(str(root))

    class Plain:
        def __getattr__(self, name):
            if name == "_skipped_checks_and_skips":
                raise AttributeError(name)
            return getattr(guard, name)
    answer = EnforcementLayer(str(root), guard=Plain()).safe_write("src/a.py", "y = 2\n")
    assert answer["action"] == "written" and answer["skipped_checks"] == answer["check"]["skipped_checks"]
