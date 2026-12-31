"""The repairs of main's test-file lookups that the stream test-file-salvage carries over from the rewrite of
test-file-lookups (the lead's rulings of 2026-12-05): main's lookups stay as they are, by name where they probe;
each repair is held here and, where the grid reaches it, by its exception row in
tests/test_coverage_lookup_grid_against_main.py.

1. The .gitignore verdict at the four probes by name: a test file that .gitignore names is no test, beside the source,
   beside a C++ header, under R's default names and in R's prefix pairing (main counted it; its pattern lookup and the
   index did not).
2. R's lookups where a test directory cannot be searched, or where a candidate test file is a link into such a
   directory: main ended with an internal error (PermissionError, exit 2); main's error-level path finding with main's
   words now, as in every other family.
3. A Java or Kotlin file below a main source set is main code whatever its name, so a user's pattern no longer takes
   it for a test file (main: a name pattern or a path pattern let Cart.java pass as tested by CartTest.java beside it,
   which the default names refuse).
4. R's prefix pairing reads its test directories for each check, not once for a checker that lives across calls (an
   MCP session, a program on the API): a test file written between two checks of one checker is seen by the second
   (main kept the stems until refresh(), whose ten-second rule did not reach a file found by its prefix).
Mutants: REPORTS/test-file-salvage-mutants/."""
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from headrace import Headrace

PY = "def run():\n    return 1\n"
R = "f <- function(x) {\n  x + 1\n}\n"
CPP = "int a() {\n  return 1;\n}\n"
R_PACKAGE = {"DESCRIPTION": "Package: p\nVersion: 1\n"}


def _project(root: Path, files: dict, rules=None) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    (root / ".git").mkdir(exist_ok=True)
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules or {}), encoding="utf-8")
    return root


def _test_findings(root: Path, language: str, rel: str) -> list:
    result = Headrace(str(root), language=language, baseline=False).check_file(rel)
    return [(v.type, v.severity) for v in result.violations if v.type in ("test_presence", "path")]


R_ON = {"test_presence": {"enabled": True}}
# place: (language, files, the source checked, the test file .gitignore names, rules)
GITIGNORED = {
    "beside the source": ("python", {"pkg/a.py": PY, "pkg/test_a.py": ""}, "pkg/a.py", "pkg/test_a.py", None),
    "beside a C++ header": ("cpp", {"src/a.cpp": CPP, "include/a.h": "int a();\n", "include/a_test.cpp": ""},
                            "src/a.cpp", "include/a_test.cpp", None),
    "R's default names": ("r", {**R_PACKAGE, "R/a.R": R, "tests/testthat/test-a.R": ""}, "R/a.R",
                          "tests/testthat/test-a.R", R_ON),
    "R's prefix pairing": ("r", {**R_PACKAGE, "R/render-plot.R": R, "tests/testthat/test-render.R": ""},
                           "R/render-plot.R", "tests/testthat/test-render.R", R_ON),
    # the look's LOW-1: an R package below the project root asks .gitignore with the package's directory
    "R's default names below the root": ("r", {"pk/DESCRIPTION": R_PACKAGE["DESCRIPTION"], "pk/R/a.R": R,
                                                "pk/tests/testthat/test-a.R": ""}, "pk/R/a.R",
                                         "pk/tests/testthat/test-a.R", R_ON),
}


@pytest.mark.parametrize("place", sorted(GITIGNORED))
def test_a_test_file_that_gitignore_names_is_no_test(tmp_path, place):
    language, files, source, test, rules = GITIGNORED[place]
    root = _project(tmp_path, files, rules)
    assert _test_findings(root, language, source) == [], place  # the control: tested
    # R's names are asked with either suffix, and a case-insensitive file system (macOS, Windows) answers test-a.r for
    # test-a.R by stat (that difference of main is left behind): .gitignore names both spellings
    names = [test] + ([test[:-1] + "r"] if test.endswith(".R") else [])
    (root / ".gitignore").write_text("".join(f"/{name}\n" for name in names), encoding="utf-8")
    assert [kind for kind, _ in _test_findings(root, language, source)] == ["test_presence"], place


# The look's MEDIUM-1 (2026-12-06): a test file inside a directory .gitignore names is no test either, under R's default
# names and its prefix pairing, as a pattern (whose candidates come from the walk, which does not enter an ignored
# directory) already did not take it: the probes ask the question that examines the ancestors
IGNORED_DIRECTORY = {
    "R's default names": ({**R_PACKAGE, "R/a.R": R, "tests/testthat/test-a.R": ""}, "R/a.R"),
    "R's prefix pairing": ({**R_PACKAGE, "R/render-plot.R": R, "tests/testthat/test-render.R": ""}, "R/render-plot.R"),
}


