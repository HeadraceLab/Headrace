"""Headrace's own rules file, .headrace/rules.yaml, states facts about the repository and loosens nothing.

It holds the layers of src/headrace and nothing else: per layer a name, a pattern, the forbidden layers, and the two facts
about packages worth keeping (no layer of the package imports pickle, marshal or shelve, and only the scan imports
tree_sitter, an optional dependency). The one other section it may hold is `duplication` with `ignore` alone, listing
only the five per-language interface names below, each defined in at least two modules of the package and documented in
docs/API.md for at least two of the modules that define or re-export it. One more key states a fact: `scope`, the
directories of the repository's own code (SCOPE below: the package, the tests, the example script and the
maintainers' scripts), which leaves out the example projects under
examples/<template>/, projects of their own with their own rules files that tests/test_examples.py checks under those
rules. And Python's rules (`languages: python: size`) state the designer's early signal and nothing else:
`warn_file_lines: 900` (SIGNAL below), an info note on a Python file above 900 lines and within Python's limit, a
signal to look at the file (one range below Python's built-in limit of 1000, as 400 stood below 500 before the limits
went by language: the lead's ruling 7 of design A and his answer of 2026-12-12). The last key it may hold is
`overrides`, the recorded
exceptions to the size limits: each entry names one file exactly, has a `reason` that closes with the exceptions'
names and the review date, and sets `max_file_lines` or `max_function_lines` and nothing else, for at most MOST_FILES
files and MOST_PATTERNS patterns (the designer's limits of 2026-12-05). The limits bound the records, not the sizes:
a file over a limit with no entry is a finding that costs its file points and fails nothing by itself
(tests/test_self_check.py), and an entry is made only, and then always, when a different limit is set for a file. And
`exemptions` holds one entry and no other
(EXEMPTION below, the designer's answer of 2026-12-06, section 5): the test-file check, which goes by file name, is off
for every file of the repository's own code, with the reason, since the suite is organised by behaviour and
tests/test_self_modules_reached.py asks the question that fits it; the comment above the section closes with
its review date (an entry has no key for one). So naming, the size limits of every file no
entry names (Python's built-in limits, asked of the product: tests/_size_limits.py), duplicate detection, unused imports, forbidden
patterns, every other check of every file, the scan settings and enforcement keep the built-in defaults, and the layers
stay a stack: each layer of the package forbids every layer above it.

What the test of the exceptions does not hold: that the reason says what the file is (the independent look judges
that), that an entry's file exists (an entry may be made before its file exists), that the review date is at most six months
after the record (the file holds no date of the record), an upper bound of the limits, and nothing fails when a review
date has passed.

Which module sits in which layer is held too: LAYER_PATTERNS is a frozen copy of each layer's explicit pattern list
(every layer but the catch-all `languages`), so that moving a module into another layer, which could hide an import
that breaks the stack, needs an edit of this test as well as of .headrace/rules.yaml. A later cluster that adds a module
to a layer above the catch-all adds it in both places, with the reason in the commit message."""
import ast
import datetime
import re
from pathlib import Path

import yaml

from headrace.checkers.size import SizeChecker
from headrace.config import ConfigManager

from _size_limits import limit

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "src" / "headrace"
RULES = ROOT / ".headrace" / "rules.yaml"

# The per-language interface names that every recognizer or project model of a language defines under one name on
# purpose (ruling F1 of the self-compliance work); duplication.ignore may list these and no other name
INTERFACE_NAMES = ("takes_part_in_duplicates", "referenced_names", "reference_lines", "parse_manifest",
                   "split_import")

# The stack of the package, lowest first, and the two front ends above it, which do not import each other
STACK = ("foundation", "languages", "check_base", "scan", "checks", "engine", "api")
FRONT_ENDS = ("cli", "mcp")
OUTSIDE = ("tests", "example", "scripts")  # the tests may import anything, the example only the public API, and
# the scripts nothing (they run Headrace as a program)
CATCH_ALL = "src/headrace/**"
# The repository's own code: everything the self-check reads but the example projects of examples/<template>/
SCOPE = ["src/**", "tests/**", "examples/*.py", "scripts/*.py"]
# The early signal of the designer's Phase 1 (2026-12-05): an info note on a file above 900 lines, within the limit
# (the lead's ruling 7 of design A, 2026-12-12)
SIGNAL = {"warn_file_lines": 900}

