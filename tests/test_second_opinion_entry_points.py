"""Which entry points ask a second opinion (design 1.3, D3.2, D3.5; reading R4): every verdict entry point, for every
file a check runs for, so that a file has one result at every entry point; the partial entry points and everything
that is no check start nothing. The entry points are the result table's (core_result_fields.ENTRY_POINTS), called as
the conformance suite calls them, on a host that has enabled the project by the variable."""
import json

import pytest
import yaml

from _second_opinion_provider import NOTHING, Provider, consent, consenting, without_ran
from conformance.entry_calls import cli, git_staged, tool
from conformance.result_calls import DIRECTORY as DIRECTORY_CALLS, ONE_FILE
from headrace import Headrace
from headrace import core_second_opinion_host as host
from headrace.tools.argument_rows import TOOLS
from headrace.core_result_fields import BY_NAME, DIRECTORY, FILE, PARTIAL, RESULT_PLACE, VERDICT, entry_points

FINE = "def fine_value():\n    return 1\n"
MORE = "def more_value():\n    return 2\n"
REMARK = {"severity": "warning", "message": "the stand-in has a remark", "line": 1}
TAG = "[second_opinion: reviewer]"
VERDICT_FILE = [name for name in ONE_FILE if BY_NAME[(FILE, name)].kind == VERDICT]
PARTIAL_FILE = [name for name in ONE_FILE if BY_NAME[(FILE, name)].kind == PARTIAL]


@pytest.fixture
def provider(tmp_path):
    return Provider(tmp_path / "provider").findings(REMARK)


