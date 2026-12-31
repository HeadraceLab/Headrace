"""The conformance tests of the table of keys, generated from its rows (ruling K4 of step D0 of rules per language).

For every row: (a) rules check knows the key, and a key in no row is reported as unknown at every level the table has;
(b) a value of the wrong kind is reported by rules check and the default is in effect; (c) the key is named in its
section of CONFIG.md; (d) the default of the row is what the program uses without a rules file, and what CONFIG.md's
block of built-in defaults states. Where today's program does not do what the table says, the case is a named
exception (EXCEPTIONS) with its reason, marked as a strict xfail so that it fails the day the program changes; the
D0 report lists them under "what the table found". None is repaired in step D0."""
import re
from pathlib import Path

import pytest
import yaml

from conformance.key_samples import SAMPLES, STYLE_NAME  # noqa: F401  (SAMPLES: test_rules_per_language_rework)
from conformance.key_samples import bad as _bad, doc_with as _doc_with, entry_list as _entry_list
from conformance.key_samples import good as _good, refused as _refused, reported, set_key as _set
from conformance.key_samples import unknown_name as _unknown_name
from headrace.config_keys import (LOOSENS, PER_LANGUAGE, REQUIRED, RULES_FILE, SECTION, UNSET, Follows,
                                children, row)
from headrace.config_keys import ROWS as ALL_ROWS

ROOT = Path(__file__).resolve().parent.parent
# The rows of the keys the rules file may hold (the keys of .headrace/enforcement.json alone have their conformance
# tests, generated the same way, in tests/test_conformance_enforcement_keys.py)
ROWS = tuple(key for key in ALL_ROWS if RULES_FILE in key.files)


def _project(tmp_path: Path, doc: dict) -> Path:
    (tmp_path / "src").mkdir(exist_ok=True)
    (tmp_path / "src" / "main.py").write_text("VALUE = 1\n", encoding="utf-8")
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return tmp_path


def _lint(root: Path):
    from headrace.cli_rules import lint_rules
    return [finding for finding in lint_rules(root) if finding["level"] in ("error", "warning")]


def _manager(root: Path):
    from headrace.config import ConfigManager
    manager = ConfigManager(root)
    manager.language, manager.languages, manager.gitignore = "python", ("python",), None
    return manager


# ---------- The named exceptions: what the table found ----------

# EXCEPTIONS counts the keys the program does not handle as the table demands, each held as a strict expected failure;
# an entry is added only by the lead, with a reason, seen by an independent look (L2).
EXCEPTIONS = {
    ("b", "project"): "project accepts any value and nothing reads it, so no value is of the wrong kind",
    ("b", "baseline.enabled"): "a wrong baseline.enabled leaves the project without a baseline (a note), not with the "
                               "default one",
    ("b", "baseline.file"): "a wrong baseline.file leaves the project without a baseline (a note), not with the "
                            "default file",
    ("b", "baseline"): "a baseline section that is no mapping leaves the project without a baseline (a note), not with "
                       "the default one",
    ("header", "version"): "init writes no version, and no row of the header names it, while the rules file has one "
                           "format (the designer's reply of 2026-11-24, Q7 d)",
    ("b", "exemptions[].checks"): "an entry whose checks is wrong is skipped whole, so its files are exempt from no "
                                  "check, not from every check as without checks",
    ("b", "second_opinion.command"): "a wrong command leaves the second opinion named and unusable, so that required "
                                     "still blocks, not without an opinion as an unwritten command does (the design "
                                     "of the designer's answer 40, section 1.2)",
    ("header", "second_opinion"): "init writes nothing of a second opinion, and no row of the header names it: a "
                                  "project whose rules name no command sees nothing of it (the designer's answer 40)",
    **dict.fromkeys((("header", "import_roots"), ("header", "installed_names")),
                    "a fact that the project states by hand (where Python starts, or which names are installed): init "
                    "writes nothing of it, and no row of the header names it before init proposes the key (row C07-5, "
                    "step 7)"),
}