# A frozen copy of each layer's explicit patterns, in the order of the rules file (every layer but the catch-all,
# whose pattern test_the_layers_are_a_stack holds). A file belongs to the first layer whose pattern matches it, so
# moving a module into another layer is an edit here as well as in .headrace/rules.yaml: a later cluster that adds a
# module to a layer above the catch-all adds it in both places and gives the reason in its commit message.
LAYER_PATTERNS = (
    ("tests", ("tests/**",)),
    ("example", ("examples/**",)),
    ("scripts", ("scripts/**",)),
    ("cli", ("src/headrace/cli.py", "src/headrace/cli_*.py", "src/headrace/hooks.py", "src/headrace/hooks_unreadable.py",
             "src/headrace/hooks_others.py", "src/headrace/__main__.py")),
    ("mcp", ("src/headrace/mcp_*.py", "src/headrace/tools/**")),
    ("api", (
        "src/headrace/__init__.py", "src/headrace/guard.py", "src/headrace/enforcement.py",
        "src/headrace/enforcement_policy.py", "src/headrace/enforcement_status.py",
        "src/headrace/guard_checks.py", "src/headrace/guard_analysis.py", "src/headrace/guard_sync.py",
        "src/headrace/git_state.py", "src/headrace/git_config.py",
        "src/headrace/team.py", "src/headrace/team_records.py", "src/headrace/benchmark.py"
    )),
    ("foundation", (
        "src/headrace/utils.py", "src/headrace/_version.py", "src/headrace/cache_keys.py", "src/headrace/cycle_search.py",
        "src/headrace/derived.py",  # the tokens in the key of a cached scan entry (K15 D2)
        "src/headrace/detected_by_files.py", "src/headrace/detected_languages.py", "src/headrace/detection.py",
        "src/headrace/gitignore.py",
        "src/headrace/gitignore_patterns.py", "src/headrace/gitignore_sets.py", "src/headrace/globs.py",
        "src/headrace/jvm_detection.py", "src/headrace/languages.py", "src/headrace/language_*.py", "src/headrace/log.py",
        "src/headrace/parse_isolation.py", "src/headrace/json_schema_subset.py",
        "src/headrace/prescreen.py", "src/headrace/project_paths.py", "src/headrace/project_place.py",
        "src/headrace/python_syntax.py",
        "src/headrace/project_roots.py",
        "src/headrace/repository_files.py", "src/headrace/result_notes.py", "src/headrace/safe_io.py", "src/headrace/source_walk.py", "src/headrace/source_walk_r.py",
        "src/headrace/source_links.py", "src/headrace/build_file_patterns.py",
        # repair line R-E: the one table of what may be built from a text, and the one reader of YAML
        "src/headrace/budgets.py", "src/headrace/yaml_reading.py",
        "src/headrace/host_programs.py",  # the one lookup of a program on the search path (R-B, 12-2)
        # the four questions a loader asks about files (the interface), and what a view takes from this machine
        # (design K1 line B, shape V: the foundation's readers ask them from line L1 on)
        "src/headrace/file_view.py", "src/headrace/host.py",
        "src/headrace/children.py",  # the one start, wait and end of a child process (K8 L1)
        "src/headrace/git_runs.py",  # the one runner of git, on children (K8, F2)
        "src/headrace/thread_mask.py",
        "src/headrace/unsearchable.py",
        "src/headrace/visible.py"
    )),
    ("check_base", (
        "src/headrace/checkers/base.py", "src/headrace/checkers/family_test_rules.py",
        "src/headrace/checkers/path_globs.py", "src/headrace/checkers/python_source.py",
        "src/headrace/checkers/js_source.py", "src/headrace/checkers/size.py",
        "src/headrace/checkers/nesting.py",  # a size measure (answer 24)
        "src/headrace/config_keys.py",
        "src/headrace/config_own_keys.py",  # whether a key of the table is unknown (unknown-keys, the designer's 7 (a))
        "src/headrace/config_keys_instructions.py",  # the column of the table, moved out of it (answer 41)
        "src/headrace/config_form.py",  # the shape of the append form, which the test-file check reads (answer 4.2)
        "src/headrace/config_r.py"
    )),
    ("checks", ("src/headrace/checkers/**",)),
    ("engine", (
        "src/headrace/core.py", "src/headrace/core_*.py", "src/headrace/checker.py", "src/headrace/config.py",
        "src/headrace/config_*.py", "src/headrace/baseline.py", "src/headrace/baseline_file.py", "src/headrace/skip_notes.py",
        "src/headrace/rule_ui.py",
        "src/headrace/rule_templates_*.py", "src/headrace/layer_graph_infer.py",
        "src/headrace/layer_graph_units.py",  # the candidate layers, moved out of layer_graph_infer (subproject-units)
        "src/headrace/layer_subprojects.py",
        "src/headrace/trend.py", "src/headrace/dep_graph.py"
    )),
    ("scan", (
        "src/headrace/scanner.py", "src/headrace/scanning.py", "src/headrace/scan_cache.py", "src/headrace/scan_links.py",
        "src/headrace/scan_entries/**",
        "src/headrace/python_scan.py", "src/headrace/js_scan.py", "src/headrace/ts_*.py",
        "src/headrace/tree_sitter_parser.py", "src/headrace/content_hash.py", "src/headrace/file_info.py",
        "src/headrace/project_map.py", "src/headrace/resolution.py", "src/headrace/sync.py", "src/headrace/sync_graph.py",
        "src/headrace/go_symbols.py", "src/headrace/jvm_packages.py", "src/headrace/incremental.py",
        "src/headrace/parallel.py", "src/headrace/graph_json.py", "src/headrace/graph_json_format.py",
        "src/headrace/graph_json_schema.py", "src/headrace/graph_validate.py", "src/headrace/visualization.py",
        "src/headrace/subprojects.py", "src/headrace/rust_cycles.py"
    )),
)

