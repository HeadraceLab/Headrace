"""The test-code decision of the duplicate body check comes from one rule for the checked file and for its partners
(decisions, Addendum 5: the partner test-code defect)

The scan records the rule's answer in the entry as test_code (content_hash.is_test_code: the path rule, and for C++
a test head or an include of a test framework), next to content_hashes; the checker reads it for every partner and
works out the same rule from the code of the checked file, so a header that includes gmock or Catch2 without a test
head is test code on both sides. The project-level predicates (Composer autoload-dev, C# test projects, Swift test
modules) still come from the scan results.
"""
import pytest

from headrace import tree_sitter_parser
from headrace.checkers.duplication import DuplicationChecker
from headrace.content_hash import function_hashes, is_test_code
from headrace.scanner import FileInfo, ProjectScanner
from headrace import scanning

CPP = '''void {name}() {{
    int total = 0;
    for (auto& item : items_) {{
        if (item.hidden()) {{
            continue;
        }}
        total += item.size() * 2;
        canvas_.paint(item, total);
    }}
    canvas_.flush(total);
}}
'''
PY = '''def {name}(items, limit):
    total = 0
    seen = set()
    for item in items:
        if item.key in seen:
            continue
        seen.add(item.key)
        total += item.size * 2
        if total > limit:
            return total
    return total
'''


def _grammar(language):
    pytest.importorskip("tree_sitter")
    grammar = {"cpp": "cpp"}[language]
    if grammar not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip(f"the tree-sitter grammar for {language} is not installed")


def _scan(root, files, language):
    for rel, code in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(code, encoding="utf-8")
    return ProjectScanner(root, language, gitignore=None).scan()


# ---------- the rule ----------

@pytest.mark.parametrize("path, language, imports, heads, expected", [
    ("tests/test_a.py", "python", (), 0, True),
    ("src/a.py", "python", (), 0, False),
    ("src/a_test.go", "go", (), 0, True),
    ("src/a.go", "go", (), 0, False),
    ("src/matchers.h", "cpp", ["system:gmock/gmock.h"], 0, True),
    ("src/catch_runner.cpp", "cpp", ["system:catch2/catch_test_macros.hpp"], 0, True),
    ("src/hash_testing.h", "cpp", ["local:gtest/gtest.h"], 0, True),
    ("src/widget.cc", "cpp", ["system:vector"], 1, True),
    ("src/widget.cc", "cpp", ["system:vector"], 0, False),
    ("src/widget_test.cc", "cpp", (), 0, True),
    ("src/a.py", "python", ["system:gmock/gmock.h"], 3, False),
])
def test_the_rule(path, language, imports, heads, expected):
    assert is_test_code(path, language, imports, heads) is expected


# ---------- the scan entry ----------

def test_the_scan_records_test_code_next_to_the_hashes(tmp_path):
    project = _scan(tmp_path, {"src/a.py": PY.format(name="load"), "tests/test_a.py": PY.format(name="check"),
                               "src/empty.py": "x = 1\n"}, "python")
    entries = {entry["path"]: entry for entry in project["files"]}
    assert entries["src/a.py"]["test_code"] is False
    assert entries["tests/test_a.py"]["test_code"] is True
    assert "test_code" not in entries["src/empty.py"] and "content_hashes" not in entries["src/empty.py"]


def test_a_cpp_header_that_includes_a_test_framework_is_test_code_in_the_scan(tmp_path):
    _grammar("cpp")
    project = _scan(tmp_path, {"src/matchers.h": '#include "gmock/gmock.h"\n' + CPP.format(name="draw"),
                               "src/catch_main.cpp": "#include <catch2/catch_test_macros.hpp>\n"
                                                     + CPP.format(name="paint"),
                               "src/widget.cc": "#include <vector>\n" + CPP.format(name="render")}, "cpp")
    entries = {entry["path"]: entry for entry in project["files"]}
    assert entries["src/matchers.h"]["test_code"] is True
    assert entries["src/catch_main.cpp"]["test_code"] is True
    assert entries["src/widget.cc"]["test_code"] is False


