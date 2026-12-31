"""The schema is true to the program (brief schema of 2026-11-24, item 4), generated from the table of keys: (a) every
rules file the repository holds as valid validates (the example projects' files, what init writes for every template
and family, the repository's own rules file, the conformance suite's key samples the loader accepts); (b) for every
row, a sample rules check reports as an error (the suite's wrong value, a name that is no style, a value that is no
choice) does not validate, and one it accepts validates, in each file the key may be written in: the rules file,
.headrace/enforcement.json, and a family file of a family the key has an effect for.

Where the loader and the schema disagree, the case is a named strict expected failure (DISAGREE) with its reason, so it
fails the day either side changes; tests/test_config_schema_probes.py holds the cases beyond the suite's samples. The
report of the brief lists each of them under "Where the loader and the schema disagree"."""
import json
import shutil
from pathlib import Path

import pytest
import yaml

from conformance.key_samples import NOT_A_CHOICE, STYLE_NAME, bad, doc_with, good, set_key, unknown_name
from conformance.schema_subset import errors
from headrace.config_deprecated import deprecated_entry
from headrace.config_keys import ENFORCEMENT_FILE, FAMILIES, LANGUAGE, ROWS, RULES_FILE

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"


def schemas():
    from headrace.config_schema import enforcement_schema, family_schema, rules_schema
    return rules_schema(), enforcement_schema(), family_schema


def write_project(root: Path, files: dict) -> Path:
    """A project of one Python file with the files of .headrace/ given ({name: mapping}), each written as its format"""
    shutil.rmtree(root, ignore_errors=True)
    (root / "src").mkdir(parents=True)
    (root / "src" / "main.py").write_text("VALUE = 1\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    for name, doc in files.items():
        text = json.dumps(doc) if name.endswith(".json") else yaml.safe_dump(doc, sort_keys=False)
        (root / ".headrace" / name).write_text(text, encoding="utf-8")
    return root


def loader_errors(root: Path) -> list:
    """The errors rules check reports for the project at root (every problem the loaders report); the error of a
    scope that keeps no source file (scope-empty) is about the project's files, not the value, and is left out"""
    from headrace.cli_rules import lint_rules
    return [finding["message"] for finding in lint_rules(root) if finding["level"] == "error"
            and not _keeps_no_source_file(finding["message"])]


def _keeps_no_source_file(message: str) -> bool:
    return message.endswith(", so no file is checked") or ", so no file is checked; nothing named " in message


def targets(key):
    """(the name of the file, the schema) of each file the key may be written in: the rules file, enforcement.json,
    and the family file of the first family the key has an effect for, when family rules may hold it"""
    rules, enforcement, family_schema = schemas()
    if RULES_FILE in key.files:
        yield RULES_FILE, rules
    if ENFORCEMENT_FILE in key.files:
        yield ENFORCEMENT_FILE, enforcement
    if RULES_FILE in key.files and key.scope == LANGUAGE and key.families:
        yield f"rules.{key.families[0]}.yaml", family_schema(key.families[0])


def samples(key):
    """(label, value) of the suite's samples for a key: its good and wrong values, a name that is no style, a value
    that is no choice"""
    yield "good", good(key.path)
    yield "bad", bad(key.path)
    if key.kind == "style":
        yield "no style", STYLE_NAME
    if key.choices:
        yield "no choice", NOT_A_CHOICE


# (file, path, label) -> why the loader and the schema disagree there (none on the suite's samples today)
# DISAGREE counts the cells on which the loader and the schema disagree, each held as a strict expected failure; an
# entry is added only by the lead, with a reason, seen by an independent look (L2).
DISAGREE: dict = {}


def cases(source, disagree):
    params = []
    for key in ROWS:
        for label, value in source(key):
            for file, _ in targets(key):
                reason = disagree.get((file, key.path, label))
                marks = [pytest.mark.xfail(strict=True, reason=reason)] if reason else []
                params.append(pytest.param(key.path, label, value, file, id=f"{file}-{key.path}-{label}", marks=marks))
    return params


def assert_agree(tmp_path: Path, path: str, value, file: str) -> None:
    """The loader reports an error for the smallest file that sets path to value exactly when the schema of the file
    rejects it"""
    from headrace.config_keys import row
    doc = doc_with(path, value)
    schema = dict(targets(row(path)))[file]
    found = loader_errors(write_project(tmp_path, {file: doc}))
    rejected = errors(schema, doc)
    assert bool(found) == bool(rejected), (found, rejected)


@pytest.mark.parametrize("path, label, value, file", cases(samples, DISAGREE))
def test_the_schema_rejects_a_sample_exactly_when_rules_check_reports_an_error(path, label, value, file, tmp_path):
    assert_agree(tmp_path, path, value, file)


# ---------- (a) the files the repository holds as valid validate ----------

def _rules_files():
    return sorted([ROOT / ".headrace" / "rules.yaml", EXAMPLES / ".headrace" / "rules.yaml",
                   *EXAMPLES.glob("*/project/.headrace/rules.yaml")])


def _validated(path: Path, schema) -> list:
    text = path.read_text(encoding="utf-8")
    return errors(schema, json.loads(text) if path.suffix == ".json" else yaml.safe_load(text))


@pytest.mark.parametrize("path", _rules_files(), ids=lambda path: path.relative_to(ROOT).as_posix())
def test_every_rules_file_the_repository_holds_validates(path):
    assert _validated(path, schemas()[0]) == []


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*/project/.headrace/enforcement.json")),
                         ids=lambda path: path.relative_to(ROOT).as_posix())
