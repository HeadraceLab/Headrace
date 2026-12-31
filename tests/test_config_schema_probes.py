"""The schema against the loader beyond the conformance suite's samples (brief schema of 2026-11-24, item 4b): null
for every key, and values at the edges of what a kind's validator accepts, each written into every file the key may
be in (tests/test_config_schema_truth.py: targets). A case where the loader and the schema disagree is a named strict
expected failure (DISAGREE) with its reason: the schema cannot say it (JSON Schema has no relation between two keys,
no integer apart from 1.0, no regex that compiles a regex) or the table holds no row for it, or two keys of one kind
are read differently. The brief's report lists each with this file as its reproduction.

For the kinds built on the project path the schema is an aid that may take more than the loader and never less; the
loader is the judge (design K1, line A2, row N-45): a value only the loader refuses is no expected failure but a cell
of LOADER_ONLY_CELLS, whose words the schema's description of the key says (config_schema_kinds.LOADER_ONLY), and one
test holds the direction for every value of those kinds the suite writes."""
import pytest

from conformance.key_samples import doc_with
from conformance.schema_subset import errors
from headrace.config_keys import ENFORCEMENT_FILE, ROWS, RULES_FILE, row
from test_config_schema_truth import assert_agree, loader_errors, schemas, targets, write_project

_R, _E, _PY, _RR = RULES_FILE, ENFORCEMENT_FILE, "rules.python.yaml", "rules.r.yaml"
_NULL_BOOL = "a null of this switch counts as not written, while a null of the other switches is a wrong value"
_FLOAT = "a whole number written with a fraction (100.0) is an integer to JSON Schema and no integer to the loader"
_R_INNER = "the table holds no row for the keys inside this value of the r section, so the schema takes any"
_R_EMPTY = "the r section's lists take no empty string, while the other lists of strings (naming.ignore) do"
_SILENT = ("enforcement.ignore_patterns leaves out what is no glob without a word, while scope (of the same kind) "
           "reports it")
_RULE_NAME = "a rule's name may be blanks, while the other non-empty texts (a layer's name, an id) may not"
_RELATION = "a soft threshold not below its limit: JSON Schema has no relation between two keys"
_REGEX = "the schema cannot compile a regex or try it on an empty line"
_FLOOR = ("min_lines below the floor is raised to it with a message: the floor is the key's, and the kind (positive "
          "int) is shared with keys that have none")


def _built_on_project_path(key) -> bool:
    """Whether the schema of the key's kind is the project path's pattern or is built on it: its pattern ends in the
    project path's own (baseline path puts its refusals in front of it), read from the schema the kind's builder
    gives, whatever the kind is called and however the builder reaches _project_path (the lead's ruling 6 of w71)"""
    from headrace.config_schema import family_object
    from headrace.config_schema_kinds import KIND_SCHEMAS, _project_path
    builder = KIND_SCHEMAS.get(key.kind)
    if builder is None:
        return False
    pattern = builder(key, None, family_object).get("pattern")
    return isinstance(pattern, str) and pattern.endswith(_project_path(key, None)["pattern"][1:])


