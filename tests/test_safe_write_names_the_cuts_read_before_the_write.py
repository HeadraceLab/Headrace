"""The answer of a safe_write that writes names the cuts that the check made before the write read (ledger row N-285; the
designer's letter (2) of 2026-12-24, his line 28: a step that read a cut and does not name it is the silence of an
earlier letter).

The dependency cycle step compares the project before the write with the project after it, so only the check BEFORE
the write reads the edges; the check after it, as a rule, finds the file as the scan holds it and compares nothing.
The answer is made of the second check, so a cut the first one read stood nowhere in it. The records are carried as the first check gave them: no check runs again, and no verdict moves. A
record about the written file itself is left to the check after the write, which speaks for the file as it is, unless
its one check is the dependency cycle step, which that check, as a rule, does not make: the line of content the scan
cannot read (tests/test_cycle_step_unread_entry.py), the one record that counts the file's own cuts, and the record of
a search through Rust glob uses its own use started are carried."""
import json
import os

import pytest

from headrace import Headrace, rust_globs
from headrace.enforcement import EnforcementLayer

from _cut_edges import CARGO, LONG_USE, many_files, names as names_of_the_cut
from test_php_statement_and_if_depth_said import PADDING, _nested, _php_pair, _write
from test_rust_glob_cut_named import USES_THING
from test_rust_glob_cut_named import _project as _glob_project

PHP_B = "<?php\nnamespace App;\nuse App\\A;\nclass B {}\n"
BACK = '#if defined(LEVEL_0)\n#include "a.h"\n#endif\n'


def _php(root, cut):
    return _php_pair(root, PADDING if cut else ""), "src/B.php", PHP_B


def _cpp(root, cut):
    return _write(root, {"src/a.h": _nested(65 if cut else 64, '#include "b.h"'), "src/b.h": "\n"}), "src/b.h", BACK


def _glob(root, cut):
    return _glob_project(root, "pub struct Other;\n"), "src/b.rs", USES_THING


# (language, the project and the write that would close a cycle the cut hides, the rule of the record)
CUTS = [pytest.param("php", _php, "php statements", id="php use"),
        pytest.param("cpp", _cpp, "#if depth", id="cpp #if with an include"),
        pytest.param("rust", _glob, "rust glob search", id="rust glob search")]


def _tool(name):
    from headrace.tools import get_all_tools
    return next(tool for tool in get_all_tools() if tool.get_name() == name)


@pytest.fixture
def budget(monkeypatch):
    monkeypatch.setattr(rust_globs, "GLOB_SEARCH_BUDGET", 3, raising=False)


@pytest.mark.parametrize("language, project, rule", CUTS)
def test_the_answer_of_a_write_names_the_cut_the_check_before_it_read(tmp_path, budget, language, project, rule):
    """The line at the top of the answer, once and first, so that the bound of 20 never leaves it out, and its record; both
    as check_new_code gives them for the same code before the write"""
    root, rel, code = project(tmp_path / "before", True)
    before = _tool("check_new_code").execute_tool(Headrace(str(root), language=language), {"file_path": rel, "code": code})
    assert [record["rule"] for record in before["skips"]] == [rule]  # the check before a write names it
    line = before["skips"][0]["note"]
    root, rel, code = project(tmp_path / "written", True)
    answer = _tool("safe_write").execute_tool(Headrace(str(root), language=language), {"file_path": rel, "content": code})
    assert answer["action"] == "written", answer
    assert answer["skipped_checks"][0] == line and answer["skipped_checks"].count(line) == 1
    assert answer["skipped_checks_count"] == len(answer["skipped_checks"])
    assert answer["skips"] == before["skips"] and answer["skips_count"] == 1
    assert line not in answer["check"]["skipped_checks"]  # the check after the write says what it read, and no more
    assert (root / rel).read_text(encoding="utf-8") == code


