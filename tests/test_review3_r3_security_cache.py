"""R3S-3: OptimizedCache._infer_root and cache_write_root recognize .headrace with the same NFC + casefold rule;
on case-insensitive file systems, resolve_in_project also replaces an NFD spelling with the real spelling on disk."""
import os
import unicodedata

import pytest

from headrace.parallel import OptimizedCache
from headrace import utils
from headrace.utils import cache_write_root, resolve_in_project, to_project_relpath


def _symlink(link, target, is_dir=False):
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(str(target), str(link), target_is_directory=is_dir)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links cannot be created on this platform")


def _case_insensitive(directory):
    probe = directory / "CaseProbe"
    probe.mkdir()
    try:
        return (directory / "caseprobe").exists()
    finally:
        probe.rmdir()


def test_name_key_rule():
    nfc = unicodedata.normalize("NFC", "Prüfung")
    nfd = unicodedata.normalize("NFD", nfc)
    assert nfc != nfd
    name_key = utils.name_key
    assert name_key(nfc) == name_key(nfd) == name_key("PRÜFUNG") == unicodedata.normalize("NFC", nfc).casefold()
    assert name_key(".HEADRACE") == ".headrace"


@pytest.mark.parametrize("spelling", [".headrace", ".HEADRACE", ".Headrace"])
def test_infer_root_ignores_case(tmp_path, spelling):
    project = tmp_path / "proj"
    assert OptimizedCache._infer_root(project / spelling / "cache" / "files") == project


def test_infer_root_and_cache_write_root_agree(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    cache = project / ".HEADRACE" / "cache" / "files"
    assert cache_write_root(OptimizedCache._infer_root(cache), cache) == project


def test_upper_case_guard_dir_cache_cannot_escape(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    if not _case_insensitive(project):
        pytest.skip("the file system is case-sensitive: .HEADRACE and .headrace are different directories")
    outside = tmp_path / "outside"
    outside.mkdir()
    _symlink(project / ".headrace", outside, is_dir=True)
    cache = OptimizedCache(project / ".HEADRACE" / "cache" / "files")
    cache.set("k", {"v": 1})
    assert list(outside.iterdir()) == []


def test_resolve_in_project_uses_on_disk_unicode_spelling(tmp_path):
    project = tmp_path / "proj"
    nfc = unicodedata.normalize("NFC", "modül")
    nfd = unicodedata.normalize("NFD", nfc)
    (project / nfc).mkdir(parents=True)
    if not (project / nfd).exists():
        pytest.skip("the file system distinguishes NFC and NFD spellings")
    if not _case_insensitive(project):
        pytest.skip("the file system is case-sensitive; no real-spelling replacement")
    assert resolve_in_project(project, nfd + "/a.py") == project.resolve() / nfc / "a.py"
    assert to_project_relpath(project, nfd.upper() + "/a.py") == nfc + "/a.py"


def test_canonical_spelling_needs_same_file(tmp_path):
    """The spelling is replaced only when it really is the same file on disk: on a normalization-sensitive file system the NFD spelling is a different (nonexistent) file"""
    project = tmp_path / "proj"
    nfc = unicodedata.normalize("NFC", "modül")
    nfd = unicodedata.normalize("NFD", nfc)
    (project / nfc).mkdir(parents=True)
    result = resolve_in_project(project, nfd + "/a.py")
    if (project / nfd).exists():
        assert os.path.samefile(result.parent, project / nfc)
    else:
        assert result.parent.name == nfd
