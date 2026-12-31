"""
Utils - shared helper functions

Helpers reused across modules: unified logging, generic serialization, language detection, safe file writes, etc.
"""

import errno
import json
import os
import sys
import threading
from pathlib import Path
from typing import Dict, Any, Iterable, NamedTuple, Optional, Union

# The logger lives in log and the directory walk in source_walk (both re-exported from here)
from .safe_io import path_exists
from .project_place import contains, named_place, same_file
from .visible import count_noun  # noqa: F401  (the one helper of a counted noun, class K, offered by utils)
from .thread_mask import start_with_sigint_blocked
from .log import _CurrentStderrHandler, _stream_usable, get_logger, write_log  # noqa: F401  (still offered by utils)
from .languages import CPP_MARKER_SUFFIXES, SWIFT_MANIFEST, SWIFT_SUFFIXES, is_swift_manifest  # noqa: F401  (still offered by utils)
from .source_walk import (begin_gitignore_listing,  # noqa: F401  (still offered by utils)
                          enter_directory, ignores_file, CPP_BUILD_FILES, CPP_GENERIC_BUILD_FILES, CPP_STRONG_BUILD_FILES, CSHARP_PROJECT_FILE, CSHARP_SOLUTION_FILES, GRADLE_BUILD_FILES, matches_build_file,
                          is_cpp_vendored_path, should_skip_dir, walk_source_files)
from .safe_io import (PathOutsideProject, UnsafePath, CACHE_GITIGNORE,  # noqa: F401  (re-exported: moved to safe_io)
                      _REPARSE_POINT, _NOFOLLOW, _NONBLOCK, _BINARY, GUARD_DIR, name_key, _is_link, _relative_parts,
                      _verified_dir, safe_mkdir, safe_write_text, write_text_in_dir, link_in_dir, _replace_in_dir, safe_read_text,
                      read_text_in_dir, _read_in_dir, MAX_CONFIG_BYTES, NotRegularFile, read_small_file, _check_name,
                      _unlink_quietly, is_real_dir, is_lexically_within, verified_dir, cache_write_root,
                      ensure_cache_dir, error_reason)
from .cache_keys import (KEY_DIR_ENV, CACHE_KEY_NAME, CACHE_KEY_BYTES,  # noqa: F401  (re-exported: moved to cache_keys)
                         _KEY_DIR_NAME, _KEYS, _KEY_WARNED, _KEY_LOCK, UnusableKey, cache_key_dir, cache_key,
                         _warn_key_once, _read_key, _create_key, sign_record, record_signature_ok)
from .jvm_detection import (GRADLE_SETTINGS_FILES,  # noqa: F401  (re-exported: moved to jvm_detection)
                            GRADLE_PLUGIN_IDS, _BUILD_SCRIPT_HEAD, _PLUGIN_ID, _PLUGINS_BLOCK, _PLUGIN_IN_BLOCK,
                            _PLUGIN_APPLIED, _GRADLE_PLUGIN_BLOCK, _GRADLE_SPECIAL, _PLAIN_STRING, _STRING_BODY,
                            _RAW_STRING_BODY, _BLOCK_COMMENT_EDGE, _SCRIPT_WARNED, _SCRIPT_WARNED_LOCK,
                            _block_comment_end, _gradle_code, _applies_plugin_build, _read_script_head,
                            _script_applies_plugin_build, _OUTPUT_DIR_NAMES, _is_resources_dir, _java_sources_only)
from .detection import (_COMPOSER_READ_LIMIT, _composer_autoloads,  # noqa: F401  (re-exported: moved to detection)
                        _SOLUTION_READ_LIMIT, _SLN_CSPROJ, _SLNX_CSPROJ, _SLN_VCXPROJ, _SLNX_VCXPROJ, _root_files,
                        _names_csproj, _names_vcxproj, _solution_names, _csharp_markers, _build_file_below,
                        _csharp_project_below, _swift_package_below, _XCODE_DIRECTORY_SUFFIXES, _XCODE_SWIFT_LEVELS,
                        _source_file_within, _cpp_source_within, _swift_file_within, _swift_markers, _CPP_SOURCE_LEVELS,
                        _cpp_build_file, _cpp_markers, _cpp_strong_build_markers, _cpp_swift_manifest,
                        _cpp_strong_markers, _cpp_generic_markers, _cpp_build_file_below, _root_holds, _kotlin_markers,
                        DETECTION_ORDER, detect_language)
