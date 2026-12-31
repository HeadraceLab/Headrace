"""Review round 8, E1-5: automatic project language detection.

- A project with build.gradle.kts is detected as Kotlin; it used to be detected as Java, and .kt files were
  neither scanned nor checked (since the JVM milestone the Kotlin markers come before pom.xml and build.gradle).
- With .f/.f90 files in the root, detection used to return the unsupported 'fortran'; it no longer does,
  and decides from other evidence, falling back to the default Python when there is none.
- The result is always one of the languages this tool supports (the same values as --language of the
  check command).
"""
import argparse
import itertools

import pytest

from headrace import Headrace, cli
from headrace.utils import detect_language


def _supported_languages():
    parser = cli.create_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    check = sub.choices["check"]
    return set(next(a for a in check._actions if "--language" in a.option_strings).choices)


SUPPORTED = _supported_languages()


def touch(root, *names):
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")


# ---------- Kotlin ----------

def test_only_kotlin_gradle_script_means_kotlin(tmp_path):
    touch(tmp_path, "build.gradle.kts")
    assert detect_language(tmp_path, gitignore=None) == "kotlin"


@pytest.mark.parametrize("java_marker", ["pom.xml", "build.gradle"])
def test_kotlin_gradle_script_comes_before_the_java_markers(tmp_path, java_marker):
    """The Kotlin markers come first (Java and Kotlin are one family, so only the --language value shown and the
    naming defaults of the project language depend on it, and those are the same for both); a project whose
    application code is Java only is still java (see test_review8_tails.py)"""
    touch(tmp_path, "build.gradle.kts", java_marker)
    assert detect_language(tmp_path, gitignore=None) == "kotlin"


@pytest.mark.parametrize("java_marker", ["pom.xml", "build.gradle"])
def test_java_markers_unchanged(tmp_path, java_marker):
    touch(tmp_path, java_marker)
    assert detect_language(tmp_path, gitignore=None) == "java"


@pytest.mark.parametrize("earlier", [("pyproject.toml", "python"), ("package.json", "javascript"),
                                     ("go.mod", "go")])
def test_earlier_markers_still_win_over_kotlin_script(tmp_path, earlier):
    marker, language = earlier
    touch(tmp_path, "build.gradle.kts", marker)
    assert detect_language(tmp_path, gitignore=None) == language


def test_kotlin_project_is_scanned_and_checked_as_kotlin(tmp_path):
    touch(tmp_path, "build.gradle.kts")
    source = tmp_path / "src" / "main" / "kotlin" / "App.kt"
    source.parent.mkdir(parents=True)
    source.write_text("class App {\n    fun run() {}\n}\n" + "val x = 1\n" * 600, encoding="utf-8")
    guard = Headrace(str(tmp_path))
    assert guard.language == "kotlin"
    # .kts files are build scripts, not source files: the build script itself is not scanned
    paths = [f["path"] for f in guard.scan_project()["files"]]
    assert paths == ["src/main/kotlin/App.kt"]
    # when treated as Java, .kt was not a source file and passed without any check; now the size check runs as usual
    result = guard.check_file("src/main/kotlin/App.kt")
    assert any(v.type == "size" for v in result.violations), result.violations


# ---------- Fortran ----------

@pytest.mark.parametrize("fortran_file", ["main.f", "main.f90"])
def test_fortran_sources_fall_back_to_default(tmp_path, fortran_file):
    touch(tmp_path, fortran_file)
    assert detect_language(tmp_path, gitignore=None) == "python"


@pytest.mark.parametrize("other", [("package.json", "javascript"), ("tsconfig.json", "typescript"),
                                   ("main.cpp", "cpp"), ("build.gradle.kts", "kotlin")])
def test_fortran_sources_do_not_hide_other_evidence(tmp_path, other):
    marker, language = other
    touch(tmp_path, "main.f90", marker)
    assert detect_language(tmp_path, gitignore=None) == language


def test_fortran_project_guard_reports_supported_language(tmp_path):
    touch(tmp_path, "legacy.f90")
    (tmp_path / "tool.py").write_text("def BadName():\n    return 1\n", encoding="utf-8")
    guard = Headrace(str(tmp_path))
    assert guard.language == "python"
    assert [f["path"] for f in guard.scan_project()["files"]] == ["tool.py"]


# ---------- The result is always a supported language ----------

# (each written empty: a composer.json holds no autoload table then, so it is the last PHP marker, see
# tests/test_php_detection.py for the one with autoloading)
MARKERS = ["setup.py", "pyproject.toml", "requirements.txt", "package.json", "tsconfig.json", "Cargo.toml",
           "go.mod", "pom.xml", "build.gradle", "build.gradle.kts", "Package.swift", "composer.json",
           "main.cpp", "main.cxx", "main.f", "main.f90"]


@pytest.mark.parametrize("names", [()] + [(m,) for m in MARKERS]
                         + list(itertools.combinations(["build.gradle.kts", "main.f90", "main.f", "tsconfig.json",
                                                        "main.cpp"], 2)))
def test_detected_language_is_always_supported(tmp_path, names):
    touch(tmp_path, *names)
    assert detect_language(tmp_path, gitignore=None) in SUPPORTED


def test_kotlin_script_wins_over_markers_of_languages_not_described(tmp_path):
    touch(tmp_path, "build.gradle.kts", "Cargo.toml")
    assert detect_language(tmp_path, gitignore=None) == "kotlin"
