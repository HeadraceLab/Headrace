"""The table of the rules file's keys, headrace.config_keys (rulings K1, K2 and K5 of step D0 of rules per language).

One row per key down to the leaf, the keys of list entries included: its path, the kind of its value, its default,
whether it is shared only or may be set per language (M5), the families it has an effect for, and the section of
CONFIG.md that documents it. The lists of keys the program used to write several times derive from it; the tests
here freeze those lists as they were on main eed2732d, so a derivation that changes one fails."""
import pytest

from headrace import config_keys
from headrace.config_keys import (ALL_FAMILIES, DETECTED, FAMILIES, INHERITED, KINDS, LANGUAGE, LEVELS, PER_LANGUAGE,
                                REQUIRED, ROWS, SECTION, SHARED, UNSET, Follows, children, row)

# The keys of section B.1 of the map (reports/map.md of R1), written out: the table holds these and no other
MAP_B1_PATHS = {
    "version",  # the format version of the rules file (the designer's reply of 2026-11-24, Q7)
    "layers", "layers[].name", "layers[].pattern", "layers[].forbidden_dependencies", "layers[].forbidden_packages",
    # the designer's answer 39 of 2026-11-27: one file of a layer may depend on one forbidden layer, with a reason
    "layers[].allowed_dependencies", "layers[].allowed_dependencies[].from", "layers[].allowed_dependencies[].to",
    "layers[].allowed_dependencies[].reason",
    "forbidden_packages",
    # added by the designer's answer 1 (a) of 2026-12-28 on row C07-5: what decides which file a Python import loads
    "import_roots", "installed_names",
    "naming", "naming.files", "naming.classes", "naming.functions", "naming.constants", "naming.macros",
    "naming.namespaces", "naming.enum_cases", "naming.variables", "naming.ignore", "naming.override_bases",
    "size", "size.max_file_lines", "size.max_function_lines", "size.max_class_methods", "size.warn_file_lines",
    "size.warn_function_lines", "size.severity", "size.container_severity", "size.overrides",
    "size.max_score",  # added by the design of the identities, section 4: the per-file cap for size findings
    "size.overrides[].pattern", "size.overrides[].reason", "size.overrides[].max_file_lines",
    "size.overrides[].max_function_lines", "size.overrides[].max_class_methods", "size.overrides[].warn_file_lines",
    "size.overrides[].warn_function_lines", "size.overrides[].severity", "size.overrides[].container_severity",
    "duplication", "duplication.enabled", "duplication.severity", "duplication.skip_common_names",
    "duplication.ignore", "duplication.max_score", "duplication.content", "duplication.content.enabled",
    "duplication.content.severity", "duplication.content.min_lines", "duplication.content.min_tokens",
    "duplication.content.max_findings", "duplication.content.include_tests", "duplication.content.ignore",
    "test_presence", "test_presence.enabled", "test_presence.severity", "test_presence.patterns",
    "unused_imports", "unused_imports.enabled", "unused_imports.severity",
    "forbidden_patterns", "forbidden_patterns.dangerous_calls", "forbidden_patterns.ignore_names",
    "forbidden_patterns.severity", "forbidden_patterns.custom", "forbidden_patterns.custom[].id",
    "forbidden_patterns.custom[].regex", "forbidden_patterns.custom[].languages", "forbidden_patterns.custom[].message",
    "forbidden_patterns.custom[].severity",
    "forbidden_patterns.custom[].enabled",  # added by step D1 (design 0.3, section 2.3): an entry switched off
    "scope", "exemptions", "exemptions[].pattern", "exemptions[].reason", "exemptions[].checks",
    "scan", "scan.gitignore", "language",
    "scan.js_workspaces",  # added by the JS/TS workspaces (the designer's ruling of 2026-11-25): the off switch
    "scan.js_aliases",  # added by the designer's answer 38 of 2026-11-27: the off switch of the JS/TS aliases
    "scan.detect_by_files",  # added by the designer's answer 31 of 2026-11-27: detection by own files
    "r", "r.top_level", "r.targets_file", "r.implicit_globals", "r.side_effects", "r.file_targets", "r.closure_writes",
    "r.read_only", "r.artifacts", "r.numbered_files", "r.entry_points", "r.require",
    "baseline", "baseline.enabled", "baseline.file",
    "enforcement", "enforcement.rules", "enforcement.enabled", "enforcement.ignore_patterns",
    # added by brief cfg of 2026-11-23 (item 1): the keys of a rule, and safe_write of .headrace/enforcement.json
    "enforcement.rules[].name", "enforcement.rules[].check_type", "enforcement.rules[].description",
    "enforcement.rules[].threshold", "enforcement.rules[].blocking", "enforcement.rules[].auto_fix",
    "safe_write", "safe_write.allow_extensions",
    "project",
    "languages",  # added by step D1 (ruling L3b): the family rules of the shared file
    # added by brief cycle of 2026-11-24: the dependency_cycle finding's switch, level and layer option
    "dependency_cycles", "dependency_cycles.enabled", "dependency_cycles.severity", "dependency_cycles.layers",
    # added by the designer's answer 22 of 2026-11-27: the switch of the commit-time check, per family
    "dependency_cycles.commits",
    # added by the designer's answer 41 of 2026-11-27: one per-path list for the size keys and the naming style keys
    "overrides", "overrides[].pattern", "overrides[].reason", "overrides[].max_file_lines",
    "overrides[].max_function_lines", "overrides[].max_class_methods", "overrides[].warn_file_lines",
    "overrides[].warn_function_lines", "overrides[].severity", "overrides[].container_severity", "overrides[].files",
    "overrides[].classes", "overrides[].functions", "overrides[].constants", "overrides[].macros",
    "overrides[].namespaces", "overrides[].enum_cases", "overrides[].variables",
    # added by the designer's answer 24 of 2026-11-27: the nesting limit, per language, and in an entry of each list
    "size.max_nesting", "size.overrides[].max_nesting", "overrides[].max_nesting",
    # added by design A of 2026-12-12 (the lead's ruling 4): the range above a size limit, per language, and in an
    # entry of each list
    "size.range_percent", "size.overrides[].range_percent", "overrides[].range_percent",
    # added by the designer's answer 40 of 2026-11-27: a second opinion, a check made by a program the rules name
    "second_opinion", "second_opinion.command", "second_opinion.required", "second_opinion.name",
    "second_opinion.files",
    # added by the designer's answer Q5 of 2026-11-30: what safe_write refuses beside what the argument list names
    "second_opinion.protect",
}


