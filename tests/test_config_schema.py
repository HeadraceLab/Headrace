"""The JSON Schema of the rules file, the family files and .headrace/enforcement.json, generated from the table of keys
(headrace.config_schema; brief schema of 2026-11-24, items 1 to 3): every key of the table is in the schema and the
schema names no key the table does not hold (item 4c), the mapping from kind to schema is one table, the generator
names no key, section or family of its own, the command prints the schema, and the committed copies under schemas/
are the generator's output."""
import ast
import json
import re
from pathlib import Path

import pytest

from conformance.schema_subset import KEYWORDS, TYPES, errors, keywords_used
from headrace.config_keys import (ENFORCEMENT_FILE, FAMILIES, KINDS, LANGUAGE, REQUIRED, ROWS, RULE_POSITION, RULES_FILE,
                                Follows, _Mark, row)

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "headrace"


def _schemas():
    from headrace.config_schema import enforcement_schema, family_schema, rules_schema
    return {"rules": rules_schema(), "enforcement": enforcement_schema(),
            **{f"family {family}": family_schema(family) for family in FAMILIES}}


def _nodes(schema, prefix=""):
    """(path, node) for each key a schema names, the keys of a list entry written with [] (layers[].name); the
    alternatives of a value (anyOf) are followed, so a key in either form counts. Below a key of the kind family rules
    the names are families, whose rules the family schemas hold (tests/test_config_schema_languages.py)"""
    for name, node in schema.get("properties", {}).items():
        path = f"{prefix}{name}"
        yield path, node
        if not (path in {key.path for key in ROWS} and row(path).kind == "family rules"):
            yield from _inner(node, path)


def _inner(node, path):
    for alternative in node.get("anyOf", ()):
        yield from _inner(alternative, path)
    if "properties" in node:
        yield from _nodes(node, f"{path}.")
    if isinstance(node.get("items"), dict):
        for entry in [node["items"], *node["items"].get("anyOf", ())]:
            yield from _nodes(entry, f"{path}[].")


def _paths(schema):
    return {path for path, _ in _nodes(schema)} - {"append"} - {path for path, _ in _nodes(schema)
                                                                if path.endswith(".append")}


def _expected(test):
    from headrace.config_keys import RENAMED_ROWS  # the old rows of a renamed section, in the schema too (answer 32)
    return {key.path for key in ROWS + RENAMED_ROWS if test(key)}


# ---------- (c) every key of the table is in the schema, and no other ----------

def test_the_rules_schema_names_every_key_of_the_rules_file_and_no_other():
    assert _paths(_schemas()["rules"]) == _expected(lambda key: RULES_FILE in key.files)


def test_the_enforcement_schema_names_every_key_of_enforcement_json_and_no_other():
    assert _paths(_schemas()["enforcement"]) == _expected(lambda key: ENFORCEMENT_FILE in key.files)


@pytest.mark.parametrize("family", FAMILIES)
def test_a_family_schema_names_every_key_family_rules_may_hold_and_no_other(family):
    """A family file holds the keys the table marks per language (the scope column), at every depth below a key with
    an effect for the family (below one without, rules check reads nothing and the schema takes any value, review F1)"""
    def above(path):
        return [path[:end] for end in range(len(path)) if path[end] == "."]

    def with_effect(path):
        return all(family in row(parent.removesuffix("[]")).families for parent in above(path))
    expected = _expected(lambda key: RULES_FILE in key.files and key.scope == LANGUAGE and with_effect(key.path))
    assert {path for path in _paths(_schemas()[f"family {family}"]) if not path.endswith("append")} == expected


# ---------- what each key's schema holds ----------

def _row_nodes(name):
    found = {}
    for path, node in _nodes(_schemas()[name]):
        found.setdefault(path, node)
    return found


