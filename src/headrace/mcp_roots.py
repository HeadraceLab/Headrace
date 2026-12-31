"""The project root of the MCP server (design A8 of 2026-11-13, option B). The root never comes from a tool argument or
from anything else the model controls: it is HEADRACE_PROJECT when set; otherwise, when the client declares the roots
capability, the client's workspace root chosen from its answer to roots/list; otherwise the directory the server was
started in. A target inside a nested Git checkout below that root (a linked worktree, a submodule, a nested repository)
is checked against that checkout as its root, with its rules, as the command line does (ruling W30 of 2026-11-15,
nested_call): only a directory inside the root can answer a call."""
import itertools
import os
from collections import OrderedDict
from pathlib import Path
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple
from urllib.parse import urlsplit

from .visible import count_noun
from .config_enforcement import first_read, reread_note
from .log import write_log
from .mcp_answer import PROJECT_PATH, RULES_NOTE
from .project_place import contains, within_text
from .project_roots import BY_CLIENT, BY_ENV, BY_MARKER, BY_START, nested_checkout
from .tools.argument_kinds import PROJECT_DIRECTORY
from .tools.argument_rows import ROWS as ARGUMENT_ROWS
from .unsearchable import missing_words

# How long a tool call waits for the answer to an outstanding roots/list request before it runs on the start directory
ROOTS_WAIT_SECONDS = 5
# W30 follow-up (b): how many guards of nested Git checkouts a session keeps (agents make and leave many worktrees)
NESTED_GUARDS_KEPT = 8
REQUEST_ID_PREFIX = "headrace-roots-"  # The ids of the server's roots/list requests start with this
ROOTS_INITIALIZED = "notifications/initialized"
ROOTS_LIST_CHANGED = "notifications/roots/list_changed"
# Follow-up tail T8: the fixed id of the one roots/list sent again at notifications/initialized (none of the numbered
# ids above), and the answer to every tool call while the client reports no open workspace root
AGAIN_REQUEST_ID = REQUEST_ID_PREFIX + "again"
NO_OPEN_ROOT = "the client reports no open workspace root: open a folder, or set HEADRACE_PROJECT"


class ProjectPathError(ValueError):
    """HEADRACE_PROJECT does not point to an existing directory"""


def _checked_project_path(value: str) -> str:
    """The project root must be an existing directory; otherwise raise ProjectPathError rather than carry on answering as if the project were empty."""
    reason = missing_words(value)  # one answer of presence for the path, worded (invariant 45)
    if reason is None and os.path.isdir(value):
        return value
    message = f"HEADRACE_PROJECT points to a path that {reason or 'is not a directory'}: {value}"
    if "$" in value or "%" in value:
        message += " (this looks like an unexpanded environment variable; if the MCP client leaves variables unexpanded, write the project's absolute path in the configuration)"
    raise ProjectPathError(message)


def _named_path(uri: Any) -> Optional[str]:
    """The absolute local path a root's uri names, read from its text alone (nothing on disk is looked at), or None:
    a file:// URI (the only kind the MCP specification allows) with no host other than localhost, no query and no
    fragment, percent-decoded"""
    if not isinstance(uri, str):
        return None
    try:
        parts = urlsplit(uri)
        if (parts.scheme.lower() != "file" or parts.netloc.lower() not in ("", "localhost") or parts.query
                or parts.fragment):
            return None
        # Imported here, not with the module: urllib.request loads some 40 modules (http, email, ssl) that a server
        # with HEADRACE_PROJECT set never needs, and they would delay its answer to initialize (ruling R8-6)
        from urllib.request import url2pathname
        path = url2pathname(parts.path)
    except ValueError:
        return None
    return os.path.normpath(path) if path and os.path.isabs(path) and "\0" not in path else None


def root_path(uri: Any) -> Optional[str]:
    """The local directory of a root's uri, or None when it is not usable: the path _named_path reads, naming an
    existing directory"""
    path = _named_path(uri)
    return path if path is not None and _is_directory(path) else None


def _is_directory(path: str) -> bool:
    try:
        return os.path.isdir(path)
    except (ValueError, OSError):
        return False


