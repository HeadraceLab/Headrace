"""The deprecation entries of the table of keys (config_deprecated; the lead's ruling on the designer's answers 41 and
32): each names the old path, the path that replaces it (or none) and what reads the old key meanwhile; the info line
of rules check, the schema's deprecated mark and CONFIG.md's rows are derived from them."""
from pathlib import Path

from headrace.config_deprecated import DEPRECATED_KEYS, DeprecatedKey, deprecated_entry, deprecation_line, \
    written_deprecated
from headrace.config_keys import KEY_PATHS, ROWS

ROOT = Path(__file__).resolve().parent.parent


def test_each_size_overrides_row_has_a_deprecation_entry():
    old = [key.path for key in ROWS if key.path == "size.overrides" or key.path.startswith("size.overrides[].")]
    assert len(old) == 12  # max_nesting: the designer's answer 24; range_percent: design A
    entries = [entry for entry in DEPRECATED_KEYS if entry.old.startswith("size.overrides")]
    assert [entry.old for entry in entries] == old == [entry.old for entry in DEPRECATED_KEYS][:12]  # table order
    for entry in entries:
        assert entry.new == entry.old.replace("size.overrides", "overrides", 1) and entry.new in KEY_PATHS
        assert deprecated_entry(entry.old) is entry


def test_each_renamed_row_has_a_deprecation_entry_after_them():
    """The renamed section of the designer's answer 32 (config_keys.RENAMED_ROWS), each key once, after size.overrides"""
    from headrace.config_keys import RENAMED_ROWS
    assert [entry.old for entry in DEPRECATED_KEYS][12:] == [key.path for key in RENAMED_ROWS] == [
        "test_coverage", "test_coverage.enabled", "test_coverage.severity", "test_coverage.patterns"]
    assert written_deprecated({"test_coverage": {"enabled": False}}) == (deprecated_entry("test_coverage"),)


def test_every_old_path_is_a_row_of_the_table():
    from headrace.config_keys import RENAMED_ROWS, row
    assert {entry.old for entry in DEPRECATED_KEYS} <= KEY_PATHS | {key.path for key in RENAMED_ROWS}
    assert all(row(entry.old).path == entry.old for entry in DEPRECATED_KEYS)


def test_the_info_line_is_derived_from_the_entry():
    assert deprecation_line(deprecated_entry("size.overrides")) == (
        "size.overrides is read until the next tag; write the list as the top-level key overrides")
    assert deprecation_line(DeprecatedKey("size.max_score", None, "x")) == (
        "size.max_score is read until the next tag and has no replacement")
    assert deprecation_line(DeprecatedKey("naming.ignore", "naming.skip", "x")) == (
        "naming.ignore is read until the next tag; write the key as the key naming.skip")


def test_a_written_key_is_named_once_its_entry_keys_not_separately():
    assert written_deprecated({"size": {"overrides": [{"pattern": "a/**", "max_file_lines": 9}]}}) == (
        deprecated_entry("size.overrides"),)
    assert written_deprecated({"size": {"overrides": None}}) == ()
    assert written_deprecated({"overrides": []}) == ()


def test_the_schema_marks_every_deprecated_key():
    from headrace.config_schema import rules_schema
    entry = rules_schema()["properties"]["size"]["properties"]["overrides"]
    assert entry["deprecated"] is True and "replaced by overrides." in entry["description"]
    assert all(node.get("deprecated") is True for node in entry["items"]["properties"].values())


def test_config_md_s_rows_are_the_entries():
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    rows = "".join(f"| `{entry.old}` | {f'`{entry.new}`' if entry.new else 'no replacement'} | {entry.reads} |\n"
                   for entry in DEPRECATED_KEYS)
    assert "| Key | Replaced by | Read meanwhile |\n|------|------|------|\n" + rows in text
