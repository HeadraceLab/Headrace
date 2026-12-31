"""The notes kept with the things a guard keeps (line R-C; the lead's ruling A of 2026-12-18): a result names what the
readers of its own check refused, and the notes of the kept things it uses (the scan's detection, the scan's map),
kept by their owner and as old as their data. A project reached through a link to its directory gives the same notes
(k-02's case, on the guard); two kept things that refused one file with different words both name it (k-04 in the new
form); the notes in hand of a check that raises are not carried into a later check (k-06)."""
import os

import pytest

from headrace import Headrace
from headrace.result_notes import note_in_hand

COMPOSER_DETECTION = ("cannot read composer.json: not a regular file; its autoload tables are not used to tell the "
                      "project's languages")
COMPOSER_PHP = "cannot read composer.json: not a regular file; its autoload tables are not used to resolve PHP imports"


def _php_project(root):
    (root / ".git").mkdir(parents=True)
    (root / "src").mkdir()
    (root / "src" / "A.php").write_text("<?php\nnamespace App;\nclass A {}\n", encoding="utf-8")
    (root / "composer.json").mkdir()
    return root


def test_a_project_reached_through_a_link_to_its_directory_gives_the_same_notes(tmp_path):
    real = _php_project(tmp_path / "real" / "p")
    link = tmp_path / "link"
    try:
        os.symlink(tmp_path / "real", link)
    except OSError:
        pytest.skip("cannot make a symbolic link here")
    by_real = Headrace(str(real)).check_file("src/A.php").skipped_checks
    by_link = Headrace(str(link / "p")).check_file("src/A.php").skipped_checks
    assert COMPOSER_PHP in by_real
    assert [n for n in by_link if "composer.json" in n] == [n for n in by_real if "composer.json" in n]


def test_two_kept_things_that_refused_one_file_with_different_words_both_name_it(tmp_path):
    """Detection (kept with the guard) and the scan's PHP model (kept with the scan's map) read composer.json, each
    for its own use; refused, each names it in its own words in a result that used both"""
    root = _php_project(tmp_path / "p")
    skipped = Headrace(str(root)).check_file("src/A.php").skipped_checks
    assert skipped.count(COMPOSER_DETECTION) == 1, skipped
    assert skipped.count(COMPOSER_PHP) == 1, skipped


def test_the_notes_in_hand_of_a_check_that_raises_are_not_carried_into_a_later_check(tmp_path, monkeypatch):
    """A check that ends by an exception takes its notes in hand with it: nothing carries them after it, and a later
    check of the same guard does not name them"""
    from headrace import core
    (tmp_path / ".git").mkdir()
    (tmp_path / "a.py").write_text("X = 1\n", encoding="utf-8")
    words = "a.py: a bound was reached in the given code; that part is not checked"
    real = core.CoreChecker._prepared_source

    def prepared(self, rel, code, language, project_map):
        if "BOUND" in code:
            note_in_hand(words)
            raise RuntimeError("the check raises after its note")
        return real(self, rel, code, language, project_map)
    monkeypatch.setattr(core.CoreChecker, "_prepared_source", prepared)
    guard = Headrace(str(tmp_path))
    with pytest.raises(RuntimeError):
        guard.check_new_code("a.py", "BOUND = 1\n")
    assert note_in_hand("after the check") is False
    assert words not in guard.check_new_code("a.py", "Y = 2\n").skipped_checks


def test_a_files_result_inside_a_directory_check_equals_that_file_checked_alone(tmp_path, monkeypatch, capsys):
    """A file's result names what its own check met and the kept things it used, never what another file's check met
    before it (the lead's ruling A, condition 1): its skipped_checks inside `check .` equal those of `check <file>`"""
    import json
    import sys
    from headrace import cli, core
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    (root / "src").mkdir()
    (root / "src" / "a.rs").write_text("pub fn a() -> i32 { 1 } // MARK\n", encoding="utf-8")
    (root / "src" / "lib.rs").write_text("pub fn b() -> i32 { 2 }\n", encoding="utf-8")
    (root / "Cargo.toml").mkdir()
    monkeypatch.chdir(root)
    words = "src/a.rs: a bound was reached in this file's check"
    real = core.CoreChecker._prepared_source

    def prepared(self, rel, code, language, project_map):
        if "MARK" in code:
            note_in_hand(words)
        return real(self, rel, code, language, project_map)
    monkeypatch.setattr(core.CoreChecker, "_prepared_source", prepared)

    def run(*argv):
        monkeypatch.setattr(sys, "argv", ["headrace", "check", *argv, "--format", "json"])
        cli.main()
        return json.loads(capsys.readouterr().out)
    whole = run(".")
    inside = {entry["file"]: entry["skipped_checks"] for entry in whole["files"]}
    for rel in ("src/a.rs", "src/lib.rs"):
        assert inside[rel] == run(rel)["skipped_checks"], rel
    assert words in inside["src/a.rs"] and words not in inside["src/lib.rs"]
    assert whole["skipped_checks"].count(words) == 1


