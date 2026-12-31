"""
Core second opinion closed - what the second opinion closes to the agent's writes, and what rules check says of
what its command could run (the designer's answer Q5 of 2026-11-30 and the lead's rulings on its review).

What is closed. The floor: what the argument list names as a path inside the project (an element that is no option,
the value of an option after its first =, a first element only when it holds a slash), a file itself, a directory
with everything below it, a name not yet there with everything that would be below it; an element that names the
project directory itself closes the whole project. And second_opinion.protect: globs, with ! exclusions as files has.
A thing the project names is closed by every name that reaches it (the lead's invariant 1): a path of the floor and
the fixed leading part of a glob are brought to their project-relative names when the rules are read, as written
(.. folded, an absolute path of the floor into the project taken, a leading / of a glob read as the project root)
and with links resolved, compared in every case and Unicode form, the project directory too; a write is refused when
the path it names, as written or with links resolved, falls under one of them. A glob that leads out of the project
closes nothing (rules check warns). A protect that is there and wrong closes everything (invariant 2): what it was to
close cannot be known. A rules file that is there and cannot be loaded (one the loader refused,
config_not_read.REFUSAL_KINDS, or one that cannot be parsed) closes every file of the project likewise (the lead's
ruling of 2026-12-22 on k1a1-2): what its second opinion was to close cannot be known.

closed_reason(closing, project_path, path) is the one answer to "is this path closed for this session"; safe_write,
the MCP server before it chooses a nested checkout, the sync writers and the API's export ask it (invariant 3), with
what closes for them: closing_of(checker) for a guard's checker, NotLoaded for a rules file that cannot be loaded.

rules check's line on what the command could run is core_second_opinion_lines', read from INTERPRETERS and reading()
here: silence only for what Headrace knows to be harmless.
"""
import os
import re
import unicodedata
from typing import Dict, List, NamedTuple, Optional, Tuple

from .config_keys import GLOB_COMPARISON  # noqa: E402  (how protect's globs and the floor's names are compared)
from .unsearchable import ABSENT, CANNOT_TELL, directory_presence

_PROTECT_FOLDED = GLOB_COMPARISON["second_opinion.protect"].folded
PROTECTED = ("refusing to write {path}: {where} the project's second opinion (second_opinion.command in the rules file "
             "names it), and a person changes it, not safe_write")
_IN_DIRECTORY = "the directory {directory} holds"
_AT_ROOT = "it is part of"
WHOLE_PROJECT = ("refusing to write {path}: second_opinion.command in the rules file names the whole project ({item}), "
                 "so safe_write closes every file of it; a person names the program's own file or directory instead")
PROTECTED_BY_KEY = ("refusing to write {path}: second_opinion.protect in the rules file closes it ('{pattern}'), and a "
                    "person changes it, not safe_write")
PROTECTED_BUT = ("refusing to write {path}: second_opinion.protect in the rules file holds exclusions only, so it "
                 "closes every file of the project but those they name ({exclusions}), and a person changes it, not "
                 "safe_write")
PROTECT_WRONG = ("refusing to write {path}: second_opinion.protect in the rules file holds a wrong value, so what it "
                 "closes cannot be known and safe_write closes every file of the project; a person repairs the rules "
                 "file (headrace rules check names the mistake)")
RULES_NOT_LOADED = ("refusing to write {path}: the rules file {file} cannot be loaded ({reason}), so what its second "
                    "opinion closes cannot be known and every file of the project is closed to the agent's writes; a "
                    "person repairs the rules file (headrace rules check names the mistake)")
_WILD = frozenset("*?[")


class NotLoaded(NamedTuple):
    """A rules file that is there and cannot be loaded, in place of a second opinion: the file as the outputs name it
    and why it cannot be loaded (closed_reason closes every file of the project for it)"""
    file: str
    reason: str


def closing_of(checker):
    """What closes paths for a guard's checker (a CoreChecker): NotLoaded while its rules file cannot be loaded
    (core_rules_file.unloaded_into: rules_unloadable, refused or not parsed), else its second opinion; None: nothing"""
    unloaded = getattr(checker, "rules_unloadable", None)
    if unloaded is not None:
        return NotLoaded(unloaded.path, unloaded.reason)
    return getattr(checker, "second_opinion", None)


