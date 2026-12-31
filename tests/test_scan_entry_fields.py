"""Every field of a scan entry (scanner.FileInfo) goes through the four places a field lives: the dataclass, to_entry,
the cache restore (scanning.ProjectScanning._info_from_cache) and the reset after a parse error (in
ProjectScanner._parse_file). The checks are built from dataclasses.fields, so a field added later without its restore
or its reset fails here, not only after a warm start in a real project.
No step of a cache format goes with a new field: the key of a cached entry holds the program that wrote it
(tests/test_key_by_the_code.py; ledger row N-87).
"""
import dataclasses
import typing

from headrace.scanner import FileInfo, ProjectScanner
from headrace.scanning import ProjectScanning

# The fields that are no part of a files entry: the file's fingerprint for the caches, and whether the entry is
# transient (see FileInfo)
NOT_IN_ENTRIES = {"transient", "mtime", "size", "inode", "ctime", "file_hash"}
# The fields a files entry does not hold but the cache records keep beside it: the imports, which the scan results
# list under imports, the names of a Python file's from imports, from which those are worked out, the line of
# each import (the table import_lines), and the words of a Python text that cannot be parsed, as numbers, and the lines of
# a merge conflict (source_decoding.whole_conflict), which the cycle step alone asks for (scan_cache.unread_old)
# and no result shows
# (ProjectScanning._record and _scan_single_file add them to the record)
BESIDE_ENTRIES = {"imports", "from_imports", "import_lines", "unread_names", "conflict"}
# The fields a parse error leaves as they are: what identifies the file and what the parse found out about it
KEPT_ON_ERROR = {"path", "language", "lines", "parse_error", "warning"} | NOT_IN_ENTRIES


def _sample(hint):
    """A value of the type hint that differs from every field's default and survives a JSON round trip"""
    origin, args = typing.get_origin(hint), typing.get_args(hint)
    if origin is typing.Union:
        return _sample(next(arg for arg in args if arg is not type(None)))
    if origin is list:
        inner = args[0] if args else str
        return [_sample(inner)]
    if hint is list:
        return ["a", 1]
    if origin is dict:
        return {"a": 1}
    return {str: "a", bool: True, int: 7, float: 1.5}[hint]


def _filled(path: str = "a.php") -> FileInfo:
    hints = typing.get_type_hints(FileInfo)
    info = FileInfo(path=path)
    for item in dataclasses.fields(FileInfo):
        if item.name != "path":
            setattr(info, item.name, _sample(hints[item.name]))
    return info


def test_every_entry_field_is_restored_from_the_cache():
    info = _filled()
    record = info.to_entry()
    record["imports"] = list(info.imports)
    record["from_imports"] = list(info.from_imports)
    record["import_lines"] = list(info.import_lines)
    record["unread_names"] = list(info.unread_names)
    record["conflict"] = list(info.conflict)
    restored = ProjectScanning._info_from_cache(info.path, record)
    missing = [item.name for item in dataclasses.fields(FileInfo)
               if item.name not in NOT_IN_ENTRIES and getattr(restored, item.name) != getattr(info, item.name)]
    assert missing == []


def test_every_entry_field_is_written_to_the_entry():
    entry = _filled().to_entry()
    assert [item.name for item in dataclasses.fields(FileInfo)
            if item.name not in NOT_IN_ENTRIES | BESIDE_ENTRIES and item.name not in entry] == []


def test_a_parse_error_clears_every_symbol_field(tmp_path, monkeypatch):
    (tmp_path / "a.php").write_text("<?php\n", encoding="utf-8")

    def broken(self, info, content):
        filled = _filled(info.path)
        for item in dataclasses.fields(FileInfo):
            if item.name not in KEPT_ON_ERROR:
                setattr(info, item.name, getattr(filled, item.name))
        raise ValueError("boom")

    monkeypatch.setattr(ProjectScanner, "_extract_symbols", broken)
    info = ProjectScanner(tmp_path, "php", gitignore=None).parse_path("a.php")
    assert info.parse_error
    defaults = FileInfo(path=info.path)
    left = [item.name for item in dataclasses.fields(FileInfo)
            if item.name not in KEPT_ON_ERROR and getattr(info, item.name) != getattr(defaults, item.name)]
    assert left == []
