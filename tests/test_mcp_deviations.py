"""The designer's ruling Q9 of 2026-11-24 on what the MCP instructions name: the deviations, not the defaults.

The key table (src/headrace/config_keys.py) has a column `instructions` with the values always, if not default and
never, set for every key. The tests are generated from it:

- for every key, a project that sets only that key away from its default: an always key is named in the text of a
  project at the defaults; an if-not-default key is not named there and is named once it leaves its default; a never
  key leaves the text as it was;
- the R keys are named only when R is a project language;
- every setting away from its default at once: the text stays within 1,500 characters, every line main's summary
  sends is still sent (the invariant of 2026-11-20 and the placement rule of 2026-11-25), the deviations are stated in
  the order of priority (the gate, the silences, the limits) and a text without room for all of them drops the lowest
  first and says "and N more: ask enforcement_status", never cutting silently; the fixed pointer to rules check
  --families and enforcement_status has the lowest priority of all."""
import copy
import json
from typing import Optional

import pytest

from _size_limits import CLASS, FILE, FUNCTION, limit
from headrace import Headrace, mcp_deviations, mcp_sections, mcp_server
from headrace.baseline import render
from headrace.config_keys import (ALWAYS, ENFORCEMENT_FILE, IF_NOT_DEFAULT, INSTRUCTIONS_VALUES, NEVER, REQUIRED,
                                RULES_FILE, ROWS, SECTION, row)
from _instructions_budget import DIRECTORY_CHARS
from _instructions_fitting import assert_fitted, pointed, said, sent_in, summaries
from conformance.key_samples import good, set_key

# The column as the build set it (the open points of the report name the choices): every other key is never
COLUMN = {
    ALWAYS: {"layers", "layers[].name", "layers[].pattern", "layers[].forbidden_dependencies", "size.max_file_lines",
             "size.max_function_lines", "size.max_class_methods", "duplication.max_score",
             "size.range_percent",  # design A: the size sentence states the range
             "forbidden_patterns.dangerous_calls", "unused_imports.enabled", "dependency_cycles.enabled",
             "dependency_cycles.severity", "enforcement.rules[].threshold"},
    IF_NOT_DEFAULT: {
        "layers[].forbidden_packages", "size.warn_file_lines", "size.warn_function_lines", "size.severity",
        "size.container_severity", "size.max_score", "size.overrides", "size.overrides[].pattern",
        "size.overrides[].max_file_lines", "size.overrides[].max_function_lines", "size.overrides[].max_class_methods",
        "size.overrides[].warn_file_lines", "size.overrides[].warn_function_lines", "size.overrides[].severity",
        "size.overrides[].container_severity", "duplication.enabled", "duplication.severity",
        "duplication.content.enabled", "duplication.content.severity", "duplication.content.min_lines",
        "duplication.content.min_tokens", "duplication.content.max_findings", "test_presence.enabled",
        "test_presence.severity", "unused_imports.severity", "dependency_cycles.layers", "enforcement.enabled",
        "enforcement.ignore_patterns", "scope", "exemptions", "exemptions[].pattern", "exemptions[].checks",
        "forbidden_packages", "forbidden_patterns.severity", "r.top_level", "r.targets_file", "r.implicit_globals",
        "r.side_effects", "r.file_targets", "r.closure_writes", "r.read_only", "r.artifacts", "r.numbered_files",
        "r.entry_points", "r.require", "languages",
        # the lead's ruling of 2026-11-27: the rule wins for the six cells it gave differently from the build's
        "naming.ignore", "naming.override_bases", "duplication.ignore", "duplication.content.ignore",
        "forbidden_patterns.ignore_names", "enforcement.rules",
        # the designer's answer 22 of 2026-11-27: the commit-time check off, a switch by the written rule
        "dependency_cycles.commits",
        # the designer's answer 2 of 2026-12-12: the baseline sentence names a file that is not the default
        "baseline.file",
        # the designer's answer 41: the top-level overrides list, as size.overrides (its reason never)
        "overrides", "overrides[].pattern", *(f"overrides[].{name}" for name in (
            "max_file_lines", "max_function_lines", "max_class_methods", "warn_file_lines", "warn_function_lines",
            "severity", "container_severity", "files", "classes", "functions", "constants", "macros", "namespaces",
            "enum_cases", "variables")),
        # the designer's answer 24: the nesting limit, a limit by the written rule, and its entry keys
        "size.max_nesting", "size.overrides[].max_nesting", "overrides[].max_nesting",
        # design A: the range of an entry, stated by the line of size overrides as its other keys are
        "size.overrides[].range_percent", "overrides[].range_percent",
        # the designer's answer 40: the opinion's own sentence (D3.6, A3) states the two keys that name an opinion
        "second_opinion.command", "second_opinion.required"},
}

