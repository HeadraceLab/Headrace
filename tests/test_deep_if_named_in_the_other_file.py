"""A declaration under an #if past the limit of #if nesting is named in the result of the OTHER file that declares the
same name, where that file's check omits the comparison (the designer's objection of 2026-12-24 to Told 11: such a file
"leaves a budget reached unnamed in the result that omits the comparison"; "Give that other file's result a note or a
stated limit rather than a silent row").

The other file's check reads the scan's results already: the #if stack of each declaration of the name, whose last frame
marks it as cut, and the record of the cut on the scan entry (FileInfo.cuts). It hands that one record, in its own words,
to the check in hand, and only where the limit alone parts the two declarations: not where a comparison would not be
made anyway (another name, another module, an exempt file), nor where the conditions still recorded exclude each other,
nor where the checked file's own record says it."""
import json

import pytest

from headrace.resolution import edge_cut_notes
from headrace.result_notes import Cut

from test_php_statement_and_if_depth_said import (CPP_CONSEQUENCE, CPP_INCLUDE_CONSEQUENCE, SWIFT_CONSEQUENCE,
                                                  _gate_cut, _guard, _nested, _write)

DEEP = 65  # one more than the limit: the 65th #if stands at line 66 of _nested(DEEP, ...)
# (the language, the file with the deep block, the other file, a declaration of a name both hold)
SHAPES = [pytest.param("cpp", "src/a.cpp", "src/b.cpp", "class Widget {};", id="cpp type"),
          pytest.param("cpp", "src/a.cpp", "src/b.cpp", "void draw(int a) { }", id="cpp function"),
          pytest.param("swift", "Sources/App/A.swift", "Sources/App/B.swift", "struct Widget {}", id="swift type")]


def _record(language: str, rel: str, at: int = 66) -> Cut:
    return _gate_cut(language, rel, at, CPP_CONSEQUENCE if language == "cpp" else SWIFT_CONSEQUENCE, ("duplication",))


def _duplicates(result) -> list:
    return [violation.message for violation in result.violations if violation.type == "duplication"]


# ---------- named where the comparison is omitted ----------

@pytest.mark.parametrize("language, deep, other, body", SHAPES)
def test_the_other_file_names_the_cut_that_omits_its_comparison(tmp_path, language, deep, other, body):
    guard = _guard(_write(tmp_path / "p", {deep: _nested(DEEP, body), other: body + "\n"}), language)
    result = guard.check_file(other)
    assert _duplicates(result) == []  # the comparison is omitted, as before: no verdict moves
    assert result.skips == [_record(language, deep)]
    assert len([note for note in result.skipped_checks if note.startswith(f"{deep}: the #if at line 66 ")]) == 1, (
        result.skipped_checks)
    assert guard.check_file(deep).skips == [_record(language, deep)]  # and its own file's result, once


@pytest.mark.parametrize("language, deep, other, body", SHAPES)
def test_within_the_limit_the_names_are_compared_and_nothing_is_said(tmp_path, language, deep, other, body):
    """The twin: 64 levels are followed whole, the pair is found, no comparison is omitted"""
    guard = _guard(_write(tmp_path / "p", {deep: _nested(64, body), other: body + "\n"}), language)
    result = guard.check_file(other)
    assert len(_duplicates(result)) == 1 and deep in _duplicates(result)[0]
    assert result.skips == []


@pytest.mark.parametrize("language, deep, other, body", SHAPES)
def test_new_code_for_the_other_file_names_the_cut_too(tmp_path, language, deep, other, body):
    guard = _guard(_write(tmp_path / "p", {deep: _nested(DEEP, body)}), language)
    assert guard.check_new_code(other, body + "\n").skips == [_record(language, deep)]


def test_the_cut_is_named_beside_a_pair_found_with_a_third_file(tmp_path):
    """The finding names the third file alone; that the deep one was not compared is said beside it"""
    guard = _guard(_write(tmp_path / "p", {"src/a.cpp": _nested(DEEP, "class Widget {};"),
                                           "src/b.cpp": "class Widget {};\n", "src/c.cpp": "class Widget {};\n"}), "cpp")
    result = guard.check_file("src/b.cpp")
    assert len(_duplicates(result)) == 1 and "src/c.cpp" in _duplicates(result)[0]
    assert "src/a.cpp" not in _duplicates(result)[0]
    assert result.skips == [_record("cpp", "src/a.cpp")]


def test_each_deep_file_is_named_once_however_many_names_it_shares(tmp_path):
    deep = _nested(DEEP, "class Widget {};\nclass Gadget {};")
    guard = _guard(_write(tmp_path / "p", {"src/a.cpp": deep, "src/c.cpp": deep,
                                           "src/b.cpp": "class Widget {};\nclass Gadget {};\n"}), "cpp")
    assert guard.check_file("src/b.cpp").skips == [_record("cpp", "src/a.cpp"), _record("cpp", "src/c.cpp")]


# ---------- not named where the limit omits nothing ----------

