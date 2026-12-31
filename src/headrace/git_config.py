"""
Git config - minimal parsing of Git config files, only to find their include and includeIf paths and core.hooksPath

The enforcement layer protects every config file Git reads (and every hooks directory it may use); this module finds
them by following includes the way Git does, within a depth and a file-count limit. Split out of enforcement.py, which
re-exports every name.
"""

import os
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

from .repository_files import FILE_KINDS, UNREADABLE, read_repository_file
from .utils import MAX_CONFIG_BYTES, error_reason


_MAX_CONFIG_BYTES = MAX_CONFIG_BYTES
_MAX_INCLUDE_DEPTH = 10  # same as git's own include nesting limit
_MAX_CONFIG_FILES = 64


def _read_small_file(path: Path, unread: Optional[List[str]] = None) -> Optional[str]:
    """Read a regular file of at most 1 MB by the one reader of repository files (follows symlinks, never opens a named
    pipe or a device); None when it cannot be read, is not a regular file, or exceeds the limit. unread, when given, receives
    the reason of a regular file that is there and cannot be read, which None does not tell from the others"""
    data, refusal = read_repository_file(None, path, FILE_KINDS["git_config"])
    if unread is not None and refusal is not None and refusal.kind == UNREADABLE:
        unread.append(error_reason(refusal.error) if isinstance(refusal.error, OSError) else refusal.reason)
    return data.decode("utf-8", errors="surrogateescape") if data is not None else None


# ---------- Minimal parsing of Git config files (only to find include/includeIf paths and core.hooksPath) ----------

def _line_end(text: str, i: int) -> int:
    j = text.find("\n", i)
    return len(text) if j == -1 else j + 1


def _is_key_char(c: str) -> bool:
    return c.isascii() and (c.isalnum() or c == "-")


def _read_header(text: str, i: int) -> Tuple[Optional[Tuple[str, Optional[str]]], int]:
    """Parse [section], [section "subsection"], or [section.subsection] (i points just past [); return ((lowercase
    section name, subsection), next position), or (None, position) when invalid"""
    n, name = len(text), []
    while i < n:
        c = text[i]
        if c == "]":
            full = "".join(name).lower()
            section, dot, sub = full.partition(".")
            return (section, sub if dot else None), i + 1
        if c in " \t":
            while i < n and text[i] in " \t":
                i += 1
            if i >= n or text[i] != '"':
                return None, i
            i += 1
            sub = []
            while i < n and text[i] != '"':
                c = text[i]
                if c == "\n":
                    return None, i
                if c == "\\":
                    i += 1
                    if i >= n or text[i] == "\n":
                        return None, i
                    c = text[i]
                sub.append(c)
                i += 1
            if i >= n:
                return None, i
            i += 1  # the closing double quote
            if i >= n or text[i] != "]":
                return None, i
            return ("".join(name).lower(), "".join(sub)), i + 1
        if not (_is_key_char(c) or c == "."):
            return None, i
        name.append(c)
        i += 1
    return None, i


_ESCAPES = {"t": "\t", "n": "\n", "b": "\b", "\\": "\\", '"': '"'}


def _read_value(text: str, i: int) -> Tuple[Optional[str], int]:
    """Parse the value after = (double quotes, backslash escapes and line continuations, comments, surrounding
    whitespace); the value is None when invalid. Return (value, start of the next line)"""
    n, out, quote, comment, trim = len(text), [], False, False, None
    valid = True
    while True:
        if i >= n:
            c = "\n"
        else:
            c = text[i]
            i += 1
            if c == "\r" and i < n and text[i] == "\n":
                c = "\n"
                i += 1
        if c == "\n":
            if quote:
                valid = False
            value = "".join(out if trim is None else out[:trim])
            return (value if valid else None), i
        if comment or not valid:
            continue
        if c.isspace() and not quote:
            if out:
                if trim is None:
                    trim = len(out)
                out.append(c)
            continue
        if not quote and c in ";#":
            comment = True
            continue
        trim = None
        if c == "\\":
            if i < n and text[i] == "\r" and i + 1 < n and text[i + 1] == "\n":
                i += 2
                continue
            nxt = text[i] if i < n else "\n"
            i += 1
            if nxt == "\n":
                continue
            if nxt not in _ESCAPES:
                valid = False
                continue
            out.append(_ESCAPES[nxt])
            continue
        if c == '"':
            quote = not quote
            continue
        out.append(c)


