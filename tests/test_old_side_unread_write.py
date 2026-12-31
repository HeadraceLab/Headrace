"""Code about to be written, where the last scan holds a file that it cannot read (ledger row N-439). Where it cannot be
determined whether a cycle is old, the file is written, and the answer holds one record and its line (the designer's
letter of 2026-12-27, section 2); a cycle that is certainly new is refused, and the finding names it."""
import os
import subprocess
import sys

import pytest

from cycle_commits import git, git_env  # noqa: F401  (git_env: a fixture)
from headrace import Headrace
from old_side_unread import (BASE, CANNOT, CLOSES, STAGED, TOOLS, commit, cycles, fn, judged,
                             no_word, offer, passes, project, put, records, refused, refused_as_new, says_it_once, since,
                             words, written_with_the_record)
from unread_changed_files import TRANSIENT, the_scan_refuses_the_mark  # noqa: F401  (a fixture)

pytestmark = pytest.mark.usefixtures("git_env")
tools = pytest.mark.parametrize("tool", TOOLS)
both = pytest.mark.parametrize("road", (STAGED, BASE))
A, B = fn("one", "b"), fn("two", "a")
BROKEN = fn("one", "b", broken=True)
OLD = {"a.py": BROKEN, "b.py": B}


# ---------- inputs 2, 3 and 4 ----------

@tools
def test_a_repair_is_written_with_the_record(tmp_path, tool):
    written_with_the_record(project(tmp_path, OLD), tool, "a.py", A, "a.py", "a.py", "b.py")


@tools
def test_with_the_file_whole_there_is_no_word(tmp_path, tool):
    found = offer(project(tmp_path, {"a.py": A, "b.py": B}), tool, "a.py", A + "# a comment\n")
    assert passes(tool, found) and no_word(found), found


@tools
def test_the_resolution_of_a_merge_conflict_is_written_with_the_record(tmp_path, tool):
    root = project(tmp_path, {"a.py": A, "b.py": B})
    head, body = A.split("    return b\n")
    put(root, {"a.py": f"{head}<<<<<<< HEAD\n    return b\n=======\n    return b, 1\n>>>>>>> other\n{body}"})
    written_with_the_record(root, tool, "a.py", f"{head}    return b, 1\n", "a.py", "a.py", "b.py")


@tools
def test_the_unread_file_need_not_be_the_one_written(tmp_path, tool):
    root = project(tmp_path, {"a.py": fn("one", "b"), "b.py": fn("two", "u"), "u.py": fn("three", "a", broken=True)})
    written_with_the_record(root, tool, "b.py", fn("two", "u", "a"), "u.py", "a.py", "b.py")


@tools
@pytest.mark.usefixtures("the_scan_refuses_the_mark")
def test_so_it_is_after_a_reading_that_was_stopped_by_a_limit(tmp_path, tool):
    root = project(tmp_path, {"a.py": A + TRANSIENT, "b.py": B})
    written_with_the_record(root, tool, "a.py", A, "a.py", "a.py", "b.py")


def test_an_unread_file_that_another_process_scanned(tmp_path):
    """u.py is taken from the scan cache that an earlier process wrote"""
    from pathlib import Path

    import headrace
    root = project(tmp_path, {"a.py": fn("one", "b"), "b.py": fn("two", "u"), "u.py": fn("three", "a", broken=True)})
    for name in ("a.py", "b.py", "u.py"):
        os.utime(root / name, (1_600_000_000, 1_600_000_000))
    env = dict(os.environ, PYTHONPATH=str(Path(headrace.__file__).resolve().parents[1]))
    subprocess.run([sys.executable, "-m", "headrace", "check", "."], cwd=root, env=env, capture_output=True, timeout=120)
    assert any((root / ".headrace" / "cache").rglob("*")), "the first process wrote no cache"
    written_with_the_record(root, "check_new_code", "b.py", fn("two", "u", "a"), "u.py", "a.py", "b.py")


# ---------- certainly new ----------

@tools
def test_the_cycle_named_is_the_one_that_is_new(tmp_path, tool):
    """The old text holds "import b", and nowhere the word c"""
    assert "c" not in words(BROKEN)
    root = project(tmp_path, {**OLD, "c.py": fn("three", "a")})
    refused_as_new(root, tool, "a.py", fn("one", "b", "c"), 2, "a.py", "c.py")


@tools
def test_an_import_whose_name_the_old_text_does_not_hold_is_new(tmp_path, tool):
    """Case F"""
    old = fn("one", broken=True)
    assert "b" not in words(old)
    refused_as_new(project(tmp_path, {"a.py": old, "b.py": B}), tool, "a.py", A, 1, "a.py", "b.py")


@tools
def test_an_unread_file_that_names_neither_leaves_the_cycle_new(tmp_path, tool):
    """Case G"""
    old = fn("old", broken=True)
    assert not words(old) & {"a", "b"}
    root = project(tmp_path, {"legacy.py": old, "a.py": fn("one", "legacy", "b"), "b.py": fn("two", "legacy")})
    refused_as_new(root, tool, "b.py", fn("two", "legacy", "a"), 2, "b.py", "a.py")


