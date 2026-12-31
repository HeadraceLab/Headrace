"""
Config enforcement keys - a rule of the enforcement layer and the safe_write section, read key by key from the table
of keys (config_keys; brief cfg of 2026-11-23, items 1, 2, 3 and 5)

The principle the rules file follows: a setting that cannot be used never stops a check and never changes more than
itself; and for the gate, a mistake never loosens it (the decision of the designer of 2026-11-25). A rule that is no
mapping, or whose check_type cannot be used, cannot be applied at all and is left out (the default rules apply when
no rule is left); any other wrong key of a rule takes its fallback, and the rest of the rule applies: a name that
cannot be used is rule_<n> (its position), a blocking switch is blocking (the table's blocking_switch column), any
other key its default in the table. A safe_write section that is no mapping, or an allow_extensions that is no list,
adds no extension; an item that is no extension is left out. Each case is reported by the loader, and so by rules
check as an error, with what applies instead.

Imports only config_keys and utils (and visible, which depends on nothing, inside two functions: class E), so
config_enforcement can import it (inside its functions) without a cycle.
"""

import json
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Optional, Tuple

from .config_keys import REQUIRED, RULE_POSITION, children, row
from .repository_files import read_rules_file
from .utils import name_key, write_log

# The keys of a rule and the check types, from the table
RULE_KEYS = children("enforcement.rules[]")
CHECK_TYPES = row("enforcement.rules[].check_type").choices


def threshold_ok(value: Any) -> bool:
    """Valid values for the go-ahead threshold and enforcement rule thresholds: a number not less than 0 (booleans and
    NaN excluded); 0 blocks everything (config_enforcement.is_valid_threshold gives this one)"""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0


# The validation of each kind of value a rule holds, and the words a message says the value should be
VALIDATORS = {
    "text": (lambda value: isinstance(value, str) and bool(value), "a non-empty string"),
    "check type": (lambda value: isinstance(value, str) and value in CHECK_TYPES, " or ".join(CHECK_TYPES)),
    "string": (lambda value: isinstance(value, str), "a string"),
    "threshold": (threshold_ok, "a number not less than 0"),
    "bool": (lambda value: isinstance(value, bool), "true or false"),
}


def _default_words(value: Any) -> str:
    """A default as a message names it: (empty) for the empty string, true and false as JSON writes them"""
    if value == "" and isinstance(value, str):
        return "(empty)"
    return json.dumps(value) if isinstance(value, bool) else str(value)


def fallback_of(path: str) -> Any:
    """The value a wrong value of the key of path falls back to: blocking (true) for a blocking switch of the gate, the
    table's default otherwise (the decision of 2026-11-25: a mistake in a gate setting never loosens the gate)"""
    key = row(path)
    return True if key.blocking_switch else key.default


def position_name(position: int) -> str:
    """The name a rule whose name cannot be used takes: rule_ and its position in the list (the table's RULE_POSITION)"""
    return f"rule_{position}"


def name_problem(entry: Dict) -> Optional[str]:
    """Why the name of a rule cannot be used (missing, or no non-empty string); None when it can"""
    name = entry.get("name")
    if name is None:
        return "missing name (non-empty string)"
    return None if isinstance(name, str) and name else "name should be a non-empty string"


def required_problem(entry: Any) -> Optional[str]:
    """Why a rule cannot be applied at all (it is no mapping, its check_type cannot be used); None otherwise"""
    if not isinstance(entry, dict):
        return "should be a mapping"
    check_type = entry.get("check_type")
    if check_type is None:
        return "missing check_type (string)"
    if not isinstance(check_type, str):
        return f"check_type should be {' or '.join(CHECK_TYPES)}"
    if check_type not in CHECK_TYPES:
        return f"check_type '{check_type}' is none of {', '.join(CHECK_TYPES)}"
    return None