@pytest.mark.parametrize("language, deep, other, body, unlike", [
    ("cpp", "src/a.cpp", "src/b.cpp", "class Widget {};", "class Gadget {};"),
    ("swift", "Sources/App/A.swift", "Sources/App/B.swift", "struct Widget {}", "struct Gadget {}")])
def test_a_file_that_declares_no_such_name_does_not_name_the_cut(tmp_path, language, deep, other, body, unlike):
    guard = _guard(_write(tmp_path / "p", {deep: _nested(DEEP, body), other: unlike + "\n"}), language)
    assert guard.check_file(other).skips == []


@pytest.mark.parametrize("language, deep, other, body, mine, theirs", [
    ("cpp", "src/a.cpp", "src/b.cpp", "class Widget {};", "defined(ONE)", "!defined(ONE)"),
    ("swift", "Sources/App/A.swift", "Sources/App/B.swift", "struct Widget {}", "os(iOS)", "os(Linux)")])
@pytest.mark.parametrize("exclusive", [True, False])
def test_conditions_that_exclude_each_other_within_the_limit_need_no_note(tmp_path, language, deep, other, body, mine,
                                                                         theirs, exclusive):
    """The outermost conditions are recorded: where they exclude the other file's, the two are never compiled together
    whatever lies deeper, so the limit omits no comparison; its twin, under the same condition, is named"""
    text = f"#if {mine}\n" + _nested(64, body) + "#endif\n"
    around = f"#if {theirs if exclusive else mine}\n{body}\n#endif\n"
    guard = _guard(_write(tmp_path / "p", {deep: text, other: around}), language)
    result = guard.check_file(other)
    assert _duplicates(result) == []
    assert result.skips == ([] if exclusive else [_record(language, deep)])


@pytest.mark.parametrize("checks, named", [("[duplication]", False), ("[naming]", True)])
def test_a_deep_file_exempt_from_duplicates_is_no_partner_and_not_named(tmp_path, checks, named):
    rules = f"exemptions:\n  - pattern: 'src/a.cpp'\n    checks: {checks}\n    reason: a test of the gate\n"
    guard = _guard(_write(tmp_path / "p", {".headrace/rules.yaml": rules, "src/b.cpp": "class Widget {};\n",
                                           "src/a.cpp": _nested(DEEP, "class Widget {};")}), "cpp")
    assert guard.check_file("src/b.cpp").skips == ([_record("cpp", "src/a.cpp")] if named else [])


@pytest.mark.parametrize("checks, named", [("[duplication]", False), ("[naming]", True)])
def test_a_checked_file_exempt_from_duplicates_does_not_name_the_cut(tmp_path, checks, named):
    rules = f"exemptions:\n  - pattern: 'src/b.cpp'\n    checks: {checks}\n    reason: a test of the gate\n"
    guard = _guard(_write(tmp_path / "p", {".headrace/rules.yaml": rules, "src/b.cpp": "class Widget {};\n",
                                           "src/a.cpp": _nested(DEEP, "class Widget {};")}), "cpp")
    assert guard.check_file("src/b.cpp").skips == ([_record("cpp", "src/a.cpp")] if named else [])


@pytest.mark.parametrize("dependencies, named", [("", False), (', dependencies: ["Core"]', True)])
def test_a_swift_module_that_does_not_see_the_other_does_not_name_the_cut(tmp_path, dependencies, named):
    """Types of modules that do not see each other are never compared, limit or not"""
    manifest = ('// swift-tools-version:5.9\nimport PackageDescription\nlet package = Package(name: "P", targets: [\n'
                f'    .target(name: "Core"),\n    .target(name: "App"{dependencies}),\n])\n')
    guard = _guard(_write(tmp_path / "p", {"Package.swift": manifest, "Sources/App/B.swift": "public struct Widget {}\n",
                                           "Sources/Core/A.swift": _nested(DEEP, "public struct Widget {}")}), "swift")
    assert guard.check_file("Sources/App/B.swift").skips == (
        [_record("swift", "Sources/Core/A.swift")] if named else [])


def test_two_deep_files_name_their_own_cut_alone(tmp_path):
    """The checked file's own record says that its declaration is compared with none: a second copy says no more"""
    deep = _nested(DEEP, "class Widget {};")
    guard = _guard(_write(tmp_path / "p", {"src/a.cpp": deep, "src/b.cpp": deep}), "cpp")
    assert guard.check_file("src/a.cpp").skips == [_record("cpp", "src/a.cpp")]
    assert guard.check_file("src/b.cpp").skips == [_record("cpp", "src/b.cpp")]


# ---------- once, on every road ----------

def test_a_cut_that_leaves_the_edges_short_too_is_named_once_for_the_name_not_compared(tmp_path):
    """A cut with an #include past the limit does not travel with the scan's map; the result that left out a comparison for
    it names it all the same, in the words it has"""
    guard = _guard(_write(tmp_path / "p", {"src/a.cpp": _nested(DEEP, '#include "x.h"\nclass Widget {};'),
                                           "src/b.cpp": "class Widget {};\n"}), "cpp")
    record = _gate_cut("cpp", "src/a.cpp", 66, CPP_INCLUDE_CONSEQUENCE, ("duplication", "dependency_cycle"))
    result = guard.check_file("src/b.cpp")
    assert result.skips == [record]
    assert len([note for note in result.skipped_checks if "nested more than 64 deep" in note]) == 1