@tools
def test_an_unread_file_that_nothing_reaches_leaves_the_cycle_new(tmp_path, tool):
    """Case I"""
    root = project(tmp_path, {"z.py": fn("nine", broken=True), "a.py": A, "b.py": fn("two")})
    refused_as_new(root, tool, "b.py", B, 1, "b.py", "a.py")


# ---------- the level, and the switch of commits ----------

def test_with_severity_warning_there_is_no_finding_and_no_points(tmp_path):
    rules = "dependency_cycles:\n  severity: warning\n"
    whole = offer(project(tmp_path, {"a.py": A, "b.py": B}, rules=rules, name="whole"), "check_new_code", "a.py",
                  A + "# a comment\n")
    found = written_with_the_record(project(tmp_path, OLD, rules=rules), "check_new_code", "a.py", A, "a.py", "a.py", "b.py")
    assert found["risk_score"] == whole["risk_score"]


@tools
def test_the_switch_of_commits_does_not_silence_the_record(tmp_path, tool):
    root = project(tmp_path, OLD, rules="dependency_cycles:\n  commits: false\n")
    written_with_the_record(root, tool, "a.py", A, "a.py", "a.py", "b.py")


# ---------- a new cycle in two writes, and the commit after them ----------

HALF = fn("one", "c", broken=True)
C = fn("three", "a")


def test_open_n293_the_first_of_two_writes_has_no_word(tmp_path):
    """OPEN, NOT RIGHT: N-293. The new file closes a cycle with the unread a.py, and nothing says so"""
    found = offer(project(tmp_path, {"a.py": HALF}), "safe_write", "c.py", C)
    assert found["action"] == "written" and no_word(found), found


@tools
def test_the_second_write_has_the_record(tmp_path, tool):
    root = project(tmp_path, {"a.py": HALF})
    assert offer(root, "safe_write", "c.py", C)["action"] == "written"
    written_with_the_record(root, tool, "a.py", fn("one", "c"), "a.py", "a.py", "c.py")


WRITTEN = {"a.py": fn("one", "c"), "c.py": C}


@pytest.mark.parametrize("old", [fn("one", "c"), HALF], ids=["HEAD whole", "HEAD broken too"])
def test_the_commit_of_both_writes_is_refused_as_new(tmp_path, monkeypatch, capsys, old):
    """c.py is not in HEAD, whatever a.py was there (case C)"""
    root = project(tmp_path, {"a.py": old}, change=WRITTEN)
    code, found = since(monkeypatch, capsys, root)
    assert len(cycles(found)) == 1 and CLOSES.search(cycles(found)[0]["message"]) and code == 1
    assert cycles(found)[0]["severity"] == "error"


@both
def test_with_the_first_write_committed_between_it_cannot_be_determined(tmp_path, monkeypatch, capsys, road):
    root = project(tmp_path, {"a.py": HALF})
    put(root, {"c.py": C})
    commit(root)
    put(root, {"a.py": fn("one", "c")})
    git(root, "add", "-A")
    refused(judged(monkeypatch, capsys, root, road), "a.py", "a.py", "c.py")


@tools
def test_after_the_write_there_is_no_word(tmp_path, tool):
    root = project(tmp_path, OLD)
    put(root, {"a.py": A})
    found = offer(root, tool, "a.py", A + "# a comment\n")
    assert passes(tool, found) and no_word(found), found


# ---------- two unread files, resolved one after the other ----------

BOTH_UNREAD = {"a.py": BROKEN, "b.py": fn("two", "a", broken=True)}


@tools
def test_the_first_of_two_unread_files_is_written_with_no_word(tmp_path, tool):
    found = offer(project(tmp_path, BOTH_UNREAD), tool, "a.py", A)
    assert passes(tool, found) and no_word(found), found


@tools
def test_the_second_is_written_with_the_record(tmp_path, tool):
    root = project(tmp_path, BOTH_UNREAD)
    put(root, {"a.py": A})
    written_with_the_record(root, tool, "b.py", B, "b.py", "a.py", "b.py")


# ---------- a file without permission ----------

no_modes = pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0,
                              reason="POSIX modes of a user that they apply to")


def _locked_offer(tmp_path, tool, mode, b=B):
    root = project(tmp_path, {"a.py": A, "b.py": b})
    place, text = root / "a.py", A + "# a comment\n"
    try:
        place.chmod(mode)
        found = offer(root, tool, "a.py", text)
    finally:
        place.chmod(0o644)
    return found, place.read_text(encoding="utf-8")


@no_modes
def test_a_file_that_may_not_be_read_may_have_imported_any(tmp_path):
    found, _ = _locked_offer(tmp_path, "check_new_code", 0)
    assert passes("check_new_code", found), found
    says_it_once(found, "a.py", "a.py", "b.py")