def test_the_table_holds_one_row_for_every_key_of_the_map():
    paths = [key.path for key in ROWS]
    assert len(paths) == len(set(paths))
    assert set(paths) == MAP_B1_PATHS


def test_every_row_has_its_columns():
    for key in ROWS:
        assert key.kind in KINDS, key.path
        assert key.scope in (SHARED, LANGUAGE), key.path
        assert set(key.families) <= set(FAMILIES), key.path
        assert key.doc.strip(), key.path
        assert key.loader in config_keys.LOADERS, key.path
        if "." in key.path:
            parent = key.path.rsplit(".", 1)[0].removesuffix("[]")
            assert row(parent).kind in ("mapping", "list"), key.path


def test_the_families_are_those_of_the_languages():
    assert FAMILIES == ("python", "js", "go", "jvm", "rust", "php", "csharp", "swift", "cpp", "r")
    assert ALL_FAMILIES == FAMILIES


def test_row_finds_a_key_and_names_a_missing_one():
    assert row("size.max_file_lines").default == 500
    with pytest.raises(KeyError):
        row("size.max_lines")


# ---------- K2: the lists of keys, as main eed2732d wrote them ----------

def test_the_top_level_keys_are_those_of_main():
    assert children("") == ("version", "layers", "naming", "size", "duplication", "test_presence", "unused_imports",
                            "dependency_cycles", "enforcement", "scope", "exemptions",
                            "overrides",  # added by the designer's answer 41, after exemptions
                            "project", "forbidden_packages",
                            "import_roots", "installed_names",  # row C07-5, after the other key of imports
                            "forbidden_patterns", "scan", "language", "r", "baseline", "languages",
                            "second_opinion")  # added by the designer's answer 40, at the table's end


def test_the_keys_of_each_section_are_those_of_main():
    assert children("naming") == ("files", "classes", "functions", "constants", "macros", "namespaces",
                                  "enum_cases", "variables", "ignore", "override_bases")
    assert children("size") == ("max_file_lines", "max_function_lines", "max_class_methods",
                                "max_nesting",  # answer 24
                                "warn_file_lines", "warn_function_lines",
                                "range_percent",  # design A
                                "severity", "container_severity",
                                "max_score", "overrides")
    assert children("duplication") == ("enabled", "severity", "skip_common_names", "ignore", "max_score", "content")
    assert children("duplication.content") == ("enabled", "severity", "min_lines", "min_tokens", "max_findings",
                                               "include_tests", "ignore")
    assert children("test_presence") == ("enabled", "severity", "patterns")
    assert children("unused_imports") == ("enabled", "severity")
    assert children("forbidden_patterns") == ("dangerous_calls", "ignore_names", "custom", "severity")
    assert children("scan") == ("gitignore", "js_workspaces", "js_aliases", "detect_by_files")
    assert children("baseline") == ("enabled", "file")
    assert children("enforcement") == ("rules", "enabled", "ignore_patterns")
    assert children("r") == ("top_level", "targets_file", "implicit_globals", "side_effects", "file_targets",
                             "closure_writes", "read_only", "artifacts", "numbered_files", "entry_points", "require")