# (path, value, the files where they disagree and why): in a file not named they agree
# PROBES counts, in its third element, the files where the loader and the schema disagree on a value, each held as a
# strict expected failure; an entry is added only by the lead, with a reason, seen by an independent look (L2).
PROBES = [
    ("size.max_file_lines", True, {}),
    ("size.severity", {"file": "error"}, {}),
    ("size.severity", {"filez": "error"}, {}),
    ("size.severity", {"file": "loud"}, {}),
    ("duplication.max_score", 101, {}),
    ("duplication.content.min_lines", 2, {_R: _FLOOR}),
    ("naming.files", "snake_case|Nope", {}),
    ("naming.files", "|", {}),
    ("naming.files", "", {}),
    ("naming.files", " snake_case ", {}),
    ("naming.ignore", [""], {}),
    ("naming.ignore", [1], {}),
    ("naming.ignore", {"append": ["x"]}, {}),
    ("r.read_only", "x", {}),
    ("r.top_level", [{"x": 1}], {_R: _R_INNER, _RR: _R_INNER}),
    ("r.top_level", [5], {_R: _R_INNER, _RR: _R_INNER}),
    ("r.implicit_globals", {"zz": 1}, {_R: _R_INNER, _RR: _R_INNER}),
    ("r.implicit_globals", {"severity": "loud"}, {_R: _R_INNER, _RR: _R_INNER}),
    ("r.require", {"renv_lock": "yes"}, {_R: _R_INNER, _RR: _R_INNER}),
    ("r.artifacts", {"allowed": ["a"]}, {}),
    ("r.artifacts", {"zz": 1}, {_R: _R_INNER, _RR: _R_INNER}),
    ("r.side_effects", [{"scope": "nowhere"}], {_R: _R_INNER, _RR: _R_INNER}),
    ("enforcement.rules[].name", " ", {_R: _RULE_NAME, _E: _RULE_NAME}),
    ("enforcement.rules[].threshold", 0, {}),
    ("enforcement.rules", [5], {}),
    ("enforcement.rules", [], {}),
    ("enforcement.ignore_patterns", [1], {_R: _SILENT, _E: _SILENT}),
    ("enforcement.ignore_patterns", [], {_R: _SILENT, _E: _SILENT}),
    ("enforcement.ignore_patterns", " , ", {_R: _SILENT, _E: _SILENT}),
    ("scope", [], {}),
    ("scope", [1], {}),
    ("scope", " , ", {}),
    ("scope", ["src/**", 1], {}),
    ("layers[].name", " ", {}),
    ("layers[].pattern", ",", {}),
    ("layers[].pattern", [1, "src/**"], {}),
    ("layers[].pattern", [" "], {}),
    ("layers[].pattern", [","], {}),
    ("layers[].forbidden_dependencies", [1], {}),
    ("layers[].forbidden_dependencies", [""], {}),  # review F2
    ("layers[].forbidden_dependencies", [" "], {}),
    ("layers[].forbidden_dependencies", "name, ,name", {}),  # names the layer the sample writes (C03-1)
    ("layers[].forbidden_packages", ["x*"], {}),
    ("forbidden_packages", ["a b"], {}),
    ("forbidden_packages", "pickle, os", {}),
    ("forbidden_packages", [1], {}),
    ("forbidden_patterns.custom[].regex", "x" * 1001, {}),
    ("forbidden_patterns.custom[].id", " ", {}),
    ("forbidden_patterns.custom[].message", " ", {}),
    ("forbidden_patterns.custom[].languages", [], {}),
    ("forbidden_patterns.custom[].languages", ["go", "cobol"], {}),
    ("forbidden_patterns.ignore_names", [""], {}),
    ("forbidden_patterns.ignore_names", "x", {}),
    ("exemptions[].reason", " ", {}),
    ("exemptions[].pattern", " , ", {}),
    ("exemptions[].checks", [" naming "], {}),
    ("exemptions[].checks", [], {}),
    ("exemptions[].checks", ["naming", "naming"], {}),
    ("test_presence.patterns", ["{x}.py"], {}),
    ("test_presence.patterns", ["{dir}.py"], {}),
    ("test_presence.patterns", ["{{a}}_{stem}.py"], {}),
    ("test_presence.patterns", [" "], {}),
    ("test_presence.patterns", "x", {}),
    ("language", "Python", {}),
    ("language", " python , go ", {}),
    ("language", ["Python"], {}),
    ("language", "", {}),
    ("language", ["python", ""], {}),
    ("language", "cobol", {}),
    ("baseline.file", " ", {}),
    ("baseline.file", "/abs.json", {}),  # AZL-40 (d): refused by a pattern, as the loader refuses them
    ("baseline.file", "../x.json", {}),
    ("baseline.file", ".", {}),
    ("baseline.file", "C:\\x.json", {}),
    ("baseline.file", "a/../x.json", {}),
    ("safe_write.allow_extensions", [".tar.gz"], {}),
    ("safe_write.allow_extensions", ["md"], {}),
    ("safe_write.allow_extensions", ["."], {}),
    ("safe_write.allow_extensions", [" .md "], {}),
    ("safe_write.allow_extensions", "md", {}),
    ("safe_write", 5, {}),
    ("project", {"a": 1}, {}),
]
# The reasons that hold for every row of a kind (or of a section's kind), each with the values that show it: the cells
# are generated from the rows, so that a key of the reason is not missed by being unlisted (review F4)
# BY_REASON counts the reasons for which the loader and the schema disagree on every row of a kind, each held as a
# strict expected failure on each cell it generates; an entry is added only by the lead, with a reason, seen by an
# independent look (L2).
BY_REASON = [
    (lambda key: key.kind in ("positive int", "score", "soft limit"), ("float",), _FLOAT),
    (lambda key: key.kind == "soft limit", (10 ** 6,), _RELATION),
    (lambda key: key.kind == "strings" and key.path.startswith("r."), ("", " ", [""], [" "]), _R_EMPTY),
    (lambda key: key.kind == "regex", ("(", "[", "\\p{L}", "a*", "^", "$", "a|"), _REGEX),
]
# Values of the packages kind at the edges of the loader's forms, which the schema now says (review F4, D9 expressed)
PACKAGE_EDGES = ("", [""], ["a.."], [".a"], ["a/"], ["a::"], ["os,pickle"], ["a b"], ["x*"], "pickle, os", ["\\os"],
                 ["std::process"], ["Illuminate\\Support"], ["@scope/name"], ["lodash/fp"], ["a//b"],
                 # AZL-40 (a): a blank that is no ASCII at the end of an item is stripped, inside a PHP name kept
                 ["Z\\\u00a0"], ["Z\\\u2028"], "a\\\u00a0, b", ["Z\\\u00a0Z"])
