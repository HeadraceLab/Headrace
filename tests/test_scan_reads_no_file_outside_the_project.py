"""The scan does not read a source file the project does not hold (the designer's letter 8 (a) of 2026-12-22, which
extends his (B) of 2026-12-21 from the link's own `path` finding to the scan): a source file that is a symbolic link
whose real path leaves the project is listed and NOT READ. The scan names it as a link not read (the record of a cut,
cause not_read, by the road every record of the scan's map takes: skips and skipped_checks of every result built from
the map), and no name, import or body of the target enters the map, so neither another file's finding nor an MCP
answer holds anything of it. Two outputs of one file give one answer (his rule 3): the check of the link refuses it
with the `path` finding, and the scan does not read it. The twins: a link whose target lies inside the project is
read as before; a directory link named on the command line is resolved, as on main (his item 3 of the four).

The example is his section 8's, as it was RUN on main cf1dfff9 and on the join: outside/x.py defines aws_loader at
line 12; src/b.py defines mine at line 5 with the same body; src/a.py is a link to ../../outside/x.py."""
import json
import os
import sys

import pytest

from headrace.result_notes import Cut
from headrace.visible import visible

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links of POSIX")

BODY = ("    count = 0\n    total = 0\n    data = {}\n    with open(path) as handle:\n        for line in handle:\n"
        "            count += 1\n            total += len(line)\n            data[line.strip()] = count\n"
        "    return json.dumps(data) + os.sep\n")
# a docstring, import os, import json, blank lines, and at line 12 the function of nine lines of body
TARGET = '"""Loads the files of a service."""\nimport os\nimport json\n' + "\n" * 8 + "def aws_loader(path):\n" + BODY
MINE = "import os\nimport json\n\n\ndef mine(path):\n" + BODY
NAME = "aws_loader"
OUTSIDE_WORDS = "path is outside the project directory: src/a.py (a symbolic link whose target lies outside the project)"
WORDS = "cannot read src/a.py: a symbolic link that leads outside the project"
CONSEQUENCE = ("its names, imports and bodies are not in the scan's results and no check of another file reads it, so a "
               "duplicate body with it is not found and a dependency cycle through its imports is not seen")
CHECKS = ("dependency", "duplication", "duplicate_content", "dependency_cycle", "naming", "pattern", "test_presence")
RECORD = Cut(cause="not_read", rule="source", words=WORDS, consequence=CONSEQUENCE, checks=CHECKS, source="src/a.py")
NOTE = f"{WORDS}; {CONSEQUENCE}"
SAME_BODY = "function 'mine' (lines 5-14, 10 lines) has the same body as 'aws_loader' in "


def _object(cut: Cut) -> dict:
    return {"cause": cut.cause, "rule": cut.rule, "words": cut.words, "consequence": cut.consequence,
            "checks": list(cut.checks), "file": cut.file, "source": cut.source, "covers": cut.covers, "at": cut.at,
            "limit": cut.limit, "measure": cut.measure, "note": visible(cut.note())}


def _example(tmp_path, *, inside: bool = False):
    """The designer's example: proj/src/a.py a link to ../../outside/x.py (inside: to ../lib/x.py, a file of the
    project), proj/src/b.py with the same body as x.py's aws_loader; the project root"""
    project, outside = tmp_path / "work" / "proj", tmp_path / "outside"
    (project / "src").mkdir(parents=True)
    (project / "pyproject.toml").write_text("", encoding="utf-8")
    (project / "src" / "b.py").write_text(MINE, encoding="utf-8")
    if inside:
        (project / "lib").mkdir()
        (project / "lib" / "x.py").write_text(TARGET, encoding="utf-8")
        os.symlink("../lib/x.py", project / "src" / "a.py")
    else:
        outside.mkdir()
        (outside / "x.py").write_text(TARGET, encoding="utf-8")
        os.symlink("../../../outside/x.py", project / "src" / "a.py")
    return project


def _cli(argv, monkeypatch, capsys, cwd):
    from headrace import cli
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr()


def _tool(name):
    from headrace.tools import get_all_tools
    return next(tool for tool in get_all_tools() if tool.get_name() == name)


def _nothing_of_the_target(text: str, tmp_path) -> None:
    assert NAME not in text and "x.py" not in text and str(tmp_path / "outside") not in text, text


def _entry(project_map, rel):
    return next(entry for entry in project_map["files"] if entry["path"] == rel)


