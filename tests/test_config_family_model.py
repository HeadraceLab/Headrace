"""The conformance test of the model (ruling L5 of step D1 of rules per language), generated from the table of keys:
for every key that family rules may hold and every family the table says it has an effect for, the key set in that
family's rules changes the result of a file of that family, and set in one family's rules it changes no file of
another family; every shared-only key set in family rules changes nothing and is reported. Each with both sources of
family rules, the languages section and the family files (step D2). One small file per family (_family_samples). A case that a small trial file cannot show is named in NAMED with its reason; the test
fails when a named case starts to change, so the list cannot go stale."""
import copy

import pytest
import yaml

from _family_samples import PROBE_FILES, probe_findings
from _family_samples import COPIES, LANGUAGES, R_DESCRIPTION, SAMPLES
from headrace import Headrace
from headrace.config_keys import FAMILIES, FAMILY_SECTIONS, ROWS, SHARED, children, family_keys, row


STYLES = ["snake_case", "PascalCase", "camelCase", "UPPER_SNAKE_CASE", "kebab-case"]
CUSTOM = {"id": "zz", "regex": "zzmarker"}
# The layers of the probes' two files (dependency_cycles.layers: the write closes a cycle between them)
PROBE_LAYERS = [{"name": f"{name}_{family}", "pattern": [f"cyc/{family}/**/*{name}*", f"cyc/{family}/**/*{name.title()}*"],
                 "forbidden_dependencies": []} for family in SAMPLES for name in ("alpha", "beta")]
# Per key: the shared rules the case starts from, and the values tried in family rules
CASES = {
    "naming.ignore": ({}, [["*"]]), "naming.override_bases": ({}, [["Base*"]]),
    "size.max_file_lines": ({}, [1]), "size.max_function_lines": ({}, [1]), "size.max_class_methods": ({}, [1]),
    "size.warn_file_lines": ({}, [1]), "size.warn_function_lines": ({}, [1]), "size.max_nesting": ({}, [1]),
    "size.severity": ({"size": {"max_file_lines": 1}}, ["error", "info"]),
    "size.container_severity": ({"size": {"max_function_lines": 1}}, ["error"]),
    # each sample one line over its own limit (an entry of overrides per file): range 0 makes every one a warning,
    # range 50 every one an info (design A)
    "size.range_percent": ({"overrides": [{"pattern": rel, "reason": "the sample", "max_file_lines":
                                           len(text.splitlines()) - 1} for _, rel, text in SAMPLES.values()]},
                           [0, 50]),
    "duplication.enabled": ({}, [False]), "duplication.severity": ({}, ["error"]),
    "duplication.skip_common_names": ({}, [False]), "duplication.ignore": ({}, [["*"]]),
    "test_presence.enabled": ({}, [False, True]),
    # an R file is checked for a test file only when test_presence.enabled: true is written (CONFIG section 6)
    "test_presence.severity": ({"test_presence": {"enabled": True}}, ["error"]),
    "test_presence.patterns": ({"test_presence": {"enabled": True}}, [["{stem}_zz.{ext}"]]),
    "unused_imports.enabled": ({}, [True]),
    "unused_imports.severity": ({"unused_imports": {"enabled": True}}, ["error"]),
    "dependency_cycles.enabled": ({}, [False]), "dependency_cycles.severity": ({}, ["warning", "info"]),
    "dependency_cycles.layers": ({"layers": PROBE_LAYERS}, [True]), "dependency_cycles.commits": ({}, [False]),
    "forbidden_patterns.dangerous_calls": ({}, [True]),
    "forbidden_patterns.ignore_names": ({"forbidden_patterns": {"dangerous_calls": True}}, [["*"]]),
    "forbidden_patterns.severity": ({"forbidden_patterns": {"custom": [CUSTOM]}}, ["error"]),
    "forbidden_patterns.custom": ({}, [[CUSTOM]]),
    "r.closure_writes": ({}, [True]), "r.implicit_globals": ({}, [{"enabled": True}]),
    "r.top_level": ({}, [[{"paths": ["**"], "max_ratio": 0}]]), "r.targets_file": ({}, [True]),
    "r.side_effects": ({}, [[{"paths": ["**"], "calls": ["eval"]}]]), "r.file_targets": ({}, [True]),
    "r.read_only": ({}, [["**"]]), "r.artifacts": ({}, [{"allowed": ["x/**"]}]), "r.numbered_files": ({}, [["**"]]),
    "r.entry_points": ({}, [["none.R"]]), "r.require": ({}, [{"renv_lock": True}]),
}
for _name in ("files", "classes", "functions", "constants", "macros", "namespaces", "enum_cases", "variables"):
    CASES[f"naming.{_name}"] = ({}, STYLES)
