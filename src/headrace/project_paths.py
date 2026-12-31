"""
Project paths - the normal form of the project-relative paths that the project models share

_rel turns a path as written into a project-relative POSIX path ("" for the root, None for one leading outside it),
and _ancestors lists every directory from paths up to the root. Moved unchanged out of cpp_index, cpp_projects and
swift_packages (and r_manifests, as _directories), which import them from here; it imports nothing from Headrace.

A path written in a file of the project (a manifest's path, an alias, a #[path], an include, a value of the rules;
design K2, line 3) has one rule: absolute_as_written says whether the text is absolute, join_made joins a name that was
judged or made and says whether it stays in the project, and join_written is the one and then the other. A site asks
with the text as written; what it has made goes to join_made. The three answer by the text, alike on every host;
drive_on_this_host is for the readers that look for a file at the name. _rel stays for the names of the scan, which
are not written paths.
"""
import os
import posixpath
import stat
from typing import Iterable, List, Optional, Set, Tuple

# The letters a drive is written with (C: and c:): a text that begins with one and a colon is absolute on Windows, or
# relative to that drive's current directory, never to the directory of the file that writes it
_DRIVE_LETTERS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")
# What this system reads as a drive at the front of a name: nothing on macOS and Linux (a module's name, so that a test
# can put Windows' reading here)
_split_drive = os.path.splitdrive


def absolute_as_written(text) -> bool:
    """Whether a path written in a file of the project is absolute: it begins with a /, with a backslash (a UNC name
    begins with one of the two) or with a drive, one ASCII letter and a colon, whatever follows (C:x is relative to
    that disk's current directory, never to the file that writes it). The one definition for a written path, asked
    with the text as written, before a site joins, cuts or normalises it: a drive or a backslash that comes to the
    front later is part of a name. A site whose format strips a leading / or backslash asks it of what is left"""
    text = str(text)
    return text[:1] in ("/", "\\") or (text[1:2] == ":" and text[:1] in _DRIVE_LETTERS)


def join_made(directory_rel: str, path) -> Optional[str]:
    """A path that was judged already, or that a model made of names of the project, joined to directory_rel (a
    project-relative POSIX name, "" for the root) and normalised: its project-relative name, "" for the root; None
    when it leads above the root or begins with a /. It asks nothing else of the text, and nothing of the host, so one
    project has one answer everywhere: ./C:/x is a name, whether or not a directory can be named C: there (a reader
    that looks for a file at the name asks drive_on_this_host)"""
    path = str(path)
    if not directory_rel and path and "/" not in path and path not in (".", ".."):
        joined = path   # the common case: one name in the root, the same string
    else:
        joined = posixpath.normpath(posixpath.join(directory_rel, path) if directory_rel else (path or "."))
    if joined == ".." or joined.startswith(("../", "/")):
        return None
    return "" if joined == "." else joined


def drive_on_this_host(name: str) -> bool:
    """Whether this system reads a part of a project-relative name as a drive: on Windows, where no file has such a name
    and a path joined to C:/x leads to the disk C:, which can be another than the project's; never on macOS and Linux. A
    reader that looks for a file at a written name asks this first, so that it looks at nothing outside the project: the
    chain of lints (rust_lints._in_project), extends and references of a tsconfig.json (js_aliases._Chains), a C#
    ProjectReference (csharp_projects._project_items), r.entry_points (checkers/r_structure._missing_entry_points) and
    import_roots (config_python_start._place).
    Every other reader that asks the rule answers by the text (the lead's rulings of 2026-12-24)"""
    return (":" in name or "\\" in name) and any(_split_drive(part)[0] for part in name.split("/"))


def join_written(directory_rel: str, text) -> Optional[str]:
    """A path written in a file of the project, in the directory directory_rel, made project-relative: None when it is
    absolute as written (absolute_as_written), else what join_made says of it: its POSIX name, "" for the root
    itself, None above the root; an empty text is the directory itself. Pure text: no file is asked. / is the only
    separator it reads, so what else separates and what a leading / means in a format are the caller's reading,
    decided before the call; whether the path must name something below the root is the caller's own question (design
    K2, line 3; the lead's rulings of 2026-12-23 and 2026-12-24)"""
    return None if absolute_as_written(text) else join_made(directory_rel, text)


def _rel(path) -> Optional[str]:
    """A project-relative POSIX path, "" for the root; None for one leading outside the root"""
    text = posixpath.normpath(str(path).replace("\\", "/"))
    if text in (".", "/"):
        return ""
    text = text.lstrip("/") if not text.startswith("..") else text
    if text == ".." or text.startswith("../"):
        return None
    return text


def _ancestors(paths: Iterable[str]) -> List[str]:
    """Every directory from each path up to the root ("" for it), each once, sorted"""
    found: Set[str] = set()
    for path in paths:
        directory = posixpath.dirname(path)
        while directory not in found:
            found.add(directory)
            if not directory:
                break
            directory = posixpath.dirname(directory)
    return sorted(found)


def ancestor_manifest_signature(root, paths, names) -> Tuple[Tuple[str, int, int], ...]:
    """(path, size, mtime_ns) of every file named in names (plain file names) in each directory on the way from each
    path (project-relative) up to the root, sorted: the manifests the models of these files read, so that an edit,
    addition or removal of one alone rebuilds the scan results (design section 9); empty without root"""
    if root is None:
        return ()
    directories = set()
    for path in paths or ():
        directory = posixpath.dirname(posixpath.normpath(str(path).replace("\\", "/")).lstrip("/"))
        while directory not in directories and not directory.startswith(".."):
            directories.add(directory)
            if not directory:
                break
            directory = posixpath.dirname(directory)
    base = os.fspath(root)
    signature = []
    for directory in sorted(directories):
        for name in names:
            rel = posixpath.join(directory, name) if directory else name
            try:
                status = os.stat(os.path.join(base, *rel.split("/")))
            except OSError:
                continue
            if stat.S_ISREG(status.st_mode):
                signature.append((rel, status.st_size, status.st_mtime_ns))
    return tuple(sorted(signature))