def _cases(test: str, paths):
    return [pytest.param(path, id=path, marks=pytest.mark.xfail(strict=True, reason=EXCEPTIONS[(test, path)]))
            if (test, path) in EXCEPTIONS else pytest.param(path, id=path) for path in paths]


# ---------- (a) every key is known, and a key in no row is unknown at every level ----------

@pytest.fixture(scope="module")
def every_key_findings(tmp_path_factory):
    doc: dict = {}
    for key in ROWS:
        _set(doc, key.path, _good(key.path))
    return _lint(_project(tmp_path_factory.mktemp("every_key"), doc))


@pytest.mark.parametrize("path", _cases("a-known", [key.path for key in ROWS]))
def test_a_rules_check_knows_the_key(path, every_key_findings):
    name = path.rsplit(".", 1)[-1]
    unknown = [f["message"] for f in every_key_findings
               if f"key '{name}'" in f["message"] or f"r.{name} is not a key" in f["message"]]
    assert unknown == []


LEVELS_OF_TABLE = sorted({key.path.rsplit(".", 1)[0] if "." in key.path else "" for key in ROWS})


@pytest.fixture(scope="module")
def unknown_key_findings(tmp_path_factory):
    doc: dict = {}
    for key in ROWS:  # every key at a good value, so that every level exists, then one unknown key per level
        _set(doc, key.path, _good(key.path))
    for level in LEVELS_OF_TABLE:
        _set(doc, f"{level}.{_unknown_name(level)}" if level else _unknown_name(level), 1)
    # a deprecated key is read, and linted, only without its replacement (config_deprecated; size.overrides beside
    # the top-level overrides list is not read, the designer's answer 41): the file once more without the replacements
    from headrace.config_deprecated import DEPRECATED_KEYS
    replaced = {entry.new.split(".")[0].removesuffix("[]") for entry in DEPRECATED_KEYS if entry.new}
    old = {name: value for name, value in doc.items() if name not in replaced}
    return (_lint(_project(tmp_path_factory.mktemp("unknown_keys"), doc))
            + _lint(_project(tmp_path_factory.mktemp("unknown_keys_deprecated"), old)))


@pytest.mark.parametrize("level", _cases("a", LEVELS_OF_TABLE))
def test_a_a_key_in_no_row_is_reported_as_unknown(level, unknown_key_findings):
    name = _unknown_name(level)
    assert [f for f in unknown_key_findings if f"'{name}'" in f["message"] or f"r.{name} is not a key" in f["message"]]


# ---------- (b) a value of the wrong kind is reported, and the default is in effect ----------

def _reported(findings, path: str) -> bool:
    return reported([f["message"] for f in findings], path)


def _section_value(config: dict, path: str):
    node = config
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return UNSET
        node = node[part]
    return node


def _default_in_effect(root: Path, path: str) -> bool:
    """Whether the setting of path, as the program reads it, is its default (or, for a required key, the entry is
    skipped; for a section, the defaults of its keys)"""
    key, manager = row(path), _manager(root)
    if key.loader == "scan":
        return manager.get_scan_config()["gitignore"] is True
    if key.loader == "languages":
        return manager.get_languages() == ()
    if key.loader == "baseline":
        from headrace.baseline import DEFAULT_BASELINE_FILE, baseline_setting
        raw = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
        return baseline_setting(raw.get("baseline")) == (DEFAULT_BASELINE_FILE, None)
    if key.loader == "enforcement":
        return _enforcement_default(root / ".headrace" / "rules.yaml", path)
    if key.loader == "none":
        return False
    return _normalized_default(manager.config, manager, path)


