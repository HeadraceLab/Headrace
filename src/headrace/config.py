"""
Config - configuration management

Reads and manages the rules file: when there is none, the built-in default configuration is used, with default rules
chosen according to the project language. The scope of the rules (scope), the exemptions with their reasons
(exemptions), the go-ahead threshold and the enforcement layer configuration are also read here.
"""

import copy
import os
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import sys
try:
    import yaml  # noqa: F401  (imported for the line below when PyYAML is missing)
except ModuleNotFoundError as missing:  # the first import of yaml on every path: one line on what to do (ruling A14)
    if missing.name != "yaml":
        raise
    from .visible import visible
    raise ModuleNotFoundError(f"Headrace needs PyYAML, which this interpreter ({visible(sys.executable)}) does not have: "
                              'install it with "pip install pyyaml" or run Headrace with another interpreter '
                              f"({missing})", name="yaml") from None
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

# path_in_scope is part of this module's API
from .checkers.base import glob_match, path_in_scope, split_patterns  # noqa: F401
from .utils import PathOutsideProject, error_reason, to_project_relpath, write_log  # noqa: F401  (as before)
from .utils import read_small_file  # noqa: F401  (still offered by config)
from .config_enforcement import ReadRules, enforcement_file_path
from .config_enforcement import (DEFAULT_GO_AHEAD_THRESHOLD,  # noqa: F401  (re-exported: moved to config_enforcement)
                                 ENFORCEMENT_CONFIG_FILES, _RulesYamlLoader, RulesYamlLoader, _is_positive_int,
                                 is_valid_threshold, rule_blocking, rule_problem, go_ahead_threshold_of,
                                 enforcement_config_path, _enforcement_warnings, _warn_enforcement,
                                 _parse_error_reason, _read_enforcement_section, load_enforcement_config,
                                 load_enforcement_rules, _string_list, _RUST_PACKAGE, _PHP_NAME, _PHP_PACKAGE,
                                 _valid_package_name, normalize_forbidden_packages, read_config_text, present)
from . import config_enforcement
from .config_normalize import (SEVERITIES, NAMING_STYLE_KEYS,  # noqa: F401  (re-exported: moved to config_normalize)
                               SIZE_KEYS, SIZE_SOFT_KEYS, _holds_a_glob)
from .config_normalize import _ConfigNormalize
from .config_family import _ConfigFamily, normalize_languages_section
from .config_family_files import _ConfigFamilyFiles
from .config_files import rules_files, unloaded_reason  # noqa: F401  (part of this API)
from .config_version import FIRST_FORMAT, format_version
from .config_infer import _ConfigInfer
from .config_infer import _ConfigLanguages, INVALID_LANGUAGE, env_languages  # noqa: F401  (part of this API)

# The rules source reported when no rules file was read (see ConfigManager.rules_source)
from .config_keys import BUILT_IN_RULES
from .config_not_read import collecting, file_named, loader_warning, logged_verdict, named_as, record

# Bound by assignment, as before the split: ConfigManager.__init__ calls _ENFORCEMENT_WARNED.get(), and on Python 3.12
# a method call on a name bound by an import compiles differently
_ENFORCEMENT_WARNED = config_enforcement._ENFORCEMENT_WARNED


def exemption_reason(exemptions: Iterable[Dict], rel: str) -> Optional[str]:
    """The reason of the first exemption whose pattern matches the project-relative path rel (the syntax of layer
    patterns, see glob_match; each pattern is one glob, and commas in it are not split, as in an item of a layer
    pattern list); None when no exemption matches."""
    for exemption in exemptions or []:
        if glob_match(exemption["pattern"], rel):
            return exemption["reason"]
    return None


# The warnings of a rules file that cannot be read, cannot be parsed, or whose top level is not a mapping (str.format
# with path and reason; ConfigManager._load_yaml)
_UNREADABLE = "rules file cannot be read, using the default rules: {path} ({reason})"
_UNPARSED = "rules file cannot be parsed, using the default rules: {path} ({reason})"
_NOT_A_MAPPING = "rules file top level should be a mapping, using the default rules: {path}"

# The rules file not read yet (ConfigManager._raw_rules)
_UNREAD = object()
# True inside without_rules_file(): a ConfigManager created there reads no rules file (rework A7R-2 of 2026-11-13)
_NO_RULES_FILE: ContextVar[bool] = ContextVar("headrace_no_rules_file", default=False)