NOWHERE = {"pickle", "marshal", "shelve"}  # no layer of the package imports these
SCAN_ONLY = {"tree_sitter"}  # an optional dependency: only the scan imports it
LAYER_KEYS = {"name", "pattern", "forbidden_dependencies", "forbidden_packages"}
# A recorded exception to the size limits (the top-level `overrides`): the keys an entry may hold, the two limits it
# may set, how its reason closes, and the designer's limits of 2026-12-05 (an exception of a file's line count for at
# most five files at a time, one of another limit by path for at most three patterns)
EXCEPTION_LIMITS = {"max_file_lines", "max_function_lines"}
EXCEPTION_KEYS = {"pattern", "reason"} | EXCEPTION_LIMITS
REVIEW = re.compile(r"; exceptions? E-[12](?: and E-[12])?, to be reviewed by (\d{4}-\d{2}-\d{2})$")
MOST_FILES = 5
MOST_PATTERNS = 3
# The one exemption (the designer's answer of 2026-12-06, section 5: "the product's check is switched off for Headrace's
# own tree in .headrace/rules.yaml, with a reason that says why (the suite is organised by behaviour, and the
# reachability test asks the question that fits it)"). The reason names the test, REACHED, so that it points at it
REACHED = "tests/test_self_modules_reached.py"
EXEMPTION = {"pattern": "**", "checks": ["test_presence"],
             "reason": "the suite is organised by behaviour, and the reachability test asks the question that fits it "
                       f"({REACHED}); looked at again by 2027-06-06"}
# The designer's answers of 2026-12-07: his point 5 ("The date 'looked at again by 2027-06-06' is added, as the
# independent look asked, as the size exceptions carry theirs"), so the date is the reason's, not a comment's. (His
# 1d and 8b were about the entries of guard.py and rule_ui.py, which design A's values made needless: removed by the
# lead's ruling 7 of 2026-12-12, with their tests)

def _rules() -> dict:
    data = yaml.safe_load(RULES.read_text(encoding="utf-8"))
    assert isinstance(data, dict), "the rules file is not a mapping"
    return data


def _layers() -> dict:
    layers = _rules()["layers"]
    names = [layer["name"] for layer in layers]
    assert len(names) == len(set(names)), names
    return {layer["name"]: layer for layer in layers}


def test_the_rules_file_holds_only_layers_and_the_ignored_interface_names():
    data = _rules()
    assert "layers" in data
    assert set(data) <= {"layers", "duplication", "scope", "languages", "exemptions", "overrides"}, sorted(data)
    assert data.get("scope") == SCOPE
    assert data.get("languages") == {"python": {"size": SIGNAL}}  # Python's signal (the lead's answer of 2026-12-12)
    if "duplication" in data:
        assert isinstance(data["duplication"], dict) and set(data["duplication"]) == {"ignore"}, data["duplication"]
        ignored = data["duplication"]["ignore"]
        assert isinstance(ignored, list) and all(isinstance(name, str) for name in ignored), ignored
        assert len(ignored) == len(set(ignored)), ignored
        assert set(ignored) <= set(INTERFACE_NAMES), sorted(set(ignored) - set(INTERFACE_NAMES))
    for name, layer in _layers().items():
        assert set(layer) <= LAYER_KEYS, (name, sorted(set(layer) - LAYER_KEYS))