@no_modes
def test_the_write_of_such_a_file_fails_with_no_finding_of_a_cycle(tmp_path):
    """safe_write replaces no file that is read-only, with a cycle or without. The answer of a failed write holds the check made
    before it, and so the record, under "check" alone: the two lists at its top are empty, as for any record of a write that failed"""
    found, now = _locked_offer(tmp_path, "safe_write", 0)
    assert found["action"] == "failed" and not CLOSES.search(str(found)) and now == A, found
    says_it_once(found["check"], "a.py", "a.py", "b.py")
    assert found["skips"] == found["skipped_checks"] == [], found


@no_modes
def test_with_the_permission_it_is_written_with_no_word(tmp_path):
    found, now = _locked_offer(tmp_path, "safe_write", 0o644)
    assert found["action"] == "written" and no_word(found) and now == A + "# a comment\n", found


@no_modes
@pytest.mark.parametrize("tool", ["check_new_code", "safe_write"])
def test_without_a_cycle_such_a_file_has_no_word_and_is_not_replaced_either(tmp_path, tool):
    """b.py imports nothing: the failure of the write is not the cycle check's"""
    found, now = _locked_offer(tmp_path, tool, 0, b=fn("two"))
    assert no_word(found) and now == A, found
    if tool == "safe_write":
        assert found["action"] == "failed" and "read-only" in found["message"], found
    else:
        assert passes(tool, found), found


# ---------- the names, before a write ----------

CAFE = "caf\u00e9"
SAID = {
    "a name that is not ASCII": ({"a.py": fn("one", CAFE).encode("latin-1"), f"{CAFE}.py": B}, fn("one", CAFE), ("a.py",)),
    "a package, by the name of its directory": (
        {"a.py": fn("one", "pkg", broken=True), "pkg/__init__.py": B}, fn("one", "pkg"), ("a.py", "pkg/__init__.py")),
    "a text with NULs": ({"a.py": A.encode("utf-16-le"), "b.py": B}, A, ("a.py", "b.py")),
}


@pytest.mark.parametrize("case", SAID)
def test_an_import_that_the_old_file_may_have_had(tmp_path, case):
    files, text, named = SAID[case]
    written_with_the_record(project(tmp_path, files), "check_new_code", "a.py", text, "a.py", *named)


# ---------- several groups in one write (the order's section 9, point 4) ----------

@pytest.mark.parametrize("text", ["", "# a package\n"], ids=["empty", "a comment"])
def test_a_group_that_does_not_hold_the_written_file_is_still_judged(tmp_path, text):
    """A new __init__.py changes where the imports of the files beside it lead (R13 of the order)"""
    root = project(tmp_path, {"lib/other.py": "import d.x\n", "lib/d/x.py": "import other\n"})
    found = offer(root, "check_new_code", "lib/d/__init__.py", text)
    assert not passes("check_new_code", found) and len(cycles(found)) == 1, found
    assert cycles(found)[0]["file"] == "lib/d/__init__.py" and CANNOT not in str(found)
    assert "lib/d/x.py -> lib/other.py -> lib/d/x.py" in cycles(found)[0]["message"]


# ---------- the record, and its sentence whole ----------

def test_the_record_of_a_write(tmp_path):
    """Its files are in the Python API's record; an MCP answer leaves them out of every record"""
    root = project(tmp_path, OLD)
    record = records(offer(root, "check_new_code", "a.py", A))[0]
    assert (record["cause"], record["rule"], record["file"], record["source"]) == ("error", "old side of the cycle step", "", "")
    held = [each for each in Headrace(str(root)).check_new_code("a.py", A).skips if CANNOT in each.note()]
    assert [(each.rule, each.files) for each in held] == [(record["rule"], ("a.py", "b.py"))]
    assert record["note"].startswith(
        "it cannot be determined whether a.py, b.py already depended on each other in a circular dependency before this change: "
        "a.py could not be read as it was before this change (SyntaxError: "), record["note"]
    assert record["note"].endswith("); no finding is made of it"), record["note"]


def test_a_file_exempt_from_the_check_has_no_record(tmp_path):
    """As with the record of content the scan cannot read: before a write an exemption covers it"""
    rules = "exemptions:\n  - pattern: a.py\n    reason: test\n    checks: [dependency_cycle]\n"
    found = offer(project(tmp_path, OLD, rules=rules), "check_new_code", "a.py", A)
    assert passes("check_new_code", found) and no_word(found), found


def test_the_record_holds_an_unread_file_that_is_no_member_of_the_group(tmp_path):
    root = project(tmp_path, {"a.py": fn("one", "b"), "b.py": fn("two", "u"), "u.py": fn("three", "a", broken=True)})
    held = [each for each in Headrace(str(root)).check_new_code("b.py", fn("two", "a")).skips if CANNOT in each.note()]
    assert [each.files for each in held] == [("a.py", "b.py", "u.py")]