@pytest.mark.parametrize("language, project, rule", CUTS)
def test_the_python_api_s_answer_names_it_too(tmp_path, budget, language, project, rule):
    root, rel, code = project(tmp_path / "p", True)
    answer = EnforcementLayer(str(root), guard=Headrace(str(root), language=language)).safe_write(rel, code)
    assert answer["action"] == "written", answer
    assert [record["rule"] for record in answer["skips"]] == [rule]
    assert answer["skipped_checks"] == [answer["skips"][0]["note"]] + answer["check"]["skipped_checks"]


@pytest.mark.parametrize("language, project", [("php", _php), ("cpp", _cpp), ("rust", _glob)])
def test_a_write_whose_check_named_no_cut_gains_nothing(tmp_path, language, project):
    """A pin: with nothing cut, the lists are those worked out for the content, as before, and hold no record. The writes
    here close a cycle, which the twin of each cut finds: code that closes none is written"""
    root, rel, _ = project(tmp_path / "p", False)
    harmless = {"php": "<?php\nnamespace App;\nclass B {}\n// changed\n", "cpp": "int changed();\n",
                "rust": "pub struct Other;\n// changed\n"}[language]
    guard = Headrace(str(root), language=language)
    answer = _tool("safe_write").execute_tool(guard, {"file_path": rel, "content": harmless})
    assert answer["action"] == "written", answer
    assert answer["skips"] == [] and answer["skips_count"] == 0
    assert answer["skipped_checks"] == guard.skipped_checks(rel, harmless)[:20]


def test_a_cut_the_new_content_no_longer_has_is_not_said_of_the_written_file(tmp_path):
    """The Rust record travels with the scan's map, so the check before the write names src/m0.rs's own long use, which the
    write takes out: the written file has none, and only the comparison with the state before says there was one"""
    files, mended = {"Cargo.toml": CARGO, "src/lib.rs": "pub mod m0;\npub mod other;\n", "src/m0.rs": LONG_USE,
                     "src/other.rs": "pub struct Thing;\n"}, "pub fn f() {}\n"
    root = _write(tmp_path / "p", files)
    guard = Headrace(str(root), language="rust")
    assert "rust statements" in [cut.rule for cut in guard.check_file("src/m0.rs").skips]
    answer = _tool("safe_write").execute_tool(guard, {"file_path": "src/m0.rs", "content": mended})
    assert answer["action"] == "written", answer
    assert [record for record in answer["skips"] if record["file"] == "src/m0.rs"] == []
    assert not [note for note in answer["skipped_checks"] if note.startswith("src/m0.rs: the statement at line")]
    [compared] = answer["skips"]  # the comparison's one record, which speaks of the state before
    assert "1 file (src/m0.rs) is cut" in compared["note"] and "only in the state before the change" in compared["note"]
    assert answer["skipped_checks"][0] == compared["note"] and compared["file"] == ""
    # The Python API's answer gives the same record with its files, which an MCP answer leaves out (skips_shown)
    root = _write(tmp_path / "api", files)
    answer = EnforcementLayer(str(root), guard=Headrace(str(root), language="rust")).safe_write("src/m0.rs", mended)
    assert answer["action"] == "written", answer
    assert answer["skips"] == [{**compared, "files": ["src/m0.rs"]}]


def _with_a_broken_manifest(root):
    """A PHP project whose composer.json is not JSON, in which the person lets safe_write write .json files"""
    return _write(root, {".headrace/enforcement.json": json.dumps({"safe_write": {"allow_extensions": [".json"]}}),
                         "composer.json": "[", "src/A.php": "<?php\nnamespace App;\nclass A {}\n"})