def test_each_recorded_exception_names_one_file_sets_the_two_limits_only_and_closes_with_its_names_and_a_date():
    # Whether a reason says what the file is (and not that it is big) is for the independent look to judge, not a test
    entries = _rules().get("overrides", [])
    assert isinstance(entries, list) and all(isinstance(entry, dict) for entry in entries), entries
    patterns = [entry.get("pattern") for entry in entries]
    assert len(patterns) == len(set(patterns)), patterns
    for entry in entries:
        pattern, reason = entry.get("pattern"), entry.get("reason")
        assert set(entry) <= EXCEPTION_KEYS and set(entry) & EXCEPTION_LIMITS, (pattern, sorted(entry))
        # one file exactly: a path of the scope with no character a glob reads
        assert isinstance(pattern, str) and re.fullmatch(r"(?:src|tests|scripts|examples)/[A-Za-z0-9_/.-]+\.py",
                                                         pattern), pattern
        closing = REVIEW.search(reason) if isinstance(reason, str) else None
        assert closing is not None, (pattern, reason)
        datetime.date.fromisoformat(closing.group(1))
        assert reason[:closing.start()].strip(), (pattern, "the reason has words of its own before it closes")
        assert ("E-1" in closing.group(0)) == ("max_file_lines" in entry), (pattern, reason)
        assert ("E-2" in closing.group(0)) == ("max_function_lines" in entry), (pattern, reason)
    assert sum("max_file_lines" in entry for entry in entries) <= MOST_FILES
    assert sum("max_function_lines" in entry for entry in entries) <= MOST_PATTERNS


