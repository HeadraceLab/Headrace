"""A path the second opinion's command names under a directory that cannot be searched (IT-1, invariant C of stream
three-files, class C; the lead's ruling of 2026-12-02 on the sites the guard found in so-answers' files): whether it
is there, and whether it is a directory, cannot be told. Each reader asks unsearchable.presence and takes its own
stricter side (a mistake never loosens the gate; a silence never reads as a pass): the floor closes such a path as
a DIRECTORY with everything below it, listed as written; rules check's reading of what the command loads keeps it as
a file, so the directory that holds it must be closed whole before rules check is silent. With the directory
readable again, today's reading. No provider runs here."""
import os
import stat
import sys
from types import SimpleNamespace

import pytest

from headrace.core_second_opinion_closed import closed_reason, protected_list
from headrace.core_second_opinion_lines import program_line

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes: a directory locked by its mode")
PY = sys.executable
SCRIPT = "locked/sub/run.py"


def _project(tmp_path):
    root = tmp_path / "p"
    (root / "locked" / "sub").mkdir(parents=True)
    (root / SCRIPT).write_text("VALUE = 1\n", encoding="utf-8")
    (root / "src").mkdir()
    (root / "src" / "a.py").write_text("VALUE = 1\n", encoding="utf-8")
    return root


def _while_locked(root, read):
    (root / "locked").chmod(0)
    try:
        if os.access(root / "locked", os.R_OK):
            pytest.skip("a root user searches every directory")
        return read()
    finally:
        (root / "locked").chmod(stat.S_IRWXU)


@pytest.mark.parametrize("element", [SCRIPT, "--data=" + SCRIPT], ids=["argument", "option-value"])
def test_the_floor_closes_a_path_it_cannot_tell_as_a_directory(tmp_path, element):
    root = _project(tmp_path)
    opinion = SimpleNamespace(command=[PY, "-I", element], settings={})
    listed, below = _while_locked(root, lambda: (protected_list(opinion, root),
                                                 closed_reason(opinion, root, SCRIPT + "/x.py", SCRIPT + "/x.py")))
    assert listed == [SCRIPT + "/"], listed
    assert below is not None, below
    assert protected_list(opinion, root) == [SCRIPT], "readable again: the file itself"
    assert closed_reason(opinion, root, "src/a.py", "src/a.py") is None


def test_rules_check_is_not_silent_on_a_script_it_cannot_tell(tmp_path):
    """the script's directory is not closed whole: whether the program loads code beside it cannot be told"""
    root = _project(tmp_path)
    command = [PY, SCRIPT]
    locked = _while_locked(root, lambda: program_line(command, {}, root))
    assert locked is not None and locked[0] == "cannot", locked
    assert program_line(command, {}, root) == locked, "readable again: the same line"
