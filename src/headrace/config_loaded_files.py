"""
Config loaded files - the files Headrace loads as settings, and the one function that says what state such a file is in
(stream three-files; the designer's answers 1.3, Q1, Q2 and Q3 of 2026-11-30, by which the three behave alike; guard 5
of the plan of 2026-11-30). LOADED_FILES is the table: the rules file (.headrace/rules.yaml, or the file --config or
HEADRACE_CONFIG names), a family's rules file beside it, the enforcement file. loaded_presence() answers whether a path is
there with yes, no or cannot tell (a symbolic link that leads nowhere, to itself or in a loop is there, and cannot be
loaded; a path under a directory that cannot be searched cannot be told, and cannot be loaded: invariant C); present()
is its yes-or-cannot-tell; state_of() whether it loads,
is not there, or cannot be loaded and why (it cannot be read: no permission, a link that leads nowhere, not a regular
file, over 1 MB, not UTF-8; it cannot be parsed; its top level is not a mapping). The readers of the rules files
(ConfigManager._load_yaml) and of the enforcement layer configuration (config_enforcement) ask loaded_configuration,
and give the reason in their own words; the finding of a file that cannot be loaded (core_rules_file) and an MCP
session's retry (mcp_retry) ask state_of. The readers themselves (the YAML loader, the bounded read, the reason of a
parse error) are here too.
"""
import contextlib
import copy
import errno
import json
import os
from contextvars import ContextVar
from typing import Dict, Iterator, List, NamedTuple, Optional, Set, Tuple

import yaml

from .unsearchable import CANNOT_TELL, PRESENT, Presence  # noqa: F401  (re-exported)
from .repository_files import read_rules_file
from .utils import error_reason
from .visible import one_line
from .yaml_reading import BoundedSafeLoader, load_yaml


class _RulesYamlLoader(BoundedSafeLoader):
    """YAML loader for rules files (including rules.yaml as a source of the enforcement layer configuration): based on
    SafeLoader, with the bound on what aliases expand a file to (yaml_reading.BoundedSafeLoader: the rules files' read
    cap, 1 MB), but values that look like dates or times (including ones tagged !!timestamp) stay strings instead of
    being built into datetime objects. Rules files never need dates, and this way a nonexistent date under some other
    key (e.g. released: 2020-02-30) cannot make the whole file unreadable. A key written twice in one mapping makes the
    file one that cannot be parsed (unique_keys; C03-7)."""


_RulesYamlLoader.add_constructor("tag:yaml.org,2002:timestamp", yaml.SafeLoader.construct_yaml_str)
_RulesYamlLoader.unique_keys = True
# Public name: rule_ui.RuleUI.load_config uses it too when reading the same rules.yaml, so both read it the same way
RulesYamlLoader = _RulesYamlLoader


class LoadedFile(NamedTuple):
    """A file Headrace loads as settings: its name in the table, its place (a family's file: {family} in it), the kind of
    file the outputs name, and whose results its finding reaches when it cannot be loaded (every file, or the files of
    its family)"""
    name: str
    path: Optional[str]  # None: a family file, whose path config_files.family_path spells
    kind: str
    reaches: str


RULES_FILE, ENFORCEMENT_FILE = "rules file", "enforcement file"
# The noun of the enforcement section read from the project's rules file, as CONFIG.md names it ("the `enforcement`
# section of `.headrace/rules.yaml`"): the finding of that row never calls the rules file the enforcement file
ENFORCEMENT_SECTION = "enforcement section of the rules file"
EVERY_FILE, FAMILY_FILES = "every file", "the files of its family"
LOADED_FILES = (
    LoadedFile("rules", ".headrace/rules.yaml", RULES_FILE, EVERY_FILE),  # or the file --config / HEADRACE_CONFIG names
    # a family file: config_files.family_path(family), the one spelling of its name, beside the rules file in use
    LoadedFile("family", None, RULES_FILE, FAMILY_FILES),
    LoadedFile("enforcement", ".headrace/enforcement.json", ENFORCEMENT_FILE, EVERY_FILE),
    # the project's rules file read for its enforcement section only: no enforcement file, and --config / HEADRACE_CONFIG
    # names another rules file (config_enforcement.enforcement_config_path; formerly the queue's
    # enforcement-section-under-config)
    LoadedFile("enforcement-section", ".headrace/rules.yaml", ENFORCEMENT_SECTION, EVERY_FILE),
)
LOADED = {row.name: row for row in LOADED_FILES}