def _contains(root: str, path: str) -> bool:
    """Whether the real path path lies in the directory whose real path is root (project_place.contains, K2)"""
    try:
        return contains(root, path).inside
    except (OSError, ValueError):  # root cannot be examined: nothing lies in it
        return False


def _too_wide(path: str, on_disk: bool = True) -> Optional[str]:
    """Why a root is too wide to be the project a client names (ruling R8-3): the root of the file system or the
    user's home directory, which only HEADRACE_PROJECT names on purpose; None for any other directory. A directory
    that holds the home directory is as wide as home (C01-6, the lead's ruling of 2026-12-19; a stated limitation, the
    designer's answers of 2026-12-20). on_disk False: judged on the text of the path alone, so such a root is refused
    before anything looks at it; True: by real path (a link to either is refused too), as project_place judges a place
    (another letter case of home is home where the file system gives an identity)"""
    home = os.path.expanduser("~")
    if on_disk:
        real = os.path.realpath(path)
        home = os.path.realpath(home) if home != "~" else home
    else:
        real = os.path.normcase(os.path.normpath(path))
        home = os.path.normcase(os.path.normpath(home)) if home != "~" else home
    holds = _holds_home(real, home, on_disk)
    if os.path.dirname(real) == real:
        what = "the root of the file system"
    elif holds == ".":
        what = "the home directory"
    elif holds is not None:
        what = "a directory that holds the home directory"
    else:
        return None
    return f"{path} is {what}; HEADRACE_PROJECT can name such a directory on purpose"


def choose_root(result: Any, start: str) -> Tuple[Optional[str], Optional[str]]:
    """(the root, None) chosen from a roots/list result: among the usable roots the deepest that contains the start
    directory, else the first; (None, the reason) when the result has no roots list or none of its roots is usable.
    A root of the file system or the home directory is not usable (R8-3): when another root is chosen, the reason it
    was skipped comes second"""
    roots = result.get("roots") if isinstance(result, dict) else None
    if not isinstance(roots, list):
        return None, "the answer to roots/list has no roots list"
    named = [path for path in (_named_path(root.get("uri")) for root in roots if isinstance(root, dict)) if path]
    wide = [reason for reason in (_too_wide(path, on_disk=False) for path in named) if reason]
    found = [path for path in named if not _too_wide(path, on_disk=False) and _is_directory(path)]
    wide += [reason for reason in map(_too_wide, found) if reason]
    paths = [path for path in found if not _too_wide(path)]
    if not paths:
        if wide:
            return None, "; ".join(wide)
        return None, f"none of its {count_noun(len(roots), 'root')} is an existing local directory given as a file:// URI"
    if wide:
        return _deepest(paths, start), "; ".join(wide)
    return _deepest(paths, start), None


def _holds_home(real: str, home: str, on_disk: bool) -> Optional[str]:
    """home's path relative to real ("." for home itself) when real holds it; None otherwise or with no home"""
    if home == "~":  # no home directory to hold
        return None
    if not on_disk:
        return os.path.relpath(home, real) if within_text(real, home) else None
    try:
        judged = contains(real, home)
    except (OSError, ValueError):  # the root cannot be examined: by its text alone
        return "." if real == home else None
    return judged.rel if judged.inside else None


def _deepest(paths: List[str], start: str) -> str:
    here = os.path.realpath(start)
    containing = [path for path in paths if _contains(os.path.realpath(path), here)]
    if containing:
        return max(containing, key=lambda path: len(os.path.realpath(path)))
    return paths[0]


def same_directory(a: Any, b: Any) -> bool:
    return os.path.realpath(str(a)) == os.path.realpath(str(b))


def _answered(response: Dict, start: str) -> Tuple[Optional[str], Optional[str]]:
    """(the root, the reason) of an answer to the roots/list sent again, read as consume reads the answer to the
    pending request: an error answer brings no root, any other answer what choose_root chooses"""
    error = response.get("error")
    if error is not None:
        message = error.get("message") if isinstance(error, dict) else None
        return None, f"the client answered roots/list with an error: {message or error}"
    return choose_root(response.get("result"), start)


def _no_folder_open(response: Dict) -> bool:
    """An answered empty roots list ({"roots": []}): the client says that no folder is open"""
    result = response.get("result") if response.get("error") is None else None
    return isinstance(result, dict) and isinstance(result.get("roots"), list) and not result["roots"]


