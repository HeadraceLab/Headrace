"""Forbidden patterns for Swift.

- custom patterns apply to Swift files: matched line by line on the masked source (comments and the text of strings
  blanked, interpolation holes kept as code, a lone CR read as a line break), so a pattern finds code, not text about
  code; a pattern without languages applies to Swift too, and languages accepts swift.
- dangerous_calls: true reports, each as "forbidden pattern '<name>': dangerous call" with a safer form, five kinds,
  each only in a file whose imports bind it (a file that imports none of the binding modules is not reported; with
  the scan's module model, the modules its own module and the own modules it imports re-export bind too, RR-9):
  - shell command: a Process whose launchPath or executableURL (URL(fileURLWithPath: "...")) is /bin/sh, /bin/bash,
    /bin/zsh, or /usr/bin/env with arguments starting with sh, bash or zsh, and whose arguments hold "-c", set on
    the variable the Process() (or Process.init()) construction is assigned to, optional chaining included, within
    the same member (a forward scan of at most 64 statements and 4,096 characters to the end of the enclosing body,
    a value on the line after = read too); Process.launchedProcess(launchPath:arguments:) with a shell path and -c;
    Process.run(<url>, arguments: [...]) with a shell path literal in URL(fileURLWithPath:) or URL(filePath:) and -c
    first in
    the arguments (bound by Foundation, AppKit, UIKit, Cocoa); bare system( and popen( with any argument (bound by
    Darwin, Glibc, Musl, Android, Bionic, WASILibc, Foundation);
  - NSKeyedUnarchiver.unarchiveObject: NSKeyedUnarchiver.unarchiveObject(with:, .unarchiveObject(withFile:,
    .unarchiveTopLevelObjectWithData( and NSKeyedUnarchiver(forReadingWith: (not forReadingFrom:);
  - dlopen: bare dlopen( and dlsym(;
  - dynamic code: NSExpression(format: with a non-literal format (each of the three format: initialisers),
    .evaluateScript( on a receiver constructed as JSContext in the file (or JSContext().evaluateScript() with text
    built from values (bound by JavaScriptCore), .evaluateJavaScript( and .callAsyncJavaScript( with text built from
    values (bound by WebKit), NSAppleScript(source: non-literal;
  - sqlite3 with built text: bare sqlite3_exec(, sqlite3_prepare(, _v2(, _v3(, sqlite3_prepare16(, _v2(, _v3( whose
    second argument is built from values (bound by SQLite3).
- "Built from values": a + concatenation with an operand that is no string literal, or a string literal with
  interpolation holes; a literal alone, or literals joined by +, is safe. "Non-literal": anything but a single string
  literal without holes. The free-function forms match bare calls only (not after . or an identifier character;
  qualified by a binding module, Glibc.system(, they count, C-5), so .system(size:), Font.system(, mySystem( and
  declarations (func system(, macro system(, an enum case list's case system(size:), C-3) are no calls; if case let
  system(s) and an unqualified case construction inside the enum stay reported (Known limitations); calls inside
  #selector(...) and #keyPath(...) are left out; comments between arguments are skipped; argument labels bind by
  name.
"""
import pytest

from headrace import Headrace
from headrace.checkers.patterns import PATTERN_LANGUAGES, ForbiddenPatternChecker
from headrace.cli_commands import lint_rules
from _timing import fastest_and_result

NO_TESTS = "test_presence:\n  enabled: false\n"
NO_PRINT = ("forbidden_patterns:\n  custom:\n    - id: no-print\n      regex: 'print\\('\n"
            "      languages: swift\n      message: use the logger\n" + NO_TESTS)
ANY_LANGUAGE = "forbidden_patterns:\n  custom:\n    - id: no-legacy\n      regex: 'LegacyApi'\n" + NO_TESTS
PRESET = "forbidden_patterns:\n  dangerous_calls: true\n" + NO_TESTS
MANIFEST = "// swift-tools-version:5.9\nimport PackageDescription\nlet package = Package(name: \"App\")\n"