def _fold(part: str) -> str:
    """A name in the comparison of second_opinion.protect (config_keys.GLOB_COMPARISON), the floor's too"""
    part = unicodedata.normalize("NFC", part)
    return part.casefold() if _PROTECT_FOLDED else part


def _components(path: str) -> Tuple[str, ...]:
    drive, rest = os.path.splitdrive(os.path.normpath(path))
    return (drive,) + tuple(part for part in re.split(r"[\\/]", rest) if part)


def _below(root: Tuple[str, ...], path: Tuple[str, ...]) -> Optional[Tuple[str, ...]]:
    """The parts of path below root (compared in every case and Unicode form), () for root itself, None outside"""
    if len(path) < len(root) or tuple(map(_fold, path[:len(root)])) != tuple(map(_fold, root)):
        return None
    return path[len(root):]


class Root(NamedTuple):
    """The project directory as given (made absolute) and with links resolved"""
    given: Tuple[str, ...]
    real: Tuple[str, ...]


def root_of(project_path) -> Root:
    return Root(_components(os.path.abspath(os.fspath(project_path))),
                _components(os.path.realpath(os.fspath(project_path))))


def names(root: Root, path: str) -> List[Tuple[str, ...]]:
    """The project-relative names that reach path (absolute, or relative to the project): as written with .. folded,
    and with links resolved; () is the project directory itself; [] when no name of it lies inside the project"""
    absolute = path if os.path.isabs(path) else os.path.join(os.sep.join(root.given) or os.sep, path)
    found: List[Tuple[str, ...]] = []
    try:
        candidates = (os.path.normpath(absolute), os.path.realpath(absolute))
    except (OSError, ValueError):
        return found
    for candidate in candidates:
        for base in (root.given, root.real):
            below = _below(base, _components(candidate))
            if below is not None and below not in found:
                found.append(below)
    return found


def _folded(parts) -> Tuple[str, ...]:
    return tuple(map(_fold, parts))


def path_elements(command: Optional[List[str]]) -> List[str]:
    """The elements the floor reads as paths: every element but an option (it starts with -), and a first element
    only when it holds a slash; and the value after the first = of an element, when that value holds a separator or
    names something that is there (the lead's change of D1; an existence test is the caller's)"""
    items = [item for item in command or () if isinstance(item, str)]
    found = []
    for index, item in enumerate(items):
        if not item.startswith("-") and (index > 0 or _has_slash(item) or os.path.isabs(item)):
            found.append(item)
        if "=" in item and item.split("=", 1)[1] and index > 0:
            found.append("=" + item.split("=", 1)[1])  # marked: the caller keeps it when it holds or names a path
    return found


def _has_slash(item: str) -> bool:
    return "/" in item or "\\" in item


class Floor(NamedTuple):
    """What the argument list closes: folded names -> (the shown project-relative path, links resolved; whether it
    is a directory; whether it is listed), and the element that names the whole project (None: none does)"""
    closed: Dict[Tuple[str, ...], Tuple[str, bool, bool]]
    whole: Optional[str]


def floor_of(command: Optional[List[str]], project_path) -> Floor:
    root = root_of(project_path)
    closed: Dict[Tuple[str, ...], Tuple[str, bool, bool]] = {}
    whole = None
    for element in path_elements(command):
        value = element[1:] if element.startswith("=") else element
        base = os.sep.join(root.given) or os.sep
        absolute = value if os.path.isabs(value) else os.path.join(base, value)
        told, is_dir = directory_presence(absolute, base)
        if element.startswith("=") and not (_has_slash(value) or told != ABSENT):
            continue
        reached = names(root, value)
        if () in reached:
            whole = whole or value
            continue
        listed = told != ABSENT or _has_slash(value)
        is_dir = is_dir or told == CANNOT_TELL  # the stricter side: everything below it is closed, listed as written
        shown = "/".join(reached[-1]) if reached else ""
        for name in reached:
            closed.setdefault(_folded(name), (shown, is_dir, listed))
    return Floor(closed, whole)


