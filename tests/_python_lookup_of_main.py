"""The file a Python absolute import loads, by the rule of main (commit 2a3a383b4), written a second time from its words
and not from its code: the docstring of resolution.ImportResolver and CONFIG.md ("looked up only under the project root,
`src/`, the importing file's directory, and the parent directory of the importing file's top-level package, and resolution
succeeds only on a unique match; a package resolves to its `__init__.py`"; "imports whose top-level name belongs to the
standard library are not resolved to project files"). It imports nothing of Headrace: tests/test_python_lookup_kept.py
holds the product against it."""
import sys
from itertools import takewhile
from pathlib import PurePosixPath
from typing import Container, Optional, Set

TOP = PurePosixPath(".")


def _starts(files: Container[str], importer: PurePosixPath) -> Set[PurePosixPath]:
    """The directories in which the import's first name is looked for"""
    home = importer.parent
    starts = {TOP, TOP / "src", home}
    packages = list(takewhile(lambda directory: str(directory / "__init__.py") in files, (home, *home.parents)))
    if packages and packages[-1] != TOP:  # the project's top has no parent directory inside the project
        starts.add(packages[-1].parent)
    return starts


def file_of_import(files: Container[str], importer: str, module: str,
                   standard_library: Container[str] = sys.stdlib_module_names) -> Optional[str]:
    """The one project file that `import module` written in importer loads; None where there is none, or more than one.
    files: the project's files, relative to its top, with /"""
    *packages, last = module.split(".")
    if (packages or [last])[0] in standard_library:
        return None
    found = set()
    for start in _starts(files, PurePosixPath(importer)):
        place = start.joinpath(*packages)
        # a package goes before a module of the same name
        for path in (place / last / "__init__.py", place / f"{last}.py"):
            if str(path) in files:
                found.add(str(path))
                break
    return found.pop() if len(found) == 1 else None
