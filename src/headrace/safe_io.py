"""
Safe I/O - writes inside the project that never go through a symlink, and the reads the one reader is built on

Writes go through verified directories (no symlink, no reparse point between the project root and the target) and
replace files atomically. Of the reads, safe_read_text, read_text_in_dir and read_small_file_within follow no symlink
and read no special file; read_small_file reads a regular file of at most a bound without blocking on a named pipe and
follows a symlink wherever it leads (a path the person names). A file whose path the repository can shape is read by
repository_files.read_repository_file, built on these. The cache directory is created with its own .gitignore. Split
out of utils.py, which re-exports every name.
"""
import errno
import os
import re
import secrets
import stat
import unicodedata
from pathlib import Path
from typing import Iterable, Optional, Sequence, Tuple, Union


class PathOutsideProject(ValueError):
    """The path is empty or, once resolved, lies outside the project directory"""


class UnsafePath(PathOutsideProject):
    """A component of the write path (between the project root and the target) is a symlink or not a directory, so the write is refused"""


CACHE_GITIGNORE = "*\n"

# Reparse points on Windows, such as directory junctions, are treated as symlinks too
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_NONBLOCK = getattr(os, "O_NONBLOCK", 0)
_BINARY = getattr(os, "O_BINARY", 0)
GUARD_DIR = ".headrace"
# What the fixed form of the name of an atomic write's temporary file begins with (_temporary_name): 16 random
# hexadecimal digits and ".tmp" follow
TEMPORARY_PREFIX = ".headrace-tmp."


# A probe of a path counts these failures as "absent" and raises any other, as pathlib's own probes do on Python 3.10
# to 3.13; from 3.14 on pathlib's probes return False for every failure (a directory that cannot be searched included)
_ABSENT_ERRNOS = (errno.ENOENT, errno.ENOTDIR, errno.EBADF, errno.ELOOP)
_ABSENT_WINERRORS = (21, 123, 1921)  # not ready, invalid name, too many levels of symbolic links


def _mode_of(path: Union[str, Path], follow: bool) -> Optional[int]:
    """The st_mode of path (lstat when not follow); None when it is absent or cannot be encoded; any other OSError,
    such as PermissionError for a path in a directory that cannot be searched, is raised on every Python version"""
    try:
        return (os.stat(path) if follow else os.lstat(path)).st_mode
    except OSError as e:
        if getattr(e, "errno", None) in _ABSENT_ERRNOS or getattr(e, "winerror", None) in _ABSENT_WINERRORS:
            return None
        raise
    except ValueError:
        return None


def path_exists(path: Union[str, Path]) -> bool:
    """What pathlib's Path.exists answers, with the reading of Python 3.10 to 3.13 on every version (see _mode_of)"""
    return _mode_of(path, True) is not None


def path_is_file(path: Union[str, Path]) -> bool:
    """What pathlib's Path.is_file answers, with the reading of Python 3.10 to 3.13 on every version (see _mode_of)"""
    mode = _mode_of(path, True)
    return mode is not None and stat.S_ISREG(mode)


def path_is_dir(path: Union[str, Path]) -> bool:
    """What pathlib's Path.is_dir answers, with the reading of Python 3.10 to 3.13 on every version (see _mode_of)"""
    mode = _mode_of(path, True)
    return mode is not None and stat.S_ISDIR(mode)


def path_is_symlink(path: Union[str, Path]) -> bool:
    """What pathlib's Path.is_symlink answers, with the reading of Python 3.10 to 3.13 on every version (see _mode_of)"""
    mode = _mode_of(path, False)
    return mode is not None and stat.S_ISLNK(mode)


def name_key(name: str) -> str:
    """The canonical form for comparing file names or path components by name: NFC-normalized, then casefolded.

    macOS (APFS) treats NFC and NFD spellings, and spellings differing only in case, as the same file; comparing in
    this form is what keeps another spelling from slipping past.
    """
    return unicodedata.normalize("NFC", name).casefold()


def _strip_format_chars(name: str) -> str:
    """Remove Unicode format characters (category Cf) such as zero-width characters"""
    return "".join(ch for ch in name if unicodedata.category(ch) != "Cf")


def _component_key(name: str) -> str:
    """Comparison form of a path component: name_key (NFC + casefold), ignoring format characters such as zero-width
    ones and the trailing dots and spaces that Windows ignores (here, in the foundation, so that the rules key baseline
    compares as safe_write does: line R-B of 2026-12-12)"""
    return name_key(_strip_format_chars(name)).rstrip(". ")


