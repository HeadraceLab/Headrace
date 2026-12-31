"""
Config enforcement - the enforcement section of the rules: where it is read from, its rules, and the go-ahead threshold

The enforcement rules come from .headrace/enforcement.json, or, when it does not exist, from the enforcement section of
.headrace/rules.yaml; the go-ahead threshold and the enforcement layer share the decisions made here. Also the helpers
the normalizing of a rules file shares with it (the YAML loader, _string_list, read_config_text) and the package-name
rules of forbidden_packages. Split out of config.py, which re-exports every name.
"""

import contextlib
import hashlib
import os
import re
from types import SimpleNamespace
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, NamedTuple, Optional, Set, Tuple

from .repository_files import read_rules_file
from .utils import write_log
# The readers of the rules file and the enforcement file, re-exported here (moved to config_loaded_files)
from .config_loaded_files import (PARSE, READ, SHAPE, RulesYamlLoader, _RulesYamlLoader,  # noqa: F401
                                  _parse_error_reason, loaded_configuration, present, read_config_text)


DEFAULT_GO_AHEAD_THRESHOLD = 60
# Sources of the enforcement rules; the first existing file in this order is used (shared by the go-ahead threshold
# and the enforcement layer; see enforcement_config_path)
ENFORCEMENT_CONFIG_FILES = ("enforcement.json", "rules.yaml")


def _is_positive_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _is_score(value: Any) -> bool:
    """duplication.max_score: an integer (not a boolean) from 0 to 100"""
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 100


def is_valid_threshold(value: Any) -> bool:
    """Valid values for the go-ahead threshold and enforcement rule thresholds: a number not less than 0 (booleans and
    NaN excluded); 0 blocks everything (the check of a rule's threshold, config_enforcement_keys)"""
    from .config_enforcement_keys import threshold_ok as valid
    return valid(value)


def rule_blocking(rule: Dict) -> Optional[bool]:
    """blocking of an enforcement rule (the go-ahead threshold and the enforcement layer share this decision): True when
    omitted (matching the default pre_write_check); when given it must be true or false, and any other value
    (1, "yes", null, etc.) returns None, meaning the rule is invalid."""
    value = rule.get("blocking", True)
    return value if isinstance(value, bool) else None


def rule_problem(entry: Any) -> Optional[str]:
    """Why a rule in the enforcement layer configuration is invalid; None when it is valid. The go-ahead threshold
    (ConfigManager.get_go_ahead_threshold) and the enforcement layer (EnforcementLayer) share this decision, so both
    accept the same rules from the same configuration.

    A valid rule is a mapping; name is a non-empty string; check_type is one of the check types (pre-write,
    post-write); description is omitted or a string; threshold is omitted or a number not less than 0; blocking is
    omitted or a boolean; auto_fix is omitted or a boolean (the table of keys, config_keys; the checks are
    config_enforcement_keys'). Unknown keys are ignored. The loader keeps a rule whose only problems are keys other
    than check_type, each at its fallback (config_enforcement_keys.normalized_rule: the name its position, a blocking
    switch blocking, any other key its default), so every rule it returns is valid."""
    from .config_enforcement_keys import name_problem, optional_problem, required_problem
    return required_problem(entry) or name_problem(entry) or optional_problem(entry)


def go_ahead_threshold_of(rules: Iterable[Any]) -> float:
    """Go-ahead threshold: the lowest threshold among the blocking pre-write rules, each read key by key as the loader
    reads it (config_enforcement_keys.normalized_rule: a wrong threshold is 60, a wrong blocking true, a rule whose
    check_type cannot be used left out), so raw entries and a file give one answer; the default 60 when there is no
    such rule.

    The enforcement layer blocks at the threshold of every blocking pre-write rule, and the go-ahead threshold takes the
    lowest of them, so code that pre_flight_check lets through is not then blocked by safe_write because of another
    rule. The rule name does not affect whether a rule is included ("pre_write_check " and strict both count);
    check_type is compared as written and must be exactly "pre-write". Both ConfigManager and EnforcementLayer compute
    the threshold with this function."""
    from .config_enforcement_keys import normalized_rule
    usable = [rule for rule, _ in (normalized_rule(entry, "") for entry in rules) if rule is not None]
    thresholds = [rule.get("threshold", DEFAULT_GO_AHEAD_THRESHOLD) for rule in usable
                  if rule["check_type"] == "pre-write" and rule_blocking(rule)]
    return min(thresholds) if thresholds else DEFAULT_GO_AHEAD_THRESHOLD


