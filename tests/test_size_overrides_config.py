"""size.overrides as the loader reads it (design A6 rulings 1-5; decisions "Batch 2, A6"): an ordered list of
mappings, each with one glob in pattern and any of the size keys. A wrong value of a key whose fallback can check less
(a list that is no list, an entry without pattern, a limit, a level) is a refusal: the rules file cannot be loaded
(design K1, line A1); a reason of the wrong type is dropped with a warning."""
import logging

import pytest

from headrace.config import ConfigManager
from headrace.config_keys import size_default


def _size_config(tmp_path, size_rules, caplog):
    rules = tmp_path / "rules.yaml"
    rules.write_text("size:\n" + size_rules, encoding="utf-8")
    with caplog.at_level("WARNING", logger="headrace"):
        size = ConfigManager(tmp_path, config_path=str(rules)).get_size_config()
    prefix = f"rules file {rules}: "
    return size, [r.getMessage().replace(prefix, "") for r in caplog.records if r.levelno >= logging.WARNING]


def _refused(messages) -> list:
    """The places the refusals among messages name (design K1, line A1), each as <place> at line <n>"""
    import re
    return [re.search(r"\((\S+ at line \d+) is ", message).group(1) for message in messages
            if message.startswith("rules file cannot be loaded, a mistake in it would loosen the gate: ")]


# ---------- Ruling 1: absent, null or [] ----------

def test_null_overrides_count_as_not_written(tmp_path, caplog):
    size, messages = _size_config(tmp_path, "  max_file_lines: 300\n  overrides:\n", caplog)
    assert size == {"max_file_lines": 300}
    assert messages == []


def test_empty_overrides_are_kept_without_a_warning(tmp_path, caplog):
    size, messages = _size_config(tmp_path, "  overrides: []\n", caplog)
    assert size == {"overrides": []}
    assert messages == []


# ---------- Ruling 2: a value that is not a list ----------

@pytest.mark.parametrize("value", ["'tests/**'", "{pattern: 'tests/**'}", "3", "true"])
def test_overrides_that_are_not_a_list_are_a_refusal(tmp_path, caplog, value):
    size, messages = _size_config(tmp_path, f"  max_file_lines: 300\n  overrides: {value}\n", caplog)
    assert size == {}
    assert _refused(messages) == ["size.overrides at line 3"]


# ---------- Ruling 3: an entry without a usable pattern ----------

@pytest.mark.parametrize("item", ["'tests/**'", "{max_file_lines: 900}", "{pattern: 3, max_file_lines: 900}",
                                  "{pattern: ' , ', max_file_lines: 900}", "{pattern: '', max_file_lines: 900}",
                                  "[a, b]", "null"])
def test_entry_without_a_pattern_string_is_a_refusal(tmp_path, caplog, item):
    size, messages = _size_config(tmp_path, "  overrides:\n    - {pattern: 'a/**', max_file_lines: 600}\n"
                                            f"    - {item}\n", caplog)
    assert size == {}
    assert len(_refused(messages)) == 1 and _refused(messages)[0].startswith("size.overrides[2]"), messages


def test_pattern_is_stripped_and_never_split_on_commas(tmp_path, caplog):
    size, messages = _size_config(tmp_path, "  overrides:\n    - {pattern: '  tests/**, docs/**  ', "
                                            "max_file_lines: 900}\n", caplog)
    assert size["overrides"] == [{"pattern": "tests/**, docs/**", "max_file_lines": 900}]
    assert messages == []


def test_entries_keep_their_order_and_every_valid_key(tmp_path, caplog):
    size, messages = _size_config(
        tmp_path,
        "  overrides:\n"
        "    - pattern: 'tests/**'\n      reason: test files are long by nature\n      max_file_lines: 1000\n"
        "      max_function_lines: 80\n      max_class_methods: 40\n      warn_file_lines: 900\n"
        "      warn_function_lines: 70\n      severity: info\n      container_severity: warning\n"
        "    - pattern: '**/__tests__/**'\n      severity: {file: info, function: error}\n", caplog)
    assert size["overrides"] == [
        {"pattern": "tests/**", "reason": "test files are long by nature", "max_file_lines": 1000,
         "max_function_lines": 80, "max_class_methods": 40, "warn_file_lines": 900, "warn_function_lines": 70,
         "severity": "info", "container_severity": "warning"},
        {"pattern": "**/__tests__/**", "severity": {"file": "info", "function": "error"}}]
    assert messages == []


# ---------- Ruling 4 (and answer 2): each key validated as at top level ----------

@pytest.mark.parametrize("key", ["max_file_lines", "max_function_lines", "max_class_methods"])
@pytest.mark.parametrize("value", ["0", "-5", "'many'", "1.5", "true", "null"])
def test_invalid_limit_of_an_entry_is_a_refusal(tmp_path, caplog, key, value):
    size, messages = _size_config(tmp_path, f"  overrides:\n    - {{pattern: 'tests/**', {key}: {value}}}\n", caplog)
    assert size == {}
    assert _refused(messages) == [f"size.overrides[1].{key} at line 3"]


@pytest.mark.parametrize("value", ["fatal", "3", "{file: fatal}", "{module: info}", "[info]"])
def test_invalid_severity_of_an_entry_is_a_refusal(tmp_path, caplog, value):
    size, messages = _size_config(tmp_path, f"  overrides:\n    - {{pattern: 'tests/**', severity: {value}}}\n",
                                  caplog)
    assert size == {}
    assert _refused(messages) == ["size.overrides[1].severity at line 3"]