# Loading detected_languages enters detect_language's step 4 (detection._DEFAULT_LANGUAGE); utils re-exports it
from .detected_languages import DetectedLanguages, detect_languages  # noqa: F401


_CASE_INSENSITIVE: Dict[str, bool] = {}


def _is_case_insensitive(directory: Path) -> bool:
    """Whether the file system holding the directory is case-insensitive (the default on macOS and Windows)."""
    key = str(directory)
    if key not in _CASE_INSENSITIVE:
        swapped = Path(key.swapcase())
        result = False
        if key.swapcase() != key and path_exists(swapped):
            try:
                result = same_file(directory, swapped)  # N-84: never True for two files with no identity
            except OSError:
                result = False
        _CASE_INSENSITIVE[key] = result
    return _CASE_INSENSITIVE[key]


def _canonical_case(path: Path, root: Path) -> Path:
    """On a case-insensitive file system, replace existing path components with their actual spelling on disk (case
    and Unicode normalization form); components that do not exist are kept as is. A component is replaced only when
    name_key finds a single candidate and it really is the same file on disk."""
    parts = path.relative_to(root).parts
    current = root
    for i, part in enumerate(parts):
        try:
            entries = os.listdir(current)
        except OSError:
            return current.joinpath(*parts[i:])
        if part in entries:
            current = current / part
            continue
        key = name_key(part)
        matches = [e for e in entries if name_key(e) == key]
        if len(matches) != 1 or not _same_file(current / part, current / matches[0]):
            return current.joinpath(*parts[i:])
        current = current / matches[0]
    return current


def _same_file(a: Path, b: Path) -> bool:
    try:
        return same_file(a, b)
    except (OSError, ValueError):
        return False


def _unresolvable(path, error: BaseException) -> PathOutsideProject:
    """Path resolution failed (a symlink loop, no permission, etc.): the message contains only the path the caller gave and the reason, not absolute paths from the resolution"""
    if isinstance(error, RuntimeError) or getattr(error, "errno", None) == errno.ELOOP:
        reason = "symlink loop"
    else:
        reason = error_reason(error)
    return PathOutsideProject(f"path cannot be resolved: {path} ({reason})")


# The reason the refusal of a path adds when the name itself is a symbolic link whose target lies outside the project
# (N-99, the designer's answer of 2026-12-21, section 4: the finding names the link and the reason, never the target)
LINK_OUTSIDE_REASON = " (a symbolic link whose target lies outside the project)"


def _link_out(root: Path, candidate: Path) -> str:
    """LINK_OUTSIDE_REASON for a path the caller refused as outside whose last component stands in a directory of the
    project (project_place.named_place): then the name itself is a link that leads out, the only way such a path can
    lie outside; "" otherwise (a directory link on the way, or a path whose own text leaves the project, keeps main's
    sentence alone)"""
    try:
        standing = named_place(candidate)
        return LINK_OUTSIDE_REASON if contains(str(root), str(standing.parent)).inside else ""
    except (OSError, ValueError, RuntimeError):
        return ""