@contextmanager
def without_rules_file():
    """Within the block, a ConfigManager created reads no rules file, as for a project that has none: headrace init
    --force infers the rules that replace a file from the project alone, nothing of that file taking part (its scope,
    language, scan settings, naming and size)"""
    token = _NO_RULES_FILE.set(True)
    try:
        yield
    finally:
        _NO_RULES_FILE.reset(token)


# Inside rules_in_memory(rules): the rules a ConfigManager created there reads in place of a rules file
_RULES_IN_MEMORY: ContextVar[Optional[Dict]] = ContextVar("headrace_rules_in_memory", default=None)


@contextmanager
def rules_in_memory(rules: Dict):
    """Within the block, a ConfigManager created reads rules (a mapping, as a rules file would hold it: the shared
    rules, family rules under languages) in place of any rules file, as from .headrace/rules.yaml, and no family file:
    init measures what its proposals change under the rules it is about to write, which are on no disk yet (the lead's
    ruling L4 of 2026-11-29). Nothing is written"""
    token = _RULES_IN_MEMORY.set(copy.deepcopy(rules))
    try:
        yield
    finally:
        _RULES_IN_MEMORY.reset(token)


def _raw_at_start(manager):
    """The rules of manager as read when it is made: unread (_UNREAD); none inside without_rules_file(); inside
    rules_in_memory() its rules, as the project's rules file would be read, from no disk (loaded_from set)"""
    memory = _RULES_IN_MEMORY.get()
    if memory is not None:
        manager.loaded_from = str(manager.project_path / ".headrace" / "rules.yaml")
        return copy.deepcopy(memory), manager.loaded_from
    return None if _NO_RULES_FILE.get() else _UNREAD