def test_every_enforcement_json_the_repository_holds_validates(path):
    assert _validated(path, schemas()[1]) == []


def test_the_examples_hold_twenty_projects():
    assert len(list(EXAMPLES.glob("*/project/.headrace/rules.yaml"))) == 20


def test_a_file_with_every_key_at_its_good_sample_validates_and_rules_check_accepts_it(tmp_path):
    for file, schema_of in ((RULES_FILE, lambda: schemas()[0]), (ENFORCEMENT_FILE, lambda: schemas()[1])):
        doc: dict = {}
        for key in ROWS:  # a deprecated key beside its replacement is not read, an error (config_deprecated)
            if file in key.files and deprecated_entry(key.path) is None:
                set_key(doc, key.path, good(key.path))
        assert loader_errors(write_project(tmp_path, {file: doc})) == []
        assert errors(schema_of(), doc) == [], file


def _init_tree(base: Path, root_example: str) -> Path:
    """A project of the example root_example with every other standard example below it: a project of every family,
    so that init writes a family file for each family whose template is given"""
    root = base / root_example
    shutil.copytree(EXAMPLES / root_example / "project", root, ignore=shutil.ignore_patterns(".headrace"))
    for example in sorted(EXAMPLES.glob("*_standard")):
        if example.name != root_example:
            shutil.copytree(example / "project", root / example.name, ignore=shutil.ignore_patterns(".headrace"))
    return root


@pytest.fixture(scope="module")
def init_files(tmp_path_factory):
    """{(template, file name): text} of every file init writes in a project of every family, for no template, every
    template, and --single-file; python_standard is given in a Go project, so that its rules go to a family file"""
    import contextlib
    import io
    from headrace.cli_init import init_project
    from headrace.rule_ui import RuleUI
    base = tmp_path_factory.mktemp("init_trees")
    trees = {name: _init_tree(base, name) for name in ("python_standard", "go_standard")}
    found = {}
    runs = [(None, False), (None, True)] + [(template.name, False) for template in RuleUI.TEMPLATES]
    for template, single_file in runs:
        root = trees["go_standard" if template == "python_standard" else "python_standard"]
        shutil.rmtree(root / ".headrace", ignore_errors=True)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            assert init_project(root, template=template, single_file=single_file) == 0, template
        for path in sorted((root / ".headrace").glob("*.*")):
            found[(f"{template}{' --single-file' if single_file else ''}", path.name)] = path.read_text("utf-8")
    return found


def test_init_writes_a_family_file_for_every_family(init_files):
    from headrace.config_keys import FAMILIES
    assert {name for _, name in init_files} >= {f"rules.{family}.yaml" for family in FAMILIES}


def test_every_file_init_writes_validates(init_files):
    rules, enforcement, family_schema = schemas()
    for (template, name), text in init_files.items():
        if name == ENFORCEMENT_FILE:
            assert errors(enforcement, json.loads(text)) == [], (template, name)
        elif name == RULES_FILE:
            assert errors(rules, yaml.safe_load(text)) == [], (template, name)
        else:
            assert errors(family_schema(name.split(".")[1]), yaml.safe_load(text)) == [], (template, name)