# A value away from the default for every key that is no section (a list entry's key in the first entry of its list)
AWAY = {
    "version": 2,  # newer than the program knows: a warning, read as format 1 (Q7)
    "layers": [{"name": "core", "pattern": "core/**"}], "layers[].name": "core", "layers[].pattern": "core/**",
    "layers[].forbidden_dependencies": ["views"], "layers[].forbidden_packages": ["pickle"],
    "layers[].allowed_dependencies": [{"from": "app.py", "to": "views", "reason": "why"}],
    "layers[].allowed_dependencies[].from": "core/x.py", "layers[].allowed_dependencies[].to": "core",
    "layers[].allowed_dependencies[].reason": "because",
    "naming.files": "camelCase", "naming.classes": "snake_case", "naming.functions": "camelCase",
    "naming.constants": "camelCase", "naming.macros": "snake_case", "naming.namespaces": "camelCase",
    "naming.enum_cases": "snake_case", "naming.variables": "camelCase", "naming.ignore": ["x*"],
    "naming.override_bases": ["Base*"],
    "size.max_file_lines": 400, "size.max_function_lines": 40, "size.max_class_methods": 15,
    "size.warn_file_lines": 10, "size.warn_function_lines": 10, "size.severity": "info",
    "size.container_severity": "error", "size.max_score": 50, "size.max_nesting": 4,
    "size.overrides[].max_nesting": 6, "overrides[].max_nesting": 6,
    "size.range_percent": 20, "size.overrides[].range_percent": 30, "overrides[].range_percent": 30,  # design A
    "size.overrides": [{"pattern": "gen/**", "max_file_lines": 900}],
    "size.overrides[].pattern": "gen/**", "size.overrides[].reason": "generated",
    "size.overrides[].max_file_lines": 900, "size.overrides[].max_function_lines": 900,
    "size.overrides[].max_class_methods": 90, "size.overrides[].warn_file_lines": 10,
    "size.overrides[].warn_function_lines": 10, "size.overrides[].severity": "info",
    "size.overrides[].container_severity": "error",
    "overrides": [{"pattern": "gen/**", "max_file_lines": 900}],
    "overrides[].pattern": "gen/**", "overrides[].reason": "generated",
    "overrides[].max_file_lines": 900, "overrides[].max_function_lines": 900, "overrides[].max_class_methods": 90,
    "overrides[].warn_file_lines": 10, "overrides[].warn_function_lines": 10, "overrides[].severity": "info",
    "overrides[].container_severity": "error", "overrides[].files": "camelCase", "overrides[].classes": "snake_case",
    "overrides[].functions": "camelCase", "overrides[].constants": "camelCase", "overrides[].macros": "snake_case",
    "overrides[].namespaces": "camelCase", "overrides[].enum_cases": "snake_case", "overrides[].variables": "camelCase",
    "duplication.enabled": False, "duplication.severity": "info", "duplication.skip_common_names": False,
    "duplication.ignore": ["x*"], "duplication.max_score": 30, "duplication.content.enabled": False,
    "duplication.content.severity": "error", "duplication.content.min_lines": 12, "duplication.content.min_tokens": 60,
    "duplication.content.max_findings": 3, "duplication.content.include_tests": True,
    "duplication.content.ignore": ["x*"],
    "test_presence.enabled": False, "test_presence.severity": "error", "test_presence.patterns": ["{stem}_zz.py"],
    "unused_imports.enabled": True, "unused_imports.severity": "error",
    "dependency_cycles.enabled": False, "dependency_cycles.severity": "warning", "dependency_cycles.layers": True,
    "dependency_cycles.commits": False,
    "enforcement.rules": [{"name": "lax", "check_type": "pre-write", "threshold": 90, "blocking": False}], "enforcement.rules[].name": "strict", "enforcement.rules[].check_type": "post-write",
    "enforcement.rules[].description": "why", "enforcement.rules[].threshold": 50,
    "enforcement.rules[].blocking": False, "enforcement.rules[].auto_fix": True, "enforcement.enabled": False,
    "enforcement.ignore_patterns": ["gen/**"],
    "scope": ["src/**"], "exemptions": [{"pattern": "legacy/**", "reason": "frozen"}],
    "exemptions[].pattern": "legacy/**", "exemptions[].reason": "frozen", "exemptions[].checks": ["naming"],
    "project": "x", "forbidden_packages": ["pickle"], "import_roots": ["."], "installed_names": ["redis"],
    "forbidden_patterns.dangerous_calls": True, "forbidden_patterns.ignore_names": ["Command"],
    "forbidden_patterns.custom": [{"id": "todo", "regex": "TODO"}], "forbidden_patterns.severity": "info",
    "forbidden_patterns.custom[].id": "todo", "forbidden_patterns.custom[].regex": "TODO",
    "forbidden_patterns.custom[].languages": ["go"], "forbidden_patterns.custom[].message": "m",
    "forbidden_patterns.custom[].severity": "error", "forbidden_patterns.custom[].enabled": False,
    "scan.gitignore": False, "scan.js_workspaces": False, "scan.js_aliases": False, "scan.detect_by_files": True,
    "language": ["python"],
    "r.top_level": [{"paths": ["**"], "max_ratio": 0}], "r.targets_file": True, "r.implicit_globals": {"enabled": True},
    "r.side_effects": [{"paths": ["**"], "calls": ["eval"]}], "r.file_targets": True, "r.closure_writes": True,
    "r.read_only": ["data/**"], "r.artifacts": {"allowed": ["out/**"]}, "r.numbered_files": ["**"],
    "r.entry_points": ["run.R"], "r.require": {"renv_lock": True},
    "baseline.enabled": False, "baseline.file": ".headrace/known.json",
    "languages": {"python": {"size": {"max_file_lines": 9}}}, "safe_write.allow_extensions": [".md"],
    # a second opinion (the designer's answer 40): name, files and protect alone name no opinion
    "second_opinion.command": ["tools/second-opinion"], "second_opinion.required": True,
    "second_opinion.name": "reviewer", "second_opinion.files": ["src/**"], "second_opinion.protect": ["tools/**"],
}
SECTIONS = {key.path for key in ROWS if key.default is SECTION or key.path == "r"}
# How the instructions state a key whose sentence was main's before this ruling (main's words, not the key's path);
# every other key is stated by its path
STATED = {
    # the always keys of the layers, stated at the built-in defaults: the server's own words, bare (the designer's
    # answer 1 of 2026-12-17: only a value a rules file wrote is quoted)
    "layers": "Layers: views (src/views/**)", "layers[].name": "Layers: views (",
    "layers[].pattern": "(src/views/**)", "layers[].forbidden_dependencies": "must not depend on repositories",
    "layers[].forbidden_packages": "import the package 'pickle'",
    # a Python project: Python's built-in limits, asked of the product (design A)
    "size.max_file_lines": f"{limit('python', FILE)} lines per file",
    "size.max_function_lines": f"{limit('python', FUNCTION)} lines per function",
    "size.max_class_methods": f"{limit('python', CLASS)} methods per class",
    "duplication.max_score": "duplicate names at most 20 together",
    "size.max_score": "size findings at most 50 together",
    "size.warn_file_lines": "lines per file (soft threshold 10)",
    "size.warn_function_lines": "lines per function (soft threshold 10)",
    "size.overrides": "Size overrides (first match applies): 'gen/**'", "size.overrides[].pattern": "'gen/**' (",
    "size.overrides[].max_file_lines": "(900 lines per file", "size.overrides[].max_function_lines":
        "(900 lines per function", "size.overrides[].max_class_methods": "(90 methods per class",
    "size.overrides[].warn_file_lines": "soft threshold 10 lines per file",
    "size.overrides[].warn_function_lines": "soft threshold 10 lines per function",
    "size.overrides[].severity": "severity info", "size.overrides[].container_severity": "container severity error",
    # the designer's answer 41: the size group in the same words, the naming group in the line of naming overrides
    "overrides": "Size overrides (first match applies): 'gen/**'", "overrides[].pattern": "'gen/**' (",
    "overrides[].max_file_lines": "(900 lines per file", "overrides[].max_function_lines": "(900 lines per function",
    "overrides[].max_class_methods": "(90 methods per class",
    "overrides[].warn_file_lines": "soft threshold 10 lines per file",
    "overrides[].warn_function_lines": "soft threshold 10 lines per function",
    "overrides[].severity": "severity info", "overrides[].container_severity": "container severity error",
    "size.overrides[].max_nesting": "(6 levels of nesting per function", "overrides[].max_nesting":
        "(6 levels of nesting per function",
    "size.overrides[].range_percent": "range 30 %", "overrides[].range_percent": "range 30 %",  # design A
    "size.range_percent": "up to 10 % over a limit is an info finding",
    **{f"overrides[].{name}": f"({name} '{value}')." for name, value in (
        ("files", "camelCase"), ("classes", "snake_case"), ("functions", "camelCase"), ("constants", "camelCase"),
        ("macros", "snake_case"), ("namespaces", "camelCase"), ("enum_cases", "snake_case"),
        ("variables", "camelCase"))},
    "enforcement.rules[].threshold": "its risk score is below 60",
    "scope": "Scope: files matching 'src/**'", "exemptions": "Exempt from every check", "exemptions[].pattern":
        "'legacy/**'", "exemptions[].checks": "'src/**' (naming)", "forbidden_packages": "No file may import the package",
    "r.top_level": "top-level code limited in", "r.targets_file": "_targets.R holds target definitions only",
    "r.implicit_globals": "implicit globals reported", "r.side_effects": "side effects reported in",
    "r.read_only": "read-only 'data/**'", "r.artifacts": "artifacts in 'out/**'",
    "r.numbered_files": "numbered file names reported in", "r.entry_points": "may source() files",
    "r.require": "a renv.lock at the root", "languages": "(languages)",
    "second_opinion.command": "second_opinion 'second-opinion':",
    # the baseline file, named by the sentence of a usable baseline when not the default (the designer's answer 2 of
    # 2026-12-12)
    "baseline.file": "A baseline ('.headrace/known.json') holds",
    "second_opinion.required": "it is required: no file the opinion is asked for passes, so safe_write blocks every write",
}
PYTHON = {"pyproject.toml": "[project]\nname = 'p'\n", "app.py": "VALUE = 1\n"}
R = {"DESCRIPTION": "Package: p\n", "R/a.R": "f <- function() 1\n"}