class ClientRoots:
    """The client's workspace roots as the server learns them: whether to ask (allowed: HEADRACE_PROJECT is unset, and
    the client declared the capability at initialize), the outstanding roots/list request, and the root chosen"""

    def __init__(self, start: str, allowed: bool):
        self.start = start
        self.allowed = allowed
        self.declared = False
        self.initialized = False
        # A roots/list request was sent (after notifications/initialized, or before it for a tool call, R8-10)
        self.asked = False
        self.pending: Optional[str] = None
        # Every request id sent: an answer to an older one is consumed and not used
        self._sent: set = set()
        # The chosen root; None: the start directory
        self.root: Optional[str] = None
        # The wait for the outstanding request is over (ROOTS_WAIT_SECONDS passed): calls no longer wait for it
        self._gave_up = False
        self._ids = itertools.count(1)
        # Follow-up tail T8 (the ruling of 2026-11-14, round four, with its Amendment B): three fields laid over the
        # ones above, which only their own statements read and write as before; no tool call waits for anything
        # they hold. again: the roots/list sent once more at notifications/initialized is outstanding: "live" (its
        # answer is used), or "stale" once a newer request was sent (its answer is consumed and dropped, as that of
        # any older request); None otherwise
        self.again: Optional[str] = None
        # The root the request sent again brought while root was None: tool calls are answered from it where the
        # start directory would answer, until the pending request brings a root or the calls are refused
        self.extra: Optional[str] = None
        # The client answered an empty roots list while a root was bound: every tool call is answered NO_OPEN_ROOT
        # until the pending request brings a usable root
        self.closed = False

    @property
    def enabled(self) -> bool:
        return self.allowed and self.declared

    @property
    def waiting(self) -> bool:
        """A roots/list request is outstanding and tool calls wait for its answer"""
        return self.pending is not None and not self._gave_up

    def _checked_instead(self, until: str = "") -> Optional[str]:
        """T8: what the log says is checked while the calls are refused or the extra root answers them; None when
        the sentences below hold"""
        if self.closed:
            return "tool calls are refused until an answer brings a usable root"
        if self.root is None and self.extra is not None:
            return f"Headrace keeps checking the root bound before{until}: {self.extra}"
        return None

    def _still_checking(self) -> str:
        """What the log says is checked when an answer brings no usable root: the root bound before stays (ruling
        R8-2); before any, the start directory"""
        instead = self._checked_instead()
        if instead is not None:
            return instead
        if self.root is None:
            return f"Headrace checks the directory the server was started in: {self.start}"
        return f"Headrace keeps checking the root bound before: {self.root}"

    def give_up(self) -> None:
        """No answer within ROOTS_WAIT_SECONDS: the binding stays as it is (the start directory before any root was
        bound) until the answer comes (a late answer still applies from the next tool call)"""
        if self.waiting:
            self._gave_up = True
            checked = (f"Headrace checks the directory the server was started in until the answer comes: {self.start}"
                       if self.root is None else
                       f"Headrace keeps checking the root bound before until the answer comes: {self.root}")
            checked = self._checked_instead(" until the answer comes") or checked
            write_log(f"no answer to roots/list within {ROOTS_WAIT_SECONDS:g} s; {checked}", "warning")

    def on_initialize(self, params: Dict) -> None:
        capabilities = params.get("capabilities")
        self.declared = isinstance(capabilities, dict) and isinstance(capabilities.get("roots"), dict)

    def on_notification(self, method: Any) -> Optional[Dict]:
        """The roots/list request to send for a notification of the client, or None: one after the first
        notifications/initialized (never before it), a new one for each notifications/roots/list_changed"""
        if not self.enabled:
            return None
        if method == ROOTS_INITIALIZED and not self.initialized:
            self.initialized = True
            return self._request_again() if self.asked else self._request()
        if method == ROOTS_LIST_CHANGED and self.initialized:
            return self._request()
        return None

    def ask_before_call(self) -> Optional[Dict]:
        """The roots/list request to send before a tool call when none was sent yet (a call that came before
        notifications/initialized waits for the roots like any other call of a roots session, ruling R8-10), or None"""
        return self._request() if self.enabled and not self.asked else None

    def _request(self) -> Dict:
        self.asked = True
        self.pending = f"{REQUEST_ID_PREFIX}{next(self._ids)}"
        self._sent.add(self.pending)
        self._gave_up = False
        if self.again is not None:
            self.again = "stale"
        return {"jsonrpc": "2.0", "id": self.pending, "method": "roots/list"}

    def _request_again(self) -> Optional[Dict]:
        """T8 (a): at the first notifications/initialized of a session whose request was sent early (for a tool
        call that came before the notification) and has brought no root, one more roots/list, with the fixed id.
        It is not the pending request: the early one stays live, and its late answer binds as before. No tool call
        waits for it: its root is used from the first call after its answer"""
        if self.root is not None:
            return None
        self.again = "live"
        return {"jsonrpc": "2.0", "id": AGAIN_REQUEST_ID, "method": "roots/list"}

    def _consume_again(self, response: Dict) -> bool:
        """T8: the answer to the request sent again. A stale one is dropped. A live one has two effects only, both
        decided now: a usable root while root is None becomes the extra root; an empty list while a root is bound
        refuses the tool calls. Anything else, and a usable root while a root is bound, is logged and not used"""
        live, self.again = self.again == "live", None
        if not live:
            return True
        root, reason = _answered(response, self.start)
        if root is not None and self.root is not None:
            write_log(f"the answer to the roots/list sent again is not used (a root of the client is bound already); "
                      f"Headrace keeps checking {self.root}")
        elif root is not None:
            if reason:
                write_log(f"a workspace root of the client is not used ({reason})", "warning")
            self.extra = root
            write_log(f"Project: {root} (the client's workspace root, from the roots/list sent again)")
        else:
            if self.root is not None and _no_folder_open(response):
                self.closed = True
            write_log(f"the client's workspace roots are not used ({reason}); {self._still_checking()}", "warning")
        return True

    def _pending_answered(self, response: Dict, root: Optional[str]) -> None:
        """T8, for the answer to the pending request, before it is applied: a usable root drops the extra root and
        ends the refusal (from then on the session is the bookkeeping's own); an empty list while a root is bound
        (root, or the extra root) refuses the tool calls and drops the extra root"""
        if root is not None:
            self.extra, self.closed = None, False
        elif _no_folder_open(response) and (self.root is not None or self.extra is not None):
            self.extra, self.closed = None, True

    def consume(self, response: Dict) -> bool:
        """Whether response answers a roots/list request of this server (then it is used up: the root is chosen from
        the answer to the latest request); any other response object is not this server's"""
        answered = response.get("id")
        if answered == AGAIN_REQUEST_ID and self.again is not None:
            return self._consume_again(response)
        if not isinstance(answered, str) or answered not in self._sent:
            return False
        self._sent.discard(answered)
        if answered != self.pending:
            return True
        self.pending = None
        error = response.get("error")
        if error is not None:
            message = error.get("message") if isinstance(error, dict) else None
            root, reason = None, f"the client answered roots/list with an error: {message or error}"
        else:
            root, reason = choose_root(response.get("result"), self.start)
        self._pending_answered(response, root)
        if root is None:
            write_log(f"the client's workspace roots are not used ({reason}); {self._still_checking()}", "warning")
        else:
            if reason:
                write_log(f"a workspace root of the client is not used ({reason})", "warning")
            self.root = root
            write_log(f"Project: {root} (the client's workspace root)")
        return True

    def keep(self, path: Any) -> None:
        """The chosen root cannot be used (its guard cannot be built): the binding stays at path, the directory of the
        guard in use (ruling R8-2)"""
        self.root = None if same_directory(path, self.start) else str(path)