# ---------- the scan's map: the link is listed, named as a link not read, and nothing of its target is in it ----------

def test_the_scan_names_the_link_as_not_read_and_takes_nothing_of_its_target(tmp_path):
    from headrace import Headrace
    project = _example(tmp_path)
    project_map = Headrace(str(project)).scan_project()
    entry = _entry(project_map, "src/a.py")
    assert entry["functions"] == [] and "content_hashes" not in entry, entry
    assert entry.get("cuts") == [RECORD.as_entry()], entry
    assert not (project_map.get("imports") or {}).get("src/a.py"), project_map.get("imports")
    _nothing_of_the_target(json.dumps(project_map), tmp_path)


def test_the_finding_of_another_file_takes_nothing_of_it_and_names_the_link_not_read(tmp_path, monkeypatch, capsys):
    """His condition: "no name, import or body of the target enters the map, including the finding on src/b.py\""""
    project = _example(tmp_path)
    code, captured = _cli(["check", "src/b.py", "--format", "json"], monkeypatch, capsys, project)
    answer = json.loads(captured.out)
    assert not [v for v in answer["violations"] if v["type"] == "duplicate_content"], answer["violations"]
    assert _object(RECORD) in (answer.get("skips") or []), answer.get("skips")
    assert answer["skipped_checks"].count(NOTE) == 1, answer["skipped_checks"]
    _nothing_of_the_target(captured.out + captured.err, tmp_path)


def test_check_of_the_project_gives_the_path_finding_and_the_record_and_nothing_of_the_target(tmp_path, monkeypatch,
                                                                                               capsys):
    project = _example(tmp_path)
    code, captured = _cli(["check", ".", "--format", "json"], monkeypatch, capsys, project)
    answer = json.loads(captured.out)
    assert [(v["type"], v["message"]) for v in answer["violations"] if v.get("file") == "src/a.py"] == [
        ("path", OUTSIDE_WORDS)], answer["violations"]
    assert _object(RECORD) in (answer.get("skips") or []), answer.get("skips")
    _nothing_of_the_target(captured.out + captured.err, tmp_path)


def test_report_names_the_link_not_read_and_nothing_of_the_target(tmp_path, monkeypatch, capsys):
    project = _example(tmp_path)
    code, captured = _cli(["report", ".", "--format", "json"], monkeypatch, capsys, project)
    assert _object(RECORD) in (json.loads(captured.out).get("skips") or []), captured.out
    _nothing_of_the_target(captured.out + captured.err, tmp_path)


@pytest.mark.parametrize("name, arguments", [
    ("scan_project", {"detail": "full"}),
    ("scan_project", {}),
    ("dependency_report", {}),
    ("analyze_architecture", {}),
    ("check_project", {"detail": "full"}),
])
def test_every_mcp_answer_built_from_the_map_names_the_link_not_read_and_nothing_of_the_target(tmp_path, name,
                                                                                               arguments):
    from headrace import Headrace
    from headrace.core_road import road
    project = _example(tmp_path)
    with road():
        answer = _tool(name).execute_tool(Headrace(str(project)), arguments)
    assert [(r["cause"], r["rule"], r["source"]) for r in answer.get("skips") or []
            if r["source"] == "src/a.py"] == [("not_read", "source", "src/a.py")], answer.get("skips")
    assert NOTE in (answer.get("skipped_checks") or []), answer.get("skipped_checks")
    _nothing_of_the_target(json.dumps(answer, default=str), tmp_path)


# ---------- his rule 3: two outputs of one file give one answer ----------

def test_the_check_of_the_link_and_the_scan_give_one_answer(tmp_path, monkeypatch, capsys):
    """The check of src/a.py refuses it with the path finding; the scan does not read it and says why in the same
    reason (the one judgement of inside the project, project_place.contains); neither holds anything of the target"""
    from headrace import Headrace
    from headrace.core_road import road
    project = _example(tmp_path)
    code, captured = _cli(["check", "src/a.py", "--format", "json"], monkeypatch, capsys, project)
    checked = json.loads(captured.out)
    assert [(v["type"], v["message"]) for v in checked["violations"]] == [("path", OUTSIDE_WORDS)] and code == 1
    with road():
        scanned = _tool("scan_project").execute_tool(Headrace(str(project)), {"detail": "full"})
    entry = _entry(scanned, "src/a.py")
    assert entry["functions"] == [] and entry.get("function_lines") == {}, entry
    [record] = [r for r in scanned.get("skips") or [] if r["source"] == "src/a.py"]
    assert record["words"] == WORDS and "a symbolic link" in OUTSIDE_WORDS and "outside the project" in OUTSIDE_WORDS
    _nothing_of_the_target(captured.out + json.dumps(scanned, default=str), tmp_path)