class ConfigManager(_ConfigNormalize, _ConfigInfer, _ConfigLanguages, _ConfigFamily, _ConfigFamilyFiles):
    """Configuration manager"""
    
    def __init__(self, project_path: str | os.PathLike, config_path: Optional[str] = None,
                 language: Optional[str] = None):
        # A str or any os.PathLike, kept as a Path
        self.project_path = Path(project_path)
        self.config_path = config_path
        # Project language: decides the built-in default naming rules (the defaults are written for Python;
        # JS/TS projects use their own defaults)
        self.language = language or "python"
        # The project languages, primary first, once set (see languages); None follows language
        self._languages: Optional[Tuple[str, ...]] = None
        # The language whose family the reach of the shared rules follows (config_infer_families.reach_language: the
        # primary, or the one family left with files beside a primary without files), set by Headrace and rules check
        # next to language; None follows language. The shared naming in effect and init's inference for it follow it
        self.reach_language: Optional[str] = None
        self._config = None
        # Path of the rules file actually read; None when the rules file could not be read or parsed and the
        # built-in defaults are used
        self.loaded_from: Optional[str] = None
        # The format version the rules file is read as (config_version): the first without a rules file
        self.format_version = FIRST_FORMAT
        # The general line of the custom patterns in use, set when the rules are read (_say_custom_patterns); None
        # without one
        self.custom_patterns_line: Optional[str] = None
        # Path of the rules file that was found but could not be read or parsed, or whose top level is not a
        # mapping (the built-in defaults are used instead); None otherwise
        self.unreadable_from: Optional[str] = None
        # The reason the rules file in unreadable_from could not be loaded, in the words of its warning (the reason in
        # its parentheses, or "top level should be a mapping"); None while it is not set
        self.unloaded_reason: Optional[str] = None
        # Sections of the rules file with the wrong format that fell back to built-in defaults (e.g. "layers")
        self.defaulted_sections: Set[str] = set()
        # The rules files found (config_files.rules_files: the shared file and the family files beside it), and the
        # record of the family files (family_files); None until the rules are read, and inside without_rules_file()
        self._files = None
        self._family_record = None
        # Record of enforcement configuration warnings (see _warn_enforcement): the go-ahead threshold, the
        # exempt files,
        # and the enforcement section each read the configuration, and each warning is logged only once;
        # when constructed while EnforcementLayer creates a Headrace, the enforcement layer's record is reused
        shared = _ENFORCEMENT_WARNED.get()
        self._enforcement_warned: Set[Tuple] = shared if shared is not None else set()
        # The enforcement settings of this configuration, read once at the first need (enforcement_settings): the
        # go-ahead threshold, the exempt files and the enforcement layer's rules and enabled are one read of them
        self._enforcement_read: Optional[Dict[str, Any]] = None
        self._enforcement_source: Optional[str] = None  # the file that one read read (enforcement_source)
        # The rules file as read, before the language is known: (mapping, path), None when none was read; unread
        # until the first need (see _raw_rules); none inside without_rules_file()
        self._raw = _raw_at_start(self)
        # Each rules file and family file this load parsed, as parsed, by its absolute path: what the notes of the
        # unknown keys lint, so that no file is read and parsed a second time (config_lint.unknown_key_notes)
        self.as_parsed: Dict[str, Dict] = {}
        # The normalized scan section (see get_scan_config), worked out once
        self._scan: Optional[Dict] = None
        # The normalized language key (see get_languages), worked out once
        self._rules_languages: Optional[Tuple[str, ...]] = None
        # The project's .gitignore index (headrace.gitignore.GitignoreIndex) or None, set by Headrace once it is built:
        # generate_rules infers the layers and the C++ naming over the files it leaves in
        self.gitignore = None
    
    @property
    def config(self) -> Dict:
        """Get the configuration (loaded lazily)"""
        if self._config is None:
            self._config = self._load_config()
        return self._config
    
    @property
    def layers_from_file(self) -> bool:
        """Whether the layer rules come from the user's rules file (read successfully, and the layers section did not
        fall back to the default layers because of a wrong format)"""
        return self.loaded_from is not None and "layers" not in self.defaulted_sections
    
    @property
    def rules_source(self) -> str:
        """Where the rules in effect come from: BUILT_IN_RULES ("built-in defaults") when no rules file was read
        (loaded_from is None), otherwise the rules file actually read as a project-relative POSIX path (for example
        ".headrace/rules.yaml"); a rules file outside the project is named as given"""
        self.config  # loading the configuration sets loaded_from
        if self.loaded_from is None:
            return BUILT_IN_RULES
        inside = self.path_in_project(self.loaded_from)
        return inside if inside is not None else str(self.loaded_from)
    
    def path_in_project(self, path) -> Optional[str]:
        """A rules file path as a project-relative POSIX path (for example ".headrace/rules.yaml") when it lies inside
        the project, also after resolving symlinks; None when it lies outside the project or cannot be resolved"""
        from .config_files import path_in_project
        return path_in_project(self.project_path, path)
    
    def _load_config(self) -> Dict:
        """Load the configuration file: the rules file read by _raw_rules, normalized with the language now set; the
        built-in defaults without one"""
        raw = self._raw_rules()
        files = self._family_data()  # the family files, read after the shared file and whatever it holds (F2)
        self.family_data_read = files  # as read, for a value whose wrong form is dropped (config_class_methods)
        if raw is None:
            # Without a rules file, use the built-in defaults and write nothing into the user's project (use
            # generate_rules or create the file by hand when one is needed); the family files lie over them
            config = self._default_config()
            self._family_files_read(config, files, _ConfigNormalize, shared=None)
            self._refused_family_files(config)
            self._say_custom_patterns(config)
            return config
        data, path = raw
        # The soft thresholds of the shared level and of an entry with no limit of the same kind are judged once the
        # family rules are read (judge_shared_soft below)
        from .config_size import soft_pending
        from .config_family import judge_shared_soft, say_wrong_soft  # the soft thresholds against limits
        warn = lambda message: loader_warning(self, path, message)  # noqa: E731
        with soft_pending() as pending:  # the words said in the order of the sections (ruling 7, fourth look)
            config = self._normalize(data, path)
            try:
                self.format_version = format_version(config, warn)
                # The family rules (languages, then the family files), read after the shared sections they lie over
                normalize_languages_section(config, warn, _ConfigNormalize, self.reach_language or self.language,
                                            self.family_files_replacing(), shared=data)
                self._family_files_read(config, files, _ConfigNormalize, shared=data)
            except BaseException:  # a load that fails still says the judgement's words (review5 L2, review6 L2)
                try:
                    judge_shared_soft(config, self, warn, pending)
                except Exception:
                    say_wrong_soft(config, self, warn, pending)
                raise
            judge_shared_soft(config, self, warn, pending)
        config = self._refused_rules(config, path)
        self._say_custom_patterns(config)
        return config

    def _refused_rules(self, config: Dict, path: str) -> Dict:
        """config, or, when the rules file at path was refused while it was read (config_not_read.refuse, for one of its
        REFUSAL_KINDS), the state of a rules file that cannot be loaded: loaded_from None, unreadable_from and
        unloaded_reason set (core_rules_file gives every file its finding), the built-in defaults with the family
        files' rules over them, as for a file that cannot be parsed; a family file refused likewise
        (_refused_family_files)"""
        from .config_not_read import refusal_of
        self._refused_family_files(config)
        reason = refusal_of(self, path)
        if reason is None:
            return config
        self.loaded_from, self.unreadable_from, self.unloaded_reason = None, path, reason
        self._scan = {"gitignore": True, "js_workspaces": True, "js_aliases": True}  # the defaults, as without a file
        families = {family: rules for family, rules in (config.get("languages") or {}).items()
                    if getattr(rules, "source", None) is not None}
        config = self._default_config()
        config["scan"] = self.get_scan_config()
        if families:
            config["languages"] = families
        return config

    def _say_custom_patterns(self, config: Dict) -> None:
        """The general line of the custom patterns in use (checkers.regex_probe.custom_patterns_line), once for the
        rules read: written to the log and recorded as a note of every result, and kept for rules check
        (custom_patterns_line, an info there). A pattern is in use when the rules of some language the patterns
        check give it switched on (an entry of a family that only switches a shared one counts) and its languages
        hold that language: the shared rules, the languages sections and the family files counted together, each
        pattern once (by id and regex)"""
        from .checkers.patterns import PATTERN_LANGUAGES
        from .checkers.regex_probe import custom_patterns_line, tested_for_backtracking, unread_parts
        from .config_family import effective_rules
        in_use = set()
        for language in PATTERN_LANGUAGES:
            section = effective_rules(config, language, self.language or language).get("forbidden_patterns") or {}
            for item in section.get("custom") or []:
                if isinstance(item, dict) and isinstance(item.get("regex"), str) and item.get("enabled") is not False \
                        and language in (item.get("languages") or PATTERN_LANGUAGES):
                    in_use.add((item.get("id"), item["regex"]))
        passed = sum(tested_for_backtracking(regex) for _, regex in in_use)
        unreadable = sum(not tested_for_backtracking(regex) and bool(unread_parts(regex)) for _, regex in in_use)
        self.custom_patterns_line = custom_patterns_line(passed, len(in_use) - passed - unreadable, unreadable)
        if self.custom_patterns_line is not None:
            write_log(self.custom_patterns_line, "info")
            record(self, None, self.custom_patterns_line)

    def _raw_rules(self) -> Optional[Tuple[Dict, str]]:
        """The rules file as read (mapping, path), read once with the same loader, limit and warnings: the explicitly
        specified rules file, else the project's .headrace/rules.yaml; None when there is none or it cannot be read or
        parsed (loaded_from and unreadable_from say which). Read before the language is known, so the scan section
        can decide which files detection sees (get_scan_config)"""
        if self._raw is _UNREAD:
            self._raw = self._read_raw_rules()
        return self._raw

    def _read_raw_rules(self) -> Optional[Tuple[Dict, str]]:
        if self.config_path and not present(self.config_path):
            from .config_files import shown_as_given
            shown = shown_as_given(self.config_path, self.project_path)
            logged_verdict(self, f"specified rules file does not exist, using the project or default rules: "
                                 f"{self.config_path}", shown,
                           f"specified rules file does not exist, using the project or default rules: {shown}")
        self._files = rules_files(self.config_path, self.project_path)  # the set of rules files in use (F1)
        from .config_unread_directories import say_unread_directories
        say_unread_directories(self)  # a hidden directory of the root whose rules nobody reads: a note (section 4)
        path = self._files.shared
        self.read_rules = ReadRules(path, self._files)  # taken before the read: what an MCP session compares with (S3b)
        self.read_family = {family: ReadRules(file, self._files) for family, file in self._files.family.items()}  # and the set
        self.read_enforcement = ReadRules(enforcement_file_path(self.project_path), self._files)  # and the enforcement file (S3c)
        return self._load_rules_file(path) if path is not None else None
    
    def _load_rules_file(self, path: str) -> Optional[Tuple[Dict, str]]:
        """Read a rules file; when it cannot be read or parsed, return None (the default rules apply) and leave
        loaded_from as None."""
        reasons: List[str] = []
        data = self._load_yaml(path, log=lambda message, level, *reason: (
            reasons.append(unloaded_reason(message, path, *reason)),
            logged_verdict(self, message, self._shown_given(path), named_as(message), "error", *reason)))
        if data is None:
            self.unreadable_from, self.unloaded_reason = path, reasons[0] if reasons else ""
            return None
        self.loaded_from = path
        return data, path

    @property
    def files_in_use(self):
        """The rules files of this configuration (config_files.RulesFiles), read once: what every reader of a rules
        file on a road that holds this configuration is given, so that it asks RulesFiles.given whether the file it
        reads is the one a person named (--config, HEADRACE_CONFIG, the API's config_path), which is followed wherever
        its link leads (the designer's answer 3); the record of this configuration, never of another in the same
        process (the lead's ruling 3 of w74); made here when the rules are still unread (rules_files lists the files,
        it reads none), None when no rules file is read at all (without_rules_file, rules_in_memory)"""
        if self._files is None and self._raw is _UNREAD:
            self._files = rules_files(self.config_path, self.project_path)
        return self._files

    def get_scan_config(self) -> Dict:
        """The scan settings of the rules file, normalized once: {"gitignore": bool, "js_workspaces": bool,
        "js_aliases": bool} (true by default: the paths the repository's .gitignore files ignore are left out; the
        names of JS/TS workspace packages resolve, js_workspaces; the JS/TS import aliases are read, js_aliases).
        The scan section must be a mapping ("scan section should be a mapping, using the default values") and scan.gitignore true or false ("scan.gitignore should be true or
        false, using the default value (true)", the key dropped); null counts as not written. Readable before the
        language is set, and each warning is logged once"""
        if self._scan is None:
            raw = self._raw_rules()
            self._scan = self._normalize_scan(*raw) if raw is not None else {"gitignore": True, "js_workspaces": True,
                                                                                    "js_aliases": True}
        return dict(self._scan)

    def _default_config(self) -> Dict:
        config = copy.deepcopy(self.DEFAULT_CONFIG)
        config["naming"] = self._default_naming()
        return config
    
    def _shown_given(self, path) -> str:
        """A rules file as rules check and a verdict show it (config_files.shown_as_given)"""
        from .config_files import shown_as_given
        return shown_as_given(path, self.project_path)

    def _load_yaml(self, path: str, messages: Optional[Tuple[str, str, str]] = None, log=write_log) -> Optional[Dict]:
        """Read a rules file (non-blocking, at most 1 MB; see read_config_text); warn and return None when it cannot be read,
        fails to parse, or its top level is not a mapping.
        When reading the file itself fails (OSError, not a regular file, over the limit, not UTF-8) the warning says
        "cannot be read"; for YAML syntax errors, nesting too deep, and any exception raised while building
        values (ValueError for !!int abc, KeyError for !!bool maybe, IndexError for !!int '', OverflowError for a
        sexagesimal number with too many segments, etc.) it says "cannot be parsed", with the exception type
        name in the reason (see _parse_error_reason). messages: the three warnings (str.format with path and reason) of a
        family file, whose family takes the level below (config_family_files.FILE_MESSAGES, whose {level} is kept for
        the family's reader to name); None: the rules file's. log: what writes the warning (write_log)"""
        from .config_loaded_files import PARSE, READ, SHAPE, loaded_configuration
        unreadable, unparsed, not_a_mapping = messages or (_UNREADABLE, _UNPARSED, _NOT_A_MAPPING)
        # the one reader of the loaded files
        loaded = loaded_configuration(path, "yaml", self.project_path, self._files, keep=True)
        data, failure = loaded
        if failure is not None:
            words = {READ: unreadable, PARSE: unparsed, SHAPE: not_a_mapping}[failure.step]
            own = (failure.detail,) if failure.step == PARSE else ()
            # the words with the file as rules check shows it ride beside them (config_not_read.file_named), the
            # reason on one line as a verdict gives it
            log(file_named(lambda name: words.format(path=name, reason=failure.detail, level="{level}"),
                           path, self._shown_given(path), *own), "warning", *own)
            return None
        if data is None:
            return {}
        self.as_parsed[os.path.abspath(path)] = loaded.kept  # as parsed, copied under the load's guard (C03-11)
        from .config_renamed import lint_renamed, not_read_facts
        # the old names read as the new ones (the designer's answer 32); an old one not read is a note (config_not_read)
        return lint_renamed(data, not_read_facts(lambda message: record(self, path, message)))

    def get_naming_config(self) -> Dict:
        """Get the naming configuration"""
        return self.config.get("naming", self._default_naming())
    
    def get_size_config(self) -> Dict:
        """Get the size configuration"""
        return self.config.get("size", copy.deepcopy(self.DEFAULT_CONFIG["size"]))
    
    def get_scope(self) -> Optional[List[str]]:
        """The scope of the rules file (a list of globs); None when it is not set, and every file is in scope"""
        scope = self.config.get("scope")
        return list(scope) if scope else None
    
    def get_exemptions(self) -> List[Dict]:
        """The exemptions of the rules file in effect, in order: [{"pattern": glob, "reason": text}], with "checks" (the
        check names, config_exemptions.EXEMPTIBLE_CHECKS) when the entry names them"""
        return [dict(exemption) for exemption in self.config.get("exemptions", [])]
    
    def get_layers_config(self) -> List[Dict]:
        """Get the layer configuration"""
        return self.config.get("layers", copy.deepcopy(self.DEFAULT_CONFIG["layers"]))
    
    def get_enforcement_config(self) -> Dict:
        """The enforcement section of the enforcement layer configuration (as written): the same source as the enforcement
        rules (enforcement_config_path: .headrace/enforcement.json first, otherwise the enforcement section of
        .headrace/rules.yaml). Returns {} when the file does not exist, cannot be read, fails to parse, or the section is
        not a mapping."""
        with _enforcement_warnings(self._enforcement_warned), collecting(self):  # its notes (config_not_read)
            # the section as written; a section of the wrong shape is said (or refused) by the reading of its rules
            return _read_enforcement_section(enforcement_config_path(self.project_path), self.files_in_use,
                                             lambda message: None) or {}
    
    def enforcement_settings(self) -> Dict[str, Any]:
        """The normalized enforcement settings of this configuration (load_enforcement_config of
        .headrace/enforcement.json first, otherwise the enforcement section of .headrace/rules.yaml), read once, at the
        first need: the go-ahead threshold, the exempt files, and the rules and enabled of the enforcement layer that
        holds this configuration's guard are all this one read (design K1, line A2, row 12-3: a guard built again by an
        MCP session's retry carries its own read, which its layer takes). A copy is returned. The enforcement section
        of a rules file this configuration refused is not read (the defaults apply): no value of a refused file is in
        use (the lead's ruling of 2026-12-22 on k1a1-4)"""
        if self._enforcement_read is None:
            path = enforcement_config_path(self.project_path)
            with _enforcement_warnings(self._enforcement_warned), collecting(self):  # its notes (config_not_read)
                read = None if self._refused_file(path) else path  # a refused rules file's section is not read
                self._enforcement_read = load_enforcement_config(read, self.files_in_use)
            self._enforcement_source = str(read) if read is not None else None  # the file this read read
        return copy.deepcopy(self._enforcement_read)

    def enforcement_source(self) -> Optional[str]:
        """The file the one read of enforcement_settings read (.headrace/enforcement.json, else .headrace/rules.yaml),
        None when there was none (a rules file this configuration refused is not read, so it is none): the enforcement
        layer names it beside the rules it took from that read (k1a2-1)"""
        self.enforcement_settings()
        return self._enforcement_source

    def _refused_file(self, path) -> bool:
        """Whether path is the rules file this configuration read and refused (config_not_read.refuse)"""
        from .config_not_read import refusal_of
        self.config  # a refusal is known once the rules are read
        refused = self.unreadable_from
        return path is not None and refused is not None and refusal_of(self, refused) is not None and \
            os.path.abspath(str(path)) == os.path.abspath(str(refused))

    def get_go_ahead_threshold(self) -> float:
        """Go-ahead threshold: the lowest threshold among the valid, blocking pre-write rules of the enforcement rules
        (.headrace/enforcement.json first, otherwise the enforcement section of .headrace/rules.yaml); the default 60 when
        there is no such rule.

        Reads the same settings as the enforcement layer (enforcement_settings), and computes the threshold with the
        same function (go_ahead_threshold_of): code that pre_flight_check lets through is not then blocked by
        safe_write under some rule."""
        return go_ahead_threshold_of(self.enforcement_settings()["rules"])

    def get_ignore_patterns(self) -> List[str]:
        """ignore_patterns: from the same sources, in the same order, as the enforcement rules and the go-ahead threshold
        (.headrace/enforcement.json first, otherwise the enforcement section of .headrace/rules.yaml). A string is split on
        commas (as for layer patterns), and non-string items in a list are dropped (see load_enforcement_config); the
        one read of enforcement_settings."""
        return list(self.enforcement_settings()["ignore_patterns"])