def resolve_in_project(project_path: Union[str, Path], path: Union[str, Path, None]) -> Path:
    """Resolve path to an absolute path inside the project directory (resolving symlinks); raise PathOutsideProject when it lies outside the project directory.

    Relative paths are relative to the project root; absolute paths must fall inside the project root. On a
    case-insensitive file system, existing components are replaced with their actual case on disk, so that
    SRC/Views/x.py and src/views/x.py give the same result.
    When resolution itself fails (a symlink loop, no permission, etc.), PathOutsideProject is raised as well, with a
    message containing only path and the reason.
    """
    if path is None or not str(path).strip():
        raise PathOutsideProject("path is empty")
    try:
        root = Path(project_path).resolve()
        candidate = Path(path)
        if not candidate.is_absolute():
            candidate = root / candidate
        resolved = candidate.resolve()
    except (RuntimeError, OSError) as e:
        # Symlink loop (resolve raises RuntimeError on Python 3.10–3.12), no permission, etc.: treat as a path error
        raise _unresolvable(path, e) from None
    try:
        os.stat(resolved)
    except OSError as e:
        # From Python 3.13 on, a non-strict resolve no longer raises on a loop and returns the path as is: treat it as unresolvable too (nonexistent paths are returned as usual)
        if e.errno == errno.ELOOP:
            raise _unresolvable(path, e) from None
    except ValueError:
        pass
    try:  # the one judgement of inside the project (project_place, K2): by text, else by identity
        judged = contains(str(root), str(resolved))
    except (OSError, ValueError):
        judged = None
    if judged is None or not judged.inside:
        # the reason the judgement gives (NO_IDENTITY: the text alone decided) is named after main's sentence (the
        # designer's condition on question 12 (a) of 2026-12-20: the refusal is not a silence)
        why = f"; {judged.reason}" if judged is not None and judged.reason else ""
        raise PathOutsideProject(f"path is outside the project directory: {path}{_link_out(root, candidate)}{why}") \
            from None
    resolved = root / judged.rel if judged.rel != "." else root  # in the project's own spelling
    if _is_case_insensitive(root):
        resolved = _canonical_case(resolved, root)
    return resolved


def link_name_in_project(project_path: Union[str, Path], path: Union[str, Path, None]) -> str:
    """The project-relative POSIX name of path as written: the directories on its way resolved as to_project_relpath
    resolves them (links followed, actual case), the last component itself not followed, so a symbolic link stands
    under its own name in the directory it lies in (project_place.named_place). A path whose last component is no
    link names what to_project_relpath names. Raises PathOutsideProject for a directory outside the project"""
    if path is None or not str(path).strip():
        raise PathOutsideProject("path is empty")
    try:
        root = Path(project_path).resolve()
        candidate = Path(path) if Path(path).is_absolute() else root / path
        place = named_place(candidate)
    except (RuntimeError, OSError, ValueError) as e:
        raise _unresolvable(path, e) from None
    if place == candidate.resolve():  # no link at the last component: the place it reaches is its name
        return to_project_relpath(root, path)
    try:
        directory = to_project_relpath(root, place.parent)
    except PathOutsideProject:
        raise PathOutsideProject(f"path is outside the project directory: {path}") from None
    return candidate.name if directory == "." else f"{directory}/{candidate.name}"


# The errors of a name the file system refuses for the name alone, whatever is on disk (AZL-34): a component or the
# whole path longer than the file system takes (on macOS a component over 255 characters or a path over 1024 bytes, on
# Linux a component over 255 bytes or a path over 4096 bytes); the file system itself decides, asked by os.lstat
REFUSED_NAME_ERRNOS = frozenset({errno.ENAMETOOLONG})


def refused_name(root: Union[str, Path], path: str) -> Optional[OSError]:
    """The OSError the file system of root gives when it refuses the name path gives, relative to root, for the name
    itself (REFUSED_NAME_ERRNOS), else None. It is asked by os.lstat of the whole path and of each component as a name
    in root, an existing directory, since a lookup stops at the first component that does not exist before it judges a
    later one; a name it takes, existing or not, is None, and so is a value os.lstat cannot take at all (a NUL character:
    the resolution's to answer)"""
    names = [part for part in path.split("/") if part not in ("", ".", "..")]
    for candidate in [os.path.join(root, path)] + [os.path.join(root, name) for name in dict.fromkeys(names)]:
        try:
            os.lstat(candidate)
        except OSError as error:
            if error.errno in REFUSED_NAME_ERRNOS:
                return error
        except (ValueError, TypeError):
            return None
    return None


class MissingPath(ValueError):
    """A path argument that names nothing in the project (the designer's round, reworks RS3 and RS11): the MCP tools answer it as
    an argument error, Headrace.dependency_diagram raises it; its text is: path does not exist in the project: <path>"""


