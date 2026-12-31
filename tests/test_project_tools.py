"""The MCP tool check_project (the designer's answer 14; the design of the directory tool, section 2, and the lead's
rulings P1 to P9 and P-a of 2026-11-29): the verdict of the project, or of a directory or a file of it, built by the one
builder check <dir> uses (core_directory). detail "full" is check <dir> --format json's answer less base, with the MCP
tools' stated filter of counted findings; the summary (the default) is the same less violations and the passing
entries, the failing entries bounded at the 50 of highest risk (ties in path order), plus detail and omitted. An
unusable path is answered in the result, as a verdict tool answers; a path that names nothing as check_file answers
it; a directory where nothing is checked as check <dir> answers it. Progress notifications go on while the files are
checked, through the scan's reporter."""
import copy
import importlib
import json
import sys
from pathlib import Path

import pytest

from _mcp_client import Client, call, close_all, initialize
from _split import headrace_imports
from conformance.entry_calls import _request, cli
from conformance.result_projects import run_all
from conformance.results import check_project_entry

POSIX_MODES = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes: a file or directory locked by its mode")

PACKAGE = Path(importlib.import_module("headrace").__file__).resolve().parent
LIMIT = 50  # the failing files the summary lists (ruling P3)


@pytest.fixture(autouse=True)
def _servers_end():
    yield
    close_all()


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    return run_all(tmp_path_factory)


def _call(root: Path, arguments=None):
    """(the tool's answer, isError) through the server's request handler"""
    response = _request(root, "tools/call", {"name": "check_project", "arguments": arguments or {}})
    result = response["result"]
    return json.loads(result["content"][0]["text"]), result["isError"]


def _check_json(root: Path, path: str = ".") -> dict:
    return json.loads(cli(root, "check", path, "--format", "json")[1])


def _as_full(check: dict) -> dict:
    """check <dir> --format json's answer as detail full gives it: less base, the counted findings (the MCP tools'
    stated filter, CONFIG.md section 15), each entry's violations_count counting those, ending with detail full (the
    designer's entry 9 (A))"""
    from headrace.core_result_json import bounded_skips  # the records of cuts bounded and counted (design K3)
    full = bounded_skips({key: copy.deepcopy(value) for key, value in check.items() if key != "base"})
    full["violations"] = [item for item in full["violations"] if item.get("baseline") != "known"]
    full["files"] = [check_project_entry(entry) for entry in full["files"]]  # each its own records (answer 9 (c))
    for entry in full["files"]:
        entry["violations_count"] = sum(1 for item in full["violations"] if item["file"] == entry["file"])
    full["detail"] = "full"
    return full


def _failing(files: list) -> list:
    return sorted((entry for entry in files if not entry["go_ahead"]), key=lambda e: (-e["risk_score"], e["file"]))


def _with_words(entry: dict, full: dict) -> dict:
    """A failing file's entry as the summary lists it: its reason ends with the finding of a required second opinion
    that was not given, which the summary's entries do not list (G-2 of queue GS-1)"""
    found = [item["message"] for item in full.get("violations", []) if item.get("file") == entry["file"]
             and item.get("type") == "second_opinion" and " is required and was not given: " in item["message"]]
    if not found or found[0] in (entry.get("block_reason") or ""):
        return entry
    reason = entry.get("block_reason")
    return {**entry, "block_reason": f"{reason}; {found[0]}" if reason else found[0]}


def _write(root: Path, files: dict) -> Path:
    """The project root with files and a project marker, so that check <subdirectory> keeps this root"""
    for rel, text in {"pyproject.toml": "[project]\nname = 'p'\n", **files}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


# ---------- 1, 2: the two forms over every conformance project ----------

def test_1_full_is_check_json_less_base_after_the_filter_on_every_conformance_project(runs):
    differ = []
    for variant, found in runs.items():
        full, expected = found["directory"]["mcp.check_project"], _as_full(found["directory"]["cli.check.json"])
        if full != expected or list(full) != list(expected):
            differ.append(variant)
    assert differ == []