def _without_deviations(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not line.startswith(mcp_deviations.HEAD))


def _stated(path: str, text: str) -> bool:
    return STATED.get(path, path) in text


def _doc(path: str, value) -> dict:
    """The rules that set path to value: a list entry's key in an entry with its required keys"""
    doc: dict = {}
    if "[]." in path:
        listed = path.rsplit("[].", 1)[0]
        for key in ROWS:
            if key.path.startswith(f"{listed}[].") and key.default is REQUIRED and key.path != path:
                set_key(doc, key.path, good(key.path))
    set_key(doc, path, value)
    if path == "overrides[].pattern":  # an entry applies, and is stated, only with a key of a group (answer 41)
        set_key(doc, "overrides[].max_file_lines", 900)
    return doc


def _base(path: str) -> dict:
    """The rules a key's effect is measured against: none, or for a key of a list entry that is not required, the
    entry with its required keys"""
    if "[]." not in path or row(path).default is REQUIRED:
        return {}
    doc = _doc(path, None)
    set_key(doc, path, None)
    _drop_none(doc)
    return doc


def _drop_none(node):
    for value in node.values() if isinstance(node, dict) else node if isinstance(node, list) else ():
        _drop_none(value)
    if isinstance(node, dict):
        for name in [name for name, value in node.items() if value is None]:
            del node[name]


