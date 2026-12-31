"""Rework R1, review F10: the per-file R checks that read the whole scan results (the S3 facts of the naming
check, the package index of the test-file check) are built once per files list, so checking every file of a
project is linear in its files: four times the files in at most eight times the time, the fastest of five runs,
a 100 ms floor.

Each docstring names the review item and the mutant the test catches.
"""

from headrace.checkers.naming import NamingChecker
from headrace.checkers.coverage import TestCoverageChecker
from headrace.r_manifests import r_package_model
from _timing import fastest


def _project(tmp_path, n):
    root = tmp_path / str(n)
    root.mkdir(parents=True, exist_ok=True)
    (root / "R").mkdir(parents=True)
    (root / "DESCRIPTION").write_text("Package: app\n", encoding="utf-8")
    paths = [f"R/f{i}.R" for i in range(n)]
    files = [{"path": path, "top_level_functions": [f"f{i}"], "r_s3_registrations": []}
             for i, path in enumerate(paths)]
    for path in paths:
        (root / path).write_text("x <- 1\n", encoding="utf-8")
    return root, paths, {"files": files, "r_packages": r_package_model(root, files)}


def _best(tmp_path, n, which):
    root, paths, project_map = _project(tmp_path / which, n)

    def setup():
        return (NamingChecker({"functions": "snake_case"}, "r", root),
                TestCoverageChecker(root, "r", {"enabled": True}, gitignore=None))

    def run(checkers):
        naming, coverage = checkers
        for i, path in enumerate(paths):
            if which == "naming":
                naming.check(f"f{i}.dotted <- function(x) x\n", path, project_map=project_map)
            else:
                coverage.check(path, "x <- 1\n", project_map)
    return fastest(run, setup=setup)


def test_the_naming_check_of_every_file_is_linear(tmp_path):
    """Review F10. Mutant: the RPackageIndex and the sub-project's function names rebuilt per checked file (a pass
    over every scan entry per file)"""
    small, large = _best(tmp_path, 300, "naming"), _best(tmp_path, 1200, "naming")
    assert large < 8 * max(small, 0.1), f"300 files took {small:.3f}s, 1,200 took {large:.3f}s"


def test_the_test_file_check_of_every_file_is_linear(tmp_path):
    """Review F10. Mutant: the RPackageIndex rebuilt per checked file"""
    small, large = _best(tmp_path, 600, "coverage"), _best(tmp_path, 2400, "coverage")
    assert large < 8 * max(small, 0.1), f"600 files took {small:.3f}s, 2,400 took {large:.3f}s"


def test_the_dangerous_calls_of_every_file_are_linear():
    """Review F10, the same shape in the dangerous calls' own-definition rule. Mutant: the project's own functions
    collected from every scan entry per checked file"""
    from headrace.checkers.patterns import ForbiddenPatternChecker

    def best(n):
        files = [{"path": f"R/f{i}.R", "top_level_functions": [f"f{i}"], "r_defines": [[f"f{i}", 1, "function"]]}
                 for i in range(n)]
        project_map = {"files": files}

        def run(checker):
            for entry in files:
                checker.check("setwd(d)\n", "r", file_path=entry["path"], project_map=project_map)
        return fastest(run, setup=lambda: ForbiddenPatternChecker({"dangerous_calls": True}))

    small, large = best(600), best(2400)
    assert large < 8 * max(small, 0.1), f"600 files took {small:.3f}s, 2,400 took {large:.3f}s"
