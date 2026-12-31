"""Step D4 of rules per language (the designer's third reply, D2 point 5 and D3 point 13; row R3-12 and the lead's
reading 3): a message that family rules produce names the level the value really comes from, per key: "using the value
of the shared rules" only where the shared rules set the value and it reaches the family, otherwise "using the
built-in defaults", so that the message of an invalid value agrees with the view's line for that key. A whole family
file that cannot be read names the built-in defaults when no shared rules reach the family, the entry that stands in
when there is one, and otherwise both levels with a pointer to rules check --families."""
import pytest

from headrace.cli_rules import lint_rules
from test_config_family_files import _files

SHARED_LEVEL, BUILT_IN = "using the value of the shared rules", "using the built-in defaults"
BOTH = "using the shared rules and the built-in defaults (key by key: headrace rules check --families)"


def _errors(root):
    return [f["message"] for f in lint_rules(root) if f["level"] == "error"]


def _view_source(root, family: str, key: str) -> str:
    line = next(f["message"] for f in lint_rules(root, families=True)
                if f["message"].startswith(f"{family}") and f": {key} = " in f["message"])
    return line.split(" (", 1)[1].split(";", 1)[0]


CASES = [  # (shared rules, the key with a wrong value in the go rules, the wrong value, the level expected)
    ({"size": {"max_file_lines": 400}}, "size.max_file_lines", 0, SHARED_LEVEL),
    ({"size": {"max_function_lines": 40}}, "size.max_file_lines", 0, BUILT_IN),  # the shared file does not set it
    ({}, "duplication.severity", "loud", BUILT_IN),
    ({"duplication": {"severity": "info"}}, "duplication.severity", "loud", SHARED_LEVEL),
    ({"naming": {"functions": "camelCase"}}, "naming.functions", 5, BUILT_IN),  # reaches the primary family only
    ({"naming": {"ignore": ["x"]}}, "naming.ignore", [1], SHARED_LEVEL),  # a list of which no entry is left
    ({}, "naming.ignore", [1], BUILT_IN),
]


@pytest.mark.parametrize("where", ["section", "file"])
@pytest.mark.parametrize("shared, key, bad, level", CASES)
def test_the_message_of_a_wrong_value_names_the_level_the_value_comes_from(tmp_path, where, shared, key, bad, level):
    section, name = key.split(".")
    rules = {section: {name: bad}, "size": {"max_function_lines": 70}} if section != "size" else {
        section: {name: bad, "max_function_lines": 70}}
    root = (_files(tmp_path, {**shared, "language": ["python", "go"], "languages": {"go": rules}}) if where == "section"
            else _files(tmp_path, {**shared, "language": ["python", "go"]}, go=rules))
    (root / "svc").mkdir()
    (root / "svc" / "main.go").write_text("package svc\n", encoding="utf-8")
    from headrace.config_keys import LOOSENS, row
    if row(key).on_wrong == LOOSENS:  # a refusal of the file that holds it (design K1, line A1)
        place = f"languages.go.{key}" if where == "section" else key
        assert any("a mistake in it would loosen the gate" in m and f"({place} at line " in m for m in _errors(root)), \
            _errors(root)
        return
    found = [m for m in _errors(root) if key in m]
    assert found and all(m.endswith(level) for m in found), found
    # the view's line for the key names the same level
    assert _view_source(root, "go", key) == ("built-in defaults" if level == BUILT_IN else ".headrace/rules.yaml")


@pytest.mark.parametrize("shared, entry, level", [
    (None, None, BUILT_IN),  # no shared file
    ({"naming": {"functions": "camelCase"}}, None, BUILT_IN),  # no shared key reaches go
    ({"size": {"max_file_lines": 300}}, None, BOTH),
    ({"size": {"max_file_lines": 300}}, {"size": {"max_function_lines": 70}}, "using languages.go of the shared rules"),
], ids=["no-shared-file", "nothing-reaches", "some-reach", "entry-stands-in"])
def test_a_whole_family_file_that_cannot_be_read_names_the_level_that_applies(tmp_path, shared, entry, level):
    """The lead's reading 3; reported once"""
    shared_rules = None if shared is None else {**shared, **({"languages": {"go": entry}} if entry else {})}
    root = _files(tmp_path, shared_rules, go="a: [\n")
    found = [m for m in _errors(root) if "rules.go.yaml" in m]
    assert len(found) == 1 and found[0].startswith(f"rules file cannot be parsed, {level}: .headrace/rules.go.yaml ("), \
        found
