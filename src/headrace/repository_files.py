"""
Repository files - the one reader of a file whose path the repository can shape (line R-C of 2026-12-12)

A manifest, a build file, a rules file, a graph file or a source file is read by read_repository_file and no other
way (tests/test_one_reader_of_repository_files.py holds it). Before any open the reader looks at the path (a stat
that follows links) and refuses everything that is not a regular file once links are resolved: a named pipe, a device
such as /dev/stdin, a socket or a directory is never opened. It then opens non-blocking, checks that the file it
opened is the one it looked at, and reads up to the cap of the file's kind. What a kind may be (its cap, whether a
link is followed, who says a refusal) is data, in FILE_KINDS. Every refusal but "absent" (a directory of the file's name
included: a file not used is named, never dropped in silence) is recorded by the reader itself (recorded_refusals), and a kind whose refusals are said as a warning is said by the reader, in the words an
oversize manifest has always had, so that no caller turns a refusal into "nothing found".
"""
import contextlib
import errno
import os
import stat
import threading
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Callable, Iterator, List, NamedTuple, Optional, Tuple, Union

from .log import write_log
from .project_place import Inside, contains
from .result_notes import Cut, cut
from .safe_io import (_BINARY, _NOFOLLOW, _NONBLOCK, NotRegularFile, PathOutsideProject, UnsafePath, _is_link,
                      _relative_parts,
                      _verified_dir, error_reason, same_entry)

# Whether a kind follows a symbolic link: wherever it leads, only while its real path stays inside the root, or not
# at all (a link on the way or at the file is refused). The designer's answer 3 of 2026-12-12: the source files the
# scan lists (until his letter 8 (a) of 2026-12-22: now only inside the project), and a file a person names (--config, HEADRACE_CONFIG, a graph.json or another file named on the command
# line or to the API), follow a link anywhere; the rules files, manifests, build files and graph files the repository
# holds follow it only while its real path stays inside the project; the tool's own state keeps no link at all
ANYWHERE, INSIDE, NO_LINK = "anywhere", "inside", "no link"
# Who says a refusal: the reader, as a warning in the log (the road of an oversize manifest), or the caller, by the
# road it already has (a source file not checked, a rules file that cannot be loaded, a detection that finds none)
WARNING, CALLER = "warning", "caller"

_MB = 1 << 20
# The cap on a source file and on each C++ compilation database: one number, in bytes before decode (the designer's
# answer 4 of 2026-12-12: "16 MB there and 16 MB here should mean the same number"); above Python's threshold of
# 1,048,576 characters for parsing in a subprocess (parse_isolation.ISOLATE_ABOVE_CHARS), which it must stay above
SOURCE_CAP = 16 * _MB


class FileKind(NamedTuple):
    """What one kind of file may be: its cap in bytes (None: no cap), the link rule, who says a refusal, what a
    refusal costs (the end of the warning), whether a file over the cap gives its head instead of a refusal (a
    detection that reads the head of a build script), whether one refusal of a file in one state is said once in
    the process (a file read by several readers on every check), and whether a refusal is named in every result of a
    check of the project (result_notes; a manifest or build file: "not used, and said so"), as the record of a cut
    whose rule is the kind's name (its key in FILE_KINDS) and whose checks are those its refusal leaves short"""
    cap: Optional[int]
    links: str
    road: str
    what: str = ""
    head: bool = False
    once: bool = False
    named: bool = False
    # The names of the files this kind reads (build_file_patterns.matches_build_file: a name or a *.suffix): what
    # "this kind reads files of these names" says, in the kind's own row (the lead's ruling 1 of brief w73)
    names: Tuple[str, ...] = ()
    # The checks a refusal of a named kind leaves short, by their KIND names (core_findings; () for every check): the
    # record of the cut names them (design K3, the record of a cut), and the exemptions drop it by them
    checks: Tuple[str, ...] = ()
    name: str = ""  # its key in FILE_KINDS (set below, from the key: one name for one kind)
    # Whether a refusal because the project does not hold the file (its real path leaves the project) is said by the
    # reader itself, as the record of a link not read (not_held_record), to the check in hand: a source file, read
    # by any reader (the designer's letter 8 (a) of 2026-12-22, "a file the project does not hold is not read")
    says_not_held: bool = False