class Protect(NamedTuple):
    """second_opinion.protect brought to the project: each glob as written -> its project-relative forms (folded);
    the exclusions likewise; the globs that lead out of the project; whether the value is wrong"""
    globs: Dict[str, List[str]]
    exclusions: Dict[str, List[str]]
    outside: List[str]
    wrong: bool


def _forms(root: Root, glob: str) -> Optional[List[str]]:
    """The project-relative forms of a glob (its fixed leading part brought to the project), None when that part
    leads out of the project"""
    text = glob.strip().replace("\\", "/")
    parts = [part for part in text.split("/") if part not in ("",)]
    fixed: List[str] = []
    for part in parts:
        if _WILD & set(part):
            break
        fixed.append(part)
    rest = parts[len(fixed):]
    joined = "/".join(fixed)
    # A leading / is the project root, as in every glob of the rules file (files, scope), never this machine's root
    # (the lead's ruling on the second look's L2)
    reached = names(root, joined or ".")
    if not reached:
        return None
    return sorted({"/".join(_folded(list(name) + rest)) or "**" for name in reached})


def protect_of(settings: Dict, project_path) -> Protect:
    root = root_of(project_path)
    globs: Dict[str, List[str]] = {}
    exclusions: Dict[str, List[str]] = {}
    outside: List[str] = []
    for item in settings.get("protect") or ():
        body = item[1:].strip() if item.startswith("!") else item
        forms = _forms(root, body) if body else None
        if forms is None:
            outside.append(item)
        else:
            (exclusions if item.startswith("!") else globs)[item] = forms
    return Protect(globs, exclusions, outside, bool(settings.get("protect_wrong")))


def _matches(forms: List[str], written: List[str]) -> bool:
    from .checkers.path_globs import glob_match
    return any(glob_match(form, name) for form in forms for name in written)


def protect_rule(protect: Protect) -> Tuple[Dict[str, List[str]], Dict[str, List[str]]]:
    """What protect closes, as one rule that the closing and enforcement_status both read (round 6's L2, class A):
    (the globs that close, as written -> their project-relative forms; the exclusions that reopen, likewise); every
    file ("**") while the value is wrong, with nothing reopened, or while it holds exclusions only"""
    if protect.wrong:
        return {"**": ["**"]}, {}
    if protect.exclusions and not protect.globs:
        return {"**": ["**"]}, protect.exclusions
    return protect.globs, protect.exclusions


def closed_by_exclusion_alone(kept: List[str], exclusion: str, project_path) -> bool:
    """Whether a protect of the items kept closes no file of the project, and closes some with exclusion beside them (it
    then holds exclusions only: protect_rule, asked for both lists): the loss of that exclusion opens the project
    (config_scope._refused_item); a list with nothing kept is a wrong value, which closes every file"""
    def closes(items: List[str]) -> bool:
        return bool(protect_rule(protect_of({"protect": items, "protect_wrong": not items}, project_path))[0])
    return not closes(kept) and closes([*kept, exclusion])


def protect_reason(protect: Protect, written: List[str], shown: str) -> Optional[str]:
    """The reason protect refuses a write whose folded project-relative names are written; None when it does not"""
    if protect.wrong:
        return PROTECT_WRONG.format(path=shown)
    closes, reopens = protect_rule(protect)
    if any(written) and reopens and all(
            any(_matches(forms, [name]) for forms in reopens.values()) for name in written):
        return None
    for glob, forms in closes.items():
        if glob not in protect.globs:  # every file but the exclusions: the rule of an exclusions-only protect
            return PROTECTED_BUT.format(path=shown, exclusions=", ".join(f"'{item}'" for item in reopens))
        if _matches(forms, written):
            return PROTECTED_BY_KEY.format(path=shown, pattern=glob)
    return None


