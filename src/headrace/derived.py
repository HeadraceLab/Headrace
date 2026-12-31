"""
Derived - what a fact kept on disk was derived by: the program and the interpreter

A cached scan entry is what Headrace's own code read from a file, so its key holds a token made from that code
(program_token) and one of the interpreter that ran it (interpreter_token). An entry another Headrace or another Python
wrote is then never taken for this one's own, and no number has to be stepped by hand when the code changes (design
K15; the designer's answer 24 of 2026-12-22).

The token of the program is made once, when the package is loaded (headrace/__init__.py imports this module before any
other), so that it is the token of the code this process runs. A process can outlive an upgrade: its entries, made by
the old code, must not be written under the key of the new one. So the files are looked at again just before a cache is
written (may_write_disk_caches), and once they differ this process uses no disk cache of the scan any more.

A limit: the look compares the files now with those of the load, so files that changed and came back in between, with no
write of a cache meanwhile, are not seen. A module or the resident tree-sitter worker process (ts_worker) first loaded in
that time is other code than the token says, and what it measured is written under this key. It takes a source checkout
that goes to other code and back, or an installation that is upgraded and put back, while a process of it runs.

This module imports nothing of Headrace when it is loaded: whatever is loaded before the token is made could be older
than the files the token is made from.
"""
import base64
import hashlib
import os
import sys
import threading
from typing import Dict, List, Optional

# Why this process uses no disk cache of the scan, in the words of its one line in the log
NO_TOKEN = "no digest of Headrace's own files could be made"  # at the load, or at a look before a write
CHANGED = "Headrace's own files have changed since this process loaded them; a process started now uses the caches again"


def _read(path: str) -> bytes:
    """The content of a file of the installation: a source file of the package, or its RECORD"""
    with open(path, "rb") as handle:
        return handle.read()


def _source_files(package: str) -> List[str]:
    """The .py files under the package's directory, by their path in it with /, sorted; a directory that cannot be
    listed raises its OSError (a token of a part of the files would pass for one of all)"""
    def refuse(error: OSError) -> None:
        raise error

    names = []
    for directory, inside, files in os.walk(package, onerror=refuse):
        inside[:] = [name for name in inside if name != "__pycache__"]
        names += [os.path.relpath(os.path.join(directory, name), package).replace(os.sep, "/")
                  for name in files if name.endswith(".py")]
    return sorted(names)


def _recorded_hashes(package: str, names: List[str]) -> Optional[Dict[str, str]]:
    """name -> "sha256=<digest>" of the source files as the RECORD of the package's own install lists them; None unless
    exactly one install stands beside the package and its RECORD lists these files, each with its hash, and no other (a
    source checkout has none, and the RECORD of an editable install lists no source file)"""
    beside, own = os.path.dirname(package), os.path.basename(package)
    try:
        installs = [name for name in os.listdir(beside) if name.startswith(f"{own}-") and name.endswith(".dist-info")]
        if len(installs) != 1:
            return None
        rows = _read(os.path.join(beside, installs[0], "RECORD")).decode("utf-8").splitlines()
    except (OSError, ValueError):
        return None
    hashes = {}
    for row in rows:
        path, _, rest = row.partition(",")
        if path.startswith(f"{own}/") and path.endswith(".py"):
            hashes[path[len(own) + 1:]] = rest.partition(",")[0]
    complete = sorted(hashes) == names and all(value.startswith("sha256=") for value in hashes.values())
    return hashes if complete else None


def _hashes_of_the_files(package: str, names: List[str]) -> Dict[str, str]:
    """The same table made by reading the files, each hash written as RECORD writes it"""
    hashes = {}
    for name in names:
        digest = hashlib.sha256(_read(os.path.join(package, *name.split("/")))).digest()
        hashes[name] = "sha256=" + base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return hashes


def _token_of(package: str) -> Optional[str]:
    """One token of the source files under a package's directory, by their names and contents: from the hashes its
    install's RECORD lists, else from the files themselves, the same either way for the same files; None when neither
    road gives it. By RECORD, the contents of an installed package are not looked at: a file edited in it is not seen,
    nor is a package replaced as a whole, by a copy or a link, under the RECORD of the install before. Not in the token
    either way: a file that is no .py (a compiled module; the package has none), and what stands behind a link to a
    directory. And a token is of the sources: bytecode Python takes for theirs, by an equal time and size, is not seen"""
    try:
        names = _source_files(package)
        if not names:
            return None
        hashes = _recorded_hashes(package, names) or _hashes_of_the_files(package, names)
        listed = "".join(f"{name}\n{hashes[name]}\n" for name in names)
        return hashlib.sha256(listed.encode("utf-8", "surrogateescape")).hexdigest()[:32]
    except (OSError, ValueError):
        return None


_PACKAGE = os.path.dirname(os.path.abspath(__file__))
_AT_LOAD = _token_of(_PACKAGE)
_LOCK = threading.Lock()
_off = NO_TOKEN if _AT_LOAD is None else ""  # why this process uses no disk cache of the scan; "" while it does
_said = False  # whether the log has the line that says so


def program_token() -> Optional[str]:
    """The token of the code this process loaded, made once, at the load; None when it could not be made"""
    return _AT_LOAD


def interpreter_token() -> str:
    """The implementation of Python and its full version: cpython-3.12.16-final0"""
    version = sys.version_info
    return (f"{sys.implementation.name}-{version.major}.{version.minor}.{version.micro}"
            f"-{version.releaselevel}{version.serial}")


def may_use_disk_caches() -> bool:
    """Whether this process reads the disk caches of the scan: not without a token of the program, nor once its files
    were seen to have changed. The log says the first time that it does not, and why"""
    global _said
    with _LOCK:
        if not _off:
            return True
        first, _said = not _said, True
    if first:
        from .log import write_log
        write_log(f"not using the disk caches of the scan in this process: {_off}", "warning")
    return False


def may_write_disk_caches() -> bool:
    """may_use_disk_caches, asked just before a cache is written, once its entries are made: the files of the program
    are looked at again, and when they no longer give the token of the load, this process uses no disk cache any more,
    whether they changed or could not be read"""
    global _off
    if may_use_disk_caches():
        now = _token_of(_PACKAGE)
        if now != _AT_LOAD:
            with _LOCK:
                _off = NO_TOKEN if now is None else CHANGED
    return may_use_disk_caches()