_RUST = "its crates are not used to resolve Rust imports"
_GO_MOD = "its module is not used to resolve Go imports"
_GO_WORK = "its modules are not used to resolve Go imports"
_PHP = "its autoload tables are not used to resolve PHP imports"
_CSHARP = "its project facts are not used to resolve C# usings"
_SWIFT = "its targets are not used to resolve Swift imports"
_CPP = "its include directories are not used to resolve C++ includes"
_SOLUTION = "its projects are not used to tell the project's languages"
_DETECT_COMPOSER = "its autoload tables are not used to tell the project's languages"
_GRADLE = "it is treated as application code when determining the project language"
_GRAPH = "it is not used by the graph tools"
_R_DESCRIPTION = "its declared packages are not known"
_R_NAMESPACE = "its exports are not known"
_RENV_LOCK = "its packages are not known"
_RBUILDIGNORE = "no file is left out of the package"
_JS_MANIFEST = "its workspace packages are not used to resolve JS/TS imports"
_JS_CONFIG = "its aliases are not used to resolve JS/TS imports"
_FRAMEWORK_MARKER = "it is not used to tell the project's framework"
_GRAPH_EXPORT = "it is not taken for a graph.json Headrace exported"
# The checks a refusal leaves short: a manifest whose facts resolve imports, the file's layer dependencies and
# forbidden packages and the cycles found on the edges its imports give; one that tells the project's languages, every
# check (the language decides which run); the R files the package build leaves out, the checks that tell package code
# from the rest (dependency: undeclared packages, library() in package code), and those that leave such a file out
# (duplication, test_presence)
_IMPORTS = ("dependency", "dependency_cycle")
_DECLARED = ("dependency",)
_PACKAGE_FILES = ("dependency", "duplication", "test_presence")

# The kinds of file, with the caps the code had before the reader (ruling 3 of R-C; Cargo.toml, go.mod and go.work
# are now refused over the cap, as the other manifests are, instead of being read cut short), and the cap on a source
# file of the designer's answer 4 (a refusal the caller says as a parse_error: core_skips.over_cap_result)
FILE_KINDS = {
    # a source file of the project: followed only while its real path stays inside the project, whoever reads it (the
    # scan, a check, a reader of another file's text); one that leads outside is not read, and said (the designer's
    # letter 8 (a) of 2026-12-22, which takes the source files out of his answer 3's "anywhere")
    "source": FileKind(SOURCE_CAP, INSIDE, CALLER, says_not_held=True),
    "cargo_manifest": FileKind(_MB, INSIDE, WARNING, _RUST, once=True, named=True, names=("Cargo.toml",),
                               checks=_IMPORTS),
    "go_mod": FileKind(_MB, INSIDE, WARNING, _GO_MOD, once=True, named=True, names=("go.mod",), checks=_IMPORTS),
    "go_work": FileKind(_MB, INSIDE, WARNING, _GO_WORK, named=True, names=("go.work",), checks=_IMPORTS),
    "composer": FileKind(_MB, INSIDE, WARNING, _PHP, named=True, names=("composer.json",), checks=_IMPORTS),
    "msbuild": FileKind(_MB, INSIDE, WARNING, _CSHARP, once=True, named=True, names=("*.csproj", "Directory.Build.props"),
                        checks=_IMPORTS),
    "r_description": FileKind(_MB, INSIDE, CALLER, _R_DESCRIPTION, named=True, names=("DESCRIPTION",),
                              checks=_DECLARED),
    "r_namespace": FileKind(_MB, INSIDE, CALLER, _R_NAMESPACE, named=True, names=("NAMESPACE",), checks=_IMPORTS),
    "renv_lock": FileKind(4 * _MB, INSIDE, CALLER, _RENV_LOCK, named=True, names=("renv.lock",), checks=_DECLARED),
    "rbuildignore": FileKind(64 << 10, INSIDE, CALLER, _RBUILDIGNORE, named=True, names=(".Rbuildignore",),
                             checks=_PACKAGE_FILES),
    "swift_manifest": FileKind(_MB, INSIDE, WARNING, _SWIFT, once=True, named=True, names=("Package.swift", "Package@swift-*.swift"),
                               checks=_IMPORTS),
    "pbxproj": FileKind(8 * _MB, INSIDE, CALLER, _SWIFT, named=True, names=("project.pbxproj",), checks=_IMPORTS),
    "compile_db": FileKind(SOURCE_CAP, INSIDE, WARNING, _CPP, once=True, named=True, names=("compile_commands.json",),
                           checks=_IMPORTS),
    "gradle_head": FileKind(64 << 10, INSIDE, CALLER, _GRADLE, head=True, named=True, names=("build.gradle", "build.gradle.kts")),
    # a solution file and the root composer.json detection reads: said as every other manifest (the lead's ruling of
    # 2026-12-18 on L1 of the second look: the designer's sentence has no exception)
    "solution": FileKind(_MB, INSIDE, WARNING, _SOLUTION, once=True, named=True, names=("*.sln", "*.slnx")),
    "detect_composer": FileKind(_MB, INSIDE, WARNING, _DETECT_COMPOSER, once=True, named=True, names=("composer.json",)),
    "js_manifest": FileKind(_MB, INSIDE, CALLER, _JS_MANIFEST, named=True, names=("package.json",), checks=_IMPORTS),
    "js_config": FileKind(_MB, INSIDE, CALLER, _JS_CONFIG, named=True, names=("tsconfig.json", "jsconfig.json"),
                          checks=_IMPORTS),
    "rules_file": FileKind(_MB, INSIDE, CALLER),
    "named_rules_file": FileKind(_MB, ANYWHERE, CALLER),
    "rules_like": FileKind(_MB, NO_LINK, CALLER),
    # the writer's read of a rules file it rewrites: the check's 1 MB cap (CONFIG.md: a larger rules file is not
    # loaded); no link, unlike the check's kind, as the writer does not write through a link
    "rules_preview": FileKind(_MB, NO_LINK, CALLER),
    # a marker file of a framework and a graph.json the export would overwrite: no caller has a road of its own for
    # their refusal (the marker is passed over, the file is taken for one Headrace did not export), so the reader says
    # it, once for the file in its state: a refusal is never dropped (the lead's ruling after the look at K4)
    "framework_marker": FileKind(_MB, NO_LINK, WARNING, _FRAMEWORK_MARKER, once=True),
    "team_data": FileKind(None, NO_LINK, CALLER),
    "scan_cache": FileKind(None, NO_LINK, CALLER),
    # the repository's own graph file (the designer's answer 3: "A manifest or graph file in the repository whose link
    # leads outside is not used, with a warning that names the link"). NOT named, as a fact of the kind: every road
    # that meets this file's refusal says it in its own answer, in these words (graph_json.default_refused_words): an
    # error for the graph tools, which cannot do their work without it, and `external_error` for sync auto, which goes
    # on to export; so no note is collected for it (the lead's rulings of 2026-12-18)
    "graph_json": FileKind(None, INSIDE, CALLER, _GRAPH),
    "named_graph_json": FileKind(None, ANYWHERE, CALLER),
    "graph_json_validate": FileKind(256 * _MB, ANYWHERE, CALLER),
    "named_input": FileKind(None, ANYWHERE, CALLER),
    "history": FileKind(4 * _MB, NO_LINK, CALLER),
    "baseline": FileKind(64 * _MB, NO_LINK, CALLER),
    "graph_export": FileKind(256 * _MB, NO_LINK, WARNING, _GRAPH_EXPORT, once=True),
    "git_pointer": FileKind(4096, ANYWHERE, CALLER),
    "git_config": FileKind(_MB, ANYWHERE, CALLER),
    "git_hook": FileKind(_MB, NO_LINK, CALLER, head=True),
    "gitignore": FileKind((64 << 10) + 1, NO_LINK, CALLER, head=True),
    # the program a second opinion's command starts, kept in the project: its bytes are part of the identity the
    # host consents to (core_second_opinion_host.program_identity, design K9 line A). A link is followed wherever it
    # leads, and this is no exception to the rule of the files the repository holds: the digest must bind the bytes
    # that would run, wherever they lie, and nothing of them is quoted or used as the project's (the lead's ruling of
    # 2026-12-22 on choice 3). Refused over the cap on a source file, said by its caller as "cannot be consented to"
    "program": FileKind(SOURCE_CAP, ANYWHERE, CALLER),
}
FILE_KINDS = {name: kind._replace(name=name) for name, kind in FILE_KINDS.items()}

