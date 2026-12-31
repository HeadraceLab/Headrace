"""The notes about the rules files stand once at the top of the MCP tool check_project (the designer's answer 20 (c)
of 2026-12-22, with his condition; design K6, C2b; the lead's rulings LR-W K6 2 and of 2026-12-23 on items 1, 2 and 15).

A note of a setting of the rules the loader did not read as written (config_manager.not_read_notes) is about the rules
files, not about any one file. In both forms of check_project the top of the answer gives each such note once, as it
did; each entry of files no longer repeats them and gives notes_at_top_count, the number of them its file's result
names, a key of its own beside skips_at_top_count (which keeps counting records only). The other notes every result
lists stay in each entry. The command line's JSON, report --format json and the SARIF log, and the answers of one
file, stay complete: every note in every entry ("the CLI JSON and SARIF carry the full contract")."""
import json
import sys

import pytest

KEYS = 25


def _rules(keys=KEYS, extra=""):
    """A rules file with keys unknown top-level keys (one note each) and a value the loader falls back from"""
    return "".join(f"unknown_{index:03d}: 1\n" for index in range(keys)) + "scan:\n  js_aliases: maybe\n" + extra


# b.py fails (an error of a custom pattern), so that the summary of check_project lists its entry
FAILING = "forbidden_patterns:\n  custom:\n    - id: no-g\n      regex: 'def g'\n      severity: error\n"