def test_2_the_summary_is_full_less_violations_and_the_passing_entries_plus_detail_and_omitted(runs):
    for variant, found in runs.items():
        full, summary = found["directory"]["mcp.check_project"], found["directory"]["mcp.check_project.summary"]
        expected = {key: value for key, value in full.items() if key not in ("violations", "detail")}
        expected["files"] = [_with_words(entry, full) for entry in _failing(full["files"])[:LIMIT]]
        if "baseline" in full:  # its counts, without moved_from (the lead's ruling P2 (3))
            expected["baseline"] = {key: value for key, value in full["baseline"].items() if key != "moved_from"}
        assert list(summary) == list(expected) + ["detail", "omitted"], variant
        assert {key: summary[key] for key in expected} == expected, variant
        assert summary["detail"] == "summary"
        assert summary["omitted"].startswith("left out of the summary: violations"), variant


# ---------- 3, 4: the bound and the passing files ----------

def _sixty_failing(root: Path) -> Path:
    files = {".headrace/rules.yaml": "forbidden_patterns:\n  dangerous_calls: true\n  severity: error\n"}
    for index in range(60):  # 20 files of three errors, 40 of one: every one fails
        calls = 3 if index % 3 == 0 else 1
        files[f"src/f{index:02d}.py"] = "def run(text):\n" + "".join("    eval(text)\n" for _ in range(calls))
    files.update({f"src/ok{index}.py": "def ok():\n    return 1\n" for index in range(4)})
    return _write(root, files)


def test_3_the_summary_lists_the_50_failing_files_of_highest_risk_and_omitted_names_the_rest(tmp_path):
    root = _sixty_failing(tmp_path / "p")
    summary, error = _call(root)
    full, _ = _call(root, {"detail": "full"})
    assert not error and len(full["files"]) == 64
    assert summary["files"] == _failing(full["files"])[:50]
    assert len({entry["risk_score"] for entry in summary["files"]}) > 1  # highest risk first, then path order
    assert summary["omitted"] == ("left out of the summary: violations, the 4 files that pass, and the 10 failing "
                                  "files beyond the 50 of highest risk; call check_project with detail \"full\" to get "
                                  "them, narrowed with path (a directory or a file of the project) to keep the result "
                                  "small")


def test_4_where_every_file_passes_files_is_empty_and_omitted_names_the_files(tmp_path):
    root = _write(tmp_path / "p", {f"src/ok{index}.py": "def ok():\n    return 1\n" for index in range(3)})
    summary, error = _call(root)
    assert not error and summary["files"] == [] and summary["files_checked"] == 3 and summary["go_ahead"] is True
    assert summary["omitted"].startswith("left out of the summary: violations, and the 3 files that pass;")


# ---------- 5: nothing checked ----------

@pytest.mark.parametrize("target, files", [
    ("empty", {}),
    ("docs", {"docs/README.md": "# docs\n"}),
    ("src", {".headrace/rules.yaml": "scope:\n  - other/**\n"}),
], ids=["empty", "documents", "scope"])
def test_5_a_directory_where_nothing_is_checked_answers_not_checked_as_check_does(tmp_path, target, files):
    root = _write(tmp_path / "p", {"src/a.py": "def a():\n    return 1\n", **files})
    (root / "empty").mkdir(exist_ok=True)
    for detail in ("summary", "full"):
        found, error = _call(root, {"path": target, "detail": detail})
        assert not error
        listed = 1 if target == "src" and detail == "full" else 0  # a file outside the scope is listed (scope-empty)
        assert (found["risk_level"], found["go_ahead"], found["risk_score"], found["files_checked"], len(found["files"])) \
            == ("not_checked", True, 0, 0, listed)
        assert found["summary"].startswith("⏭️ not checked: no file under")
    full, _ = _call(root, {"path": target, "detail": "full"})
    assert full == _as_full(_check_json(root, target))


# ---------- 6, 7: unusable paths, a path that names nothing, a file ----------

def _unusable(root: Path):
    return {"outside, relative": "../elsewhere", "outside, absolute": str(root.parent / "elsewhere"),
            "NUL": "src/a\x00.py", "a name the file system refuses": "src/" + "n" * 300}