# The kinds of refusal
ABSENT, DIRECTORY, OUTSIDE, NOT_REGULAR, LINK, LINK_OUTSIDE, TOO_LARGE, CHANGED, UNREADABLE = (
    "absent", "directory", "outside", "not_regular", "link", "link_outside", "too_large", "changed", "unreadable")
# The refusal of a file read whole whose bytes its model could not be made of (load_repository_file; line K4)
UNPARSED = "unparsed"
# The refusals that mean "no file of that name" for a reader that looks for one (FileRead.no_file). Only "absent" is
# neither recorded nor said: a directory of the name is a file not used, recorded and said as any other refusal is
_NO_FILE = (ABSENT, DIRECTORY)
_NOT_REGULAR = "not a regular file"
# The reason of a link whose real path leaves the project (the designer's answer 3: "exactly that the link leads
# outside the project"; never the target's path or content)
LEADS_OUTSIDE = "a symbolic link that leads outside the project"
# The reason of a path whose own text leaves the project (.., an absolute path elsewhere), no link on its way: no
# symbolic link is involved, so it is not called one (the lead's ruling 6 of w74)
PATH_OUTSIDE = "a path that leads outside the project"


class Refusal(NamedTuple):
    """Why a file was not read: its kind (one of the kinds above), the path as shown (project-relative), the reason
    in plain words (never the content, never an absolute path), the cap of a file too large, and the exception the
    readers before this one raised for it (raise_for_refusal)"""
    kind: str
    rel: str
    reason: str
    cap: Optional[int] = None
    error: Optional[BaseException] = None
    size: Optional[int] = None  # the size of a file too large, in bytes

    def warning(self, what: str) -> str:
        """The one wording of a refusal said as a warning: an oversize manifest's, or cannot read <rel>: <reason>, then
        what is not used"""
        return f"{self.words()}; {what}"

    def words(self) -> str:
        """The refusal in the reader's words, the file named in its place: the words of the record of its cut (a cause
        result_notes.NAMED_IN_THE_WORDS names: its note does not name the file again before them)"""
        if self.kind == TOO_LARGE:
            return f"{self.rel} is larger than {self.cap} bytes"
        if self.kind == UNPARSED:  # the words of its cut (cause "error"), the file named before them as its note does
            return f"{self.rel}: {self.reason}"
        return f"cannot read {self.rel}: {self.reason}"

    def cut(self, kind: FileKind, what: str) -> Cut:
        """The record of the refusal of a file of kind, which is named in the result: the file not read (its source),
        its kind (the rule), what is not used (what) and the checks that leaves short (the kind's). A file read whose
        model could not be made (UNPARSED) is an error met while an input was read: cause "error", its words the
        reason (its note names the file before them, as the warning does)"""
        if self.kind == UNPARSED:
            return Cut(cause="error", rule=kind.name, words=self.reason, consequence=what, checks=kind.checks,
                       source=self.rel)
        return Cut(cause="not_read", rule=kind.name, words=self.words(), consequence=what, checks=kind.checks,
                   source=self.rel)


