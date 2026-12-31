"""The conformance tests of the keys of .headrace/enforcement.json (stage S0, brief b), generated from the table of keys
(its rows of enforcement.json, tests/conformance/enforcement_keys.py) as the rules file's are, with the same samples
(tests/conformance/key_samples.py) and the demands tests/test_config_keys_conformance.py makes of the rules file's
keys: (a) the program shows that it reads the key (a wrong value reported naming it, or an effect), and an unknown
key is reported at every level; (b) a value of the wrong kind, or none of the choices, is reported and the default is
in effect; (c) the key is named in its section of CONFIG.md; (d) the default is the one CONFIG.md states. Where the
program does not do what the demand says, the case is a named exception (EXCEPTIONS), a strict xfail with the fact.
Brief cfg of 2026-11-23 repaired every exception of S0."""
import ast
import json
import re
from pathlib import Path

import pytest

from conformance import enforcement_keys as listed
from conformance.key_samples import NOT_A_CHOICE, bad, good, reported, set_key as _set, unknown_name
from headrace.config_keys import ENFORCEMENT_FILE, LOOSENS, REQUIRED, RULE_POSITION, SECTION, UNSET

ROOT = Path(__file__).resolve().parent.parent

# EXCEPTIONS counts the enforcement keys the program does not handle as demanded, each held as a strict expected
# failure; an entry is added only by the lead, with a reason, seen by an independent look (L2).
EXCEPTIONS: dict = {}  # brief cfg of 2026-11-23 repaired the exceptions of S0


def _cases(test: str, items):
    return [pytest.param(item, id=item or "top", marks=pytest.mark.xfail(strict=True, reason=EXCEPTIONS[(test, item)]))
            if (test, item) in EXCEPTIONS else pytest.param(item, id=item or "top") for item in items]


