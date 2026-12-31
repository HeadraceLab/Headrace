"""Documentation of the last 0.1.1 corrections: how forbidden_patterns resolves names scope by scope (with the order
of bindings within a scope as a known limitation, and the JS/TS rule for a block on a later line); the forbidden_packages
items dropped for commas and wildcards; the parse fallback and the string annotations of UnusedImportsChecker; and
the rules check findings for commas in list items and the paths in error findings."""
from pathlib import Path

import _changelog

ROOT = Path(__file__).resolve().parent.parent


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _config_section(number):
    text = _read("CONFIG.md")
    start = text.index(f"\n## {number}. ")
    end = text.find("\n## ", start + 1)
    return text[start:end if end >= 0 else len(text)]


def _changelog_section():
    return _changelog.section("internal 0.1.1")


# ---------- forbidden_patterns: names resolve scope by scope ----------

def test_config_section_11_explains_scope_by_scope_resolution():
    section = _config_section(11)
    for phrase in ("scope by scope", "its own imports and bindings", "class body",
                   "Decorators, default values, and annotations", "first iterable of a comprehension",
                   "def run(exec, x=exec('ls'))"):
        assert phrase in section, phrase


def test_config_section_11_states_the_order_within_a_scope_as_a_known_limitation():
    """The limit as it stands since design K10, line A1: the scope that holds a call is read in the order of the text,
    so a binding no longer counts for a call written before it there; what stays a limit is the scope around a
    function, read as it stands when its own body has been built"""
    section = _config_section(11)
    assert "**Known limitation**" in section
    assert "including a call written before it" not in section
    assert "without modelling which branch ran or when the function is called" in section


def test_config_section_11_states_the_js_rule_for_a_block_on_a_later_line():
    section = _config_section(11)
    assert "on a later line" in section and "`function`" in section and "`static`" in section


def test_changelog_states_scope_by_scope_resolution():
    assert "scope by scope" in _changelog_section()


# ---------- forbidden_packages: items with a comma or a wildcard ----------

def test_config_section_2_states_that_items_with_a_comma_or_a_wildcard_are_dropped():
    section = _config_section(2)
    assert "a comma or a wildcard (`*`, `?`, `[`)" in section
    # a refusal since design K1, line A1, as the program does
    assert ("any other item that is not a package name, is a refusal (section 1, \"Error handling\"): the rules file "
            "cannot be loaded, and its error names the key, its line and the value") in section


def test_config_section_1_error_table_lists_commas_and_wildcards():
    row = next(line for line in _config_section(1).splitlines() if line.startswith("| `forbidden_packages`"))
    assert "commas, or wildcards (`*`, `?`, `[`)" in row, row


def test_changelog_states_that_items_with_a_comma_or_a_wildcard_are_dropped():
    assert "invalid forbidden_packages items ignored: 'a,b', 'x*'" in _changelog_section()


# ---------- UnusedImportsChecker ----------

def _api_unused_imports_entry():
    return next(line for line in _read("docs/API.md").splitlines() if line.startswith("- `UnusedImportsChecker`"))


def test_api_states_how_unused_imports_parses_without_a_tree():
    entry = _api_unused_imports_entry()
    assert "`headrace.checkers.base.parse_python`" in entry, entry
    assert "code that does not parse yields an empty list" in entry, entry


def test_config_section_12_states_that_literal_and_annotated_metadata_strings_are_values():
    section = _config_section(12)
    assert "`Literal[...]`" in section and "`Annotated[...]`" in section
    assert "`def f(x: Literal['os'])`" in section


# ---------- rules check: commas in list items, paths in errors ----------

def test_config_section_1_names_comma_items_that_match_no_file():
    section = _config_section(1)
    assert "that contains a comma and matches no file" in section
    assert "an item of a layer's `pattern` list" in section


def test_config_section_1_states_how_findings_name_the_rules_file():
    section = _config_section(1)
    assert "Findings name the rules file by its path relative to the project root" in section


def test_config_section_10_no_longer_warns_about_items_that_match_files():
    section = _config_section(10)
    assert "the warning can be left as it is" not in section
    assert "an item that matches files gets no such warning" in section


def test_changelog_names_comma_items_that_match_no_file():
    assert "contain a comma and match no file" in _changelog_section()


# ---------- rules check: ignore patterns ----------

def test_config_section_1_lists_no_ignore_pattern_that_cannot_be_compiled():
    section = _config_section(1)
    assert "`duplication.ignore` pattern that cannot be compiled" not in section


def test_changelog_states_how_rules_check_names_the_rules_file():
    assert "findings name the rules file by its project-relative path" in _changelog_section()