def floor_reason(floor: Floor, written: List[Tuple[str, ...]], shown: str) -> Optional[str]:
    if floor.whole is not None:
        return WHOLE_PROJECT.format(path=shown, item=floor.whole)
    for name in written:
        key = _folded(name)
        for place in floor.closed:
            if key[:len(place)] == place:
                inner = _IN_DIRECTORY.format(directory="/".join(name[:len(place)]))
                where = _AT_ROOT if len(place) == len(key) else inner
                return PROTECTED.format(path=shown, where=where)
    return None


def closed_reason(opinion, project_path, paths, shown: str) -> Optional[str]:
    """The one answer to "is this path closed for this session" (the lead's invariant 3): the reason the floor or
    protect of the opinion refuses a write to paths (one path, or its spellings: absolute, or relative to the project),
    None when neither does; opinion a NotLoaded (closing_of): every path inside the project is refused"""
    if opinion is None:
        return None
    try:
        root = root_of(project_path)
    except OSError:  # where the project lies cannot be told (its working directory removed): nothing is known open
        if not isinstance(opinion, NotLoaded):
            raise
        root = None
    written = []
    for path in ([paths] if isinstance(paths, (str, os.PathLike)) else paths) if root is not None else ():
        written += [name for name in names(root, os.fspath(path)) if name and name not in written]
    if not written and root is not None:
        return None
    if isinstance(opinion, NotLoaded):  # every path of the project, and one whose place cannot be told
        from .visible import visible
        return RULES_NOT_LOADED.format(path=shown, file=visible(opinion.file), reason=visible(opinion.reason))
    reason = floor_reason(floor_of(opinion.command, project_path), written, shown)
    if reason is None:
        reason = protect_reason(protect_of(opinion.settings, project_path), ["/".join(_folded(n)) for n in written],
                                shown)
    return reason


def protected_list(opinion, project_path) -> List[str]:
    """second_opinion.protected of enforcement_status: the floor's paths (project-relative, links resolved, a directory
    with a trailing slash; a name that is no path is closed and not listed) and the globs of protect that close
    something and the exclusions that reopen, as written, read from protect_rule as the closing reads it ("**" and
    the exclusions for a protect of exclusions only); ["**"] while protect holds a wrong value"""
    floor = floor_of(opinion.command, project_path)
    protect = protect_of(opinion.settings, project_path)
    if protect.wrong or floor.whole is not None:
        return ["**"]
    shown = {path + "/" * is_dir for path, is_dir, listed in floor.closed.values() if listed and path}
    closes, reopens = protect_rule(protect)
    return sorted(shown | set(closes) | set(reopens))


# ---------- what the command's program loads: one table, read by rules check (core_second_opinion_lines) ----------

# Programs that run what they are given (an interpreter, a shell, a launcher), by their file name: one table of what
# each documents (the second look's L1, the lead's rulings that the set and its options are one table and that the
# silence of rules check is read from it, the third look's M1, and round 6's M1: silence only for what Headrace knows
# to be harmless). Program: the letters of short options without a value that may stand before a code letter in one
# cluster, the code letters, the whole elements and the long options that give code (--eval or --eval=...), the
# places it loads code from besides what it is given (SCRIPT: the directory of each file the command names; ROOT: the
# current directory, the project root, and for node and its kin every package.json, tsconfig.json and node_modules up
# to it; THROUGH: a wrapper, read through to the program it runs), whether its options are compared in any case
# (PowerShell, cmd); and the options its documentation shows to be harmless (they add no place to load code from):
# short letters without a value, short letters with a value (attached or the next element; a tuple names the keys
# the value may have, as python's -X), whole elements and long options (a trailing = takes a value, after = or as the
# next element), patterns of whole elements, a wrapper's own operands before the program (timeout's duration), and
# whether its options start with / (cmd). Any other option, a value that names a path, and a NAME=value element
# make the command "cannot tell". A wrapper is known only when its command line alone decides what runs (xargs, whose
# arguments are the request, is none).
SCRIPT, ROOT, THROUGH = "script", "root", "through"


