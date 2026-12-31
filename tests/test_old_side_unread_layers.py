"""The layer graph of an old side that holds a file the scan cannot read (dependency_cycles.layers: true; ledger row
N-439): the layer of an unread file may have depended on every layer. An unread file of the families C#, Swift,
Java/Kotlin, Rust and PHP adds nothing. At a commit; before a write in test_old_side_unread_layers_write.py. A cycle of
layers that the old side has only through an include of an unread C++ header: more in test_old_side_counted_as_old.py."""
import pytest

from cycle_commits import git_env  # noqa: F401  (a fixture)
from old_side_unread import (BASE, CANNOT, CLOSES, COUNTED, STAGED, cycles, fn, is_undetermined, judged, offer, passes, project,
                             records, refused, since)
from unread_changed_files import on

pytestmark = pytest.mark.usefixtures("git_env")
both = pytest.mark.parametrize("road", (STAGED, BASE))
RULES = """dependency_cycles:
  layers: true
layers:
  - name: one
    pattern: 'one/**'
  - name: two
    pattern: 'two/**'
"""
PACKAGES = {"one/__init__.py": "", "two/__init__.py": ""}
CMAKE = "cmake_minimum_required(VERSION 3.10)\nproject(demo)\n"
GTEST = "#include <gtest/gtest.h>\n"


def _bad(text):
    """An undecodable byte in a name of the code"""
    return text.encode("utf-8") + b"int bad\xff;\n"


# The words of the scan for what _bad makes
NOT_UTF_8 = "UndecodableSource: the file cannot be decoded as C++ reads it: bytes that are not UTF-8 in its code"
# one -> two hangs on what two/util.hpp holds: were it test code, one/x.hpp would pass it over
INTO = {"CMakeLists.txt": CMAKE, "one/x.hpp": '#include "util.hpp"\n', "one/w.hpp": "struct W {};\n", "two/z.hpp": '#include "w.hpp"\n'}
# (what two/util.hpp holds in the old side, the file that the change writes and its text): a truly new cycle of layers
IN_DOUBT = (GTEST, "two/util.hpp", "struct U {};\n")


def uses(name, module, broken=False):
    """A module whose function returns what it imports from a package"""
    package, what = module.split(".")
    return f"from {package} import {what}\n\n\ndef {name}({':' if broken else '):'}\n    return {what}\n"


# ---------- at a commit ----------

S6 = ({**PACKAGES, "one/a.py": uses("one", "two.b", broken=True), "one/d.py": fn("four"), "two/b.py": fn("two"),
       "two/c.py": uses("three", "one.d")}, {"one/a.py": uses("one", "two.b")})
I9 = ({**PACKAGES, "one/old.py": fn("old", broken=True), "one/x.py": fn("six"), "one/e.py": fn("five"),
       "two/c.py": uses("three", "one.e"), "two/d.py": fn("four")}, {"one/x.py": uses("six", "two.d")})


@both
@pytest.mark.parametrize("head, change, unread", [(*S6, "one/a.py"), (*I9, "one/old.py")], ids=["repaired", "left alone"])
def test_the_layer_of_an_unread_file_may_have_depended_on_any(tmp_path, monkeypatch, capsys, head, change, unread, road):
    """The files form no cycle; the second is a stated limit: one/old.py imports nothing of the layer two"""
    refused(judged(monkeypatch, capsys, project(tmp_path, head, change=change, rules=RULES), road), unread, "one", "two")


def test_its_level_is_error_whatever_the_project_set(tmp_path, monkeypatch, capsys):
    rules = RULES.replace("  layers: true\n", "  layers: true\n  severity: warning\n")
    code, found = since(monkeypatch, capsys, project(tmp_path, S6[0], change=S6[1], rules=rules))
    assert [(each["file"], each["severity"]) for each in cycles(found)] == [("one/a.py", "error")] and code == 1
    is_undetermined(cycles(found)[0]["message"], "one/a.py", "one", "two")