def _enforcement_default(source: Path, path: str) -> bool:
    """Whether the enforcement setting of path, as the loader reads source, is its default: a rule's key that is not
    required is left out of the rule (it takes its default), a rule without a required key is left out, a rule whose
    name cannot be used is kept under its position (the decision of 2026-11-25)"""
    from headrace.config import load_enforcement_config
    from headrace.config_keys import RULE_POSITION
    settings = load_enforcement_config(source)
    if path.startswith("enforcement.rules[]."):
        name = path.rsplit(".", 1)[1]
        if row(path).default is RULE_POSITION:
            return [rule["name"] for rule in settings["rules"]] == ["rule_1"]
        return settings["rules"] == [] if row(path).default is REQUIRED else name not in settings["rules"][0]
    return path == "enforcement" or settings[path.split(".")[1]] in ([], True)


def _normalized_default(config: dict, manager, path: str) -> bool:
    key = row(path)
    listed = _entry_list(path)
    if listed is not None:
        entries = _section_value(config, listed.removesuffix("[]"))
        name = path.rsplit(".", 1)[1]
        if entries is UNSET or not entries:
            return key.default is REQUIRED
        return name not in entries[0] or entries[0][name] == key.default
    value = _section_value(config, path)
    if key.blocking_switch:  # a wrong value of a blocking switch is read as blocking (second_opinion.required)
        return value is True
    if path.startswith("r."):
        return value == key.default
    if key.default is SECTION:
        return value in (UNSET, {}, manager.DEFAULT_CONFIG.get(path), manager._default_naming())
    return value is UNSET or value == key.default or (key.default is UNSET and value in ([], {}))


# A wrong value of a key whose fallback can check less (the table's on_wrong, LOOSENS) is a refusal: the file cannot
# be loaded (design K1, line A1); of any other key, it is reported and the default applies
_TIGHTENS = [key.path for key in ROWS if key.on_wrong != LOOSENS]
_LOOSENS = [key.path for key in ROWS if key.on_wrong == LOOSENS]


@pytest.mark.parametrize("path", _cases("b", _TIGHTENS))
def test_b_a_wrong_value_is_reported_and_the_default_applies(path, tmp_path):
    root = _project(tmp_path, _doc_with(path, _bad(path)))
    assert _reported(_lint(root), path)
    assert _default_in_effect(root, path)


@pytest.mark.parametrize("path", _cases("b-refused", _LOOSENS))
def test_b_a_wrong_value_of_a_key_that_loosens_is_a_refusal(path, tmp_path):
    root = _project(tmp_path, _doc_with(path, _bad(path)))
    assert _refused([finding["message"] for finding in _lint(root) if finding["level"] == "error"], path)


@pytest.mark.parametrize("path", _cases("style", [key.path for key in ROWS if key.kind == "style"]))
def test_b_a_name_that_is_no_style_is_a_refusal(path, tmp_path):
    """A naming style loosens (the default style can let pass a name the written one refuses)"""
    root = _project(tmp_path, _doc_with(path, STYLE_NAME))
    assert _refused([finding["message"] for finding in _lint(root) if finding["level"] == "error"], path)


# ---------- (c) the key is named in its section of CONFIG.md ----------

def _config_sections() -> dict:
    """Each heading of CONFIG.md (without its #) and the text up to the next heading of its level or above"""
    lines = (ROOT / "CONFIG.md").read_text(encoding="utf-8").splitlines()
    heads = [(i, len(m.group(1)), m.group(2).strip()) for i, line in enumerate(lines)
             if (m := re.match(r"(#+) (.*)", line))]
    sections: dict = {}
    for index, (start, level, title) in enumerate(heads):
        end = next((i for i, other, _ in heads[index + 1:] if other <= level), len(lines))
        sections[title] = None if title in sections else "\n".join(lines[start:end])  # None: not one heading
    return sections