def enforcement_config_path(project_path) -> Optional[Path]:
    """Source of the enforcement rules: .headrace/enforcement.json; when it does not exist, .headrace/rules.yaml (its
    enforcement section); None when neither exists. The choice depends only on whether the file exists: when
    enforcement.json exists but cannot be read or has no valid rule, rules.yaml is still not consulted. A file that is
    a symbolic link leading nowhere (to itself, a loop, a file that does not exist) counts as existing, for both files
    as for the rules (config_files.shared_file_path): it cannot be read, and does not fall silently to the other (the
    designer's answer Q3 of 2026-11-30). The go-ahead threshold (ConfigManager) and the enforcement layer
    (EnforcementLayer) read the same source."""
    guard_dir = Path(project_path) / ".headrace"
    for name in ENFORCEMENT_CONFIG_FILES:
        path = guard_dir / name
        if present(path):
            return path
    return None


# The enforcement configuration warning record currently in use (see _warn_enforcement): ConfigManager and
# EnforcementLayer swap in their own instance's record while reading the configuration;
# None means no such read is in progress (e.g. load_enforcement_config called directly), and every warning is logged
# as usual
_ENFORCEMENT_WARNED: ContextVar[Optional[Set[Tuple]]] = ContextVar("headrace_enforcement_warned", default=None)


@contextlib.contextmanager
def _enforcement_warnings(warned: Set[Tuple]) -> Iterator[None]:
    """Use the warning record warned while reading the enforcement layer configuration: ConfigManager and
    EnforcementLayer each own one, kept for the whole lifetime of the instance; a Headrace that EnforcementLayer creates
    itself reuses the enforcement layer's record (see ConfigManager.__init__)"""
    token = _ENFORCEMENT_WARNED.set(warned)
    try:
        yield
    finally:
        _ENFORCEMENT_WARNED.reset(token)


def _file_state(path) -> os.stat_result:
    """The state of a file for _warn_enforcement: its own, or that of the link when the link leads nowhere"""
    try:
        return os.stat(path)
    except OSError:
        return os.lstat(path)


def _warn_enforcement(path, message: str, own_lines: str = "", note: bool = True) -> None:
    """Warning about the enforcement layer configuration. In one check, the go-ahead threshold, the exempt files, and the
    enforcement layer each read the same configuration file (twice while constructing Headrace, once more in
    EnforcementLayer): within one warning record (see _enforcement_warnings), as long as the file state (device, inode,
    size, modification and change times) is unchanged, the same warning is logged once at warning level and repeats
    at debug level; after the file changes, a new error is warned about as usual.

    The warning record belongs to the instance, so deduplication spans the instance's whole lifetime: one ConfigManager
    (i.e. one Headrace), or one EnforcementLayer together with the Headrace it creates itself (including one rebuilt after
    guard is set back to None). When a long-lived instance later reads the same unchanged file again, the same warning
    is logged only at debug level; another instance warns as usual."""
    warned = _ENFORCEMENT_WARNED.get()
    try:
        st = _file_state(path)
        key: Optional[Tuple] = (os.path.abspath(path), st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns,
                                st.st_ctime_ns, message)
    except (OSError, ValueError):
        key = None
    repeated = warned is not None and key is not None and key in warned
    if warned is not None and key is not None:
        warned.add(key)
    write_log(message, "debug" if repeated else "warning", own_lines)
    if not repeated:  # the verdict of rules check, with the file as it shows it (config_not_read.file_named), at the
        # level its producer gives it (log.Said; error by default)
        from .config_not_read import enforcement_verdict, named_as, on_one_line
        from .log import verdict_level
        enforcement_verdict(_shown_enforcement(path), on_one_line(named_as(message), own_lines),
                            verdict_level(message))
    if note:  # a setting not read is said in the result too (config_not_read); a file not loaded is its state
        from .config_not_read import enforcement_note
        enforcement_note(message)


def _shown_enforcement(path) -> str:
    """The enforcement layer configuration file as rules check shows it: relative to its project (the directory above
    .headrace/)"""
    from .config_files import shown_as_given
    return shown_as_given(path, Path(path).parent.parent)