@pytest.mark.parametrize("case", ["outside, relative", "outside, absolute", "NUL", "a name the file system refuses"])
def test_6_an_unusable_path_is_one_path_violation_in_the_result_in_both_forms(tmp_path, case):
    root = _write(tmp_path / "p", {"src/a.py": "def a():\n    return 1\n"})
    (tmp_path / "elsewhere").mkdir()
    path = _unusable(root)[case]
    summary, error = _call(root, {"path": path})
    full, full_error = _call(root, {"path": path, "detail": "full"})
    assert not error and not full_error and summary == full
    assert summary["detail"] == "full" and "omitted" not in summary  # the full form, whatever was asked
    assert (summary["risk_score"], summary["go_ahead"], summary["files_checked"], summary["files"]) == (100, False, 0,
                                                                                                         [])
    checked, _ = _request(root, "tools/call", {"name": "check_file", "arguments": {"file_path": path}})["result"], None
    expected = json.loads(checked["content"][0]["text"])["violations"]
    assert [item["type"] for item in summary["violations"]] == ["path"]
    assert summary["violations"] == expected


def test_7_a_path_that_names_nothing_answers_as_check_file_and_a_file_the_directory_form_over_it(tmp_path):
    root = _write(tmp_path / "p", {"src/a.py": "def BadName():\n    return 1\n", "src/b.py": "def b():\n    return 1\n"})
    missing, error = _call(root, {"path": "src/nothing"})
    checked = json.loads(_request(root, "tools/call", {"name": "check_file", "arguments": {
        "file_path": "src/nothing"}})["result"]["content"][0]["text"])
    assert not error and missing["violations"] == checked["violations"]
    assert missing["violations"][0]["message"] == "file does not exist: src/nothing"
    assert (missing["risk_score"], missing["go_ahead"], missing["files_checked"]) == (100, False, 0)
    one, error = _call(root, {"path": "src/a.py", "detail": "full"})
    directory = _as_full(_check_json(root, "src"))
    assert not error and one["files"] == [entry for entry in directory["files"] if entry["file"] == "src/a.py"]
    assert one["violations"] == [item for item in directory["violations"] if item["file"] == "src/a.py"]
    assert one["file"] == "src/a.py" and one["files_checked"] == 1


# ---------- 8: the arguments ----------

def test_8_an_absent_empty_or_blank_path_is_the_project_and_other_values_are_refused(tmp_path):
    root = _write(tmp_path / "p", {"src/a.py": "def BadName():\n    return 1\n"})
    project = _call(root, {"path": "."})
    assert _call(root, {}) == _call(root, {"path": ""}) == _call(root, {"path": "  "}) == project
    found, error = _call(root, {"detail": "everything"})
    assert error and found == {"error": "invalid arguments: argument detail must be one of: 'summary', 'full'"}
    found, error = _call(root, {"files": ["src/a.py"]})
    assert error and "files" in found["error"]


# ---------- 9: the baseline ----------

def test_9_with_a_baseline_the_known_findings_are_counted_and_not_listed(runs):
    full = runs["baseline"]["directory"]["mcp.check_project"]
    check = runs["baseline"]["directory"]["cli.check.json"]
    assert any(item.get("baseline") == "known" for item in check["violations"])
    assert not any(item.get("baseline") == "known" for item in full["violations"])
    assert full["baseline"] == check["baseline"] and full["baseline"]["known"] > 0
    for entry in full["files"]:
        assert entry["violations_count"] == sum(1 for item in full["violations"] if item["file"] == entry["file"])


def test_the_summary_leaves_out_moved_from_names_it_in_omitted_and_full_gives_it(runs):
    """The lead's ruling P2 (3): baseline.moved_from (one entry per moved file) is left out of the summary by a stated
    filter, the baseline's counts stay, omitted names it with its number of entries"""
    full = runs["baseline"]["directory"]["mcp.check_project"]
    summary = runs["baseline"]["directory"]["mcp.check_project.summary"]
    assert full["baseline"]["moved_from"] == {"src/case.py": "src/origin.py"}
    assert summary["baseline"] == {key: value for key, value in full["baseline"].items() if key != "moved_from"}
    assert summary["omitted"].startswith("left out of the summary: violations, baseline.moved_from (1 entry), ")


