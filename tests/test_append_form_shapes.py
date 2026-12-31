"""The shape of the append form, judged alike by the loader and by the committed JSON schemas (the review's H1 of the
stream append, class F with A; the lead's ruling of 2026-12-03; widened after the short look at 5e55f5a0, L-a): the
value of `append` is the key's plain list, judged by the rule that list has and never by the form itself, so
`{append: {append: [...]}}` is a wrong value at every level. For every list of the key table that takes the form, at
every level (the shared file, a `languages` section, a family's file) and for every family of the language table
that the key holds, generated shapes (a mapping, a list, a string, a number, a float, a boolean, null, an empty list,
`[""]`, `[" "]`, a list of a valid and a wrong entry, a long list; wrapped as the form, the form beside another key,
the key in another spelling, a plain list holding the form; YAML tags, merge keys and a duplicate key written as text)
get the same verdict from the loader (an error of rules check naming the key) and from the committed schema. A refused
shape leaves what the plain list's own rule leaves: the level below, or, for a list whose rule drops a wrong item and
keeps the rest (the suppressing lists), the level below with the entries kept."""
import itertools
import json
import pathlib

import pytest
import yaml

from conformance.schema_subset import errors
from headrace import Headrace
from headrace.config import ConfigManager
from headrace.config_keys import ROWS
from headrace.config_lint import lint_rules
from headrace.config_lists import appends
from headrace.language_table import FAMILY_ROWS, ROW
from test_patterns_append import findings, write

SCHEMAS = pathlib.Path(__file__).resolve().parent.parent / "schemas"
PRIMARY = "python"  # the shared file's family; its family rules get the deepest shapes
FORM_ROWS = [key for key in ROWS if key.list_mode is not None
             and (appends(key.path, shared=True) or appends(key.path, shared=False))]
LEVELS = ("shared", "section", "file")
FAMILIES = [row.name for row in FAMILY_ROWS]
# (key, level, family): the shared level once (the primary family), the two family levels for every family it holds
CASES = [(key, "shared", PRIMARY) for key in FORM_ROWS] + [
    (key, level, family) for key in FORM_ROWS for level in LEVELS[1:] for family in FAMILIES if family in key.families]
ENTRY = {"test_presence.patterns": "check_{stem}.py"}
OTHER_ENTRY = "legacy_*"
LONG = 3001


def _entry(path: str) -> str:
    return ENTRY.get(path, OTHER_ENTRY)


def _atoms(entry: str) -> dict:
    return {"mapping": {"k": entry}, "list": [entry], "string": entry, "number": 1, "float": 1.5, "boolean": True,
            "null": None, "empty-list": [], "empty-string": [""], "blank": [" "], "mixed": [entry, 1],
            "mixed-form": [entry, {"append": [entry]}], "long": [f"x{index}_{entry}" for index in range(LONG)]}


WRAPS = {"form": lambda inner: {"append": inner}, "beside": lambda inner: {"append": inner, "other": 1},
         "spelling": lambda inner: {"APPEND": inner}, "list": lambda inner: [inner]}


def shapes(entry: str, depth: int = 3) -> dict:
    """{name: (value, the entries of an outer append form or None)}: an outer wrap around zero to depth - 1 further
    wraps around an atom"""
    found = {}
    for more in range(depth):
        for outer in WRAPS:
            for chain in itertools.product(WRAPS, repeat=more):
                for atom, inner in _atoms(entry).items():
                    if atom == "long" and more:
                        continue  # a long list once per outer wrap: its length is the point, not its nesting
                    value = inner
                    for wrap in reversed(chain):
                        value = WRAPS[wrap](value)
                    found["-".join((outer, *chain, atom))] = (WRAPS[outer](value), value if outer == "form" else None)
    return found