def _write(root, doc: Optional[dict], sources: dict):
    """The project of sources with doc as its rules file (None: no rules file); safe_write, which only
    .headrace/enforcement.json may hold, goes there with the enforcement section, which that file then holds"""
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    for rel, text in sources.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    if doc is None:
        return root
    rules = {name: value for name, value in doc.items() if name != "safe_write"}
    (root / ".headrace" / "rules.yaml").write_text(json.dumps(rules), encoding="utf-8")
    if "safe_write" in doc:
        held = {name: doc[name] for name in ("safe_write", "enforcement") if name in doc}
        (root / ".headrace" / "enforcement.json").write_text(json.dumps(held), encoding="utf-8")
    return root


# A shown path of the width the budget counts it at (AZ13-5: the designer's answer 5 B)
PATH_120 = "/" + "p" * (DIRECTORY_CHARS - 1)


said_count = said


@pytest.fixture
def short_path(monkeypatch):
    monkeypatch.setattr(mcp_sections, "path_shown", lambda path: "/p")


def _text(root, doc, sources=PYTHON) -> str:
    return mcp_server.server_instructions(Headrace(str(_write(root, doc, sources))))


# ---------- the column ----------

def test_every_key_has_one_of_the_three_values():
    assert INSTRUCTIONS_VALUES == (ALWAYS, IF_NOT_DEFAULT, NEVER) == ("always", "if not default", "never")
    assert {key.path: key.instructions for key in ROWS if key.instructions not in INSTRUCTIONS_VALUES} == {}