for _name, _value in (("id", "yy"), ("regex", "nomatch_zz"), ("languages", None), ("message", "m"),
                      ("severity", "error"), ("enabled", False)):
    CASES[f"forbidden_patterns.custom[].{_name}"] = ({"forbidden_patterns": {"custom": [CUSTOM]}}, [_value])

# The families whose function lengths need tree-sitter (the size keys about functions show only with it)
TREE_SITTER_LENGTHS = {"js", "go", "jvm", "rust", "php", "csharp", "swift", "cpp"}
FUNCTION_KEYS = {"size.max_function_lines", "size.warn_function_lines", "size.container_severity", "size.max_nesting"}
DUPLICATE_NOTE = ("a name declared twice needs the module or package layout of the family, which the small trial "
                  "files give only for Python, JavaScript and Go")
R_NOTE = ("the key reads the layout of an R project (targets, entry points, manifests), which a single file does not "
          "give")
COMMITS_NOTE = ("the key acts on a commit and on the changes since a revision (pre-commit, the hook, check --base), "
                "which a check of a file or of code about to be written does not make; the check of code about to "
                "be written keeps its finding (tests/test_cycle_commits_key.py shows the key per family)")
NAMED = {
    **{(key, family): DUPLICATE_NOTE
       for key in ("duplication.enabled", "duplication.severity", "duplication.ignore")
       for family in ("jvm", "rust", "php", "csharp", "swift", "cpp", "r")},
    **{("duplication.skip_common_names", family): DUPLICATE_NOTE for family in ("jvm", "rust")},
    **{(f"r.{name}", "r"): R_NOTE for name in ("top_level", "targets_file", "file_targets", "read_only", "artifacts",
                                               "numbered_files", "entry_points", "require")},
    **{(f"r.{name}", "r"): "the sample gives no such finding under the shared r section either (the R checks' own "
                           "tests show the key)" for name in ("implicit_globals", "closure_writes")},
    ("size.container_severity", "jvm"): "the sample of the family is Java, whose methods are leaves; a Kotlin function "
                                        "with a local function is a container",
    **{("dependency_cycles.commits", family): COMMITS_NOTE for family in FAMILIES},
    # the designer's answer 24: a limit is at least 1 and no sample nests a function two levels deep;
    # tests/test_max_nesting_check.py (each language) and test_max_nesting_config.py (a family's value) show the key
    **{("size.max_nesting", family): "no sample function is nested two levels deep" for family in FAMILIES},
    # methods per class of the seven languages beyond Python (the stream class-methods-check): no sample of theirs
    # declares a class of two functions; tests/test_class_methods_check.py shows the key per family and level
    **{("size.max_class_methods", family): "no sample of the family declares a class of two functions"
       for family in ("js", "jvm", "php", "csharp", "swift", "cpp")},
}


def _keys():
    """Every key family rules may hold, below its section (a section is per language when a key of it is)"""
    return [key.path for key in ROWS if "." in key.path and key.path.split(".")[0] in FAMILY_SECTIONS
            and key.scope != SHARED]


@pytest.fixture(scope="module")
def root(tmp_path_factory):
    base = tmp_path_factory.mktemp("families")
    for _, rel, text in SAMPLES.values():
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text, encoding="utf-8")
    for rel, text in [*COPIES.items(), R_DESCRIPTION, *PROBE_FILES.items()]:
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text, encoding="utf-8")
    (base / ".headrace").mkdir()
    return base


SOURCES = ("section", "file")