class OverCap(NamedTuple):
    """Content over the cap on a source file that was never fetched (an object git holds, whose size git gave:
    cli_git.read_objects): its size in bytes; a check gives it the cap's parse_error (core.check_bytes)"""
    size: int


class FileRead(NamedTuple):
    """The bytes of a file (refusal None), or why there are none (data None)"""
    data: Optional[bytes]
    refusal: Optional[Refusal]

    @property
    def absent(self) -> bool:
        return self.refusal is not None and self.refusal.kind == ABSENT

    @property
    def no_file(self) -> bool:
        """No file of that name: absent, or a directory of that name (which the reader records and says all the same)"""
        return self.refusal is not None and self.refusal.kind in _NO_FILE

    def raise_for_refusal(self) -> bytes:
        """The bytes, or the exception the earlier readers raised for the refusal (FileNotFoundError when absent;
        NotRegularFile for a file that is no regular file or is too large; UnsafePath for a refused link)"""
        if self.refusal is None:
            return self.data
        raise self.refusal.error


def as_text_mode(data: Union[bytes, str], encoding: str = "utf-8", errors: str = "strict") -> str:
    """The text a text-mode open of the file gave (open(path, "r", encoding=..., errors=...), Path.read_text): data
    decoded, then every CRLF and every lone CR made LF. The one way a reader that read text that way before the one
    reader gets the same text from its bytes (tests/test_text_mode_readers.py lists them). Text a source file's
    language decoded already (source_decoding.read_source_file) is given as a str: only its line ends are made LF"""
    text = data if isinstance(data, str) else data.decode(encoding, errors)
    return text.replace("\r\n", "\n").replace("\r", "\n")


_RECORD: ContextVar[Optional[List[Refusal]]] = ContextVar("headrace_repository_refusals", default=None)
# A refusal said once (FileKind.once): (path, warning, the file's state), so a file whose state changes is said again
_SAID: dict = {}
_SAID_LIMIT = 4096
_SAID_LOCK = threading.Lock()


@contextlib.contextmanager
def recorded_refusals() -> Iterator[List[Refusal]]:
    """Every refusal but "absent" that read_repository_file makes in the block, in order"""
    found: List[Refusal] = []
    token = _RECORD.set(found)
    try:
        yield found
    finally:
        _RECORD.reset(token)


def _shown(root, rel) -> str:
    text = os.fspath(rel).replace(os.sep, "/")
    if root is not None and os.path.isabs(text):
        try:
            return Path(text).relative_to(Path(os.path.abspath(os.fspath(root)))).as_posix()
        except ValueError:
            return os.path.basename(text)
    return text


# The tests' guard (the lead's ruling A of 2026-12-18, condition 4): set by the suite's conftest, a refusal of a named
# kind with no collector in hand raises, so that an owner who forgot to collect is found; off in the product
UNCOLLECTED_RAISES = False


class Uncollected(BaseException):
    """A refusal of a named kind met with no collector in hand (raised only when UNCOLLECTED_RAISES is set; a
    BaseException, so that no handler of a road that catches Exception can turn it into an answer)"""


_NO_COLLECTOR = "a refusal of a named kind with no collector in hand: "


def _hand(record: Cut) -> bool:
    """Hand the record of a refusal of a named kind, with its note, to the collector in hand (result_notes.cut); False
    when none is in hand (and Uncollected under the tests' guard)"""
    if cut(record):
        return True
    if UNCOLLECTED_RAISES:
        raise Uncollected(f"{_NO_COLLECTOR}{record.note()}")
    # the fault, never silent in the product: a line of its own (debug: the kind's warning, if any, is said apart)
    write_log(f"{_NO_COLLECTOR}{record.note()}", "debug")
    return False


def read_repository_file(root: Union[str, Path, None], rel: Union[str, Path], kind: FileKind, *,
                         what: Optional[str] = None, warnings: Optional[List[str]] = None) -> FileRead:
    """Read the file rel under root (rel may be absolute; root None: rel as given, for a kind that follows links
    anywhere) as kind allows. what replaces the kind's end of the warning; warnings, when given, receives the
    warning of a refusal (whoever says it). Never raises for a refusal: see FileRead"""
    if kind.named and root is None:  # a named refusal is named by its path in the project, never a path of this machine
        raise TypeError("a kind named in the result is read in its project (root given)")
    if kind.named and not (kind.what if what is None else what).strip():  # its words of what is not used, in its row
        raise TypeError("a kind named in the result says what of the file is not used (its row's words)")
    shown = _shown(root, rel)
    return _said(root, rel, kind, _read(root, rel, kind, shown), what, warnings)


