"""
Config r - the r section of a rules file (design section 10): the R-specific checks, the side-effect rule and the
template requirements, off by default and switched on by the R templates

normalize_r_section gives the normalized section (the contract the templates are written against): every key of
R_DEFAULTS present, a wrong value warned once and turned off (its default), an unknown key warned and dropped.
r_settings gives the section as the checks read it: None without a section (no check runs, no note is given), else
every key with its value or its default.
"""
import copy
from numbers import Real
from typing import Any, Callable, Dict, List, Optional

from .config_keys import LEVELS as _SEVERITIES, fallback
from .config_own_keys import unknown_key, without_own_keys

# The shape and the defaults of the normalized r section: every check off
R_DEFAULTS = {
    "top_level": [],
    "targets_file": False,
    "implicit_globals": {"enabled": False, "severity": "warning", "nse_functions": []},
    "side_effects": [],
    "file_targets": False,
    "closure_writes": False,
    "read_only": [],
    "artifacts": None,
    "numbered_files": [],
    "entry_points": [],
    "require": {"renv_lock": False, "gitignored": []},
}


def r_settings(config: Optional[Dict]) -> Optional[Dict]:
    """The r section of a configuration with every key filled in (R_DEFAULTS), or None when it has none"""
    section = (config or {}).get("r")
    if not isinstance(section, dict):
        return None
    settings = copy.deepcopy(R_DEFAULTS)
    for key, value in section.items():
        if isinstance(settings.get(key), dict) and isinstance(value, dict):
            settings[key].update(value)
        elif key in settings:
            settings[key] = value
    return settings


_SCOPES = ("top_level", "anywhere")
_EXPECTED = {
    "top_level": "a list of {paths, max_ratio (0 to 1), min_statements}",
    "targets_file": "true or false", "file_targets": "true or false", "closure_writes": "true or false",
    "implicit_globals": "a mapping of enabled (true or false), severity (error / warning / info) and nse_functions "
                        "(a list of names)",
    "side_effects": "a list of {paths, scope (top_level or anywhere), calls}",
    "read_only": "a list of globs", "numbered_files": "a list of globs", "entry_points": "a list of paths",
    "artifacts": "a mapping of allowed (a list of globs) and suffixes",
    "require": "a mapping of renv_lock (true or false) and gitignored (a list of directories)",
}


class _Invalid(ValueError):
    """A value of the r section that is not of its key's shape"""


def _strings(value: Any, single: bool = True) -> List[str]:
    """A list of non-empty strings (a single string, when single, as a one-item list)"""
    if single and isinstance(value, str) and value.strip():
        return [value.strip()]
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise _Invalid()
    return [item.strip() for item in value]


def _flag(value: Any) -> bool:
    if not isinstance(value, bool):
        raise _Invalid()
    return value


def _mapping(value: Any, keys) -> Dict:
    value = without_own_keys(value)  # the project's own keys are not read (config_own_keys)
    if not isinstance(value, dict) or set(value) - set(keys):
        raise _Invalid()
    return value


def _top_level(value: Any) -> List[Dict]:
    if not isinstance(value, list):
        raise _Invalid()
    entries = []
    for item in value:
        item = _mapping(item, ("paths", "max_ratio", "min_statements"))
        ratio, least = item.get("max_ratio", 0.0), item.get("min_statements", 1)
        if not isinstance(ratio, Real) or isinstance(ratio, bool) or not 0 <= ratio <= 1 \
                or not isinstance(least, int) or isinstance(least, bool) or least < 1:
            raise _Invalid()
        entries.append({"paths": _strings(item.get("paths")), "max_ratio": float(ratio), "min_statements": least})
    return entries


def _implicit_globals(value: Any) -> Dict:
    value = _mapping(value, ("enabled", "severity", "nse_functions"))
    severity = value.get("severity", "warning")
    if severity not in _SEVERITIES:
        raise _Invalid()
    return {"enabled": _flag(value.get("enabled", False)), "severity": severity,
            "nse_functions": _strings(value.get("nse_functions", []))}


def _side_effects(value: Any) -> List[Dict]:
    if not isinstance(value, list):
        raise _Invalid()
    entries = []
    for item in value:
        item = _mapping(item, ("paths", "scope", "calls"))
        if item.get("scope", "anywhere") not in _SCOPES:
            raise _Invalid()
        calls = item.get("calls")
        entries.append({"paths": _strings(item.get("paths")), "scope": item.get("scope", "anywhere"),
                        "calls": None if calls is None else _strings(calls)})
    return entries


def _artifacts(value: Any) -> Dict:
    value = _mapping(value, ("allowed", "suffixes"))
    suffixes = value.get("suffixes")
    return {"allowed": _strings(value.get("allowed", [])),
            "suffixes": None if suffixes is None else _strings(suffixes)}


def _require(value: Any) -> Dict:
    value = _mapping(value, ("renv_lock", "gitignored"))
    return {"renv_lock": _flag(value.get("renv_lock", False)),
            "gitignored": _strings(value.get("gitignored", []))}


_READERS: Dict[str, Callable[[Any], Any]] = {
    "top_level": _top_level, "targets_file": _flag, "implicit_globals": _implicit_globals,
    "side_effects": _side_effects, "file_targets": _flag, "closure_writes": _flag, "read_only": _strings,
    "artifacts": _artifacts, "numbered_files": _strings, "entry_points": _strings, "require": _require,
}


def normalize_r_section(section: Dict, warn: Callable[[str], None]) -> Dict:
    """The normalized r section (see the module docstring): each key read by its reader, a key whose value is null
    keeps its default"""
    result = copy.deepcopy(R_DEFAULTS)
    for key, value in section.items():
        if key not in _READERS:
            if not unknown_key(key, _READERS):  # the project's own key (config_own_keys), never reported
                continue
            from .log import said_as  # an unknown key is a warning of rules check (D8)
            warn(said_as(f"r.{key} is not a key of the r section, ignored", "warning"))
            continue
        if value is None:
            continue
        try:
            result[key] = _READERS[key](value)
        except _Invalid:
            from .config_keys import wrong  # a wrong value turns the check off: config_not_read decides (line A1)
            warn(wrong(f"r.{key} should be {_EXPECTED[key]}, {fallback('turning it off')}", f"r.{key}", value,
                       right=_EXPECTED[key]))
    return result


class WrittenSection(dict):
    """A normalized section of the shared rules, a mapping, with in written the keys the rules file writes (valid or
    not; a null value keeps the default): the keys whose source is the rules file (designer's answer G2, review of D3,
    finding 6); an attribute, so that the mapping stays what it was"""

    def __init__(self, values: Dict, written: tuple = ()):
        super().__init__(values)
        self.written = written


def normalize_r_config(config: Dict, warn: Callable[[str], None], default_section) -> None:
    """The r section of a configuration in place (part of ConfigManager._normalize): a mapping is normalized
    (normalize_r_section), recording the keys written (WrittenSection); any other value warns (default_section) and is
    dropped, so no check of the section runs"""
    if "r" not in config:
        return
    if isinstance(config["r"], dict):
        written = tuple(key for key, value in config["r"].items() if key in _READERS and value is not None)
        config["r"] = WrittenSection(normalize_r_section(config["r"], warn), written)
    else:
        default_section("r", "mapping")
        del config["r"]
