"""The compile commands of the C++ project model (cpp_projects.py): a command line split by the POSIX or the Windows
rules (split_command), and the include directories and the project directory it names. Split out of cpp_projects.py
unchanged; cpp_projects re-exports every name."""

import os
import re
from typing import Iterable, List, Optional

from .source_walk import _skip_dir


# The include flags whose value names an include directory (an -iquote directory is an ordinary root), joined to
# the flag or as the next argument
_JOINED_FLAGS = ("-isystem", "-iquote", "-I", "/I")
# The compilers whose command lines follow the Windows rules (no posix quoting; backslashes are path separators)
_WINDOWS_COMPILERS = ("cl.exe", "clang-cl.exe")
# A Windows absolute path (C:\x, C:/x), read on a POSIX system: outside the project
_WINDOWS_ABSOLUTE = re.compile(r"[A-Za-z]:[\\/]")


def split_command(command: str) -> List[str]:
    """The arguments of a compile command string: the POSIX split (_split_posix, what shlex.split gives, in linear
    time), or, for a Windows command line (the compiler token ends in cl.exe or clang-cl.exe, or the command holds a
    backslash followed by a letter while its compiler token is no POSIX absolute path: behaviour-B round 1,
    finding 7), the Windows split (_split_windows: backslashes kept, double quotes dropped, a quote opening mid-token
    joined to it, R17 and Addendum 6 item 8); a command either rejects (an unclosed quote) gives none"""
    text = str(command)
    first = text.lstrip().split(None, 1)[0] if text.strip() else ""
    windows = _windows_compiler(first) or (not first.startswith("/") and any(
        text[at + 1:at + 2].isalpha() for at in _backslashes(text)))
    try:
        if windows:
            return _split_windows(text)
        return _split_posix(text)
    except ValueError:
        return []


def _windows_compiler(token: str) -> bool:
    """Whether a compiler token (quotes stripped) names cl.exe or clang-cl.exe, in any case"""
    return token.strip('"').lower().endswith(_WINDOWS_COMPILERS)


# The POSIX split: whitespace, the runs of ordinary characters outside quotes, inside double quotes
_POSIX_SPACE = " \t\r\n"
_POSIX_PLAIN = re.compile(r"[^ \t\r\n'\"\\]+")
_POSIX_QUOTED = re.compile(r'[^"\\]+')


def _split_posix(text: str) -> List[str]:
    """A command line split as shlex.split splits it (POSIX mode: whitespace separates; single quotes keep every
    character; inside double quotes a backslash escapes only a double quote or a backslash; outside quotes a
    backslash escapes any character; a quoted empty string is an argument), in time linear in the text (shlex builds
    each token by string concatenation: robustness round 1, finding 2); ValueError where shlex raises (an unclosed
    quote, a trailing backslash)"""
    arguments: List[str] = []
    current: List[str] = []
    started = False
    at, size = 0, len(text)
    while at < size:
        char = text[at]
        if char in _POSIX_SPACE:
            if started:
                arguments.append("".join(current))
                current, started = [], False
            at += 1
            continue
        started = True
        if char == "'":
            close = text.find("'", at + 1)
            if close == -1:
                raise ValueError("No closing quotation")
            current.append(text[at + 1:close])
            at = close + 1
        elif char == '"':
            at = _posix_double_quoted(text, at + 1, current)
        elif char == "\\":
            if at + 1 >= size:
                raise ValueError("No escaped character")
            current.append(text[at + 1])
            at += 2
        else:
            run = _POSIX_PLAIN.match(text, at)
            current.append(run.group())
            at = run.end()
    if started:
        arguments.append("".join(current))
    return arguments


def _posix_double_quoted(text: str, at: int, current: List[str]) -> int:
    """The double-quoted part of an argument that starts at at (just after its opening quote): its pieces are added to
    current, a backslash escaping only a double quote or a backslash; the offset after its closing quote; ValueError
    without one, or for a backslash at the end of the text"""
    size = len(text)
    while True:
        if at >= size:
            raise ValueError("No closing quotation")
        char = text[at]
        if char == '"':
            return at + 1
        if char == "\\":
            if at + 1 >= size:
                raise ValueError("No escaped character")
            following = text[at + 1]
            current.append(following if following in '"\\' else char + following)
            at += 2
            continue
        run = _POSIX_QUOTED.match(text, at)
        current.append(run.group())
        at = run.end()