@pytest.mark.parametrize("name", ["rules", "enforcement", "family go"])
def test_each_key_carries_its_section_of_config_md_and_its_default(name):
    for path, node in _row_nodes(name).items():
        if path.endswith("append") or path not in {key.path for key in ROWS} or (
                name.startswith("family") and name.split()[1] not in row(path).families):
            continue
        key = row(path)
        assert key.doc in node["description"], path
        if isinstance(key.default, (_Mark, Follows)):
            assert "default" not in node, path
            words = key.default.name if isinstance(key.default, _Mark) else f"the value of {key.default.path}"
            assert words in node["description"], path
        elif name.startswith("family"):  # an absent key takes the level below (review F12): the built-in in words
            family = name.split()[1]
            assert "default" not in node and f"built-in default {json.dumps(key.default_for(family))}" in node[
                "description"]
        elif key.family_defaults:  # a size limit (design A): each family's value in words, no one default
            assert "default" not in node and "each language family's built-in value" in node["description"], path
        else:
            assert node["default"] == key.default, path


def test_the_keys_of_a_list_entry_that_the_entry_needs_are_required():
    nodes = _row_nodes("rules")
    for key in ROWS:
        if "[]." in key.path and RULES_FILE in key.files:
            entry = nodes[key.path.rsplit("[].", 1)[0]]["items"]
            entry = entry if "properties" in entry else entry["anyOf"][0]
            # A rule's name falls back to its position, and its absence is an error of rules check: required too
            needed = key.default is REQUIRED or key.default is RULE_POSITION
            assert (key.path.rsplit(".", 1)[1] in entry.get("required", ())) == needed, key.path


def test_a_choice_is_an_enum_of_the_row_s_choices():
    for name in ("rules", "enforcement"):
        nodes = _row_nodes(name)
        for key in ROWS:
            if key.choices and key.path in nodes:
                assert nodes[key.path]["enum"] == list(key.choices)


def test_every_schema_is_draft_2020_12_and_uses_only_the_subset_the_tests_validate():
    for name, schema in _schemas().items():
        assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema", name
        assert keywords_used(schema) <= KEYWORDS, (name, sorted(keywords_used(schema) - KEYWORDS))
        assert errors(schema, {}) == [], name  # an empty mapping is valid
        assert (errors(schema, None) == []) == (name != "enforcement"), name  # an empty YAML file (review F9)


def test_every_type_written_is_a_json_type_and_every_pattern_compiles():
    def walk(node):
        if isinstance(node, dict):
            for keyword, value in node.items():
                if keyword in ("properties", "$defs"):  # names, not keywords
                    for inner in value.values():
                        walk(inner)
                    continue
                if keyword in ("default", "enum"):  # values
                    continue
                elif keyword == "type":
                    assert set(value if isinstance(value, list) else [value]) <= set(TYPES)
                elif keyword == "pattern":
                    re.compile(value)
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)
    for schema in _schemas().values():
        walk(schema)


def _constants(path: Path):
    """The string constants of a module's code (its docstrings left out)"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                  if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body
                  and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
    return {node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings}


def _vocabulary() -> set:
    """The schema's vocabulary, the kinds of the table (the keys of the one table from kind to schema) and the documents
    the command prints (named by the brief): words of their own though some are keys' names too"""
    from headrace.config_schema import DOCUMENTS
    return {word.casefold() for word in KEYWORDS | set(TYPES) | set(KINDS) | set(DOCUMENTS)}


def _table_names() -> set:
    """What would name a key, a section or a family (casefolded): each part of a path, a whole path with or without its
    [], a path followed by . or [] (a prefix), a section heading of CONFIG.md (the doc column), a family's name; less
    the vocabulary"""
    names = {part.removesuffix("[]") for key in ROWS for part in key.path.split(".")} | set(FAMILIES)
    for key in ROWS:
        for path in (key.path, key.path.replace("[]", "")):
            names |= {path, f"{path}.", f"{path}[]"}
        names.add(key.doc)
    return {name.casefold() for name in names} - _vocabulary()