BUDGET = "a budget was reached while the project was scanned; part of it is not used"


@pytest.fixture
def scan_note(monkeypatch):
    """A note handed while the scan builds its map (as a budget reached in the scan is handed, the lead's ruling B)"""
    from headrace import scanning
    real = scanning.build_project_map

    def build(*args, **kwargs):
        note_in_hand(BUDGET)
        return real(*args, **kwargs)
    monkeypatch.setattr(scanning, "build_project_map", build)


@pytest.mark.parametrize("road", ["check-json", "report-json", "mcp-check_project", "mcp-check_file", "mcp-scan_project",
                                  "api-check_file"])
def test_a_note_handed_from_the_scan_reaches_the_result_of_every_road(tmp_path, monkeypatch, capsys, scan_note, road):
    import io
    import json
    import sys
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    (root / "a.py").write_text("X = 1\n", encoding="utf-8")
    monkeypatch.chdir(root)
    kind, name = road.split("-", 1)
    if kind in ("check", "report"):
        from headrace import cli
        monkeypatch.setattr(sys, "argv", ["headrace", kind, *(["."] if kind == "check" else []), "--format", "json"])
        cli.main()
        out = capsys.readouterr().out
    elif kind == "mcp":
        from headrace import mcp_server
        from headrace.tools import get_all_tools
        monkeypatch.setattr(mcp_server, "_schedule_post_call_sensing", lambda guard: None)
        stream = io.StringIO()
        monkeypatch.setattr(mcp_server, "real_stdout", stream)
        arguments = {"file_path": "a.py"} if name == "check_file" else {}
        mcp_server._handle_tool_call(1, {"name": name, "arguments": arguments}, Headrace(str(root)),
                                     {t.get_name(): t for t in get_all_tools()})
        out = stream.getvalue()
    else:
        out = json.dumps(Headrace(str(root)).check_file("a.py").skipped_checks)
    assert BUDGET in out, out


def test_a_second_process_with_a_warm_disk_cache_still_names_the_refused_manifest(tmp_path):
    """The disk caches keep per-file parses of source files only; the manifests are read again in each process, so a
    second process, its scan served from the warm cache, names the refused manifest as the first did (the lead's (b))"""
    import subprocess
    import sys
    from pathlib import Path
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    (root / "src").mkdir()
    (root / "src" / "lib.rs").write_text("pub fn a() -> i32 { 1 }\n", encoding="utf-8")
    (root / "Cargo.toml").mkdir()
    src = Path(__file__).resolve().parents[1] / "src"
    child = ("import json, sys\nfrom headrace import Headrace\n"
             "print(json.dumps(Headrace(sys.argv[1]).check_file('src/lib.rs').skipped_checks))\n")
    env = dict(os.environ, PYTHONPATH=str(src))
    runs = [subprocess.run([sys.executable, "-c", child, str(root)], capture_output=True, text=True, timeout=60,
                           env=env, cwd=root) for _ in range(2)]
    assert all(run.returncode == 0 for run in runs), [run.stderr for run in runs]
    assert (root / ".headrace" / "cache").is_dir()  # the second process ran with the cache the first wrote
    for run in runs:
        assert "cannot read Cargo.toml: not a regular file; its crates are not used to resolve Rust imports" in run.stdout


NAMESPACE_NOTE = "cannot read NAMESPACE: not a regular file; its exports are not known"


