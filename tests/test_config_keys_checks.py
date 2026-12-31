"""The families column of the table of keys and the cells of the table of languages state one fact twice for a key
that belongs to one check: the families the key has an effect for are the families the check runs for (review of
stage S6, finding 11: "methods per class runs for Python only" is in language_checks' cells and in the families of
size.max_class_methods, and nothing tied the two).

Generated from the tables: a kind of finding made by one check of the table of languages ties its settings (its
switch and every key that sets its level) and its section to that check; the size limits, which the one kind size
shares among three checks, are tied each to its check by SIZE_LIMIT_CHECKS, the one link the tables do not hold.
"""
import pytest

from headrace.config_keys import KEY_PATHS, row
from headrace.core_findings import KINDS, _families, settings
from headrace.language_checks import CHECK_NAMES, families_running

# The size limits and soft thresholds, each with the check of the table of languages that applies it
SIZE_LIMIT_CHECKS = {"max_file_lines": "file length", "warn_file_lines": "file length",
                     "max_function_lines": "function length", "warn_function_lines": "function length",
                     "max_class_methods": "methods per class"}


def _ties():
    """(key, check) for every key of the table of keys that belongs to one check"""
    ties = {}
    for kind in KINDS:
        if len(kind.runs_as) != 1:
            continue
        for path in (*settings(kind.name), kind.section):
            if path in KEY_PATHS:
                ties[path] = kind.runs_as[0]
    for name, check in SIZE_LIMIT_CHECKS.items():
        for path in (f"size.{name}", f"size.overrides[].{name}"):
            ties[path] = check
    return ties


TIES = _ties()


def test_the_links_name_checks_and_keys_of_the_tables():
    assert set(SIZE_LIMIT_CHECKS.values()) <= set(CHECK_NAMES)
    assert {f"size.{name}" for name in SIZE_LIMIT_CHECKS} <= KEY_PATHS
    # the two keys of the review's finding are tied
    assert TIES["size.max_class_methods"] == "methods per class" and TIES["unused_imports.enabled"] == "unused imports"


@pytest.mark.parametrize("path, check", sorted(TIES.items()))
def test_a_key_of_one_check_has_an_effect_for_the_families_the_check_runs_for(path, check):
    families = families_running(check) if check in CHECK_NAMES else _families(check)
    assert row(path).families == families, (path, check)
