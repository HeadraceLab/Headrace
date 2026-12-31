"""
Config normalize - the type validation of each section of a rules file

A section with the wrong format warns and falls back to defaults, so checkers never raise. The methods are those of
ConfigManager (config.py), which lists _ConfigNormalize among its bases, with the section keys they use and the class
attribute DEFAULT_CONFIG, which ConfigManager reaches through inheritance; the staticmethods call each other through
_ConfigNormalize (the r section's are in config_r).
"""

import copy
from typing import Any, Dict, List, Optional

from .config_enforcement import _is_positive_int, _is_score, normalize_forbidden_packages
from .config_r import normalize_r_config, normalize_r_section
from .config_override_bases import normalize_override_bases
from .config_layers import normalize_layers
from .config_lists import with_appended
from . import config_keys
from .config_keys import BUILT_IN_LAYERS, NULL_DROPPED_SECTIONS, SWITCH_SECTIONS, fallback, wrong

# The levels and the naming and size keys, from the table of keys (re-exported by config): macros and namespaces are
# read for C++ only, enum_cases for PHP only, variables for R only; SIZE_SOFT_KEYS pairs each optional soft threshold
# of size with the limit it must stay below
SEVERITIES = config_keys.LEVELS
NAMING_STYLE_KEYS = config_keys.NAMING_STYLE_KEYS
SIZE_KEYS = config_keys.SIZE_KEYS
SIZE_SOFT_KEYS = config_keys.SIZE_SOFT_KEYS
# What a message about a wrong value says applies instead, in the shared rules (config_keys.fallback words it for family
# rules); for size.max_nesting no number stands in, and a family's own limit still applies
NO_SHARED_NESTING = "no shared nesting limit is set (a family's own limit still applies)"
_DEFAULT, _DEFAULT_FALSE, _DEFAULT_PATTERNS = ("using the default value", "using the default value (false)",
                                               "using the default patterns")
# The key a custom pattern item holds its position under while the admission reads it (taken out there)
_PLACE = "\x00place"


def _holds_a_glob(text: str) -> bool:
    """Whether a scope item or an exemption pattern holds a glob: more than commas and blanks"""
    return bool(text.replace(",", "").strip())


# The warning of each switch of the scan section whose value is not true or false (the default, true, applies)
SCAN_SWITCH_WARNINGS = {
    "gitignore": "scan.gitignore should be true or false, using the default value (true)",
    "js_workspaces": "scan.js_workspaces should be true or false, using the default value (true)",
    "js_aliases": "scan.js_aliases should be true or false, using the default value (true)",
}
# scan.detect_by_files (the designer's answer 31), false by default: it enters the normalized section only when true,
# so the rules of a project without it read as before the key
DETECT_BY_FILES_WARNING = "scan.detect_by_files should be true or false, using the default value (false)"