# Soft thresholds against the limit of another level (D3): an entry's against the section's, the section's against
# an entry's
# RELATION_PAIRS counts the documents on which the schema cannot see a relation between two keys, each held as a strict
# expected failure (_RELATION); an entry is added only by the lead, with a reason, seen by an independent look (L2).
# the first: an entry's soft threshold above the largest built-in function limit (design A: the families', 70)
RELATION_PAIRS = [{"size": {"overrides": [{"pattern": "src/**", "warn_function_lines": 80}]}},
                  {"size": {"warn_file_lines": 2, "overrides": [{"pattern": "src/**", "max_file_lines": 1}]}}]


def _by_reason():
    from conformance.key_samples import good
    for select, values, reason in BY_REASON:
        for key in ROWS:
            if select(key):
                for value in values:
                    value = float(good(key.path)) if value == "float" else value
                    for file, _ in targets(key):
                        yield pytest.param(key.path, value, file, id=f"{file}-{key.path}-{value!r:.30}-by-reason",
                                           marks=[pytest.mark.xfail(strict=True, reason=reason)])
    for key in ROWS:
        if key.kind == "packages":
            for value in PACKAGE_EDGES:
                for file, _ in targets(key):
                    yield pytest.param(key.path, value, file, id=f"{file}-{key.path}-{value!r:.30}-package")


@pytest.mark.parametrize("path, value, file", list(_by_reason()))
def test_the_cells_of_each_reason_from_the_rows(path, value, file, tmp_path):
    assert_agree(tmp_path, path, value, file)


@pytest.mark.parametrize("doc", RELATION_PAIRS)
@pytest.mark.xfail(strict=True, reason=_RELATION)
def test_a_soft_threshold_against_the_limit_of_another_level(doc, tmp_path):
    found = loader_errors(write_project(tmp_path, {RULES_FILE: doc}))
    assert bool(found) == bool(errors(schemas()[0], doc)), found


# null for every key: the switches whose null counts as not written, where a null of the kind is a wrong value
# NULL_DISAGREE counts the files and switches where a null is read otherwise by the loader and the schema, each held as
# a strict expected failure; an entry is added only by the lead, with a reason, seen by an independent look (L2).
NULL_DISAGREE = {(file, path): _NULL_BOOL for path, files in (
    ("enforcement.enabled", (_R, _E)), ("scan.gitignore", (_R,)), ("scan.js_workspaces", (_R,)), ("scan.js_aliases", (_R,)), ("scan.detect_by_files", (_R,)),
    ("r.targets_file", (_R, _RR)),
    ("r.file_targets", (_R, _RR)), ("r.closure_writes", (_R, _RR))) for file in files}


def _params():
    params = []
    for path, value, disagree in PROBES:
        for file, _ in targets(row(path)):
            marks = [pytest.mark.xfail(strict=True, reason=disagree[file])] if file in disagree else []
            params.append(pytest.param(path, value, file, id=f"{file}-{path}-{value!r:.30}", marks=marks))
    for key in ROWS:
        for file, _ in targets(key):
            reason = NULL_DISAGREE.get((file, key.path))
            marks = [pytest.mark.xfail(strict=True, reason=reason)] if reason else []
            params.append(pytest.param(key.path, None, file, id=f"{file}-{key.path}-null", marks=marks))
    return params


@pytest.mark.parametrize("path, value, file", _params())
def test_the_schema_rejects_a_value_exactly_when_rules_check_reports_an_error(path, value, file, tmp_path):
    assert_agree(tmp_path, path, value, file)