class Program(NamedTuple):
    flags: str
    code: str
    whole: Tuple[str, ...]
    longs: Tuple[str, ...]
    loads: Tuple[str, ...] = (ROOT,)
    any_case: bool = False
    harmless: str = ""
    valued: Dict[str, Tuple[str, ...]] = {}
    named: Tuple[str, ...] = ()
    patterns: Tuple[str, ...] = ()
    operands: int = 0
    slash: bool = False


_X_KEYS = ("faulthandler", "showrefcount", "tracemalloc", "importtime", "dev", "utf8", "warn_default_encoding",
           "no_debug_ranges", "int_max_str_digits", "frozen_modules", "perf", "perf_jit", "cpu_count", "gil",
           "disable_remote_debug")  # not pycache_prefix (a path) nor presite (a module)
_PY_HARMLESS = dict(harmless="IEsBuOqbdhPRSvVx", valued={"W": (), "X": _X_KEYS}, named=("--help", "--version"))
_PYTHON = Program("bBdEhiIOPqsSuvVxR", "cm", ("-",), (), (SCRIPT,), **_PY_HARMLESS)
_NODE = Program("", "epr", (), ("--eval", "--print", "--require", "--import", "--loader", "--experimental-loader"),
                named=("--no-warnings", "--no-deprecation", "--trace-warnings", "--trace-deprecation",
                       "--throw-deprecation", "--pending-deprecation", "--enable-source-maps", "--trace-uncaught",
                       "--abort-on-uncaught-exception", "--frozen-intrinsics", "--no-addons",
                       "--disallow-code-generation-from-strings", "--max-old-space-size=", "--stack-size=",
                       "--unhandled-rejections=", "--input-type=", "--title=", "-v", "--version", "-h", "--help"))
_SHELL = Program("abefhkmnptuvxBCEHPTilrs", "c", (), (), harmless="aefhuvxnpBCEHPT", valued={"o": ()},
                 named=("--norc", "--noprofile", "--posix", "--restricted", "--verbose", "--noediting", "--version"))
_POWERSHELL = Program("", "", ("-c", "-command", "-encodedcommand", "-ec", "-e"), (), any_case=True,
                      named=("-noprofile", "-nologo", "-noninteractive", "-file", "-executionpolicy="))
_R = ("--vanilla", "--no-environ", "--no-site-file", "--no-init-file", "--no-restore", "--no-save", "--quiet",
      "--silent", "--slave", "--no-echo", "--verbose", "--version")


def _launcher(*named: str) -> Program:
    return Program("", "", (), (), named=named)