def _named(path, make, carry=None, key: Optional[str] = None, value: Any = None, place: Optional[tuple] = None) -> str:
    """make(the file's name) as the log says it, carrying make(the file as rules check shows it)
    (config_not_read.file_named), and what a wrong value hands beside its words (config_keys.wrong): carry's, or key,
    value and place"""
    from .config_not_read import file_named
    made = file_named(make, Path(path).name, _shown_enforcement(path))
    if key is not None:
        from .config_keys import wrong
        carry = wrong("", key, value, place)
    for name in ("key", "value", "place", "right", "problem", "level", "noted"):
        if hasattr(carry, name):
            setattr(made, name, getattr(carry, name))
    return made


def _read_enforcement_section(path, files=None, say=None) -> Optional[Dict]:
    """The enforcement section (the mapping as written) of the enforcement layer configuration file (enforcement.json or
    rules.yaml).

    Non-blocking read (at most 1 MB, never hangs on a named pipe; see read_config_text). Returns {} when the file does
    not exist, has no enforcement section (or it is null), or rules.yaml is empty; warns and returns None (everything
    falls back to defaults) when the file cannot be read, fails to parse, has a top level that is not a mapping, or has
    an enforcement section that is not a mapping. When reading the file itself fails (OSError, not a regular file, over
    the limit, not UTF-8) the warning says "cannot be read"; for JSON or YAML syntax errors, nesting too deep, and any
    exception raised while building values (e.g. !!int abc, !!bool maybe) it says "cannot be parsed".
    Warnings are deduplicated through _warn_enforcement (logged once per instance; see that function); say: what takes
    the warning on a section of the wrong shape (load_enforcement_config's, which may refuse the file)."""
    say = say or (lambda message: _warn_enforcement(path, message))
    if not present(path):  # a link leading nowhere is read, and cannot be (as the rules); a held file is there
        return {}
    config, failure = loaded_configuration(path, base=Path(path).parent.parent, files=files)  # the project: .headrace/<file>
    if failure is not None:
        _warn_enforcement(path, _named(path, lambda name: _UNLOADABLE[failure.step].format(shown=name,
                                                                                            reason=failure.detail)),
                          *((failure.detail,) if failure.step == PARSE else ("",)), note=False)
        return None
    if config is None:  # an empty rules.yaml counts as not written
        return {}
    section = config.get("enforcement")
    if section is None:
        return {}
    if not isinstance(section, dict):
        say(_named(path, lambda name: f"enforcement layer configuration {name}: the enforcement section should be a "
                                      "mapping, using the default rules and exempting no files",
                   key="enforcement", value=section, place=("enforcement",)))
        return None
    return section


# The warning of an enforcement layer configuration file that cannot be loaded, by the step it failed at
# (config_loaded_files)
_FALLBACK = "using the default rules and exempting no files"
_UNLOADABLE = {READ: f"enforcement layer configuration cannot be read, {_FALLBACK}: {{shown}} ({{reason}})",
               PARSE: f"enforcement layer configuration cannot be parsed, {_FALLBACK}: {{shown}} ({{reason}})",
               SHAPE: f"enforcement layer configuration {{shown}}: top level should be a mapping, {_FALLBACK}"}
# A file refused (config_not_read.refused: a mistake in it would loosen the gate; design K1, line A1)
REFUSED = (f"enforcement layer configuration cannot be loaded, a mistake in it would loosen the gate, {_FALLBACK}: "
           "{shown} ({reason})")
_DEFAULT_SETTINGS = {"rules": [], "enabled": True, "ignore_patterns": []}