@pytest.mark.parametrize("call", ["scan_project", "suggest_refactoring", "get_dependency_report"])
def test_not_read_notes_outside_a_road_states_the_notes_kept_with_what_the_guard_holds(tmp_path, call):
    """Headrace.not_read_notes, asked outside a road, is a statement about the guard's data as it stands: the rules'
    notes and the notes kept with the things the guard holds (detection; the scan's kept map once one is held), not
    the memory of a collector (brief w73, ruling 4; the NAMESPACE named on 59abfcc5 and not on 448df29b)"""
    (tmp_path / ".git").mkdir()
    (tmp_path / "DESCRIPTION").write_text("Package: a\nVersion: 0.1\n", encoding="utf-8")
    (tmp_path / "NAMESPACE").mkdir()
    (tmp_path / "R").mkdir()
    (tmp_path / "R" / "a.R").write_text("f <- function() 1\n", encoding="utf-8")
    guard = Headrace(str(tmp_path))
    getattr(guard, call)()
    assert NAMESPACE_NOTE in guard.not_read_notes, guard.not_read_notes


def test_not_read_notes_outside_a_road_states_no_note_of_a_map_the_guard_no_longer_holds(tmp_path):
    """not_read_notes is a statement about the data as it stands (brief w73, ruling 4): once the scan's map is dropped
    (invalidate_cache), the notes kept with it are no longer stated (the fifth look's o5-02)"""
    (tmp_path / ".git").mkdir()
    (tmp_path / "DESCRIPTION").write_text("Package: a\nVersion: 0.1\n", encoding="utf-8")
    (tmp_path / "NAMESPACE").mkdir()
    (tmp_path / "R").mkdir()
    (tmp_path / "R" / "a.R").write_text("f <- function() 1\n", encoding="utf-8")
    guard = Headrace(str(tmp_path))
    guard.scan_project()
    assert NAMESPACE_NOTE in guard.not_read_notes, guard.not_read_notes
    guard.invalidate_cache()
    assert NAMESPACE_NOTE not in guard.not_read_notes, guard.not_read_notes


def test_a_check_that_does_not_use_the_held_map_does_not_name_its_notes(tmp_path, monkeypatch):
    """Inside a road a result names what the readers of its own check refused and the kept things it used (principle
    A; brief w73, ruling 4): MCP check_naming of a Rust file, which reads neither the scan's map nor a file of the
    project, does not name the note of a map the guard holds from an earlier scan (the fifth look's o5-03). (An R
    file would not do: R's naming check reads the package's NAMESPACE itself, and names it on a fresh guard too.)"""
    import io
    import json
    from headrace import mcp_server
    from headrace.tools import get_all_tools
    cargo = "cannot read Cargo.toml: not a regular file; its crates are not used to resolve Rust imports"
    (tmp_path / ".git").mkdir()
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "lib.rs").write_text("pub fn a() -> i32 { 1 }\n", encoding="utf-8")
    (tmp_path / "Cargo.toml").mkdir()
    guard = Headrace(str(tmp_path))
    guard.scan_project()
    assert cargo in guard.not_read_notes  # the map is held, with its note
    monkeypatch.setattr(mcp_server, "_schedule_post_call_sensing", lambda guard: None)
    out = io.StringIO()
    monkeypatch.setattr(mcp_server, "real_stdout", out)
    registry = {tool.get_name(): tool for tool in get_all_tools()}
    mcp_server._handle_tool_call(1, {"name": "check_naming", "arguments": {"code": "pub fn b() -> i32 { 2 }\n",
                                                                           "file_path": "src/lib.rs"}}, guard, registry)
    answer = json.loads(out.getvalue().strip().splitlines()[-1])
    assert not answer["result"].get("isError"), answer
    assert "cannot read Cargo.toml" not in json.dumps(answer), answer


def test_a_scan_snapshot_held_outside_a_road_brings_its_notes_to_a_check_in_it(tmp_path):
    """The held scan results bring their notes (the fourth look's o-07): a snapshot taken outside any road and a check
    made inside it name the manifest the map's build refused"""
    (tmp_path / ".git").mkdir()
    (tmp_path / "DESCRIPTION").write_text("Package: a\nVersion: 0.1\n", encoding="utf-8")
    (tmp_path / "NAMESPACE").mkdir()
    (tmp_path / "R").mkdir()
    (tmp_path / "R" / "a.R").write_text("f <- function() 1\n", encoding="utf-8")
    guard = Headrace(str(tmp_path))
    with guard.scan_snapshot():
        skipped = guard.check_file("R/a.R").skipped_checks
    assert NAMESPACE_NOTE in skipped, skipped
