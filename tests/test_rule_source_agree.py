"""rule_id and rule_source agree with the tables and with the other readers of a source (design-finding-source
section 1, tests 1, 2, 3 and 9): every finding of the conformance projects names a key of its kind's column, both keys
or neither; a size finding's source is its file's thresholds.sources entry; a per-language key's source is the one
`rules check --families` prints; every entry point gives the same two values for the same finding."""
import re

import pytest

from conformance.entry_calls import cli
from conformance.finding_runs import run_all
from conformance.result_calls import ONE_FILE
from headrace import Headrace
from headrace.config_keys import LANGUAGE, row
from headrace.core_findings import BY_NAME

# The messages of R's manifest findings, which no rule of the rules makes (ruling S2: always on, the project's
# manifest decides; CONFIG.md "Undeclared R packages")
R_MANIFEST = re.compile(r"^package '[^']+' is used but not declared in |^library\(\) in package code attaches ")


def rule_row(rule_id: str) -> str:
    """The id with the entries of its lists left out (layers[views].forbidden_dependencies[repositories] ->
    layers[].forbidden_dependencies[]): the form the findings table's column holds"""
    return re.sub(r"\[[^\]]*\]", "[]", rule_id)


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    return run_all(tmp_path_factory.mktemp("rule_source"))


# ---------- 1. Every finding names a key of its kind's column, both keys or neither ----------

def test_every_finding_of_the_conformance_projects_names_a_key_of_its_kinds_column(runs):
    checked = 0
    for variant in ("plain", "baseline"):
        for result in runs[variant].values():
            for v in result.violations:
                keys = {key for key in ("rule_id", "rule_source") if key in v.__dict__}
                column = BY_NAME[v.type].rule_ids
                if not column or (v.type == "dependency" and R_MANIFEST.match(v.message)):
                    assert keys == set(), (v.type, v.message)
                    continue
                assert keys == {"rule_id", "rule_source"}, (v.type, v.message)
                assert rule_row(v.rule_id) in column, (v.type, v.rule_id)
                assert isinstance(v.rule_source, str) and v.rule_source, (v.type, v.rule_id)
                checked += 1
    assert checked > 20


def test_each_key_of_the_column_is_a_key_of_the_table_of_keys():
    for kind in BY_NAME.values():
        for key in kind.rule_ids:
            assert row(key.rstrip("[]") if key.endswith("[]") else key), (kind.name, key)


def test_the_kinds_no_rule_makes_have_an_empty_column():
    # (a second opinion's finding names its origin, source, and no rule of the built-in engine: answer 40)
    assert [name for name, kind in BY_NAME.items() if not kind.rule_ids] == ["parse_error", "file", "path",
                                                                             "second_opinion", "rules_file"]


# ---------- 2. A size finding's source is its file's thresholds.sources entry ----------

def _project(tmp_path, rules, files):
    (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


_LONG = "def f():\n" + "    x = 1\n" * 12
_FAMILY_LIMITS = ("layers: []\nsize:\n  max_file_lines: 10\n  warn_function_lines: 4\n"
                  "languages:\n  python:\n    size:\n      max_function_lines: 6\n"
                  "overrides:\n  - pattern: 'src/entry.py'\n    max_function_lines: 8\n")


def test_every_size_finding_names_the_source_its_files_thresholds_give(tmp_path):
    root = _project(tmp_path, _FAMILY_LIMITS, {"src/plain.py": _LONG, "src/entry.py": _LONG})
    seen = 0
    for path in ("src/plain.py", "src/entry.py"):
        result = Headrace(str(root)).check_file(path)
        sources = result.thresholds["sources"]
        for v in result.violations:
            if v.type == "size":
                assert v.rule_source == sources[v.rule_id.split(".", 1)[1]], (path, v.rule_id)
                seen += 1
    assert seen >= 4


# ---------- 3. A per-language key's source is the one the view of rules check prints for the family ----------

_VIEW_RULES = ("layers: []\nnaming:\n  classes: PascalCase\nunused_imports:\n  enabled: true\n"
               "forbidden_patterns:\n  dangerous_calls: true\n"
               "languages:\n  python:\n    naming:\n      functions: camelCase\n    size:\n      max_file_lines: 8\n")
_VIEW_FILE = "import os\n\n\ndef do_thing(text):\n    return eval(text)\n\n\nclass bad_name:\n    pass\n"


def _view_sources(root):
    """key -> source of the python lines of `rules check --families`"""
    found = {}
    for line in cli(root, "rules", "check", "--families")[1].splitlines():
        match = re.search(r"python: (\S+) = .* \(([^;]+); (reach |the family's own value governs)", line)
        if match:
            found[match.group(1)] = match.group(2)
    return found


def test_the_source_of_a_per_language_key_is_the_one_the_view_prints(tmp_path):
    root = _project(tmp_path, _VIEW_RULES, {"src/a.py": _VIEW_FILE})
    view = _view_sources(root)
    seen = set()
    for v in Headrace(str(root)).check_file("src/a.py").violations:
        rule = v.__dict__.get("rule_id")
        if rule is None or "[" in rule or row(rule).scope != LANGUAGE:
            continue
        assert v.rule_source == view[rule], rule
        seen.add(rule)
    assert {"naming.functions", "naming.classes", "size.max_file_lines", "unused_imports.enabled",
            "forbidden_patterns.dangerous_calls", "test_presence.enabled"} <= seen


# ---------- 9. Every entry point gives the same two values for the same finding ----------

_STRUCTURED = ("api.check_file", "api.check_new_code", "api.check_bytes", "api.check_file_incremental",
               "api.auto_check", "api.check_before_write", "api.check_after_write", "api.safe_write",
               "api.safe_write_file", "api.check_naming", "api.safe_write.force", "cli.check.json", "cli.check.sarif",
               "cli.report.json", "mcp.check_file", "mcp.check_new_code", "mcp.pre_flight_check",
               "mcp.enforcement_check", "mcp.safe_write", "mcp.check_naming")


def test_every_entry_point_gives_the_same_two_values_for_the_same_finding(tmp_path):
    code = _VIEW_FILE + "".join(f"V_{i} = {i}\n" for i in range(4))
    pairs = {}
    for name in _STRUCTURED:
        root = _project(tmp_path / name, _VIEW_RULES, {"src/a.py": code})
        answer = ONE_FILE[name](root, "src/a.py", code)
        items = answer.get("violations") or (answer.get("check") or {}).get("violations") or []
        assert items, name
        for item in items:
            identity = (item["type"], item["message"])
            given = (item.get("rule_id"), item.get("rule_source"))
            assert given[0] is not None, (name, identity)
            assert pairs.setdefault(identity, given) == given, (name, identity)
    assert len(pairs) >= 6
