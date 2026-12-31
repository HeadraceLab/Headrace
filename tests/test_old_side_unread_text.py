"""What a scan keeps of a Python text that it cannot parse (file_info.FileInfo.unread_names; ledger row N-439): a number for each
ASCII word, so that the cycle step can tell which modules the old text did not name; None where the text was not had whole,
and every module then counts. It is kept with the scan's cache and is no key of the scan results."""
import json
import os
import sys

import pytest

from headrace import Headrace, file_info, scan_cache

from old_side_unread import fn, put

BROKEN = fn("one", "b", broken=True)
WIDE = "\uff42"


def _held(tmp_path, content, language="python", rel="a.py"):
    root = tmp_path / "p"
    root.mkdir(exist_ok=True)
    put(root, {".headrace/rules.yaml": f"language: {language}\n", rel: content})
    guard = Headrace(str(root))
    guard.project_map
    return guard, scan_cache.unread_old(guard._scanner.held_infos()).get(rel)


@pytest.mark.parametrize("content, has, lacks", [
    (BROKEN, ["one", "b", "def"], ["a", "c"]),
    (f"import {WIDE}\ndef one(:\n", ["b"], ["a"]),
    (f"# coding: cp932\nimport {WIDE}\ndef one(:\n".encode("cp932"), ["b"], ["a"]),
    (f"# coding: latin-1\nimport {WIDE}\ndef one(:\n", ["b"], ["a"]),
], ids=["ascii", "full width", "the declared text alone", "the UTF-8 text alone"])
def test_the_words_of_the_old_text(tmp_path, content, has, lacks):
    _, old = _held(tmp_path, content)
    assert all(file_info.names_word(old.names, word) for word in has) and not any(file_info.names_word(old.names, word) for word in lacks)


@pytest.mark.parametrize("content", [
    BROKEN.encode("utf-16-le"), "\u00e9 = (\n", BROKEN + " ".join(f"w{n}" for n in range(60)),
    b"\x89\x94\x97\x96\x99\xa3\x40\x82\x25\x4d", f"import {WIDE}\ndef one(:\n".encode("cp932"), b"# coding: nosuchcodec\n" + BROKEN.encode(),
    b"\xef\xbb\xbf# coding: latin-1\n" + BROKEN.encode(), b"# coding: utf-8\n# caf\xe9\n" + BROKEN.encode(),
], ids=["NULs", "no ASCII word", "more words than the bound", "an encoding that is not based on ASCII", "cp932, not declared",
        "an encoding that does not exist", "an encoding against the mark", "a byte that does not decode as declared"])
def test_a_text_that_was_not_had_whole_names_every_module(tmp_path, monkeypatch, content):
    monkeypatch.setattr(file_info, "MOST_UNREAD_NAMES", 50)
    _, old = _held(tmp_path, content)
    assert old.reason and old.names is None and file_info.names_word(old.names, "anything")


def test_a_replacement_character_that_the_file_holds_itself_spoils_nothing(tmp_path):
    """The reading says whether it failed, not a U+FFFD in the text"""
    _, old = _held(tmp_path, "# \ufffd\n" + BROKEN)
    assert file_info.names_word(old.names, "b") and not file_info.names_word(old.names, "a")


def test_a_file_over_the_cap_names_every_module(tmp_path, monkeypatch):
    from headrace import repository_files
    monkeypatch.setitem(repository_files.FILE_KINDS, "source", repository_files.FILE_KINDS["source"]._replace(cap=20))
    guard, old = _held(tmp_path, fn("one"))
    assert old.names is None and guard._scanner.over_cap("a.py", 100, 20).unread_names is None


@pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0, reason="POSIX modes of a user")
def test_a_file_without_permission_names_every_module(tmp_path):
    root = put(tmp_path / "p", {".headrace/rules.yaml": "language: python\n", "a.py": fn("one")})
    try:
        (root / "a.py").chmod(0)
        guard = Headrace(str(root))
        guard.project_map
        old = scan_cache.unread_old(guard._scanner.held_infos())["a.py"]
    finally:
        (root / "a.py").chmod(0o644)
    assert old.names is None and "PermissionError" in old.reason


def test_a_file_that_was_read_is_not_among_them(tmp_path):
    guard, old = _held(tmp_path, fn("one"))
    assert old is None and guard._scanner.held_infos()["a.py"].unread_names is None


def test_no_scan_result_shows_it(tmp_path):
    guard, old = _held(tmp_path, BROKEN)
    assert old.names and "unread_names" not in json.dumps(guard.project_map)


def test_the_scan_caches_keep_it(tmp_path, monkeypatch):
    guard, old = _held(tmp_path, BROKEN)
    os.utime(tmp_path / "p" / "a.py", (1_600_000_000, 1_600_000_000))
    guard = Headrace(str(tmp_path / "p"))
    guard.project_map
    info = guard._scanner.held_infos()["a.py"]
    record = json.loads(json.dumps({"parse_error": info.parse_error, "language": "python", "unread_names": info.unread_names}))
    assert guard._scanner._info_from_cache("a.py", record).unread_names == sorted(old.names)
    again = Headrace(str(tmp_path / "p"))
    again.project_map
    assert scan_cache.unread_old(again._scanner.held_infos())["a.py"] == old
    parallel, held = Headrace(str(tmp_path / "p"))._scanner, []
    monkeypatch.setattr(parallel, "_build_map", lambda infos: held.append({info.path: info for info in infos}))
    for _ in range(2):  # the second reads the entry that the first kept
        parallel.scan_parallel()
    assert [scan_cache.unread_old(infos)["a.py"] for infos in held] == [old, old]


def test_an_empty_text_names_none():
    assert file_info.unread_names("") == []