class McpSession:
    """The state of one MCP connection: the guard in use, the client's roots, the negotiated protocol version.
    build makes the guard of another root (the same HEADRACE_CONFIG and HEADRACE_LANGUAGE as the first)."""

    def __init__(self, guard: Any, build: Callable[[str], Any], allow_roots: bool):
        self.guard = guard
        self.build = build
        self.roots = ClientRoots(str(guard.project_path), allow_roots)
        self.version: Optional[str] = None
        # T8: the guard of roots.extra, built at its first use and kept while that root is
        self.extra_guard: Any = None
        # W30: the guards of the nested Git checkouts the tool calls reached, by real path, each built at its first use;
        # the NESTED_GUARDS_KEPT most recently used, oldest first
        self.nested_guards: "OrderedDict[str, Any]" = OrderedDict()
        # What each worktree's first guard read (config_enforcement.first_read, small), and for a guard built again
        # the note that its files changed since (None: unchanged), by real path
        self.first_reads: Dict[str, Any] = {}
        self.reread: Dict[str, Optional[str]] = {}

    def on_initialize(self, params: Dict, version: str) -> None:
        self.version = version
        self.roots.on_initialize(params)

    def guard_for_call(self) -> Any:
        """The guard of the root in use, built anew when the chosen root differs from the guard's (the rules under
        that root apply from this call); when it cannot be built, the guard in use stays, the log says why once, and
        the binding stays with it"""
        wanted = self.roots.root or self.roots.start
        if not same_directory(wanted, self.guard.project_path):
            try:
                self.guard = self.build(wanted)
            except Exception as e:
                write_log(f"cannot check {wanted}: {type(e).__name__}: {e}; still checking {self.guard.project_path}",
                          "error")
                self.roots.keep(self.guard.project_path)
        if self.roots.extra is None:
            self.extra_guard = None
        elif self.roots.root is None:
            return self._guard_of_extra()
        return self.guard

    def taken_from(self, guard: Any) -> str:
        """What chose the root of guard, one of this session's guards (project_roots: BY_CLIENT, BY_ENV, BY_START): the
        client's workspace root (the root chosen, or the extra root that answers for it), else HEADRACE_PROJECT where
        it binds the server (no roots are asked then), else the directory the server was started in"""
        path = guard.project_path
        if any(chosen is not None and same_directory(chosen, path) for chosen in (self.roots.root, self.roots.extra)):
            return BY_CLIENT
        return BY_START if self.roots.allowed else BY_ENV

    def tell(self, guard: Any, nested: bool = False) -> None:
        """Tell guard, the guard of this call, what chose its root (guard.Headrace.root_taken_from): a nested
        checkout's .git (BY_MARKER), else taken_from; its results then name the root where it lies below a rules file
        it does not read (the designer's letter 10 (a), row N-223)"""
        if hasattr(guard, "root_taken_from"):
            guard.root_taken_from = BY_MARKER if nested else self.taken_from(guard)

    def guard_of_nested(self, root: str) -> Any:
        """W30: the guard of a nested Git checkout (root: its real path), built at its first use and kept while it is
        among the NESTED_GUARDS_KEPT most recently used (a dropped one is built again at its next use); raises what
        build raises"""
        guard = self.nested_guards.pop(root, None)
        if guard is None:
            guard = self.build(root)
            first = self.first_reads.get(root)
            if root not in self.first_reads:
                self.first_reads[root] = first_read(getattr(guard, "_config_manager", None))
            self.reread[root] = reread_note(first)
        self.nested_guards[root] = guard
        while len(self.nested_guards) > NESTED_GUARDS_KEPT:
            self.nested_guards.popitem(last=False)
        return guard

    def _guard_of_extra(self) -> Any:
        """T8: the guard of the extra root, which answers where the start directory's guard would (root is None):
        the guard in use when the extra root is its directory; otherwise a second guard, built at the first use on
        the path as it is then and kept. When it cannot be built, the log says why, the extra root is dropped for
        the session, and the guard in use answers"""
        if self.extra_guard is None:
            extra = self.roots.extra
            if same_directory(extra, self.guard.project_path):
                return self.guard
            try:
                self.extra_guard = self.build(extra)
            except Exception as e:
                write_log(f"cannot check {extra}: {type(e).__name__}: {e}; still checking {self.guard.project_path}",
                          "error")
                self.roots.extra = None
                return self.guard
        return self.extra_guard