def _split_windows(text: str) -> List[str]:
    """A Windows command line split at whitespace outside double quotes: each quote toggles quoting and is dropped,
    wherever it stands in its token (-I"a b" is -Ia b, "/Ia b" is /Ia b), and backslashes are kept as they are;
    ValueError for an unclosed quote"""
    arguments: List[str] = []
    current: List[str] = []
    quoted = started = False
    for char in text:
        if char == '"':
            quoted, started = not quoted, True
        elif char.isspace() and not quoted:
            if started:
                arguments.append("".join(current))
                current, started = [], False
        else:
            current.append(char)
            started = True
    if quoted:
        raise ValueError("No closing quotation")
    if started:
        arguments.append("".join(current))
    return arguments


def _backslashes(text: str) -> Iterable[int]:
    at = text.find("\\")
    while at != -1:
        yield at
        at = text.find("\\", at + 1)


def _include_dirs(arguments: List[str]) -> List[str]:
    """The include directories an argument list names, in flag order: -I<dir>, -I <dir>, -isystem <dir>, -iquote
    <dir>, and, when the compiler (the first argument) is cl.exe or clang-cl.exe, /I<dir> and /I <dir> (on another
    command line /Images/x.o is a path: behaviour-B round 1, finding 6)"""
    flags = _JOINED_FLAGS if arguments and _windows_compiler(arguments[0]) else \
        tuple(flag for flag in _JOINED_FLAGS if flag != "/I")
    found = []
    index = 0
    while index < len(arguments):
        argument = arguments[index]
        for flag in flags:
            if argument == flag:
                if index + 1 < len(arguments):
                    found.append(arguments[index + 1])
                    index += 1
                break
            if argument.startswith(flag):
                found.append(argument[len(flag):])
                break
        index += 1
    return found


def _project_dir(root_abs: str, directory: str, value: str, root_real: Optional[str] = None) -> Optional[str]:
    """The project-relative form of an include directory value read against directory (absolute), when it lies at or
    below the root and in no directory a walk skips; else None. A path outside the root as given is compared again
    by its real path with the root's real path (root_real): a database written through a symbolic link, or with the
    real path of a root opened through one, names the project's directories (behaviour-B round 1, finding 3)"""
    if os.sep == "/":
        if _WINDOWS_ABSOLUTE.match(value) or _WINDOWS_ABSOLUTE.match(directory):
            return None  # a path of another machine's file system
        value = value.replace("\\", "/")
    full = os.path.normpath(os.path.join(directory, value))
    base, rel = root_abs, _relative_inside(root_abs, full)
    if rel is None and root_real is not None:
        base, rel = root_real, _relative_inside(root_real, os.path.realpath(full))
    if rel is None or rel == ".":
        return rel
    # Below two missing levels nothing a skip test reads can exist (no file under the parent, and its own parent
    # missing too), so the path is no longer extended: a deep -I path costs linear time (robustness round 1, finding 11)
    parent, missing = base, 0
    for depth, part in enumerate(rel.split("/")):
        # A path read from a compilation database is configuration: the hard-coded rules only, .gitignore unread
        if _skip_dir(parent, part, depth == 0, rel_dir="", gitignore=None):
            return None
        if missing < 2:
            parent = os.path.join(parent, part)
            if missing or not os.path.isdir(parent):
                missing += 1
    return rel


def _relative_inside(root: str, full: str) -> Optional[str]:
    """full relative to root as a POSIX path ("." for the root), or None when it lies outside"""
    try:
        rel = os.path.relpath(full, root)
    except ValueError:
        return None
    rel = rel.replace(os.sep, "/")
    if rel == ".." or rel.startswith("../") or os.path.isabs(rel):
        return None
    return rel


def _within(root_abs: str, directory: str) -> bool:
    if os.sep == "/" and _WINDOWS_ABSOLUTE.match(directory):
        return False
    try:
        rel = os.path.relpath(directory, root_abs)
    except ValueError:
        return False
    return not (rel == ".." or rel.startswith(".." + os.sep) or os.path.isabs(rel))
