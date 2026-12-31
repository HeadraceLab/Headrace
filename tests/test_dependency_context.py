"""The import resolution context of one project map (headrace.checkers.dependency_context, moved out of
dependency_classify by stream size-headroom with no change of behaviour): its files, the directories that hold them,
its top-level names, and the stamp of a file read for it."""
import os

from headrace.checkers.dependency_context import _file_stamp, _ImportContext


def test_the_context_knows_the_files_their_directories_and_top_level_names():
    ctx = _ImportContext(["src/pkg/mod.py", "./app.py", "", "lib/x/y.js"])
    assert ctx.files == {"src/pkg/mod.py", "app.py", "lib/x/y.js"} and ctx.known
    assert ctx.directories == {"src", "src/pkg", "lib", "lib/x"}
    assert ctx.top_names == {"src", "app", "lib"} and ctx.src_names == {"pkg"}
    assert not _ImportContext([]).known


def test_the_stamp_of_a_file_is_its_size_and_modification_time(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    status = os.stat(tmp_path / "a.py")
    assert _file_stamp(tmp_path, "a.py") == (status.st_size, status.st_mtime_ns)
    assert _file_stamp(tmp_path, "missing.py") is None and _file_stamp(None, "a.py") is None