def load_enforcement_config(path, files=None) -> Dict[str, Any]:
    """Normalized enforcement section of the enforcement layer configuration file (enforcement.json or rules.yaml; see
    enforcement_config_path):

    - rules: the rules that can be applied, in order of appearance (config_enforcement_keys.normalized_rule): a rule
      that is no mapping or whose check_type cannot be used is skipped with a warning; a wrong key of any other rule
      takes its fallback with a warning (the name the rule's position, a blocking switch blocking, any other key its
      default), and the rule is kept. When rules is a list that leaves no rule, a warning
      says that the default rules apply; when rules is not a list, a warning is logged and it counts as not written
      (the enforcement layer uses the default rules); no warning when it is null, omitted or empty;
    - enabled: whether the enforcement layer blocks on quality grounds. True when omitted or null; when it is not a
      boolean, a warning is logged and it is treated as blocking (config_enforcement_keys.fallback_of: True);
    - ignore_patterns: list of globs for exempt files. A string is split on commas (as for layer patterns); non-string
      items in a list are dropped; each item is stripped of surrounding whitespace and empty items are dropped; any
      other type is treated as an empty list after a warning.

    Returns the defaults (no rules, enabled True, nothing exempt) when the file does not exist, cannot be read, fails
    to parse, or the enforcement section is not a mapping.
    The enforcement layer (EnforcementLayer), the go-ahead threshold, and the exempt files (ConfigManager) all read
    through here, so every place accepts the same settings from the same configuration; warnings are deduplicated
    through _warn_enforcement (logged once per instance; see that function).
    files: the rules files of the configuration that reads it (config_files.RulesFiles, ConfigManager.files_in_use),
    given on every road that holds a configuration, so that a rules file a person named is read as named (the lead's
    ruling 3 of w74); None on a road that holds none."""
    said: List[str] = []
    settings = _settings(path, files, said.append)
    refusal = enforcement_refusal(path, files, said)
    from .config_not_read import refused
    for message in said:  # each problem said, a refusal in its own words (as a rules file's are)
        if not refused(message):  # a verdict that changes nothing a result says is no note (noted False)
            _warn_enforcement(path, message, note=getattr(message, "noted", True))
        elif refusal is not None:
            # the file's state, as a file that cannot be parsed: no note (core_rules_file gives the finding)
            _warn_enforcement(path, _named(path, lambda name: REFUSED.format(shown=name, reason=refusal)), note=False)
            refusal = None  # the file's one reason: its first refusal
    if any(refused(message) for message in said):  # the file cannot be loaded: the defaults apply
        return dict(_DEFAULT_SETTINGS, rules=[], ignore_patterns=[])
    return settings


def enforcement_refusal(path, files=None, said: Optional[List[str]] = None) -> Optional[str]:
    """The reason the enforcement layer configuration at path cannot be loaded because a mistake in it would loosen the
    gate (the first of its warnings config_not_read.refused finds, with config_not_read.refused_words's words); None
    when there is none. said: its warnings as _settings gave them (read again, saying nothing, where None): the one
    question core_rules_file asks of a file that loads"""
    from .config_not_read import refused_words, refused
    if said is None:
        from .config_loaded_files import LOADS, state_of
        if state_of(path, base=Path(path).parent.parent, files=files).state != LOADS:
            return None  # a file that cannot be loaded or is not there says so itself
        said = []
        _settings(path, files, said.append)
    found = next((message for message in said if refused(message)), None)
    return None if found is None else refused_words(found, path, files)


def _settings(path, files, say) -> Dict[str, Any]:
    """load_enforcement_config's settings, each warning given to say (not yet logged)"""
    settings: Dict[str, Any] = dict(_DEFAULT_SETTINGS, rules=[], ignore_patterns=[])
    section = _read_enforcement_section(path, files, say)
    if not section:
        return settings
    entries = section.get("rules")
    if entries is not None and not isinstance(entries, list):
        say(_named(path, lambda name: f"enforcement layer configuration {name}: rules should be a list, using the "
                                      "default rules", key="enforcement.rules", value=entries,
                   place=("enforcement", "rules")))
    settings["rules"] = _usable_rules(path, entries if isinstance(entries, list) else [], say)
    enabled = section.get("enabled")
    if isinstance(enabled, bool):
        settings["enabled"] = enabled
    elif enabled is not None:
        from .config_enforcement_keys import fallback_of
        settings["enabled"] = fallback_of("enforcement.enabled")  # a blocking switch: a wrong value blocks
        say(_named(path, lambda name: f"enforcement layer configuration {name}: enabled should be true or false, "
                                      "treated as true (the enforcement layer blocks as usual)",
                   key="enforcement.enabled", value=enabled, place=("enforcement", "enabled")))
    patterns = section.get("ignore_patterns")
    if patterns is not None:
        names = _string_list(patterns)
        if names is None:
            say(_named(path, lambda name: f"enforcement layer configuration {name}: ignore_patterns should be a "
                                          "string or a list of strings, ignored", key="enforcement.ignore_patterns",
                       value=patterns, place=("enforcement", "ignore_patterns")))
        else:
            settings["ignore_patterns"] = names
    return settings


