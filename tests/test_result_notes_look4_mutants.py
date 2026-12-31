"""Tests for the behaviours the fourth look's mutants showed no test held (line R-C; the lead's ruling 9 of brief w73):
o-04 main() puts back real_stdout (told apart from stdout), o-05 a refusal under the tests' switch is never turned into
an answer by a road's handler, o-06 report_skips' promise for a single file, o-10 the R project's findings made again
take no other file's notes."""
import io
import json
import sys
import types
from contextlib import contextmanager

import pytest

from headrace import Headrace, cli, repository_files


def test_main_puts_back_the_protocol_writer_it_found(monkeypatch):
    """o-04: the writer main() finds (here a sentinel, not stdout) is the writer after it returns"""
    from headrace import mcp_server
    sentinel = io.StringIO()
    monkeypatch.setattr(mcp_server, "real_stdout", sentinel)
    monkeypatch.setattr(mcp_server, "protocol_input", lambda: io.BytesIO(b""))
    monkeypatch.setattr(mcp_server, "create_guard_from_env", lambda: types.SimpleNamespace(project_path="p"))
    monkeypatch.setattr(mcp_server, "get_all_tools", lambda: [])
    monkeypatch.setattr(mcp_server, "languages_log_line", lambda guard: "")
    monkeypatch.setattr(mcp_server, "serve", lambda stream, guard, tools: None)
    monkeypatch.setattr(mcp_server, "write_log", lambda *args, **kwargs: None)
    mcp_server.main()
    assert mcp_server.real_stdout is sentinel


def test_an_owner_that_forgets_to_collect_cannot_be_turned_into_an_answer_by_the_mcp_handler(tmp_path, monkeypatch):
    """o-05: with the tests' switch on, a refusal met with no collector in hand (every owner and the road made to
    forget here) raises through the MCP server's handler of a tool call, which turns an Exception into an error
    answer: Uncollected is a BaseException so that the guard is never silenced"""
    from headrace import core_road, mcp_server, scanning
    from headrace.tools import get_all_tools

    class _Forgetful:
        def notes(self):
            return ()

    @contextmanager
    def forgets():
        yield _Forgetful()
    (tmp_path / ".git").mkdir()
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "lib.rs").write_text("pub fn a() {}\n", encoding="utf-8")
    (tmp_path / "Cargo.toml").mkdir()
    monkeypatch.setattr(repository_files, "UNCOLLECTED_RAISES", True)
    monkeypatch.setattr(scanning, "check_in_hand", forgets)
    monkeypatch.setattr(mcp_server, "road", forgets)
    monkeypatch.setattr(core_road, "check_in_hand", forgets)
    monkeypatch.setattr(mcp_server, "_schedule_post_call_sensing", lambda guard: None)
    monkeypatch.setattr(mcp_server, "real_stdout", io.StringIO())
    registry = {tool.get_name(): tool for tool in get_all_tools()}
    guard = Headrace(str(tmp_path))
    with pytest.raises(repository_files.Uncollected):
        mcp_server._handle_tool_call(1, {"name": "scan_project", "arguments": {}}, guard, registry)


def test_report_skips_adds_the_projects_notes_to_a_single_files_list():
    """o-06: report_skips' promise for a single file: the project's notes are added, each once, after its own"""
    from headrace.core_directory_summary import report_skips
    found = report_skips([{"file": "a.py", "skipped_checks": ["own note"]}], single=True,
                         notes=("own note", "the project's note"))
    assert found == ["own note", "the project's note"]


def test_a_result_made_again_for_the_r_projects_findings_takes_no_other_files_note(tmp_path, monkeypatch, capsys):
    """o-10: the R project's findings (renv.lock required, none there) make a result again outside any file's check;
    it names no note that another file's check met (ruling A, condition 1)"""
    from headrace import core
    (tmp_path / ".git").mkdir()
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("r:\n  require: {renv_lock: true}\n", encoding="utf-8")
    (tmp_path / "DESCRIPTION").write_text("Package: a\nVersion: 0.1\n", encoding="utf-8")
    (tmp_path / "R").mkdir()
    (tmp_path / "R" / "a.R").write_text("f <- function() 1 # MARK\n", encoding="utf-8")
    words = "R/a.R: a note met in this file's check"
    real = core.CoreChecker._prepared_source

    def prepared(self, rel, code, language, project_map):
        if "MARK" in code:
            from headrace.result_notes import note_in_hand
            note_in_hand(words)
        return real(self, rel, code, language, project_map)
    monkeypatch.setattr(core.CoreChecker, "_prepared_source", prepared)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--format", "json"])
    cli.main()
    files = {entry["file"]: entry["skipped_checks"] for entry in json.loads(capsys.readouterr().out)["files"]}
    assert "renv.lock" in files, sorted(files)
    assert words in files["R/a.R"]
    assert words not in files["renv.lock"], files["renv.lock"]