def test_a_write_that_mends_a_manifest_does_not_say_that_the_manifest_is_not_used(tmp_path):
    """The refusal of a manifest is handed with the scan's map, so the check before the write names composer.json; the write
    mends it, and the check after the write, whose map is built again, names nothing. Whose the record is decides, not its
    kind: it has no file, and the manifest is its source"""
    mended = '{"autoload": {"psr-4": {"App\\\\": "src/"}}}\n'
    root = _with_a_broken_manifest(tmp_path / "before")
    refused = [record for record in Headrace(str(root), language="php").check_new_code("composer.json", mended).skips]
    assert [(record.source, record.file) for record in refused] == [("composer.json", "")]
    api_root, tool_root = (_with_a_broken_manifest(tmp_path / name) for name in ("api", "tool"))
    answers = [EnforcementLayer(str(api_root), guard=Headrace(str(api_root), language="php")).safe_write("composer.json",
                                                                                                         mended),
               _tool("safe_write").execute_tool(Headrace(str(tool_root), language="php"),
                                                {"file_path": "composer.json", "content": mended})]
    for answer in answers:
        assert answer["action"] == "written", answer
        assert answer["check"]["skips"] == [] and answer["skips"] == [], answer
        assert refused[0].note() not in answer["skipped_checks"]


def test_a_cut_of_the_written_content_itself_stands_in_the_check_after_the_write(tmp_path):
    """A pin: src/B.php brings the only cut, its own long use. The cycle step read it before the write, and the check after
    the write names it too, so nothing is carried before that check's own lines. The MCP answer's lists are the same: they are
    the check's, no longer worked out after the write (ledger row N-292)"""
    root = _write(tmp_path / "p", {"src/A.php": "<?php\nnamespace App;\nclass A {}\n"})
    code = f"<?php\nnamespace App;\nuse App\\A {PADDING};\nclass B {{}}\n"
    answer = EnforcementLayer(str(root), guard=Headrace(str(root), language="php")).safe_write("src/B.php", code)
    assert answer["action"] == "written", answer
    assert [(record["rule"], record["file"]) for record in answer["check"]["skips"]] == [("php statements", "src/B.php")]
    assert answer["check"]["skips"][0]["note"] in answer["check"]["skipped_checks"]
    assert answer["skips"] == answer["check"]["skips"]
    assert answer["skipped_checks"] == answer["check"]["skipped_checks"]
    line, root = answer["check"]["skips"][0]["note"], _write(tmp_path / "tool", {"src/A.php": "<?php\nnamespace App;\n"
                                                                                              "class A {}\n"})
    answer = _tool("safe_write").execute_tool(Headrace(str(root), language="php"),
                                              {"file_path": "src/B.php", "content": code})
    assert answer["action"] == "written", answer
    assert [record["note"] for record in answer["check"]["skips"]] == [line]
    assert answer["check"]["skipped_checks"].count(line) == 1
    assert [record["note"] for record in answer["skips"]] == [line] and answer["skips_count"] == 1
    assert answer["skipped_checks"] == answer["check"]["skipped_checks"]


def test_two_cuts_of_the_written_file_itself_are_counted_in_a_line_that_is_carried(tmp_path):
    """The check after the write names each of the two, and the line that counts them is the cycle step's alone: it is about
    the written file, and carried"""
    root = _write(tmp_path / "p", {"src/A.php": "<?php\nnamespace App;\nclass A {}\n"})
    code = f"<?php\nnamespace App;\nuse App\\A {PADDING};\nuse App\\C {PADDING};\nclass B {{}}\n"
    answer = EnforcementLayer(str(root), guard=Headrace(str(root), language="php")).safe_write("src/B.php", code)
    assert answer["action"] == "written", answer
    assert [record["file"] for record in answer["check"]["skips"]] == ["src/B.php"] * 2
    assert answer["skips"][0]["files"] == ["src/B.php"] and answer["skips"][1:] == answer["check"]["skips"]
    assert "1 file (src/B.php) is cut" in answer["skipped_checks"][0]


BLOCKED = "forbidden_patterns:\n  custom:\n    - id: no-bad\n      regex: 'BlockMe'\n      severity: error\n"