# The words of the command (cli_rules_schema.py) that are fragments of a heading or of a key's name and words of their
# own there: the action rules check, the argument path, the format json, the word that joins two options in a refusal
COMMAND_WORDS = frozenset(("check", "path", "json", " and "))
_TWO_LETTERS = re.compile(r"[^\W\d_]{2}")


def _names_the_table(text: str) -> bool:
    """Whether a string constant names a key, a section or a family: a whole name (_table_names), or a fragment of one
    (AZL-40 (b)), a text with two letters in a row that is a part of a key's path, of a heading or of a family's name,
    such as a suffix (_lines) or some words of a heading (Size limits); less the vocabulary and the command's words.
    A known limit (review F8): a key named through a regular expression, such as r"_lines$" or r"Size\\s+limits", is
    neither a name nor a fragment of one, and is not seen; tests/test_config_schema_bounds.py catches such a key only
    where the generator gives it a bound or a choice list of its own"""
    folded = text.casefold()
    if folded in _table_names():
        return True
    if folded in _vocabulary() or text in COMMAND_WORDS or not _TWO_LETTERS.search(folded):
        return False
    return any(folded in name.casefold() for key in ROWS for name in (key.path, key.doc)) or any(
        folded in family for family in FAMILIES)


def _named(path: Path) -> list:
    return sorted(text for text in _constants(path) if _names_the_table(text))


_GENERATOR = ("config_schema.py", "config_schema_kinds.py", "cli_rules_schema.py")


def test_the_generator_names_no_key_section_or_family_of_its_own():
    """Nothing is listed twice: the generator reads the keys, sections and families from the table"""
    for module in _GENERATOR:
        assert _named(SRC / module) == [], module


_REGEX_LIMIT = "a known limit of the scan: a key named through a regular expression is not seen (review F8)"


@pytest.mark.parametrize("text", ["duplication.content.min_lines", "size.", "layers[]", "4. Size limits (`size`)",
                                  "Go", "_lines", "Size limits", "content.min", "sharp",
                                  *(pytest.param(text, marks=pytest.mark.xfail(strict=True, reason=_REGEX_LIMIT))
                                    for text in (r"_lines$", r"Size\s+limits"))])
def test_the_place_scan_sees_a_whole_name_and_a_fragment_of_one(text, tmp_path):
    """The review's mutations: a key named in the generator by its dotted path, a prefix, a heading or a family
    written in another case is found (F5), and so is one named by a suffix of its path, by some words of its heading,
    by the middle of its path or by a part of a family's name (second look, point 4: key.path.endswith("_lines") and
    "Size limits" in key.doc). The known limit: a key named through a regular expression (re.search(r"_lines$",
    key.path)) is not seen (review F8; the lead's ruling states it here and in _names_the_table)"""
    (tmp_path / "m.py").write_text(f"def f(key):\n    return key.path == {text!r}\n", encoding="utf-8")
    assert _named(tmp_path / "m.py") == [text]


def test_the_command_s_words_are_fragments_the_command_holds_and_no_other_fragment_is_passed_over():
    """Each word the scan passes over is a constant of the command that the scan would name without the list, so a
    word the command drops leaves the list too; a text of one letter or of no letter names nothing"""
    constants = set().union(*(_constants(SRC / module) for module in _GENERATOR))
    assert COMMAND_WORDS <= constants
    for word in COMMAND_WORDS:
        assert any(word.casefold() in name.casefold() for key in ROWS for name in (key.path, key.doc)), word
    assert not _names_the_table("s") and not _names_the_table("[]") and not _names_the_table(", ")


def test_every_property_of_every_schema_has_a_description():
    """Every key an editor shows explains itself (review F10): the rows' keys, the append form, each family under
    languages"""
    def walk(node, where):
        if isinstance(node, dict):
            for name, sub in node.get("properties", {}).items():
                assert "description" in sub, f"{where}.{name}"
            for keyword, sub in node.items():
                if keyword in ("properties", "$defs"):
                    for name, inner in sub.items():
                        walk(inner, f"{where}.{name}")
                elif keyword not in ("default", "enum"):
                    walk(sub, where)
        elif isinstance(node, list):
            for item in node:
                walk(item, where)
    for name, schema in _schemas().items():
        walk(schema, name)


