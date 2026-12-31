"""The MCP safe_write takes skipped_checks and skips from one computation (findings join1-1 and k3road-5): the notes
of every name the write is judged under (the name written, then the place a link reaches) come with the records of
the cuts among them, so that every record's note is among skipped_checks once, every line of a cut has its record,
and skips_count counts them."""
import os

import pytest

ROLE_NOTE = ("src/gen/CMakeCache.txt: marks src/gen as a CMake build tree, a directory the scan does not enter; no "
             "file under it is checked")


def _tool(name):
    from headrace.tools import get_all_tools
    return next(tool for tool in get_all_tools() if tool.get_name() == name)


def _agree(answer):
    """Each record's note is among skipped_checks exactly once, and the count is that of the records"""
    for record in answer["skips"]:
        assert answer["skipped_checks"].count(record["note"]) == 1, record["note"]
    assert answer["skips_count"] == len(answer["skips"])


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symbolic links")
def test_a_write_through_a_link_in_a_switched_off_directory_gives_the_record_of_its_line(tmp_path):
    from headrace import Headrace
    root = tmp_path / "p"
    (root / "src" / "gen").mkdir(parents=True)
    (root / "src" / "models").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src" / "gen" / "CMakeCache.txt").write_text("", encoding="utf-8")
    (root / "src" / "models" / "a.py").write_text("X = 0\n", encoding="utf-8")
    try:
        os.symlink(os.path.join("..", "models", "a.py"), root / "src" / "gen" / "a.py")
    except OSError:
        pytest.skip("this system makes no symbolic link")
    answer = _tool("safe_write").execute_tool(Headrace(str(root)), {"file_path": "src/gen/a.py", "content": "X = 1\n"})
    assert answer["action"] == "written", answer
    assert ROLE_NOTE in answer["skipped_checks"], answer["skipped_checks"]
    assert [record["note"] for record in answer["skips"] if record["cause"] == "role"] == [ROLE_NOTE]
    _agree(answer)


def test_a_plain_write_s_notes_and_records_agree(tmp_path):
    from headrace import Headrace
    root = tmp_path / "q"
    root.mkdir()
    (root / "Cargo.toml").write_text('[package]\nname = "a"\nversion = "0.1.0"\n', encoding="utf-8")
    (root / "sub" / "Cargo.toml").mkdir(parents=True)  # a manifest not read: a record of its own
    (root / "src").mkdir()
    (root / "src" / "lib.rs").write_text("pub fn f() {}\n", encoding="utf-8")
    answer = _tool("safe_write").execute_tool(Headrace(str(root), language="rust"),
                                              {"file_path": "src/lib.rs", "content": "pub fn g() {}\n"})
    assert answer["action"] == "written", answer
    # the line of the manifest not read and its record come together, or neither (the notes worked out before the
    # write read the manifests only when a note depends on them)
    cut_lines = [note for note in answer["skipped_checks"] if note.startswith("cannot read sub/Cargo.toml")]
    assert [record["note"] for record in answer["skips"]] == cut_lines
    _agree(answer)