# -- Nested Git checkouts below the root (ruling W30 of 2026-11-15) --------------------------------------------


# The argument that names the checked file, per checking tool: the rows of the table of tool arguments that say so
PATH_ARGUMENTS = {row.tool: row.name for row in ARGUMENT_ROWS if row.checked_file}
# The tools whose path is a directory or a file (check_project): its own checkout answers it (ruling P8 of 2026-11-29)
WHOLE_PATHS = frozenset(row.tool for row in ARGUMENT_ROWS if row.checked_file and row.path_kind == PROJECT_DIRECTORY)
# The argument re-rooted with the checked file when it is a path in the same nested checkout, per tool (the rows say so)
REROOTED_WITH = {row.tool: row.name for row in ARGUMENT_ROWS if row.rerooted}


class NestedCall(NamedTuple):
    """A tool call that a nested checkout answers: its guard and the arguments relative to its root, or the error
    when its guard cannot be built"""
    root: str
    guard: Any = None
    args: Optional[Dict] = None
    error: Optional[str] = None
    # The note of a guard built again on changed rules (McpSession.reread), given instead of the guard's own
    note: Optional[str] = None
    def named(self, result: Any) -> Any:
        """result with the root used, when it is an answer object, and the note when it is no error"""
        if not isinstance(result, dict):
            return result
        noted = {RULES_NOTE: self.note} if self.note is not None and "error" not in result else {}
        return {**result, **noted, PROJECT_PATH: self.root}