def text_shapes(entry: str) -> dict:
    """{name: YAML text}: what only YAML can write (tags, merge keys, a duplicate key)"""
    quoted = f"'{entry}'"
    return {"tag-int": "{append: [!!int '1']}", "tag-str": f"{{append: [!!str {quoted}]}}",
            "tag-seq-in-form": f"{{append: !!seq [{quoted}]}}", "merge": f"{{<<: {{append: [{quoted}]}}}}",
            "merge-beside-nested": f"{{<<: {{append: [{quoted}]}}, append: {{append: [{quoted}]}}}}",
            "two-merges": f"{{<<: [{{append: [{quoted}]}}, {{other: 1}}]}}",
            "duplicate-last-nested": f"{{append: [{quoted}], append: {{append: [{quoted}]}}}}",
            "duplicate-last-list": f"{{append: {{append: [{quoted}]}}, append: [{quoted}]}}"}


def _language(family: str) -> str:
    return next(row for row in FAMILY_ROWS if row.name == family).languages[0]


def _source(family: str) -> str:
    return f"src/a{ROW[_language(family)].extensions[0]}"


def _document(key, level: str, family: str, text: str) -> tuple:
    """(rules.yaml text, the family file's text or None) with the key's value written as text at the level"""
    section, name = key.path.split(".", 1)
    below = yaml.safe_dump({section: {name: [_entry(key.path)]}}, sort_keys=False) if level != "shared" else ""
    head = f"language: {PRIMARY}\n"
    if level == "shared":
        return head + f"{section}:\n  {name}: {text}\n", None
    if level == "section":
        return head + below + f"languages:\n  {family}:\n    {section}:\n      {name}: {text}\n", None
    return head + below, f"{section}:\n  {name}: {text}\n"


