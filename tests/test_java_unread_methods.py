"""Java methods the grammar could not read (item 7 of stream tail-5; the queue's entry of 2026-11-29 from tail-4 and its
review; the lead's ruling on the error-node silence, the designer's rule 3), built on what 00bd7f49 did for Go and Java:

- a method that misses its closing brace is closed by tree-sitter-java with the class's last brace, the MISSING brace
  going to the class body and the error left inside the method on one line; it was measured past its end. It is now
  not measured, and the file says so, as Kotlin, Rust, C# and Go do for the same shape;
- an unterminated string makes the grammar wrap the class in an ERROR node; every method was then unread. A method
  that holds no error below that node is now measured (as C++ does, ts_visit._TS_RECOVERY_STOPS), and the note names
  only the methods that hold the error or that it swallows."""
import pytest

from headrace import Headrace, tree_sitter_parser

RULES = "size:\n  max_function_lines: 5\ntest_presence:\n  enabled: false\n"
REL = "src/main/java/a/A.java"
BODY = "".join(f"        int v{i} = {i};\n" for i in range(5))

# g misses the } of its body; k follows it
BRACE = ("package a;\n\npublic class A {\n    int f(int x) {\n" + BODY + "        return x;\n    }\n\n"
         "    int g(int x) {\n        int a = 1;\n        return x + a;\n\n"
         "    int k(int y) {\n" + BODY + "        return y;\n    }\n}\n")
# two holds an unterminated string, which runs to the end of the file; one and three hold no error
STRING = ("package a;\n\npublic class A {\n    int one(int x) {\n" + BODY + "        return x;\n    }\n\n"
          "    String two() {\n        String s = \"open;\n        return s;\n    }\n\n"
          "    int three(int y) {\n        return y;\n    }\n}\n")


def note(count):
    noun = "1 function" if count == 1 else f"{count} functions"
    return f"function length for Java (tree-sitter could not read {noun} of this file)"


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_java")
    if "java" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for java cannot be loaded")

    def make(code):
        root = tmp_path / "proj"
        (root / "src/main/java/a").mkdir(parents=True)
        (root / "pom.xml").write_text("", encoding="utf-8")
        (root / ".headrace").mkdir()
        (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
        (root / REL).write_text(code, encoding="utf-8")
        return Headrace(str(root))
    return make


def sizes(result):
    return sorted((v.line, v.message) for v in result.violations if v.type == "size")


def test_a_method_missing_its_closing_brace_is_not_measured_past_its_end(project):
    guard = project(BRACE)
    for result in (guard.check_file(REL), guard.check_new_code(REL, BRACE)):
        assert sizes(result) == [(4, "function 'f' exceeds 5 lines (8 lines)")], result.violations
        assert note(1) in result.skipped_checks, result.skipped_checks


def test_an_unterminated_string_names_only_the_methods_it_holds_or_swallows(project):
    guard = project(STRING)
    for result in (guard.check_file(REL), guard.check_new_code(REL, STRING)):
        assert sizes(result) == [(4, "function 'one' exceeds 5 lines (8 lines)")], result.violations
        assert note(2) in result.skipped_checks, result.skipped_checks
    entry = next(e for e in guard.scan_project()["files"] if e["path"] == REL)
    assert entry["function_lines"] == {"one": 8, "two": 0, "three": 0}, entry


# f holds a one-line error that tree-sitter recovers from inside the method, and a Unicode escape stands before the {
# of its body on its line: the escape is one character in the text the masking lexed (Java translates it first)
ESCAPED = ("package a;\n\npublic class A {\n    @SuppressWarnings(\"\\u0041\") int f(int x) {\n        int a = 1 +;\n"
           + BODY + "        return x;\n    }\n}\n")


@pytest.mark.parametrize("code", [ESCAPED, ESCAPED.replace('"\\u0041"', '"A"')], ids=["escape", "plain"])
def test_an_escape_before_the_body_brace_leaves_the_method_measured(project, code):
    """The look at repair/rf2, HIGH-2: the { of the body was looked up at its column in the source among the braces of
    the masked text, whose columns on that line are those of the translated text; the lookup missed and the method
    was counted as unread. The column is now taken from the text the masking lexed (masking_translation.readers_text),
    so the method is measured as the same method with no escape is"""
    assert ("\\u0041" in code) == (code is ESCAPED)
    guard = project(code)
    for result in (guard.check_file(REL), guard.check_new_code(REL, code)):
        assert sizes(result) == [(4, "function 'f' exceeds 5 lines (9 lines)")], result.violations
        assert note(1) not in result.skipped_checks, result.skipped_checks
