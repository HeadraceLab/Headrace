"""The layer graph of a last scan that holds a file the scan cannot read, before a write (dependency_cycles.layers: true;
ledger row N-439): one record says what could not be determined, of the files and of the layers together; and one more names the cycles
of layers behind an unread C++ header, which are counted as old."""
import pytest

from cycle_commits import git_env  # noqa: F401  (a fixture)
from old_side_unread import (COUNTED, TOOLS, cycles, fn, is_undetermined, offer, passes, project, records, says_it_once,
                             words)
from test_old_side_unread_layers import IN_DOUBT, INTO, NOT_UTF_8, PACKAGES, RULES, _bad, uses

pytestmark = pytest.mark.usefixtures("git_env")


@pytest.mark.parametrize("tool", TOOLS)
def test_a_new_cycle_of_files_is_refused_beside_layers_that_cannot_be_determined(tmp_path, tool):
    old = fn("one", broken=True)
    assert "b" not in words(old)
    root = project(tmp_path, {**PACKAGES, "one/a.py": old, "two/b.py": uses("two", "one.a")}, rules=RULES)
    found = offer(root, tool, "one/a.py", uses("one", "two.b"))
    assert not passes(tool, found) and (root / "one/a.py").read_text(encoding="utf-8") == old
    assert [each["file"] for each in cycles(found)] == ["one/a.py"], found["violations"]
    assert "one/a.py -> two/b.py -> one/a.py" in cycles(found)[0]["message"]
    said = records(found)
    assert len(said) == 1, found["skips"]
    is_undetermined(said[0]["note"], "one/a.py", "one", "two", way_out="")


@pytest.mark.parametrize("tool", TOOLS)
def test_files_and_layers_that_cannot_be_determined_have_one_record(tmp_path, tool):
    root = project(tmp_path, {**PACKAGES, "one/a.py": uses("one", "two.b", broken=True), "two/b.py": uses("two", "one.a")},
                   rules=RULES)
    found = offer(root, tool, "one/a.py", uses("one", "two.b"))
    assert passes(tool, found), found
    says_it_once(found, "one/a.py", "one/a.py", "two/b.py", "one", "two")


def test_the_one_sentence_of_files_and_layers(tmp_path):
    root = project(tmp_path, {**PACKAGES, "one/a.py": uses("one", "two.b", broken=True), "two/b.py": uses("two", "one.a")},
                   rules=RULES)
    note = records(offer(root, "check_new_code", "one/a.py", uses("one", "two.b")))[0]["note"]
    assert note.startswith("it cannot be determined whether one/a.py, two/b.py, or the layers one, two already depended on each "
                           "other in a circular dependency before this change: one/a.py could not be read as it was before"), note


@pytest.mark.parametrize("tool", TOOLS)
def test_a_write_counts_a_cycle_of_layers_behind_an_unread_header_as_old_and_says_so(tmp_path, tool):
    """As at a commit (test_old_side_unread_layers.py): here the cycle is truly new, and it is written with one record"""
    held, rel, text = IN_DOUBT
    root = project(tmp_path, {**INTO, "two/util.hpp": _bad(held)}, rules=RULES, language="cpp")
    found = offer(root, tool, rel, text)
    assert passes(tool, found), found
    says_it_once(found, "two/util.hpp", "one", "two", ending=COUNTED)
    assert records(found)[0]["note"] == (
        "it cannot be determined whether the layers one, two already depended on each other in a circular dependency between layers "
        f"before this change: two/util.hpp could not be read as it was before this change ({NOT_UTF_8}){COUNTED}")
    assert (root / rel).read_bytes() == (text.encode("utf-8") if tool == "safe_write" else _bad(held))