# ---------- the twins: a link inside the project, and a directory link named on the command line ----------

def test_a_link_whose_target_lies_inside_the_project_is_read_as_before(tmp_path, monkeypatch, capsys):
    from headrace import Headrace
    project = _example(tmp_path, inside=True)
    project_map = Headrace(str(project)).scan_project()
    entry = _entry(project_map, "src/a.py")
    assert entry["functions"] == [NAME] and not entry.get("cuts"), entry
    code, captured = _cli(["check", "src/b.py", "--format", "json"], monkeypatch, capsys, project)
    answer = json.loads(captured.out)
    assert [v for v in answer["violations"] if v["type"] == "duplicate_content" and SAME_BODY in v["message"]], \
        answer["violations"]
    assert not [r for r in answer.get("skips") or [] if r["rule"] == "source"], answer.get("skips")


def test_a_directory_link_named_on_the_command_line_is_resolved_and_its_files_are_read(tmp_path, monkeypatch, capsys):
    """His item 3 of the four (a directory link named as the target of check is resolved, as on main): the directory
    reached is the project, under its own root, and the scan reads its files (a duplicate body between two of them is
    found), with no path finding and no record of a link not read"""
    project, shared = tmp_path / "proj", tmp_path / "shared"
    (project / "src").mkdir(parents=True)
    (project / "pyproject.toml").write_text("", encoding="utf-8")
    (project / "src" / "b.py").write_text(MINE, encoding="utf-8")
    shared.mkdir()
    (shared / "x.py").write_text(TARGET, encoding="utf-8")
    (shared / "y.py").write_text(MINE, encoding="utf-8")
    os.symlink("../shared", project / "shared")
    code, captured = _cli(["check", "shared", "--format", "json"], monkeypatch, capsys, project)
    answer = json.loads(captured.out)
    assert not [v for v in answer.get("violations", []) if v.get("type") == "path"], captured.out
    assert [v for v in answer.get("violations", []) if v.get("type") == "duplicate_content" and NAME in v["message"]], \
        captured.out
    assert not [r for r in answer.get("skips") or [] if r["rule"] == "source"], answer.get("skips")
    assert code == 0, (code, captured.out, captured.err)


# ---------- the one place: the kind the scan reads with, and the record of a refusal ----------

def test_the_row_of_a_source_file_follows_a_link_only_inside_the_project_and_says_one_it_does_not_read():
    """One fact in one place (the lead's ruling on the other readers): the row "source" itself, which every reader of
    a source file reads with"""
    from headrace import repository_files
    row = repository_files.FILE_KINDS["source"]
    assert row.links == repository_files.INSIDE and row.says_not_held is True and not row.named
    assert [name for name, kind in repository_files.FILE_KINDS.items() if kind.says_not_held] == ["source"]
    assert not hasattr(repository_files, "listed_source_kind")


def test_only_a_refusal_because_the_project_does_not_hold_the_file_is_the_record():
    from headrace.repository_files import (LEADS_OUTSIDE, LINK_OUTSIDE, OUTSIDE, PATH_OUTSIDE, TOO_LARGE,
                                           UNREADABLE, Refusal, not_held_record)
    assert not_held_record(Refusal(LINK_OUTSIDE, "src/a.py", LEADS_OUTSIDE)) == RECORD
    assert not_held_record(Refusal(OUTSIDE, "src/a.py", PATH_OUTSIDE)) == RECORD._replace(
        words="cannot read src/a.py: a path that leads outside the project")
    assert not_held_record(Refusal(TOO_LARGE, "src/a.py", "larger than 64 bytes", 64)) is None
    assert not_held_record(Refusal(UNREADABLE, "src/a.py", "Permission denied")) is None
    assert not_held_record(None) is None


def test_the_record_names_its_checks_by_the_words_the_exemptions_use():
    from headrace.core_findings import EXEMPTIBLE
    from headrace.repository_files import NOT_HELD_CHECKS
    assert NOT_HELD_CHECKS == CHECKS and set(NOT_HELD_CHECKS) <= set(EXEMPTIBLE)
