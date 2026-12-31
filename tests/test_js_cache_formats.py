"""Cluster J's cached entries (ruling D11): JavaScript/TypeScript scan entries change (a function whose generic
parameter list holds an arrow type is now listed), so entries an earlier
program wrote are parsed again on both scan paths: the key of an entry holds the program that wrote it.
"""
import os
import time
from pathlib import Path

import pytest

from headrace import scanning
from headrace.scanner import ProjectScanner

import _changelog
import _cache_tokens


FILES = {"package.json": "{\"name\": \"demo\"}\n",
         "src/wrap.ts": "export function wrap<F extends (...args: any[]) => any>(fn: F): F {\n  return fn;\n}\n"}


def _project(root: Path) -> Path:
    past = time.time() - 3600
    for name, text in FILES.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (past, past))
    return root


def test_the_changelog_says_what_wave_4_changes():
    """Wave 4 of 2026-11-15 changes what two kinds of scan entries hold (the R `r_free_names`, the Swift Xcode
    target records' `additions`), in one
    CHANGELOG line"""
    unreleased = _changelog.since("internal 0.1.1")
    assert ("- Scan entries: the R entries' `r_free_names` follow the data.table rule, and the Swift Xcode target "
            "records carry the `additions` of their exception sets. The scan cache formats moved on, so the first scan "
            "after the upgrade parses every file again.") in unreleased


def test_js_entries_of_the_earlier_formats_are_parsed_again(tmp_path):
    """A cache an earlier program wrote is refused, so both scan paths parse the TypeScript file again"""
    root = _project(tmp_path)
    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        scanning.ProjectScanning(root, "typescript", gitignore=None).project_map
        scanning.ProjectScanning(root, "typescript", gitignore=None).scan_parallel()
    original = ProjectScanner._extract_js
    for scan in (lambda: scanning.ProjectScanning(root, "typescript", gitignore=None).project_map,
                 lambda: scanning.ProjectScanning(root, "typescript", gitignore=None).scan_parallel()):
        parsed = []

        def counting(self, info, content):
            parsed.append(info.path)
            return original(self, info, content)

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(ProjectScanner, "_extract_js", counting)
            scan()
        assert parsed == ["src/wrap.ts"]


def test_js_entries_from_before_rulings_j3_and_rj2_are_parsed_again(tmp_path):
    """Rulings J3 and RJ-2 (2026-11-13) change the JS/TS lengths and unread counts a scan entry holds, so a cache
    written before them is refused and both scan paths parse the file again"""
    root = _project(tmp_path)
    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        scanning.ProjectScanning(root, "typescript", gitignore=None).project_map
        scanning.ProjectScanning(root, "typescript", gitignore=None).scan_parallel()
    original = ProjectScanner._extract_js
    for scan in (lambda: scanning.ProjectScanning(root, "typescript", gitignore=None).project_map,
                 lambda: scanning.ProjectScanning(root, "typescript", gitignore=None).scan_parallel()):
        parsed = []

        def counting(self, info, content):
            parsed.append(info.path)
            return original(self, info, content)

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(ProjectScanner, "_extract_js", counting)
            scan()
        assert parsed == ["src/wrap.ts"]