def test_every_listed_file_is_a_file_the_key_may_be_in():
    for path, _, disagree in PROBES:
        assert set(disagree) <= {file for file, _ in targets(row(path))}, path
    for file, path in NULL_DISAGREE:
        assert file in {name for name, _ in targets(row(path))}, path


# ---------- family rules: what the loader reports in a family file and the schema of the family ----------

_SHARED_R = ("the loader reads r in the rules of the family r only; any other section without effect for the family "
             "is a warning of rules check, and the table tells the two apart by no column")
_SWITCHES_NOTHING = "a switch entry needs an id of the shared rules: the family file's schema cannot see them"

# (family, the family file's mapping, the shared rules file's mapping or None) -> why they disagree, or None
# FAMILY_PROBES counts, in its fourth element, the family files on which the loader and the schema disagree, each held
# as a strict expected failure; an entry is added only by the lead, with a reason, seen by an independent look (L2).
FAMILY_PROBES = [
    ("go", {"layers": []}, None, None),
    ("go", {"size": {"overrides": []}}, None, None),
    ("go", {"unused_imports": {"enabled": True}}, None, None),
    ("go", {"size": {"max_class_methods": 5}}, None, None),
    ("go", {"r": {}}, None, _SHARED_R),
    ("r", {"r": {"targets_file": True}}, None, None),
    ("go", {"naming": {"ignore": {"append": ["x"]}}}, None, None),
    ("go", {"naming": {"ignore": {"append": ["x"], "zz": 1}}}, None, None),
    ("go", {"forbidden_patterns": {"custom": [{"id": "x", "enabled": False}]}},
     {"forbidden_patterns": {"custom": [{"id": "x", "regex": "x"}]}}, None),
    ("go", {"forbidden_patterns": {"custom": [{"id": "y", "enabled": False}]}},
     {"forbidden_patterns": {"custom": [{"id": "x", "regex": "x"}]}}, _SWITCHES_NOTHING),
    ("go", {"forbidden_patterns": {"custom": [{"id": "x", "enabled": "no"}]}},
     {"forbidden_patterns": {"custom": [{"id": "x", "regex": "x"}]}}, None),
    ("go", {"forbidden_patterns": {"custom": [{"id": "x"}]}}, None, None),
]


@pytest.mark.parametrize("family, doc, shared, reason", [
    pytest.param(*probe, id=f"{probe[0]}-{index}",
                 marks=[pytest.mark.xfail(strict=True, reason=probe[3])] if probe[3] else [])
    for index, probe in enumerate(FAMILY_PROBES)])
def test_a_family_file_validates_exactly_when_rules_check_reports_no_error(family, doc, shared, reason, tmp_path):
    files = {f"rules.{family}.yaml": doc, **({RULES_FILE: shared} if shared is not None else {})}
    found = loader_errors(write_project(tmp_path, files))
    rejected = errors(schemas()[2](family), doc) + (errors(schemas()[0], shared) if shared is not None else [])
    assert bool(found) == bool(rejected), (found, rejected)


def test_a_probe_is_written_as_the_smallest_file():
    assert doc_with("layers[].name", " ") == {"layers": [{"name": " ", "pattern": "src/**"}]}


def _schema_named_only(key, inner, family_of=None):
    """A builder that is not built on the project path: only these words name _project_path(key, inner)"""
    return {"type": "string", "pattern": "^x$"}


def _through_a_helper(key, inner):
    from headrace.config_schema_kinds import _project_path
    return _project_path(key, inner)


def test_the_counting_row_selects_a_kind_by_its_schema_not_by_its_builder_s_text(monkeypatch):
    """The look's F8 (2026-12-18), the lead's ruling 6 of w71: the cell of a .. after a named part selects every kind
    whose schema's pattern is the project path's pattern or ends in it, by the schema itself: a builder whose text
    only names _project_path( is not selected, and one that reaches it through a helper is"""
    from headrace import config_schema_kinds as kinds
    monkeypatch.setitem(kinds.KIND_SCHEMAS, "named only", _schema_named_only)
    monkeypatch.setitem(kinds.KIND_SCHEMAS, "by a helper",
                        lambda key, inner, family_of=None: _through_a_helper(key, inner))
    base = row("baseline.file")
    assert not _built_on_project_path(base._replace(kind="named only"))
    assert _built_on_project_path(base._replace(kind="by a helper"))
    assert _built_on_project_path(base)


# ---------- the kinds built on the project path: the schema an aid, the loader the judge (design K1, line A2, N-45) ----