def _usable_rules(path, entries: List[Any], say) -> List[Dict]:
    """The rules of entries the enforcement layer applies (config_enforcement_keys.normalized_rule), each problem
    warned about; when entries leave none, a warning that the default rules apply (part of load_enforcement_config)"""
    from .config_enforcement_keys import normalized_rule, rule_label
    def lead(name: str) -> str:
        return f"enforcement layer configuration {name}: "
    rules = []
    for index, entry in enumerate(entries, 1):
        rule, messages = normalized_rule(entry, rule_label(index, entry), index)
        for message in messages:
            say(_named(path, lambda name, message=message: lead(name) + message, carry=message))
        if rule is not None:
            rules.append(rule)
    if entries and not rules:
        # a consequence of the rules left out, each a refusal: said with the key, so a refused file says it no more
        say(_named(path, lambda name: f"{lead(name)}no rule can be used, using the default rules",
                   key="enforcement.rules", value=entries, place=("enforcement", "rules")))
    return rules


def load_enforcement_rules(path, files=None) -> List[Dict]:
    """The valid rules in enforcement.rules of the enforcement layer configuration file (enforcement.json or rules.yaml),
    in order of appearance (rules of load_enforcement_config). The go-ahead threshold and the enforcement layer both
    read rules through here, so both accept the same rules from the same configuration (files: as for
    load_enforcement_config)."""
    return load_enforcement_config(path, files)["rules"]


def _string_list(value: Any) -> Optional[List[str]]:
    """A string (comma-separated) or a list of strings -> a list of non-empty, stripped strings; None for any other
    type. Non-string items in a list are dropped."""
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    if isinstance(value, list):
        return [item.strip() for item in value if isinstance(item, str) and item.strip()]
    return None


# A Rust path as a forbidden_packages entry: identifiers joined by :: (std::process)
_RUST_PACKAGE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)+")
# A PHP namespace path (Illuminate\Support): PHP names (letters, digits, _ and the bytes from 0x80, not starting with a
# digit) joined by \, without a leading or trailing \
_PHP_NAME = r"[A-Za-z_\x80-\U0010ffff][A-Za-z0-9_\x80-\U0010ffff]*"
_PHP_PACKAGE = re.compile(_PHP_NAME + r"(?:\\" + _PHP_NAME + r")+")


def _valid_package_name(name: str) -> bool:
    """Whether a forbidden_packages entry names a package: a Python module path (sqlalchemy.orm), a JS/TS package
    name or subpath (lodash, lodash/fp, @scope/name), a Rust path (std::process: identifiers joined by ::) or a PHP
    namespace path (Illuminate\\Support: PHP names joined by \\); not empty, no whitespace, ":" other than the
    separators of a Rust path, comma or wildcard (* ? [), not relative or absolute, and no empty segment"""
    if "::" in name:
        return _RUST_PACKAGE.fullmatch(name) is not None
    if "\\" in name:
        return _PHP_PACKAGE.fullmatch(name) is not None
    if not name or any(c in ":,*?[" or c.isspace() for c in name):
        return False
    if name[0] in "./" or name[-1] in "./":
        return False
    return "//" not in name and ".." not in name


def normalize_forbidden_packages(value: Any, label: str, warn, place=("forbidden_packages",)) -> Optional[List[str]]:
    """forbidden_packages (of a layer, or at the top level of the rules file): a list of package names, or a
    comma-separated string, each stripped of surrounding whitespace; one leading \\ of an item is dropped (a PHP name
    written fully qualified, \\Illuminate\\Support, is kept as Illuminate\\Support; \\\\X and a lone \\ stay invalid).
    Items that are not valid package names are dropped with one warning that names them in order, each as written
    between single quotes (for example "layer 'views': invalid forbidden_packages items ignored: 'a,b', 'x*'"); None
    (with a warning) when the value has the wrong type, so the key is dropped. label prefixes the warnings (for example
    "layer 'views': "); place: the key's place in the file (config_keys.wrong), a layer's or the top level's."""
    from .config_keys import wrong
    key = "layers[].forbidden_packages" if place[0] == "layers" else "forbidden_packages"
    if isinstance(value, str):
        items = [item for item in value.split(",") if item.strip()]
    elif isinstance(value, list):
        items = value
    else:
        warn(wrong(f"{label}forbidden_packages should be a list of package names, ignored", key, value, place))
        return None
    kept, dropped = [], []
    for item in items:
        if not isinstance(item, str):
            from .visible import shown_value  # class E: a value as written (here: a literal, not a string)
            dropped.append(shown_value(item))
            continue
        name = item.strip()
        name = name[1:] if name.startswith("\\") else name
        if _valid_package_name(name):
            kept.append(name)
        else:
            dropped.append(f"'{item.strip()}'")
    if dropped:
        warn(wrong(f"{label}invalid forbidden_packages items ignored: {', '.join(dropped)}", key, value, place,
                   problem=f"which holds what names no package: {', '.join(dropped)}"))
    return kept