def _tree(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _project(root, count=2, keys=KEYS, extra=""):
    files = {".headrace/rules.yaml": _rules(keys, extra), "a.py": "def f():\n    return 1\n",
             "b.py": "import a\n\n\ndef g():\n    return 2\n"}
    files.update({f"m{index:03d}.py": f"def h{index}():\n    return {index}\n" for index in range(count - 2)})
    return _tree(root, files)


def _guard(root):
    from headrace import Headrace
    return Headrace(str(root), language="python")


def _tool(name):
    from headrace.tools import get_all_tools
    return next(tool for tool in get_all_tools() if tool.get_name() == name)


def _check_project(root, detail):
    return _tool("check_project").execute_tool(_guard(root), {"detail": detail})


def _loader_notes(root):
    return _guard(root)._config_manager.not_read_notes


def _cli(root, monkeypatch, capsys, *args):
    from headrace.cli import main
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    try:
        main()
    except SystemExit:
        pass
    return capsys.readouterr().out


@pytest.fixture
def unbounded(monkeypatch):
    """The MCP bound of the lists (C2c, SKIPS_SHOWN) lifted, for the tests of where a note stands: the bound is held by
    tests/test_mcp_notes_bounded.py (finding k6c2-3)"""
    import headrace.core_result_json as result_json
    monkeypatch.setattr(result_json, "SKIPS_SHOWN", 10 ** 6)


@pytest.fixture
def project(tmp_path):
    return _project(tmp_path / "p")


def test_the_project_has_the_notes_about_the_rules(project):
    """The input of every test below: the loader names 26 settings not read (a pin: green on the base by intent)"""
    notes = _loader_notes(project)
    assert len(notes) == KEYS + 1 and any("js_aliases" in note for note in notes)


@pytest.mark.parametrize("detail", ["full", "summary"])
def test_each_entry_counts_the_notes_about_the_rules_its_result_names(tmp_path, detail):
    """The count key: every entry gives notes_at_top_count, the number of the notes about the rules its result names,
    after skips_own_count; skips_at_top_count keeps counting records only (LR-W K6 2)"""
    root = _project(tmp_path / "p", extra=FAILING if detail == "summary" else "")
    answer, notes = _check_project(root, detail), _loader_notes(root)
    assert answer["files"], answer
    for entry in answer["files"]:
        keys = list(entry)
        assert keys[keys.index("skips_own_count") + 1] == "notes_at_top_count", keys
        assert entry["notes_at_top_count"] == len(notes) >= KEYS + 1
        assert entry["skips_at_top_count"] == 0  # no record: the notes about the rules are not records


@pytest.mark.parametrize("detail", ["full", "summary"])
def test_check_project_gives_the_notes_about_the_rules_once_at_the_top(tmp_path, detail, unbounded):
    """The top of the answer gives each note once (as it did; its first 20 since C2c); no entry repeats one"""
    root = _project(tmp_path / "p", extra=FAILING if detail == "summary" else "")
    notes = _loader_notes(root)
    answer = _check_project(root, detail)
    for note in notes:
        assert answer["skipped_checks"].count(note) == 1, note
    assert answer["files"]
    for entry in answer["files"]:
        assert not set(notes) & set(entry["skipped_checks"]), entry["file"]


def test_an_entry_keeps_its_file_s_own_notes(tmp_path):
    """The twin: a note of the file's own check with no record stays in its entry, the others' entries do not get it
    (a JavaScript file's function lengths are not measured without the tree-sitter extra, or are: either way the
    entry of the JavaScript file holds exactly the notes its result holds, less the notes about the rules)"""
    root = _project(tmp_path / "p")
    _tree(root, {"web/app.js": "export function f() { return 1; }\n"})
    guard = _guard(root)
    own = [note for note in guard.check_file("web/app.js").skipped_checks if note not in set(_loader_notes(root))]
    entries = {entry["file"]: entry for entry in _tool("check_project").execute_tool(guard, {"detail": "full"})["files"]}
    assert entries["web/app.js"]["skipped_checks"] == own


def test_the_entry_s_notes_and_its_count_make_its_result_s_notes(project, monkeypatch, capsys):
    """Nothing is lost: an entry's notes and notes_at_top_count add up to the notes of the same entry of
    check <dir> --format json (no record here, so no line of a record stands at the top)"""
    cli = {entry["file"]: entry for entry in json.loads(_cli(project, monkeypatch, capsys, "check", ".", "--format",
                                                             "json"))["files"]}
    for entry in _check_project(project, "full")["files"]:
        assert len(entry["skipped_checks"]) + entry["notes_at_top_count"] == len(cli[entry["file"]]["skipped_checks"])


def test_the_entries_hand_the_notes_about_the_rules_to_the_one_judge(project, monkeypatch):
    """Whose a note is, is judged by result_notes.of_the_file alone: each entry hands it the notes the top gives once
    as the loader's"""
    from headrace import result_notes
    handed = []
    real = result_notes.of_the_file

    def judge(file, notes, records, loader_notes=(), **keywords):
        handed.append(tuple(loader_notes))
        return real(file, notes, records, loader_notes, **keywords)
    monkeypatch.setattr(result_notes, "of_the_file", judge)
    _check_project(project, "full")
    assert tuple(_loader_notes(project)) in handed


def test_the_answers_grow_with_files_plus_notes(tmp_path):
    """Test 10 as the designer's answer 20 (c) replaced it (design K6): 200 unknown keys, 4 and 40 files: the MCP
    check_project (both forms) grows with files plus notes, not with files times notes"""
    notes_bytes = len(json.dumps(["unknown top-level key 'unknown_000' in .headrace/rules.yaml has no effect"] * 200))
    for detail in ("full", "summary"):
        sizes = {}
        for count in (4, 40):
            root = _project(tmp_path / f"{detail}{count}", count=count, keys=200,
                            extra="" if detail == "full" else FAILING)
            if detail == "summary":  # every file fails, so that the summary lists every entry
                _tree(root, {f"m{index:03d}.py": f"def g{index}():\n    return {index}\n" for index in range(count - 2)})
            sizes[count] = len(json.dumps(_check_project(root, detail)))
        assert sizes[40] - sizes[4] < 36 * notes_bytes / 4, (detail, sizes)


def test_the_command_line_s_json_report_and_sarif_keep_every_note_in_every_entry(project, monkeypatch, capsys):
    """A pin (green on the base by intent): the command line's contract does not move: every entry of check
    --format json, report --format json and the SARIF log's files holds every note about the rules"""
    notes = set(_loader_notes(project))
    check = json.loads(_cli(project, monkeypatch, capsys, "check", ".", "--format", "json"))
    report = json.loads(_cli(project, monkeypatch, capsys, "report", ".", "--format", "json"))
    sarif = json.loads(_cli(project, monkeypatch, capsys, "check", ".", "--format", "sarif"))
    for entries in (check["files"], report["files"], sarif["runs"][0]["invocations"][0]["properties"]["files"]):
        assert entries
        for entry in entries:
            assert notes <= set(entry["skipped_checks"]), entry["file"]


def test_an_answer_of_one_file_keeps_every_note(project, unbounded):
    """A pin (green on the base by intent): check_file and the API's check result are the result itself; C2b moves no
    note out of them (C2c bounds the MCP answer's list: the bound lifted here)"""
    notes = _loader_notes(project)
    guard = _guard(project)
    assert set(notes) <= set(guard.check_file("a.py").skipped_checks)
    assert set(notes) <= set(_tool("check_file").execute_tool(guard, {"file_path": "a.py"})["skipped_checks"])


def test_a_path_check_project_does_not_check_as_a_directory_keeps_every_note(project, unbounded):
    """A pin: the answer to a file the listing leaves out is check_file's, whole (no entry is placed; the bound of C2c
    lifted here)"""
    notes = set(_loader_notes(project))
    answer = _check_project_path(project, "missing.py")
    assert notes <= set(answer["skipped_checks"])


def _check_project_path(root, path):
    return _tool("check_project").execute_tool(_guard(root), {"detail": "full", "path": path})


def test_the_entry_of_a_path_not_checked_as_a_directory_leaves_the_rules_notes_to_the_top(project):
    """Finding b-4 (the mend of k6c2-14): a document as path is answered with check_file's not-checked result in the
    directory's form, its one entry placed as every entry: the notes about the rules stand at the top only"""
    (project / "README.md").write_text("# p\n", encoding="utf-8")
    notes = set(_loader_notes(project))
    answer = _check_project_path(project, "README.md")
    assert notes <= set(answer["skipped_checks"]) or answer["skipped_checks_count"] > len(answer["skipped_checks"])
    [entry] = answer["files"]
    assert not notes & set(entry["skipped_checks"]) and entry["notes_at_top_count"] == len(notes)