def rule_label(index: int, entry: Any) -> str:
    """How every message names a rule: its position, and its name when it has one (rule 2 'strict', rule 3)"""
    name = entry.get("name") if isinstance(entry, dict) else None
    from .visible import shown_value  # class E: a value as written, one escape (visible) where it is printed
    return f"rule {index} {shown_value(name)}" if isinstance(name, str) and name else f"rule {index}"


# The keys of a rule that fall back to a value of the table (not the name, which falls back to the rule's position)
_FALLING_BACK = tuple(name for name in RULE_KEYS if row(f"enforcement.rules[].{name}").default is not REQUIRED
                      and row(f"enforcement.rules[].{name}").default is not RULE_POSITION)


def optional_problem(entry: Dict) -> Optional[str]:
    """The first key of a rule (in the order of the table) that falls back to a value of the table and has a wrong
    value, as "<key> should be <words>"; None when there is none"""
    for name in _FALLING_BACK:
        key = row(f"enforcement.rules[].{name}")
        if name in entry and not VALIDATORS[key.kind][0](entry[name]):
            return f"{name} should be {VALIDATORS[key.kind][1]}"
    return None


# The default enforcement rules, which apply when no rule of the configuration can be used (EnforcementLayer.DEFAULT_RULES
# is built from them; config_deviations compares the rules in effect with them)
DEFAULT_RULE_ENTRIES = (
    {"name": "pre_write_check", "description": "check code quality before writing", "check_type": "pre-write",
     "threshold": 60, "blocking": True},
    {"name": "post_write_verify", "description": "verify code quality after writing", "check_type": "post-write",
     "threshold": 80, "blocking": False},
    {"name": "critical_violations", "description": "block high-risk code", "check_type": "pre-write",
     "threshold": 100, "blocking": True},
)


def normalized_rule(entry: Any, where: str, position: int = 0) -> Tuple[Optional[Dict], List[str]]:
    """A rule as the enforcement layer applies it, and the messages about it (where names it, "rule 2 'strict'"): None
    when it cannot be applied (required_problem); otherwise the rule is kept, each wrong key at its fallback with one
    message per wrong key: a name that cannot be used is position_name(position), every other key takes
    fallback_of (blocking for a blocking switch, the table's default otherwise)"""
    from .config_keys import wrong  # each message hands its key, value and place (config_not_read decides; line A1)
    place = ("enforcement", "rules", position - 1)
    problem = required_problem(entry)
    if problem is not None:
        return None, [wrong(f"{where} is invalid ({problem}), skipped", "enforcement.rules[].check_type",
                            entry.get("check_type") if isinstance(entry, dict) else entry,
                            place + ("check_type",) * isinstance(entry, dict),
                            f"a mapping whose check_type is {' or '.join(CHECK_TYPES)}", problem)]
    rule, messages = dict(entry), []
    problem = name_problem(rule)
    if problem is not None:
        rule["name"] = position_name(position)
        messages.append(wrong(f"{where}: {problem}, using the name {rule['name']}", "enforcement.rules[].name",
                              entry.get("name"), place + ("name",)))
    for name in _FALLING_BACK:
        key = row(f"enforcement.rules[].{name}")
        if name not in rule or VALIDATORS[key.kind][0](rule[name]):
            continue
        fallback = fallback_of(key.path)
        messages.append(wrong(f"{where}: {name} should be {VALIDATORS[key.kind][1]}, using the default "
                              f"{_default_words(fallback)}", key.path, rule[name], place + (name,),
                              VALIDATORS[key.kind][1]))
        if fallback == key.default and type(fallback) is type(key.default):
            del rule[name]  # absent, the key reads as its default (as the entries of main)
        else:
            rule[name] = fallback
    beyond = threshold_beyond_the_score(rule, where)
    return rule, messages + ([beyond] if beyond is not None else [])


