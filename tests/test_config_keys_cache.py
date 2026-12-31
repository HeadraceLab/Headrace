"""The column "enters the cache" of the table of keys (design 0.3, sections 2.5 and 3, test 3, as the designer's
answer A4 words them): the flag means that the value a family sets would enter a scan cache or its key, and no
key with that flag is allowed in family rules. Established by reading the scan: the key of an entry of the
incremental and of the parallel cache (ProjectScanning._entry_key) holds the families of the project (the
language key, family_token), and the pair of thresholds the scan hashes function bodies at, or none when the body
check is off (DuplicationChecker.scan_thresholds: duplication.content.enabled, min_lines, min_tokens).
duplication.enabled carries no flag: only its shared value enters the key, as the default of
duplication.content.enabled (Follows), and a family's value changes no key, which the test of the key holds."""
import copy

import pytest
import yaml

from headrace import Headrace
from headrace.config_keys import ROWS, SHARED, Follows, row
from test_config_family_model import CASES

CACHE_KEYS = {"language", "duplication.content.enabled", "duplication.content.min_lines",
              "duplication.content.min_tokens"}
# The keys whose shared value is the default of a flagged key (the table's Follows), so that the shared value enters
# the key through it while a family's value does not
FOLLOWED_BY_A_FLAGGED_KEY = {key.default.path for key in ROWS if key.cache and isinstance(key.default, Follows)}


def test_the_column_names_the_keys_that_enter_the_cache():
    assert {key.path for key in ROWS if key.cache} == CACHE_KEYS


def test_no_key_that_enters_the_cache_is_allowed_in_family_rules():
    assert FOLLOWED_BY_A_FLAGGED_KEY == {"duplication.enabled"}
    for key in ROWS:
        if key.cache:
            assert key.scope == SHARED, key.path


def _key(root, rules: dict):
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    scanning = Headrace(str(root), baseline=False)._scanner
    return scanning._entry_key()


@pytest.fixture()
def root(tmp_path):
    (tmp_path / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (tmp_path / "b.go").write_text("package b\n\nfunc F() int {\n\treturn 1\n}\n", encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    return tmp_path


FLAGGED_VALUES = {"language": "go", "duplication.content.enabled": False, "duplication.content.min_lines": 3,
                  "duplication.content.min_tokens": 5, "duplication.enabled": False}


def _set(path: str, value) -> dict:
    parts = path.split(".")
    rules = value
    for part in reversed(parts):
        rules = {part: copy.deepcopy(rules)}
    return rules


def test_the_key_changes_with_every_flagged_key_and_with_no_per_language_key(root):
    base = _key(root, {})
    for path, value in FLAGGED_VALUES.items():
        assert _key(root, _set(path, value)) != base, path
    for path, (start, values) in CASES.items():
        if "[]" in path:
            continue
        section, name = path.split(".", 1)
        start_key = _key(root, start)
        for value in values:
            shared = copy.deepcopy(start)
            shared.setdefault(section, {})[name] = value
            if not row(path).cache and path not in FOLLOWED_BY_A_FLAGGED_KEY:
                assert _key(root, shared) == start_key, path
            own = {section: {name: value}}
            family = {**copy.deepcopy(start), "languages": {"go": own, "python": copy.deepcopy(own)}}
            assert _key(root, family) == start_key, path


def _all_results(root, rules) -> dict:
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    guard = Headrace(str(root), language="python,go", baseline=False)
    guard.scan_project()  # the scan and its caches under .headrace/cache
    return {rel: sorted((v.type, v.severity, v.message, v.line or 0) for v in guard.check_file(rel).violations)
            for rel in ("a.py", "b.go")}


def test_a_changed_family_section_changes_that_family_s_files_at_once_and_no_other(root, tmp_path_factory):
    """Design 0.3, test 8, for the section (D1): one working directory whose scan cache is kept from run to run,
    each run against a fresh copy with the same rules"""
    import shutil
    steps = [{}, {"languages": {"go": {"size": {"max_file_lines": 2}}}},
             {"languages": {"go": {"size": {"max_file_lines": 3}, "naming": {"functions": "snake_case"}}}}, {}]
    before = None
    for rules in steps:
        kept = _all_results(root, rules)
        fresh = tmp_path_factory.mktemp("fresh")
        shutil.copy(root / "a.py", fresh / "a.py")
        shutil.copy(root / "b.go", fresh / "b.go")
        (fresh / ".headrace").mkdir()
        assert kept == _all_results(fresh, rules)
        if before is not None:
            assert kept["a.py"] == before["a.py"]
            assert kept["b.go"] != before["b.go"]
        before = kept