def test_the_column_is_the_one_the_build_set():
    found = {value: {key.path for key in ROWS if key.instructions == value} for value in INSTRUCTIONS_VALUES}
    assert found[ALWAYS] == COLUMN[ALWAYS] and found[IF_NOT_DEFAULT] == COLUMN[IF_NOT_DEFAULT]
    assert found[NEVER] == {key.path for key in ROWS} - COLUMN[ALWAYS] - COLUMN[IF_NOT_DEFAULT]
    assert SECTIONS <= found[NEVER]


def test_every_key_that_is_no_section_has_a_value_away_from_its_default():
    assert set(AWAY) == {key.path for key in ROWS} - SECTIONS
    assert [path for path, value in AWAY.items() if value == row(path).default] == []


# ---------- each key under its column's rule ----------

# The pieces the cell "always" states where they fit (CONFIG.md, "What the MCP instructions name": "the weights, the
# cycles sentence and the range above the size limits where they fit"), each with the pointer due wherever it is not
# sent (the designer's answer 2 of 2026-12-17: "The clause stays 'where it fits', and a
# pointer is due whenever it is not sent"). The budgets swept for the range: both sides of its edge occur in the text
# of a project without a rules file
WHERE_IT_FITS = {"size.range_percent": range(1400, 1501, 5)}


