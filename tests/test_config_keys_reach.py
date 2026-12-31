"""The reach column of the table of keys (design 0.3, section 2.2; ruling V3): for each per-language key, the families
the shared file's value reaches. The characterization test, generated from the column, sets each key in the shared
rules of a project of every family whose primary language is Go and sees which families' sample files change: those
the column admits, and no other. The shared value of a key reaches family F when the reach is all, when F is the
primary family, or, for primary+py/js, when F is Python or JavaScript/TypeScript."""
import copy

import pytest
import yaml

from _family_samples import PROBE_FILES, probe_findings
from _family_samples import COPIES, R_DESCRIPTION, SAMPLES
from headrace import Headrace
from headrace.config_keys import ALL_REACH, LANGUAGE, PRIMARY, PRIMARY_PY_JS, REACHES, ROWS, reaches, row
from test_config_family_model import CASES, FUNCTION_KEYS, NAMED, TREE_SITTER_LENGTHS, _tree_sitter

PRIMARY_FIRST = ",".join(["go"] + [language for language, _, _ in SAMPLES.values() if language != "go"])


def test_the_reach_column_holds_the_three_measured_kinds():
    assert REACHES == (PRIMARY, PRIMARY_PY_JS, ALL_REACH) == ("primary", "primary+py/js", "all")
    reach = {key.path: key.reach for key in ROWS if key.reach is not None}
    assert {path for path, value in reach.items() if value == PRIMARY} == {
        "naming.files", "naming.classes", "naming.functions", "naming.constants", "naming.macros",
        "naming.namespaces", "naming.enum_cases", "naming.variables"}
    assert {path for path, value in reach.items() if value == PRIMARY_PY_JS} == {"test_presence.patterns"}
    # every per-language key outside a list entry has a reach; a shared-only key and a section have none
    assert set(reach) == {key.path for key in ROWS if key.scope == LANGUAGE and key.kind != "mapping"
                          and "[]" not in key.path} | {"r.implicit_globals", "r.artifacts", "r.require"}
    assert all(key.reach is None for key in ROWS if key.scope != LANGUAGE)


def test_reaches_admits_by_the_formula():
    assert reaches(ALL_REACH, "cpp", "go") and reaches(PRIMARY, "go", "go") and not reaches(PRIMARY, "python", "go")
    assert reaches(PRIMARY_PY_JS, "python", "go") and reaches(PRIMARY_PY_JS, "js", "go")
    assert reaches(PRIMARY_PY_JS, "jvm", "jvm") and not reaches(PRIMARY_PY_JS, "rust", "go")


@pytest.fixture(scope="module")
def root(tmp_path_factory):
    base = tmp_path_factory.mktemp("reach")
    for rel, text in [*((rel, text) for _, rel, text in SAMPLES.values()), *COPIES.items(), R_DESCRIPTION,
                      *PROBE_FILES.items()]:
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text, encoding="utf-8")
    (base / ".headrace").mkdir()
    return base


def _results(root, rules: dict) -> dict:
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    guard = Headrace(str(root), language=PRIMARY_FIRST, baseline=False)
    found = {family: sorted((v.type, v.severity, v.message, v.suggestion or "", v.line or 0)
                            for v in guard.check_file(rel).violations) for family, (_, rel, _) in SAMPLES.items()}
    return {family: found[family] + probed for family, probed in probe_findings(guard).items()}


def _with_shared(base: dict, path: str, value) -> dict:
    rules = copy.deepcopy(base)
    section, name = path.split(".", 1)
    rules.setdefault(section, {})[name] = copy.deepcopy(value)
    return rules


@pytest.mark.parametrize("path", sorted(key.path for key in ROWS if key.reach is not None))
def test_a_shared_value_reaches_the_families_of_its_reach_and_no_other(root, path):
    base_rules, values = CASES[path]
    base = _results(root, base_rules)
    key = row(path)
    changed = set()
    for value in values:
        found = _results(root, _with_shared(base_rules, path, value))
        changed |= {family for family in SAMPLES if found[family] != base[family]}
    expected = {family for family in key.families if reaches(key.reach, family, "go")}
    expected -= {family for family in expected if (path, family) in NAMED}
    if path in FUNCTION_KEYS and not _tree_sitter():
        expected -= TREE_SITTER_LENGTHS
    assert changed == expected, (sorted(expected - changed), sorted(changed - expected))