def test_test_code_round_trips_through_the_caches_and_clears_on_a_parse_error(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text(PY.format(name="check"), encoding="utf-8")
    first = scanning.ProjectScanning(tmp_path, "python", gitignore=None).project_map["files"][0]
    assert first["test_code"] is True
    second = scanning.ProjectScanning(tmp_path, "python", gitignore=None).project_map["files"][0]
    assert second == first
    parallel = scanning.ProjectScanning(tmp_path, "python", gitignore=None).scan_parallel()["files"][0]
    assert parallel["test_code"] is True
    assert scanning.ProjectScanning._info_from_cache("a.py", {"path": "a.py", "test_code": False}).test_code is False
    (tmp_path / "tests" / "test_a.py").write_text(PY.format(name="check") + "def broken(:\n", encoding="utf-8")
    broken = ProjectScanner(tmp_path, "python", gitignore=None).scan()["files"][0]
    assert broken.get("parse_error") and "test_code" not in broken
    assert FileInfo(path="a.py").to_entry().get("test_code") is None


# ---------- the checker ----------

def _entry(path, code, language, ranges, **extra):
    return {"path": path, "language": language,
            "content_hashes": function_hashes(code, language, ranges).records, **extra}


def test_the_partner_decision_reads_test_code_from_the_entry():
    """A partner whose entry says test_code is left out, whatever its path says; one that says False takes part"""
    checker = DuplicationChecker("python", {"content": {}})
    partner = _entry("src/b.py", PY.format(name="other"), "python", [("other", 1, 11)], test_code=True)
    assert checker.check_content(PY.format(name="load"), {"files": [partner]}, "src/a.py") == []
    partner["test_code"] = False
    checker = DuplicationChecker("python", {"content": {}})
    assert len(checker.check_content(PY.format(name="load"), {"files": [partner]}, "src/a.py")) == 1


def test_a_cpp_partner_without_imports_in_its_entry_reads_them_from_the_scan_results():
    """An entry without test_code (a hand-built map) falls back to the rule over the entry, its imports read from the
    scan results' imports table as the scan's own test-export pass reads them"""
    partner = _entry("src/matchers.h", '#include "gmock/gmock.h"\n' + CPP.format(name="draw"), "cpp",
                     [("draw", 2, 11)], test_macros=0)
    project = {"files": [partner], "imports": {"src/matchers.h": ["local:gmock/gmock.h"]}}
    checker = DuplicationChecker("cpp", {"content": {}})
    assert checker.check_content(CPP.format(name="render"), project, "src/widget.cc",
                                 ranges=[("render", 1, 11)]) == []


@pytest.mark.parametrize("include", ['#include "gmock/gmock.h"\n', "#include <catch2/catch_test_macros.hpp>\n",
                                     "#include <gtest/gtest.h>\n"])
def test_a_checked_cpp_file_that_includes_a_test_framework_is_test_code(include):
    partner = _entry("src/widget.cc", CPP.format(name="render"), "cpp", [("render", 1, 11)], test_code=False)
    checker = DuplicationChecker("cpp", {"content": {}})
    assert checker.check_content(include + CPP.format(name="draw"), {"files": [partner]}, "src/matchers.h",
                                 ranges=[("draw", 2, 11)]) == []


def test_the_same_files_behave_the_same_as_partners_and_as_checked_files(tmp_path):
    """Two gmock headers with one body and an ordinary file with it too: by default no file reports a test header,
    and with include_tests the two headers pair with each other (test with test) and never with the ordinary file"""
    _grammar("cpp")
    files = {"src/a_matchers.h": '#include "gmock/gmock.h"\n' + CPP.format(name="draw"),
             "src/b_matchers.h": '#include "gmock/gmock.h"\n' + CPP.format(name="paint"),
             "src/widget.cc": "#include <vector>\n" + CPP.format(name="render")}
    project = _scan(tmp_path, files, "cpp")
    for include_tests, expected in ((False, {"src/a_matchers.h": [], "src/b_matchers.h": [], "src/widget.cc": []}),
                                    (True, {"src/a_matchers.h": ["src/b_matchers.h"],
                                            "src/b_matchers.h": ["src/a_matchers.h"], "src/widget.cc": []})):
        for path, code in files.items():
            checker = DuplicationChecker("cpp", {"content": {"include_tests": include_tests}})
            found = checker.check_content(code, project, path)
            assert [other for violation in found for other in expected_paths(violation.message)] == expected[path], (
                include_tests, path, [violation.message for violation in found])


def expected_paths(message):
    return [path for path in ("src/a_matchers.h", "src/b_matchers.h", "src/widget.cc") if f" in {path}:" in message]


def test_without_scan_results_composers_test_paths_are_not_read_for_the_body_check(tmp_path):
    """CONFIG.md section 6: the autoload-dev paths of composer.json make a PHP file test code for the body check as
    the scan results give them; where no scan results are given (CoreChecker.skipped_checks with no project map) only
    the path rule decides. The three roads: the check and Headrace.skipped_checks read the scan results, so neither
    lists the body note of a file below spec2/; the core road without scan results lists it (DUP-COMPOSER: the
    sentence said Composer's file on disk decides there, and Headrace.skipped_checks did not read the scan results)"""
    import re
    from pathlib import Path
    from headrace import Headrace
    code = ("<?php\nfunction total($a) {\n  $t = 0;\n  foreach ($a as $x) { $t += $x; }\n  return $t;\n}\n"
            "function broken( {\n")  # an unread function: the body check lists its note where it runs
    files = {"composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}, '
                              '"autoload-dev": {"psr-4": {"Spec\\\\": "spec2/"}}}\n',
             ".headrace/rules.yaml": "duplication:\n  content:\n    enabled: true\n",
             "spec2/Foo.php": code, "src/Foo.php": code}
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    guard = Headrace(str(tmp_path), language="php")

    def bodies(notes):
        return [note for note in notes if note.startswith("duplicate bodies for PHP (")]

    assert len(bodies(guard.check_file("src/Foo.php").skipped_checks)) == 1  # the note the roads would list
    assert bodies(guard.check_file("spec2/Foo.php").skipped_checks) == []
    assert bodies(guard.skipped_checks("spec2/Foo.php", code)) == []
    assert len(bodies(guard._checker.skipped_checks("spec2/Foo.php", code))) == 1
    config = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    section = config[config.index("## 6. Test-file check"):config.index("## 7. ")]
    said = re.sub(r"\s+", " ", section)
    assert ("Duplicate detection reads these paths from the scan results only: where no scan results are given "
            "(`CoreChecker.skipped_checks` called without them) the path rule alone decides there; "
            "`Headrace.skipped_checks` and every check read the scan results.") in said


# The look at small-5 (H1, L2): a file of a project's own test location (a PHP autoload-dev path, a C# test project, a
# Swift test module) whose brackets do not close and that goes on after them. The brackets road of the notes
# (core_unclosed) asks the body check's test predicate as the length road does: with the scan results on the check's
# roads and on Headrace.skipped_checks, without them on the core road (the path rule alone, CONFIG.md section 6)
_UNCLOSED = {
    "php": ("<?php\nclass Foo {\n  function total($a) {\n    $t = 0;\n    foreach ($a as $x) { $t += $x; }\n"
            "    return $t;\n  }\n  function broken() {\n    if ($x) {\n  }\n  function more() { return 1; }\n"),
    "csharp": ("namespace N;\npublic class Foo {\n  public int Total(int[] a) {\n    var t = 0;\n"
               "    foreach (var x in a) { t += x; }\n    return t;\n  }\n  public int Broken( {\n}\n"),
    "swift": ("func total(_ a: [Int]) -> Int {\n  var t = 0\n  for x in a { t += x }\n  return t\n}\nfunc broken() {\n"
              "  if x {\n}\nfunc more() -> Int { return 1 }\n"),
}
_LOCATIONS = {
    "php": ("spec2/Foo.php", {"composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}, '
                                               '"autoload-dev": {"psr-4": {"Spec\\\\": "spec2/"}}}\n',
                              "src/Foo.php": _UNCLOSED["php"]}),
    "csharp": ("Verify/Foo.cs", {"Verify/Verify.csproj": '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>'
                                                         '<IsTestProject>true</IsTestProject></PropertyGroup></Project>\n',
                                 "App/App.csproj": '<Project Sdk="Microsoft.NET.Sdk"></Project>\n',
                                 "App/Foo.cs": _UNCLOSED["csharp"]}),
    "swift": ("Checks/Foo.swift", {"Package.swift": '// swift-tools-version:5.5\nimport PackageDescription\n'
                                                    'let package = Package(name: "P", targets: [.target(name: "Core", '
                                                    'path: "Core"), .testTarget(name: "Checks", dependencies: ["Core"], '
                                                    'path: "Checks")])\n',
                                   "Core/Foo.swift": _UNCLOSED["swift"]}),
}


@pytest.mark.parametrize("language", sorted(_UNCLOSED))
def test_an_unclosed_file_of_a_project_test_location_gets_no_body_note_on_any_road_that_reads_the_scan(tmp_path,
                                                                                                          language):
    from headrace import Headrace
    rel, files = _LOCATIONS[language]
    code = _UNCLOSED[language]
    files = {**files, rel: code, ".headrace/rules.yaml": "duplication:\n  content:\n    enabled: true\n"}
    for path, text in files.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")

    def bodies(notes):
        return [note for note in notes if note.startswith("duplicate bodies for ")]

    guard = Headrace(str(tmp_path), language=language)
    assert len(bodies(guard._checker.skipped_checks(rel, code))) == 1  # the path rule alone: the note is listed
    assert bodies(guard.check_file(rel).skipped_checks) == []
    assert bodies(guard.check_new_code(rel, code).skipped_checks) == []
    assert bodies(Headrace(str(tmp_path), language=language).skipped_checks(rel, code)) == []
