"""The words of a shared-only key met in a family file (item 5 of stream tail-5, from second-opinion): a key that the
shared rules alone hold ends its message with what is in effect instead. A section (a key whose default is the
defaults of its keys) is named as a section, as `second_opinion` already was; a key that is a value keeps the words
"the level in effect is ..." byte for byte. One table of words gives them (config_family.IN_EFFECT_WORDS)."""
import pytest
import yaml

from conformance.entry_calls import cli

LEAD = "is shared by every language and is read from the shared rules only, ignored; "
LEVEL = {True: "the level in effect is the shared rules", False: "the level in effect is the built-in defaults"}

# path -> a valid value, the shared file's and the family file's alike: every shared-only key a family file can hold
# (the table holds them, test_every_shared_only_key_is_here), the second opinion apart (its own test)
VALUES = {"version": 1, "layers": [], "scope": ["src/**"], "exemptions": [], "overrides": [], "project": {"name": "x"},
          "forbidden_packages": [], "import_roots": ["."], "installed_names": ["redis"], "language": "python", "size.max_score": 50, "size.overrides": [],
          "duplication.max_score": 50, "dependency_cycles.layers": True, "languages": {"python": {}},
          "enforcement": {"enabled": True}, "scan": {"detect_by_files": False}, "baseline": {"enabled": True},
          "duplication.content": {"enabled": True}}
# A section is a key whose value holds keys, by the table's kind: a mapping, a list of entries, the family rules of
# languages (the lead's ruling on N2 of the review); every other kind is a value (project: "any")
SECTION_KINDS = ("mapping", "list", "family rules")


def is_section(path):
    from headrace.config_keys import row
    return row(path).kind in SECTION_KINDS


def test_every_shared_only_key_is_here():
    from headrace.config_keys import FAMILY_SECTIONS, SHARED, children, family_keys, row
    top = {name for name in children("") if row(name).scope == SHARED}
    inner = {f"{section}.{name}" for section in FAMILY_SECTIONS for name in children(section)
             if name not in family_keys(section)}
    assert set(VALUES) | {"second_opinion"} == top | inner
    assert {path for path in VALUES if is_section(path)} >= {"layers", "exemptions", "overrides", "languages"}
    assert not is_section("project")


def nested(path, value):
    head, _, rest = path.partition(".")
    return {head: nested(rest, value) if rest else value}


def tail(path, shared):
    if is_section(path):
        return f"the {path} section in effect is that of the " + ("shared rules" if shared else "built-in defaults")
    return LEVEL[shared]


def line_of(tmp_path, path, shared, written=None):
    """The line rules check gives of path written in a family file as written (a null: not written, so said, not
    refused), the shared rules writing VALUES[path] where shared"""
    root = tmp_path / "p"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.python.yaml").write_text(yaml.safe_dump(nested(path, written)), encoding="utf-8")
    if shared:
        (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(nested(path, VALUES[path])), encoding="utf-8")
    out = cli(root, "rules", "check")[1]
    return next(line for line in out.splitlines() if f"rules.python.yaml: {path} is shared" in line)


@pytest.mark.parametrize("shared", [False, True], ids=["unset", "shared"])
@pytest.mark.parametrize("path", sorted(VALUES))
def test_a_section_is_named_as_a_section_and_a_value_keeps_its_words(tmp_path, path, shared):
    """A null, which is not written, is said as not read, in the words of what is in effect"""
    line = line_of(tmp_path, path, shared)
    assert line.endswith(f": {path} {LEAD}{tail(path, shared)}"), line


@pytest.mark.parametrize("path", sorted(VALUES))
def test_a_shared_only_key_in_a_family_file_is_a_refusal_whatever_its_value(tmp_path, path):
    """A key the shared rules alone hold, written in a family file, refuses that file whatever its value (the
    designer's letter 3 (b) of 2026-12-23: "(b) is the structural case")"""
    root = tmp_path / "p"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.python.yaml").write_text(yaml.safe_dump(nested(path, VALUES[path])), encoding="utf-8")
    out = cli(root, "rules", "check")[1]
    assert any(line.startswith("error: rules file cannot be loaded: .headrace/rules.python.yaml (" + path)
               for line in out.splitlines()), out


def test_one_table_gives_the_words():
    from headrace.config_family import IN_EFFECT_WORDS, in_effect_words
    assert in_effect_words("second_opinion", False) == "no second opinion is in effect"
    assert in_effect_words("second_opinion", True) == "the second opinion in effect is that of the shared rules"
    assert in_effect_words("scope", True) == LEVEL[True] and in_effect_words("scope", False) == LEVEL[False]
    assert in_effect_words("scan", True) == tail("scan", True)
    assert set(IN_EFFECT_WORDS) == {"value", "section", "second_opinion"}