@pytest.mark.parametrize("ignored", ["/tests/testthat/", "tests/"])
@pytest.mark.parametrize("place", sorted(IGNORED_DIRECTORY))
def test_a_test_file_in_a_directory_that_gitignore_names_is_no_test(tmp_path, place, ignored):
    files, source = IGNORED_DIRECTORY[place]
    root = _project(tmp_path, files, R_ON)
    assert _test_findings(root, "r", source) == [], place  # the control: tested
    (root / ".gitignore").write_text(ignored + "\n", encoding="utf-8")
    assert [kind for kind, _ in _test_findings(root, "r", source)] == ["test_presence"], (place, ignored)



def test_a_gitignore_pattern_for_directories_only_does_not_leave_an_r_test_file_out(tmp_path):
    """The second look's LOW-1: R asks .gitignore about its test file as a file; a pattern with a trailing slash
    (`test-a.R/`, both spellings) matches directories only, and Git never applies it to a file, so the file is tested"""
    root = _project(tmp_path, {**R_PACKAGE, "R/a.R": R, "tests/testthat/test-a.R": ""}, R_ON)
    (root / ".gitignore").write_text("test-a.R/\ntest-a.r/\n", encoding="utf-8")
    assert _test_findings(root, "r", "R/a.R") == []

def test_r_asks_gitignore_about_the_spelling_its_probe_found(tmp_path, monkeypatch):
    """The look's MEDIUM-2: which spelling of an R test file the .gitignore verdict asks, held whatever the file
    system's case rule (the probe answers exact names only here, as a file system that tells cases apart does): the
    file test-a.r alone, named by .gitignore in its own spelling, is no test; the template's spelling test-a.R is not
    what .gitignore names"""
    from headrace.checkers import coverage_languages

    def exact(path) -> bool:  # a regular file of exactly this name, read from the directory's listing
        path = Path(path)
        return path.parent.is_dir() and path.name in os.listdir(path.parent) and path.is_file()

    monkeypatch.setattr(coverage_languages, "_is_regular_file", exact)
    root = _project(tmp_path, {**R_PACKAGE, "R/a.R": R, "tests/testthat/test-a.r": ""}, R_ON)
    assert _test_findings(root, "r", "R/a.R") == []  # the control: tested by test-a.r
    (root / ".gitignore").write_text("/tests/testthat/test-a.r\n", encoding="utf-8")
    assert [kind for kind, _ in _test_findings(root, "r", "R/a.R")] == ["test_presence"]


UNSEARCHABLE = pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0,
                                  reason="modes and links (POSIX), not as root")
PATH_WORDS = ("path", "error", "cannot access the path, so the corresponding test file cannot be checked: "
              "Permission denied")


def _r_package(root: Path, severity=None) -> Path:
    rules = {"test_presence": {"enabled": True, **({"severity": severity} if severity else {})}}
    return _project(root, {**R_PACKAGE, "R/a.R": R, "R/b.R": R.replace("f <-", "g <-"),
                           "tests/testthat/test-a.R": ""}, rules)


def _r_answers(root: Path, rel: str) -> list:
    guard = Headrace(str(root), language="r", baseline=False)
    found = []
    for result in (guard.check_file(rel), guard.check_bytes(rel, R.encode())):
        found.append([(v.type, v.severity, v.message) for v in result.violations if v.type in ("test_presence", "path")])
        assert result.go_ahead is False
    return found


@UNSEARCHABLE
@pytest.mark.parametrize("severity", [None, "error"], ids=["default", "error"])
@pytest.mark.parametrize("locked, mode", [("tests/testthat", 0), ("tests/testthat", 0o644), ("tests", 0)])
def test_r_s_test_directory_that_cannot_be_searched_gives_mains_path_finding(tmp_path, locked, mode, severity):
    root = _r_package(tmp_path, severity)
    os.chmod(root / locked, mode)
    try:
        for rel in ("R/a.R", "R/b.R"):
            assert _r_answers(root, rel) == [[PATH_WORDS], [PATH_WORDS]], rel
    finally:
        os.chmod(root / locked, 0o755)