@pytest.mark.parametrize("path", sorted(key.path for key in ROWS if key.path not in SECTIONS))
def test_each_key_is_named_exactly_under_its_column_s_rule(tmp_path, short_path, monkeypatch, path):
    """Mutant: the defaults named too (an if-not-default key stated at its default)"""
    sources = {**PYTHON, **R} if path.startswith("r.") else PYTHON
    if path == "baseline.file":  # the sentence that names it is sent for a usable baseline only
        sources = {**sources, AWAY[path]: render([], {}, "2026-12-12T00:00:00Z")}
    base = _text(tmp_path / "base", _base(path), sources)
    value = row(path).instructions
    if value == ALWAYS:  # a project without a rules file: the built-in defaults
        at_defaults = _text(tmp_path / "defaults", None, sources)
        assert _stated(path, at_defaults), at_defaults
        if path in WHERE_IT_FITS:  # stated where it fits, else pointed to
            guard, sides = Headrace(str(tmp_path / "defaults")), set()
            for budget in WHERE_IT_FITS[path]:
                monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", budget)
                text = mcp_server.server_instructions(guard)
                sides.add(_stated(path, text))
                assert _stated(path, text) or pointed(text), (budget, text)
            assert sides == {True, False}, sides
    elif value == IF_NOT_DEFAULT:
        away = _text(tmp_path / "away", _doc(path, copy.deepcopy(AWAY[path])), sources)
        assert not _stated(path, base) and _stated(path, away), (base, away)
    else:
        doc = _doc(path, copy.deepcopy(AWAY[path]))
        if row(path).default is REQUIRED:  # the entry needs the key: two values of it
            base = _text(tmp_path / "base", _doc(path, good(path)), sources)
        away = _text(tmp_path / "away", doc, sources)
        if "[]." in path and row(path.rsplit("[].", 1)[0]).instructions == IF_NOT_DEFAULT:
            # a key of an entry of a list named when not default (enforcement.rules): the list's words may change
            away, base = (_without_deviations(text) for text in (away, base))
        assert away == base


@pytest.mark.parametrize("path", sorted(key.path for key in ROWS if key.path.startswith("r.")))
def test_an_r_key_is_named_only_when_r_is_a_project_language(tmp_path, short_path, path):
    """A Python project whose rules set an r key: the text is the text at the defaults"""
    assert _text(tmp_path / "away", _doc(path, copy.deepcopy(AWAY[path]))) == _text(tmp_path / "defaults", {})


def test_an_r_key_at_its_default_is_not_named_in_an_r_project(tmp_path, short_path):
    doc = {"r": {"file_targets": False, "closure_writes": False, "targets_file": False}}
    assert _text(tmp_path / "p", doc, {**PYTHON, **R}) == _text(tmp_path / "q", {}, {**PYTHON, **R})


def test_a_key_written_at_its_default_is_not_named(tmp_path, short_path):
    doc = {"duplication": {"enabled": True, "severity": "warning", "content": {"min_lines": 8}},
           "enforcement": {"enabled": True}, "size": {"severity": "warning"}}
    assert _text(tmp_path / "p", doc) == _text(tmp_path / "q", {})


# ---------- the order of priority under the budget ----------

def _everything() -> dict:
    """Every key away from its default at once (a list entry's key in the first entry of its list)"""
    doc: dict = {}
    for path in sorted(AWAY, key=lambda path: (path.count("[]"), path)):
        if "[]." not in path:
            set_key(doc, path, copy.deepcopy(AWAY[path]))
    for path, value in AWAY.items():
        if "[]." in path:
            listed = path.rsplit("[].", 1)[0]
            set_key(doc, path, copy.deepcopy(value)) if _entries(doc, listed) else None
    doc["language"] = ["python", "r"]
    doc["duplication"]["content"]["enabled"] = True  # its default follows duplication.enabled, which is false here
    # the layer the first entry forbids, so that every forbidden name is a layer of the file (design K1, line A1)
    doc["layers"].append({"name": "views", "pattern": "views/**"})
    return doc


def _entries(doc: dict, listed: str):
    node = doc
    for part in listed.split("."):
        node = node.get(part) if isinstance(node, dict) else None
    return node


def _deviations(root) -> list:
    return mcp_deviations.deviations(Headrace(str(root)))