def test_the_outputs_that_read_the_edges_do_not_name_a_cut_of_the_names_alone(tmp_path):
    guard = _guard(_write(tmp_path / "p", {"src/a.cpp": _nested(DEEP, "class Widget {};"),
                                           "src/b.cpp": "class Widget {};\n"}), "cpp")
    assert guard.check_file("src/b.cpp").skips == [_record("cpp", "src/a.cpp")]
    assert not any("nested more than" in note for note in edge_cut_notes(guard.project_map, guard.project_path))


def _project(root):
    return _write(root, {"src/a.cpp": _nested(DEEP, "class Widget {};"), "src/b.cpp": "class Widget {};\n",
                         "src/c.cpp": "class Gadget {};\n", "CMakeLists.txt": "project(p CXX)\n"})


def test_the_directory_s_json_gives_the_record_once_and_in_the_entries_it_concerns(tmp_path, capsys, monkeypatch):
    from headrace.cli import main
    monkeypatch.chdir(_project(tmp_path / "p"))
    monkeypatch.setattr("sys.argv", ["headrace", "check", ".", "--format", "json"])
    assert main() == 0  # no verdict moves
    answer = json.loads(capsys.readouterr().out)
    assert [(record["rule"], record["file"]) for record in answer["skips"]] == [("#if depth", "src/a.cpp")]
    named = {entry["file"]: [record["file"] for record in entry["skips"]] for entry in answer["files"]}
    assert named == {"src/a.cpp": ["src/a.cpp"], "src/b.cpp": ["src/a.cpp"], "src/c.cpp": []}


def test_the_mcp_check_project_gives_the_record_once_at_the_top_and_counts_it_in_the_other_entry(tmp_path):
    from headrace.tools import get_all_tools
    tool = next(tool for tool in get_all_tools() if tool.get_name() == "check_project")
    answer = tool.execute_tool(_guard(_project(tmp_path / "p"), "cpp"), {"detail": "full"})
    assert [(record["rule"], record["file"]) for record in answer["skips"]] == [("#if depth", "src/a.cpp")]
    entries = {entry["file"]: entry for entry in answer["files"]}
    assert [record["file"] for record in entries["src/a.cpp"]["skips"]] == ["src/a.cpp"]
    assert entries["src/b.cpp"]["skips"] == [] and entries["src/b.cpp"]["skips_at_top_count"] == 1
    assert entries["src/c.cpp"]["skips"] == [] and entries["src/c.cpp"].get("skips_at_top_count", 0) == 0


# ---------- how far a record travels, written down as one rule (the designer's word on Told 11) ----------

@pytest.mark.parametrize("sentence", [
    "How far such a record travels is one rule, the same for Rust, PHP, C++ and Swift: an output that consumes the edges of "
    "the dependency graph (the cycles, the dependency report, the diagrams, graph.json, the trend) gives the note of a cut "
    "that leaves them short once, and the result of a single file names another file's cut only where a step of its check "
    "read what the cut left short.",
    "A plain check of a file compares no edges, so for their sake it names none of these but Rust's `use`: it hands the scan "
    "the file's own bytes, in whatever encoding the file is saved, and the scan holds them already.",
    "the result of the first file names the other file's record, for the comparison left out is its own.",
    "One state is transitional: a record of a Rust `use` statement or tree stands in the result of every file checked with "
    "the scan's map, because the layer check of another file can follow a name through the file that was cut and cannot say "
    "whether it did. It stays so until the layer check can say what it read.",
    "A manifest that was refused and a source link that was not read are files not used, not cuts of the edges: every such "
    "result names them.",
    "The check made after a `safe_write` wrote the file has, as a rule, no edges left to compare, so the answer names, "
    "first in its `skipped_checks` and `skips`, what the check made before the write read cut and the check after it cannot name.",
    "What is about the written file itself is left to the check made after the write, which speaks for that file (a cut its "
    "content still has stands in the answer's `check`), but for what the cycle step alone can say of it, which is carried "
    "too: that the scan could not read its content, the line that counts its cuts, and a search through Rust glob uses that "
    "its own `use` started.",
    "The answer of the MCP tool `safe_write` has the lines and the records of its `check` at its top too."])
def test_config_says_how_far_a_record_travels(sentence):
    """The behaviour is held by the tests above, by tests/test_long_rust_statement_said.py and
    tests/test_rust_glob_cut_named.py (Rust), and by tests/test_php_statement_and_if_depth_said.py (PHP, C++); the
    sentences on safe_write by tests/test_safe_write_names_the_cuts_read_before_the_write.py"""
    from pathlib import Path
    assert sentence in (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