def _git_config_entries(text: str) -> List[Tuple[str, Optional[str], str, Optional[str]]]:
    """(lowercase section name, subsection, lowercase key name, value) entries of a Git config file; the value is None
    for a bare key (boolean true) or an invalid value.

    The syntax follows git's rules: # and ; comments, [section "subsection"] and [section.subsection], variables on
    the same line after a section header, double quotes, escapes, and line continuations.
    Invalid lines are skipped (git would reject the whole file; here reading too much is preferred, since the result
    is only used to add protection).
    """
    entries: List[Tuple[str, Optional[str], str, Optional[str]]] = []
    section, subsection = "", None
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c.isspace() or c == "\ufeff":
            i += 1
        elif c in "#;":
            i = _line_end(text, i)
        elif c == "[":
            header, i = _read_header(text, i + 1)
            if header is None:
                section, subsection = "", None
                i = _line_end(text, i)
            else:
                section, subsection = header
        elif c.isascii() and c.isalpha():
            j = i
            while j < n and _is_key_char(text[j]):
                j += 1
            name = text[i:j].lower()
            k = j
            while k < n and text[k] in " \t":
                k += 1
            if k >= n or text[k] in "\r\n#;":
                entries.append((section, subsection, name, None))
                i = _line_end(text, k) if k < n and text[k] in "#;" else k
            elif text[k] == "=":
                value, i = _read_value(text, k + 1)
                if value is not None:
                    entries.append((section, subsection, name, value))
            else:
                i = _line_end(text, k)
        else:
            i = _line_end(text, i)
    return entries


def _include_target(config_file: Path, value: str) -> Optional[Path]:
    """The file an include.path / includeIf.*.path value points to: ~ is expanded, and a relative path is relative to
    the directory of the config file it appears in"""
    if not value or value.startswith("%(prefix)"):
        return None
    target = Path(os.path.expanduser(value))
    if not target.is_absolute():
        target = config_file.parent / target
    return Path(os.path.abspath(str(target)))


def _scan_git_configs(files: Iterable[Path]) -> Tuple[List[Path], List[str]]:
    """Find the include targets and core.hooksPath values in the config files (and the files they pull in via
    include/includeIf, whether or not the condition holds or the file exists): return (include targets, hooksPath values)."""
    queue = [(Path(f), 0) for f in files]
    seen = set()
    includes: List[Path] = []
    hooks_paths: List[str] = []
    while queue and len(seen) < _MAX_CONFIG_FILES:
        path, depth = queue.pop(0)
        key = os.path.abspath(str(path))
        if key in seen:
            continue
        seen.add(key)
        text = _read_small_file(path)
        if not text:
            continue
        for section, subsection, name, value in _git_config_entries(text):
            if value is None:
                continue
            if section in ("include", "includeif") and name == "path":
                target = _include_target(path, value)
                if target is not None:
                    includes.append(target)
                    if depth < _MAX_INCLUDE_DEPTH:
                        queue.append((target, depth + 1))
            elif section == "core" and subsection is None and name == "hookspath":
                hooks_paths.append(value)
    return includes, hooks_paths


def _listed_config(listing: str, root: Path) -> Tuple[List[Path], List[Path]]:
    """Output of git config --list --show-origin -z: return (config origin files, the include targets among them)"""
    chunks = listing.split("\0")
    origins: List[Path] = []
    includes: List[Path] = []
    for origin, entry in zip(chunks[0::2], chunks[1::2]):
        if not origin.startswith("file:") or len(origin) == len("file:"):
            continue
        path = Path(origin[len("file:"):])
        path = path if path.is_absolute() else root / path
        if path not in origins:
            origins.append(path)
        key, newline, value = entry.partition("\n")
        section, _, rest = key.partition(".")
        if newline and section.lower() in ("include", "includeif") and rest.lower().rsplit(".", 1)[-1] == "path":
            target = _include_target(path, value)
            if target is not None:
                includes.append(target)
    return origins, includes


def _unique(paths: Iterable[Path]) -> List[Path]:
    seen, out = set(), []
    for path in paths:
        key = os.path.normcase(os.path.abspath(str(path)))
        if key not in seen:
            seen.add(key)
            out.append(Path(path))
    return out
