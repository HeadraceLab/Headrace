"""A glob of the rules file whose fixed leading part names nothing in the project (the lead's ruling of 2026-12-01
18:35 on the so-answers question, class F/H): one function of the glob layer (checkers.path_globs.names_nothing)
decides it, and rules check says it in one warning that names the key and the glob, for every key of the key table
whose kind is a path glob or a list of them. The checks that said a part of it before ("matches no scanned file", an
exclusion that "takes nothing out", a protect glob that "leads out of the project") leave the case to that warning.

The walk plants a glob that names nothing in every such key; a kind of the table that holds globs the walk cannot
reach is listed with its reason."""
import pytest
import yaml

from headrace.checkers.path_globs import names_nothing
from headrace.config_keys import ROWS
from headrace.config_lint import lint_rules
from headrace.config_lint_globs import GLOB_KINDS, NOT_PATH_GLOBS

NOWHERE = "nowhere/deeper/**"
# The level of the line follows its consequence (the lead's ruling of 03:10, class A: a template writes what the
# framework uses, which a project may not have): a glob that names nothing loosens nothing in every key, an info, but
# where it leaves something open: protect (the provider stays open), and scope, which keeps its own answer. Declared
# here, not read from the table under test.
LEVELS = {"second_opinion.protect": "warning", "scope": "warning"}