def _project(root, provider, sources=None, **opinion):
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    rules = {"second_opinion": {"command": provider.command, "name": "reviewer", **opinion}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    for rel, text in {"src/fine.py": FINE, "src/more.py": MORE, "docs/notes.txt": "notes\n", **(sources or {})}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def enabled(tmp_path, provider, monkeypatch):
    """A project the host has enabled by the variable, as a CI job, a committer or an MCP client's configuration does"""
    root = _project(tmp_path / "p", provider)
    monkeypatch.setenv(host.ENV, consent(root))
    return root


def _asked(provider):
    return [(start["request"]["file"], start["request"]["content"]) for start in provider.starts]


# ---------- the table of entry points is the one the tests call ----------

def test_every_entry_point_of_the_result_table_is_called_here():
    assert sorted(ONE_FILE) == sorted(entry_points(FILE))
    assert sorted(DIRECTORY_CALLS) == sorted(entry_points(DIRECTORY))
    assert set(PARTIAL_FILE) == {"api.check_naming", "mcp.check_naming", "mcp.check_dependency"}
    assert all(BY_NAME[(DIRECTORY, name)].kind == VERDICT for name in DIRECTORY_CALLS)  # check_project included


# ---------- every verdict entry point of one file asks, about the content it was given ----------

@pytest.mark.parametrize("entry", VERDICT_FILE)
def test_a_verdict_entry_point_of_one_file_asks_about_its_content(entry, enabled, provider):
    output = ONE_FILE[entry](enabled, "src/fine.py", FINE)
    assert ("src/fine.py", FINE) in _asked(provider), entry
    if isinstance(output, str):  # an output for a person: the finding with its origin in the tag
        assert "the stand-in has a remark" in output and "second_opinion: reviewer" in output
        return
    result = output.get(RESULT_PLACE, output) if isinstance(output.get(RESULT_PLACE), dict) else output
    assert without_ran(result["second_opinion"]) == {"source": "reviewer", "state": "answered", "findings": 1, "decides": False}
    found = [v for v in result["violations"] if v["type"] == "second_opinion"]
    assert [(v["source"], v["message"], v["severity"], v["file"]) for v in found] == [
        ("reviewer", "the stand-in has a remark", "warning", "src/fine.py")]


@pytest.mark.parametrize("entry", ["api.check_new_code", "api.auto_check", "api.check_bytes", "api.check_before_write",
                                   "mcp.check_new_code", "mcp.pre_flight_check", "mcp.enforcement_check"])
def test_content_not_yet_on_disk_is_what_is_asked_about(entry, enabled, provider):
    """4.1: a provider judges the text sent, never the file on disk"""
    new = "def fine_value():\n    return 100\n"
    ONE_FILE[entry](enabled, "src/fine.py", new)
    assert _asked(provider) == [("src/fine.py", new)]
    assert (enabled / "src" / "fine.py").read_text(encoding="utf-8") == FINE


def test_pre_commit_asks_about_the_staged_content(enabled, provider):
    staged, working = "def fine_value():\n    return 10\n", "def fine_value():\n    return 20\n"
    (enabled / "src" / "fine.py").write_text(staged, encoding="utf-8")
    git_staged(enabled, ".headrace", "src/fine.py")
    (enabled / "src" / "fine.py").write_text(working, encoding="utf-8")
    code, out = cli(enabled, "pre-commit", "--staged")
    assert _asked(provider) == [("src/fine.py", staged)] and f"{TAG} the stand-in has a remark" in out


# ---------- a directory: every checked file once, and the directory's field ----------

@pytest.mark.parametrize("entry", sorted(DIRECTORY_CALLS))
def test_a_directory_entry_point_asks_about_every_checked_file_once(entry, enabled, provider):
    output = DIRECTORY_CALLS[entry](enabled)
    assert sorted(_asked(provider)) == [("src/fine.py", FINE), ("src/more.py", MORE)], entry
    if isinstance(output, str):
        assert "the stand-in has a remark" in output or entry.startswith("cli.report")
        return
    assert without_ran(output["second_opinion"]) == {"source": "reviewer", "answered": 2, "not_checked": 0, "not_asked": 0,
                                        "decides": 0}


def test_the_directory_s_field_counts_the_files_by_state_and_those_it_decides(tmp_path, provider, monkeypatch):
    sources = {"lib/skip.py": "def skip_value():\n    return 3\n", "src/slow.py": "def slow_value():\n    return 4\n",
               "tests/test_fine.py": "from src.fine import fine_value\n\n\ndef test_fine_value():\n"
                                     "    assert fine_value() == 1\n"}
    root = _project(tmp_path / "p", provider, sources, files=["src/**", "tests/**"])
    monkeypatch.setenv(host.ENV, consent(root))
    provider.behave(answer=NOTHING, by_file={
        "src/fine.py": {"format": 1, "findings": [{"severity": "error", "message": "an error of the opinion"}]},
        "src/slow.py": "no json"})
    answer = json.loads(cli(root, "check", ".", "--format", "json")[1])
    assert without_ran(answer["second_opinion"]) == {"source": "reviewer", "answered": 3, "not_checked": 1, "not_asked": 1,
                                        "decides": 1}
    assert answer["go_ahead"] is False
    # a directory gives numbers of files, and each entry the field of its file (the lead's answer of 2026-11-30)
    assert all(entry["second_opinion"]["source"] == "reviewer" for entry in answer["files"])
    summary = tool(root, "check_project", {})
    full = tool(root, "check_project", {"detail": "full"})
    assert summary["second_opinion"] == full["second_opinion"] == answer["second_opinion"]
    assert json.loads(cli(root, "report", ".", "--format", "json")[1])["second_opinion"] == answer["second_opinion"]


def test_a_directory_of_a_project_without_an_opinion_has_no_field(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "fine.py").write_text(FINE, encoding="utf-8")
    assert "second_opinion" not in json.loads(cli(tmp_path, "check", ".", "--format", "json")[1])
    assert "second_opinion" not in tool(tmp_path, "check_project", {})


def test_check_base_asks_about_the_changed_files_only(enabled, provider):
    import subprocess
    for argv in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit",
                                                  "-q", "-m", "first"]):
        subprocess.run(["git", "-C", str(enabled), *argv], check=True, capture_output=True)
    changed = "def more_value():\n    return 22\n"
    (enabled / "src" / "more.py").write_text(changed, encoding="utf-8")
    cli(enabled, "check", ".", "--base", "HEAD", "--format", "json")
    assert _asked(provider) == [("src/more.py", changed)]


# ---------- the partial entry points, and everything that is no check, start nothing ----------

@pytest.mark.parametrize("entry", PARTIAL_FILE)
def test_a_partial_entry_point_does_not_ask(entry, enabled, provider):
    output = ONE_FILE[entry](enabled, "src/fine.py", FINE)
    assert provider.starts == [] and "second_opinion" not in json.dumps(output)


