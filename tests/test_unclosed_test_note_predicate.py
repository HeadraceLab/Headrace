"""The test-file check's note on code that does not close asks the check's own predicate of test code (queue row
unclosed-test-note-by-path-alone; the designer's rule 3): a file the check leaves out by the project's test locations
(a PHP package's autoload-dev paths, a C# test project, a Swift test module) or, for C++, by its content (an include
of a test framework) gets no "test file check for <Language> (...)" sentence, as a file left out by its path gets none;
the same code outside the location, or without the include, gets the finding and the sentence (the control). Every
road says the same: check_file, check_new_code, Headrace.skipped_checks and CoreChecker.skipped_checks without scan
results, where the test-file check reads Composer's, the project's and the manifest's files on disk"""
import pytest

from headrace import Headrace

PHP = ('<?php\nnamespace Spec;\n\nclass Foo\n{\n    public function total($a)\n    {\n        $s = "abc;\n'
       '        return $a;\n    }\n}\n')
CSHARP = ("namespace N;\npublic class Foo {\n  public int Total(int[] a) {\n    var t = 0;\n"
          "    foreach (var x in a) { t += x; }\n    return t;\n  }\n  public int Broken( {\n}\n")
SWIFT = 'func total(_ a: [Int]) -> Int {\n  let s = """\n  return 1\n}\nfunc more() -> Int { return 1 }\n'
CPP = "#include <gtest/gtest.h>\n\nint compute(int a) {\n  int x = (a + 1;\n  return x;\n}\nint more() { return 1; }\n"
# language -> (the file the check leaves out, its code, the control file and its code, the project's other files)
CASES = {
    "php": ("spec2/Foo.php", PHP, "src/Foo.php", PHP,
            {"composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}, '
                              '"autoload-dev": {"psr-4": {"Spec\\\\": "spec2/"}}}\n'}),
    "csharp": ("Verify/Foo.cs", CSHARP, "App/Foo.cs", CSHARP,
               {"Verify/Verify.csproj": '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>'
                                        '<IsTestProject>true</IsTestProject></PropertyGroup></Project>\n',
                "App/App.csproj": '<Project Sdk="Microsoft.NET.Sdk"></Project>\n'}),
    "swift": ("Checks/Foo.swift", SWIFT, "Core/Foo.swift", SWIFT,
              {"Package.swift": '// swift-tools-version:5.5\nimport PackageDescription\n'
                                'let package = Package(name: "P", targets: [.target(name: "Core", path: "Core"), '
                                '.testTarget(name: "Checks", dependencies: ["Core"], path: "Checks")])\n'}),
    "cpp": ("src/helpers.cpp", CPP, "src/calc.cpp", CPP.replace("<gtest/gtest.h>", "<vector>"),
            {"CMakeLists.txt": "project(p)\n"}),
}
SENTENCE = "test file check for "


def _project(root, language):
    rel, code, control, control_code, files = CASES[language]
    for path, text in {**files, rel: code, control: control_code}.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")
    return Headrace(str(root), language=language)


def _roads(guard, rel, code):
    """road -> (whether the result holds a test_presence finding, the test-file check's sentences)"""
    def said(notes):
        return [str(note) for note in notes if str(note).startswith(SENTENCE)]
    on_disk = guard.check_file(rel)
    new = guard.check_new_code(rel, code)
    return {"check_file": ("test_presence" in {v.type for v in on_disk.violations}, said(on_disk.skipped_checks)),
            "check_new_code": ("test_presence" in {v.type for v in new.violations}, said(new.skipped_checks)),
            "skipped_checks": (None, said(guard.skipped_checks(rel, code))),
            "core without scan": (None, said(guard._checker.skipped_checks(rel, code)))}


@pytest.mark.parametrize("language", sorted(CASES))
def test_a_file_the_check_leaves_out_by_location_or_content_gets_no_note(tmp_path, language):
    rel, code = CASES[language][:2]
    for road, (finding, sentences) in _roads(_project(tmp_path, language), rel, code).items():
        assert not finding, road
        assert sentences == [], road