SHELL = "run the program directly through executableURL and arguments, without a shell, and validate every argument"
UNARCHIVER = "use NSKeyedUnarchiver.unarchivedObject(ofClass:from:) with secure coding, or Codable"
DLOPEN = "load only libraries from a fixed, verified location, or link them at build time"
DYNAMIC = "remove the dynamic code; use a data format or a dispatch table"
SQL = "use a literal statement with sqlite3_bind parameters"

FOUNDATION = "import Foundation\n"
GLIBC = "import Glibc\n"
JSC = "import JavaScriptCore\n"
WEBKIT = "import WebKit\n"
SQLITE = "import SQLite3\n"


def _message(name):
    return f"forbidden pattern '{name}': dangerous call"


def _guard(tmp_path, rules):
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    (root / "Package.swift").write_text(MANIFEST, encoding="utf-8")
    # A Package.swift marks a Swift project only with a .swift source within three levels (the C++ milestone)
    (root / "Sources" / "Main").mkdir(parents=True)
    (root / "Sources" / "Main" / "main.swift").write_text("", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return Headrace(str(root))


def _found(guard, rel, code):
    return [(v.line, v.message) for v in guard.check_new_code(rel, code).violations if v.type == "pattern"]


def _calls(code):
    return [(v.line, v.message, v.suggestion)
            for v in ForbiddenPatternChecker({"dangerous_calls": True}).check(code, "swift")]


def _names(code):
    return [message for _, message, _ in _calls(code)]


def _member(body, imports=FOUNDATION):
    """body as the statements of one function"""
    return imports + "func run(cmd: String) throws {\n" + body + "}\n"


# ---------- 1. The language lists and custom patterns ----------

def test_swift_is_a_pattern_language():
    assert "swift" in PATTERN_LANGUAGES
    assert ForbiddenPatternChecker.supports("swift")


def test_a_custom_pattern_finds_code_not_comments_or_strings(tmp_path):
    guard = _guard(tmp_path, NO_PRINT)
    code = ('import Foundation\n// print(x)\nlet s = "print(y)"\nprint(z)\nlet t = "\\(print(w))"\n'
            '/* print(\n */ let u = 1\n')
    assert _found(guard, "Sources/App/a.swift", code) == [
        (4, "forbidden pattern 'no-print': use the logger"), (5, "forbidden pattern 'no-print': use the logger")]


def test_a_custom_pattern_without_languages_applies_to_swift(tmp_path):
    guard = _guard(tmp_path, ANY_LANGUAGE)
    assert _found(guard, "Sources/App/a.swift", "LegacyApi.call()\n") == [(1, "forbidden pattern 'no-legacy'")]
    assert "forbidden patterns (not checked for swift)" not in \
        guard.check_new_code("Sources/App/a.swift", "let a = 1\n").skipped_checks


def test_a_lone_cr_is_a_line_break_for_custom_patterns(tmp_path):
    guard = _guard(tmp_path, NO_PRINT)
    assert _found(guard, "Sources/App/a.swift", "let a = 1\r// c\rprint(a)\r") == [
        (3, "forbidden pattern 'no-print': use the logger")]


def test_languages_accepts_swift(tmp_path):
    guard = _guard(tmp_path, NO_PRINT)
    assert guard.config["forbidden_patterns"]["custom"][0]["languages"] == ["swift"]
    findings = lint_rules(guard.project_path)
    assert not [f for f in findings if f["level"] != "info" and "languages" in f["message"]]


def test_the_check_runs_through_the_guard(tmp_path):
    guard = _guard(tmp_path, PRESET)
    code = FOUNDATION + "let o = NSKeyedUnarchiver.unarchiveObject(with: data)\n"
    assert _found(guard, "Sources/App/a.swift", code) == [(2, _message("NSKeyedUnarchiver.unarchiveObject"))]
    assert "forbidden patterns (not checked for swift)" not in \
        guard.check_new_code("Sources/App/a.swift", code).skipped_checks


# ---------- 3. Insecure decoding ----------

@pytest.mark.parametrize("code", [
    "let o = NSKeyedUnarchiver.unarchiveObject(with: data)\n",
    "let o = NSKeyedUnarchiver.unarchiveObject(withFile: path)\n",
    "let o = try NSKeyedUnarchiver.unarchiveTopLevelObjectWithData(data)\n",
    "let u = NSKeyedUnarchiver(forReadingWith: data)\n",
    "let o = Foundation.NSKeyedUnarchiver.unarchiveObject(with: data)\n",
    "let o = NSKeyedUnarchiver\n    .unarchiveObject(with: data)\n",
])
def test_the_insecure_unarchiver_forms_are_reported(code):
    assert _calls(FOUNDATION + code) == [(2, _message("NSKeyedUnarchiver.unarchiveObject"), UNARCHIVER)]


@pytest.mark.parametrize("code", [
    FOUNDATION + "let o = try NSKeyedUnarchiver.unarchivedObject(ofClass: User.self, from: data)\n",
    FOUNDATION + "let u = try NSKeyedUnarchiver(forReadingFrom: data)\n",
    FOUNDATION + "let o = MyUnarchiver.unarchiveObject(with: data)\n",
    "let o = NSKeyedUnarchiver.unarchiveObject(with: data)\n",
])
def test_the_secure_forms_other_receivers_and_unbound_files_are_not_reported(code):
    assert _calls(code) == []


# ---------- 4. Dynamic loading ----------

@pytest.mark.parametrize("code", [
    "import Musl\nlet f = dlsym(dlopen(nil, RTLD_NOW), \"main\")\n",
    "import Darwin\nlet h = dlopen(path, RTLD_LAZY)\n",
    FOUNDATION + "let h = dlopen(path, RTLD_LAZY)\n",
])
def test_dlopen_and_dlsym_are_reported(code):
    expected = 2 if "dlsym" in code else 1
    assert _names(code) == [_message("dlopen")] * expected
    assert {suggestion for _, _, suggestion in _calls(code)} == {DLOPEN}


@pytest.mark.parametrize("code", [
    "import Darwin\nlet h = mydlopen(path)\n",
    "import Darwin\nlet h = loader.dlopen(path)\n",
    "import Darwin\nfunc dlopen(_ p: String) {}\n",
    "let h = dlopen(path, RTLD_LAZY)\n",
])
def test_other_dlopens_are_not_reported(code):
    assert _calls(code) == []


# ---------- 5. Dynamic code ----------

@pytest.mark.parametrize("code, reported", [
    (FOUNDATION + 'let e = NSExpression(format: "a + b")\n', False),
    (FOUNDATION + "let e = NSExpression(format: text)\n", True),
    (FOUNDATION + 'let e = NSExpression(format: "\\(field) == %@", value)\n', True),
    (FOUNDATION + "let e = NSExpression(format: text, arguments: list)\n", True),
    (FOUNDATION + 'let e = NSExpression(format: "%@", arguments: list)\n', False),
    (FOUNDATION + "let e = NSExpression(format: text, argumentArray: [a])\n", True),
    (FOUNDATION + 'let e = NSExpression(format: "a" + b)\n', True),
    ("let e = NSExpression(format: text)\n", False),
    (FOUNDATION + 'let s = NSAppleScript(source: "tell app \\"Finder\\" to quit")\n', False),
    (FOUNDATION + "let s = NSAppleScript(source: script)\n", True),
    ("import AppKit\nlet s = NSAppleScript(source: \"x\" + script)\n", True),
])
def test_nsexpression_and_applescript(code, reported):
    expected = [_message("dynamic code")] if reported else []
    assert _names(code) == expected
    assert all(suggestion == DYNAMIC for _, _, suggestion in _calls(code))


@pytest.mark.parametrize("code, reported", [
    (JSC + 'let ctx = JSContext()!\nctx.evaluateScript("1 + 2")\n', False),
    (JSC + 'let ctx = JSContext()!\nctx.evaluateScript("var a = " + input)\n', True),
    (JSC + 'let ctx = JSContext()\nctx?.evaluateScript("f(\\(input))")\n', True),
    (JSC + 'let ctx: JSContext = JSContext()\nctx.evaluateScript(src + "", withSourceURL: url)\n', True),
    (JSC + 'JSContext().evaluateScript("f(" + input + ")")\n', True),
    (JSC + 'JSContext()!.evaluateScript("f(\\(input))")\n', True),
    (JSC + 'let ctx = JSContext()!\nctx.evaluateScript(source)\n', False),
    (JSC + 'other.evaluateScript("f(" + input + ")")\n', False),
    (JSC + 'func evaluateScript(_ s: String) {}\n', False),
    ('let ctx = JSContext()!\nctx.evaluateScript("var a = " + input)\n', False),
    (WEBKIT + 'webView.evaluateJavaScript("show(\\(name))")\n', True),
    (WEBKIT + 'webView.evaluateJavaScript("show(" + name + ")") { _, _ in }\n', True),
    (WEBKIT + 'web.evaluateJavaScript("show(\\(name))", in: nil, in: .page) { _ in }\n', True),
    (WEBKIT + 'try await web.callAsyncJavaScript("f(\\(x))", arguments: [:], contentWorld: .page)\n', True),
    (WEBKIT + 'webView.evaluateJavaScript("document.title")\n', False),
    (WEBKIT + 'webView.evaluateJavaScript(script)\n', False),
    ('webView.evaluateJavaScript("show(\\(name))")\n', False),
])
def test_scripts_with_text_built_from_values(code, reported):
    expected = [_message("dynamic code")] if reported else []
    assert _names(code) == expected


# ---------- 6. SQL text built from values ----------

@pytest.mark.parametrize("function", ["sqlite3_exec", "sqlite3_prepare", "sqlite3_prepare_v2", "sqlite3_prepare_v3",
                                      "sqlite3_prepare16", "sqlite3_prepare16_v2", "sqlite3_prepare16_v3"])
def test_each_sqlite_function_with_built_text(function):
    built = SQLITE + f'{function}(db, "SELECT * FROM t WHERE a = " + name, -1, &stmt, nil)\n'
    hole = SQLITE + f'{function}(db, "SELECT * FROM t WHERE a = \\(name)", -1, &stmt, nil)\n'
    literal = SQLITE + f'{function}(db, "SELECT * FROM t WHERE a = ?", -1, &stmt, nil)\n'
    joined = SQLITE + f'{function}(db, "SELECT * " + "FROM t", -1, &stmt, nil)\n'
    variable = SQLITE + f'{function}(db, sql, -1, &stmt, nil)\n'
    assert _calls(built) == [(2, _message("sqlite3 with built text"), SQL)]
    assert _calls(hole) == [(2, _message("sqlite3 with built text"), SQL)]
    for safe in (literal, joined, variable):
        assert _calls(safe) == [], safe


@pytest.mark.parametrize("code", [
    'sqlite3_exec(db, "DELETE FROM t WHERE id = " + id, nil, nil, nil)\n',
    SQLITE + 'db.sqlite3_exec(db, "DELETE " + id, nil, nil, nil)\n',
    SQLITE + 'my_sqlite3_exec(db, "DELETE " + id, nil, nil, nil)\n',
    SQLITE + 'func sqlite3_exec(_ db: OpaquePointer, _ s: String) {}\n',
])
def test_other_sqlite_calls_are_not_reported(code):
    assert _calls(code) == []


def test_a_comment_between_arguments_is_skipped():
    code = SQLITE + 'sqlite3_exec(db, /* the text, built */ "SELECT " + name, nil, nil, nil)\n'
    assert _names(code) == [_message("sqlite3 with built text")]
    code = SQLITE + 'sqlite3_exec(db, // safe "x" + y\n    "SELECT 1", nil, nil, nil)\n'
    assert _calls(code) == []


def test_calls_inside_selector_and_keypath_are_left_out():
    code = "import Darwin\nlet a = #selector(dlopen(_:_:))\nlet b = #keyPath(system)\n"
    assert _calls(code) == []


def test_findings_are_in_line_order_and_carry_the_file(tmp_path):
    guard = _guard(tmp_path, PRESET)
    code = (FOUNDATION + GLIBC + SQLITE + "func f() {\n" + '    sqlite3_exec(db, "a" + b, nil, nil, nil)\n'
            + "    _ = dlopen(p, 0)\n    _ = system(c)\n}\n")
    found = guard.check_new_code("Sources/App/a.swift", code).violations
    assert [(v.line, v.message, v.file) for v in found if v.type == "pattern"] == [
        (5, _message("sqlite3 with built text"), "Sources/App/a.swift"),
        (6, _message("dlopen"), "Sources/App/a.swift"),
        (7, _message("shell command"), "Sources/App/a.swift")]


# ---------- 7. Linear time ----------

def _time(code):
    checker = ForbiddenPatternChecker({"dangerous_calls": True})
    return fastest_and_result(lambda: len(checker.check(code, "swift")))


SHAPES = {
    "processes": (FOUNDATION, 'let p = Process(); p.launchPath = "/bin/sh"; p.arguments = ["-c", c]; ', 1),
    "processes without a shell": (FOUNDATION, "let p = Process(); p.arguments = [c]; ", 0),
    "systems": (GLIBC, "_ = system(c); ", 1),
    "unarchivers": (FOUNDATION, "_ = NSKeyedUnarchiver.unarchiveObject(with: d); ", 1),
    "scripts": (JSC, 'let x = JSContext()!; x.evaluateScript("a" + b); ', 1),
    "sql": (SQLITE, 'sqlite3_exec(db, "a" + b, nil, nil, nil); ', 1),
    "expressions": (FOUNDATION, "_ = NSExpression(format: f); ", 1),
}


@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_swift_dangerous_calls_take_linear_time(shape):
    """Four times the input in at most eight times the time (fastest of five runs, baseline counted as at least
    100 ms), every statement on one line; thousands of Process constructions each scan forward at most 64
    statements"""
    imports, statement, per = SHAPES[shape]

    def code(count):
        return imports + "func m() { " + statement * count + "}\n"
    small, found = _time(code(500))
    assert found == 500 * per
    large, found = _time(code(2000))
    assert found == 2000 * per
    assert large <= 8 * max(small, 0.1), (small, large)


def test_processes_followed_by_blank_lines_take_linear_time():
    """RB-5: 64 constructions, then a long run of blank lines and empty statements (mutant: no character bound,
    each construction walks the whole run)"""
    def code(count):
        return FOUNDATION + "func m() {\n" + "    let p = Process()\n" * 64 + "\n" * count + ";\n{}\n" * count + "}\n"
    small, _ = _time(code(4000))
    large, _ = _time(code(16000))
    assert large <= 8 * max(small, 0.1), (small, large)


def test_a_long_case_list_takes_linear_time():
    """C-3: the look-back over a case list is bounded"""
    def code(count):
        return GLIBC + "enum F {\n    case a0" + "".join(f",\n        system{i}(Int), system(Int)" for i in range(count)) \
            + "\n}\n"
    small, found = _time(code(1000))
    assert found == 0
    large, _ = _time(code(4000))
    assert large <= 8 * max(small, 0.1), (small, large)


def test_thousands_of_processes_one_per_line_take_linear_time():
    def code(count):
        return FOUNDATION + "func m() {\n" + "    let p = Process()\n    p.arguments = [c]\n" * count + "}\n"
    small, _ = _time(code(1000))
    large, _ = _time(code(4000))
    assert large <= 8 * max(small, 0.1), (small, large)


def test_long_concatenations_and_deep_parentheses_take_linear_time():
    def concatenation(count):
        return SQLITE + 'func m() { sqlite3_exec(db, "a"' + " + x" * count + ", nil, nil, nil) }\n"

    def nested(count):
        return SQLITE + "func m() { sqlite3_exec(db, " + "(" * count + '"a" + b' + ")" * count + ", nil, nil, nil) }\n"

    def holes(count):
        return SQLITE + 'func m() { sqlite3_exec(db, "' + "\\(a)" * count + '", nil, nil, nil) }\n'
    for build, count in ((concatenation, 5000), (nested, 1000), (holes, 2000)):
        small, found = _time(build(count))
        assert found == 1, build.__name__
        large, _ = _time(build(4 * count))
        assert large <= 8 * max(small, 0.1), (build.__name__, small, large)
