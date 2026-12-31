"""The conformance tests of the kinds of findings in the documents and in what the program says of its settings
(stage S0 of the structure plan, list 1 in conformance.findings), generated from its rows.

For every kind: it has a row in each document table that lists findings or checks; `rules check --families` names the
settings that change it (its switch and its severity key; conformance.findings.settings); and the server's
instructions name those settings by the designer's rule Q9 (a setting at its default is not named, one away from its
default is named or counted and listed by enforcement_status's `deviations`, an `always` setting is named in every
summary).

The tables taken: GUIDE's "What Headrace checks" and "Features" (rows by the name of the check), CONFIG.md's "Violation
types" table of section 7 (rows by `type`), GUIDE's row of `explain_violation` in its table of MCP tools (which names
the types it explains), and docs/API.md's `Violation.type` comment, the one place that file enumerates the types (it
has no table of them). Where today's program or documents do not do what a demand says, the case is a named exception,
a strict xfail with the fact: since stage S2 the facts are entries of the program's table of kinds
(headrace.core_findings_facts), and EXCEPTIONS is derived from them."""
import copy
import re
from pathlib import Path

import pytest

from conformance.entry_calls import cli, instructions, tool
from conformance.finding_projects import PY_RULES, R_RULES, build, project_of
from conformance.findings import BY_NAME, NAMES, settings
from conformance.key_samples import set_key
from headrace.config_keys import ALWAYS, IF_NOT_DEFAULT, KEY_PATHS, NEVER, row
from headrace.core_findings_facts import cells, setting_cells
from test_mcp_deviations import STATED

ROOT = Path(__file__).resolve().parent.parent

# EXCEPTIONS derives its strict expected failures from FACTS of src/headrace/core_findings_facts.py (cells()); an entry is
# added only by the lead, with a reason, seen by an independent look (L2), and is written there.
EXCEPTIONS = cells()


def _cases(test: str, ids):
    def marks(case):
        reason = EXCEPTIONS.get((test, *case))
        return [pytest.mark.xfail(strict=True, reason=reason)] if reason else []
    return [pytest.param(*case, id="-".join(case), marks=marks(case)) for case in ids]


def _table(path: str, heading: str):
    """The first cells of the rows of the first table after the heading line `heading` in the document"""
    lines = (ROOT / path).read_text(encoding="utf-8").splitlines()
    start = lines.index(heading)
    rows, seen = [], False
    for line in lines[start + 1:]:
        if line.startswith("|"):
            seen = True
            rows.append(line.split("|")[1].strip())
        elif seen:
            break
    return rows[2:]  # without the header and its rule


def _name_cell(cell: str) -> str:
    return cell.strip("*` ")


# ---------- Each document table that lists findings or checks has a row for the kind ----------

def _row_in(path: str, heading: str, name):
    return name is not None and name in [_name_cell(cell) for cell in _table(path, heading)]


@pytest.mark.parametrize("name", _cases("readme-checks", [(n,) for n in NAMES]))
def test_readme_what_headrace_checks_has_a_row(name):
    assert _row_in("docs/GUIDE.md", "## What Headrace checks", BY_NAME[name].readme_check)


@pytest.mark.parametrize("name", _cases("readme-features", [(n,) for n in NAMES]))
def test_readme_features_has_a_row(name):
    assert _row_in("docs/GUIDE.md", "## Features", BY_NAME[name].readme_feature)


@pytest.mark.parametrize("name", _cases("config-types", [(n,) for n in NAMES]))
def test_config_md_violation_types_table_has_a_row(name):
    assert _row_in("CONFIG.md", "Violation types:", name)


def _config_levels(name: str):
    """The Level cell of the kind's row of CONFIG.md's "Violation types" table, or None"""
    lines = (ROOT / "CONFIG.md").read_text(encoding="utf-8").splitlines()
    start = lines.index("Violation types:")
    row = next((line for line in lines[start:] if line.startswith(f"| `{name}` |")), None)
    return None if row is None else row.split("|")[3]


_LEVEL = re.compile(r"\b(error|warning|info)\b")