INTERPRETERS: Dict[str, Program] = {
    **dict.fromkeys(("python", "pythonw", "pypy"), _PYTHON),
    "py": _PYTHON._replace(patterns=(r"-[23](\.\d+)?(-(32|64))?",)),
    **dict.fromkeys(("node", "nodejs", "bun", "ts-node", "tsx"), _NODE),
    "deno": Program("", "", ("eval",), ("--eval",), harmless="q",
                    named=("--quiet", "--no-prompt", "--no-remote", "--cached-only", "--no-check")),
    "ruby": Program("acdlnpsSvwWy", "er", (), (), (SCRIPT,), harmless="acdlnpsvwyU", valued={"E": ()},
                    named=("--disable-gems", "--disable=", "--verbose", "--version", "--yjit", "--jit"),
                    patterns=(r"-W[012]?", r"-W:[a-z-]+")),
    "perl": Program("acdlnpsStTuUvwWX", "eEmM", (), (), harmless="acnpstTwWX",
                    patterns=(r"-l[0-7]*", r"-0[0-9a-fA-Fx]*", r"-C[0-9A-Za-z]*")),
    "php": Program("hiaqsv", "rBRE", (), (), harmless="hilnqsvHe", named=("--no-php-ini",)),
    **dict.fromkeys(("sh", "bash", "zsh", "dash", "ksh"), _SHELL),
    "fish": Program("", "c", (), ("--command", "--init-command"),
                    named=("--no-config", "-N", "--no-execute", "-n", "--private", "-P")),
    "pwsh": _POWERSHELL, "powershell": _POWERSHELL,
    "cmd": Program("", "", ("/c", "/k"), (), any_case=True, harmless="qdasu",
                   valued={"e": (), "v": (), "f": (), "t": ()}, slash=True),
    "lua": Program("", "el", (), (), harmless="EWv"),
    "luajit": Program("", "elj", (), (), harmless="Ev", patterns=(r"-O[\w+=,-]*",)),
    "julia": Program("", "eEL", (), ("--eval", "--print", "--load"), harmless="q", valued={"t": ()},
                     named=("--quiet", "--startup-file=", "--history-file=", "--color=", "--banner=", "--threads=",
                            "--optimize=", "--depwarn=", "--check-bounds=", "--compile=", "--warn-overwrite=",
                            "--version"), patterns=(r"-O[0-3]?",)),
    "rscript": Program("", "e", (), (), named=_R), "r": Program("", "e", (), (), harmless="q", named=_R),
    "groovy": Program("", "e", (), (), harmless="d", named=("--debug",)),
    "scala": Program("", "e", (), (), named=("-deprecation", "-feature", "-nowarn", "-unchecked", "-explain")),
    "kotlin": Program("", "e", (), (), named=("-nowarn", "-Werror", "-verbose", "-version")),
    "java": Program("", "m", (), ("--module",), named=(
        "-ea", "-enableassertions", "-esa", "-da", "-dsa", "-disableassertions", "-server", "-client", "-version",
        "-showversion"), patterns=(r"-Xm[sx]\d+[kKmMgG]?", r"-Xss\d+[kKmMgG]?")),
    "osascript": Program("", "e", (), (), valued={"s": ()}),
    "dotnet": _launcher("--diagnostics", "-d", "--info", "--version"), "tclsh": _launcher("-encoding="),
    "npx": _launcher("--yes", "-y", "--no", "--quiet", "-q"),
    "npm": _launcher("--silent", "-s", "--quiet", "-q", "--no-audit", "--no-fund"),
    "uv": _launcher("--offline", "--frozen", "--locked", "--no-progress", "--quiet", "-q"),
    "uvx": _launcher("--offline", "--no-progress", "--quiet", "-q"),
    "poetry": _launcher("--no-interaction", "-n", "--quiet", "-q", "--no-ansi"),
    "pipenv": _launcher("--quiet", "-q"), "conda": _launcher("--no-capture-output", "--live-stream", "--quiet", "-q"),
    "swift": _launcher("-suppress-warnings", "-Onone", "-O"), "go": _launcher("-race", "-v", "-x", "-a", "-trimpath"),
    "cargo": _launcher("--offline", "--frozen", "--locked", "--quiet", "-q", "--release", "-v", "--verbose"),
    "make": Program("", "", (), (), harmless="sknBiqrRw", valued={"j": ()},
                    named=("--silent", "--quiet", "--keep-going", "--no-print-directory")),
    "env": Program("", "", (), (), (THROUGH,), harmless="iv0", valued={"u": ()},
                   named=("-", "--ignore-environment", "--null", "--debug", "--unset=")),
    "nice": Program("", "", (), (), (THROUGH,), valued={"n": ()}, named=("--adjustment=",), patterns=(r"--?\d+",)),
    "timeout": Program("", "", (), (), (THROUGH,), harmless="fpv", valued={"s": (), "k": ()}, operands=1,
                       named=("--foreground", "--preserve-status", "--verbose", "--signal=", "--kill-after=")),
    **dict.fromkeys(("nohup", "exec"), Program("", "", (), (), (THROUGH,))),
}
_ENV_ELEMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")


def _stem(element: str) -> str:
    stem = re.split(r"[\\/]", element)[-1].lower()
    stem = re.sub(r"\.exe$", "", stem)
    return re.sub(r"(?<![\d.])[\d.]+$", "", stem)  # the version's run read from its start only


def is_interpreter(first: str) -> bool:
    """Whether the first element names a program that runs what it is given (INTERPRETERS, by its file name without
    an ending or a version: python3.12, node.exe)"""
    return _stem(first) in INTERPRETERS