def _several_php(more):
    return {"src/A.php": f"<?php\nnamespace App;\nuse App\\B {PADDING};\nclass A {{}}\n",
            "src/C.php": f"<?php\nnamespace App;\nuse App\\B {PADDING};\nclass C {{}}\n", **more}


@pytest.mark.parametrize("language, files, rel, code", [
    ("rust", many_files(2), "src/n.rs", "use crate::x::X;\npub struct BlockMe;\n"),
    ("php", _several_php({}), "src/B.php", "<?php\nnamespace App;\nuse App\\A;\nclass BlockMe {}\n"),
    (None, _several_php({"pyproject.toml": "", "composer.json": "{}", "src/app.py": "X = 1\n"}), "src/n.py",
     "REFUSED = 1\n\n\nclass BlockMe:\n    pass\n")], ids=["rust", "php", "content the scan cannot read"])
def test_the_lists_of_a_blocked_write_have_the_counted_line_and_its_record(tmp_path, monkeypatch, language, files, rel, code):
    """CONFIG.md, section 1: the lists at the top are those of the answer's check, in every project. Before, they were worked
    out without it: the line stood there without its record in a project with Rust files, and not at all in another"""
    from headrace.scanner import ProjectScanner
    original = ProjectScanner._extract_symbols

    def refusing(self, info, content):
        if "REFUSED" in content:
            raise ValueError("refused by the test")
        return original(self, info, content)
    monkeypatch.setattr(ProjectScanner, "_extract_symbols", refusing)
    root = _write(tmp_path / "p", {**files, ".headrace/rules.yaml": BLOCKED})
    answer = _tool("safe_write").execute_tool(Headrace(str(root), language=language), {"file_path": rel, "content": code})
    assert answer["action"] == "blocked", answer

    def counted(notes):
        return [note for note in notes if note.startswith("dependency edges and the dependency cycles found on them: 2 files")]
    [line] = counted(answer["check"]["skipped_checks"])
    assert [record["note"] for record in answer["check"]["skips"]].count(line) == 1
    assert counted(answer["skipped_checks"]) == [line]
    assert [record["note"] for record in answer["skips"]].count(line) == 1


def test_the_bound_leaves_out_no_carried_record_and_a_check_gives_every_one_it_leaves_out(tmp_path):
    """25 files cut: the carried record stands first among the 20 of 26, and the command the bound names gives the six left
    out (docs/API.md: not the carried one, the line that counts the 25, which the outputs that read the edges give, and
    check --base)"""
    root = _write(tmp_path / "p", many_files(25))
    guard = Headrace(str(root), language="rust")
    answer = _tool("safe_write").execute_tool(guard, {"file_path": "src/n.rs",
                                                      "content": "use crate::x::X;\npub struct N;\n"})
    assert answer["action"] == "written", answer
    assert answer["skips_count"] == 26 and len(answer["skips"]) == 20
    assert "leaves out the other 6; check --format json" in answer["skips_omitted"]
    given = [record.file for record in guard.check_file("src/n.rs").skips]
    assert given == names_of_the_cut(25) and answer["skips"][0]["file"] == ""
    assert [record["file"] for record in answer["skips"][1:]] == given[:19]