@pytest.mark.parametrize("path", _cases("c", [key.path for key in ROWS]))
def test_c_the_key_is_named_in_its_section_of_config_md(path):
    sections = _config_sections()
    text = sections[row(path).doc]
    assert text is not None, f"CONFIG.md has more than one heading {row(path).doc!r}"
    name = path.rsplit(".", 1)[-1]
    assert f"`{name}`" in text or f"`{path.replace('[]', '')}`" in text or f"{name}:" in text


# ---------- (d) the default is the program's, and CONFIG.md's block of built-in defaults states it ----------

def _program_defaults(tmp_path: Path) -> dict:
    """What the program uses without a rules file, per path with a value default"""
    from headrace.baseline import DEFAULT_BASELINE_FILE
    from headrace.checkers.duplication import DuplicationChecker
    from headrace.checkers.naming import NamingChecker
    from headrace.checkers.patterns import ForbiddenPatternChecker
    from headrace.checkers.size import SizeChecker
    from headrace.checkers.unused_imports import UnusedImportsChecker
    from headrace.config import load_enforcement_config
    from headrace.config_normalize import _ConfigNormalize
    from headrace.config_r import R_DEFAULTS
    from headrace import core_cycles as cycles
    from headrace.core_score import DUPLICATION_MAX_SCORE, SIZE_MAX_SCORE
    manager = _manager(tmp_path)
    size, duplication, patterns = SizeChecker({}), DuplicationChecker(), ForbiddenPatternChecker({})
    unused, cpp = UnusedImportsChecker(), NamingChecker.LANGUAGE_DEFAULTS
    found = {
        "layers": manager.config["layers"],
        "layers[].forbidden_dependencies": _ConfigNormalize._normalize_layers([{"name": "a", "pattern": "a"}],
                                                                              print)[0]["forbidden_dependencies"],
        "naming.macros": cpp["cpp"]["macros"], "naming.namespaces": cpp["cpp"]["namespaces"],
        "naming.enum_cases": cpp["php"]["enum_cases"], "naming.variables": cpp["r"]["variables"],
        "size.max_file_lines": size.max_file_lines, "size.max_function_lines": size.max_function_lines,
        "size.max_class_methods": size.max_class_methods, "size.severity": size.severity,
        "size.container_severity": size.container_severity, "size.max_score": SIZE_MAX_SCORE,
        "size.range_percent": size.range_percent,  # design A
        "duplication.enabled": duplication.enabled, "duplication.severity": duplication.severity,
        "duplication.skip_common_names": duplication.skip_common_names, "duplication.max_score": DUPLICATION_MAX_SCORE,
        "test_presence.severity": _coverage(tmp_path).severity,
        "unused_imports.enabled": unused.enabled, "unused_imports.severity": unused.severity,
        "dependency_cycles.enabled": cycles.DEFAULT_ENABLED, "dependency_cycles.layers": cycles.DEFAULT_LAYERS,
        "dependency_cycles.commits": cycles.DEFAULT_COMMITS,
        "dependency_cycles.severity": cycles.FAMILY_SEVERITY["python"],  # a file of the family of the project
        "enforcement.enabled": load_enforcement_config(None)["enabled"],
        **_rule_defaults(),
        "forbidden_patterns.dangerous_calls": patterns.dangerous_calls,
        "forbidden_patterns.severity": patterns.severity,
        "scan.gitignore": manager.get_scan_config()["gitignore"],
        "scan.js_workspaces": manager.get_scan_config()["js_workspaces"],
        "scan.js_aliases": manager.get_scan_config()["js_aliases"],
        # absent from the normalized section unless true (a project without the key reads as before it)
        "scan.detect_by_files": manager.get_scan_config().get("detect_by_files", False),
        "baseline.enabled": True, "baseline.file": DEFAULT_BASELINE_FILE,
        "version": manager.format_version, "second_opinion.required": _required_default(),
        # an entry without enabled is in effect (step D1)
        "forbidden_patterns.custom[].enabled": bool(ForbiddenPatternChecker({"custom": [{"id": "x", "regex": "x"}]}).custom),
    }
    found.update({f"duplication.content.{name}": value for name, value in duplication.content.items()
                  if name != "ignore" and name != "enabled"})
    found.update({f"r.{name}": value for name, value in R_DEFAULTS.items()})
    return found