def _write(root, family: str, shared: str, family_text):
    for rel, content in (("pkg/a.py", "def run():\n    return 1\n"), (_source(family), "")):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(content, encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(shared, encoding="utf-8")
    for row in FAMILY_ROWS:
        (root / ".headrace" / f"rules.{row.name}.yaml").unlink(missing_ok=True)
    if family_text is not None:
        (root / ".headrace" / f"rules.{family}.yaml").write_text(family_text, encoding="utf-8")


def _in_effect(root, key, level: str, family: str):
    section, name = key.path.split(".", 1)
    if level == "shared":
        return (ConfigManager(root).config.get(section) or {}).get(name)
    language = _language(family)
    rules = Headrace(str(root), language=f"{PRIMARY},{language}" if language != PRIMARY else PRIMARY,
                   baseline=False).rules_for_language(language)
    return (rules.get(section) or {}).get(name)


def _schema_verdict(level: str, family: str, shared: str, family_text) -> bool:
    if level == "file":
        return errors(json.loads((SCHEMAS / f"rules.{family}.schema.v1.json").read_text(encoding="utf-8")),
                      yaml.safe_load(family_text)) != []
    return errors(json.loads((SCHEMAS / "rules.schema.v1.json").read_text(encoding="utf-8")),
                  yaml.safe_load(shared)) != []


def _flow(value) -> str:
    return json.dumps(value)  # JSON is YAML: the value as one flow


def _cases(key, level: str, family: str):
    """Depth three in the shared file, two in the primary family's rules, one in every other family's"""
    depth = 3 if level == "shared" else 2 if family == PRIMARY else 1
    entry = _entry(key.path)
    for name, (value, inner) in shapes(entry, depth).items():
        yield name, _flow(value), inner
    for name, text in text_shapes(entry).items():
        yield name, text, None


def _by_the_plain_rule(effect, text: str) -> bool:
    """Whether a value written as a plain list is in effect as its own rule leaves it: the strings it holds at its top
    level, a wrong item dropped (main's per-item rule of the suppressing lists)"""
    written = yaml.safe_load(text)
    return isinstance(written, list) and isinstance(effect, list) and all(
        isinstance(item, str) and item in written for item in effect)


def _kept_as_appended(root, key, level: str, family: str, inner):
    """What the plain list's own rule leaves for the entries of an outer append form: the entries its normalizer
    keeps (the plain list written at the level), appended as a well-formed form would be; None for any other shape"""
    if not isinstance(inner, list):
        return None
    _write(root, family, *_document(key, level, family, _flow(inner)))
    kept = _in_effect(root, key, level, family)
    if not isinstance(kept, list) or not kept:
        return None
    _write(root, family, *_document(key, level, family, _flow({"append": kept})))
    return _in_effect(root, key, level, family)


@pytest.mark.parametrize("key,level,family", CASES,
                         ids=[f"{key.path}-{level}-{family}" for key, level, family in CASES])
def test_the_loader_and_the_schema_judge_every_shape_alike(tmp_path, key, level, family):
    _write(tmp_path, family, *_document(key, level, family, "null"))
    below = _in_effect(tmp_path, key, level, family)
    disagree, loosened = [], []
    for shape, text, inner in _cases(key, level, family):
        shared, family_text = _document(key, level, family, text)
        _write(tmp_path, family, shared, family_text)
        by_schema = _schema_verdict(level, family, shared, family_text)
        # a key written twice is a file that cannot be parsed (design K1, C03-7): the loader refuses it whole
        by_loader = any(finding["level"] == "error" and (key.path in finding["message"]
                                                         or "duplicate key " in finding["message"])
                        for finding in lint_rules(tmp_path))
        # a key written twice: the loader refuses the file (design K1, C03-7), and no schema can see it (a schema
        # judges the parsed data): the schema may take more than the loader, never less (design K1, N-45)
        if by_schema != by_loader and not (shape.startswith("duplicate") and by_loader):
            disagree.append((shape, "schema" if by_schema else "loader"))
        if by_loader:
            effect = _in_effect(tmp_path, key, level, family)
            if effect != below and not _by_the_plain_rule(effect, text) and \
                    effect != _kept_as_appended(tmp_path, key, level, family, inner):
                loosened.append((shape, effect))
    assert disagree == [] and loosened == []


def test_the_cases_come_from_the_tables():
    assert {key.path for key, _level, _family in CASES} == {
        "test_presence.patterns", "naming.ignore", "duplication.ignore", "forbidden_patterns.ignore_names"}
    assert {family for _key, level, family in CASES if level == "file"} == set(FAMILIES)


def test_the_shapes_hold_what_the_short_look_named():
    found = shapes("x")
    assert found["form-form-list"][0] == {"append": {"append": ["x"]}}
    assert found["beside-list"][0] == {"append": ["x"], "other": 1}
    assert found["list-form-list"][0] == [{"append": ["x"]}]
    assert found["spelling-list"][0] == {"APPEND": ["x"]}
    assert found["form-mixed"] == ({"append": ["x", 1]}, ["x", 1])
    assert len(found["form-long"][0]["append"]) == LONG
    assert len(found) == len(WRAPS) * ((1 + 4 + 16) * len(_atoms("x")) - 4 - 16)
    assert yaml.safe_load(text_shapes("x")["merge-beside-nested"]) == {"append": {"append": ["x"]}}


def test_the_reviewer_s_run_a_file_named_append_makes_no_source_file_tested(tmp_path):
    """The review's scenario 1: a family file with the nested form and a file tests/append; main reports the value
    (rules check exit 1) and the three files without a test keep their findings"""
    files = ["pkg/alpha.py", "tests/test_alpha.py", "pkg/beta.py", "pkg/delta.py", "pkg/gamma.py", "tests/append"]
    write(tmp_path, files, {"language": "python"}, {"python": {"test_presence": {
        "severity": "error", "patterns": {"append": {"append": ["verify_{stem}.py"]}}}}})
    assert any(finding["level"] == "error" and "rules.python.yaml (test_presence.patterns at line " in
               finding["message"] for finding in lint_rules(tmp_path))  # a refusal of the family file (K1, A1)
    assert set(findings(tmp_path, ["pkg/alpha.py", "pkg/beta.py", "pkg/delta.py", "pkg/gamma.py"], "python")) == {
        "pkg/beta.py", "pkg/delta.py", "pkg/gamma.py"}
    view = [finding["message"] for finding in lint_rules(tmp_path, families=True)]
    assert not any('"append"' in line and "python: test_presence.patterns" in line for line in view), view