def look_repository_file(root: Union[str, Path, None], rel: Union[str, Path], kind: FileKind) -> Optional[Refusal]:
    """The refusal the reader would make of the file, decided by the reader's own look (no open, no read), and said,
    recorded and named as read_repository_file says it; None when the file would be read. For a caller whose own
    answer is already decided (a path the row refused) and which must still say the file's refusal in the reader's
    words (the repository's graph file: graph_json.default_refused_words)"""
    return _said(root, rel, kind, _read(root, rel, kind, _shown(root, rel), look_only=True), None, None).refusal


def _said(root, rel, kind: FileKind, read: FileRead, what: Optional[str], warnings: Optional[List[str]]) -> FileRead:
    refusal = read.refusal
    if refusal is not None and refusal.kind != ABSENT:  # a directory of the name too: one behaviour for every kind
        record = _RECORD.get()
        if record is not None:
            record.append(refusal)
        said = what if what is not None else kind.what
        words = refusal.warning(said)
        if warnings is not None:
            warnings.append(words)
        if kind.named:  # named in the result of the check (or the kept thing) in hand, as the record of its cut
            _hand(refusal.cut(kind, said))
        held = not_held_record(refusal) if kind.says_not_held else None
        if held is not None:  # a file the project does not hold: named in the check in hand, when one is
            cut(held)
        if kind.road == WARNING and _first_time(kind, root, rel, words):  # said by the caller on the CALLER road
            write_log(words, "warning")
    return read


def over_cap_message(rel: str, size: int, cap: int) -> str:
    """The parse_error of a source file over the cap on a source file (SOURCE_CAP), as a check and the scan give it"""
    return f"cannot read {rel}: {size} bytes, over the cap of {cap} bytes on a source file"


# A source file whose real path leaves the project (the designer's letter 8 (a) of 2026-12-22: "a file the project
# does not hold is not read"): what is not used of it, and the checks this leaves short, by their KIND names
# (core_findings): the price of the exposure, said with its record
NOT_HELD_CONSEQUENCE = ("its names, imports and bodies are not in the scan's results and no check of another file "
                        "reads it, so a duplicate body with it is not found and a dependency cycle through its imports "
                        "is not seen")
NOT_HELD_CHECKS = ("dependency", "duplication", "duplicate_content", "dependency_cycle", "naming", "pattern",
                   "test_presence")


def not_held_record(refusal: Optional[Refusal]) -> Optional[Cut]:
    """The record of a source file that is not read because the project does not hold it, from the reader's refusal
    of it as the row "source" reads it (INSIDE: project_place.contains judges): a symbolic link whose real path
    leaves the project (LINK_OUTSIDE), or a path whose own text leaves it (OUTSIDE). The scan keeps it on the file's
    entry, so every result built from the scan's results names it; every reader says it to the check in hand
    (_said, FileKind.says_not_held). Cause not_read, rule "source", the reader's words
    (the link named, never its target), NOT_HELD_CONSEQUENCE and NOT_HELD_CHECKS, the file as its source; None for
    any other refusal (a file too large or unreadable stays its own parse_error) and for no refusal"""
    if refusal is None or refusal.kind not in (LINK_OUTSIDE, OUTSIDE):
        return None
    return refusal.cut(FILE_KINDS["source"]._replace(checks=NOT_HELD_CHECKS), NOT_HELD_CONSEQUENCE)


def read_repository_text(root, rel, kind: FileKind, encoding: str = "utf-8") -> str:
    """The text of a file the reader does not refuse; raises what the earlier readers raised for a refusal
    (FileRead.raise_for_refusal), and UnicodeDecodeError for a file not in encoding"""
    return read_repository_file(root, rel, kind).raise_for_refusal().decode(encoding)


def the_bytes(data: bytes) -> bytes:
    """The model of a file read for its bytes alone (load_repository_file: the reader's checks and refusals, no parse)"""
    return data


class Loaded(NamedTuple):
    """The model of a file (refusal None), or why there is none: the reader's refusal, or UNPARSED when the model
    could not be made of its bytes"""
    value: Any
    refusal: Optional[Refusal]

    @property
    def absent(self) -> bool:
        return self.refusal is not None and self.refusal.kind == ABSENT

    @property
    def no_file(self) -> bool:
        return self.refusal is not None and self.refusal.kind in _NO_FILE