def test_a_layer_that_was_read_and_reached_none_makes_the_cycle_new(tmp_path, monkeypatch, capsys):
    """two/c.py was read, and the layer two depended on nothing"""
    head = {**PACKAGES, "one/a.py": uses("one", "two.c", broken=True), "one/d.py": uses("four", "two.c"),
            "one/e.py": fn("five"), "two/c.py": fn("three")}
    repo = project(tmp_path, head, change={"one/a.py": uses("one", "two.c"), "two/c.py": uses("three", "one.e")},
                   rules=RULES)
    code, found = since(monkeypatch, capsys, repo)
    assert len(cycles(found)) == 1 and code == 1
    assert CLOSES.search(cycles(found)[0]["message"]) and "between layers" in cycles(found)[0]["message"]


def test_an_unread_file_in_no_layer_adds_nothing(tmp_path, monkeypatch, capsys):
    """The cycle of the layers is new, as it is with that file whole"""
    head = {**PACKAGES, "other/z.py": fn("nine", broken=True), "one/x.py": fn("six"), "one/e.py": fn("five"),
            "two/c.py": uses("three", "one.e"), "two/d.py": fn("four")}
    code, found = since(monkeypatch, capsys, project(tmp_path, head, change=I9[1], rules=RULES))
    assert len(cycles(found)) == 1 and code == 1 and CLOSES.search(cycles(found)[0]["message"])


def test_its_level_is_error_on_a_file_of_a_family_of_warnings_too(tmp_path, monkeypatch, capsys):
    """The level goes by the outcome, not by the family of the file that takes the finding: one/A.java comes first"""
    head = {**S6[0], "one/A.java": "package one;\n\npublic class A {}\n"}
    change = {**S6[1], "one/A.java": "package one;\n\npublic class A { }\n"}
    code, found = since(monkeypatch, capsys, project(tmp_path, head, change=change, rules=RULES, language="[python, java]"))
    assert [(each["file"], each["severity"]) for each in cycles(found)] == [("one/A.java", "error")] and code == 1
    is_undetermined(cycles(found)[0]["message"], "one/a.py", "one", "two")


@both
@pytest.mark.parametrize("bad", [b"\xff", b""], ids=["unread", "whole"])
def test_an_include_that_a_header_in_no_layer_may_have_moved(tmp_path, monkeypatch, capsys, bad, road):
    """a/util.hpp lies in no layer. It includes a test framework, so app/x.hpp reaches b/util.hpp; unread, that is not known"""
    rules = RULES.replace("'one/**'", "'app/**'").replace("'two/**'", "'b/**'")
    head = {"CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\nproject(demo)\n",
            "a/util.hpp": b"#include <gtest/gtest.h>\nstruct Helper" + bad + b" {};\n", "b/util.hpp": "struct U {};\n",
            "app/x.hpp": '#include "util.hpp"\n', "app/w.hpp": "struct W {};\n", "b/z.hpp": '#include "w.hpp"\n'}
    repo = project(tmp_path, head, change={"a/util.hpp": "#include <gtest/gtest.h>\nstruct Helper {};\n// a comment\n"},
                   rules=rules, language="cpp")
    outcome = judged(monkeypatch, capsys, repo, road)
    if bad:
        refused(outcome, "a/util.hpp", "one", "two")
    else:
        assert "circular dependency" not in outcome[1] and outcome[0] == 0, outcome[1]


def test_the_sentence_of_layers_at_a_commit(tmp_path, monkeypatch, capsys):
    found = cycles(since(monkeypatch, capsys, project(tmp_path, S6[0], change=S6[1], rules=RULES))[1])[0]
    assert found["message"].startswith("it cannot be determined whether the layers one, two already depended on each other in a "
                                       "circular dependency between layers before the changes since HEAD: one/a.py could"), found
    assert "[rule: dependency_cycles.layers " in judged(monkeypatch, capsys, tmp_path / "repo", STAGED)[1]