# The names of the Git directory, in _component_key's form: writing files in it can make git run arbitrary commands
# (core.fsmonitor, hooks, etc.); git~1 is the Windows 8.3 short name. safe_write refuses a path through it
# (enforcement_policy) and the rules key baseline cannot name one (baseline.baseline_path)
GIT_DIR_NAMES = {".git", "git~1"}


def _is_link(st: os.stat_result) -> bool:
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & _REPARSE_POINT)


def _relative_parts(root: Union[str, Path], path: Union[str, Path]) -> Tuple[Path, Tuple[str, ...]]:
    """Return (the resolved root, the components of path relative to the root). Only lexical normalization is applied; symlinks in path are not resolved."""
    root_abs = Path(os.path.abspath(str(root)))
    root_real = root_abs.resolve()
    candidate = Path(path)
    if candidate.is_absolute():
        normalized = Path(os.path.normpath(str(candidate)))
        for base in (root_abs, root_real):
            try:
                rel = normalized.relative_to(base)
                break
            except ValueError:
                continue
        else:
            raise PathOutsideProject(f"path is outside the project directory: {path}")
    else:
        rel = Path(os.path.normpath(str(candidate))) if str(candidate) else Path(".")
    parts = tuple(part for part in rel.parts if part not in ("", "."))
    if rel.is_absolute() or ".." in parts:
        raise PathOutsideProject(f"path is outside the project directory: {path}")
    return root_real, parts


def _verified_dir(root_real: Path, parts: Tuple[str, ...], create: bool) -> Path:
    """Check (and create if needed) the directory components level by level: each level must be a real directory, not a symlink."""
    current = root_real
    for i, part in enumerate(parts):
        current = current / part
        shown = "/".join(parts[:i + 1])
        try:
            st = os.lstat(current)
        except FileNotFoundError:
            if not create:
                raise
            try:
                os.mkdir(current)
            except FileExistsError:
                pass
            st = os.lstat(current)
        if _is_link(st):
            raise UnsafePath(f"path component is a symlink, refusing to write: {shown}")
        if not stat.S_ISDIR(st.st_mode):
            raise UnsafePath(f"path component is not a directory, refusing to write: {shown}")
    return current


def safe_mkdir(root: Union[str, Path], path: Union[str, Path]) -> Path:
    """Create directory path inside the project root root (relative to root, or an absolute path inside root) and return the resolved absolute path.

    Raise UnsafePath when any component between root and path is a symlink or not a directory; raise
    PathOutsideProject when path lies outside root.
    root itself may be reached through a symlink (that is the location the caller chose).
    """
    root_real, parts = _relative_parts(root, path)
    return _verified_dir(root_real, parts, create=True)


def safe_write_text(root: Union[str, Path], path: Union[str, Path], text: str,
                    encoding: str = "utf-8", overwrite: bool = True) -> Optional[Path]:
    """Safely write a text file inside the project root root and return the absolute path written.

    - Encode first: if encoding fails, nothing on disk changes;
    - Directory components must not be symlinks (UnsafePath); missing directories are created;
    - Write a temporary file in the same directory first, then replace atomically with os.replace: if the target is a
      symlink, the link itself is replaced, not followed;
    - Permission bits of an existing file are kept, a new file gets 0o666 & ~umask; if an existing regular file is not
      writable by the current user (read-only), raise PermissionError and do not replace it;
    - With overwrite=False, create the file only if the target does not exist (without following symlinks); if the
      target exists (including a dangling link), write nothing and return None.
    """
    data = text.encode(encoding)
    root_real, parts = _relative_parts(root, path)
    if not parts:
        raise IsADirectoryError(errno.EISDIR, "target is the project root directory", ".")
    directory = _verified_dir(root_real, parts[:-1], create=True)
    name = parts[-1]
    target = directory / name
    shown = "/".join(parts)

    if not overwrite:
        try:
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW | _BINARY, 0o666)
        except FileExistsError:
            return None
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
        except BaseException:
            _unlink_quietly(target)
            raise
        return target

    return _replace_in_dir(directory, name, data, shown)