# The three states a loaded file is in
LOADS, ABSENT, UNLOADABLE = "loads", "absent", "cannot be loaded"
# The three answers to "is it there": unsearchable's (invariant C; unsearchable.presence, the one function, IT-1);
# CANNOT_TELL and PRESENT re-exported
# The steps at which a file cannot be loaded, which the readers word each in their own way
READ, PARSE, SHAPE = "read", "parse", "shape"


class LoadFailure(NamedTuple):
    """Why a file cannot be loaded as a whole: the step (READ, PARSE, SHAPE), the reason on one line, and the reason
    as the parser gave it (a parse error's lines; the reason itself otherwise)"""
    step: str
    reason: str
    detail: str


class FileState(NamedTuple):
    """The state of a loaded file: LOADS (data: the mapping, {} for an empty YAML file), ABSENT, or UNLOADABLE
    (failure: why)"""
    state: str
    data: Optional[Dict] = None
    failure: Optional[LoadFailure] = None


def _parse_error_reason(error: BaseException) -> str:
    """Why a rules file or the enforcement layer configuration failed to parse: YAML and JSON syntax error messages
    already state the location and the problem, so they are given as is; for other exceptions raised while building
    values (KeyError: 'maybe', IndexError, OverflowError, etc.) the message alone does not say what went wrong, so the
    exception type name is prefixed"""
    if isinstance(error, (yaml.YAMLError, json.JSONDecodeError, DuplicateJsonKey)):
        from .config_scope import quote_advice  # an unquoted value that starts with ! (ruling D9)
        return str(error) + quote_advice(error)
    text = str(error)
    return f"{type(error).__name__}: {text}" if text else type(error).__name__


class Held:
    """The state of the loaded files as a session read them at its start (recording) and holds them since (holding),
    by absolute path: the bytes of each file read, the files that were not there, and the names a directory of family
    files listed (the designer's answer Q2, the lead's invariant A: a retry changes exactly one file)"""

    def __init__(self, texts=None, absent=None, listings=None):
        self.texts: Dict[str, bytes] = dict(texts or {})
        self.absent: Set[str] = set(absent or ())
        self.listings: Dict[str, Tuple[str, ...]] = dict(listings or {})


# Inside holding(held): what is read in place of the disk; inside recording(): where what is read is written down
_HELD: ContextVar[Optional[Held]] = ContextVar("headrace_held_files", default=None)
_RECORD: ContextVar[Optional[Held]] = ContextVar("headrace_recorded_files", default=None)


@contextlib.contextmanager
def holding(held: Held) -> Iterator[None]:
    """Within the block, each file held is there with its bytes, each file held as absent is not there, and each
    directory held lists the names it listed, whatever the disk holds now: an MCP session that reads its rules again
    keeps every file but the one it tries again as it first read it (mcp_retry)"""
    token = _HELD.set(held)
    try:
        yield
    finally:
        _HELD.reset(token)


@contextlib.contextmanager
def recording() -> Iterator[Held]:
    """Within the block, every loaded file read, every one found not there and every listing of family files is
    written down in the Held the block yields (an MCP session's guard is made so: mcp_retry.recorded)"""
    record = Held()
    token = _RECORD.set(record)
    try:
        yield record
    finally:
        _RECORD.reset(token)


def _key(path) -> str:
    return os.path.abspath(str(path))


def _held(path) -> Optional[bytes]:
    held = _HELD.get()
    return None if held is None or path is None else held.texts.get(_key(path))


held_bytes = _held  # the bytes of a held file, None for a file not held


def held_absent(path) -> bool:
    """Whether a session holds path as not there"""
    held = _HELD.get()
    return held is not None and path is not None and _key(path) in held.absent


def listing_held(directory) -> bool:
    """Whether a session holds the names directory listed (holding)"""
    held = _HELD.get()
    return held is not None and _key(directory or os.curdir) in held.listings


def family_listing(directory, names, listed: bool = True) -> List[str]:
    """The names of the family files directory lists: the names held for it (holding), else names (as the disk lists
    them); written down when recording, unless the directory could not be listed (listed false: "cannot tell" is not
    "no family file", so a retry lists it again; invariant C)"""
    held, key = _HELD.get(), _key(directory or os.curdir)
    found = list(held.listings[key]) if held is not None and key in held.listings else list(names)
    record = _RECORD.get()
    if record is not None and listed:
        record.listings[key] = tuple(found)
    return found