NOT_A_CHECK_COMMANDS = [("rules", "check"), ("rules", "check", "--families"), ("rules", "schema"), ("baseline",),
                        ("baseline", "--force"), ("benchmark", "--iterations", "1"), ("trend",), ("sync", "export"),
                        ("sync", "status"), ("sync", "auto"), ("visualize", "dependencies"), ("visualize", "cycles"),
                        ("hooks", "status"), ("init", "--force"), ("graph", "validate", "none.json")]
# The tools that may start the program the rules name: the property of the tool's row (Tool.may_start_a_program, from
# the result table's verdict entry points), which its openWorldHint reads (tests/test_tool_open_world.py)
CHECK_TOOLS = tuple(tool.name for tool in TOOLS if tool.may_start_a_program())
NOT_A_CHECK_TOOLS = [tool.name for tool in TOOLS if not tool.may_start_a_program()]
TOOL_CALLS = {"check_file": {"file_path": "src/fine.py"}, "check_new_code": {"file_path": "src/fine.py", "code": MORE},
              "pre_flight_check": {"file_path": "src/fine.py", "code": MORE},
              "enforcement_check": {"file_path": "src/fine.py", "content": MORE},
              "safe_write": {"file_path": "src/written.py", "content": MORE}, "check_project": {}}


def test_the_lists_cover_every_command_and_every_tool(enabled):
    """The one test that lists them all: a command or a tool this file does not know fails here"""
    from conformance.entry_calls import tool_schemas
    from headrace.cli import create_parser
    from headrace.cli_options import EXTERNAL_COMMANDS
    commands = set(create_parser()._subparsers._group_actions[0].choices)
    assert commands == {command[0] for command in NOT_A_CHECK_COMMANDS} | set(EXTERNAL_COMMANDS)
    assert set(tool_schemas(enabled)) == set(NOT_A_CHECK_TOOLS) | set(CHECK_TOOLS)


@pytest.mark.parametrize("command", NOT_A_CHECK_COMMANDS, ids=" ".join)
def test_a_command_that_is_no_check_starts_no_provider(command, enabled, provider):
    cli(enabled, *command)
    assert provider.starts == [], command


@pytest.mark.parametrize("name", CHECK_TOOLS)
def test_a_tool_that_may_start_a_program_starts_it(name, enabled, provider):
    """The code path that starts the program, tied to the property: each tool that has it starts the provider on a
    host that enabled the project. Mutant: the property typed for a tool that starts nothing"""
    from conformance.entry_calls import _request
    assert set(TOOL_CALLS) == set(CHECK_TOOLS)
    _request(enabled, "tools/call", {"name": name, "arguments": TOOL_CALLS[name]})
    assert provider.starts != [], name


@pytest.mark.parametrize("name", NOT_A_CHECK_TOOLS)
def test_a_tool_that_is_no_check_starts_no_provider(name, enabled, provider):
    arguments = {"explain_violation": {"violation_type": "naming", "message": "m"},
                 "check_naming": {"code": FINE, "file_path": "src/fine.py"},
                 "check_dependency": {"source": "src/fine.py", "target": "os"},
                 "benchmark": {"iterations": 1}, "enforcement_config": {"action": "get"}}.get(name, {})
    from conformance.entry_calls import _request
    _request(enabled, "tools/call", {"name": name, "arguments": arguments})
    assert provider.starts == [], name


def test_the_api_s_calls_that_are_no_check_start_no_provider(enabled, provider):
    guard = consenting(enabled)
    guard.scan_project()
    guard.benchmark(iterations=1)
    guard.check_naming(FINE, "src/fine.py")
    guard.suggest_refactoring()
    guard.skipped_checks("src/fine.py", FINE)
    guard.make_result("src/fine.py", [])
    assert provider.starts == []