def write_text_in_dir(directory: Union[str, Path], name: str, text: str, encoding: str = "utf-8") -> Path:
    """Atomically write file name into a directory the caller has already checked (the return value of safe_mkdir /
    ensure_cache_dir) and return its path.

    The directory chain is not checked again level by level, which suits many small files in one directory (cache
    entries); otherwise the same as safe_write_text: temporary file + os.replace, a symlink target has the link itself
    replaced, permission bits are kept, read-only files are not replaced.
    """
    data = text.encode(encoding)
    _check_name(name)
    return _replace_in_dir(Path(directory), name, data, name)


def link_in_dir(directory: Union[str, Path], name: str, new_name: str) -> Path:
    """Give the file name a second name, new_name, in a directory the caller has already checked (the return value of
    safe_mkdir / ensure_cache_dir), and return its path. It never replaces what stands at new_name: the system makes
    the hard link in one step, which fails where the name exists, whatever stands there (FileExistsError; a directory
    and a link that leads nowhere too), so no other process can put a file there between a look and the step. Where
    new_name is the same file already (a process stopped after this step), it is done. The caller then replaces name
    by safe_write_text, which leaves the file whole under new_name. A file the user made read-only gets no second name
    (PermissionError), as _replace_in_dir never replaces one. An OSError leaves both as they were; a file system
    without hard links gives one. The caller has also made sure that name itself is no symbolic link (the one reader
    refuses one): the system's call may follow a link there, to a file outside the directory"""
    _check_name(name)
    _check_name(new_name)
    path, new_path = Path(directory) / name, Path(directory) / new_name
    if path_exists(path) and not os.access(path, os.W_OK):
        raise PermissionError(errno.EACCES, "file is read-only", name)
    try:
        os.link(path, new_path)
    except FileExistsError:
        if not same_entry(path, new_path):
            raise
    return new_path


def _temporary_name(name: str) -> str:
    """The name of the temporary file beside the target name: the shorter of the target's own form (the name with a
    suffix, 14 characters longer) and a fixed form of 34 characters (AZL-44).

    The own form keeps every short name's temporary path as short as it was, so a directory near the system's path
    limit still takes it; the fixed form keeps a name as long as the file system takes (255) from making a temporary
    name it refuses. The fixed form is ASCII, so where it has fewer characters it is not longer in bytes or in UTF-16
    units either."""
    own = f".{name}.{secrets.token_hex(4)}.tmp"
    fixed = f"{TEMPORARY_PREFIX}{secrets.token_hex(8)}.tmp"
    return own if len(own) <= len(fixed) else fixed


def _replace_in_dir(directory: Path, name: str, data: bytes, shown: str) -> Path:
    """Atomically write name into an already checked directory, using a temporary file in the same directory + os.replace

    The one place every replace of a file goes through (ledger row 12-10, design K9 2.4): over an existing regular file
    the temporary file is created 0o600, so a file others may not read is never readable by them while it is written,
    and before the replace it takes the target's permission bits and, where the system lets the writer (a group the
    writer belongs to), the target's group; the owner becomes the writer (only root could keep another), as
    docs/API.md says. A new file is created 0o666 less the umask, as before: there is no older content to protect"""
    target = directory / name
    kept = None  # (permission bits, group) of the regular file replaced
    try:
        st = os.lstat(target)
    except FileNotFoundError:
        st = None
    if st is not None and not _is_link(st):
        if stat.S_ISDIR(st.st_mode):
            raise IsADirectoryError(errno.EISDIR, "target is a directory", shown)
        if stat.S_ISREG(st.st_mode):
            # os.replace only needs the directory to be writable and would silently swap out a file the user made read-only: read-only files are never replaced
            if not os.access(target, os.W_OK):
                raise PermissionError(errno.EACCES, "target file is read-only, not overwriting", shown)
            kept = (stat.S_IMODE(st.st_mode), st.st_gid)

    for _ in range(100):
        tmp = directory / _temporary_name(name)
        try:
            # 0o600 over an existing file: nobody else reads what is written until it has the target's mode
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW | _BINARY,
                         0o666 if kept is None else 0o600)
            break
        except FileExistsError:
            continue
    else:
        raise FileExistsError(errno.EEXIST, "cannot create a temporary file", shown)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            if kept is not None:
                _keep_group_and_mode(f.fileno(), tmp, *kept)
        os.replace(tmp, target)
    except BaseException:
        _unlink_quietly(tmp)
        raise
    return target