def _cells():
    """(select, values, the sentence of config_schema_kinds.LOADER_ONLY that says why only the loader refuses them)"""
    from headrace.config_schema_kinds import FORMAT_IN_A_NAME, LEAVES_BY_PARENT, NOT_A_PATH_WORDS, OWN_BY_PARENT
    baseline = lambda key: key.kind == "baseline path"  # noqa: E731
    return [(_built_on_project_path, ("a/../../x.json",), LEAVES_BY_PARENT),
            (baseline, ("a/../.headrace/enforcement.json", ".headrace/../.headrace/enforcement.json"), OWN_BY_PARENT),
            (baseline, ("a\x00b.json", "a/\x00/b.json"), NOT_A_PATH_WORDS),
            (baseline, (".g\u200bit/x.json", ".git\u200b/x.json", ".head\u200brace/enforcement.json",
                        ".headrace/enforce\u200bment.json"), FORMAT_IN_A_NAME)]


def _loader_only():
    for select, values, words in _cells():
        for key in ROWS:
            if select(key):
                for value in values:
                    for file, _ in targets(key):
                        yield pytest.param(key.path, value, file, words, id=f"{file}-{key.path}-{value!r:.30}-loader")


def _description(schema, path):
    """The description of path's node in schema (the key's own; any of its alternatives)"""
    from test_config_schema import _nodes
    return " ".join(node.get("description", "") for name, node in _nodes(schema) if name == path)


@pytest.mark.parametrize("path, value, file, words", list(_loader_only()))
def test_a_value_only_the_loader_refuses_is_said_in_words_in_the_schema(path, value, file, words, tmp_path):
    """Each cell: the loader refuses it, the schema takes it (were it refused by both, the cell would be dropped), and
    the schema's description of the key says why in the words of LOADER_ONLY"""
    doc = doc_with(path, value)
    schema = dict(targets(row(path)))[file]
    assert loader_errors(write_project(tmp_path, {file: doc})), (path, value)
    assert not errors(schema, doc), (path, value)
    assert words in _description(schema, path), _description(schema, path)


def test_every_key_built_on_the_project_path_has_each_cell_of_its_kind():
    """The lead's rulings on the look's L1 and L4 (2026-12-17) and ruling 4 of w71, kept: the cells follow a kind
    wherever it goes, so a key of such a kind without its cells would fail here, not pass unseen"""
    from headrace.config_schema_kinds import FORMAT_IN_A_NAME, LEAVES_BY_PARENT, NOT_A_PATH_WORDS, OWN_BY_PARENT
    built = [key for key in ROWS if _built_on_project_path(key)]
    assert {"baseline.file", "layers[].allowed_dependencies[].from"} <= {key.path for key in built}
    cells = {(param.values[0], param.values[3]) for param in _loader_only()}
    for key in built:
        assert (key.path, LEAVES_BY_PARENT) in cells, key.path
        if key.kind == "baseline path":
            assert {(key.path, OWN_BY_PARENT), (key.path, NOT_A_PATH_WORDS), (key.path, FORMAT_IN_A_NAME)} <= cells, key.path


def _path_values(key):
    """Every value the suite writes for a key built on the project path: its samples, its probes, the cells only the
    loader refuses, and edges of the pattern"""
    from conformance.key_samples import bad, good
    values = [good(key.path), bad(key.path), None, "", " ", ".", "./x.json", "../x.json", "/abs.json", "C:\\x.json",
              "a/../x.json", "x.json", ".git/x.json", "GIT~1/x.json", ".headrace/enforcement.json", "x.JSON", "x.txt"]
    values += [value for probe_path, value, _ in PROBES if probe_path == key.path]
    values += [cell for select, cell_values, _ in _cells() if select(key) for cell in cell_values]
    return values


def _direction_cells():
    for key in ROWS:
        if _built_on_project_path(key):
            for value in _path_values(key):
                for file, _ in targets(key):
                    yield pytest.param(key.path, value, file, id=f"{file}-{key.path}-{value!r:.30}-direction")


@pytest.mark.parametrize("path, value, file", list(_direction_cells()))
def test_the_schema_of_a_path_never_refuses_what_the_loader_takes(path, value, file, tmp_path):
    """The direction (design K1, N-45 (ii)): every value of a kind built on the project path that the schema refuses,
    the loader refuses"""
    doc = doc_with(path, value)
    schema = dict(targets(row(path)))[file]
    if errors(schema, doc):
        assert loader_errors(write_project(tmp_path, {file: doc})), (path, value)