def existing_project_relpath(project_path: Union[str, Path], path: Union[str, Path, None]) -> str:
    """to_project_relpath of path; raises MissingPath when it names nothing in the project"""
    relpath = to_project_relpath(project_path, path)
    if not path_exists(Path(project_path) / relpath):
        raise MissingPath(f"path does not exist in the project: {relpath}")
    return relpath


class UncoveredPath(ValueError):
    """A path argument that exists in the project but that the scan does not cover: a file of a type no language reads,
    or a file or a directory with no scanned file under it (follow-up ruling S4); its text is: path is not covered by
    the scan: <path>, and relpath is the path"""

    def __init__(self, relpath: str):
        super().__init__(f"path is not covered by the scan: {relpath}")
        self.relpath = relpath


def covered_project_relpath(project_path: Union[str, Path], path: Union[str, Path, None], scanned: Iterable[str]) -> str:
    """existing_project_relpath of path, "." or a path that is one of the scanned files (project-relative paths) or
    has one under it; raises UncoveredPath for any other existing path (follow-up ruling S4)"""
    relpath = existing_project_relpath(project_path, path)
    if relpath == ".":
        return relpath
    scanned = scanned if isinstance(scanned, (set, frozenset)) else set(scanned)
    prefix = relpath + "/"
    if relpath not in scanned and not any(name.startswith(prefix) for name in scanned):
        raise UncoveredPath(relpath)
    return relpath


def to_project_relpath(project_path: Union[str, Path], path: Union[str, Path, None]) -> str:
    """The canonical form of a path inside the project: relative to the project root, POSIX separators, actual case. Raise PathOutsideProject when it lies outside the project directory."""
    try:
        root = Path(project_path).resolve()
    except (RuntimeError, OSError) as e:
        raise _unresolvable(path, e) from None
    return resolve_in_project(root, path).relative_to(root).as_posix()


# Python 3.10 has no C stack protection while building the syntax tree: something like a chain of about
# 150,000 additions in a single statement makes the interpreter exit with a segfault (from 3.11 on it raises
# RecursionError instead). On 3.10 parsing is handed to a long-lived large-stack thread and the source
# size is limited, so a guarded caller or a single file in the project cannot crash the whole process this way. The
# stack only reserves virtual memory and actually occupies just the pages in use; the global threading.stack_size is
# changed only once, when this thread is created.
# This does not guard against the pathological costs of the CPython parser itself (extremely long dotted import
# names, a huge number of replacement fields in a single f-string before 3.12): those are handled by parse_isolation
# (parse_python_ast calls parse_isolation.guard before parsing, which pre-screens according to the level of the option
# HEADRACE_PARSE_ISOLATION, or first trial-parses in a resource-limited subprocess; the off level gives no protection);
# see "Known limitations" in docs/GUIDE.md.
_NEEDS_BIG_STACK = sys.version_info < (3, 11)
_PARSE_STACK_SIZE = 256 * 1024 * 1024
SAFE_PARSE_MAX_CHARS = 4 * 1024 * 1024
# When the parse thread cannot be created (address space or process count limited, etc.), source up to this length is parsed directly in the current thread (the default stack suffices)
DIRECT_PARSE_MAX_CHARS = 64 * 1024
_PARSE_WORKER_LOCK = threading.Lock()
# While waiting for a parse result, check this often whether the parse thread is still alive
_PARSE_POLL_SECONDS = 1.0
# Opening text of the messages of the MemoryErrors that parse_python_ast raises itself (size limit, parse thread).
# checkers/base.py gives a separate suggestion for each opening, and both sides share these constants: change the
# wording here only, so the classification never silently falls back to "out of memory" because of a mismatch
SOURCE_TOO_LARGE_PREFIX = "source exceeds"
NO_PARSE_THREAD_PREFIX = "cannot create the parse thread"
PARSE_THREAD_DIED_PREFIX = "the parse thread exited unexpectedly"