def read_config_text(path, files=None) -> str:
    """Read the text of a rules file or the enforcement layer configuration (UTF-8, BOM allowed): a regular file of at
    most 1 MB, never hanging on a named pipe; a held file's text (holding) as it was first read, and a file held as
    absent not at all. Raises OSError / ValueError when it cannot be read, is not a regular file, exceeds the limit,
    or is not UTF-8. files: the rules files of the configuration that reads it (config_files.RulesFiles, whose given
    is the file a person named; None on a road that holds no configuration): repository_files.read_rules_file asks it"""
    data = _held(path)
    if data is None and held_absent(path):
        raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(path))
    data = data if data is not None else read_rules_file(path, files)
    record = _RECORD.get()
    if record is not None:
        record.texts[_key(path)] = data
    return data.decode("utf-8-sig")


def loaded_presence(path, base=None) -> Presence:
    """Whether a loaded file is there (unsearchable.presence: there, absent, or cannot tell, which is the state
    "cannot be loaded"), with a session's held files answering as held and every absence written down when recording.
    The one function every reader of the loaded files asks (present, state_of)"""
    if path is None:
        return Presence(ABSENT)
    if _held(path) is not None or held_absent(path):
        told = Presence(PRESENT if _held(path) is not None else ABSENT)
    else:
        from .unsearchable import presence
        told = presence(path, base)
    record = _RECORD.get()
    if record is not None and told.answer == ABSENT:
        record.absent.add(_key(path))
    return told


def present(path) -> bool:
    """Whether a loaded file is there or cannot be told to be (presence): either way it is read, and one that cannot be
    told cannot be loaded"""
    return loaded_presence(path).answer != ABSENT


class Parsed(tuple):
    """(the configuration, None) or (None, why it cannot be loaded), unpacked as two values; kept: a deep copy of the
    configuration, made under the same guard as its parse when asked (keep), so that a copy too deep to make is a file
    that cannot be loaded, never an exception of the run (ledger row C03-11); None otherwise"""
    kept: Optional[Dict] = None

    def __new__(cls, config: Optional[Dict], failure: Optional["LoadFailure"], kept: Optional[Dict] = None):
        made = super().__new__(cls, (config, failure))
        made.kept = kept
        return made


def loaded_configuration(path, form: Optional[str] = None,
                         base=None, files=None, *, keep: bool = False) -> Tuple[Optional[Dict], Optional[LoadFailure]]:
    """(the file at path as read, None) or (None, why it cannot be loaded): it cannot be read (OSError, not a regular
    file, over the limit, not UTF-8), cannot be parsed (form "json" or "yaml"; None: JSON for a .json file, YAML
    otherwise), or its top level is not a mapping; an empty YAML file is (None, None). A read refused because a
    directory on the way cannot be searched gives that directory as the reason (named relative to base, as presence).
    Logs nothing: each reader words the failure. files: as for read_config_text; keep: as for parsed_configuration"""
    as_json = form == "json" if form is not None else str(path).endswith(".json")
    try:
        text = read_config_text(path, files)
    except (OSError, ValueError) as e:
        from .unsearchable import CANNOT_TELL as UNTOLD, presence, unsearchable_directory
        told = presence(path, base)  # a directory on the way that cannot be searched, or a link to nowhere: named
        reason = told.reason if told.answer == UNTOLD else unsearchable_directory(e, base) or error_reason(e)
        return Parsed(None, LoadFailure(READ, reason, reason))
    return parsed_configuration(text, as_json, keep=keep)


def parsed_configuration(text: str, as_json: bool, *, keep: bool = False) -> Tuple[Optional[Dict], Optional[LoadFailure]]:
    """(the configuration text holds, None) or (None, why it cannot be loaded): loaded_configuration's parse of a
    file's text as JSON (as_json) or YAML, and its answers: it cannot be parsed, or its top level is not a mapping; an
    empty YAML text is (None, None). keep: the answer's kept is a deep copy of the configuration, made inside the same
    guard as the parse (a Parsed)"""
    try:
        config = json.loads(text, object_pairs_hook=lambda pairs: _unique_pairs(pairs, text)) if as_json \
            else load_yaml(text, _RulesYamlLoader)
        kept = copy.deepcopy(config) if keep and isinstance(config, dict) else None
    except Exception as e:  # JSON/YAML syntax errors, nesting too deep, values that cannot be built from their tag (KeyError, IndexError, etc.)
        reason = _parse_error_reason(e)
        return Parsed(None, LoadFailure(PARSE, one_line(reason), reason))
    if config is None and not as_json:
        return Parsed(None, None)  # an empty YAML file counts as not written
    if not isinstance(config, dict):
        return Parsed(None, LoadFailure(SHAPE, "top level should be a mapping", "top level should be a mapping"))
    return Parsed(config, None, kept)


class DuplicateJsonKey(ValueError):
    """A JSON object of a loaded file that holds a key twice (its words say which, and where)"""