def test_the_one_exemption_switches_the_test_file_check_off_for_every_file_with_its_reason():
    # One entry and no other: no file is exempt from another check, and no file from every check
    assert _rules().get("exemptions") == [EXEMPTION]
    # The test the reason points at is there and asks its question of the real tree
    tree = ast.parse((ROOT / REACHED).read_text(encoding="utf-8"))
    assert "test_every_module_of_the_package_is_reached_from_a_module_a_test_file_imports" in {
        node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
    # Its review date closes its reason, as the overrides' reasons close with theirs (his point 5), and is said in one
    # place: the comment above the section holds no date of its own
    looked_at = re.search(r"; looked at again by (\d{4}-\d{2}-\d{2})$", EXEMPTION["reason"])
    datetime.date.fromisoformat(looked_at.group(1))
    comment = RULES.read_text(encoding="utf-8").split("\nexemptions:\n")[0].rsplit("\n\n", 1)[-1]
    assert "looked at again" not in comment.lower(), comment


def _entry(pattern: str) -> dict:
    [entry] = [entry for entry in _rules().get("overrides", []) if entry.get("pattern") == pattern]
    return entry


def test_the_forbidden_packages_state_the_two_facts_and_nothing_else():
    for name, layer in _layers().items():
        packages = layer.get("forbidden_packages", [])
        assert len(packages) == len(set(packages)), (name, packages)
        expected = set() if name in OUTSIDE else NOWHERE if name == "scan" else NOWHERE | SCAN_ONLY
        assert set(packages) == expected, name


def _module_level_definitions(name: str) -> list:
    """The modules of the package that define name at module level, as a function or a class"""
    found = []
    for path in sorted(PACKAGE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name
               for node in tree.body):
            found.append(path.relative_to(PACKAGE).as_posix())
    return found


def _module_level_imports(name: str) -> list:
    """The modules of the package that import name at module level under the same name (callers and re-exports)"""
    found = []
    for path in sorted(PACKAGE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if any(isinstance(node, ast.ImportFrom) and any(alias.name == name and alias.asname in (None, name)
                                                        for alias in node.names) for node in tree.body):
            found.append(path.relative_to(PACKAGE).as_posix())
    return found


def _documented_for(name: str, modules) -> list:
    """The modules whose paragraph in docs/API.md (one that names `headrace.<module>` or imports from it) gives name"""
    paragraphs = re.split(r"\n\s*\n", (ROOT / "docs" / "API.md").read_text(encoding="utf-8"))
    found = []
    for module in modules:
        dotted = module[:-len(".py")].replace("/", ".")
        if any(re.search(rf"\b{re.escape(name)}\b", paragraph)
               and (f"`headrace.{dotted}`" in paragraph or f"from headrace.{dotted} import" in paragraph)
               for paragraph in paragraphs):
            found.append(module)
    return found


def test_each_interface_name_is_defined_in_several_modules_and_documented():
    """Holds for every name the rules file may ignore, so that each name it does ignore is a true interface name: it
    is defined in at least two modules, and docs/API.md documents it for at least two of the modules that define or
    re-export it"""
    ignored = _rules().get("duplication", {}).get("ignore", [])
    for name in set(INTERFACE_NAMES) | set(ignored):
        defined = _module_level_definitions(name)
        assert len(defined) >= 2, name
        assert len(_documented_for(name, defined + _module_level_imports(name))) >= 2, name


def test_the_rules_file_keeps_every_default(tmp_path):
    ours = ConfigManager(ROOT)
    default = ConfigManager(tmp_path)
    assert ours.rules_source == ".headrace/rules.yaml"
    assert default.rules_source == "built-in defaults"
    # Size: the shared `size` section is not written, and loading keeps the recorded exceptions' limits under `size` as
    # `overrides` and writes no other key there, so a file no entry names is held to the built-in limits; Python's
    # rules hold the signal alone
    size = ours.get_size_config()
    assert {key: value for key, value in size.items() if key != "overrides"} == {}
    assert ours.rules_for_language("python")["size"] == {**size, **SIGNAL}
    limits = ("max_file_lines", "max_function_lines", "max_class_methods")
    assert ([getattr(SizeChecker(size, "python"), name) for name in limits]
            == [getattr(SizeChecker(default.get_size_config(), "python"), name) for name in limits]
            == [limit("python", name) for name in limits])  # the repository's code is Python
    assert SizeChecker({**size, **SIGNAL}, "python").warn_file_lines == SIGNAL["warn_file_lines"]
    for read in ("get_naming_config", "get_scan_config",
                 "get_enforcement_config", "get_go_ahead_threshold", "get_ignore_patterns"):
        assert getattr(ours, read)() == getattr(default, read)(), read
    # The one exemption is read as the file writes it, and the defaults exempt no file
    assert ours.get_exemptions() == [EXEMPTION] and default.get_exemptions() == []
    assert ours.get_scope() == SCOPE and default.get_scope() is None
    # The sections the reads above do not cover are read by the checkers from the loaded file (the scan section, which
    # loading fills in, is compared above)
    for section in ("naming", "size", "duplication", "test_presence", "unused_imports", "forbidden_patterns",
                    "exemptions", "r", "baseline", "enforcement"):
        assert (section not in ours.config or section == "duplication" and set(ours.config[section]) == {"ignore"}
                or section == "size" and set(ours.config[section]) - {"overrides"} == set()
                or section == "exemptions" and ours.config[section] == [EXEMPTION]), section
    assert not (ROOT / ".headrace" / "enforcement.json").exists()


def test_the_layers_are_a_stack():
    layers = _layers()
    assert set(layers) == set(STACK) | set(FRONT_ENDS) | set(OUTSIDE)
    for position, name in enumerate(STACK):
        above = set(STACK[position + 1:]) | set(FRONT_ENDS) | set(OUTSIDE)
        assert set(layers[name]["forbidden_dependencies"]) == above, name
    assert set(layers["cli"]["forbidden_dependencies"]) == {"tests", "example", "scripts", "mcp"}
    assert set(layers["mcp"]["forbidden_dependencies"]) == {"tests", "example", "scripts", "cli"}
    assert set(layers["scripts"]["forbidden_dependencies"]) == set(layers) - {"scripts"}
    assert layers["tests"]["forbidden_dependencies"] == []
    assert set(layers["example"]["forbidden_dependencies"]) == set(layers) - {"example", "api"}
    for name, layer in layers.items():
        assert len(layer["forbidden_dependencies"]) == len(set(layer["forbidden_dependencies"])), name
    # The last layer takes every module of the package no earlier layer names, so a new module is placed on purpose
    last = _rules()["layers"][-1]
    assert (last["name"], last["pattern"]) == ("languages", CATCH_ALL)


def test_each_layer_holds_its_frozen_patterns():
    """Moving a module into another layer could hide an import that breaks the stack; the frozen copy makes the move a
    visible edit of this test as well as of the rules file"""
    patterns = [(layer["name"], tuple([layer["pattern"]] if isinstance(layer["pattern"], str) else layer["pattern"]))
                for layer in _rules()["layers"][:-1]]
    assert patterns == list(LAYER_PATTERNS)


def test_no_module_of_the_package_is_read_as_a_test_file():
    # Headrace's own rule (checkers.base.is_test_path) takes a file named like a test for test code, which escapes the
    # test-file check and the identical-body check; product code must not be named like one
    from headrace.checkers.base import is_test_path

    named_like_tests = [path.relative_to(ROOT).as_posix() for path in sorted(PACKAGE.rglob("*.py"))
                        if is_test_path(path.relative_to(ROOT).as_posix())]
    assert named_like_tests == []