class _ParseChannel(NamedTuple):
    """One set for the long-lived parse thread: the request queue, the thread itself, and the event set when the
    thread exits. The three are always replaced together and read together, so a caller never gets a mismatched
    combination such as "old queue + new thread" (a request put into a queue with no consumer while the liveness check
    looks at a different thread)"""
    requests: Any
    worker: threading.Thread
    exited: threading.Event


_parse_state: Optional[_ParseChannel] = None
_in_parse_thread = threading.local()


class ParserFaults:
    """Around a call of ast.parse on a text of the project: a SystemError out of the parser is a SyntaxError. The parser
    of Python 3.11 refuses a statement in a field of an f-string over several lines (a field that holds "import os" on
    a line of its own) as every other version does, but fails while it words the refusal and raises SystemError
    ("Negative size passed to PyUnicode_New") in place of the SyntaxError. The text is what cannot be read, so its
    reader gets the error it expects of such a text. Only the call itself stands inside; every other error passes"""

    def __enter__(self) -> None:
        return None

    def __exit__(self, kind, error, trace) -> None:
        if kind is not None and issubclass(kind, SystemError):
            raise SyntaxError(f"invalid syntax (the parser of Python {sys.version_info[0]}.{sys.version_info[1]} failed "
                              f"while it worded this error: {error})") from error


def _serve_parse_request(request) -> None:
    """Handle one request; local variables are released when the function returns, so the parse thread does not hold on to the previous source and syntax tree between requests"""
    import ast
    source, filename, outcome, done = request
    try:
        try:
            with ParserFaults():
                outcome["tree"] = ast.parse(source, filename=filename)
        except BaseException as e:  # re-raised as is in the caller's thread
            outcome["error"] = e
    finally:
        del request, outcome         # the error's traceback holds this frame: no cycle back to the error through it
        done.set()


def _parse_loop(requests, exited) -> None:
    try:
        _in_parse_thread.active = True
        while True:
            request = requests.get()
            if request is None:          # the agreed exit signal (used only by tests to simulate thread death)
                return
            try:
                _serve_parse_request(request)
            except BaseException:        # failure to write the result, etc.: the parse thread must not exit, or every later parse would wait for a result forever
                pass
            request = None
    finally:
        exited.set()


def _thread_alive(worker) -> bool:
    """worker.is_alive(). On 3.10, several threads calling is_alive() at once on a thread that has just ended
    may raise AssertionError or RuntimeError (a race inside threading itself, occurring only after the thread has
    ended): both are treated as the thread being dead"""
    try:
        return worker.is_alive()
    except (AssertionError, RuntimeError):
        return False


def _channel_dead(channel: _ParseChannel) -> bool:
    """The thread has exited: the event alone is not enough (it is never set when the thread dies before entering its loop), so the thread itself is checked too"""
    return channel.exited.is_set() or not _thread_alive(channel.worker)


def _parse_channel() -> Optional[_ParseChannel]:
    """The channel to the long-lived large-stack parse thread; the thread is created on first use (or after it exits
    unexpectedly), and None is returned if creation fails.
    The global variable is read only once, so the caller always gets a consistent set. No lock is taken when a usable
    thread already exists: if another thread holds the lock at fork time, the child process does not hang here."""
    global _parse_state
    channel = _parse_state
    if channel is not None and not _channel_dead(channel):
        return channel
    with _PARSE_WORKER_LOCK:
        channel = _parse_state
        if channel is None or _channel_dead(channel):
            import queue
            requests, exited = queue.Queue(), threading.Event()
            previous = threading.stack_size()
            try:
                threading.stack_size(_PARSE_STACK_SIZE)
                worker = threading.Thread(target=_parse_loop, args=(requests, exited), name="headrace-parse",
                                          daemon=True)
                start_with_sigint_blocked(worker)
            except (ValueError, RuntimeError):
                return None
            finally:
                threading.stack_size(previous)
            channel = _ParseChannel(requests, worker, exited)
            _parse_state = channel
        return channel