def _split(guard: Any, raw: Any, whole: bool = False):
    """(the directory a path argument names, resolved against the session's root as the tools read it, its last
    component; whole, WHOLE_PATHS: the path itself and ""), or None for an argument that names no path"""
    if not isinstance(raw, str) or not raw.strip() or "\0" in raw:
        return None
    if whole:
        directory = Path(raw.replace("\\", "/"))
        return (directory if directory.is_absolute() else Path(guard.project_path) / directory), ""
    head, _, name = raw.replace("\\", "/").rpartition("/")
    directory = Path(head or ".")
    return (directory if directory.is_absolute() else Path(guard.project_path) / directory), name


def _within(root: Path, directory: Path, name: str) -> str:
    """The path of directory/name relative to root (directory resolved, judged in root by project_place: K2), as the
    tools of root's guard take it. Raises ValueError for a directory that does not lie in root"""
    judged = contains(str(root), str(directory.resolve()))
    if not judged.inside:
        raise ValueError(f"{directory} does not lie in {root}")
    rel = judged.rel
    if rel == ".":
        return name or "."
    return f"{rel}/{name}"


def _names_a_path(raw: Any) -> bool:
    """Whether the argument REROOTED_WITH names is a path, as the tool reads one (a module name or a relative import
    is not)"""
    return isinstance(raw, str) and ("/" in raw or "\\" in raw) and not raw.startswith(".")


def _same_checkout(guard: Any, root: Path, raw: Any) -> Optional[str]:
    """The argument REROOTED_WITH names, relative to root, when it is a path (as the tool reads one) inside the same nested
    checkout; None otherwise (a module name, or a path the checkout's guard reads as it is)"""
    if not _names_a_path(raw):
        return None
    split = _split(guard, raw)
    if split is None or nested_checkout(Path(guard.project_path), split[0]) != root:
        return None
    return _within(root, *split)


def nested_call(session: Any, tool: str, guard: Any, args: Dict) -> Optional[NestedCall]:
    """The nested checkout that answers this call, or None when the session's root answers it as before (no session,
    not a checking tool, or a target that lies in no nested checkout below the root)"""
    key = PATH_ARGUMENTS.get(tool)
    split = _split(guard, args.get(key), tool in WHOLE_PATHS) if session is not None and key is not None else None
    root = nested_checkout(Path(guard.project_path), split[0]) if split is not None else None
    if root is None:
        return None
    try:
        nested = session.guard_of_nested(str(root))
    except Exception as e:
        error = f"cannot check {args[key]} against the nested Git checkout {root}: {type(e).__name__}: {e}"
        write_log(error, "error")
        return NestedCall(str(root), error=error)
    rerooted = {**args, key: _within(root, *split)}
    other = REROOTED_WITH.get(tool)
    if other is not None:
        target = _same_checkout(guard, root, args.get(other))
        if target is not None:
            rerooted[other] = target
    return NestedCall(str(root), nested, rerooted, note=session.reread.get(str(root)))