# The one table of what a text can cause while its model is made (the lead's ruling of 2026-12-19 on work order K4):
# a value no parse takes (ValueError: a JSON, TOML or decode error, a model's own refusal), a nesting too deep
# (RecursionError), a text too large for memory (MemoryError), a number too large (OverflowError), XML that is not
# well formed (ExpatError), YAML that is not (yaml.YAMLError, by name: the yaml package is not imported for this), each
# with its subclasses; and an encoding the text names that does not exist, LookupError EXACTLY (what a codec raises
# for it), never its subclasses KeyError and IndexError, which no text causes: they are a fault of a reader or a model
# (the lead's ruling after the independent look at K4; a model that a real input could make raise one states that
# shape itself and raises ValueError). Anything else met there is a fault of the program's own code: in the product it
# is refused all the same, named by its type in the result; under the test suite it is raised (UNPARSED_RAISES), so
# that such a fault is found and not swallowed
TEXT_CAUSES = (ValueError, RecursionError, MemoryError, OverflowError)
_TEXT_CAUSES_EXACTLY = (LookupError,)
_TEXT_CAUSES_BY_NAME = ("xml.parsers.expat.ExpatError", "yaml.error.YAMLError")
# Set by the suite's conftest: an exception of a model outside TEXT_CAUSES is raised by the load, not refused
UNPARSED_RAISES = False
# The longest message of an exception a refusal gives (its first line)
_REASON_LIMIT = 200


def caused_by_text(error: BaseException) -> bool:
    """Whether error is of a type the table lists (a type a text can cause while its model is made): a subclass of
    TEXT_CAUSES, exactly a type of _TEXT_CAUSES_EXACTLY, or a subclass of a type _TEXT_CAUSES_BY_NAME names"""
    if isinstance(error, TEXT_CAUSES) or type(error) in _TEXT_CAUSES_EXACTLY:
        return True
    return any(f"{kind.__module__}.{kind.__qualname__}" in _TEXT_CAUSES_BY_NAME for kind in type(error).__mro__)


def raise_unless_caused_by_text(error: Exception) -> None:
    """Under the test suite (UNPARSED_RAISES), raise error when no text causes it; the product refuses it"""
    if UNPARSED_RAISES and not caused_by_text(error):
        raise error


def load_repository_file(root: Union[str, Path, None], rel: Union[str, Path], kind: FileKind,
                         model: Callable[[bytes], Any], *, form: str, what: Optional[str] = None,
                         warnings: Optional[List[str]] = None) -> Loaded:
    """The model of the file rel under root: read as read_repository_file reads it, then model(its bytes), the
    caller's own parse and check of shape, which has no try of its own. Whatever Exception model raises (never a
    BaseException) is the refusal UNPARSED, "cannot be read as <form>: <type>: <its first line>" (no content of the
    file, no path of this machine), recorded, said and named as every other refusal of the kind is (_said): a file
    that cannot be made into its model is not used, and said so (work order K4). Never raises for a refusal; under the
    test suite, raises what no text causes (raise_unless_caused_by_text)"""
    read = read_repository_file(root, rel, kind, what=what, warnings=warnings)
    if read.refusal is not None:
        return Loaded(None, read.refusal)
    try:
        return Loaded(model(read.data), None)
    except Exception as error:  # every exception of the model: the load's one answer, never a crash of the run
        raise_unless_caused_by_text(error)
        import traceback  # the trace, at debug: a fault of the program's own code met here can be found
        trace = "".join(traceback.format_exception(type(error), error, error.__traceback__)).strip()
        write_log(f"the model of {_shown(root, rel)} raised: {trace}", "debug")
        refusal = Refusal(UNPARSED, _shown(root, rel), f"cannot be read as {form}: {_one_line(error)}", error=error)
        return Loaded(None, _said(root, rel, kind, FileRead(None, refusal), what, warnings).refusal)


def _one_line(error: BaseException) -> str:
    """The type of error and the first line of its message, at most _REASON_LIMIT characters"""
    lines = str(error).strip().splitlines()
    text = " ".join(lines[0].split()) if lines else ""
    if len(text) > _REASON_LIMIT:
        text = text[:_REASON_LIMIT - 3] + "..."
    return f"{type(error).__name__}: {text}" if text else type(error).__name__


def read_rules_file(path: Union[str, Path], files=None) -> bytes:
    """The bytes of a rules file, a family file, enforcement.json or a copy of their schema (at most 1 MB, a regular
    file); raises what safe_io.read_small_file raised: OSError when it cannot be opened, NotRegularFile when it is no
    regular file or exceeds the limit, and UnsafePath (LEADS_OUTSIDE) for a file the repository holds whose link leads
    outside the project (rules_file_place). files: the rules files of the configuration that reads it
    (config_files.RulesFiles; None on a road that holds no configuration): when path is the file a person named for it
    (files.given: --config, HEADRACE_CONFIG, the API's config_path), it is followed wherever it leads (the designer's
    answer 3), also when it is a project's own .headrace/rules.yaml; decided here, once, for every reader. The file
    named is a FILE, not a text (the lead's ruling 1 of w79): path is it when both are the same directory entry
    (safe_io.same_entry, at the time asked), whatever the spelling of the project in either path"""
    given = getattr(files, "given", None)
    named = given is not None and same_entry(path, given)
    root = None if named else rules_file_place(path)
    kind = FILE_KINDS["rules_file" if root is not None else "named_rules_file"]
    return read_repository_file(root, path, kind).raise_for_refusal()