def _project(root: Path, doc: dict) -> Path:
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    (root / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    (root / ".headrace" / "enforcement.json").write_text(json.dumps(doc), encoding="utf-8")
    return root


def _lint(root: Path):
    from headrace.cli_rules import lint_rules
    return [finding["message"] for finding in lint_rules(root) if finding["level"] in ("error", "warning")]


def _with_rule(doc: dict) -> dict:
    """doc with a rule's required keys in the rule a rule's key is written into"""
    section = doc.get("enforcement")
    rules = section.get("rules") if isinstance(section, dict) else None
    for entry in rules if isinstance(rules, list) else []:
        for name, value in listed.RULE.items():
            entry.setdefault(name, value)
    return doc


def _every_key() -> dict:
    doc: dict = {}
    for key in listed.ROWS:
        _set(doc, key.path, good(key.path))
    return _with_rule(doc)


# ---------- (a) every key is read, and an unknown key is reported at every level ----------

def _named(findings, path: str) -> bool:
    return reported(findings, path)


def _wrote_markdown(root: Path) -> bool:
    from headrace.enforcement import EnforcementLayer
    return EnforcementLayer(str(root)).safe_write("notes.md", "# notes\n").get("success") is True


@pytest.mark.parametrize("path", _cases("a-read", [key.path for key in listed.ROWS]))
def test_a_the_program_shows_it_reads_the_key(path, tmp_path):
    """A positive sign that the key is read (review finding 10): a wrong value is reported by rules check naming the
    key, or, for the keys only the write policy reads, the value changes what safe_write does"""
    if path in listed.SHOWN_BY_EFFECT:
        assert not _wrote_markdown(_project(tmp_path / "without", {}))
        assert _wrote_markdown(_project(tmp_path / "with", {"safe_write": {"allow_extensions": [".md"]}}))
    doc: dict = {}
    _set(doc, path, bad(path))
    assert _named(_lint(_project(tmp_path / "bad", _with_rule(doc))), path)


@pytest.fixture(scope="module")
def unknown_key_findings(tmp_path_factory):
    doc = _every_key()
    for level in listed.LEVELS:
        _set(doc, f"{level}.{unknown_name(level)}" if level else unknown_name(level), 1)
    return _lint(_project(tmp_path_factory.mktemp("unknown_keys"), doc))


@pytest.mark.parametrize("level", _cases("a", listed.LEVELS))
def test_a_an_unknown_key_is_reported(level, unknown_key_findings):
    assert [m for m in unknown_key_findings if f"'{unknown_name(level)}'" in m]


# ---------- (b) a value of the wrong kind is reported, and the default is in effect ----------

def _default_in_effect(root: Path, key) -> bool:
    from headrace.config import load_enforcement_config
    from headrace.enforcement import EnforcementLayer
    settings = load_enforcement_config(root / ".headrace" / "enforcement.json")
    layer = EnforcementLayer(str(root))
    if key.path.startswith("enforcement.rules"):
        name = listed.leaf(key.path)
        if key.default is RULE_POSITION:  # kept under its position (the decision of 2026-11-25)
            return [rule.name for rule in layer.rules] == ["rule_1"]
        if key.default is REQUIRED or key.default is listed.DEFAULT_RULES:  # left out: the default rules apply
            return layer.rules == EnforcementLayer.DEFAULT_RULES
        return len(layer.rules) == 1 and getattr(layer.rules[0], name) == key.default
    if key.path.startswith("safe_write"):
        return layer._allowed_extensions() == frozenset()
    return settings == {"rules": [], "enabled": True, "ignore_patterns": []}


@pytest.mark.parametrize("path", _cases("b", [key.path for key in listed.ROWS if key.on_wrong != LOOSENS]))
def test_b_a_wrong_value_is_reported_and_the_default_applies(path, tmp_path):
    doc: dict = {}
    _set(doc, path, bad(path))
    root = _project(tmp_path, _with_rule(doc))
    assert _named(_lint(root), path)
    assert _default_in_effect(root, listed.BY_PATH[path])


@pytest.mark.parametrize("path", [key.path for key in listed.ROWS if key.on_wrong == LOOSENS])
def test_b_a_wrong_value_of_a_key_that_loosens_is_a_refusal(path, tmp_path):
    """The file cannot be loaded (design K1, line A1): its one error names the key's place, and the defaults apply"""
    from conformance.key_samples import refused
    from headrace.config import load_enforcement_config
    doc: dict = {}
    _set(doc, path, bad(path))
    root = _project(tmp_path, _with_rule(doc))
    assert refused(_lint(root), path)
    assert load_enforcement_config(root / ".headrace" / ENFORCEMENT_FILE) == {"rules": [], "enabled": True,
                                                                             "ignore_patterns": []}


@pytest.mark.parametrize("path", _cases("choice", [key.path for key in listed.ROWS if key.choices]))
def test_b_a_value_that_is_none_of_the_choices_is_reported_and_the_default_applies(path, tmp_path):
    doc: dict = {}
    _set(doc, path, NOT_A_CHOICE)
    root = _project(tmp_path, _with_rule(doc))
    assert _named(_lint(root), path) and any(f"'{NOT_A_CHOICE}'" in m and all(choice in m for choice in
                                                                               listed.BY_PATH[path].choices)
                                              for m in _lint(root))
    assert _default_in_effect(root, listed.BY_PATH[path])


# ---------- (c) the key is named in its section of CONFIG.md ----------

def _section(title: str) -> str:
    lines = (ROOT / "CONFIG.md").read_text(encoding="utf-8").splitlines()
    heads = [(i, len(m.group(1)), m.group(2).strip()) for i, line in enumerate(lines) if (m := re.match(r"(#+) (.*)", line))]
    start, level = next((i, lvl) for i, lvl, text in heads if text == title)
    end = next((i for i, lvl, _ in heads if i > start and lvl <= level), len(lines))
    return "\n".join(lines[start:end])


@pytest.mark.parametrize("path", _cases("c", [key.path for key in listed.ROWS]))
def test_c_the_key_is_named_in_its_section_of_config_md(path):
    text = _section(listed.BY_PATH[path].doc)
    names = (f"`{listed.leaf(path)}`", f"`{path.replace('[]', '')}`", f'"{listed.leaf(path)}"')
    assert any(name in text for name in names)


# ---------- (d) the default is the program's, and CONFIG.md states it ----------

_WORDS = {"Required": REQUIRED, "Empty": "", "`true`": True, "`false`": False, "`rule_<n>`": RULE_POSITION}


def _stated_defaults() -> dict:
    """path -> the default CONFIG.md states: the Fields table of enforcement.rules, the table of the default rules,
    and the sentences of enabled and of safe_write's extensions"""
    text = _section(listed.BY_PATH["enforcement.rules"].doc)
    stated = {}
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == 4 and cells[0].startswith("`") and f"enforcement.rules[].{cells[0].strip('`')}" in listed.BY_PATH:
            stated[f"enforcement.rules[].{cells[0].strip('`')}"] = _WORDS.get(cells[2], cells[2])
    rows = re.findall(r"^\| `(\w+)` \| (Before|After) writing \| (\d+) \| (Block|Warn) \|$", text, re.M)
    stated["enforcement.rules"] = [(name, {"Before": "pre-write", "After": "post-write"}[when], int(limit),
                                    action == "Block")
                                   for name, when, limit, action in rows]
    if "When `enabled` is omitted or `null`, it is `true`" in _section(listed.BY_PATH["enforcement.enabled"].doc):
        stated["enforcement.enabled"] = True
    if "when `ignore_patterns` is omitted or `null`, no file is exempt" in _section(
            listed.BY_PATH["enforcement.ignore_patterns"].doc):
        stated["enforcement.ignore_patterns"] = UNSET
    if "By default, `safe_write` writes only code files" in _section(listed.BY_PATH["safe_write"].doc):
        stated["safe_write.allow_extensions"] = UNSET
    return {path: int(value) if isinstance(value, str) and value.isdigit() else value for path, value in stated.items()}


def _program_default(path: str, tmp_path: Path):
    from headrace.config import load_enforcement_config
    from headrace.enforcement import EnforcementLayer, _rule_from_config
    if path == "enforcement.rules":
        return [(r.name, r.check_type, r.threshold, r.blocking) for r in EnforcementLayer(str(tmp_path)).rules]
    if path.startswith("enforcement.rules[]."):
        name = listed.leaf(path)
        if name == "name":  # a rule without a name, the first of its list, is named rule_1
            from headrace.config_enforcement_keys import normalized_rule
            unnamed = normalized_rule({"check_type": listed.RULE["check_type"]}, "rule 1", 1)[0]
            return RULE_POSITION if _rule_from_config(unnamed).name == "rule_1" else unnamed
        return REQUIRED if name in listed.RULE else getattr(_rule_from_config(dict(listed.RULE)), name)
    if path == "safe_write.allow_extensions":
        return UNSET if EnforcementLayer(str(tmp_path))._allowed_extensions() == frozenset() else "set"
    value = load_enforcement_config(None)[listed.leaf(path)]
    return UNSET if value == [] else value


@pytest.mark.parametrize("path", _cases("d", [key.path for key in listed.ROWS if key.default is not SECTION]))
def test_d_the_default_is_the_program_s_and_config_md_states_it(path, tmp_path):
    key = listed.BY_PATH[path]
    expected = _program_default(path, tmp_path)
    assert expected == (key.default if key.default != listed.DEFAULT_RULES else expected)
    assert _stated_defaults().get(path, "not stated") == expected


# ---------- The list holds every key of the file ----------

def _paths(doc, prefix: str = "") -> set:
    found = set()
    for name, value in doc.items():
        path = f"{prefix}{name}"
        found.add(path)
        if isinstance(value, dict):
            found |= _paths(value, f"{path}.")
        elif isinstance(value, list) and value and all(isinstance(item, dict) for item in value):
            for item in value:
                found |= _paths(item, f"{path}[].")
    return found


def test_the_list_holds_every_key_init_writes_and_config_md_shows(tmp_path):
    from headrace.cli_init import _init_enforcement_text
    written = _paths(json.loads(_init_enforcement_text()))
    example = re.search(r"### Full example\n+```json\n(.*?)```", _section(listed.ROWS[0].doc), re.S).group(1)
    assert written | _paths(json.loads(example)) <= set(listed.BY_PATH)


def test_the_list_holds_every_key_the_readers_read():
    """Completeness by the source: each name a reader of enforcement.json reads with .get("...") or ["..."], and
    each top-level key rules check knows, is a key of the list"""
    from headrace.cli_rules import ENFORCEMENT_TOP_LEVEL_KEYS
    leaves = {listed.leaf(key.path).removesuffix("[]") for key in listed.ROWS}
    readers = {"config_enforcement.py": ("rule_problem", "rule_blocking", "load_enforcement_config",
                                         "_read_enforcement_section", "_usable_rules"),
               "config_enforcement_keys.py": ("required_problem", "optional_problem", "normalized_rule",
                                              "load_safe_write"),
               "enforcement.py": ("_rule_from_config",), "enforcement_policy.py": ("_allowed_extensions",)}
    read = set()
    for module, functions in readers.items():
        tree = ast.parse((ROOT / "src" / "headrace" / module).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name in functions:
                read |= _read_names(node)
    assert read and read <= leaves, read - leaves
    assert set(ENFORCEMENT_TOP_LEVEL_KEYS) == {key.path for key in listed.ROWS if "." not in key.path}


def _read_names(function) -> set:
    names = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get" \
                and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            names.add(node.args[0].value)
        elif isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) \
                and isinstance(node.slice.value, str):
            names.add(node.slice.value)
    return names


def test_the_table_holds_every_key_of_the_file():
    """Brief cfg, item 1: the twelve keys of enforcement.json are rows of the table (until then, its four keys of the
    enforcement section were, and the eight others were in no single source)"""
    assert len(listed.ROWS) == 12 and all(ENFORCEMENT_FILE in key.files for key in listed.ROWS)