def _forget_parse_thread() -> None:
    """A forked child process has no copy of the parent's parse thread, and the lock may be stuck in the held state: recreate both"""
    global _parse_state, _PARSE_WORKER_LOCK
    _parse_state = None
    _PARSE_WORKER_LOCK = threading.Lock()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_forget_parse_thread)


def parse_python_ast(source: str, filename: str = "<unknown>"):
    """ast.parse(source, filename); all Python parsing goes through here. A text the parser cannot read is a SyntaxError,
    also where the parser itself fails while it says so (ParserFaults).

    On Python 3.10, parsing is handed to the long-lived large-stack thread; source longer than
    SAFE_PARSE_MAX_CHARS characters raises MemoryError (the caller records it as parse_error). When the parse thread
    cannot be created, source up to DIRECT_PARSE_MAX_CHARS is parsed in the current thread and longer source raises
    MemoryError. A nested call from within the parse thread (e.g. a warnings hook triggered during parsing) parses
    directly."""
    import ast
    from . import parse_isolation
    version = f"Python {sys.version_info[0]}.{sys.version_info[1]}"
    # Check the size limit before the trial parse: source that will be rejected anyway need not be fully parsed in a subprocess first, and the error is the same as without isolation
    if _NEEDS_BIG_STACK and len(source) > SAFE_PARSE_MAX_CHARS:
        raise MemoryError(f"{SOURCE_TOO_LARGE_PREFIX} {SAFE_PARSE_MAX_CHARS // (1024 * 1024)} MB, {version} cannot safely parse it")
    parse_isolation.guard(source)
    if not _NEEDS_BIG_STACK or getattr(_in_parse_thread, "active", False):
        with ParserFaults():
            return ast.parse(source, filename=filename)
    channel = _parse_channel()
    if channel is None:
        if len(source) <= DIRECT_PARSE_MAX_CHARS:
            with ParserFaults():
                return ast.parse(source, filename=filename)
        error = MemoryError(f"{NO_PARSE_THREAD_PREFIX}, {version} cannot safely parse source larger than {DIRECT_PARSE_MAX_CHARS // 1024} KB")
        error.transient = True           # depends on machine state (address space, thread count limits), not on the file itself
        try:
            raise error
        finally:
            del error                    # no cycle error -> traceback -> this frame -> error
    outcome: Dict[str, Any] = {}
    done = threading.Event()
    channel.requests.put((source, filename, outcome, done))
    while not done.wait(_PARSE_POLL_SECONDS):
        # Check using the same set the request was put into: if the parse thread exits unexpectedly we must not wait forever; the next call recreates it
        if _channel_dead(channel) and not done.is_set():
            error = MemoryError(f"{PARSE_THREAD_DIED_PREFIX}, {version} did not finish parsing")
            error.transient = True       # a non-definitive result tied to machine state: the scan path does not write it to the persistent cache
            try:
                raise error
            finally:
                del error                # no cycle error -> traceback -> this frame -> error
    if "error" in outcome:
        try:
            raise outcome["error"]
        finally:
            del outcome              # no cycle exception -> traceback -> this frame -> outcome -> exception
    return outcome["tree"]


def json_output(data: Any) -> str:
    """The text of every --format json output of the command line: indented by 2 and ASCII only (a character outside
    ASCII is written as a \\u escape), so the bytes are the same on every stream encoding"""
    return json.dumps(data, indent=2, ensure_ascii=True)




def to_dict(obj: Any) -> Dict:
    """Convert an object to a dict
    
    Args:
        obj: the object to convert
        
    Returns:
        Dict representation
    """
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    elif hasattr(obj, "__dict__"):
        return {k: v for k, v in obj.__dict__.items() if not k.startswith("_")}
    elif isinstance(obj, dict):
        return obj
    else:
        return {"value": obj}


def safe_get(data: Dict, *keys: str, default: Any = None) -> Any:
    """Safely get a value from nested dicts
    
    Args:
        data: the dict
        *keys: key path
        default: default value
        
    Returns:
        The value, or the default
    """
    current = data
    for key in keys:
        if isinstance(current, dict):
            current = current.get(key, default)
        else:
            return default
    return current