# ---------- a key the table does not hold, where rules check names it ----------

def _documents():
    """(the file, the schema, which rows it holds) of each document; the family file of the first family the level's
    section has an effect for stands for every family (the keys of a section without effect are not linted)"""
    rules, enforcement, family_schema = schemas()
    yield RULES_FILE, None, rules, lambda key: RULES_FILE in key.files
    yield ENFORCEMENT_FILE, None, enforcement, lambda key: ENFORCEMENT_FILE in key.files
    for family in FAMILIES:
        yield f"rules.{family}.yaml", family, family_schema(family), (
            lambda key: RULES_FILE in key.files and key.scope == LANGUAGE)


def _levels():
    from headrace.config_keys import row
    for file, family, _, holds in _documents():
        for level in sorted({key.path.rsplit(".", 1)[0] if "." in key.path else "" for key in ROWS if holds(key)}):
            section = level.split(".")[0].removesuffix("[]")
            if family is None or family == (row(section).families[0] if section else FAMILIES[0]):
                yield pytest.param(file, level, id=f"{file}-{level or 'top'}")


@pytest.mark.parametrize("file, level", list(_levels()))
def test_a_key_the_table_does_not_hold_is_not_allowed_where_rules_check_names_it(file, level, tmp_path):
    """At every level of the table, in every document: rules check warns about the key (it has no effect), and the
    schema does not allow it (the key's own level holds keys of the table, so rules check names any other)"""
    from headrace.cli_rules import lint_rules
    _, _, schema, holds = next(document for document in _documents() if document[0] == file)
    doc: dict = {}
    entry = deprecated_entry(level.removesuffix("[]"))  # a deprecated level is read, and linted, only without its
    # replacement
    replaced = entry.new.split(".")[0].removesuffix("[]") if entry is not None and entry.new else None
    for key in ROWS:
        if holds(key) and key.path.split(".")[0].removesuffix("[]") != replaced:
            set_key(doc, key.path, good(key.path))
    name = unknown_name(level)
    set_key(doc, f"{level}.{name}" if level else name, 1)
    messages = [finding["message"] for finding in lint_rules(write_project(tmp_path, {file: doc}))]
    assert [message for message in messages if f"'{name}'" in message or f".{name} is not a key" in message]
    assert errors(schema, doc)


# ---------- YAML 1.1 (the loader) and YAML 1.2 (an editor's language server) read the files alike ----------

# Plain scalars that YAML 1.1 reads as a boolean or a number and YAML 1.2 as a string, or the other way round
_YAML_11_ONLY = r"(?i:y|n|yes|no|on|off)|[-+]?[0-9][0-9_]*_[0-9_]*|[-+]?0[0-7]+|0o[0-7]+|[-+]?[0-9]+(?::[0-5]?[0-9])+"


def _plain_scalars(text: str):
    return [token.value for token in yaml.scan(text) if isinstance(token, yaml.ScalarToken) and token.plain]


def test_the_schema_s_own_examples_and_what_init_writes_read_alike_in_yaml_1_1_and_1_2(init_files):
    """CONFIG.md's example of the schema section and every YAML file init writes use only forms both read alike
    (review F7)"""
    import re
    section = (ROOT / "CONFIG.md").read_text(encoding="utf-8").split(
        "### A schema of the rules files (`headrace rules schema`)\n", 1)[1].split("\n### ", 1)[0]
    texts = re.findall(r"```yaml\n(.*?)```", section, re.S) + [text for (_, name), text in init_files.items()
                                                                if name.endswith(".yaml")]
    assert len(texts) > 20
    for text in texts:
        assert [value for value in _plain_scalars(text) if re.fullmatch(_YAML_11_ONLY, value)] == []


def test_the_check_of_the_forms_finds_those_of_yaml_1_1():
    import re
    found = [value for value in _plain_scalars("a: yes\nb: Off\nc: 1_000\nd: 017\ne: 1:30\nf: true\ng: 1000\nh: n\n")
             if re.fullmatch(_YAML_11_ONLY, value)]
    assert found == ["yes", "Off", "1_000", "017", "1:30", "n"]