def _is_code(element: str, row: Program) -> bool:
    shown = element.lower() if row.any_case else element
    if shown in row.whole or shown.split("=", 1)[0] in row.longs:
        return True
    if not element.startswith("-") or element.startswith("--"):
        return False
    for letter in element[1:]:
        if letter in row.code:
            return True
        if letter not in row.flags:
            return False
    return False


def _plain(value: str, keys: Tuple[str, ...] = ()) -> bool:
    """Whether an option's value names no path (and, where the program documents its keys, is one of them)"""
    if _has_slash(value) or value in (".", "..") or value.startswith("~"):
        return False
    return not keys or value.split("=", 1)[0] in keys


def _taken(items: List[str], at: int, row: Program) -> int:
    """How many elements the option at items[at] takes (its value included) when its program's documentation shows it
    harmless; 0 when Headrace does not know it to be"""
    element = items[at]
    shown = element.lower() if row.any_case else element
    after = items[at + 1] if at + 1 < len(items) else None
    key, equals, value = shown.partition("=")
    if equals and key + "=" in row.named:
        return 1 if _plain(value) else 0
    if not equals and shown in row.named:
        return 1
    if not equals and shown + "=" in row.named:
        return 2 if after is not None and _plain(after) else 0
    if any(re.fullmatch(pattern, shown) for pattern in row.patterns):
        return 1
    if shown.startswith("--"):
        return 0
    for index, letter in enumerate(shown[1:], 1):
        if letter in row.valued:
            rest = element[index + 1:]
            if rest:
                return 1 if _plain(rest, row.valued[letter]) else 0
            return 2 if after is not None and _plain(after, row.valued[letter]) else 0
        if letter not in row.harmless:
            return 0
    return 1


def _option_like(element: str, row: Program) -> bool:
    return element in row.named or (len(element) > 1 and element[0] == "-") or (
        row.slash and len(element) > 1 and element[0] == "/" and not _has_slash(element[1:]))


def _options(items: List[str], start: int, row: Program, stops) -> Tuple[Optional[str], int]:
    """(the first option of the program at items[start - 1] that Headrace does not know to be harmless, or None; the
    index where its options end): a wrapper's after its own operands, any other program's at the first element that
    names a project path (stops: what follows is the script's), at --, or at a code option (the root is then what
    must be closed whole)"""
    at, operands = start, row.operands
    while at < len(items):
        element = items[at]
        if element == "--":
            return None, at + 1
        if _is_code(element, row):
            return None, at
        if _option_like(element, row):
            taken = _taken(items, at, row)
            if not taken:
                return element, at
            at += taken
        elif THROUGH in row.loads:
            if not operands:
                return None, at
            operands, at = operands - 1, at + 1
        elif element in stops or _ENV_ELEMENT.match(element):
            return (None if element in stops else element), at
        else:
            at += 1
    return None, at


def reading(items: List[str], stops=()) -> Tuple[int, Optional[str]]:
    """(the index of the program the command runs, past the wrappers Headrace knows with their options and operands and
    past NAME=value elements; the first element Headrace does not know to be harmless, None when it knows every one):
    stops are the elements that name project paths, where a program's own options end"""
    doubt, index = None, 0
    while index < len(items):
        element = items[index]
        if _ENV_ELEMENT.match(element):
            doubt, index = doubt or element, index + 1
            continue
        row = INTERPRETERS.get(_stem(element))
        if row is None or THROUGH not in row.loads:
            if row is not None:
                doubt = doubt or _options(items, index + 1, row, set(stops))[0]
            return index, doubt
        found, index = _options(items, index + 1, row, ())
        doubt = doubt or found
    return index, doubt


def gives_code(items: List[str]) -> bool:
    """Whether the command gives its program (through the wrappers to the program they run) code or a module to run
    by one of that program's own options (INTERPRETERS)"""
    index = reading(items)[0]
    row = INTERPRETERS.get(_stem(items[index])) if index < len(items) else None
    return row is not None and any(_is_code(item, row) for item in items[index + 1:])