def test_the_deviations_come_in_the_order_of_priority(tmp_path, short_path):
    root = _write(tmp_path / "p", _everything(), {**PYTHON, **R})
    found = _deviations(root)
    tiers = [item.tier for item in found]
    assert tiers == sorted(tiers) and set(tiers) == {mcp_deviations.GATE, mcp_deviations.SILENCE,
                                                       mcp_deviations.LIMIT}
    assert found[0].path == "enforcement.enabled"
    # every key the deviations name is an if-not-default key that none of main's sentences states, and the sentence of
    # the second opinion (D3.6, A3), which states its two keys
    assert {item.path for item in found} - {mcp_deviations.OPINION} == set(mcp_deviations.NAMED_HERE)
    assert set(mcp_deviations.NAMED_HERE) <= COLUMN[IF_NOT_DEFAULT]


def _named_here() -> dict:
    """Every key the deviations line names away from its default, and nothing else: main's sentences stay short"""
    doc: dict = {"language": ["python", "r"]}
    for path in mcp_deviations.NAMED_HERE:
        set_key(doc, path, copy.deepcopy(AWAY[path]))
    doc["duplication"]["content"]["enabled"] = True  # its default follows duplication.enabled, which is false here
    return doc


def _found(guard, text: str) -> list:
    """The deviations of a text: the keys away from their defaults that its main lines (the text without the two lines
    of ruling Q9) do not state, the keys of main's optional sentences included (repair M1)"""
    from test_mcp_instructions_weights import main_part
    return mcp_deviations.deviations(guard, sent_in(guard, main_part(text).splitlines()))


def _check(guard, roots: bool, text: str) -> int:
    """The properties of every text: what every text of the fitting holds (assert_fitted: within the budget, the
    pointer exactly where something is left out, a deviation only counted where its name does not fit beside what is
    sent); the deviations named stand in the order of priority; every deviation that is not named is counted, never
    cut silently (ID-1). The number counted"""
    assert_fitted(guard, roots, text)
    found = _found(guard, text)
    line = next((line for line in text.splitlines() if line.startswith(mcp_deviations.HEAD)), "")
    places = [line.find(item.words) for item in found if item.words in line]
    assert places == sorted(places), text  # the deviations named stand in the order of priority
    assert said(text)[1] == len(found) - len(places), text  # and every other one is counted
    return len(found) - len(places)


@pytest.mark.parametrize("roots", [False, True], ids=["plain", "roots"])
def test_each_deviation_is_named_where_it_fits_and_counted_where_not_as_the_room_shrinks(tmp_path, monkeypatch, roots):
    """The budget swept from below the length of the summary's lines to beyond the full deviations line, so that the
    room goes from none to all of them: the deviations are tried in the order of priority, each named where the text
    with its name fits (the designer's answer 2 of 2026-12-06: each thing once, where it fits; so a later one may be
    named where an earlier, longer one is counted), and a deviation that is not named is always counted in "and N
    more: ask enforcement_status". Mutants: cut silently; name none"""
    monkeypatch.setattr(mcp_sections, "path_shown", lambda path: PATH_120)  # the width the budget counts (AZ13-5)
    guard = Headrace(str(_write(tmp_path / "p", _named_here(), {**PYTHON, **R})))
    found = mcp_deviations.deviations(guard)
    assert {item.path for item in found} == set(mcp_deviations.NAMED_HERE)
    floor = len("\n".join(summaries(guard, roots)[(1, False)]))
    seen = set()
    # the top of the sweep: every deviation named needs the whole text with the range above the size limits since a
    # text without the range carries the pointer (the designer's answer 2 of 2026-12-17); measured on 0085fc0e
    # (ts3.12): the first budget of this sweep with all named is floor + 1,106, plain and roots (below floor + 1,100
    # before)
    for budget in range(floor, floor + 1200, 7):
        monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", budget)
        text = mcp_server.server_instructions(guard, roots)
        rest = _check(guard, roots, text)
        seen.add("all" if not rest else "none" if rest == len(_found(guard, text)) else "some")
    assert seen == {"all", "some", "none"}, seen