def rules_file_place(path: Union[str, Path]) -> Optional[str]:
    """The project that holds the rules file at path, against which its link is judged: the parent of its directory
    when that directory is a .headrace directory; None for a file beside one in no .headrace directory (a family file
    beside a named rules file)"""
    directory = os.path.dirname(os.path.abspath(os.fspath(path)))
    if os.path.basename(directory) != ".headrace":
        return None
    return os.path.dirname(directory)


def _first_time(kind: FileKind, root, rel, words: str) -> bool:
    if not kind.once:
        return True
    path = os.path.abspath(os.path.join(os.fspath(root), os.fspath(rel)) if root is not None else os.fspath(rel))
    try:
        status = os.stat(path)
        state = (status.st_dev, status.st_ino, status.st_mode, status.st_size, status.st_mtime_ns)
    except (OSError, ValueError):
        state = None
    key = (path, words)
    with _SAID_LOCK:
        if _SAID.get(key, ()) == state:
            return False
        if len(_SAID) >= _SAID_LIMIT:
            _SAID.clear()
        _SAID[key] = state
    return True


def _refused(kind: str, shown: str, reason: str, error: BaseException, cap: Optional[int] = None) -> FileRead:
    return FileRead(None, Refusal(kind, shown, reason, cap, error))


def _from_error(error: BaseException, shown: str) -> FileRead:
    """The refusal for an exception of a look or an open"""
    if isinstance(error, (FileNotFoundError, NotADirectoryError)):
        return _refused(ABSENT, shown, error_reason(error), error)
    if isinstance(error, UnsafePath):
        return _refused(LINK, shown, str(error), error)
    if isinstance(error, ValueError):  # PathOutsideProject, or a path the system cannot take (a NUL character)
        return _refused(OUTSIDE, shown, str(error), error)
    return _refused(UNREADABLE, shown, error_reason(error), error)


# The flags of every read of the one reader besides O_RDONLY, which each open names itself (a NO_LINK kind adds
# _NOFOLLOW); O_NOCTTY: a file swapped for a terminal between the look and the open never becomes the controlling
# terminal
_READ_FLAGS = _NONBLOCK | _BINARY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOCTTY", 0)


def _read(root, rel, kind: FileKind, shown: str, look_only: bool = False) -> FileRead:
    """The file at rel under root as kind allows (look_only: whether it would be refused, nothing opened). A kind that
    follows a link only inside the project is judged on ONE real path, which is looked at again and opened, and checked
    once more after the open (_still_judged): the link rule is decided on the repository as it is when the file is
    read, and a single swap of a link around the judgement is refused as a change. It is not proof against a process
    on the same machine that keeps changing the repository while the file is read: each check is a lookup by path,
    and one more swap between them can still have a file outside the project opened (ledger row N-47: the mend is a
    walk of descriptors that follows no link, or a judgement of the opened descriptor's own path)"""
    try:
        path, no_follow = _path(root, rel, kind, shown)
        looked = os.stat(path)
    except (OSError, ValueError) as error:
        return _from_error(error, shown)
    if stat.S_ISDIR(looked.st_mode):  # raised as before (rules files: "not a regular file"), recorded and said
        error = UnsafePath(f"not a regular file, refusing to read: {shown}") if kind.links == NO_LINK \
            else NotRegularFile(_NOT_REGULAR)
        return _refused(DIRECTORY, shown, _NOT_REGULAR, error)
    if not stat.S_ISREG(looked.st_mode):
        return _not_regular(kind, shown)
    if kind.links == INSIDE:
        # ONE real path is judged, looked at again and opened (the lead's ruling 2 of w74): a link moved once between
        # the judgement and the open has no other file read than the one judged inside (more: _read's docstring)
        try:
            real = os.path.realpath(path)
            inside = _inside(root, real)
            judged = os.stat(real)
        except (OSError, ValueError) as error:  # the project itself cannot be examined: no link is judged outside
            return _from_error(error, shown)
        if not inside.inside:
            return _outside(root, path, shown, inside.reason)
        if (judged.st_dev, judged.st_ino) != (looked.st_dev, looked.st_ino):  # not the file that was looked at
            return _refused(CHANGED, shown, "changed while it was read", NotRegularFile("changed while it was read"))
        path = real
    if kind.cap is not None and not kind.head and looked.st_size > kind.cap:
        return _too_large(kind, shown, looked.st_size)
    if look_only:  # the look found nothing to refuse: the file would be opened and read
        return FileRead(None, None)
    try:
        # the flags written out at each open, so that the guards of writes read them (tests/test_writers_listed.py,
        # tests/test_core_second_opinion_exports.py)
        fd = os.open(path, os.O_RDONLY | _READ_FLAGS | _NOFOLLOW) if no_follow else os.open(path, os.O_RDONLY | _READ_FLAGS)
    except OSError as error:
        if no_follow and _NOFOLLOW and error.errno in (errno.ELOOP, errno.EMLINK):  # the open asked not to follow
            return _from_error(UnsafePath(f"file is a symlink, refusing to read: {shown}"), shown)
        return _from_error(error, shown)
    return _read_open(fd, looked, kind, shown, path if kind.links == INSIDE else None)


