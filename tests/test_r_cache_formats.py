"""The R milestone's cached entries (design section 11): R scan entries and the family token `r` in the language
slot of the key are new, so entries an earlier program wrote are parsed again: the key holds the program that wrote
an entry."""
import os
import time
from pathlib import Path

import pytest

from headrace import scanning
from headrace.scanner import ProjectScanner

import _cache_tokens


FILES = {"DESCRIPTION": "Package: demo\nVersion: 0.1.0\n",
         "R/helpers.R": "clean_data <- function(x) {\n  x\n}\n"}


def _project(root: Path) -> Path:
    past = time.time() - 3600
    for name, text in FILES.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (past, past))
    return root


def test_r_entries_of_the_earlier_formats_are_parsed_again(tmp_path):
    """A cache an earlier program wrote is refused, so both scan paths parse the R file again"""
    root = _project(tmp_path)
    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        scanning.ProjectScanning(root, "r", gitignore=None).project_map
        scanning.ProjectScanning(root, "r", gitignore=None).scan_parallel()
    original = ProjectScanner._extract_r
    for scan in (lambda: scanning.ProjectScanning(root, "r", gitignore=None).project_map,
                 lambda: scanning.ProjectScanning(root, "r", gitignore=None).scan_parallel()):
        parsed = []

        def counting(self, info, content):
            parsed.append(info.path)
            return original(self, info, content)

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(ProjectScanner, "_extract_r", counting)
            scan()
        assert parsed == ["R/helpers.R"]