# ---------- 10: progress while the files are checked ----------

def test_10_with_a_token_the_check_phase_notifies_the_counter_rises_and_nothing_follows(tmp_path, monkeypatch):
    from headrace import mcp_progress
    monkeypatch.setattr(mcp_progress, "PROGRESS_INTERVAL_SECONDS", 0)
    root = _write(tmp_path / "p", {f"m{index}.py": f"def f{index}():\n    return {index}\n" for index in range(6)})
    monkeypatch.chdir(root)
    client = Client()
    client.send(initialize(roots=False))
    client.recv()
    client.send(call(2, "check_project", token="c-1"))
    seen = []
    while True:
        message = client.recv(timeout=60)
        seen.append(message)
        if message.get("id") == 2:
            break
    notes = [message["params"] for message in seen[:-1]]
    assert not seen[-1]["result"]["isError"]
    checking = [note for note in notes if note["message"].startswith("Checking the project:")]
    assert [note["message"] for note in checking][-1] == "Checking the project: 6 of 6 files checked"
    progress = [note["progress"] for note in notes]
    assert progress == sorted(set(progress)), "the counter only rises"
    assert {note["total"] for note in checking} == {checking[-1]["progress"]}
    client.send({"jsonrpc": "2.0", "id": 3, "method": "ping"})
    assert client.recv() == {"jsonrpc": "2.0", "id": 3, "result": {}}, "nothing after the response"


def test_10_without_a_token_nothing_is_written(tmp_path, monkeypatch):
    from headrace import mcp_progress
    monkeypatch.setattr(mcp_progress, "PROGRESS_INTERVAL_SECONDS", 0)
    monkeypatch.chdir(_write(tmp_path / "p", {"m.py": "def f():\n    return 1\n"}))
    client = Client()
    client.send(call(2, "check_project"))
    assert client.recv()["id"] == 2


# ---------- 11: the lists, and the layers ----------

def test_11_tools_list_holds_27_tools_and_the_result_table_knows_both_rows(tmp_path):
    from headrace.core_result_fields import BY_NAME, COUNTED, DIRECTORY, NONE
    tools = _request(_write(tmp_path / "p", {"a.py": "x = 1\n"}), "tools/list", {})["result"]["tools"]
    assert len(tools) == 27 and [tool["name"] for tool in tools].index("check_project") == 3
    assert (BY_NAME[(DIRECTORY, "mcp.check_project")].shows, BY_NAME[(DIRECTORY, "mcp.check_project.summary")].shows) \
        == (COUNTED, NONE)


def _mcp_layer():
    return sorted([path for path in PACKAGE.glob("mcp_*.py")] + list((PACKAGE / "tools").glob("*.py")))


@pytest.mark.parametrize("path", _mcp_layer(), ids=lambda path: path.relative_to(PACKAGE).as_posix())
def test_11_no_module_of_the_mcp_layer_or_the_tools_imports_the_command_line(path):
    cli_layer = {name for name in headrace_imports(path)
                 if name == "cli" or name.startswith("cli_") or name in ("hooks", "hooks_unreadable", "hooks_others",
                                                                                "__main__")}
    assert cli_layer == set()


# ---------- the case table: an unreadable directory, the rules note, a linked worktree ----------

@POSIX_MODES
def test_an_unreadable_directory_under_path_is_named_in_both_forms(tmp_path):
    root = _write(tmp_path / "p", {"src/a.py": "def a():\n    return 1\n", "src/locked/b.py": "x = 1\n"})
    (root / "src" / "locked").chmod(0)
    try:
        summary, _ = _call(root)
        full, _ = _call(root, {"detail": "full"})
    finally:
        (root / "src" / "locked").chmod(0o755)
    assert summary["unreadable_dirs"] == full["unreadable_dirs"] == ["src/locked"]