@pytest.mark.parametrize("language", sorted(CASES))
def test_the_control_gets_the_finding_and_the_note_on_every_road(tmp_path, language):
    control, control_code = CASES[language][2:4]
    for road, (finding, sentences) in _roads(_project(tmp_path, language), control, control_code).items():
        assert finding in (None, True), road
        assert len(sentences) == 1 and "close" in sentences[0], road


@pytest.mark.parametrize("language", sorted(CASES))
def test_the_predicate_is_the_check_s(tmp_path, language):
    """TestCoverageChecker._leaves_out_as_test_code, which check leaves a file out by, says yes for the file and no for
    the control"""
    rel, code, control, control_code = CASES[language][:4]
    guard = _project(tmp_path, language)
    test = guard._checker.checker_of(language, "test")
    assert test._leaves_out_as_test_code(rel, code, {}) is True
    assert test._leaves_out_as_test_code(control, control_code, {}) is False
    assert test._leaves_out_as_test_code("tests/test_x.py", "", {}) is True  # the path rule


@pytest.mark.parametrize("on_disk", [None, "int more() { return 1; }\n"])
def test_the_note_reads_the_code_it_is_handed_not_the_file_on_disk(tmp_path, on_disk):
    """The roads that check code not yet written (check_new_code, safe_write, pre_flight_check) hand the predicate that
    code: a C++ file whose new code includes a test framework gets no note and no finding, whatever the disk holds
    there (nothing, or other code) (the look at test-code-notes, M1)"""
    rel, code = CASES["cpp"][:2]
    guard = _project(tmp_path, "cpp")
    target = tmp_path / rel
    if on_disk is None:
        target.unlink()
    else:
        target.write_text(on_disk, encoding="utf-8")
    result = guard.check_new_code(rel, code)
    assert "test_presence" not in {v.type for v in result.violations}
    assert [note for note in result.skipped_checks if str(note).startswith(SENTENCE)] == []
    assert guard.skipped_checks(rel, code) == [note for note in guard.skipped_checks(rel, code)
                                               if not str(note).startswith(SENTENCE)]


def test_without_code_the_content_rule_reads_the_file_on_disk(tmp_path):
    """Called without code, the check's predicate reads a C++ file's content from disk: the file that includes a test
    framework is test code and the check leaves it out (the look's L4)"""
    rel = CASES["cpp"][0]
    test = _project(tmp_path, "cpp")._checker.checker_of("cpp", "test")
    assert test._leaves_out_as_test_code(rel) is True
    assert test.check(rel) == []
    assert test.check(CASES["cpp"][2]) != []  # the control, read from disk too, has no test file


def test_an_unreadable_cpp_file_is_not_test_code_and_the_check_says_why(tmp_path):
    """A C++ path that cannot be read (here a directory of that name) is not test code by its content: the check goes
    on, reads it again and gives the error of its probe, as before the predicate was shared (the look's L4)"""
    test = _project(tmp_path, "cpp")._checker.checker_of("cpp", "test")
    (tmp_path / "src" / "broken.cpp").mkdir()
    assert test._leaves_out_as_test_code("src/broken.cpp") is False
    found = test.check("src/broken.cpp")
    assert [(v.type, v.file) for v in found] == [("path", "src/broken.cpp")]
    assert "cannot access the path" in found[0].message


def test_a_cpp_file_the_one_reader_refuses_is_said_by_the_check_and_never_raised_out_of_it(tmp_path):
    """Line R-C: the one reader refuses a C++ path that is no regular file with a ValueError (NotRegularFile); the
    test-file check says it as its probe's path error, as an unreadable file, and raises nothing out of check"""
    test = _project(tmp_path, "cpp")._checker.checker_of("cpp", "test")
    (tmp_path / "src" / "broken.cpp").mkdir()
    try:
        found = test.check("src/broken.cpp")
    except ValueError as error:
        pytest.fail(f"the refusal was raised out of the check: {type(error).__name__}: {error}")
    assert [(v.type, v.severity) for v in found] == [("path", "error")]
    assert found[0].message.endswith(": not a regular file")