def test_the_baseline_holds_no_finding_of_the_kind_and_a_check_after_it_still_counts_them(enabled, provider):
    """D3.4: headrace baseline starts no provider; a finding of a provider is never known"""
    provider.findings({"severity": "error", "message": "an error of the opinion"})
    code, out = cli(enabled, "baseline")
    assert provider.starts == []
    baseline = (enabled / ".headrace" / "baseline.json").read_text(encoding="utf-8")
    assert "second_opinion" not in baseline and "an error of the opinion" not in baseline
    answer = json.loads(cli(enabled, "check", "src/fine.py", "--format", "json")[1])
    found = [v for v in answer["violations"] if v["type"] == "second_opinion"]
    assert [v.get("baseline") for v in found] == ["new"] and answer["go_ahead"] is False
    cli(enabled, "baseline", "--force")  # nor does a baseline written again take it
    assert "second_opinion" not in (enabled / ".headrace" / "baseline.json").read_text(encoding="utf-8")


# ---------- one answer per content in 300 seconds, and nothing on disk (D3.5) ----------

class _Clock:
    def __init__(self):
        self.now = 5000.0

    def __call__(self):
        return self.now


def test_the_same_content_is_asked_about_once_in_300_seconds(enabled, provider):
    clock = _Clock()
    host.clock = clock
    first = tool(enabled, "pre_flight_check", {"file_path": "src/fine.py", "code": FINE})
    second = tool(enabled, "check_file", {"file_path": "src/fine.py"})  # another guard, the same process
    assert len(provider.starts) == 1
    assert first["second_opinion"] == second["second_opinion"]
    assert [v["message"] for v in second["violations"] if v["type"] == "second_opinion"] == [REMARK["message"]]
    clock.now += 299.0
    Headrace(str(enabled)).check_file("src/fine.py")
    assert len(provider.starts) == 1
    clock.now += 1.0
    Headrace(str(enabled)).check_file("src/fine.py")
    assert len(provider.starts) == 2


def test_another_text_another_path_or_another_argument_list_is_asked_about_anew(enabled, provider, monkeypatch):
    guard = Headrace(str(enabled))
    guard.check_new_code("src/fine.py", FINE)
    guard.check_new_code("src/fine.py", FINE + "\n")
    guard.check_new_code("src/copy.py", FINE)
    assert len(provider.starts) == 3
    _project(enabled, provider, command=provider.command + ["--strict"])
    monkeypatch.setenv(host.ENV, consent(enabled))  # another command, consented to anew (design K9, line A)
    Headrace(str(enabled)).check_new_code("src/fine.py", FINE)
    assert len(provider.starts) == 4 and provider.starts[-1]["argv"] == ["--strict"]


def test_a_failure_is_not_remembered(enabled, provider):
    provider.behave(answer="no json")
    guard = Headrace(str(enabled))
    assert [guard.check_file("src/fine.py").second_opinion["reason"] for _ in range(2)] == ["no_json"] * 2
    assert len(provider.starts) == 2
    provider.findings(REMARK)
    assert guard.check_file("src/fine.py").second_opinion["state"] == "answered" and len(provider.starts) == 3


# The mark of the answer holds letters no hexadecimal digit is: the scan cache keeps a signature of 64 hexadecimal
# digits for each file, signed over its time and inode, so a mark of hexadecimal digits alone ("7f3a" until 2026-12-17)
# is found in it by chance in about one run of 500
ANSWER_MARK = "qz7x"


def test_the_answer_mark_cannot_be_written_in_hexadecimal_digits():
    assert set(ANSWER_MARK) - set("0123456789abcdefABCDEF")


def test_nothing_of_an_answer_is_written_to_disk(enabled, provider):
    provider.findings({"severity": "warning", "message": f"a remark found nowhere on disk {ANSWER_MARK}"})
    cli(enabled, "check", ".", "--format", "json")
    tool(enabled, "check_project", {})
    Headrace(str(enabled)).scan_project()
    held = [path for path in enabled.rglob("*") if path.is_file() and ANSWER_MARK.encode() in path.read_bytes()]
    assert held == []


# ---------- decides, in every place D3.2 names ----------

@pytest.fixture
def deciding(tmp_path, monkeypatch):
    """A file that passes by the built-in checks and fails by the opinion's error"""
    provider = Provider(tmp_path / "provider").findings({"severity": "error", "message": "the refund path skips "
                                                         "the audit log", "line": 2})
    sources = {"tests/test_fine.py": "from src.fine import fine_value\n\n\ndef test_fine_value():\n"
                                     "    assert fine_value() == 1\n"}
    root = _project(tmp_path / "p", provider, sources)
    monkeypatch.setenv(host.ENV, consent(root))
    return root