def test_a_changed_rules_file_gives_the_rules_note(tmp_path):
    from headrace import Headrace
    root = _write(tmp_path / "p", {".headrace/rules.yaml": "size:\n  max_file_lines: 40\n", "a.py": "x = 1\n"})
    guard = Headrace(str(root))
    rules = root / ".headrace" / "rules.yaml"
    rules.write_text("size:\n  max_file_lines: 30\n", encoding="utf-8")
    import os
    os.utime(rules, (rules.stat().st_atime + 10, rules.stat().st_mtime + 10))
    response = _request(root, "tools/call", {"name": "check_project", "arguments": {}}, guard=guard)
    assert "rules_file_note" in json.loads(response["result"]["content"][0]["text"])


def test_a_path_in_a_linked_worktree_is_answered_by_the_worktree_and_its_rules(tmp_path, monkeypatch):
    from _nested_session import Session
    from _nested_tree import build
    outer = build(tmp_path)
    session = Session("env", outer, monkeypatch, None)
    try:
        own = session.ask("check_project", {"path": "wtplain"})
        inside = session.ask("check_project", {"path": "wtplain/src/views", "detail": "full"})
        project = session.ask("check_project", {})
    finally:
        session.close()
    assert own["project_path"] == inside["project_path"] == str(outer / "wtplain")
    assert own["thresholds"]["max_file_lines"] == inside["thresholds"]["max_file_lines"] == 30
    assert "project_path" not in project and project["thresholds"]["max_file_lines"] == 20


# ---------- the designer's answer of 2026-11-29 (the directory tool, item 5): no project's instructions name it ----------

def _instruction_texts(base: Path) -> dict:
    """where -> the instructions the server sends: for every conformance project (the result variants, the finding
    projects, the language samples) and for a project with the default rules under a directory longer than the 120
    characters the instructions show, each as sent plainly and to a client that declares its workspace roots; and the
    one line sent when the rules cannot be summarized"""
    from conformance import finding_projects, language_note_projects, result_projects
    from headrace import Headrace
    from headrace.mcp_server import server_instructions
    roots = {f"result variant {name}": result_projects.build(base / "results", name)
             for name in result_projects.VARIANTS}
    roots.update({f"finding project {name}": finding_projects.build(base / "findings", name)
                  for name in finding_projects.PROJECTS})
    roots.update({f"language sample {name}": language_note_projects.sample_project(base / "samples" / name, name)[0]
                  for name in language_note_projects.SAMPLES})
    roots["default rules, a long path"] = _write(base / ("d" * 130) / "p", {"a.py": "x = 1\n"})
    texts = {f"{where}{', roots' if client_roots else ''}": server_instructions(Headrace(str(root)), client_roots)
             for where, root in roots.items() for client_roots in (False, True)}
    return {**texts, "rules that cannot be summarized": server_instructions(None)}


def test_no_project_s_instructions_name_the_tool(tmp_path):
    """The table's stated fact (argument_rows.NOT_NAMED_IN_INSTRUCTIONS, with the designer's reason): the tool list
    describes the tool, and no project's instructions name it, whatever room they have"""
    from headrace.tools.argument_rows import NOT_NAMED_IN_INSTRUCTIONS, TOOL_BY_NAME
    assert "check_project" in NOT_NAMED_IN_INSTRUCTIONS and set(NOT_NAMED_IN_INSTRUCTIONS) <= set(TOOL_BY_NAME)
    assert all(reason.strip() for reason in NOT_NAMED_IN_INSTRUCTIONS.values())
    texts = _instruction_texts(tmp_path)
    assert len(texts) > 50 and all(texts.values())
    for tool in NOT_NAMED_IN_INSTRUCTIONS:
        assert [where for where, text in texts.items() if tool in text] == []


# ---------- the review of 2026-11-29: M1, L1, L3, L4, L5, L2's sentence ----------

@pytest.mark.skipif(not hasattr(__import__("os"), "mkfifo"), reason="no named pipes on this platform")
def test_m1_a_path_that_is_no_directory_and_no_regular_file_is_check_file_s_not_a_file(tmp_path):
    import os
    root = _write(tmp_path / "p", {"src/a.py": "def a():\n    return 1\n"})
    os.mkfifo(root / "src" / "pipe.py")
    summary, error = _call(root, {"path": "src/pipe.py"})
    full, _ = _call(root, {"path": "src/pipe.py", "detail": "full"})
    checked = json.loads(_request(root, "tools/call", {"name": "check_file", "arguments": {
        "file_path": "src/pipe.py"}})["result"]["content"][0]["text"])
    assert not error and summary == full and summary["go_ahead"] is False
    assert summary["violations"] == checked["violations"] and summary["violations"][0]["message"] == \
        "not a file: src/pipe.py"


