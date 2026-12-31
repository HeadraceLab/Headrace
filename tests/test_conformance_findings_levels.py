"""Every key that sets the level of a kind's findings is named by exactly the rows of the table of kinds it affects
(headrace.core_findings, Kind.level_keys; review of S2, finding F2), each shown by a run that sets the key and sees the
level of those kinds' findings move, and of no other kind's (conformance.finding_levels).

The keys were found by reading the checkers, not by their names alone: SizeChecker reads size.severity (a level or a
mapping per finding), size.container_severity, and through size.overrides the same two keys of the matching entry;
DuplicationChecker duplication.severity and the content mapping's severity (duplication.content.severity);
TestCoverageChecker test_presence.severity; ForbiddenPatternChecker forbidden_patterns.severity and each custom entry's
severity; UnusedImportsChecker unused_imports.severity; the implicit-globals check the severity of the
r.implicit_globals mapping (config_r). The other kinds' levels are fixed by their checkers (the R manifest findings,
the numbered file names, a source() outside the entry points and a write into a read-only directory at their own
level: Kind.severity_by_family). Every key holds in the family rules as well (languages.<family>)."""
import pytest

from conformance import finding_levels
from conformance.finding_levels import KEYS, moved
from headrace.config_keys import PER_LANGUAGE, ROWS, row
from headrace.core_findings import KINDS

LEVEL_KEYS = sorted({key for kind in KINDS for key, _ in kind.level_keys})


def _rows_naming(key):
    return {kind.name for kind in KINDS if key in dict(kind.level_keys)}


def _known(key):
    """Whether the key is a key of the table of keys, or a key of one of its mappings"""
    try:
        return row(key) is not None
    except KeyError:
        parent, name = key.rsplit(".", 1)
        return row(parent).kind == "mapping" and name in row(parent).default


def test_every_level_key_of_the_table_of_keys_is_named_by_a_row():
    severity_keys = sorted(key.path for key in ROWS if key.path.endswith("severity"))
    assert [key for key in severity_keys if not _rows_naming(key)] == []


def test_every_level_key_a_row_names_is_a_key_of_the_rules():
    assert [key for key in LEVEL_KEYS if not _known(key)] == []


def test_every_level_key_is_shown_by_a_run():
    assert sorted(KEYS) == LEVEL_KEYS


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    base = tmp_path_factory.mktemp("levels")
    return {key: moved(base / str(index), key) for index, key in enumerate(KEYS)}


@pytest.mark.parametrize("key", list(KEYS))
def test_a_level_key_moves_the_level_of_exactly_the_rows_that_name_it(key, runs):
    assert set(runs[key]) == _rows_naming(key)
    moved_to = {"info"} if key in finding_levels._DEFAULT_ERROR else {"error"}  # set to the other end of its default
    assert all(levels == moved_to for levels in runs[key].values())


def _size_case(message: str) -> str:
    if "; the limit is" in message:
        return "soft"
    return "container" if message.startswith("container function") else "other"


def test_each_case_of_size_moves_its_own_findings(tmp_path):
    """size.container_severity (and its override) moves every container note and nothing else, size.severity (and its
    override) every other size finding but the soft-threshold notices, which stay info under every key (the cases of
    Kind.level_keys)"""
    from conformance import finding_levels as levels
    for key, case in (("size.container_severity", "container"), ("size.severity", "other"),
                      ("size.overrides[].container_severity", "container"), ("size.overrides[].severity", "other"),
                      ("overrides[].container_severity", "container"), ("overrides[].severity", "other")):
        rules = levels.PY_BASE
        before = levels.levels(tmp_path / key / "a", "py", rules)
        after = levels.levels(tmp_path / key / "b", "py", levels._set(rules, key))
        size = [(_size_case(message), before[(rel, kind, message)], level)
                for (rel, kind, message), level in after.items() if kind == "size" and (rel, kind, message) in before]
        assert {found for found, _, _ in size} == {"soft", "container", "other"}, key
        for found, old, new in size:
            if found == "soft":
                assert old == new == "info", key
            else:
                assert (new == "error") == (found == case) and (old == new) == (found != case), (key, found)


def test_the_default_level_is_the_default_of_the_kind_s_first_level_key():
    for kind in KINDS:
        if kind.level_keys:
            key = kind.level_keys[0][0]
            try:
                default = row(key).default
            except KeyError:
                parent, name = key.rsplit(".", 1)
                default = row(parent).default[name]
            if default is PER_LANGUAGE:  # each family's own level: the row's cells (the designer's reply 5, Q1)
                assert {severity for _, severity, _ in kind.severity_by_family} >= {kind.severity}, kind.name
                continue
            assert default == kind.severity, kind.name