# What a system answers when it does not let the writer give a file a group (not a member, or no groups at all)
_GROUP_REFUSED = {errno.EPERM, errno.EACCES, errno.EINVAL, getattr(errno, "ENOTSUP", errno.EPERM),
                  getattr(errno, "EOPNOTSUPP", errno.EPERM), getattr(errno, "ENOSYS", errno.EPERM)}


def _keep_group_and_mode(fd: int, tmp: Path, mode: int, group: int) -> None:
    """The temporary file open at fd takes the replaced file's group, where the system lets the writer, and then its
    permission bits (after the group: a change of group may clear the set-group-ID bit)"""
    fchown = getattr(os, "fchown", None)
    if fchown is not None and os.fstat(fd).st_gid != group:
        try:
            fchown(fd, -1, group)
        except OSError as e:
            if e.errno not in _GROUP_REFUSED:
                raise
    if hasattr(os, "fchmod") and os.name != "nt":
        os.fchmod(fd, mode)
    else:
        os.chmod(tmp, mode)


def safe_read_text(root: Union[str, Path], path: Union[str, Path], encoding: str = "utf-8") -> str:
    """Read a file inside the project; raise UnsafePath, without following, when any component of the path (including the file itself) is a symlink."""
    root_real, parts = _relative_parts(root, path)
    if not parts:
        raise IsADirectoryError(errno.EISDIR, "target is the project root directory", ".")
    directory = _verified_dir(root_real, parts[:-1], create=False)
    return _read_in_dir(directory, parts[-1], encoding, "/".join(parts))


def read_text_in_dir(directory: Union[str, Path], name: str, encoding: str = "utf-8") -> str:
    """Read the regular file name in a directory the caller has already checked; raise UnsafePath when the file itself is a symlink or not a regular file."""
    _check_name(name)
    return _read_in_dir(Path(directory), name, encoding, name)


