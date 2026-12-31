"""Rework R2, decisions Addendum 12 B4: directory sources resolve in time linear in the R files. The lens's shape:
packages of ten R files, and ten scripts per package, each holding one directory loader of the previous package's
R/ (one loader per script). Four times the files in at most eight times the time, the fastest of five runs, a 100
ms floor; synthetic paths only, no file is read.

Each docstring names the item and the mutant the test catches.
"""

from headrace.r_packages import RPackageIndex
from _timing import fastest


def _shape(n):
    files, imports = [], []
    for package in range(n):
        files += [f"pkgs/p{package}/R/f{i}.R" for i in range(10)]
        for i in range(10):
            script = f"scripts/p{package}/s{i}.R"
            files.append(script)
            imports.append((script, f"source:pkgs/p{max(package - 1, 0)}/R/"))
    return files, imports


def _best(n):
    files, imports = _shape(n)

    def run():
        index = RPackageIndex({}, files)
        reached = sum(len(index.targets(imp, importer)) for importer, imp in imports)
        assert reached == 10 * len(imports)
    return fastest(run)


def test_directory_sources_resolve_in_linear_time():
    """Addendum 12 B4. Mutant: _below scanning every script per call (the quadratic version of 9b43ff31)"""
    small, large = _best(100), _best(400)
    assert large < 8 * max(small, 0.1), f"2,000 files took {small:.3f}s, 8,000 took {large:.3f}s"