@UNSEARCHABLE
def test_r_s_candidate_that_is_a_link_into_a_directory_that_cannot_be_searched_gives_mains_path_finding(tmp_path):
    root = _r_package(tmp_path / "p")
    locked = tmp_path / "locked"
    locked.mkdir()
    (locked / "t.R").write_text("", encoding="utf-8")
    os.symlink(locked / "t.R", root / "tests" / "testthat" / "test-b.R")
    os.chmod(locked, 0)
    try:
        assert _r_answers(root, "R/b.R") == [[PATH_WORDS], [PATH_WORDS]]
    finally:
        os.chmod(locked, 0o755)


@UNSEARCHABLE
def test_the_hook_refuses_with_the_path_finding_and_no_internal_error(tmp_path, monkeypatch, capsys):
    from headrace import cli
    root = _r_package(tmp_path)
    (root / ".git").rmdir()
    env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
    subprocess.run(["git", "-C", str(root), "init", "-q"], env=env, check=True)
    subprocess.run(["git", "-C", str(root), "add", "R/b.R"], env=env, check=True)
    os.chmod(root / "tests" / "testthat", 0)
    try:
        monkeypatch.chdir(root)
        monkeypatch.setattr(sys, "argv", ["headrace", "pre-commit", "--staged"])
        code = cli.main()
        captured = capsys.readouterr()
        assert code == 1 and PATH_WORDS[2] in captured.out and "internal error" not in captured.err, captured
    finally:
        os.chmod(root / "tests" / "testthat", 0o755)


JAVA = "package a;\n\npublic class Cart {\n    public int total() {\n        return 1;\n    }\n}\n"
KOTLIN = "package a\n\nfun total(): Int {\n    return 1\n}\n"


@pytest.mark.parametrize("language, ext, code", [("java", "java", JAVA), ("kotlin", "kt", KOTLIN)], ids=["java", "kotlin"])
@pytest.mark.parametrize("pattern", ["{stem}Test.*", "src/main/**/{stem}Test.*"], ids=["name", "path"])
def test_a_users_pattern_does_not_take_main_code_for_a_test(tmp_path, language, ext, code, pattern):
    source = f"src/main/{language}/a/Cart.{ext}"
    root = _project(tmp_path, {source: code, f"src/main/{language}/a/CartTest.{ext}": code.replace("Cart", "CartTest")},
                    {"test_presence": {"patterns": [pattern]}})
    assert [kind for kind, _ in _test_findings(root, language, source)] == ["test_presence"]
    (root / f"src/test/{language}/a").mkdir(parents=True)
    (root / f"src/test/{language}/a/CartTest.{ext}").write_text("", encoding="utf-8")
    if "/" not in pattern:  # the control: a test file of the test source set (the index) is found by the name pattern
        assert _test_findings(root, language, source) == []



@pytest.mark.parametrize("pattern", ["tests/fx/src/main/java/a/{stem}Test.java", "tests/**/{stem}Test.java"])
def test_a_main_source_set_below_a_test_directory_holds_test_files_for_a_pattern(tmp_path, pattern):
    """Repair 3's edge (the look's r3): a Java file below a main source set that lies below a test directory (a
    fixture project's src/main/java under tests/) is a test file, so a path pattern that names it tests Cart.java"""
    root = _project(tmp_path, {"src/main/java/a/Cart.java": JAVA, "tests/fx/src/main/java/a/CartTest.java":
                               JAVA.replace("Cart", "CartTest")}, {"test_presence": {"patterns": [pattern]}})
    assert _test_findings(root, "java", "src/main/java/a/Cart.java") == []

def test_r_s_prefix_pairing_sees_a_test_file_written_between_two_checks_of_one_checker(tmp_path, monkeypatch):
    from headrace.checkers.coverage import TestCoverageChecker
    root = _project(tmp_path, {**R_PACKAGE, "R/render-plot.R": R, "tests/testthat/test-other.R": ""}, R_ON)
    monkeypatch.setattr(TestCoverageChecker, "refresh", lambda self: pytest.fail("refresh() ran"))
    guard = Headrace(str(root), language="r", baseline=False)
    assert [kind for kind, _ in _test_findings_of(guard, "R/render-plot.R")] == ["test_presence"]
    (root / "tests" / "testthat" / "test-render.R").write_text("", encoding="utf-8")
    assert _test_findings_of(guard, "R/render-plot.R") == []


def _test_findings_of(guard, rel: str) -> list:
    return [(v.type, v.severity) for v in guard.check_file(rel).violations if v.type in ("test_presence", "path")]