# ---------- the command and the committed copies ----------

def test_every_committed_copy_is_the_generator_s_output():
    """A copy that differs fails with the command that writes it again, one line per copy"""
    from headrace.config_schema import COPIES_DIR, copies, regenerate_command, schema_text
    stale = [regenerate_command(name, document, family) for name, document, family in copies()
             if not (ROOT / COPIES_DIR / name).is_file()
             or (ROOT / COPIES_DIR / name).read_text(encoding="utf-8") != schema_text(document, family)]
    assert stale == [], "a committed schema differs from the generator; in the repository, run:\n" + "\n".join(stale)
    # beside them lies the schema of a second opinion's answer, which no file of a project is described by
    # (tests/test_core_second_opinion_answer.py holds that copy to the program's schema)
    from headrace.core_second_opinion_answer import COPY_NAME
    assert sorted(path.name for path in (ROOT / COPIES_DIR).iterdir()) == sorted(
        [*(name for name, _, _ in copies()), COPY_NAME])


def test_the_regenerating_command_is_the_command_of_the_brief():
    from headrace.config_schema import regenerate_command
    assert regenerate_command("rules.go.schema.v1.json", "family", "go") == (
        "PYTHONPATH=src python3 -m headrace.cli rules schema --file family --family go "
        "> schemas/rules.go.schema.v1.json")
    assert regenerate_command("rules.schema.v1.json", "rules", None) == (
        "PYTHONPATH=src python3 -m headrace.cli rules schema --file rules > schemas/rules.schema.v1.json")


def test_every_copy_is_named_after_its_file_stem_and_format_version():
    """One naming rule for every committed copy (triage st-13): <file stem>.schema.v<format>.json, format 1 where the
    file has no version key (enforcement.json); no copy keeps a name of its own"""
    from headrace.config_schema import copies
    bad = [name for name, _, _ in copies() if not re.fullmatch(r"[a-z]+(\.[a-z]+)?\.schema\.v[1-9][0-9]*\.json", name)]
    assert bad == []
    assert [name for name, document, _ in copies() if document == "enforcement"] == ["enforcement.schema.v1.json"]


def test_the_copies_are_one_per_document_and_family():
    from headrace.config_schema import copies
    assert [(document, family) for _, document, family in copies()] == (
        [("rules", None)] + [("family", family) for family in FAMILIES] + [("enforcement", None)])


# ---------- the documents (item 5) ----------

def _config_section() -> str:
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    return text.split("### A schema of the rules files (`headrace rules schema`)\n", 1)[1].split("\n### ", 1)[0]


def test_config_md_names_the_command_the_files_and_the_editor_comment():
    import yaml
    from headrace.config_schema import COPIES_DIR, copies, rules_schema
    section = _config_section()
    for words in ("`headrace rules schema`", "`--file family --family <family>`", "`--family <family>`",
                  "`--file enforcement`", f"under `{COPIES_DIR}/`", "# yaml-language-server: $schema="):
        assert words in section, words
    for name, document, _ in copies():
        assert name in section or (document == "family" and "`rules.<family>.schema.v1.json`" in section), name
    example = re.search(r"```yaml\n(.*?)```", section, re.S).group(1)
    assert errors(rules_schema(), yaml.safe_load(example)) == []
    assert "http" not in section  # no web address is promised


def test_readme_lists_the_command():
    text = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    table = text.split("## Command line\n", 1)[1].split("\n## ", 1)[0]
    row = next(line for line in table.splitlines() if line.startswith("| `rules schema` |"))
    assert "`--file rules\\|family\\|enforcement`" in row and "`--family <family>`" in row
    assert "\nheadrace rules schema " in table