def threshold_beyond_the_score(rule: Dict, where: str):
    """The loader's verdict of level warning on a rule whose threshold is above the cap of the risk score
    (core_findings.SCORE_CAP), which the score never reaches (ledger rows C03-8 and C05a-5; design K1, the lead's ruling
    of 2026-12-19: "a threshold above 100 gets a warning"; the designer's :82-83, such a value may be meant, so it is
    no refusal): for a blocking pre-write rule, that it never blocks by the score and only an error-level finding
    blocks; for any other, that the score never reaches it. None for a threshold at the cap or below. The rule is
    applied as written, and the words are said by rules check, no note of a result (log.Said: level warning, noted
    False); they carry no key, so the column on_wrong is never asked of them"""
    from .core_findings import SCORE_CAP
    from .log import said_as
    threshold = rule.get("threshold", row("enforcement.rules[].threshold").default)
    if not threshold_ok(threshold) or threshold <= SCORE_CAP:
        return None
    shown = _default_words(int(threshold) if isinstance(threshold, float) and threshold.is_integer() else threshold)
    head = f"{where}: threshold {shown} is above {SCORE_CAP}, the highest risk score, so "
    # blocking: the rule as read above, its blocking a boolean or absent (true), as config_enforcement.rule_blocking
    if rule.get("check_type") == "pre-write" and rule.get("blocking", True) is True:
        made = said_as(head + "it never blocks by the score: only an error-level finding blocks", "warning")
    else:
        made = said_as(head + "the score never reaches it", "warning")
    made.noted = False
    return made


def extension_key(entry: Any) -> Optional[str]:
    """An item of safe_write.allow_extensions as the write policy compares it (name_key form with the leading dot);
    None when it is no extension: not a string, empty or ".", or holding /, \\, : or a dot inside (.tar.gz)"""
    if not isinstance(entry, str):
        return None
    ext = name_key(entry.strip())
    ext = ext if ext.startswith(".") else "." + ext
    body = ext[1:]
    if body and body == body.strip(". ") and not any(ch in body for ch in "./\\:"):
        return ext
    return None


def _shown_item(entry: Any) -> str:
    from .visible import shown_value
    return shown_value(entry.strip() if isinstance(entry, str) else entry)


def load_safe_write(path, warn=None, files=None) -> FrozenSet[str]:
    """The extensions safe_write.allow_extensions of .headrace/enforcement.json (path) adds, as the write policy reads
    them (enforcement_policy._allowed_extensions), with a warning for each part that cannot be used: a safe_write that
    is no mapping or an allow_extensions that is no list adds none; an item that is no extension is left out. A file
    that cannot be read or parsed adds none, and the main read of the file says why; null counts as not written.
    warn takes each message (config_enforcement's deduplicating warning for rules check; the log by default); files:
    the rules files of the configuration that reads it (config_files.RulesFiles; the one reader asks its given)."""
    warn = warn or (lambda message: write_log(message, "warning"))
    try:
        config = json.loads(read_rules_file(path, files).decode("utf-8-sig"))  # as config_enforcement.read_config_text
    except (OSError, ValueError, RecursionError):  # RecursionError: JSON nested too deep
        return frozenset()
    section = config.get("safe_write") if isinstance(config, dict) else None

    def said(rest: str) -> None:  # the file by its name, and as rules check shows it (config_not_read.file_named)
        from .config_files import shown_as_given
        from .config_not_read import file_named
        warn(file_named(lambda name: f"enforcement layer configuration {name}: {rest}", Path(path).name,
                        shown_as_given(path, Path(path).parent.parent)))
    if section is not None and not isinstance(section, dict):
        said("safe_write should be a mapping, adding no extensions")
    entries = section.get("allow_extensions") if isinstance(section, dict) else None
    if entries is None:
        return frozenset()
    if not isinstance(entries, list):
        said("safe_write.allow_extensions should be a list of extensions, adding no extensions")
        return frozenset()
    dropped = [_shown_item(entry) for entry in entries if extension_key(entry) is None]
    if dropped:
        said(f"invalid safe_write.allow_extensions items ignored: {', '.join(dropped)}")
    return frozenset(extension_key(entry) for entry in entries if extension_key(entry) is not None)