DECIDES = "; the second opinion of 'reviewer' decides: without its findings this file passes"


def test_the_reason_line_of_check_ends_with_the_sentence(deciding):
    code, out = cli(deciding, "check", "src/fine.py")
    assert code == 1 and f"Reason: error-level violations exist{DECIDES}" in out
    assert f"❌ {TAG} (line 2) the refund path skips the audit log" in out


def test_block_reason_and_the_field_say_so_in_every_structured_answer(deciding):
    for entry in ("api.check_file", "cli.check.json", "mcp.check_file", "mcp.pre_flight_check", "api.check_before_write",
                  "mcp.enforcement_check"):
        output = ONE_FILE[entry](deciding, "src/fine.py", FINE)
        assert output["block_reason"] == f"error-level violations exist{DECIDES}", entry
        assert output["second_opinion"]["decides"] is True, entry


def test_the_message_of_a_blocked_safe_write_ends_with_the_sentence(deciding):
    answer = tool(deciding, "safe_write", {"file_path": "src/new.py", "content": "def new_value():\n    return 5\n"})
    assert answer["action"] == "blocked" and not (deciding / "src" / "new.py").exists()
    assert answer["message"].endswith(DECIDES) and answer["check"]["second_opinion"]["decides"] is True


def test_the_file_s_line_of_pre_commit_ends_with_the_sentence(deciding):
    git_staged(deciding, ".headrace", "src/fine.py")
    code, out = cli(deciding, "pre-commit", "--staged")
    assert code == 1
    line = next(line for line in out.splitlines() if "src/fine.py does not pass" in line)
    assert f"error-level violations exist{DECIDES})" in line


def test_a_file_the_opinion_does_not_decide_has_no_sentence_anywhere(enabled):
    out = cli(enabled, "check", "src/fine.py")[1]
    assert "decides" not in out and "decides" not in ONE_FILE["cli.pre-commit"](enabled, "src/fine.py", FINE)


# ---------- the SARIF property ----------

def test_in_the_sarif_output_source_is_a_property_of_the_result(enabled):
    log = json.loads(cli(enabled, "check", "src/fine.py", "--format", "sarif")[1])
    results = [result for result in log["runs"][0]["results"] if result["ruleId"] == "second_opinion"]
    assert [result["properties"]["source"] for result in results] == ["reviewer"]
    others = [result for result in log["runs"][0]["results"] if result["ruleId"] != "second_opinion"]
    assert all("source" not in result.get("properties", {}) for result in others)
    assert log["runs"][0]["invocations"][0]["properties"]["second_opinion"]["state"] == "answered"


# ---------- a finding of the opinion says nothing of what the checks read ----------

def test_a_file_with_a_finding_of_the_opinion_counts_as_fully_read_by_the_baseline(enabled, provider):
    """The kinds a baseline never takes are, but for the opinion's, the kinds of a file the checks could not read
    (a parse error, an unusable file or path): a provider's finding leaves the baseline's counts of the file's fixed
    entries as they are"""
    from headrace.baseline import UNREAD, fully_read
    assert UNREAD == ("parse_error", "file", "path", "rules_file")  # main's, the opinion's kind left out
    provider.findings({"severity": "error", "message": "an error of the opinion"})
    result = Headrace(str(enabled)).check_file("src/fine.py")
    assert [v.type for v in result.violations if v.type == "second_opinion"] and fully_read(result.violations,
                                                                                         result.skipped_checks)


def test_a_finding_of_the_opinion_leaves_the_file_s_known_findings_known(tmp_path, provider, monkeypatch):
    """It alone is new; the baseline still judges the file's other findings"""
    root = _project(tmp_path / "p", provider, {"src/named.py": "def BadName():\n    return 1\n"})
    cli(root, "baseline")
    monkeypatch.setenv(host.ENV, consent(root))
    provider.findings({"severity": "warning", "message": "a remark of the opinion"})
    answer = json.loads(cli(root, "check", "src/named.py", "--format", "json")[1])
    marks = {v["type"]: v.get("baseline") for v in answer["violations"]}
    assert marks["naming"] == "known" and marks["second_opinion"] == "new"
    assert answer["baseline"]["known"] >= 1 and answer["baseline"]["new"] == 1