class _ConfigNormalize:
    """ConfigManager's normalizing of the sections of a rules file (see config.ConfigManager)"""

    # The notes of the settings the loader did not read as written, in the order it met them (config_not_read; its own
    # list from the first note)
    not_read_notes: tuple = ()
    # The entries of import_roots and installed_names written twice (config_python_start), which rules check names
    python_start_twice = ()
    # The entries of size.overrides that the top-level list sets aside (config_overrides.set_aside_size_overrides)
    size_overrides_set_aside = None

    DEFAULT_CONFIG = {
        "layers": copy.deepcopy(list(BUILT_IN_LAYERS)),
        "naming": {
            "files": "snake_case",
            "classes": "PascalCase",
            "functions": "snake_case",
            "constants": "UPPER_SNAKE_CASE",
        },
        # no built-in limit: each family's own lies under the shared level (config_keys.size_default; design A)
        "size": {},
    }

    # ---------- Normalizing the sections of a rules file ----------
    # (a section with the wrong format warns and falls back to defaults, so checkers never raise)

    def _normalize_scan(self, data: Dict, path: str) -> Dict:
        """The scan section's three switches, gitignore, js_workspaces and js_aliases, each true by default"""
        from .config_not_read import loader_warning  # each warning is a note of the results too
        result = {"gitignore": True, "js_workspaces": True, "js_aliases": True}
        section = data.get("scan")
        if section is None:
            return result
        if not isinstance(section, dict):
            loader_warning(self, path, wrong("scan section should be a mapping, using the default values", "scan",
                                             section, right="a mapping of its keys"))
            self.defaulted_sections.add("scan")
            return result
        for name, warning in SCAN_SWITCH_WARNINGS.items():
            value = section.get(name)
            if value is not None and not isinstance(value, bool):
                loader_warning(self, path, wrong(warning, f"scan.{name}", value))
            elif value is not None:
                result[name] = value
        value = section.get("detect_by_files")
        if value is not None and not isinstance(value, bool):
            loader_warning(self, path, wrong(DETECT_BY_FILES_WARNING, "scan.detect_by_files", value))
        elif value:
            result["detect_by_files"] = True
        return result

    def _default_naming(self) -> Dict:
        """The shared naming in effect where the rules file writes none: the defaults of the language the reach of the
        shared rules follows (reach_language; the designer's answer of 2026-11-28, item 7)"""
        language = getattr(self, "reach_language", None) or self.language
        if language == "python":
            return copy.deepcopy(self.DEFAULT_CONFIG["naming"])
        from .checkers.naming import NamingChecker
        return NamingChecker.default_naming(language)

    def _normalize(self, data: Dict, path: str) -> Dict:
        """Type validation of each section. A mistake of one of config_not_read.REFUSAL_KINDS refuses the whole file
        (loader_warning), whatever is said below of the section or the key it stands in; for any other:
        - naming, size, duplication, test_presence, and unused_imports must be mappings; layers must be a list. A section of the wrong
          type warns and falls back to the built-in defaults;
        - A wrong value for a single key in a section drops only that key (back to its default); layers with the wrong
          format are skipped;
        - exemptions must be a list (otherwise no exemptions); an entry that is not a mapping, has no pattern, or has no
          reason (a non-empty string) is skipped;
        - scope must be a non-empty list of glob strings or one comma-separated string; any other value drops the key
          (no scope), or refuses the rules file while detection reads the scope; a wrong item refuses it too, but for
          an exclusion with a note (config_scope._refused_item);
        - forbidden_packages (top level, and in each layer) is a list of package names or a comma-separated string; a
          value of another type drops the key, and items that are not package names are dropped;
        - forbidden_patterns must be a mapping (otherwise no patterns); see _normalize_forbidden_patterns;
        - A section whose value is null counts as not written."""
        from .config_not_read import loader_warning, record  # each warning is a note of the results too
        config = dict(data)
        
        def warn(message: str):
            loader_warning(self, path, message)
        
        def default_section(name: str, expected: str):
            from .config_renamed import written_name  # an old section that stands in, named as written (q32 L2)
            written = written_name(data, name)
            warn(wrong(f"{written} section should be a {expected}, using the default values", name, data.get(written),
                       (written,), f"a {expected} of its keys"))
            self.defaulted_sections.add(name)
        
        for name in NULL_DROPPED_SECTIONS:
            if name in config and config[name] is None:
                del config[name]
        
        # The sections of the checks, then the lists and patterns; the top-level overrides list after size (answer 41)
        from .config_overrides import normalize_overrides, set_aside_note, set_aside_size_overrides
        set_aside = set_aside_size_overrides(config)  # the fact, kept once; its note (the designer's 1e: no list too)
        if set_aside:
            self.size_overrides_set_aside = set_aside
            record(self, path, set_aside_note(set_aside))
        config = self._normalize_check_sections(config, warn, default_section)
        normalize_overrides(config, warn)
        config = self._normalize_list_sections(config, warn, default_section)
        # The scan section, normalized once by get_scan_config (its warnings are not logged twice)
        config["scan"] = self.get_scan_config()
        return config

    def _normalize_check_sections(self, config: Dict, warn, default_section) -> Dict:
        """_normalize's sections of the checks (naming, size, the switches of duplication, test_presence and
        unused_imports, layers), each replaced by its normalized value or its default"""
        if "naming" in config:
            if isinstance(config["naming"], dict):
                config["naming"] = with_appended("naming", config["naming"], lambda values: self._normalize_naming(
                    values, warn), warn, shared=True)  # the shared refusal of the form (config_lists)
            else:
                default_section("naming", "mapping")
                config["naming"] = self._default_naming()
        if "size" in config:
            if isinstance(config["size"], dict):
                config["size"] = self._normalize_size(config["size"], warn)
            else:
                default_section("size", "mapping")
                config["size"] = copy.deepcopy(self.DEFAULT_CONFIG["size"])
        for name in SWITCH_SECTIONS:
            if name in config:
                if isinstance(config[name], dict):  # a list that takes the append form here: config_lists.appends
                    config[name] = with_appended(name, config[name], lambda values, name=name: self._normalize_switches(
                        name, values, warn), warn, shared=True)
                else:
                    default_section(name, "mapping")
                    config[name] = {}
        if "layers" in config:
            if isinstance(config["layers"], list):
                config["layers"] = self._normalize_layers(config["layers"], warn)
            else:
                default_section("layers", "list")
                config["layers"] = copy.deepcopy(self.DEFAULT_CONFIG["layers"])
        return config

    def _normalize_list_sections(self, config: Dict, warn, default_section) -> Dict:
        """_normalize's lists and patterns (exemptions, forbidden_packages, forbidden_patterns, r, scope), each replaced
        by its normalized value, its default, or dropped"""
        if "exemptions" in config:
            if isinstance(config["exemptions"], list):
                config["exemptions"] = self._normalize_exemptions(config["exemptions"], warn)
            else:
                default_section("exemptions", "list")
                config["exemptions"] = []
        if "forbidden_packages" in config:
            packages = normalize_forbidden_packages(config["forbidden_packages"], "", warn)
            if packages is None:
                del config["forbidden_packages"]
            else:
                config["forbidden_packages"] = packages
        from .config_python_start import normalize_python_start
        self.python_start_twice = normalize_python_start(config, warn, self.project_path)
        if "forbidden_patterns" in config:
            if isinstance(config["forbidden_patterns"], dict):
                config["forbidden_patterns"] = with_appended("forbidden_patterns", config["forbidden_patterns"],
                                                             lambda values: self._normalize_forbidden_patterns(
                                                                 values, warn), warn, shared=True)
            else:
                default_section("forbidden_patterns", "mapping")
                config["forbidden_patterns"] = {}
        normalize_r_config(config, warn, default_section)
        from .config_second_opinion import normalize_section
        normalize_section(config, warn, default_section, self.project_path)  # the second opinion (the designer's answer 40)
        if "scope" in config:
            from .config_scope import detection_reads_scope
            scope = self._normalize_scope(config["scope"], warn, lambda: detection_reads_scope(self))
            if scope is None:
                del config["scope"]
            else:
                config["scope"] = scope
        return config

    @staticmethod
    def _normalize_forbidden_patterns(section: Dict, warn) -> Dict:
        """forbidden_patterns: dangerous_calls is a boolean, ignore_names is a list of non-empty strings (names or
        globs; other items are dropped with a warning, null counts as not written), severity is error/warning/info, and
        custom is a list of patterns (see _normalize_custom_pattern); a key with an invalid value is dropped with a
        warning (back to its default), and so is an invalid custom pattern"""
        result = dict(section)
        if "dangerous_calls" in result and not isinstance(result["dangerous_calls"], bool):
            warn(wrong(f"forbidden_patterns.dangerous_calls should be true or false, {fallback(_DEFAULT_FALSE)}",
                       "forbidden_patterns.dangerous_calls", result["dangerous_calls"]))
            del result["dangerous_calls"]
        ignore_names = result.get("ignore_names")
        if ignore_names is None:
            result.pop("ignore_names", None)
        elif not isinstance(ignore_names, list):
            warn(wrong("forbidden_patterns.ignore_names should be a list of names or globs, ignored",
                       "forbidden_patterns.ignore_names", ignore_names))
            del result["ignore_names"]
        else:
            kept = [item for item in ignore_names if isinstance(item, str) and item.strip()]
            if len(kept) != len(ignore_names):
                warn("forbidden_patterns.ignore_names: items that are not non-empty strings ignored")
            result["ignore_names"] = kept
        if "severity" in result and result["severity"] not in SEVERITIES:
            warn(wrong(f"forbidden_patterns.severity should be {' / '.join(SEVERITIES)}, {fallback(_DEFAULT)}",
                       "forbidden_patterns.severity", result["severity"]))
            del result["severity"]
        custom = result.get("custom")
        if custom is None:
            result.pop("custom", None)
        elif not isinstance(custom, list):
            warn(wrong("forbidden_patterns.custom should be a list of patterns, ignored", "forbidden_patterns.custom",
                       custom, right="a list of patterns, each a mapping with id and regex"))
            del result["custom"]
        else:
            from .checkers.regex_probe import admit_custom_patterns
            items = (_ConfigNormalize._normalize_custom_pattern(i, entry, warn) for i, entry in enumerate(custom, 1))
            kept = [item for item in items if item is not None]
            # The one admission of a custom pattern (regex_probe.admit_custom_patterns, which ForbiddenPatternChecker
            # given its section directly calls too): the length cap, the compiler, the static reading, the refusal of
            # a regex that matches an empty line, then the probe; each refusal and each budget of the probe reached
            # is said as a warning of the rules file
            admitted = admit_custom_patterns([(item["id"], item["regex"], item, ("forbidden_patterns", "custom",
                                                                                   item.pop(_PLACE)))
                                              for item in kept], warn)
            result["custom"] = [item for _name, _compiled, item in admitted]
        return result

    @staticmethod
    def _normalize_custom_pattern(index: int, entry: Any, warn) -> Optional[Dict]:
        """One forbidden_patterns.custom item, or None (with a warning) when it is not a mapping or has no id or regex
        (non-empty strings; whether the regex may run is the one admission's, regex_probe.admit_custom_patterns, after
        every item is read); an invalid languages (a language
        name of PATTERN_LANGUAGES or a list of them), message (a non-empty string) or severity is dropped
        with a warning, back to its default (every language, no message, the section's severity)"""
        from .checkers.patterns import PATTERN_LANGUAGES
        place = ("forbidden_patterns", "custom", index - 1)
        if not isinstance(entry, dict):
            warn(wrong(f"forbidden_patterns.custom item {index} should be a mapping with id and regex, skipped",
                       "forbidden_patterns.custom[].id", entry, place, "a mapping with id and regex"))
            return None
        name = entry.get("id")
        if not isinstance(name, str) or not name.strip():
            warn(wrong(f"forbidden_patterns.custom item {index} is missing id (non-empty string), skipped",
                       "forbidden_patterns.custom[].id", name, place + ("id",)))
            return None
        name = name.strip()
        regex = entry.get("regex")
        if not isinstance(regex, str) or not regex:
            warn(wrong(f"forbidden_patterns.custom item '{name}' is missing regex (non-empty string), skipped",
                       "forbidden_patterns.custom[].regex", regex, place + ("regex",)))
            return None
        # The optional keys, each dropped with a warning when invalid
        item = _custom_pattern_options(entry, name, warn, PATTERN_LANGUAGES, place)
        item[_PLACE] = index - 1  # its position, for the admission's refusals (taken out there)
        return item

    _normalize_r = staticmethod(normalize_r_section)  # r (design section 10), see config_r

    @staticmethod
    def _normalize_exemptions(entries: List, warn) -> List[Dict]:
        """exemptions: each entry as config_exemptions.normalize_exemption reads it (pattern, reason and the optional
        checks); an entry it rejects is skipped with a warning"""
        from .config_exemptions import normalize_exemption
        items = (normalize_exemption(i, entry, warn) for i, entry in enumerate(entries, 1))
        return [item for item in items if item is not None]

    @staticmethod
    def _normalize_scope(scope: Any, warn, is_evidence=None) -> Optional[List[str]]:
        """scope: config_scope.normalize_scope (a module of its own since the designer's answer 36); is_evidence:
        whether detection reads it, where the loss of an exclusion does more than widen it, and a value wrong as a
        whole refuses"""
        from .config_scope import normalize_scope
        loses_evidence = None if is_evidence is None else lambda kept, lost: is_evidence()
        return normalize_scope(scope, warn, more_than_widens=loses_evidence, is_evidence=is_evidence)

    @staticmethod
    def _normalize_naming(naming: Dict, warn) -> Dict:
        """naming: the style keys (config_naming), then ignore and override_bases"""
        from .config_naming import normalize_naming_styles
        result = normalize_naming_styles(naming, warn)
        _ConfigNormalize._normalize_ignore("naming", result, warn)
        return normalize_override_bases(result, warn)

    @staticmethod
    def _normalize_ignore(name: str, result: Dict, warn) -> None:
        """naming.ignore / duplication.ignore (in place): a string or a list of strings; null counts as not written,
        non-string items of a list are dropped, and a value of any other type drops the key"""
        if "ignore" not in result:
            return
        ignore = result["ignore"]
        if ignore is None:
            del result["ignore"]
        elif isinstance(ignore, list):
            kept = [item for item in ignore if isinstance(item, str)]
            if len(kept) != len(ignore):
                warn(wrong(f"non-string items in {name}.ignore ignored", f"{name}.ignore", ignore))
            result["ignore"] = kept
        elif not isinstance(ignore, str):
            warn(wrong(f"{name}.ignore should be a string or a list of strings, ignored", f"{name}.ignore", ignore))
            del result["ignore"]

    @staticmethod
    def _normalize_size(size: Dict, warn) -> Dict:
        from .checkers.size import RANGE_PERCENT_BOUNDS, is_range_percent
        result = dict(size)
        for key in SIZE_KEYS:
            if key in result and not _is_positive_int(result[key]):
                warn(wrong(f"size.{key} should be a positive integer, "
                           + fallback(_DEFAULT),
                           f"size.{key}", result[key]))
                del result[key]
        for key in config_keys.SIZE_OPTIONAL_KEYS:  # no number can stand in: the check is not made (answer 24)
            if key in result and not _is_positive_int(result[key]):
                warn(wrong(f"size.{key} should be a positive integer, {fallback(NO_SHARED_NESTING)}", f"size.{key}",
                           result[key]))
                del result[key]
        if "range_percent" in result and not is_range_percent(result["range_percent"]):
            low, high = RANGE_PERCENT_BOUNDS
            warn(wrong(f"size.range_percent should be an integer from {low} to {high}, {fallback(_DEFAULT)}",
                       "size.range_percent", result["range_percent"]))
            del result["range_percent"]
        # A soft threshold is tested here only for being a positive integer: whether it lies below a limit is judged
        # once the family rules are read, against the limits in effect of the project's families, and that judgement
        # words a wrong value too (config_family.judge_shared_soft; the lead's ruling 1 after the third look)
        from .config_size import shared_soft
        for key, limit_key in SIZE_SOFT_KEYS:
            if key in result:
                shared_soft(result, key, limit_key)
        if "container_severity" in result and result["container_severity"] not in SEVERITIES:
            warn(wrong(f"size.container_severity should be {' / '.join(SEVERITIES)}, {fallback(_DEFAULT)}",
                       "size.container_severity", result["container_severity"]))
            del result["container_severity"]
        if "max_score" in result and not _is_score(result["max_score"]):
            warn(wrong("size.max_score should be an integer from 0 to 100, using the default value", "size.max_score",
                       result["max_score"]))
            del result["max_score"]
        from .config_size import SIZE_KINDS, normalize_size_overrides
        severity = result.get("severity")
        if isinstance(severity, dict):
            result["severity"] = _ConfigNormalize._normalize_size_severities(severity, warn)
        elif "severity" in result and severity not in SEVERITIES:
            warn(wrong(f"size.severity should be {' / '.join(SEVERITIES)}, or a mapping of {' / '.join(SIZE_KINDS)} "
                       f"to one of them, {fallback(_DEFAULT)}", "size.severity", severity))
            del result["severity"]
        return normalize_size_overrides(result, warn)

    @staticmethod
    def _normalize_size_severities(severity: Dict, warn) -> Dict:
        """size.severity as a mapping: a kind (file / function / class / nesting) with a level other than error / warning /
        info, and a key that is not a kind, are dropped with a warning; a kind left out is warning"""
        from .checkers.size import SIZE_KINDS
        from .config_own_keys import without_own_keys  # an own key is not read, nor said
        result = {}
        for kind, level in without_own_keys(severity).items():
            if kind not in SIZE_KINDS:
                warn(wrong(f"size.severity.{kind} is not a kind of size violation ({' / '.join(SIZE_KINDS)}), ignored",
                           "size.severity", level, ("size", "severity", kind),
                           f"a mapping of {' / '.join(SIZE_KINDS)} to error, warning or info"))
            elif level not in SEVERITIES:
                warn(wrong(f"size.severity.{kind} should be {' / '.join(SEVERITIES)}, {fallback(_DEFAULT)}",
                           "size.severity", level, ("size", "severity", kind), "error, warning or info"))
            else:
                result[kind] = level
        return result

    @staticmethod
    def _normalize_switches(name: str, section: Dict, warn) -> Dict:
        """duplication / test_presence / unused_imports / dependency_cycles: enabled, skip_common_names, and the layers
        and commits of dependency_cycles are booleans; severity is error/warning/info;
        duplication.ignore a string or a list of strings (_normalize_ignore), duplication.max_score an integer 0-100;
        test_presence.patterns a non-empty list of pattern templates (checkers.coverage.patterns_problem; its append
        form is taken out before, config_lists.with_appended)"""
        result = dict(section)
        # The true-or-false keys of the switch sections, as the table gives them. One this section holds hands its row
        # (wrong); one it does not hold (unused_imports.layers) has no row: it is said in main's words alone, beside
        # rules check's unknown-key line, and dropped (k1a1-1; the lead's ruling of 2026-12-22: main's outputs)
        for key in _SWITCH_NAMES:
            if key in result and not isinstance(result[key], bool):
                words = f"{name}.{key} should be true or false, {fallback(_DEFAULT)}"
                held = f"{name}.{key}" in config_keys.KEY_PATHS
                warn(wrong(words, f"{name}.{key}", result[key]) if held else words)
                del result[key]
        if "severity" in result and result["severity"] not in SEVERITIES:
            warn(wrong(f"{name}.severity should be {' / '.join(SEVERITIES)}, {fallback(_DEFAULT)}", f"{name}.severity",
                       result["severity"]))
            del result["severity"]
        if name == "duplication":
            _ConfigNormalize._normalize_ignore(name, result, warn)
            if "max_score" in result and not _is_score(result["max_score"]):
                warn(wrong("duplication.max_score should be an integer from 0 to 100, using the default value",
                           "duplication.max_score", result["max_score"]))
                del result["max_score"]
            content = result.pop("content", None)
            if content is not None and not isinstance(content, dict):
                warn(wrong("duplication.content should be a mapping, using the default values", "duplication.content",
                           content, right="a mapping of its keys"))
            elif content is not None:
                result["content"] = _ConfigNormalize._normalize_content(content, warn)
        if name == "test_presence" and "patterns" in result:
            from .checkers.coverage import patterns_problem
            if result["patterns"] is None:
                del result["patterns"]
            else:
                problem = patterns_problem(result["patterns"])
                if problem is not None:
                    warn(wrong(f"test_presence.patterns {problem}, {fallback(_DEFAULT_PATTERNS)}",
                               "test_presence.patterns", result["patterns"], problem=f"which {problem}"))
                    del result["patterns"]
        return result

    @staticmethod
    def _normalize_content(content: Dict, warn) -> Dict:
        """duplication.content (the duplicate body check, CONFIG section 5): enabled and include_tests are booleans,
        severity is error / warning / info, ignore as duplication.ignore (see _normalize_ignore), and min_lines,
        min_tokens and max_findings are positive integers; a wrong value drops the key (back to its default), and
        min_lines below CONTENT_MIN_LINES_FLOOR or min_tokens below CONTENT_MIN_TOKENS_FLOOR is raised to the floor
        (the scan records no shorter function)"""
        from .content_hash import CONTENT_MIN_LINES_FLOOR, CONTENT_MIN_TOKENS_FLOOR
        name = "duplication.content"
        result = dict(content)
        for key in ("enabled", "include_tests"):
            if key in result and not isinstance(result[key], bool):
                warn(wrong(f"{name}.{key} should be true or false, using the default value", f"{name}.{key}",
                           result[key]))
                del result[key]
        if "severity" in result and result["severity"] not in SEVERITIES:
            warn(wrong(f"{name}.severity should be {' / '.join(SEVERITIES)}, using the default value",
                       f"{name}.severity", result["severity"]))
            del result["severity"]
        for key in ("min_lines", "min_tokens", "max_findings"):
            if key in result and not _is_positive_int(result[key]):
                warn(wrong(f"{name}.{key} should be a positive integer, using the default value", f"{name}.{key}",
                           result[key]))
                del result[key]
        for key, floor in (("min_lines", CONTENT_MIN_LINES_FLOOR), ("min_tokens", CONTENT_MIN_TOKENS_FLOOR)):
            if key in result and result[key] < floor:
                warn(f"{name}.{key} below {floor} is raised to {floor}")
                result[key] = floor
        _ConfigNormalize._normalize_ignore(name, result, warn)
        return result

    _normalize_layers = staticmethod(normalize_layers)  # layers and their allowed_dependencies, see config_layers