@pytest.mark.parametrize("name", _cases("config-levels", [(n,) for n in NAMES]))
def test_config_md_violation_types_level_names_the_levels_of_the_kind(name):
    """The levels the Level cell names are those the list gives the kind: its default and the level of each case
    where it differs (Kind.severity_by_family), no more and no fewer (review of stream small, finding 7: a cell that
    gave side_effect as warning alone passed while a write into a read-only directory is an error)"""
    kind = BY_NAME[name]
    levels = {kind.severity} | {severity for _, severity, _ in kind.severity_by_family}
    assert set(_LEVEL.findall(_config_levels(name) or "")) == levels


def _explain_row() -> str:
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    return next(line for line in readme.splitlines() if line.startswith("| `explain_violation` |"))


@pytest.mark.parametrize("name", _cases("readme-explain", [(n,) for n in NAMES]))
def test_readme_explain_violation_row_names_it(name):
    assert f"`{name}`" in _explain_row()


def _api_violation_types():
    api = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    comment = re.search(r"^    type: str +# (.*)$", api, re.M).group(1)
    return [part.strip() for part in comment.split(",")]


@pytest.mark.parametrize("name", _cases("api-type", [(n,) for n in NAMES]))
def test_api_md_violation_type_names_it(name):
    assert name in _api_violation_types()


def test_the_document_lists_by_type_name_no_other_kind():
    """CONFIG.md's table, GUIDE's explain_violation row and API.md's comment name no type the list lacks"""
    config = {_name_cell(cell) for cell in _table("CONFIG.md", "Violation types:")}
    readme = set(re.findall(r"`([a-z_]+)`", _explain_row().split("|")[2].split(" violations and how")[0]))
    assert config | readme | set(_api_violation_types()) <= set(NAMES)


# ---------- The server's instructions and rules check name the settings that change it ----------

SETTING_CASES = list(setting_cells())


@pytest.fixture(scope="module")
def said(tmp_path_factory):
    """project -> (the instructions, the text of rules check --families) for the finding projects"""
    base = tmp_path_factory.mktemp("settings")
    found = {}
    for project in ("py", "r"):
        root = build(base, project)
        found[project] = (instructions(root), cli(root, "rules", "check", "--families")[1])
    return found


def _named(key: str, text: str) -> bool:
    """Whether text names the key: its dotted path, or a top-level key as a word in any case ("Layers: ...")"""
    # a top-level key as a word of its own, not the last part of a dotted key (dependency_cycles.layers is no layers)
    if "." in key:
        return key in text
    return re.search(rf"(?<![.\w]){key}\b", text, re.I) is not None


# The server's instructions follow the designer's rule Q9 (name the deviations, not the defaults; the lead's ruling of
# 2026-11-27 on the S0 facts A-15, A-23 and A-25, which this rule keeps): a key at its default is not named, an
# `always` key is named in every summary, and a key away from its default is named (by its path or by the words of the
# sentence that states it) or counted, and listed by enforcement_status's `deviations`; a key the column marks `never`
# (a list entry's level) is not named and is listed under its list
def _column(key: str) -> str:
    """The key's cell of the column instructions; the level inside r.implicit_globals is named when not its default"""
    return row(key).instructions if key in KEY_PATHS else IF_NOT_DEFAULT


def _rules_of(project: str) -> dict:
    return copy.deepcopy({"py": PY_RULES, "r": R_RULES}[project])


def _held(rules: dict, key: str) -> bool:
    node = rules
    for part in key.replace("[]", "").split("."):
        if not isinstance(node, dict) or part not in node:
            return False
        node = node[part]
    return True


# The words of the sentence that states a key, where they are not its path (STATED's, without the value it shows for
# r.artifacts: the R project allows output/**)
WORDS = {**STATED, "r.artifacts": "artifacts in "}


def _stated(key: str, text: str) -> bool:
    return _named(key, text) or WORDS.get(key, key) in text


@pytest.mark.parametrize("name,key", SETTING_CASES, ids=["-".join(case) for case in SETTING_CASES])
def test_the_server_instructions_name_a_setting_by_the_rule_of_q9(name, key, said):
    """A-15, A-23, A-25: a default project's instructions name no severity key, no switch of duplicate detection,
    duplicate bodies or the test-file check (each at its default), and state the R checks the rules set by the words
    of the R line"""
    text, rules = said[project_of(name)][0], _rules_of(project_of(name))
    if _column(key) == ALWAYS:
        assert _named(key, text)
    elif _held(rules, key):
        assert _stated(key, text)
    else:
        assert not _named(key, text)