@pytest.mark.parametrize("files, path", [
    ({".gitignore": "ignored.py\n", "ignored.py": "x = 1\n"}, "ignored.py"),
    ({".headrace/rules.yaml": "scope:\n  - lib/**\n", "src/a.py": "x = 1\n"}, "src/a.py"),
    ({"README.md": "# p\n"}, "README.md"),
    ({"g1.kt": "fun main() {}\n"}, "g1.kt"),
], ids=["gitignored", "outside-scope", "document", "unread-language"])
def test_l1_a_file_the_listing_leaves_out_is_answered_with_check_file_s_reason(tmp_path, files, path):
    root = _write(tmp_path / "p", {"src/b.py": "x = 1\n", **files})
    found, error = _call(root, {"path": path})
    checked = json.loads(_request(root, "tools/call", {"name": "check_file", "arguments": {
        "file_path": path}})["result"]["content"][0]["text"])
    assert not error and (found["summary"], found["risk_level"], found["go_ahead"]) == (
        checked["summary"], "not_checked", True)
    assert found["skipped_checks"] == checked["skipped_checks"] and found["files_checked"] == 0


def test_l3_omitted_names_violations_only_when_findings_were_left_out(tmp_path):
    root = _write(tmp_path / "p", {"src/ok.py": "def ok():\n    return 1\n",
                                   ".headrace/rules.yaml": "test_presence:\n  enabled: false\n", "docs/a.md": "# a\n"})
    (root / "empty").mkdir()
    for path in (".", "empty", "docs"):
        summary, _ = _call(root, {"path": path})
        assert "violations" not in summary["omitted"], path
    summary, _ = _call(_write(tmp_path / "q", {"src/a.py": "def BadName():\n    return 1\n"}))
    assert summary["omitted"].startswith("left out of the summary: violations")


def test_l3_omitted_does_not_count_project_entries_among_the_files_that_pass(tmp_path):
    import shutil
    root = tmp_path / "r"
    shutil.copytree(PACKAGE.parents[1] / "examples" / "r_pipeline" / "project", root)
    (root / "renv.lock").unlink()
    (root / "results.csv").write_text("a,b\n", encoding="utf-8")
    full, _ = _call(root, {"detail": "full"})
    summary, _ = _call(root)
    # a checked file's entry carries its analysis mode; the entries of the project findings alone do not
    passing = sum(1 for entry in full["files"] if entry["go_ahead"] and "analysis_mode" in entry)
    projects = sum(1 for entry in full["files"] if entry["go_ahead"] and "analysis_mode" not in entry
                   and entry["risk_level"] != "not_checked")
    assert passing and projects, "both kinds of passing entry"
    assert f"the {passing} files that pass" in summary["omitted"], summary["omitted"]
    words = "1 entry of project findings that passes" if projects == 1 else f"{projects} entries of project findings that pass"
    assert f"the {words}" in summary["omitted"], summary["omitted"]


def test_l4_omitted_counts_the_files_not_checked(tmp_path):
    root = _write(tmp_path / "p", {".headrace/rules.yaml": "exemptions:\n  - pattern: src/gen.py\n    reason: generated\n",
                                   "src/gen.py": "x = 1\n", "src/a.py": "def BadName():\n    return 1\n"})
    summary, _ = _call(root)
    assert "the 1 file not checked" in summary["omitted"]


def test_l5_detail_s_description_says_full_gives_the_findings_that_count():
    from headrace.tools.argument_rows import BY_KEY
    text = BY_KEY["check_project.detail"].description
    assert "every finding" not in text and "the new and worsened findings" in text


def test_l2_the_documents_say_file_is_the_project_relative_path():
    api = (PACKAGE.parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    assert "`file` is the project-relative path of `path`, whatever form was typed (`./src`, `src/`, an absolute path " \
           "inside the project)" in api