def _read_in_dir(directory: Path, name: str, encoding: str, shown: str) -> str:
    """Read a regular file in an already checked directory without following symlinks or blocking on a named pipe"""
    with os.fdopen(_open_in_dir(directory, name, shown), "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise UnsafePath(f"not a regular file, refusing to read: {shown}")
        return f.read().decode(encoding)


def _open_in_dir(directory: Path, name: str, shown: str) -> int:
    """A descriptor of the file name in an already checked directory, opened for reading without following it when it
    is a symlink (UnsafePath) or blocking on a named pipe"""
    target = directory / name
    if not _NOFOLLOW and _is_link(os.lstat(target)):
        raise UnsafePath(f"file is a symlink, refusing to read: {shown}")
    try:
        return os.open(target, os.O_RDONLY | _NOFOLLOW | _NONBLOCK | _BINARY)
    except OSError as e:
        if e.errno in (errno.ELOOP, errno.EMLINK):
            raise UnsafePath(f"file is a symlink, refusing to read: {shown}") from None
        raise


MAX_CONFIG_BYTES = 1 << 20


class NotRegularFile(ValueError):
    """The configuration file to read is not a regular file (a named pipe, device, directory, etc.) or exceeds the size limit"""


def read_small_file(path: Union[str, Path], max_bytes: int = MAX_CONFIG_BYTES) -> bytes:
    """Read a regular file of at most max_bytes bytes (following symlinks); used for rules files, the enforcement layer configuration, git configuration, etc.

    Opened non-blocking: a named pipe cannot hang the caller, and special files such as devices and directories are
    not read.
    Raise OSError when the file cannot be opened; raise NotRegularFile (with no path in the reason) when it is not a
    regular file or exceeds the limit.
    """
    return _bounded_read(os.open(str(path), os.O_RDONLY | _NONBLOCK | _BINARY), max_bytes)


def read_small_file_within(root: Union[str, Path], path: Union[str, Path], max_bytes: int = MAX_CONFIG_BYTES) -> bytes:
    """Read a regular file inside root of at most max_bytes bytes without following a symlink, neither a directory on
    the way nor the file itself (safe_read_text's walk with read_small_file's limit): raise UnsafePath for a symlink,
    NotRegularFile when the file is not a regular file or exceeds the limit, OSError when it cannot be opened"""
    root_real, parts = _relative_parts(root, path)
    if not parts:
        raise IsADirectoryError(errno.EISDIR, "target is the project root directory", ".")
    directory = _verified_dir(root_real, parts[:-1], create=False)
    return _bounded_read(_open_in_dir(directory, parts[-1], "/".join(parts)), max_bytes)


def _bounded_read(fd: int, max_bytes: int) -> bytes:
    """The bytes of the regular file open at fd (closed after), at most max_bytes; NotRegularFile otherwise"""
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise NotRegularFile("not a regular file")
        chunks, size = [], 0
        while size <= max_bytes:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
    finally:
        os.close(fd)
    if size > max_bytes:
        raise NotRegularFile(f"file exceeds {max_bytes} bytes")
    return b"".join(chunks)


def _check_name(name: str) -> None:
    """A single file name: not empty, not . or .., and without path separators"""
    separators = [sep for sep in ("/", os.sep, os.altsep) if sep]
    if not name or name in (".", "..") or any(sep in name for sep in separators):
        raise PathOutsideProject(f"not a single file name: {name}")


def _unlink_quietly(path: Path) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def is_real_dir(root: Union[str, Path], path: Union[str, Path]) -> bool:
    """path exists, lies inside root, and every level from root down to it is a real directory (no symlinks). Creates nothing."""
    try:
        root_real, parts = _relative_parts(root, path)
        _verified_dir(root_real, parts, create=False)
    except (OSError, ValueError):
        return False
    return True


def is_lexically_within(root: Union[str, Path], path: Union[str, Path]) -> bool:
    """Whether path (relative to root, or absolute) lies lexically inside root, without resolving symlinks in path."""
    try:
        _relative_parts(root, path)
    except PathOutsideProject:
        return False
    return True


def verified_dir(root: Union[str, Path], path: Union[str, Path]) -> Path:
    """Return the resolved absolute path of the existing directory path; every level from root down to it must be a real directory (not a symlink). Creates nothing.

    Raise FileNotFoundError when the directory does not exist, and UnsafePath when a component is a symlink or not a
    directory.
    """
    root_real, parts = _relative_parts(root, path)
    return _verified_dir(root_real, parts, create=False)


def cache_write_root(project: Union[str, Path, None], cache_dir: Union[str, Path]) -> Path:
    """The write root for the cache directory: no symlinks are allowed between it and the cache files.

    A cache under <project>/.headrace (the project's default cache) is rooted at the project root, so links planted in
    advance by a malicious repository cannot redirect the writes elsewhere; any other location was chosen explicitly
    by the caller and is rooted at the cache directory itself (which may be reached through a symlink), created along
    with its parents by ensure_cache_dir.
    """
    cache_abs = Path(os.path.abspath(cache_dir))
    if project is not None:
        try:
            _, parts = _relative_parts(project, cache_abs)
        except PathOutsideProject:
            parts = ()
        if parts and name_key(parts[0]) == GUARD_DIR:
            return Path(os.path.abspath(project))
    return cache_abs


def ensure_cache_dir(cache_dir: Union[str, Path], root: Union[str, Path, None] = None) -> Path:
    """Create the cache directory with a .gitignore containing *, so the cache never shows up in git status; return the resolved path of the cache directory.

    root is the write root: when the cache directory is under root, there must be no symlinks between root and the
    cache directory (UnsafePath), and a .gitignore marker that is a symlink or a special file is replaced with a regular
    file, not followed. When the cache directory is root itself, lies outside root, or no root is given, it is treated
    as a location the caller chose explicitly: it is created along with its parent directories, and only the inside of
    the cache directory is checked.
    """
    cache_dir = Path(os.path.abspath(cache_dir))  # same as open(): a relative path is relative to the current directory
    if root is None or not is_lexically_within(root, cache_dir):
        root = cache_dir
    if Path(os.path.abspath(root)) == cache_dir:
        cache_dir.mkdir(parents=True, exist_ok=True)
    directory = safe_mkdir(root, cache_dir)
    marker = directory / ".gitignore"
    try:
        needs_marker = not stat.S_ISREG(os.lstat(marker).st_mode)
    except FileNotFoundError:
        needs_marker = True
    if needs_marker:
        safe_write_text(directory, ".gitignore", CACHE_GITIGNORE)
    return directory


def error_reason(error: BaseException) -> str:
    """The failure reason without absolute paths (the string form of an OSError includes the file name, which may be an absolute temporary file path)"""
    if isinstance(error, OSError):
        return error.strerror or error.__class__.__name__
    return str(error) or error.__class__.__name__


# An absolute path in a sentence another program or an exception wrote (POSIX, a drive letter, a share), never the end
# of a relative path nor a web address; of a file: address, its path. Between quotes, whole (a quote before a letter is
# part of a name: o'neil). Without them it ends at the first blank or colon: the words after it, the cause among them,
# always stay, and so does the rest of a path that holds a blank or a colon, which nothing tells from those words. The
# roots: Windows' extended forms (of a drive, of a share), a share, a drive (in a file: address after its /), and /
_ABSOLUTE = r"(?:\\\\[?.]\\(?:UNC\\|[A-Za-z]:\\)?|\\\\|/?[A-Za-z]:[\\/]|/)"
_ABSOLUTE_PATH = re.compile(rf"""(?<=['"]){_ABSOLUTE}.*?(?=['"](?:\W|$))"""
                            rf"""|(?:(?<=file://)|(?<![\w./\\~-])(?!(?<=:)//)){_ABSOLUTE}"""
                            r"""(?:(?:[^\s:'"]|(?<=\w)['"](?=\w))*[\\/])?[^\s'",:;)\\/]*""")


def without_machine_paths(said: str, places: Iterable[Union[str, Path]] = ()) -> str:
    """said on one line and with no absolute path of this machine: a path under one of places is named from there, any
    other by its last name. The one maker of a reason whose words another program or an exception wrote"""
    spelled = {spelling for place in places for spelling in (str(place), Path(place).as_posix())}
    ordered = sorted(spelled, key=len, reverse=True)
    lines = [" ".join(line.split()) for line in said.splitlines()]
    return " ".join(_ABSOLUTE_PATH.sub(_last_name, _from_the_places(line, ordered)) for line in lines if line)


# What stands before a path in a sentence
_BEFORE = " '\"(=:,;"


def _from_the_places(line: str, places: Sequence[str]) -> str:
    """line with the paths under places (the longest first) named from there, then the places that stand whole"""
    for place in places:
        for separator in "/\\":
            line = _from_the_place(line, place + separator)
    for place in places:
        line = _the_place_itself(line, place)
    return line


def _from_the_place(said: str, place: str) -> str:
    """said with the paths under place (its trailing separator included) named from there; a longer path that only holds
    those characters is left to _ABSOLUTE_PATH"""
    head, *rest = said.split(place)
    for part in rest:
        head += part if not head or head[-1] in _BEFORE else place + part
    return head


def _the_place_itself(said: str, place: str) -> str:
    """said with place, where it stands whole, as its last name, whatever blanks it holds: at the end of the line, or
    between a pair of quotes. Before anything else it cannot be told from the beginning of a longer name, and is left
    to _ABSOLUTE_PATH"""
    name = Path(place).name
    if not name:  # a root, which begins every path
        return said
    head, *rest = said.split(place)
    for part in rest:
        before = head[-1:]
        quoted = before in ("'", '"') and part[:1] == before and not part[1:2].isalnum()
        head += (name if quoted or (not part and before in _BEFORE) else place) + part
    return head


def _last_name(path) -> str:
    """The last name of an absolute path (a match of _ABSOLUTE_PATH); the separator for a root"""
    return path[0].replace("\\", "/").rstrip("/").rsplit("/", 1)[-1] or "/"


def _identity(path: Union[str, Path], follow: bool = True) -> Optional[Tuple[int, int]]:
    """File identity (st_dev, st_ino), following symlinks (follow False: of the directory entry itself, a link as the
    link); None when the file does not exist or the file system provides no inode. The one identity function (moved
    here from git_state, which still offers it, by the lead's ruling 1 of w79)"""
    try:
        st = os.stat(str(path)) if follow else os.lstat(str(path))
    except (OSError, ValueError):
        return None
    return (st.st_dev, st.st_ino) if st.st_ino else None


def same_entry(one: Union[str, Path], other: Union[str, Path]) -> bool:
    """Whether the two paths are the same directory entry, by the identity of each entry itself (lstat: a link as the
    link, so two links to one target are two entries), taken now, when it is asked. Equal absolute texts answer
    first; where the system gives no identity for an entry (an inode of 0), or one cannot be looked at, the text
    alone decides"""
    one, other = os.path.abspath(os.fspath(one)), os.path.abspath(os.fspath(other))
    if one == other:
        return True
    entry = _identity(one, follow=False)
    return entry is not None and entry == _identity(other, follow=False)