def _path(root, rel, kind: FileKind, shown: str):
    """(the path to look at and open, whether it is opened without following a link): a NO_LINK kind walks the directories from root without
    a link (safe_io's walk) and opens without following the file itself"""
    if kind.links != NO_LINK:
        rel = os.fspath(rel)
        return (os.path.join(os.fspath(root), rel) if root is not None else rel), False
    root_real, parts = _relative_parts(root, rel)
    if not parts:
        raise IsADirectoryError(errno.EISDIR, "target is the project root directory", ".")
    target = _verified_dir(root_real, parts[:-1], create=False) / parts[-1]
    if _is_link(os.lstat(target)):
        raise UnsafePath(f"file is a symlink, refusing to read: {shown}")
    return target, True


def _outside(root, path, shown: str, why: Optional[str] = None) -> FileRead:
    """The refusal of a file whose real path leaves the project: a path whose own text already leaves it (no link
    needed) in its words, PATH_OUTSIDE; else a symbolic link on its way, LEADS_OUTSIDE. why: the reason the judgement
    gives beside its answer (project_place.NO_IDENTITY where the text alone decided), added to the words"""
    project = os.path.abspath(os.fspath(root))
    if not os.path.normpath(os.path.abspath(os.fspath(path))).startswith(os.path.join(project, "")):
        words, kind, error = PATH_OUTSIDE, OUTSIDE, PathOutsideProject
    else:
        words, kind, error = LEADS_OUTSIDE, LINK_OUTSIDE, UnsafePath
    words = f"{words}; {why}" if why else words
    return _refused(kind, shown, words, error(words))


def _inside(root, real) -> Inside:
    """Whether the real path real (os.path.realpath of the file, taken once by the caller: _read) lies in the project
    at root: project_place.contains, the one judgement (K2), with the reason it gives. The project itself that cannot
    be examined raises (the caller refuses the file as unreadable)"""
    if root is None:  # a programming error, never a refusal: the project is what a link is judged against
        raise TypeError("a kind of file that follows a link only inside the project is read with the project root")
    return contains(os.path.realpath(os.fspath(root)), real)


def _still_judged(judged: str, opened: os.stat_result) -> bool:
    """Whether the real path judged inside is, after the open, still its own real path (no link on it) and the file
    opened. Two more lookups by path, at this moment: they refuse a link swapped once around the judgement, not one
    swapped again between them (ledger row N-47); they do not tie the opened file to the path the text judged"""
    try:
        now = os.stat(judged)
        return os.path.realpath(judged) == judged and (now.st_dev, now.st_ino) == (opened.st_dev, opened.st_ino)
    except (OSError, ValueError):
        return False


def _not_regular(kind: FileKind, shown: str) -> FileRead:
    error = UnsafePath(f"not a regular file, refusing to read: {shown}") if kind.links == NO_LINK \
        else NotRegularFile(_NOT_REGULAR)
    return _refused(NOT_REGULAR, shown, _NOT_REGULAR, error)


def _too_large(kind: FileKind, shown: str, size: Optional[int]) -> FileRead:
    return FileRead(None, Refusal(TOO_LARGE, shown, f"larger than {kind.cap} bytes",
                                  kind.cap, NotRegularFile(f"file exceeds {kind.cap} bytes"), size))


def _read_open(fd: int, looked: os.stat_result, kind: FileKind, shown: str, judged: Optional[str] = None) -> FileRead:
    """The bytes of the file open at fd (closed here), when it is the regular file that was looked at; judged: the real
    path judged inside the project and opened (a kind that follows a link only inside it), which after the open must
    still be its own real path and the file opened, so that a link moved once around the judgement has no other file
    read (the lead's ruling 2 of w74; what it does not hold: _read's docstring, ledger row N-47)"""
    try:
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode):
            return _not_regular(kind, shown)
        if (opened.st_dev, opened.st_ino) != (looked.st_dev, looked.st_ino) or (
                judged is not None and not _still_judged(judged, opened)):
            return _refused(CHANGED, shown, "changed while it was read",
                            NotRegularFile("changed while it was read"))
        limit = kind.cap if kind.head else (kind.cap + 1 if kind.cap is not None else None)
        chunks, size = [], 0
        while limit is None or size < limit:
            chunk = os.read(fd, 65536 if limit is None else min(65536, limit - size))
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
    except OSError as error:
        return _from_error(error, shown)
    finally:
        os.close(fd)
    if kind.cap is not None and not kind.head and size > kind.cap:
        return _too_large(kind, shown, size)  # grown since it was looked at (at least size bytes)
    return FileRead(b"".join(chunks), None)
