"""
Config keys instructions - the column instructions of the table of keys (config_keys, which re-exports every name):
whether the MCP instructions name a key, derived by one written rule from what main's sentences state of the key, its
kind and its direction (the designer's ruling Q9; the lead's step 2 under Q9, triage st-19). Moved out of config_keys
to make room for the rows of the top-level overrides list (the designer's answer 41). Imports nothing of Headrace.
"""

# Whether the MCP instructions name a key (the designer's ruling Q9: name the deviations, not the defaults): always
# (its value is stated in every summary; the weights, the cycles sentence and the range of the size limits where they
# fit, the pointer sent where they are not: CONFIG.md), if not default (stated when the value in effect is not the
# default; an r key only when R is a project language), never. The column is derived by one written rule (derived_instructions; the
# lead's step 2 under Q9, triage st-19), from what main's sentences state of the key, its kind and its direction
ALWAYS, IF_NOT_DEFAULT, NEVER = "always", "if not default", "never"
INSTRUCTIONS_VALUES = (ALWAYS, IF_NOT_DEFAULT, NEVER)
_OVERRIDE_KEYS = ("pattern", "max_file_lines", "max_function_lines", "max_class_methods", "max_nesting",
                  "warn_file_lines", "warn_function_lines", "severity", "container_severity", "range_percent")
# The naming style keys an entry of the top-level overrides list may hold (the designer's answer 41, ruling D5), stated
# by the instructions' line of naming overrides as the size keys are by the line of size overrides
_STYLE_KEYS = ("files", "classes", "functions", "constants", "macros", "namespaces", "enum_cases", "variables")
# What the summary's own sentences state of a key (the designer's priority 1, the entries the summary sent before Q9;
# mcp_sections, mcp_server._instruction_lines): its value in every summary (ALWAYS), or when the key is set
# (IF_NOT_DEFAULT). tests/test_mcp_deviations.py holds each to the text
STATED_BY_MAIN = {
    **dict.fromkeys(("layers", "layers[].name", "layers[].pattern", "layers[].forbidden_dependencies",
                     "size.max_file_lines", "size.max_function_lines", "size.max_class_methods",
                     "size.range_percent",
                     "duplication.max_score", "forbidden_patterns.dangerous_calls", "unused_imports.enabled",
                     "dependency_cycles.enabled", "dependency_cycles.severity", "enforcement.rules[].threshold"),
                    ALWAYS),
    **dict.fromkeys(("layers[].forbidden_packages", "size.warn_file_lines", "size.warn_function_lines",
                     "size.max_score", "size.overrides", *(f"size.overrides[].{name}" for name in _OVERRIDE_KEYS),
                     "overrides", *(f"overrides[].{name}" for name in _OVERRIDE_KEYS + _STYLE_KEYS),
                     "dependency_cycles.layers", "scope", "exemptions", "exemptions[].pattern", "exemptions[].checks",
                     "forbidden_packages", "languages",
                     *(f"r.{name}" for name in ("top_level", "targets_file", "implicit_globals", "side_effects",
                                                "read_only", "artifacts", "numbered_files", "entry_points",
                                                "require"))), IF_NOT_DEFAULT),
    # the two keys that name a second opinion, stated by its own sentence (mcp_deviations.OPINION; the designer's
    # answer 40, D3.6 and A3) once the rules name one
    **dict.fromkeys(("second_opinion.command", "second_opinion.required"), IF_NOT_DEFAULT),
    # the baseline file, named by the sentence of a usable baseline when it is not the default (the designer's answer 2
    # of 2026-12-12)
    "baseline.file": IF_NOT_DEFAULT,
}
# The direction of a key: what a value away from its default does to what an agent sees (Q9's priorities 2 to 4):
# the gate (whether or by which rules enforcement blocks), a switch (a check off or on, for every file or for the files
# or names it lists), a level (of a check's findings), a limit (a number that bounds a check), or other (a value that
# only adds findings a refusal shows, a name, pattern, style, reason or path, the format, how the scan reads the
# project). Every key not listed is other
GATE, SWITCH, LEVEL, LIMIT, OTHER = "gate", "switch", "level", "limit", "other"
DIRECTIONS = (GATE, SWITCH, LEVEL, LIMIT, OTHER)
# The kinds of value each direction can take
DIRECTION_KINDS = {GATE: ("bool", "list"), SWITCH: ("bool", "globs", "strings", "names"),
                   LEVEL: ("level", "level or kinds"),
                   LIMIT: ("positive int", "score", "threshold", "soft limit", "optional limit")}
_DIRECTION = {
    **dict.fromkeys(("enforcement.enabled", "enforcement.rules", "enforcement.rules[].blocking"), GATE),
    **dict.fromkeys(("naming.ignore", "naming.override_bases", "duplication.enabled", "duplication.ignore",
                     "duplication.content.enabled", "duplication.content.ignore", "test_presence.enabled",
                     "enforcement.ignore_patterns", "forbidden_patterns.ignore_names",
                     "forbidden_patterns.custom[].enabled", "r.file_targets", "r.closure_writes",
                     "dependency_cycles.commits"), SWITCH),
    **dict.fromkeys(("size.severity", "size.container_severity", "duplication.severity",
                     "duplication.content.severity", "test_presence.severity", "unused_imports.severity",
                     "forbidden_patterns.severity", "forbidden_patterns.custom[].severity"), LEVEL),
    **dict.fromkeys(("duplication.content.min_lines", "duplication.content.min_tokens",
                     "duplication.content.max_findings", "size.max_nesting"), LIMIT),
}


def direction(path: str) -> str:
    """The direction of a key (one of DIRECTIONS; other for a key _DIRECTION does not list)"""
    return _DIRECTION.get(path, OTHER)


def derived_instructions(path: str, kind: str) -> str:
    """The rule of the column instructions: what main's sentences state of the key (STATED_BY_MAIN); else a section
    or a key of a list entry is never (its keys, or its list, carry the column); else a key whose direction is the
    gate, a switch, a level or a limit, and whose kind is one that direction can take, is if not default; else never"""
    if path in STATED_BY_MAIN:
        return STATED_BY_MAIN[path]
    if kind == "mapping" or "[]" in path:
        return NEVER
    named = direction(path) != OTHER and kind in DIRECTION_KINDS[direction(path)]
    return IF_NOT_DEFAULT if named else NEVER