def _unique_pairs(pairs, text: str) -> Dict:
    """A JSON object of a loaded file as a mapping, refusing a key written twice in it (C03-7), with its two lines where
    the text gives them (yaml_reading.duplicate_key_lines)"""
    seen: Dict = {}
    for key, value in pairs:
        if key in seen:
            from .yaml_reading import duplicate_key_lines
            lines = duplicate_key_lines(text)
            where = f" (lines {lines[1]} and {lines[2]})" if lines is not None and lines[0] == key else ""
            raise DuplicateJsonKey(f"duplicate key '{key}'{where}: a key is written once in an object, else the "
                                   "second replaces the first")
        seen[key] = value
    return seen


def state_of(path, form: Optional[str] = None, base=None, files=None) -> FileState:
    """The state of the loaded file at path (the one function every loader's state comes from; form as for
    loaded_configuration): ABSENT, UNLOADABLE (a file that cannot be told to be there included: invariant C), LOADS;
    base: what a directory that cannot be searched is named relative to (presence); files: as for read_config_text"""
    there = loaded_presence(path, base)
    if there.answer == ABSENT:
        return FileState(ABSENT)
    if there.answer == CANNOT_TELL:
        return FileState(UNLOADABLE, failure=LoadFailure(READ, there.reason, there.reason))
    data, failure = loaded_configuration(path, form, base, files)
    return FileState(UNLOADABLE, failure=failure) if failure is not None else FileState(LOADS, data or {})


# The other places that read or probe one of the files of LOADED_FILES, each with why it does not go through state_of
# (the lead's ruling of 2026-11-30 on the review's table: one table, held by a test that searches the source of the
# configuration modules, tests/test_loaded_files_readers.py, so that another cannot appear unseen)
OTHER_READERS = {
    "config_not_read.item_at": ("the line of a key a refusal names, or of an item dropped from a list (refused_words "
                                "and loader_warning ask it): the text composed again (key_line)"),
    "cli_init.init_project": "headrace init: whether a rules file is there to keep, before it writes one",
    "cli_init_families.kept_template_files": "headrace init: the family files it keeps, before it writes",
    "cli_init_proposals.measured_proposals": "headrace init: whether the rules file it measures against is there",
    "config_enforcement._file_state": "the state of the enforcement file a warning names, to say each warning once",
    "config_enforcement.stamp_of": "an MCP session's change note compares the disk now with what it read",
    "config_enforcement.digest_of": "the same note: the content on the disk now",
    "config_enforcement._content_of": "what a configuration read, kept for its note and a session's retry",
    "config_enforcement.enforcement_file_path": "the same note: whether the enforcement file is there now",
    "config_enforcement_keys.load_safe_write": "safe_write.allow_extensions, a key of the enforcement file only",
    "config_fallback._family_rules": "rules check reads a family file again for its messages",
    "config_files.link_loops": "whether a named path loops, so that it is a file that cannot be loaded",
    "config_lint._read_mapping": "rules check reads each file again for its messages",
    "config_lint._parse_yaml": "rules check parses each file again for its messages",
    "enforcement_policy.link_chain": "safe_write protects every name that reaches a judge's file (invariant B)",
    "enforcement_policy._allowed_extensions": "safe_write.allow_extensions, read at each write",
    "mcp_retry.held_state": "a retry lists the files it tries again as the disk lists them now",
    "rule_ui.__init__": "the rules UI's own file",
    "rule_ui.load_config": "the rules UI shows the rules file as written",
    "rule_ui.import_config": "the rules UI imports a file the person names",
    "rule_ui.generate_html": "the rules UI's page",
    "rule_ui.holds_comments": "whether a rules file a writer rewrites holds comments, said before writing (design D)",
    "team.__init__": "the team rules' own files",
    "team._read_json": "the team rules' own files",
    "team._read_text_or_none": "the team rules restore the rules file they replaced",
    "team.import_rules": "the team rules import a file the person names",
    "team._json_value": "the team rules' own files: the model of their load (line K4)",
    "team._json_text_value": "the team rules import a file the person names: the model of its load (line K4)",
}
# The functions of the same modules that read files that are not of LOADED_FILES
NOT_LOADED_FILES = {
    "cli_init._editable_holds": "an installed package's direct_url.json",
    "config_infer.infer_cpp_naming": "source files",
    "config_infer._r_files_with_s3_facts": "source files",
    "config_lint_schema_copies._same_copy": "the schema copies init writes",
    "config_override_bases._file_table_imports": "source files",
    "config_unread_directories._read": "a file that looks like rules in a hidden directory Headrace does not read",
    "config_proposal_names._checked": "source files (whether a test file is there for them, init-names)",
    "enforcement_policy._write_policy": "the file safe_write is asked to write",
}