# A value away from its default for each setting not away in its finding project already (a list entry's level in an
# entry of its list)
AWAY_SETTING = {
    "layers": [{"name": "core", "pattern": "core/**"}], "size.severity": "info", "size.container_severity": "error",
    "size.overrides[].severity": [{"pattern": "src/**", "severity": "info"}],
    "size.overrides[].container_severity": [{"pattern": "src/**", "container_severity": "error"}],
    "overrides[].severity": [{"pattern": "src/**", "severity": "info"}],
    "overrides[].container_severity": [{"pattern": "src/**", "container_severity": "error"}],
    "duplication.enabled": False, "duplication.severity": "info", "duplication.content.enabled": False,
    "duplication.content.severity": "error", "test_presence.enabled": False, "test_presence.severity": "error",
    "forbidden_patterns.severity": "info", "unused_imports.severity": "error",
    "forbidden_patterns.custom[].severity": [{"id": "todo", "regex": "TODO", "severity": "error"}],
    "r.implicit_globals.severity": {"enabled": True, "severity": "info"},
    "dependency_cycles.enabled": False, "dependency_cycles.severity": "warning",
}


def _away(project: str, key: str) -> dict:
    rules = _rules_of(project)
    if key in AWAY_SETTING:
        path = key.split("[]")[0] if "[]" in key else key.removesuffix(".severity") if key.startswith("r.") else key
        set_key(rules, path, AWAY_SETTING[key])
    return rules


def _listed_as(key: str) -> str:
    return key.split("[]")[0] if "[]" in key else "r.implicit_globals" if key.startswith("r.implicit") else key


@pytest.mark.parametrize("name,key", SETTING_CASES, ids=["-".join(case) for case in SETTING_CASES])
def test_a_setting_away_from_its_default_is_named_or_counted_and_listed(name, key, tmp_path):
    root = build(tmp_path, project_of(name), _away(project_of(name), key))
    text = instructions(root)
    if _column(key) == NEVER:
        assert not _named(key, text)
    else:
        assert _stated(key, text) or "more: ask enforcement_status" in text
    listed = [item["key"] for item in tool(root, "enforcement_status", {}).get("deviations", [])]
    assert _listed_as(key) in listed, listed


@pytest.mark.parametrize("name,key", _cases("rules-check", SETTING_CASES))
def test_rules_check_with_families_names_the_setting(name, key, said):
    assert _named(key, said[project_of(name)][1])


def test_the_instructions_have_no_expected_failure_left():
    """A-15, A-23 and A-25 are kept by Q9's rule, so they are no gaps: their entries are gone"""
    from headrace import core_findings_facts
    assert not hasattr(core_findings_facts, "INSTRUCTIONS_SILENT") and "instructions" not in core_findings_facts.FACTS


def test_the_kinds_without_settings_are_those_no_key_changes():
    assert [name for name in NAMES if not settings(name)] == ["naming", "parse_error", "file", "path",
                                                              "second_opinion",
                                                              "rules_file"]  # its level is its provider's


def test_the_reasons_of_the_level_keys_rules_check_does_not_name(said, tmp_path):
    """The facts of core_findings_facts.RULES_CHECK_SILENT for the level keys (second look of the review of S2, S3):
    no line of size.overrides, set or unset; the list forbidden_patterns.custom and the mapping r.implicit_globals are
    given, not the key inside them"""
    with_overrides = build(tmp_path, "py", {"size": {"max_file_lines": 40,
                                                     "overrides": [{"pattern": "src/**", "severity": "error"}]}})
    texts = [said["py"][1], cli(with_overrides, "rules", "check", "--families")[1]]
    alias = "size.overrides is read until the next tag"  # the deprecation info of the lint (answer 41), no view line
    assert all("size.overrides" not in line for text in texts for line in text.splitlines() if alias not in line)
    assert "forbidden_patterns.custom = " in said["py"][1] and "forbidden_patterns.custom[]" not in said["py"][1]
    assert "r.implicit_globals = " in said["r"][1] and "r.implicit_globals.severity" not in said["r"][1]
