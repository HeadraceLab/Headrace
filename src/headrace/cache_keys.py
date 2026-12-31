"""
Cache keys - the local key that signs disk cache entries

Cache entries are signed with HMAC-SHA256 using a random key that exists only in this machine's user cache directory.
Split out of utils.py, which re-exports every name.
"""
import errno
import hashlib
import hmac
import json
import os
import secrets
import stat
import sys
import threading
from pathlib import Path
from typing import Dict, Any, Optional

from .log import write_log
from .safe_io import _NOFOLLOW, _NONBLOCK, _BINARY, _is_link, _unlink_quietly, error_reason


# ---------- Local cache key: signatures for disk cache entries ----------
# A repository can ship cache files under .headrace/cache in advance. Cache entries are signed with HMAC-SHA256 using a
# random key that exists only in this machine's user cache directory, and only entries with a valid signature are
# trusted; when the key is unavailable, the disk cache is used only for change detection.

KEY_DIR_ENV = "HEADRACE_KEY_DIR"
CACHE_KEY_NAME = "cache-key"
CACHE_KEY_BYTES = 32
_KEY_DIR_NAME = "headrace"
_KEYS: Dict[str, bytes] = {}
_KEY_WARNED = set()
_KEY_LOCK = threading.Lock()


class UnusableKey(ValueError):
    """The key file exists but cannot be used (a symlink, not a regular file, permissions too broad, owned by another user, wrong length)"""


def cache_key_dir() -> Optional[Path]:
    """Directory holding the local cache key: HEADRACE_KEY_DIR; otherwise ~/Library/Caches/headrace on macOS,
    %LOCALAPPDATA%\\headrace on Windows, and elsewhere headrace under $XDG_CACHE_HOME (must be an absolute path) or ~/.cache.
    Return None when the user directory cannot be determined."""
    configured = os.environ.get(KEY_DIR_ENV)
    if configured:
        return Path(os.path.abspath(os.path.expanduser(configured)))
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        if local and os.path.isabs(local):
            return Path(local) / _KEY_DIR_NAME
    elif sys.platform != "darwin":
        xdg = os.environ.get("XDG_CACHE_HOME")
        if xdg and os.path.isabs(xdg):
            return Path(xdg) / _KEY_DIR_NAME
    try:
        home = Path.home()
    except (RuntimeError, KeyError, OSError):
        return None
    if not home.is_absolute():
        return None
    if sys.platform == "darwin":
        return home / "Library" / "Caches" / _KEY_DIR_NAME
    if sys.platform == "win32":
        return home / "AppData" / "Local" / _KEY_DIR_NAME
    return home / ".cache" / _KEY_DIR_NAME


def cache_key(create: bool = False) -> Optional[bytes]:
    """The local cache signing key (32 bytes); return None when unavailable, in which case the caller does not trust results from the disk cache.

    With create=True (before writing the cache), create the key if it does not exist: write a temporary file (0600) in
    the same directory first, then put it in place with a hard link, which never overwrites a concurrently created or
    existing file. An existing key file is neither used nor replaced when it is a symlink, not a regular file, of the
    wrong length, or (on POSIX) not owned by the current user or has any group or other permissions. Problems with a
    given directory are warned about only once per process.
    """
    directory = cache_key_dir()
    if directory is None:
        _warn_key_once("", "cannot determine the user cache directory")
        return None
    memo = str(directory)
    with _KEY_LOCK:
        key = _KEYS.get(memo)
        if key is not None:
            return key
        try:
            key = _read_key(directory)
            if key is None and create:
                key = _create_key(directory)
        except UnusableKey as e:
            _warn_key_once(memo, str(e))
            return None
        except OSError as e:
            _warn_key_once(memo, error_reason(e))
            return None
        if key is not None:
            _KEYS[memo] = key
        return key


def _warn_key_once(memo: str, reason: str) -> None:
    if memo in _KEY_WARNED:
        return
    _KEY_WARNED.add(memo)
    write_log(f"local cache key unavailable ({reason}): the disk cache is used only for change detection, and scan "
              f"results are parsed again in each process; set the environment variable {KEY_DIR_ENV} to a writable "
              "directory that only you can access", "warning")


def _read_key(directory: Path) -> Optional[bytes]:
    """Read the existing key; return None when it does not exist, and raise UnusableKey when it exists but cannot be used"""
    target = directory / CACHE_KEY_NAME
    try:
        if not _NOFOLLOW and _is_link(os.lstat(target)):
            raise UnusableKey("key file is a symlink")
        fd = os.open(target, os.O_RDONLY | _NOFOLLOW | _NONBLOCK | _BINARY)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as e:
        if e.errno in (errno.ELOOP, errno.EMLINK):
            raise UnusableKey("key file is a symlink") from None
        raise
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise UnusableKey("key file is not a regular file")
        if hasattr(os, "geteuid") and os.name == "posix":
            if st.st_uid != os.geteuid():
                raise UnusableKey("key file is not owned by the current user")
            if stat.S_IMODE(st.st_mode) & 0o077:
                raise UnusableKey("key file permissions are too broad, should be 0600")
        data = os.read(fd, CACHE_KEY_BYTES + 1)
    finally:
        os.close(fd)
    if len(data) != CACHE_KEY_BYTES:
        raise UnusableKey(f"key file length is not {CACHE_KEY_BYTES} bytes")
    return data


def _create_key(directory: Path) -> Optional[bytes]:
    os.makedirs(directory, mode=0o700, exist_ok=True)
    tmp = directory / f".{CACHE_KEY_NAME}.{secrets.token_hex(4)}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW | _BINARY, 0o600)
    try:
        try:
            os.write(fd, secrets.token_bytes(CACHE_KEY_BYTES))
        finally:
            os.close(fd)
        os.chmod(tmp, 0o600)
        try:
            os.link(tmp, directory / CACHE_KEY_NAME)  # atomic, and never overwrites a concurrently created key
        except FileExistsError:
            pass
        except OSError:
            # The file system does not support hard links: rename only when the target does not exist (on Windows, renaming onto an existing target fails rather than overwriting)
            if not os.path.lexists(directory / CACHE_KEY_NAME):
                os.rename(tmp, directory / CACHE_KEY_NAME)
    finally:
        _unlink_quietly(tmp)
    return _read_key(directory)


def sign_record(key: bytes, purpose: str, payload: Any) -> str:
    """Signature of a cache entry: HMAC-SHA256(key, purpose + canonical JSON). purpose tells the caches apart, so a signature cannot be reused for another."""
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hmac.new(key, (purpose + "\n" + text).encode("utf-8"), hashlib.sha256).hexdigest()


def record_signature_ok(key: Optional[bytes], purpose: str, payload: Any, signature: Any) -> bool:
    """Whether the signature is valid; an entry with no key, no signature, or that cannot be canonicalized is always invalid"""
    if key is None or not isinstance(signature, str):
        return False
    try:
        expected = sign_record(key, purpose, payload)
    except (TypeError, ValueError, RecursionError):
        return False
    return hmac.compare_digest(expected, signature)
