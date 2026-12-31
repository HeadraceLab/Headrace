"""The cuts of the PHP statement limit and of the #if depth of C++ and Swift are kept on the scan entry and said (design
K3, its later lines 2 and 3: "C10-1 (php_walk ...)", "14-7 (C++), C08-8 (Swift): GATES_TRUNCATED becomes a cut on the
entry; the 64 asked of the table"; the designer's "a silence never reads as a pass").

- C10-1: a PHP use statement padded past 20,000 characters before its ; recorded nothing and said nothing; its layer
  violation was gone with exit 0. It still records nothing (no finding moves), and the reader keeps the record of its
  cut on the scan entry, in the words of the row "php statements" (the form of the row "rust statements"), so the
  file's result names it, and, as it leaves the edges short, every output that reads them, and the result of another file
  whose check compared them for new cycles (the designer's letter (2) of 2026-12-24).
- 14-7, C08-8: a C++ declaration or include, or a Swift type, under more than 64 nested #if carries a stack that ends
  in GATES_TRUNCATED, "exclusive with every other": never compared by name for duplicates, and (C++) an include cycle
  through an include there may be dropped. That stays (README states it); what ends is the silence: the walk makes the
  record of the cut where it reaches the limit, at the line of the first #if past it, whatever lies there, in the words
  of the row "#if depth", and the scan entry keeps it. It names the include cycles only where an #include lies past the
  limit."""
import pytest

from headrace.budgets import over_budget_words
from headrace.result_notes import Cut
from headrace.visible import visible

PADDING = "/*" + "x" * 21000 + "*/"  # a comment inside the statement: masked, it still counts toward its length