# -- The stamp of the rules file a configuration read (ruling S3b of 2026-11-15) ------------------------------------
# An MCP session reads the rules file once and applies those rules until the server restarts, so it says when the
# file on disk is no longer the one it read. The stamp is the path, the size and the modification time in
# nanoseconds, with a digest of the content, or that there was no file. A file whose stamp differs but whose content
# is the same (a touch, a save without a change, a restore of the same text) counts as unchanged: the rules the
# session applies are still those of the file.

# The sentence of enforcement_status and of the checking tools' answers when the rules file changed, and the forms
# that name the enforcement file (S3c), alone or with the rules file
RULES_FILE_CHANGED = ("The rules file changed after this session read it; the session applies the rules as read at "
                      "its start, and a restart of the MCP server applies the file.")
ENFORCEMENT_FILE_CHANGED = RULES_FILE_CHANGED.replace("The rules file", "The enforcement file "
                                                      "(.headrace/enforcement.json)", 1)
BOTH_FILES_CHANGED = ("The rules file and the enforcement file (.headrace/enforcement.json) changed after this session "
                      "read them; the session applies the rules as read at its start, and a restart of the MCP server "
                      "applies the files.")
# Ruling W30 after the review of wave 2: the answers of a worktree's guard built again (after it was dropped) on a
# rules file or enforcement file that changed since the worktree's first use in the session
WORKTREE_RULES_REREAD = ("The rules file of this worktree changed during the session, and its new content is applied "
                         "to this worktree.")
WORKTREE_ENFORCEMENT_REREAD = WORKTREE_RULES_REREAD.replace("The rules file", "The enforcement file "
                                                            "(.headrace/enforcement.json)", 1)
WORKTREE_BOTH_REREAD = ("The rules file and the enforcement file (.headrace/enforcement.json) of this worktree changed "
                        "during the session, and their new content is applied to this worktree.")
_REREAD = {RULES_FILE_CHANGED: WORKTREE_RULES_REREAD, ENFORCEMENT_FILE_CHANGED: WORKTREE_ENFORCEMENT_REREAD,
           BOTH_FILES_CHANGED: WORKTREE_BOTH_REREAD}


def first_read(manager) -> Optional[SimpleNamespace]:
    """What a ConfigManager read of its rules file and enforcement file, kept to compare with later (reread_note):
    the two stamps and digests and where to look again, without the rules themselves; None without a manager"""
    if manager is None:
        return None
    manager._raw_rules()
    return SimpleNamespace(read_rules=getattr(manager, "read_rules", None), project_path=manager.project_path,
                           read_enforcement=getattr(manager, "read_enforcement", None),
                           read_family=getattr(manager, "read_family", None),
                           config_path=manager.config_path, _raw_rules=lambda: None)


def reread_note(first: Optional[SimpleNamespace]) -> Optional[str]:
    """The note of a worktree's guard built again: which of the files first read (first_read) changed since, whose
    new content the new guard applies; None for a first guard, unchanged files, or a comparison that cannot be made"""
    try:
        return rules_files_note(first, reread=True) if first is not None else None
    except (OSError, ValueError):
        return None


class RulesStamp(NamedTuple):
    path: Optional[str]  # None: there was no rules file
    size: int = 0
    mtime_ns: int = 0


def stamp_of(path: Optional[str]) -> RulesStamp:
    """The stamp of the rules file at path now (no file, or one that cannot be looked at, as no file)"""
    if path is None:
        return RulesStamp(None)
    try:
        st = os.stat(path)
    except (OSError, ValueError):
        return RulesStamp(None)
    return RulesStamp(str(path), st.st_size, st.st_mtime_ns)


def digest_of(path: Optional[str], files=None) -> Optional[bytes]:
    """A digest of the file's content; None when there is none or it cannot be read (files: the rules files of the
    configuration that reads it, which repository_files.read_rules_file asks whether path is the named one)"""
    if path is None:
        return None
    try:
        return hashlib.blake2b(read_rules_file(path, files), digest_size=16).digest()
    except (OSError, ValueError):
        return None