@pytest.mark.parametrize("road", (STAGED, "tree", "hook"))
def test_a_commit_counts_a_cycle_of_layers_behind_an_unread_header_as_old_and_says_so(tmp_path, monkeypatch, capsys, road):
    """The old side has the cycle only through an include of a C++ header that could not be read, which may have been test code: here
    the cycle is truly new. The commit passes, with one line (the designer's answer of 2026-12-28, section 5)"""
    held, rel, text = IN_DOUBT
    repo = project(tmp_path, {**INTO, "two/util.hpp": _bad(held)}, change={rel: text}, rules=RULES, language="cpp")
    code, out = on(road, monkeypatch, capsys, repo)
    assert [line for line in out.splitlines() if CANNOT in line] == [
        "Skipped: it cannot be determined whether the layers one, two already depended on each other in a circular dependency between "
        f"layers before this commit: two/util.hpp could not be read as it was in HEAD ({NOT_UTF_8}){COUNTED}"], out
    assert out.count(COUNTED) == 1 and not CLOSES.search(out) and code == 0, out


def test_check_base_refuses_that_cycle_as_undetermined(tmp_path, monkeypatch, capsys):
    """So a CI that reads the exit status alone gets no 0 for it"""
    held, rel, text = IN_DOUBT
    repo = project(tmp_path, {**INTO, "two/util.hpp": _bad(held)}, change={rel: text}, rules=RULES, language="cpp")
    refused(on(BASE, monkeypatch, capsys, repo), "two/util.hpp", "one", "two")


@both
def test_with_the_header_read_in_head_that_cycle_is_refused_as_new(tmp_path, monkeypatch, capsys, road):
    """The control of the two tests above: one byte less in HEAD, and the change closes the cycle of layers"""
    held, rel, text = IN_DOUBT
    repo = project(tmp_path, {**INTO, "two/util.hpp": held}, change={rel: text}, rules=RULES, language="cpp")
    code, out = judged(monkeypatch, capsys, repo, road)
    assert CLOSES.search(out) and "between layers" in out and "it cannot be determined" not in out and code == 1, out


def test_with_the_header_read_by_the_last_scan_that_cycle_is_refused_as_new(tmp_path):
    """The control of the same input before a write (test_old_side_unread_layers_write.py)"""
    held, rel, text = IN_DOUBT
    root = project(tmp_path, {**INTO, "two/util.hpp": held}, rules=RULES, language="cpp")
    found = offer(root, "check_new_code", rel, text)
    assert not passes("check_new_code", found) and len(cycles(found)) == 1 and records(found) == [], found
    assert "between layers" in cycles(found)[0]["message"], found


@both
def test_an_include_that_led_to_a_header_which_the_scan_leaves_out(tmp_path, monkeypatch, capsys, road):
    """two/util.h lies under no C++ root, so the .h rule leaves it out of the scan; the include has its layer all the same"""
    head = {"cpp/CMakeLists.txt": CMAKE, "one/CMakeLists.txt": CMAKE, "one/x.cpp": '#include "util.h"\n', "one/__init__.py": "",
            "one/m.py": "X = 1\n", "two/__init__.py": "", "two/p.py": "from one import m\n", "two/util.h": "struct U {};\n",
            "cpp/a/util.h": _bad(GTEST)}
    repo = project(tmp_path, head, change={"cpp/a/util.h": GTEST + "// a comment\n"}, rules=RULES, language="[python, cpp]")
    refused(judged(monkeypatch, capsys, repo, road), "cpp/a/util.h", "one", "two")


def test_the_result_for_a_record_of_layers_stands_on_what_is_there(tmp_path, monkeypatch, capsys):
    """The record names the unread file alone, which the change deletes; app holds no changed file, so the result is of the path"""
    head = {**S6[0], "app/x.py": fn("ten")}
    change = {"one/a.py": None, "one/n.py": "# another file\nfrom two import b\n\n\ndef other_name():\n    return b, 1, 2, 3\n"}
    code, found = since(monkeypatch, capsys, project(tmp_path, head, change=change, rules=RULES), "app")
    held = [each for each in found["files"] if any("the layers one, two" in record["note"] for record in each["skips"])]
    assert [each["file"] for each in held] == ["app"] and code == 0, found