def _write(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _guard(root, language):
    from headrace import Headrace
    return Headrace(str(root), language=language)


# ---------- PHP: a use statement longer than the limit of a statement (C10-1) ----------

PHP_NOTE = ("src/a.php: the statement at line 3 is longer than 20000 characters, the limit of a statement; it records "
            "no import")


def _php_cut() -> Cut:
    return Cut(cause="budget", rule="php statements", words=over_budget_words("php statements", at=3),
               consequence="it records no import", checks=("dependency", "dependency_cycle"), file="src/a.php", at=3,
               limit=20000)


def _php(root, statement):
    return _write(root, {"src/a.php": f"<?php\nnamespace App;\n{statement}\nfunction f() {{}}\n",
                         "src/Db.php": "<?php\nnamespace App\\Repositories;\nclass Db {}\n"})


def test_a_php_use_statement_longer_than_the_limit_is_recorded_and_said(tmp_path):
    statement = f"use App\\Repositories\\Db {PADDING};"
    guard = _guard(_php(tmp_path / "p", statement), "php")
    result = guard.check_file("src/a.php")
    assert result.skipped_checks.count(PHP_NOTE) == 1, result.skipped_checks  # the silence, said
    assert result.skips == [_php_cut()] and visible(_php_cut().note()) == PHP_NOTE
    assert not guard.project_map["imports"].get("src/a.php")  # it still records nothing, as before


def test_a_php_use_statement_within_the_limit_records_its_import_and_no_cut(tmp_path):
    """The twin: a statement of about 19,950 characters is read; no record, no line"""
    statement = "use" + " " * 19900 + "App\\Repositories\\Db;"
    guard = _guard(_php(tmp_path / "p", statement), "php")
    result = guard.check_file("src/a.php")
    assert result.skips == [] and not any("the limit of a statement" in note for note in result.skipped_checks)
    assert guard.project_map["imports"]["src/a.php"] == ["App\\Repositories\\Db"]


def test_the_php_cut_moves_no_verdict(tmp_path):
    """A pin (green on the base by intent): the file's verdict is what it was, a pass with only its test-file note"""
    result = _guard(_php(tmp_path / "p", f"use App\\Repositories\\Db {PADDING};"), "php").check_file("src/a.php")
    assert result.go_ahead and [violation.type for violation in result.violations] == ["test_presence"]


def test_the_php_cut_does_not_stand_in_the_result_of_a_file_whose_check_read_no_edge(tmp_path):
    """The designer's letter (2) of 2026-12-24: a plain check of another file compares no edges, and no other step of it
    reads what a PHP import lost (PHP has no re-exports), so its result gets no copy"""
    result = _guard(_php(tmp_path / "p", f"use App\\Repositories\\Db {PADDING};"), "php").check_file("src/Db.php")
    assert result.skips == [] and PHP_NOTE not in result.skipped_checks


def _php_pair(root, padding):
    """src/A.php uses App\\B in a statement of padding; src/B.php uses nothing yet"""
    return _write(root, {"composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}}',
                         "src/A.php": f"<?php\nnamespace App;\nuse App\\B {padding};\nclass A {{}}\n",
                         "src/B.php": "<?php\nnamespace App;\nclass B {}\n"})


@pytest.mark.parametrize("padding, cycles, named", [("", 1, []), (PADDING, 0, [("php statements", "src/A.php")])])
def test_new_code_whose_cycle_the_php_cut_hides_names_the_cut(tmp_path, padding, cycles, named):
    """A1 of the account's table: the cycle step reads every edge, so where it ran the result names the cut, once; the
    twin within the limit finds the cycle and names nothing"""
    guard = _guard(_php_pair(tmp_path / "p", padding), "php")
    result = guard.check_new_code("src/B.php", "<?php\nnamespace App;\nuse App\\A;\nclass B {}\n")
    assert len([violation for violation in result.violations if violation.type == "dependency_cycle"]) == cycles
    assert [(record.rule, record.file) for record in result.skips] == named
    assert len([note for note in result.skipped_checks if "the limit of a statement" in note]) == len(named)


def test_a_php_statement_that_never_ends_records_nothing_and_no_cut_as_before(tmp_path):
    """No ; ends it: the reader records nothing, as before (no limit was reached: the statement is not one)"""
    root = _write(tmp_path / "p", {"src/a.php": "<?php\nnamespace App;\nuse App\\Repositories\\Db " + "x" * 21000})
    assert not any(record.rule == "php statements" for record in _guard(root, "php").check_file("src/a.php").skips)


# ---------- C++ and Swift: a record under more than 64 nested #if (14-7, C08-8) ----------

def _nested(depth: int, body: str, directive_end: str = "#endif") -> str:
    """body under depth nested #if blocks, each its own line, after one line of its own"""
    opened = "".join(f"#if defined(LEVEL_{level})\n" for level in range(depth))
    return f"// nested\n{opened}{body}\n" + f"{directive_end}\n" * depth


# (the lead's ruling on k16qtb-2: the cut names the cycles only where an #include lies past the limit; k16qtb-5:
# duplicate bodies read no #if stack, so the words say names)
CPP_CONSEQUENCE = ("it and every other #if past the limit are not followed: a declaration under any of them is never "
                   "compared by name for duplicates")
CPP_INCLUDE_CONSEQUENCE = ("it and every other #if past the limit are not followed: a declaration under any of them is "
                           "never compared by name for duplicates, and an include cycle through an include under any of "
                           "them may not be found")
SWIFT_CONSEQUENCE = ("it and every other #if past the limit are not followed: a type declared under any of them is never "
                     "compared by name for duplicates")


def _gate_cut(kind: str, file: str, at: int, consequence: str, checks) -> Cut:
    return Cut(cause="budget", rule="#if depth", words=over_budget_words("#if depth", kind, at=at),
               consequence=consequence, checks=checks, file=file, at=at, limit=64)


def test_a_cpp_declaration_under_more_than_64_nested_if_is_said(tmp_path):
    root = _write(tmp_path / "p", {"src/widget.cpp": _nested(65, "class Widget {};")})
    result = _guard(root, "cpp").check_file("src/widget.cpp")
    assert [(record.rule, record.file, record.at) for record in result.skips] == [("#if depth", "src/widget.cpp", 66)]
    assert result.skips == [_gate_cut("cpp", "src/widget.cpp", 66, CPP_CONSEQUENCE, ("duplication",))]
    assert result.skipped_checks.count(
        "src/widget.cpp: the #if at line 66 is nested more than 64 deep, the limit of #if nesting; "
        f"{CPP_CONSEQUENCE}") == 1, result.skipped_checks


def test_a_cpp_declaration_under_64_nested_if_is_followed_and_no_cut(tmp_path):
    """The twin: 64 levels are followed whole; no record, no line"""
    root = _write(tmp_path / "p", {"src/widget.cpp": _nested(64, "class Widget {};")})
    result = _guard(root, "cpp").check_file("src/widget.cpp")
    assert result.skips == [] and not any("nested #if" in note for note in result.skipped_checks)


def test_a_cpp_include_under_more_than_64_nested_if_is_said_in_its_own_file_s_result(tmp_path):
    """An include whose stack is cut may close no cycle; a plain check of the other file compares no edges, so its result
    gets no copy (the designer's letter (2) of 2026-12-24)"""
    root = _write(tmp_path / "p", {"src/a.h": _nested(65, '#include "b.h"'), "src/b.h": '#include "a.h"\n'})
    guard = _guard(root, "cpp")
    record = _gate_cut("cpp", "src/a.h", 66, CPP_INCLUDE_CONSEQUENCE, ("duplication", "dependency_cycle"))
    assert guard.check_file("src/a.h").skips == [record]
    assert guard.check_file("src/b.h").skips == []


@pytest.mark.parametrize("depth, cycles", [(64, 1), (65, 0)])
def test_new_code_whose_cycle_the_cpp_cut_hides_names_the_cut(tmp_path, depth, cycles):
    """A3 of the account's table: where the cycle step ran, the result names the cut, once; within the limit the cycle is
    found and nothing is named"""
    guard = _guard(_write(tmp_path / "p", {"src/a.h": _nested(depth, '#include "b.h"'), "src/b.h": "\n"}), "cpp")
    result = guard.check_new_code("src/b.h", '#if defined(LEVEL_0)\n#include "a.h"\n#endif\n')
    assert len([violation for violation in result.violations if violation.type == "dependency_cycle"]) == cycles
    record = _gate_cut("cpp", "src/a.h", 66, CPP_INCLUDE_CONSEQUENCE, ("duplication", "dependency_cycle"))
    assert result.skips == ([] if cycles else [record])


def test_two_cpp_types_under_more_than_64_nested_if_are_still_never_paired(tmp_path):
    """A pin (green on the base by intent): no finding moves; the truncated stack stays exclusive with every other"""
    root = _write(tmp_path / "p", {"src/a.cpp": _nested(65, "class Widget {};"),
                                   "src/b.cpp": _nested(65, "class Widget {};")})
    result = _guard(root, "cpp").check_file("src/a.cpp")
    assert not [violation for violation in result.violations if violation.type == "duplication"], result.violations


def test_a_swift_type_under_more_than_64_nested_if_is_said(tmp_path):
    root = _write(tmp_path / "p", {"Sources/App/Widget.swift": _nested(65, "struct Widget {}")})
    result = _guard(root, "swift").check_file("Sources/App/Widget.swift")
    assert [(record.rule, record.file, record.at) for record in result.skips] == [
        ("#if depth", "Sources/App/Widget.swift", 66)]
    assert result.skips == [_gate_cut("swift", "Sources/App/Widget.swift", 66, SWIFT_CONSEQUENCE, ("duplication",))]
    assert result.skipped_checks.count(
        "Sources/App/Widget.swift: the #if at line 66 is nested more than 64 deep, the limit of #if nesting; "
        f"{SWIFT_CONSEQUENCE}") == 1, result.skipped_checks


def test_a_swift_type_under_64_nested_if_is_followed_and_no_cut(tmp_path):
    root = _write(tmp_path / "p", {"Sources/App/Widget.swift": _nested(64, "struct Widget {}")})
    assert _guard(root, "swift").check_file("Sources/App/Widget.swift").skips == []


def test_the_swift_cut_stays_in_its_own_file_s_result(tmp_path):
    """Its checks do not name the cycles: another file's result does not carry it"""
    root = _write(tmp_path / "p", {"Sources/App/Widget.swift": _nested(65, "struct Widget {}"),
                                   "Sources/App/Other.swift": "struct Other {}\n"})
    assert _guard(root, "swift").check_file("Sources/App/Other.swift").skips == []


@pytest.mark.parametrize("language, rel, body", [("cpp", "src/a.cpp", "class Widget {};"),
                                                 ("swift", "Sources/App/A.swift", "struct Widget {}"),
                                                 ("php", "src/a.php", None)])
def test_the_record_is_kept_on_the_scan_entry(tmp_path, language, rel, body):
    """The reader's cut travels as data on the entry (FileInfo.cuts), as Rust's does: the scan's map holds it"""
    text = _nested(65, body) if body else f"<?php\nnamespace App;\nuse App\\Db {PADDING};\n"
    guard = _guard(_write(tmp_path / "p", {rel: text}), language)
    entry = next(entry for entry in guard.scan_project()["files"] if entry["path"] == rel)
    assert [Cut.from_entry(values).rule for values in entry.get("cuts") or ()] == [
        "php statements" if language == "php" else "#if depth"]


# ---------- the checks of the row "#if depth": the answers the frame can change (the lead's ruling 9 of 2026-12-23) ----------
# Pins, green on the base by intent: they show which check's answer the cut changes, and so which checks the row
# names; no answer moves with this line.

@pytest.mark.parametrize("depth, paired", [(64, True), (65, False)])
def test_cpp_duplicate_names_are_an_answer_the_frame_changes(tmp_path, depth, paired):
    root = _write(tmp_path / "p", {"src/a.cpp": _nested(depth, "class Widget {};"),
                                   "src/b.cpp": _nested(depth, "class Widget {};")})
    result = _guard(root, "cpp").check_file("src/a.cpp")
    assert any(violation.type == "duplication" for violation in result.violations) is paired, result.violations


@pytest.mark.parametrize("depth, cycles", [(64, [["src/a.h", "src/b.h"]]), (65, [])])
def test_cpp_include_cycles_are_an_answer_the_frame_changes(tmp_path, depth, cycles):
    """b.h includes a.h back under one #if of the same condition: not exclusive with a.h's stack, unless that stack
    is cut (the frame is exclusive with every other stack)"""
    root = _write(tmp_path / "p", {"src/a.h": _nested(depth, '#include "b.h"'),
                                   "src/b.h": '#if defined(LEVEL_0)\n#include "a.h"\n#endif\n'})
    found = _guard(root, "cpp").get_dependency_report()["file_cycles"]
    assert [sorted(cycle) for cycle in found] == cycles


@pytest.mark.parametrize("depth, paired", [(64, True), (65, False)])
def test_swift_duplicate_names_are_an_answer_the_frame_changes(tmp_path, depth, paired):
    root = _write(tmp_path / "p", {"Sources/App/A.swift": _nested(depth, "struct Widget {}"),
                                   "Sources/App/B.swift": _nested(depth, "struct Widget {}")})
    result = _guard(root, "swift").check_file("Sources/App/A.swift")
    assert any(violation.type == "duplication" for violation in result.violations) is paired, result.violations


# ---------- the cut is made where the walk reaches the limit (the lead's ruling 1 on the check k16qt-2) ----------

@pytest.mark.parametrize("body", ["void f();", "static int g() { return 0; }", "inline int h() { return 0; }",
                                  "int x = 1;", ""])
def test_a_cpp_file_whose_walk_reaches_the_limit_is_said_whatever_lies_there(tmp_path, body):
    """A declaration that takes no part in duplicates, a variable, or nothing at all under the 65th #if: the walk
    still stopped following, and the file says so, at the line of that #if. The cut names the row's check, duplicate
    names, even where nothing lies there (the lead's ruling on k16qtc-8: a budget reached is named in the result), and
    no include lies there, so it stays on its own file's result"""
    guard = _guard(_write(tmp_path / "p", {"src/a.cpp": _nested(65, body), "src/b.cpp": "int y = 1;\n"}), "cpp")
    assert [(record.rule, record.file, record.at, record.checks) for record in guard.check_file("src/a.cpp").skips] == [
        ("#if depth", "src/a.cpp", 66, ("duplication",))]
    assert guard.check_file("src/b.cpp").skips == []


def test_a_standard_header_alone_past_the_limit_makes_the_cut_name_the_cycles(tmp_path):
    """A pin of the lead's ruling on k16qtc-8: a cut names a further check only where what it passed over CAN leave that
    check short, as far as the walk of the file can tell. The walk does not know which file an include names, so a
    deep block that holds only #include <vector> names the cycles, and every output that reads the edges gives its note.
    The plain check of another file read none of them, and names nothing"""
    from headrace.resolution import edge_cut_notes
    guard = _guard(_write(tmp_path / "p", {"src/a.cpp": _nested(65, "#include <vector>"), "src/b.cpp": "int y = 1;\n"}),
                   "cpp")
    record = _gate_cut("cpp", "src/a.cpp", 66, CPP_INCLUDE_CONSEQUENCE, ("duplication", "dependency_cycle"))
    assert guard.check_file("src/a.cpp").skips == [record]
    assert guard.check_file("src/b.cpp").skips == []
    assert edge_cut_notes(guard.project_map, guard.project_path) == [visible(record.note())]


@pytest.mark.parametrize("rel, body", [("Sources/App/A.swift", "extension Widget {}"),
                                       ("Sources/App/A.swift", "func f() {}"),
                                       ("Tests/AppTests/ATests.swift", "struct Widget {}")])
def test_a_swift_file_whose_walk_reaches_the_limit_is_said_whatever_lies_there(tmp_path, rel, body):
    root = _write(tmp_path / "p", {rel: _nested(65, body)})
    assert [(record.rule, record.file, record.at) for record in _guard(root, "swift").check_file(rel).skips] == [
        ("#if depth", rel, 66)]


@pytest.mark.parametrize("language, rel, body", [("cpp", "src/a.cpp", "class A {};"),
                                                 ("swift", "Sources/App/A.swift", "struct A {}")])
def test_the_limit_is_said_once_a_file_at_the_first_if_that_passes_it(tmp_path, language, rel, body):
    text = _nested(65, body) + _nested(66, body)
    second = text.count("\n", 0, text.index("#if defined(LEVEL_64)", text.index("#if defined(LEVEL_64)") + 1)) + 1
    assert second > 66
    skips = _guard(_write(tmp_path / "p", {rel: text}), language).check_file(rel).skips
    assert [(record.rule, record.at) for record in skips] == [("#if depth", 66)]


@pytest.mark.parametrize("language, rel, body, consequence", [
    ("cpp", "src/a.cpp", "class A {};", CPP_CONSEQUENCE),
    ("swift", "Sources/App/A.swift", "struct A {}", SWIFT_CONSEQUENCE)])
def test_the_one_cut_speaks_of_a_type_under_a_later_if_past_the_limit(tmp_path, language, rel, body, consequence):
    """The first #if past the limit holds nothing, a later one holds a type that is not compared by name either: one
    record, at the first, whose words are true of the later one too (the lead's ruling on the later deep blocks,
    k16qtd-1)"""
    text = _nested(65, "") + _nested(65, body)
    result = _guard(_write(tmp_path / "p", {rel: text}), language).check_file(rel)
    assert result.skips == [_gate_cut(language, rel, 66, consequence, ("duplication",))]
    assert len([note for note in result.skipped_checks if "every other #if past the limit" in note]) == 1, (
        result.skipped_checks)


# ---------- a C++ qualified path past its segments (N-89; the lead's ruling 2: the row "qualified segments") ----------

# (k16qtb-4: a class head whose qualifiers cross the limit keeps fewer, so the words say at most)
QUALIFIED_CONSEQUENCE = ("a declaration there is recorded with at most the outermost 64 namespace and class segments and "
                         "its own name")


def _namespaces(depth: int) -> str:
    return "".join(f"namespace n{level} {{\n" for level in range(depth)) + "class Deep {};\n" + "}\n" * depth


def test_a_cpp_namespace_past_the_segments_of_a_qualified_name_is_said(tmp_path):
    root = _write(tmp_path / "p", {"src/a.cpp": _namespaces(65)})
    result = _guard(root, "cpp").check_file("src/a.cpp")
    assert [(record.rule, record.file, record.at) for record in result.skips] == [("qualified segments", "src/a.cpp", 65)]
    assert result.skipped_checks.count(
        "src/a.cpp: the namespace or class at line 65 is nested more than 64 segments deep, the limit of a qualified "
        f"name; {QUALIFIED_CONSEQUENCE}") == 1, result.skipped_checks
    assert [record.checks for record in result.skips] == [("duplication",)]


def test_a_cpp_namespace_within_the_segments_of_a_qualified_name_is_no_cut(tmp_path):
    """The twin: 63 namespaces and the class in them make 64 segments, all kept"""
    root = _write(tmp_path / "p", {"src/a.cpp": _namespaces(63)})
    assert _guard(root, "cpp").check_file("src/a.cpp").skips == []


def test_64_cpp_namespaces_with_nothing_past_them_are_no_cut(tmp_path):
    """The twin of the namespace site alone (the check's k16qtb-3): 64 namespaces are kept whole, the 65th is not"""
    text = "".join(f"namespace n{level} {{\n" for level in range(64)) + "int v;\n" + "}\n" * 64
    assert _guard(_write(tmp_path / "p", {"src/a.cpp": text}), "cpp").check_file("src/a.cpp").skips == []


def test_a_cpp_class_past_the_segments_of_a_qualified_name_is_said(tmp_path):
    text = "".join(f"namespace n{level} {{\n" for level in range(64)) + "class Deep {};\n" + "}\n" * 64
    root = _write(tmp_path / "p", {"src/a.cpp": text})
    assert [(record.rule, record.at) for record in _guard(root, "cpp").check_file("src/a.cpp").skips] == [
        ("qualified segments", 65)]


# ---------- the PHP limit at its edge (the check's k16qt-7) ----------

@pytest.mark.parametrize("length, cut", [(20000, False), (20001, True)])
def test_a_php_statement_of_the_limit_is_read_and_one_more_character_is_cut(tmp_path, length, cut):
    path = "App\\Repositories\\Db"
    statement = "use" + " " * (length - len(path)) + path + ";"  # from after the keyword to the ;
    guard = _guard(_php(tmp_path / "p", statement), "php")
    assert [record.rule for record in guard.check_file("src/a.php").skips] == (["php statements"] if cut else [])
    assert bool(guard.project_map["imports"].get("src/a.php")) is not cut


# ---------- the PHP cut changes the dependency answer (the lead's ruling 9; the check's k16qt-3) ----------

PHP_LAYERS = ('layers:\n  - name: views\n    pattern: "src/Views/**"\n    forbidden_dependencies: [repositories]\n'
              '  - name: repositories\n    pattern: "src/Repositories/**"\n')


@pytest.mark.parametrize("padding, violations", [("", 1), (PADDING, 0)])
def test_the_php_cut_leaves_the_dependency_answer_short(tmp_path, padding, violations):
    """The layer violation of C10-1 is found within the limit and not past it (the import is not recorded: the answer
    of the dependency check differs, which is why the row names it; the violations are a pin, as on the base); past it
    the cut is named (red on the base). The exit status of such a project is asserted by the directory's JSON test"""
    composer = '{"autoload": {"psr-4": {"App\\\\": "src/"}}}'
    root = _write(tmp_path / "p", {
        "composer.json": composer, ".headrace/rules.yaml": PHP_LAYERS,
        "src/Views/Page.php": f"<?php\nnamespace App\\Views;\nuse App\\Repositories\\Db {padding};\nclass Page {{}}\n",
        "src/Repositories/Db.php": "<?php\nnamespace App\\Repositories;\nclass Db {}\n"})
    result = _guard(root, "php").check_file("src/Views/Page.php")
    assert len([violation for violation in result.violations if violation.type == "dependency"]) == violations
    assert [record.rule for record in result.skips] == ([] if violations else ["php statements"])


# ---------- the roads (the check's k16qt-8): the exemption gate, the directory's JSON, an MCP answer ----------

def _padded(root, rules=""):
    files = {"src/a.php": f"<?php\nnamespace App;\nuse App\\Repositories\\Db {PADDING};\nfunction f() {{}}\n",
             "src/Db.php": "<?php\nnamespace App\\Repositories;\nclass Db {}\n",
             "composer.json": '{"name": "acme/app"}\n'}  # a PHP project for the command line's detection
    if rules:
        files[".headrace/rules.yaml"] = rules
    return _write(root, files)


@pytest.mark.parametrize("checks, named", [("[dependency, dependency_cycle]", False), ("[naming]", True)])
def test_a_file_exempt_from_every_check_the_cut_leaves_short_does_not_name_it(tmp_path, checks, named):
    """K3:133-134, the built gate of cuts, held for the new row: exempt from both checks it leaves short, the file
    names no cut; exempt from another check only (the twin), it names it"""
    rules = f"exemptions:\n  - pattern: 'src/a.php'\n    checks: {checks}\n    reason: a test of the gate\n"
    skips = _guard(_padded(tmp_path / "p", rules), "php").check_file("src/a.php").skips
    assert [record.rule for record in skips] == (["php statements"] if named else [])


def test_the_directory_s_json_names_the_php_cut_once_and_in_its_file_s_entry(tmp_path, capsys, monkeypatch):
    import json
    import sys
    from headrace.cli import main
    root = _padded(tmp_path / "p")
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--format", "json"])
    assert main() == 0  # the verdict is what it was: a pass
    answer = json.loads(capsys.readouterr().out)
    assert [(record["rule"], record["file"]) for record in answer["skips"]] == [("php statements", "src/a.php")]
    assert answer["skipped_checks"].count(PHP_NOTE) == 1
    entries = {entry["file"]: entry for entry in answer["files"]}
    assert [record["rule"] for record in entries["src/a.php"]["skips"]] == ["php statements"]


def test_the_mcp_check_project_gives_the_php_cut_once_at_the_top(tmp_path):
    from headrace.tools import get_all_tools
    root = _padded(tmp_path / "p")
    tool = next(tool for tool in get_all_tools() if tool.get_name() == "check_project")
    answer = tool.execute_tool(_guard(root, "php"), {"detail": "full"})
    assert [(record["rule"], record["file"]) for record in answer["skips"]] == [("php statements", "src/a.php")]
    entries = {entry["file"]: entry for entry in answer["files"]}
    assert [record["rule"] for record in entries["src/a.php"]["skips"]] == ["php statements"]
    assert entries["src/Db.php"]["skips"] == [] and entries["src/Db.php"].get("skips_at_top_count", 0) == 0


def test_the_cycles_output_names_the_php_cut_once(tmp_path):
    """Every output that reads the edges gives the note of a cut that leaves them short (resolution.edge_cut_notes)"""
    from headrace.resolution import edge_cut_notes
    guard = _guard(_padded(tmp_path / "p"), "php")
    assert edge_cut_notes(guard.project_map, guard.project_path).count(PHP_NOTE) == 1


# ---------- the answers of the later rulings (k16qtb-1, k16qtb-2, k16qtb-7) ----------

@pytest.mark.parametrize("depth, paired, cut", [(64, True, True), (62, False, False)])
def test_cpp_duplicate_names_are_the_answer_the_segments_cut_changes(tmp_path, depth, paired, cut):
    """k16qtb-1 (ruling 9 for the row "qualified segments"): past the limit, Deep in namespace x and Deep in namespace
    y are both recorded under the outermost 64 segments and pair; with 62 namespaces each keeps x or y and they do not
    (and no cut is said)"""
    def text(inner):
        return ("".join(f"namespace n{level} {{\n" for level in range(depth)) + f"namespace {inner} {{\nclass Deep {{}};\n}}\n"
                + "}\n" * depth)
    result = _guard(_write(tmp_path / "p", {"src/a.cpp": text("x"), "src/b.cpp": text("y")}), "cpp").check_file("src/a.cpp")
    assert any(violation.type == "duplication" for violation in result.violations) is paired, result.violations
    assert bool([record for record in result.skips if record.rule == "qualified segments"]) is cut


@pytest.mark.parametrize("body, checks", [('#include "b.h"', ("duplication", "dependency_cycle")),
                                          ("class W {};", ("duplication",))])
def test_a_cpp_if_cut_names_the_cycles_only_where_an_include_lies_past_the_limit(tmp_path, body, checks):
    """The lead's ruling on k16qtb-2: a cut names a further check only where it can leave it short. With an #include past the
    limit the cut names the cycles and so stands on the edge outputs; with none it stays on its own file's result. The
    plain check of the other file reads no edges and names neither"""
    from headrace.resolution import edge_cut_notes
    guard = _guard(_write(tmp_path / "p", {"src/a.h": _nested(65, body), "src/b.h": '#include "a.h"\n'}), "cpp")
    own = guard.check_file("src/a.h").skips
    assert [(record.rule, record.at, record.checks) for record in own] == [("#if depth", 66, checks)]
    assert guard.check_file("src/b.h").skips == []
    assert any("nested more than 64 deep" in note for note in edge_cut_notes(guard.project_map, guard.project_path)) \
        is ("dependency_cycle" in checks)


def test_an_include_past_a_later_if_of_the_limit_makes_the_one_cut_name_the_cycles(tmp_path):
    """Once a file: the cut stands at the first #if past the limit; an include past a later one widens its checks, and
    the words are true of it: the #if they name holds no include, so they speak of every other #if past the limit too
    (k16qtc-4)"""
    text = _nested(65, "class W {};") + _nested(65, '#include "b.h"')
    own = _guard(_write(tmp_path / "p", {"src/a.h": text, "src/b.h": "\n"}), "cpp").check_file("src/a.h").skips
    assert own == [_gate_cut("cpp", "src/a.h", 66, CPP_INCLUDE_CONSEQUENCE, ("duplication", "dependency_cycle"))]


@pytest.mark.parametrize("before, after", [("", '#include "b.h"\n'), ('#include "b.h"\n', ""),
                                           ("", _nested(64, '#include "b.h"'))],
                         ids=["after the block", "before the block", "under 64 #if after the block"])
def test_an_include_within_the_limit_does_not_make_the_cut_name_the_cycles(tmp_path, before, after):
    """The ONLY of the lead's ruling on k16qtb-2 (k16qtc-3): the file holds an #if past the limit and an #include, but the
    include is followed whole, so the cut names duplicate names alone, in the words without the cycles, and stays on
    its own file's result; the cycle through that include is found"""
    text = before + _nested(65, "class W {};") + after
    guard = _guard(_write(tmp_path / "p", {"src/a.h": text, "src/b.h": '#include "a.h"\n'}), "cpp")
    at = 66 + before.count("\n")
    assert guard.check_file("src/a.h").skips == [_gate_cut("cpp", "src/a.h", at, CPP_CONSEQUENCE, ("duplication",))]
    assert guard.check_file("src/b.h").skips == []
    assert [sorted(cycle) for cycle in guard.get_dependency_report()["file_cycles"]] == [["src/a.h", "src/b.h"]]