def _rule_defaults() -> dict:
    """The values a rule of the enforcement layer takes for the keys it does not write"""
    from dataclasses import asdict
    from headrace.enforcement import _rule_from_config
    rule = asdict(_rule_from_config({"name": "x", "check_type": "pre-write"}))
    return {f"enforcement.rules[].{name}": rule[name] for name in ("description", "threshold", "blocking", "auto_fix")}


def _required_default() -> bool:
    """What an opinion whose rules write a command and no required reads as required"""
    from headrace.config_second_opinion import normalize_second_opinion
    return normalize_second_opinion({"command": ["tools/second-opinion"]}, print)["required"]


def _coverage(tmp_path: Path):
    from headrace.checkers.coverage import TestCoverageChecker
    return TestCoverageChecker(tmp_path, gitignore=None)


VALUE_ROWS = [key.path for key in ROWS if not isinstance(key.default, (type(UNSET), Follows))]


@pytest.mark.parametrize("path", _cases("d", VALUE_ROWS))
def test_d_the_default_is_what_the_program_uses(path, tmp_path):
    assert _program_defaults(tmp_path)[path] == row(path).default


def test_d_the_marked_defaults_are_what_the_program_uses(tmp_path):
    from headrace.checkers.duplication import DuplicationChecker
    from headrace.checkers.naming import NamingChecker
    from headrace.config_normalize import _ConfigNormalize
    assert _ConfigNormalize.DEFAULT_CONFIG["naming"] == NamingChecker.LANGUAGE_DEFAULTS["python"]
    assert DuplicationChecker(config={"enabled": False}).content["enabled"] is False  # Follows duplication.enabled
    assert DuplicationChecker().content["enabled"] is True
    coverage = _coverage(tmp_path)
    assert (coverage.enabled, coverage.r_enabled) == (True, False)  # PER_LANGUAGE: R files only when written
    assert [key.path for key in ROWS if key.default is PER_LANGUAGE] == [
        "naming.files", "naming.classes", "naming.functions", "naming.constants", "test_presence.enabled",
        "test_presence.patterns", "dependency_cycles.severity"]


def _defaults_block() -> dict:
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    block = re.search(r"### Built-in default rules\n+```yaml\n(.*?)```", text, re.S).group(1)
    return yaml.safe_load(block)


def _flattened(block: dict, prefix: str = "") -> dict:
    found = {}
    for name, value in block.items():
        path = f"{prefix}{name}"
        if isinstance(value, dict):
            found.update(_flattened(value, f"{path}."))
        else:
            found[path] = value
    return found


def test_d_the_block_of_built_in_defaults_states_the_table_s_defaults():
    from headrace.checkers.naming import NamingChecker
    from headrace.core_cycles import FAMILY_SEVERITY
    for path, value in _flattened(_defaults_block()).items():
        key = row(path)
        expected = key.default
        if key.default is PER_LANGUAGE:  # the block states Python's: its naming styles, the test-file check on, and
            # the level of a new dependency cycle (core_cycles.FAMILY_SEVERITY)
            expected = NamingChecker.LANGUAGE_DEFAULTS["python"][path.split(".")[1]] if path.startswith("naming.") \
                else FAMILY_SEVERITY["python"] if path == "dependency_cycles.severity" else True
        assert value == expected, path