def _project(tmp_path, rules):
    root = tmp_path / "p"
    (root / "src" / "app").mkdir(parents=True)
    (root / "src" / "app" / "a.py").write_text("def good():\n    return 1\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    return root


def _planted(path, kind, glob):
    """The rules file that holds glob at the key path (a list entry with the keys its loader asks for)"""
    value = glob if kind in ("glob", "layer pattern") else [glob]
    companions = {"layers": {"name": "planted"}, "exemptions": {"reason": "planted"},
                  "size.overrides": {"max_file_lines": 900}, "overrides": {"max_file_lines": 900}}
    parts = path.split(".")
    if "[]" in path:
        head, leaf = path.split("[].", 1)
        entry = {**companions.get(head, {}), leaf: value}
        node = [entry]
        for name in reversed(head.split(".")):
            node = {name: node}
        return node
    node = value
    for name in reversed(parts):
        node = {name: node}
    return node


def _glob_keys():
    return [row for row in ROWS if row.kind in GLOB_KINDS and row.scope == "shared"]


def test_every_kind_that_holds_globs_is_walked_or_listed_with_its_reason():
    kinds = {row.kind for row in ROWS if "glob" in row.kind or row.kind.endswith(("pattern", "patterns"))}
    assert kinds <= set(GLOB_KINDS) | set(NOT_PATH_GLOBS), kinds - set(GLOB_KINDS) - set(NOT_PATH_GLOBS)
    assert all(NOT_PATH_GLOBS.values())
    assert {row.path for row in _glob_keys()} >= {"layers[].pattern", "size.overrides[].pattern", "scope",
                                                  "exemptions[].pattern", "overrides[].pattern",
                                                  "enforcement.ignore_patterns", "second_opinion.files",
                                                  "second_opinion.protect"}


@pytest.mark.parametrize("sign", ["", "!"], ids=["glob", "exclusion"])
@pytest.mark.parametrize("row", _glob_keys(), ids=lambda row: row.path)
@pytest.mark.parametrize("glob, reason", [(NOWHERE, "nowhere is not in the project"),
                                          ("/opt/elsewhere/**", "opt is not in the project (a leading / is the "
                                                                "project root, not this machine's)"),
                                          ("../elsewhere/**", "it leads out of the project")])
def test_a_glob_that_names_nothing_gets_the_one_line_with_its_key_at_its_consequence_s_level(tmp_path, row, glob,
                                                                                          reason, sign):
    """an exclusion that names nothing reopens or excludes nothing: an info in every key (the lead's ruling of 06:20,
    L2 of the last look at 889b4167)"""
    glob = sign + glob
    root = _project(tmp_path, _planted(row.path, row.kind, glob))
    lines = [(item["level"], item["message"]) for item in lint_rules(root) if f"'{glob}'" in item["message"]
             and "names nothing in the project" in item["message"]]
    level = "info" if sign else LEVELS.get(row.path, "info")
    assert lines == [(level, f"{row.path} '{glob}' names nothing in the project: {reason}")], lines


@pytest.mark.parametrize("row", _glob_keys(), ids=lambda row: row.path)
@pytest.mark.parametrize("glob", ["src/app/**", "src/**/*.py", "**/*.py", "src", "/src/app/**"])
def test_a_glob_that_names_something_or_cannot_be_told_gets_no_such_line(tmp_path, row, glob):
    root = _project(tmp_path, _planted(row.path, row.kind, glob))
    assert not [item for item in lint_rules(root) if "names nothing in the project" in item["message"]]


@pytest.mark.parametrize("glob, reason", [
    ("nowhere/**", "nowhere is not in the project"), ("src/nowhere/*.py", "src/nowhere is not in the project"),
    ("SRC/app/**", "SRC is not in the project"), ("scr/**", "scr is not in the project (did you mean 'src/**'?)"),
    ("src/../../x/**", "it leads out of the project"),
    ("!nowhere/**", "nowhere is not in the project"), ("src/app/a.py", None), ("src/../src/app/**", None),
    ("*/app/**", None), ("vendor", "vendor is not in the project"), ("", None)])
def test_names_nothing_reads_the_fixed_leading_part_in_its_exact_case(tmp_path, glob, reason):
    root = _project(tmp_path, {})
    assert names_nothing(glob, root) == reason


# ---------- the key table says how each key's globs are compared (the third look's L2, class A, and L3, class B) ----

def test_every_glob_key_of_the_table_says_how_its_globs_are_compared():
    from headrace.config_keys import GLOB_COMPARISON
    assert {row.path for row in _glob_keys()} == set(GLOB_COMPARISON)


@pytest.mark.parametrize("row", _glob_keys(), ids=lambda row: row.path)
def test_every_glob_key_of_the_table_says_the_consequence_of_a_glob_that_names_nothing(row):
    """the level of the line and the sentence that says why, per key, in the key table (names_nothing's caller reads
    it): the lead's ruling of 03:10"""
    from headrace.config_keys import GLOB_COMPARISON
    entry = GLOB_COMPARISON[row.path]
    assert entry.level == LEVELS.get(row.path, "info"), (row.path, entry)
    assert entry.exclusion_level == "info", (row.path, entry)  # an exclusion that names nothing loosens nothing
    assert entry.consequence and entry.consequence.endswith(".") is False, (row.path, entry)


@pytest.mark.parametrize("glob, anywhere, folded, reason", [
    ("vendor", False, False, "vendor is not in the project"), ("vendor", True, False, None),
    ("SRC/app/**", False, True, None), ("SRC/app/**", False, False, "SRC is not in the project")])
def test_names_nothing_reads_the_key_s_comparison(tmp_path, glob, anywhere, folded, reason):
    root = _project(tmp_path, {})
    assert names_nothing(glob, root, anywhere=anywhere, folded=folded) == reason


def test_a_protect_glob_in_another_case_closes_and_names_something(tmp_path):
    from headrace import safe_write_file
    root = _project(tmp_path, {"second_opinion": {"command": ["/opt/elsewhere/review"], "protect": ["SRC/app/**"]}})
    assert not [item for item in lint_rules(root) if "names nothing in the project" in item["message"]]
    assert safe_write_file("src/app/new.py", "def good():\n    return 1\n", str(root))["action"] == "rejected"


@pytest.mark.parametrize("key, rules, warned", [
    ("second_opinion.protect", {"second_opinion": {"command": ["/opt/elsewhere/review"], "protect": ["nothere"]}},
     True),
    ("scope", {"scope": ["src/**", "nothere"]}, True),
    ("enforcement.ignore_patterns", {"enforcement": {"ignore_patterns": ["nothere"]}}, False)])
def test_a_bare_name_is_a_root_path_where_the_key_anchors_at_the_root(tmp_path, key, rules, warned):
    root = _project(tmp_path, rules)
    found = [item["message"] for item in lint_rules(root) if f"{key} 'nothere' names nothing" in item["message"]]
    assert bool(found) is warned, found


def test_a_folded_glob_walks_on_by_the_real_names_as_a_case_telling_file_system_does(tmp_path, monkeypatch):
    """class H, caught by the linux3.10 lane: a case-telling file system is stood in for on every machine"""
    from headrace import unsearchable
    tree = {str(tmp_path): ["src"], str(tmp_path / "src"): ["app"], str(tmp_path / "src" / "app"): []}

    def listing(path, base=None):  # the one listing names_nothing asks (IT-1, stream three-files)
        if str(path) not in tree:
            return unsearchable.Listing(unsearchable.ABSENT)
        return unsearchable.Listing(unsearchable.PRESENT, None, tuple(tree[str(path)]))
    monkeypatch.setattr(unsearchable, "listing", listing)
    assert names_nothing("SRC/app/**", tmp_path, folded=True) is None
    assert names_nothing("SRC/app/**", tmp_path) == "SRC is not in the project"