@pytest.mark.parametrize("value", ["fatal", "3", "{file: info}"])
def test_invalid_container_severity_of_an_entry_is_a_refusal(tmp_path, caplog, value):
    size, messages = _size_config(
        tmp_path, f"  overrides:\n    - {{pattern: 'tests/**', container_severity: {value}}}\n", caplog)
    assert size == {}
    assert _refused(messages) == ["size.overrides[1].container_severity at line 3"]


@pytest.mark.parametrize("value", ["3", "[a]", "{a: b}"])
def test_reason_that_is_not_a_string_is_dropped_with_a_warning(tmp_path, caplog, value):
    size, messages = _size_config(
        tmp_path, f"  overrides:\n    - {{pattern: 'tests/**', reason: {value}, max_file_lines: 900}}\n", caplog)
    assert size["overrides"] == [{"pattern": "tests/**", "max_file_lines": 900}]
    assert messages == ["size.overrides item 1 ('tests/**'): reason should be a string, ignored"]


def test_the_item_number_counts_every_written_entry(tmp_path, caplog):
    _, messages = _size_config(tmp_path, "  overrides:\n    - 3\n    - {pattern: 'b/**', max_file_lines: x}\n",
                               caplog)
    assert _refused(messages) == ["size.overrides[1] at line 3", "size.overrides[2].max_file_lines at line 4"]


def test_an_invalid_top_level_value_is_a_refusal_that_takes_the_entries_with_it(tmp_path, caplog):
    size, messages = _size_config(tmp_path, "  max_file_lines: x\n  overrides:\n    - {pattern: 'a/**', "
                                            "warn_file_lines: 450}\n", caplog)
    assert size == {} and _refused(messages) == ["size.max_file_lines at line 2"]


# ---------- Ruling 5: soft thresholds against the entry's effective limit ----------

def test_own_soft_threshold_below_the_own_limit_is_kept(tmp_path, caplog):
    size, messages = _size_config(tmp_path, "  overrides:\n    - {pattern: 'a/**', max_file_lines: 1000, "
                                            "warn_file_lines: 800}\n", caplog)
    assert size["overrides"] == [{"pattern": "a/**", "max_file_lines": 1000, "warn_file_lines": 800}]
    assert messages == []


@pytest.mark.parametrize("key,limit_key,top,default", [  # without a written limit: the primary family's limit in
    ("warn_file_lines", "max_file_lines", 300, size_default("max_file_lines", "python")),  # effect, Python's here
    ("warn_function_lines", "max_function_lines", 30, size_default("max_function_lines", "python"))])  # (ruling 9)
def test_own_soft_threshold_is_compared_with_the_inherited_limit(tmp_path, caplog, key, limit_key, top, default):
    size, messages = _size_config(tmp_path, f"  {limit_key}: {top}\n  overrides:\n    - {{pattern: 'a/**', "
                                            f"{key}: {top}}}\n", caplog)
    assert size["overrides"] == [{"pattern": "a/**"}]
    assert messages == [f"size.overrides item 1 ('a/**'): {key} should be a positive integer less than "
                        f"{limit_key} ({top}), using the value of size"]
    # Without a top-level limit, the default one is inherited
    caplog.clear()
    size, messages = _size_config(tmp_path, f"  overrides:\n    - {{pattern: 'a/**', {key}: {default}}}\n", caplog)
    assert messages == [f"size.overrides item 1 ('a/**'): {key} should be a positive integer less than "
                        f"{limit_key} ({default}), using the value of size"]


def test_own_soft_threshold_not_below_the_own_limit_is_dropped(tmp_path, caplog):
    """Not below its limit, dropping it checks as much: a warning (a value that is no positive integer is a refusal)"""
    size, messages = _size_config(tmp_path, "  overrides:\n    - {pattern: 'a/**', max_function_lines: 80, "
                                            "warn_function_lines: 90}\n", caplog)
    assert size["overrides"] == [{"pattern": "a/**", "max_function_lines": 80}]
    assert messages == ["size.overrides item 1 ('a/**'): warn_function_lines should be a positive integer less "
                        "than max_function_lines (80), using the value of size"]


def test_own_soft_threshold_that_is_no_positive_integer_is_a_refusal(tmp_path, caplog):
    size, messages = _size_config(tmp_path, "  overrides:\n    - {pattern: 'a/**', max_function_lines: 80, "
                                            "warn_function_lines: 0}\n", caplog)
    assert size == {} and _refused(messages) == ["size.overrides[1].warn_function_lines at line 3"]


@pytest.mark.parametrize("limit", [300, 400])
def test_inherited_soft_threshold_not_below_the_entry_limit_gives_no_soft_threshold(tmp_path, caplog, limit):
    size, messages = _size_config(tmp_path, "  warn_file_lines: 400\n  overrides:\n    - {pattern: 'a/**', "
                                            f"max_file_lines: {limit}}}\n", caplog)
    assert size["overrides"] == [{"pattern": "a/**", "max_file_lines": limit}]
    assert messages == ["size.overrides item 1 ('a/**'): warn_file_lines (400) of size is not below "
                        f"max_file_lines ({limit}) of this override, no soft threshold applies"]


def test_inherited_soft_threshold_below_the_entry_limit_needs_no_warning(tmp_path, caplog):
    _, messages = _size_config(tmp_path, "  warn_file_lines: 400\n  overrides:\n    - {pattern: 'a/**', "
                                         "max_file_lines: 1000}\n", caplog)
    assert messages == []


def test_own_soft_threshold_hides_the_inherited_one(tmp_path, caplog):
    _, messages = _size_config(tmp_path, "  warn_file_lines: 400\n  overrides:\n    - {pattern: 'a/**', "
                                         "max_file_lines: 300, warn_file_lines: 250}\n", caplog)
    assert messages == []
