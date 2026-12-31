"""The weak C++ steps weigh the counts (follow-up ruling X1 of 2026-11-13): the generic Make/Bazel build file at the
root, the C++ source in the root and the C++ build file one or two levels below make C++ the primary language only
when the detection walk counts at least as many C++ files as Python files; otherwise detection goes on as if the step
had not hit, and C++ is in the set of project languages, confirmed at the directory the weak step found"""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.detected_languages import detect_languages
from headrace.utils import detect_language

SIX_PY = [f"pkg/m{i}.py" for i in range(1, 7)]


def _write(root: Path, files) -> Path:
    for rel in files:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x = 1\n" if rel.endswith(".py") else "", encoding="utf-8")
    return root


def _both(root):
    found = detect_languages(root, gitignore=None)
    return detect_language(root, gitignore=None), found.primary, found.languages, found.markers


@pytest.mark.parametrize("files, at", [
    (["Makefile", "native/ext.cpp"], "."),           # the designer's case: a root Makefile, the C++ file one level down
    (["Makefile", "ext.cpp"], "."),
    (["ext.cpp"], "."),                              # the root C++ source alone
    (["BUILD.bazel", "native/ext.cc"], "."),
    (["GNUmakefile", "native/ext.cxx"], "."),
    (["src/Makefile", "src/ext.cpp"], "src"),        # the C++ build file one level below
    (["a/b/Makefile", "a/ext.cpp"], "a/b"),          # two levels below
])
def test_more_python_files_make_a_python_project_with_a_cpp_part(tmp_path, files, at):
    root = _write(tmp_path, SIX_PY + files)
    assert _both(root) == ("python", "python", ("python", "cpp"), {"python": ".", "cpp": at})


@pytest.mark.parametrize("files", [
    ["Makefile", "native/ext.cpp"], ["ext.cpp"], ["src/Makefile", "src/ext.cpp"]])
@pytest.mark.parametrize("python_files", [0, 1])
def test_as_many_cpp_files_as_python_files_keep_cpp(tmp_path, files, python_files):
    root = _write(tmp_path, SIX_PY[:python_files] + files)
    detected, primary, languages, _ = _both(root)
    assert (detected, primary, languages) == ("cpp", "cpp", ("cpp",))


def test_headers_count_with_the_cpp_files_as_the_walk_counts_them(tmp_path):
    root = _write(tmp_path, SIX_PY[:2] + ["Makefile", "native/ext.cpp", "native/ext.h"])
    assert _both(root)[:3] == ("cpp", "cpp", ("cpp",))


def test_a_strong_cpp_marker_is_read_as_today(tmp_path):
    root = _write(tmp_path, SIX_PY + ["CMakeLists.txt", "native/ext.cpp"])
    assert _both(root)[:3] == ("cpp", "cpp", ("cpp",))


def test_another_languages_marker_is_read_as_today(tmp_path):
    root = _write(tmp_path, SIX_PY + ["pyproject.toml", "Makefile", "native/ext.cpp"])
    assert _both(root)[:3] == ("python", "python", ("python",))


def test_detection_goes_on_after_a_weak_step_that_does_not_win(tmp_path):
    """The root C++ source comes before the C# project one level below: with more Python files the C# fallback
    decides, and C++ stays in the set"""
    root = _write(tmp_path, SIX_PY + ["ext.cpp", "src/App/App.csproj", "src/App/Program.cs"])
    detected, primary, languages, markers = _both(root)
    assert (detected, primary) == ("csharp", "csharp")
    assert "cpp" in languages and markers["cpp"] == "."


def test_the_cpp_files_of_the_python_project_are_checked(tmp_path):
    root = _write(tmp_path, SIX_PY + ["Makefile", "native/ext.cpp"])
    guard = Headrace(str(root))
    assert guard.languages == ("python", "cpp")
    result = guard.check_file("native/ext.cpp")
    assert not any(note.startswith("all checks") for note in result.skipped_checks), result.skipped_checks
    assert not any(note.startswith("all checks") for note in guard.check_file("pkg/m1.py").skipped_checks)


def test_a_walk_the_budget_stops_keeps_cpp_as_before(tmp_path):
    """No counts, no weighing: the weak step decides as it did before the ruling, and the stop is reported"""
    root = _write(tmp_path, SIX_PY + ["Makefile", "native/ext.cpp"])
    found = detect_languages(root, gitignore=None, budget=3)
    assert (found.primary, found.languages, found.truncated) == ("cpp", ("cpp",), True)


def test_the_readme_describes_the_weighing():
    readme = (Path(__file__).resolve().parent.parent / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert ("identify C++ when the C++ files within five directory levels of the root, headers included, are at least "
            "as many as the Python files there, and otherwise detection goes on with the next rule and C++ joins the "
            "project as a second language whose files are scanned and checked") in readme