# The true-or-false keys any switch section holds, in the order of the table (_normalize_switches)
_SWITCH_NAMES = tuple(dict.fromkeys(child for section in SWITCH_SECTIONS for child in config_keys.children(section)
                                    if config_keys.row(f"{section}.{child}").kind == "bool"))


def _custom_pattern_options(entry: Dict, name: str, warn, PATTERN_LANGUAGES, place: tuple) -> Dict:
    """_normalize_custom_pattern's item: the entry with its id stripped, and languages, message and severity kept
    when valid, dropped with a warning otherwise (place: the item's place in the file)"""
    key = "forbidden_patterns.custom[]"
    item = dict(entry, id=name)
    languages = entry.get("languages")
    if "languages" in entry:
        values = [languages] if isinstance(languages, str) else languages if isinstance(languages, list) else []
        kept = [value for value in values if value in PATTERN_LANGUAGES]
        if not kept or len(kept) != len(values):
            warn(wrong(f"forbidden_patterns.custom item '{name}': languages should be "
                       f"{' / '.join(PATTERN_LANGUAGES)} or a list of them, "
                       + ("every language applies" if not kept else "other values ignored"), f"{key}.languages",
                       languages, place + ("languages",),
                       f"a language of the patterns ({', '.join(PATTERN_LANGUAGES)}), or a list of them"))
        if kept:
            item["languages"] = kept
        else:
            del item["languages"]
    if "message" in entry and not (isinstance(entry["message"], str) and entry["message"].strip()):
        warn(wrong(f"forbidden_patterns.custom item '{name}': message should be a non-empty string, ignored",
                   f"{key}.message", entry["message"], place + ("message",)))
        del item["message"]
    elif "message" in entry:
        item["message"] = entry["message"].strip()
    if "severity" in entry and entry["severity"] not in SEVERITIES:
        warn(wrong(f"forbidden_patterns.custom item '{name}': severity should be {' / '.join(SEVERITIES)}, "
                   "using the section's severity", f"{key}.severity", entry["severity"], place + ("severity",)))
        del item["severity"]
    if "enabled" in entry and not isinstance(entry["enabled"], bool):  # an entry is switched on unless false
        warn(wrong(f"forbidden_patterns.custom item '{name}': enabled should be true or false, "
                   f"{fallback('the pattern stays switched on')}", f"{key}.enabled", entry["enabled"],
                   place + ("enabled",)))
        del item["enabled"]
    return item