def test_the_keys_of_each_list_entry_are_those_of_main():
    assert children("layers[]") == ("name", "pattern", "forbidden_dependencies", "forbidden_packages",
                                    "allowed_dependencies")  # allowed_dependencies: answer 39
    assert children("layers[].allowed_dependencies[]") == ("from", "to", "reason")
    assert children("forbidden_patterns.custom[]") == ("id", "regex", "languages", "message", "severity",
                                                        "enabled")  # enabled: added by step D1
    assert children("exemptions[]") == ("pattern", "reason", "checks")
    # added by the designer's answer 41: the size keys of size.overrides and the eight naming style keys (no name in
    # both groups)
    assert children("overrides[]") == ("pattern", "reason", "max_file_lines", "max_function_lines",
                                       "max_class_methods", "max_nesting", "warn_file_lines", "warn_function_lines",
                                       "range_percent", "severity",
                                       "container_severity", "files", "classes", "functions", "constants", "macros",
                                       "namespaces", "enum_cases", "variables")
    assert not set(children("size.overrides[]")[2:]) & set(config_keys.NAMING_STYLE_KEYS)
    assert children("size.overrides[]") == ("pattern", "reason", "max_file_lines", "max_function_lines",
                                            "max_class_methods", "max_nesting", "warn_file_lines",
                                            "warn_function_lines", "range_percent", "severity", "container_severity")


def test_the_derived_tuples_are_those_of_main():
    assert LEVELS == ("error", "warning", "info")
    assert config_keys.NAMING_STYLE_KEYS == ("files", "classes", "functions", "constants", "macros", "namespaces",
                                             "enum_cases", "variables")
    assert config_keys.SIZE_KEYS == ("max_file_lines", "max_function_lines", "max_class_methods")
    assert config_keys.SIZE_SOFT_KEYS == (("warn_file_lines", "max_file_lines"),
                                          ("warn_function_lines", "max_function_lines"))
    assert config_keys.DEFAULT_SIZE == {"max_file_lines": 500, "max_function_lines": 50, "max_class_methods": 20}
    assert config_keys.SWITCH_SECTIONS == ("duplication", "test_presence", "unused_imports", "dependency_cycles")
    assert set(config_keys.NULL_DROPPED_SECTIONS) == {"naming", "size", "duplication", "test_presence",
                                                      "unused_imports", "dependency_cycles", "layers", "scope", "exemptions",
                                                      "overrides",  # answer 41
                                                      "forbidden_packages", "forbidden_patterns", "r", "languages",
                                                      "import_roots", "installed_names",  # row C07-5
                                                      "second_opinion"}  # answer 40
    assert config_keys.LINTED_SECTIONS == ("naming", "size", "duplication", "test_presence", "unused_imports",
                                           "dependency_cycles", "forbidden_patterns", "scan", "baseline",
                                           "second_opinion")  # answer 40


# ---------- K5: shared only or per language, and the families ----------

# The table of M5 (rulings section 1): the keys that may be set per language, every other key is shared only
# and dependency_cycles, per language from the start (brief cycle, design section 3)
M5_PER_LANGUAGE_SECTIONS = ("naming", "test_presence", "unused_imports", "forbidden_patterns", "r", "dependency_cycles")
M5_PER_LANGUAGE_KEYS = ("size", "size.max_file_lines", "size.max_function_lines", "size.max_class_methods",
                        "size.max_nesting",  # answer 24: a limit of size, per language as every one
                        "size.range_percent",  # design A: the range above the limits, per language as they are
                        "size.warn_file_lines", "size.warn_function_lines", "size.severity", "size.container_severity",
                        "duplication", "duplication.enabled", "duplication.severity", "duplication.skip_common_names",
                        "duplication.ignore")


# The keys of those sections that are shared only: the layer option of the cycles (the designer's reply 5, Q1)
M5_SHARED_KEYS = ("dependency_cycles.layers",)


