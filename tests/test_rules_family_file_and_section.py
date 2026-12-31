"""Step D4 of rules per language (the designer's third reply, D2 points 3 and 6; rows R3-10 and R3-13): a family file
and a languages entry for the same family conflict only when both are sources (source_keys). Then the file
is used, the entry is not read and not linted, and one message says so (an error of rules check). A family file that
cannot be read, or sets no key, lets the entry stand in; the unreadable file is reported once, and there is no
conflict. languages: {go: null} and an entry with no keys are no source: no conflict."""
import pytest

from headrace.cli_rules import lint_rules
from test_config_family_files import _files, _manager

CONFLICT = "rules file .headrace/rules.yaml: languages.go is not read: rules.go.yaml is used"
ENTRY = {"size": {"max_file_lines": 7}, "naming": {"functions": "snake_case"}}


def _findings(root, *levels):
    return [f["message"] for f in lint_rules(root) if f["level"] in levels]


@pytest.mark.parametrize("content", ["a: [\n", "- 1\n", b"size: {max_file_lines: 9}\n\xff\n"],
                         ids=["unparsed", "not-a-mapping", "unreadable"])
def test_a_family_file_that_cannot_be_read_lets_the_entry_stand_in_reported_once_no_conflict(tmp_path, content):
    root = _files(tmp_path, {"languages": {"go": ENTRY}}, go=content)
    go = _manager(root).config["languages"]["go"]
    assert go == ENTRY and go.source is None  # the entry is used, named as the section
    errors = _findings(root, "error")
    assert len(errors) == 1 and ".headrace/rules.go.yaml" in errors[0] and CONFLICT not in errors


@pytest.mark.parametrize("content", ["", "# nothing yet\n", "{}\n", "size: {max_class_methods: 9}\n",
                                     "unused_imports: {enabled: true}\n", "naming: null\n"],
                         ids=["empty", "comment", "empty-mapping", "no-effect-key", "no-effect-section", "null"])
def test_a_family_file_that_sets_no_key_lets_the_entry_stand_in_no_conflict(tmp_path, content):
    root = _files(tmp_path, {"languages": {"go": ENTRY}}, go=content)
    go = _manager(root).config["languages"]["go"]
    assert go == ENTRY and go.source is None
    assert _findings(root, "error") == []
    assert all("languages.go" not in m for m in _findings(root, "warning"))


def test_both_sources_the_file_is_used_and_the_entry_is_not_read_nor_linted(tmp_path):
    entry = {"size": {"max_file_lines": 1, "nope": 2, "max_class_methods": 3}, "naming": {"functions": "snakecase"},
             "extra": 1, "unused_imports": {"enabled": True}}
    root = _files(tmp_path, {"languages": {"go": entry, "js": {"size": {"max_file_lines": 7}}}},
                  go={"size": {"max_function_lines": 80}})
    config = _manager(root).config
    assert config["languages"] == {"go": {"size": {"max_function_lines": 80}}, "js": {"size": {"max_file_lines": 7}}}
    assert config["languages"]["go"].source == ".headrace/rules.go.yaml"
    assert _findings(root, "error") == [CONFLICT]
    assert not [m for m in _findings(root, "warning", "info") if "languages.go" in m]


@pytest.mark.parametrize("entry", [None, {}, {"size": {"max_class_methods": 3}}], ids=["null", "no-keys", "no-effect"])
def test_an_entry_that_is_no_source_gives_no_conflict_beside_a_family_file(tmp_path, entry):
    root = _files(tmp_path, {"languages": {"go": entry}}, go={"size": {"max_function_lines": 80}})
    assert _manager(root).config["languages"]["go"] == {"size": {"max_function_lines": 80}}
    assert CONFLICT not in _findings(root, "error") and _findings(root, "error") == []
    if entry:  # an entry that writes keys is linted as before: here a key without effect for Go
        assert _findings(root, "warning") == [
            "languages.go.size.max_class_methods has no effect for the files of the family go"]


@pytest.mark.parametrize("content", ["", "a: [\n"], ids=["empty", "unparsed"])
def test_an_override_s_soft_threshold_meets_the_limit_of_the_entry_that_stands_in(tmp_path, content):
    """RW1: the limits an override entry may meet are those of the family's source: the entry, when its file is none"""
    shared = {"size": {"max_function_lines": 50, "overrides": [{"pattern": "svc/**", "warn_function_lines": 60}]},
              "languages": {"go": {"size": {"max_function_lines": 80}}}}
    root = _files(tmp_path, shared, go=content)
    assert _manager(root).config["size"]["overrides"][0].get("warn_function_lines") == 60