def _held_absent(path) -> bool:
    from .config_loaded_files import held_absent
    return held_absent(path)


def _content_of(path: Optional[str], files=None) -> Optional[bytes]:
    """The file's content as read (a held file's: config_loaded_files.holding); None when there is none or it cannot
    be read"""
    if path is None:
        return None
    from .config_loaded_files import held_absent, held_bytes
    held = held_bytes(path)
    if held is not None or held_absent(path):
        return held
    try:
        return read_rules_file(path, files)
    except (OSError, ValueError):
        return None


def rules_file_path(config_path, project_path) -> Optional[str]:
    """The rules file a configuration reads now: the explicitly specified one when it exists, else the project's
    .headrace/rules.yaml when it exists, else None (ConfigManager._read_raw_rules): the shared file of the set
    config_files.rules_files finds"""
    from .config_files import shared_file_path
    return shared_file_path(config_path, project_path)


def enforcement_file_path(project_path) -> Optional[str]:
    """.headrace/enforcement.json of the project when it exists, else None"""
    path = os.path.join(project_path, ".headrace", ENFORCEMENT_CONFIG_FILES[0])
    return path if os.path.exists(path) and not _held_absent(path) else None


def _abs(path) -> Optional[str]:
    return os.path.abspath(str(path)) if path else None


def rules_files_note(manager, reread: bool = False) -> Optional[str]:
    """The sentence that names the files on disk that are no longer the ones the ConfigManager read: the rules file,
    the family files beside it (config_files.family_files_note), the enforcement file (.headrace/enforcement.json)
    (created, deleted, or their content changed); None when none changed or it never looked for them (inside
    without_rules_file()); reread: the form of a worktree's guard built again (reread_note)"""
    from .config_files import family_files_note, rules_files
    manager._raw_rules()
    rules, enforcement = getattr(manager, "read_rules", None), getattr(manager, "read_enforcement", None)
    if rules is None or enforcement is None:
        return None
    found = rules_files(manager.config_path, manager.project_path)
    # a file the configuration could not load is tried again by an MCP session (mcp_retry), not left for a restart:
    # its changes are no change of what the session applies (the review's L1)
    tried = getattr(manager, "tried_again", None) or set()
    changed = (rules.changed(found.shared) and _abs(found.shared or rules.stamp.path) not in tried,
               enforcement.changed(enforcement_file_path(manager.project_path))
               and _abs(os.path.join(manager.project_path, ".headrace", ENFORCEMENT_CONFIG_FILES[0])) not in tried)
    read_family = {family: read for family, read in (getattr(manager, "read_family", None) or {}).items()
                   if _abs(found.family.get(family) or read.stamp.path) not in tried}
    found = found._replace(family={family: path for family, path in found.family.items() if _abs(path) not in tried})
    note = family_files_note(read_family, found, changed[0] and (
        found.shared or rules.stamp.path), changed[1], manager.project_path, reread)
    note = note or {(True, False): RULES_FILE_CHANGED, (False, True): ENFORCEMENT_FILE_CHANGED,
                    (True, True): BOTH_FILES_CHANGED}.get(changed)
    return _REREAD.get(note, note) if reread else note


class ReadRules:
    """What a configuration read: the stamp and the content digest of its rules file, taken before the read, and the
    answers for the stamps seen since (so an unchanged stamp is never read again); files: the rules files of the
    configuration that reads it (config_files.RulesFiles; the one reader asks its given)"""

    def __init__(self, path: Optional[str], files=None):
        self.files = files
        self.stamp = stamp_of(path)
        # The text read, kept (at most 1 MB) for an MCP session that reads its rules again (mcp_retry.held_texts)
        self.content = _content_of(self.stamp.path, files)
        self.digest = hashlib.blake2b(self.content, digest_size=16).digest() if self.content is not None else None
        self._seen: Dict[RulesStamp, bool] = {self.stamp: False}

    def changed(self, path_now: Optional[str]) -> bool:
        """Whether the rules file that would be read now (path_now, None for none) differs from the one read"""
        now = stamp_of(path_now)
        if now not in self._seen:
            if len(self._seen) > 16:
                self._seen = {self.stamp: False}
            same = now.path == self.stamp.path and now.path is not None and digest_of(now.path, self.files) == self.digest
            self._seen[now] = not same and now != self.stamp
        return self._seen[now]