def _per_language_by_m5(path: str) -> bool:
    top = path.split(".")[0].removesuffix("[]")
    return (top in M5_PER_LANGUAGE_SECTIONS or path in M5_PER_LANGUAGE_KEYS) and path not in M5_SHARED_KEYS


def test_shared_only_or_per_language_is_the_table_of_m5():
    for key in ROWS:
        assert (key.scope == LANGUAGE) == _per_language_by_m5(key.path), key.path


# The families a key has an effect for, where that is not every family (read from the checkers; see the D0 report)
# methods per class: Python and the seven languages beyond it, off by default for them (the stream class-methods-check)
_CLASSES = ("python", "js", "jvm", "php", "csharp", "swift", "cpp")
SOME_FAMILIES = {
    "naming.constants": ("python", "js", "go", "jvm", "rust", "php", "csharp", "swift", "cpp"),
    "naming.macros": ("cpp",), "naming.namespaces": ("cpp",), "naming.enum_cases": ("php",),
    "naming.variables": ("r",), "naming.override_bases": ("python",),
    "size.max_class_methods": _CLASSES, "size.container_severity": ("python", "js", "jvm"),
    "size.overrides[].max_class_methods": _CLASSES, "size.overrides[].container_severity": ("python", "js", "jvm"),
    # the designer's answer 41: the keys of an entry of overrides have the families of the rows they copy
    "overrides[].max_class_methods": _CLASSES, "overrides[].container_severity": ("python", "js", "jvm"),
    "overrides[].constants": ("python", "js", "go", "jvm", "rust", "php", "csharp", "swift", "cpp"),
    "overrides[].macros": ("cpp",), "overrides[].namespaces": ("cpp",), "overrides[].enum_cases": ("php",),
    "overrides[].variables": ("r",),
    "duplication.skip_common_names": ("python", "js", "go", "jvm", "rust"),
    "unused_imports": ("python",), "unused_imports.enabled": ("python",), "unused_imports.severity": ("python",),
    "project": (), "scan.js_workspaces": ("js",), "scan.js_aliases": ("js",),
    "import_roots": ("python",), "installed_names": ("python",),
}


def test_the_families_column():
    for key in ROWS:
        if key.path in SOME_FAMILIES:
            assert key.families == SOME_FAMILIES[key.path], key.path
        elif key.path == "r" or key.path.startswith("r."):
            assert key.families == ("r",), key.path
        else:
            assert key.families == FAMILIES, key.path


def test_the_built_in_default_of_max_class_methods_per_family():
    """NS12 A: the seven languages beyond Python "not checked" (entry 4 of 2026-12-03); Python its value of the table
    of the families' values (design A); the three size limits are the only rows with family defaults, each read from
    that one table"""
    key = row("size.max_class_methods")
    assert key.default_for("python") == config_keys.FAMILY_SIZES["python"][2]
    assert key.default_for(None) == key.default == config_keys.NO_FAMILY_SIZES[2]
    assert [key.default_for(family) for family in _CLASSES[1:]] == [UNSET] * 6
    assert [path.path for path in ROWS if path.family_defaults] == ["size.max_file_lines", "size.max_function_lines",
                                                                     "size.max_class_methods"]
    for index, name in enumerate(("max_file_lines", "max_function_lines", "max_class_methods")):
        assert dict(row(f"size.{name}").family_defaults) == {
            family: values[index] for family, values in config_keys.FAMILY_SIZES.items() if values[index] is not None}


def test_the_marks_of_the_defaults():
    assert row("naming.functions").default is PER_LANGUAGE
    assert row("test_presence.patterns").default is PER_LANGUAGE
    assert row("layers[].name").default is REQUIRED
    assert row("size.warn_file_lines").default is UNSET
    assert row("size.overrides[].max_file_lines").default is INHERITED
    assert row("size").default is SECTION
    assert row("language").default is DETECTED
    assert row("duplication.content.enabled").default == Follows("duplication.enabled")
    assert repr(PER_LANGUAGE) == "per language"



def test_the_custom_pattern_docstring_names_the_languages_of_the_checker():
    """K6: the docstring of _normalize_custom_pattern listed four languages; the checker reads PATTERN_LANGUAGES"""
    from headrace.config_normalize import _ConfigNormalize
    text = " ".join(_ConfigNormalize._normalize_custom_pattern.__doc__.split())
    assert "python / javascript / typescript / go" not in text
    assert "a language name of PATTERN_LANGUAGES or a list of them" in text