def test_the_one_line_that_counts_several_rust_cuts_stands_in_the_answer_of_a_write(tmp_path):
    """The check after the write names each cut (its record travels with the scan's map) and not the record that counts them,
    which the cycle step alone makes: it is carried, first, as check_new_code gives it. The Python API gives the record
    with files, every cut file; an MCP answer leaves that key out (skips_shown)"""
    rel, code, count = "src/n.rs", "use crate::x::X;\npub struct N;\n", 3
    root = _write(tmp_path / "before", many_files(count))
    before = Headrace(str(root), language="rust").check_new_code(rel, code)
    [counted] = [record.as_object() for record in before.skips if record.files]
    assert counted["files"] == names_of_the_cut(count) and before.skipped_checks.count(counted["note"]) == 1
    shown = {key: value for key, value in counted.items() if key != "files"}
    root = _write(tmp_path / "tool", many_files(count))
    by_tool = _tool("safe_write").execute_tool(Headrace(str(root), language="rust"), {"file_path": rel, "content": code})
    root = _write(tmp_path / "api", many_files(count))
    by_api = EnforcementLayer(str(root), guard=Headrace(str(root), language="rust")).safe_write(rel, code)
    for answer, record in ((by_tool, shown), (by_api, counted)):
        assert answer["action"] == "written", answer
        assert answer["skipped_checks"][0] == counted["note"] and answer["skipped_checks"].count(counted["note"]) == 1
        assert answer["skips"][0] == record and answer["skips"].count(record) == 1
        assert sorted(kept["file"] for kept in answer["check"]["skips"]) == names_of_the_cut(count)


def _linked(root, name, target):
    try:
        os.symlink(target, root / "src" / name)
    except OSError:
        pytest.skip("this system makes no symbolic link")


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symbolic links")
def test_a_write_judged_under_two_names_gives_a_cut_both_checks_read_once(tmp_path, monkeypatch):
    """src/c.h is a link to src/b.h: the content is checked under the name written and under the place it reaches, and both
    checks read the cut of src/a.h"""
    root, reached, code = _cpp(tmp_path / "p", True)
    _linked(root, "c.h", "b.h")
    judged, original = [], EnforcementLayer.check_before_write

    def watched(self, file_path, content):
        outcome = original(self, file_path, content)
        judged.append((file_path, [record["file"] for record in outcome.skips]))
        return outcome
    monkeypatch.setattr(EnforcementLayer, "check_before_write", watched)
    answer = _tool("safe_write").execute_tool(Headrace(str(root), language="cpp"),
                                              {"file_path": "src/c.h", "content": code})
    assert answer["action"] == "written", answer
    assert judged == [("src/c.h", ["src/a.h"]), (reached, ["src/a.h"])]
    assert [(record["rule"], record["file"]) for record in answer["skips"]] == [("#if depth", "src/a.h")]
    assert answer["skipped_checks"][0] == answer["skips"][0]["note"]
    assert answer["skipped_checks"].count(answer["skips"][0]["note"]) == 1


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symbolic links")
def test_a_cut_the_write_took_out_is_said_under_neither_name_of_a_link(tmp_path):
    """A pin: src/m1.rs is a link to src/m0.rs, whose long use the write takes out. The scan holds an entry for each name,
    and the check before the write names both; the written file is the place reached, under whichever name"""
    root = _write(tmp_path / "p", {"Cargo.toml": CARGO, "src/lib.rs": "pub mod m0;\npub mod m1;\npub mod other;\n",
                                   "src/m0.rs": LONG_USE, "src/other.rs": "pub struct Thing;\n"})
    _linked(root, "m1.rs", "m0.rs")
    guard, own = Headrace(str(root), language="rust"), {"src/m0.rs", "src/m1.rs"}
    assert {record.file for record in guard.check_new_code("src/m1.rs", "pub fn f() {}\n").skips} >= own
    answer = _tool("safe_write").execute_tool(guard, {"file_path": "src/m1.rs", "content": "pub fn f() {}\n"})
    assert answer["action"] == "written", answer
    assert [record for record in answer["skips"] if record["file"] in own] == []
    assert not [note for note in answer["skipped_checks"] if note.startswith(("src/m0.rs: the st", "src/m1.rs: the st"))]


def test_a_forced_write_makes_no_check_before_it_and_carries_nothing(tmp_path):
    root, rel, code = _php(tmp_path / "p", True)
    answer = EnforcementLayer(str(root), guard=Headrace(str(root), language="php")).safe_write(rel, code, force=True)
    assert answer["action"] == "written" and answer["skips"] == []
    assert answer["skipped_checks"] == answer["check"]["skipped_checks"]