# The rows with a value default that CONFIG.md's block of built-in defaults does not state: each is stated in the
# Fields table of its own section (test_c); the block holds the Python styles and the defaults of five sections
NOT_IN_THE_BLOCK = {
    "version", "layers[].forbidden_dependencies", "naming.macros", "naming.namespaces", "naming.enum_cases",
    "naming.variables", "size.container_severity", "size.max_score", "duplication.max_score",
    # design A: the limits are each family's own (section 4's table), the block states none
    "size.max_file_lines", "size.max_function_lines", "size.max_class_methods",
    "duplication.content.severity", "duplication.content.min_lines",
    "duplication.content.min_tokens", "duplication.content.max_findings", "duplication.content.include_tests",
    "enforcement.enabled", "forbidden_patterns.dangerous_calls", "forbidden_patterns.severity", "scan.gitignore",
    "scan.js_workspaces", "scan.js_aliases", "scan.detect_by_files",
    "r.top_level", "r.targets_file", "r.implicit_globals", "r.side_effects", "r.file_targets", "r.closure_writes",
    "r.read_only", "r.artifacts", "r.numbered_files", "r.entry_points", "r.require", "baseline.enabled",
    "baseline.file", "forbidden_patterns.custom[].enabled", "enforcement.rules[].description",
    "enforcement.rules[].threshold", "enforcement.rules[].blocking", "enforcement.rules[].auto_fix",
    "second_opinion.required",
}


def test_d_the_block_leaves_out_only_the_listed_rows():
    stated = set(_flattened(_defaults_block()))
    assert {path for path in VALUE_ROWS if path not in stated} == NOT_IN_THE_BLOCK


# ---------- (e) the header init writes and the table (stage S0, brief b) ----------
# The header's rows are the lines "#   <section>  <text>" and the lines that continue them; a row describes its
# section, each snake_case word of its text and each word written as a YAML key ("pattern:") of its example. A rules
# file written from an R template adds the row of the r section, so the header is read from a Python project and from
# an R project with the r_package template.

@pytest.fixture(scope="module")
def init_header_rows(tmp_path_factory):
    from headrace.cli_init import _init_rules_text
    python = tmp_path_factory.mktemp("init_python")
    (python / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    r = tmp_path_factory.mktemp("init_r")
    (r / "DESCRIPTION").write_text("Package: app\n", encoding="utf-8")
    (r / "R").mkdir()
    (r / "R" / "app.R").write_text("value <- 1\n", encoding="utf-8")
    rows: dict = {}  # section -> the lines of its row, without "#" and the indentation (the first header's row)
    for text in (_init_rules_text(python), _init_rules_text(r, template="r_package")):
        own: dict = {}
        section = None
        for line in text.splitlines():
            head = re.match(r"#   (\w+)\s", line)
            if head:
                section = head.group(1)
                own[section] = [line[len(head.group(0)):].strip()]
            elif section and re.match(r"#\s{10,}\S", line):
                own[section].append(line.lstrip("# "))
            else:
                section = None
        for section, lines in own.items():
            rows.setdefault(section, lines)
    return rows


def _described(rows: dict):
    """(section, key) for each key a row of the header describes: the section, the snake_case words outside quoted
    globs, and the keys of the lines of its example (a line after the first that starts with "key:" or "- key:")"""
    for section, lines in sorted(rows.items()):
        yield section, section
        words = re.findall(r"\b[a-z]+(?:_[a-z]+)+\b", re.sub(r"'[^']*'", "", " ".join(lines)))
        words += [m.group(1) for line in lines[1:] if (m := re.match(r"(?:- )?([a-z_]+):(?:\s|$)", line))]
        for word in sorted(set(words)):
            yield section, word


def test_e_each_key_the_init_header_describes_is_in_the_table(init_header_rows):
    for section, word in _described(init_header_rows):
        paths = [key.path for key in ROWS if key.path.split(".")[0].removesuffix("[]") == section]
        assert any(path.replace("[]", "").split(".")[-1] == word for path in paths), (section, word)


@pytest.mark.parametrize("name", _cases("header", list(children(""))))
def test_e_each_top_level_section_of_the_table_has_a_row_in_the_init_header(name, init_header_rows):
    assert name in init_header_rows