def _results(root, rules: dict, source: str = "section") -> dict:
    """The findings of each family's sample file under rules, the family rules (languages) written as the section
    or, source "file", as the family files rules.<family>.yaml"""
    for stale in (root / ".headrace").glob("rules.*.yaml"):
        stale.unlink()
    rules = copy.deepcopy(rules)
    for family, values in (rules.pop("languages", None) or {}).items() if source == "file" else ():
        (root / ".headrace" / f"rules.{family}.yaml").write_text(yaml.safe_dump(values, sort_keys=False),
                                                                encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    guard = Headrace(str(root), language=LANGUAGES, baseline=False)
    found = {}
    for family, (_, rel, _) in SAMPLES.items():
        result = guard.check_file(rel)
        found[family] = sorted((v.type, v.severity, v.message, v.suggestion or "", v.line or 0)
                               for v in result.violations)
    for family, probed in probe_findings(guard).items():
        found[family] += probed
    return found


def _nested(path: str, value) -> dict:
    """The family rules that set path to value (a key of a custom entry in the one entry of custom)"""
    if "custom[]." in path:
        return {"forbidden_patterns": {"custom": [{**CUSTOM, path.rsplit(".", 1)[1]: value}]}}
    section, name = path.split(".", 1)
    return {section: {name: copy.deepcopy(value)}}


def _with_family(base: dict, families, path: str, value) -> dict:
    rules = copy.deepcopy(base)
    rules["languages"] = {}
    for family in families:
        set_value = value
        if path.endswith("custom[].languages"):  # a language of another family
            set_value = ["python"] if family != "python" else ["go"]
        rules["languages"][family] = _nested(path, set_value)
    return rules


def _tree_sitter() -> bool:
    try:
        import tree_sitter  # noqa: F401
        return True
    except ImportError:
        return False


@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.parametrize("path", _keys())
def test_a_family_key_changes_its_family_s_files_and_no_other(root, path, source):
    base_rules, values = CASES[path]
    base = _results(root, base_rules)
    families = row(path).families
    changed = set()
    for value in values:
        found = _results(root, _with_family(base_rules, families, path, value), source)
        changed |= {family for family in families if found[family] != base[family]}
    named = {family for family in families if (path, family) in NAMED}
    expected = set(families) - named
    if path in FUNCTION_KEYS and not _tree_sitter():
        expected -= TREE_SITTER_LENGTHS
    assert changed == expected, (sorted(expected - changed), sorted(changed - expected))
    # Set for one family only, the key changes no file of another family
    one = sorted(changed or families)[0]
    for value in values:
        found = _results(root, _with_family(base_rules, [one], path, value), source)
        assert {family for family in SAMPLES if family != one and found[family] != base[family]} == set()


SHARED_IN_FAMILY_RULES = {
    "version": 1,  # the format version of the rules file (the designer's reply of 2026-11-24, Q7 a)
    "layers": [{"name": "all", "pattern": "**", "forbidden_dependencies": []}], "forbidden_packages": ["os"],
    "import_roots": ["."], "installed_names": ["redis"],
    "scope": ["nothing/**"], "exemptions": [{"pattern": "**", "reason": "r"}],
    "overrides": [{"pattern": "**", "max_file_lines": 1}],  # the designer's answer 41
    "scan": {"gitignore": False},
    "language": ["go"], "project": "x", "baseline": {"enabled": False}, "enforcement": {"enabled": False},
    "size.overrides": [{"pattern": "**", "max_file_lines": 1}], "size.max_score": 0, "duplication.max_score": 0,
    "duplication.content": {"enabled": True, "min_lines": 4},
    "dependency_cycles.layers": True,  # shared only (the designer's reply 5, Q1)
    # a second opinion is the shared rules' alone (the designer's answer 40): in a family's rules an error, ignored
    "second_opinion": {"command": ["tools/second-opinion"], "required": True},
}
# The sections among them, named as sections in the message: a key whose value holds keys, by the table's kind
# (tail-5 item 5 and the lead's ruling on N2 of its review)
SECTION_PATHS = {path for path in SHARED_IN_FAMILY_RULES if row(path).kind in ("mapping", "list", "family rules")}


def test_every_shared_only_key_reachable_in_family_rules_is_listed():
    top = {name for name in children("") if row(name).scope == SHARED and name != "languages"}
    inner = {f"{section}.{name}" for section in FAMILY_SECTIONS for name in children(section)
             if name not in family_keys(section)}
    assert set(SHARED_IN_FAMILY_RULES) == top | inner


@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.parametrize("path", sorted(SHARED_IN_FAMILY_RULES))
def test_a_shared_only_key_in_family_rules_is_a_refusal_whatever_its_value(root, path, source):
    """Not read in family rules: a refusal of the file that holds it, whatever its value (the designer's letter 3 (b) of
    2026-12-23, "(b) is the structural case"; nothing of the shared file's values decides it)"""
    from headrace.cli_rules import lint_rules
    value = SHARED_IN_FAMILY_RULES[path]
    family_rules = {path: value} if "." not in path else _nested(path, value)
    for family in ("go", "python"):
        _results(root, {"languages": {family: family_rules}}, source)
        place = f"languages.{family}.{path}" if source == "section" else path
        errors = [f["message"] for f in lint_rules(root) if f["level"] == "error"]
        assert any("rules file cannot be loaded: " in error and f"({place} at line " in error
                   for error in errors), errors