@pytest.mark.parametrize("roots", [False, True], ids=["plain", "roots"])
def test_every_setting_away_from_its_default_stays_within_the_budget(tmp_path, monkeypatch, roots):
    """The generated budget test, every key of the table away from its default at once, the shown path swept: the
    text stays within 1,500 characters with the path counted at its width (AZ13-5), says by the pointer whatever it
    left out, and names its deviations in the order of priority"""
    guard = Headrace(str(_write(tmp_path / "p", _everything(), {**PYTHON, **R})))
    for padding in range(0, 121, 3):
        monkeypatch.setattr(mcp_sections, "path_shown", lambda path, text="/§" + "x" * padding: text)
        _check(guard, roots, mcp_server.server_instructions(guard, roots))


def test_every_setting_away_from_its_default_never_cuts_silently(tmp_path, short_path):
    guard = Headrace(str(_write(tmp_path / "p", _everything(), {**PYTHON, **R})))
    text = mcp_server.server_instructions(guard)
    rest = len(_found(guard, text)) - sum(item.words in text for item in _found(guard, text))
    assert rest > 0 and said_count(text)[1] == rest  # the count is always said (ID-1), a line of main's giving way


def test_the_pointer_follows_the_deviations_and_the_workflow_stays_last(tmp_path, short_path):
    text = _text(tmp_path / "p", {"duplication": {"enabled": False}})
    lines = text.splitlines()
    # nothing left out, no pointer (the lead's ruling of 2026-12-04 on ID-1, (a))
    assert lines[-2] == f"{mcp_deviations.HEAD}duplication.enabled false." and mcp_deviations.POINTER not in lines
    assert lines[-1].startswith("Workflow: ")


def test_the_gate_is_stated_with_what_it_does(tmp_path, short_path):
    text = _text(tmp_path / "p", {"enforcement": {"enabled": False}})
    assert f"{mcp_deviations.HEAD}enforcement.enabled false (safe_write and enforcement_check do not block)." in text


def test_the_more_words_are_the_designer_s():
    assert mcp_deviations.more_words(3) == "and 3 more: ask enforcement_status"
    assert mcp_deviations.POINTER == "For the rest: headrace rules check --families and enforcement_status."


@pytest.mark.parametrize("doc", [None, {}], ids=["no rules file", "empty rules file"])
def test_a_project_at_its_defaults_names_no_deviation(tmp_path, short_path, doc):
    text = _text(tmp_path / "p", doc)  # nothing left out: no pointer (the lead's ruling of 2026-12-04 on ID-1, (a))
    assert mcp_deviations.HEAD not in text and mcp_deviations.POINTER not in text


def test_the_enforcement_file_s_gate_counts(tmp_path, short_path):
    root = _write(tmp_path / "p", {}, PYTHON)
    (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": {"enabled": False}}),
                                                       encoding="utf-8")
    assert "enforcement.enabled false" in mcp_server.server_instructions(Headrace(str(root)))


def test_the_column_s_keys_are_the_rules_file_s_or_the_enforcement_file_s():
    assert all(RULES_FILE in row(path).files or ENFORCEMENT_FILE in row(path).files for path in AWAY)


# ---------- the documents ----------

def test_config_md_s_table_is_the_column():
    """CONFIG.md's table of what the MCP instructions name, generated from the column: a row per value, the keys in
    the order of the table, never for every other key; and the keys the deviations line names, in its order"""
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "CONFIG.md").read_text(encoding="utf-8")
    for value in (ALWAYS, IF_NOT_DEFAULT):
        keys = ", ".join(f"`{key.path}`" for key in ROWS if key.instructions == value)
        assert f"| `{value}` | {keys} |\n" in text, value
    assert "| `never` | every other key |\n" in text
    assert "(" + ", ".join(f"`{path}`" for path in mcp_deviations.NAMED_HERE) + ")" in text
    assert f"`{mcp_deviations.more_words(0).replace('0', 'N')}`" in text
