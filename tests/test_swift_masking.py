"""The masking of Swift sources (source_masking.mask_source with "swift").

A lone CR is a line break, so a // comment ends there and the masked text numbers lines as count_lines does.
Interpolation holes are followed with a hole stack: a hole opens at a backslash followed by exactly as many # as the
string's raw delimiter and (, and closes at the ) that balances it; inside a hole the masking is in code mode, reading
nested strings of every form (with their own holes), comments (nested block comments included) and closures. The
string text around a hole is blanked, the hole itself stays code (its identifiers reach referenced_names and the
patterns), with the backslash and the # of the delimiter blanked and its parentheses kept. Forms: "...\\(x)...",
\"\"\"...\\(x)...\"\"\", #"...\\#(x)..."#, ##\"\"\"...\\##(x)...\"\"\"##; a \\( with the wrong number of # is text in a raw
string. A line break inside a single-line string's hole is read as part of the hole when the string closes later, and
when it never closes, the string ends at the first line break a hole crossed (the language forbids line breaks in a
hole; neither shape desynchronizes the masking beyond the string). Extended regex literals #/.../# (any number of #,
the closing run equal to the opening one) are masked as strings and may hold " and line breaks; an unterminated one
runs to the end of the file. A bare /.../ regex literal is masked the same way when it stands in prefix position, does
not start with a space or tab and closes on its line (follow-up item 13, the SE-0354 heuristic); a / anywhere else is
division. #if lines are code.
"""
import time

import pytest

from headrace.scanner import count_lines
from headrace.source_masking import mask_source
from _timing import fastest as _best
import _cache_tokens


def _mask(code: str) -> str:
    return mask_source(code, "swift")


def _visible(masked: str) -> str:
    return "".join(ch for ch in masked if not ch.isspace())


# ---------- lone CR, CRLF and BOM ----------

def test_a_lone_cr_is_a_line_break():
    code = "class A {}\r// c\rfunc lost() {}\r"
    masked = _mask(code)
    assert masked == "class A {}\n    \nfunc lost() {}\n"
    assert masked.splitlines()[2] == "func lost() {}"
    assert masked.count("\n") == count_lines(code) == 3


def test_crlf_files_keep_their_line_breaks():
    code = 'let a = "x\\(y)"\r\nfunc f() {}\r\n'
    masked = _mask(code)
    assert masked.split("\n")[1] == "func f() {}\r"
    assert "y" in masked.split("\n")[0]


# ---------- interpolation holes ----------

def test_a_hole_stays_code_and_the_text_around_it_is_blanked():
    masked = _mask('let s = "Hello \\(user.name)!"\n')
    assert masked == 'let s = "       (user.name) "\n'


def test_nested_strings_in_a_hole_are_strings():
    """Mutant: a masking that closes the string at the first inner quote leaves { and x visible as code"""
    masked = _mask('let s = "\\(a ? "{" : "x")"\nfunc f() {}\n')
    first = masked.split("\n")[0]
    assert "{" not in first and "x" not in first
    assert "a ?" in first and ":" in first
    assert masked.split("\n")[1] == "func f() {}"


def test_closures_and_nested_holes_inside_a_hole():
    masked = _mask('let s = "\\(items.map { "\\($0) item" }.joined())"\nlet t = 1\n')
    first, second = masked.split("\n")[:2]
    assert "items.map {" in first and "$0" in first and "}.joined()" in first
    assert "$0) item" not in first and first.count("item") == 1
    assert second == "let t = 1"


def test_comments_inside_a_hole_are_blanked():
    masked = _mask('let s = "\\(a /* ) " */ + b)"\nlet t = 2\n')
    assert ")" in masked.split("\n")[0]
    assert '"' not in masked.split("\n")[0][13:20]
    assert "+ b" in masked and masked.split("\n")[1] == "let t = 2"


def test_holes_of_a_triple_quoted_string():
    code = 'let s = """\n  a \\(x) b\n  \\""" still text\n  """\nfunc f() {}\n'
    masked = _mask(code)
    lines = masked.split("\n")
    assert lines[1].strip() == "(x)"
    assert lines[2].strip() == ""
    assert lines[4] == "func f() {}"


def test_holes_of_a_raw_string_need_the_delimiter_hashes():
    """Mutant: a masking that opens a hole at \\( in a #"..."# string leaves plain visible"""
    masked = _mask('let s = #"a "quoted" \\(plain) \\#(raw)"#\nlet t = 3\n')
    first = masked.split("\n")[0]
    assert "plain" not in first and "quoted" not in first and "(raw)" in first
    assert masked.split("\n")[1] == "let t = 3"


def test_a_raw_triple_string_with_two_hashes():
    code = 'let s = ##"""\n "# and \\#(no) and \\##(yes)\n """##\nfunc g() {}\n'
    masked = _mask(code)
    lines = masked.split("\n")
    assert "no" not in lines[1] and "(yes)" in lines[1]
    assert lines[3] == "func g() {}"


def test_escapes_are_text():
    masked = _mask('let s = "a\\"b \\u{22} \\\\(c)"\nlet t = 4\n')
    first = masked.split("\n")[0]
    assert "b" not in first.replace("let", "") and "c" not in first.replace("let", "")
    assert masked.split("\n")[1] == "let t = 4"


def test_a_raw_string_and_a_regex_literal_inside_a_hole():
    """Inside a hole a raw string holding a quote and an extended regex literal holding a quote are literals: the
    hole's code stays and their text is blanked (mutant: a # in a hole read as code exposes the text b)"""
    assert _mask('let s = "\\(f(#"a"b"#))"\n') == 'let s = " (f(#"   "#))"\n'
    assert _mask('let r = "\\(#/a"b/#)"\n') == 'let r = " (#/   /#)"\n'


def test_a_raw_string_ending_in_a_backslash():
    """In #"..."# a backslash not followed by the delimiter's # is text, also just before the closing quote (Windows
    paths): the string closes there and the statement after it on the line is code"""
    from headrace.swift_symbols import swift_symbols
    code = 'let p = #"C:\\"#; func f() {}\n'
    assert _mask(code) == 'let p = #"   "#; func f() {}\n'
    assert [function.name for function in swift_symbols(code).functions] == ["f()"]

def test_a_line_break_in_a_hole_of_a_closed_string_is_read_with_the_hole():
    masked = _mask('let s = "\\(f(\n  x))"\nlet t = 5\n')
    assert masked.split("\n")[2] == "let t = 5"
    assert "x))" in masked.split("\n")[1]


def test_an_unclosed_hole_ends_its_string_at_the_first_line_break():
    """The string never closes: it ends where its hole first crossed a line break, so the text after it is code"""
    masked = _mask('let s = "\\(f(\nfunc g() {}\nlet t = "x"\n')
    lines = masked.split("\n")
    assert lines[1] == "func g() {}"
    assert lines[2] == 'let t = " "'


def test_an_unclosed_single_line_string_ends_at_its_line():
    masked = _mask('let s = "abc\nfunc g() {}\n')
    assert masked.split("\n")[1] == "func g() {}"


# ---------- the masked text keeps the source's length ----------

@pytest.mark.parametrize("code", [
    'let s = "\\(a\nb\n',
    'let greeting = "Hello \\(name\nlet t = 1\n',
    'let s = #"raw \\#(a\nb\n',
    'let s = "\\("\\("\\(\nx\n',
    'let s = "a\\(b "c\\(d\nx\n',
    'let s = "\\(f(#"a"#\nb\n',
])
def test_an_unclosed_hole_keeps_the_length(code):
    """An unclosed hole of a single-line string ends the string at the line break; the masked text has the source's
    length, so every later offset still points at the same character (mutant: the string's span appended over the
    span already recorded for the text before the hole lengthens the masked text)"""
    masked = _mask(code)
    assert len(masked) == len(code)
    assert masked.split("\n")[-2] == code.split("\n")[-2]


def test_nested_unclosed_holes_keep_the_length():
    """d nested unclosed holes on one line: the masked text keeps the source's length (it grew with d squared)"""
    code = 'let s = ' + '"\\(' * 1000 + "\nlet t = 1\n"
    masked = _mask(code)
    assert len(masked) == len(code)
    assert masked.endswith("\nlet t = 1\n")


def test_every_masking_keeps_the_length():
    """A seeded fuzz of 200,000 short inputs made of the characters that change the masking's state: every masked
    text has the source's length (6,697 of them did not at the review)"""
    import random
    generator = random.Random(7)
    atoms = ['"', '\\(', ')', '(', '#', '\n', '"""', '/', '*', 'a', ' ', '\\', '#"', '"#', '\\#(', '//', '/*', '*/',
             '#/', '/#', '\r']
    mismatches = []
    for _ in range(200000):
        code = "".join(generator.choice(atoms) for _ in range(generator.randint(1, 30)))
        if len(_mask(code)) != len(code):
            mismatches.append(code)
    assert mismatches == []


def test_a_manifest_with_an_unclosed_hole_keeps_its_targets():
    """The manifest reader refuses a masked text of another length; an unclosed hole no longer empties the manifest"""
    from headrace.swift_packages import read_package_manifest
    manifest = 'let package = Package(name: "p", targets: [.target(name: "A")])\n'
    assert list(read_package_manifest(manifest + 'let s = "v\\(x\n')["targets"]) == ["A"]
    nested = read_package_manifest(manifest + 'let s = "\\("\\("\\(\nx\n')
    assert nested["name"] == "p" and list(nested["targets"]) == ["A"]


def test_a_line_being_typed_keeps_the_patterns_of_the_lines_after_it(tmp_path):
    """The editor shape through check_new_code: a hole whose ) is not typed yet leaves the shell finding below it"""
    from headrace.guard import Headrace
    root = tmp_path / "proj"
    (root / "Sources" / "App").mkdir(parents=True)
    (root / "Package.swift").write_text(
        '// swift-tools-version:5.9\nimport PackageDescription\n'
        'let package = Package(name: "p", targets: [.executableTarget(name: "App")])\n', encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(
        "forbidden_patterns:\n  dangerous_calls: true\ntest_presence:\n  enabled: false\n", encoding="utf-8")
    guard = Headrace(str(root), language="swift")
    body = ('func run(_ c: String) {\n    let p = Process()\n    p.executableURL = URL(fileURLWithPath: "/bin/sh")\n'
            '    p.arguments = ["-c", c]\n    try? p.run()\n}\n')
    lines = {}
    for label, line in (("closed", 'let greeting = "Hello \\(name)"\n'), ("open", 'let greeting = "Hello \\(name\n')):
        result = guard.check_new_code("Sources/App/Run.swift", "import Foundation\n" + line + body)
        lines[label] = [v.line for v in result.violations if v.type == "pattern"]
    assert lines["closed"] and lines["open"] == lines["closed"]

# ---------- regex literals ----------

def test_extended_regex_literals_are_strings():
    masked = _mask('let r = #/"(\\w+)"/#\nlet t = 6\n')
    first = masked.split("\n")[0]
    assert '"' not in first and "w+" not in first
    assert masked.split("\n")[1] == "let t = 6"


def test_an_extended_regex_literal_with_more_hashes_may_span_lines():
    masked = _mask('let r = ##/\n  a /# "b\n/##\nfunc f() {}\n')
    lines = masked.split("\n")
    assert lines[1].strip() == "" and lines[3] == "func f() {}"


def test_an_unterminated_regex_literal_runs_to_the_end():
    masked = _mask('let r = #/abc\nfunc f() {}\n')
    assert "func" not in masked


def test_a_bare_regex_literal_is_masked():
    """Follow-up item 13: a bare /.../ in prefix position is masked like a #/.../# with no #, so a " inside it starts
    no string (mutant: no bare regex literal, the " opens a string)"""
    assert _mask('let r = /"/\nfunc f() {}\n') == 'let r = / /\nfunc f() {}\n'


@pytest.mark.parametrize("code, masked", [
    ('f(/a"b/)', 'f(/   /)'),
    ('[/x"/, /y"/]', '[/  /, /  /]'),
    ('/a"b/.matches(s)', '/   /.matches(s)'),
    ('  /a"/\n', '  /  /\n'),
    ('x ?? /"a/', 'x ?? /  /'),
    ('s.split(separator: /\\s+"/)', 's.split(separator: /    /)'),
    ('if s == /a"/ {}', 'if s == /  / {}'),
    ('return /a"b/', 'return /   /'),
    ('case /a"b/:', 'case /   /:'),
    ('  case  /a"/: break', '  case  /  /: break'),
    ('let r = /a\\/"b/', 'let r = /     /'),
    ('let r = /a /"b/', 'let r = /     /'),
    ('let m = try /a"b/.wholeMatch(in: s)', 'let m = try /   /.wholeMatch(in: s)'),
    ('let m = await /a"b/', 'let m = await /   /'),
    ('xs.map { s in /a"b/ }', 'xs.map { s in /   / }'),
    ('xs.map { s in\t/a"b/ }', 'xs.map { s in\t/   / }'),
])
def test_bare_regex_literals_in_prefix_position(code, masked):
    """Follow-up item 13 (the SE-0354 heuristic): a / whose preceding non-blank character is no identifier
    character, digit, ), ] or } (or the start of the line, or the keyword return, case, try, await or in; follow-up
    item 9 added the last three), not followed by a space, a tab, / or *, opens a literal that closes at the next
    unescaped / on the line not preceded by whitespace"""
    assert _mask(code) == masked


@pytest.mark.parametrize("code", [
    'let x = a / b / c', 'let y = (a)/b/c', 'let z = arr[0]/2/3', 'let w = f()/2', 'x /= 2', 'let q = 1/2/3',
    'static func / (l: T, r: T) -> T', 'let v = xs.map { $0 }/x/y', 'let r = / a/', 'let r = /a\n/ b',
    'let r = /a\n b/', 'let t = a/b"/', 'let d = x /y', 'let e = { a }/b/',
    'let f = showcase/b/c', 'let g = encase /b/c',
    'let h = retry /b/c', 'let i = xawait /b/c', 'let j = main /b/c', 'let k = $try /b/c',
    'let n = tryAgain /b/c',
])
def test_a_slash_in_any_other_position_is_division(code):
    """Follow-up item 13: after an identifier, a digit, ), ] or }, before a space or tab, or without a closing / on
    its line, a / is code (mutant: any / opens a literal)"""
    masked = _mask(code)
    assert masked[:masked.index('"')] == code[:code.index('"')] if '"' in code else masked == code


def test_a_bare_regex_literal_inside_a_hole():
    """Follow-up item 13: inside an interpolation hole a bare regex literal is a literal as well"""
    assert _mask('let s = "\\(f(/"a/))"\n') == 'let s = " (f(/  /))"\n'


# ---------- directives and comments ----------

def test_conditional_compilation_lines_are_code():
    code = "#if os(iOS)\nimport UIKit\n#elseif canImport(AppKit)\nimport AppKit\n#else\n#endif\n"
    assert _mask(code) == code


def test_strings_of_diagnostic_directives_are_masked():
    masked = _mask('#warning("do { this")\n#sourceLocation(file: "a{.swift", line: 1)\n')
    assert "{" not in masked and "#warning(" in masked and "#sourceLocation(file:" in masked


def test_nested_block_comments_and_backticks():
    masked = _mask("/* a /* b */ c */ let `class` = 1\n")
    assert masked.strip() == "let `class` = 1"


def test_comments_are_handed_over():
    comments = []
    code = "// swiftlint:disable identifier_name\nlet x = 1 // swift-format-ignore\n"
    mask_source(code, "swift", comments=comments)
    assert [code[a:b] for a, b in comments] == ["// swiftlint:disable identifier_name", "// swift-format-ignore"]


def test_comments_inside_holes_are_not_handed_over_twice():
    comments = []
    mask_source('let s = "\\(a /* c */)"\n', "swift", comments=comments)
    assert len(comments) <= 1


# ---------- linear time ----------


def _long_raw(n: int, escape: str) -> str:
    return "#" * (n // 2) + '"' + escape * (n // (2 * len(escape))) + '"' + "#" * (n // 2)


LARGE = {
    "holes-on-one-line": lambda n: 'let s = "' + "\\(a)" * (n // 4) + '"\n',
    "holes-in-holes": lambda n: 'let s = ' + '"\\(' * (n // 3),
    "closed-holes-in-holes": lambda n: 'let s = ' + '"\\(' * (n // 6) + ')"' * (n // 6) + "\n",
    "raw-hash-run": lambda n: "let s = " + "#" * n + '"x"#\n',
    "raw-hash-runs": lambda n: '##"a"#' * (n // 6),
    "regex-literals": lambda n: "#/a/#" * (n // 5),
    "unterminated-holes": lambda n: 'let s = "\\(f(\nx\n' * (n // 14),
    "lone-crs": lambda n: "// x\rlet y = 1" * (n // 14),
    "triple-holes": lambda n: 'let s = """\n' + "\\(x)\n" * (n // 5) + '"""\n',
    "comments-in-holes": lambda n: 'let s = "' + "\\(a /* x */)" * (n // 12) + '"\n',
    # A delimiter of n/2 # with n/2 escapes, at three times the size (the cost was the delimiter times the escapes)
    "raw-delimiter-with-backslashes": lambda n: _long_raw(3 * n, "\\\\a"),
    "raw-delimiter-with-quotes": lambda n: _long_raw(3 * n, '"a'),
    "raw-delimiter-with-backslashes-in-a-hole": lambda n: 'let s = "\\(' + _long_raw(3 * n, "\\\\a") + ')"\n',
    "nested-unclosed-holes-per-line": lambda n: ('let s = ' + '"\\(' * 64 + "\n") * (n // 200),
    # Follow-up item 13: bare regex literals, ones that never close on their one line, divisions
    "bare-regex-literals": lambda n: "f(/a/)" * (n // 6),
    # Every / opens a literal and none closes (each later / follows a space or is escaped): one line, no line break
    "bare-regex-unclosed-on-one-line": lambda n: "( /a" * (n // 4),
    "bare-regex-unclosed-with-escapes": lambda n: "( /a\\/" * (n // 6),
    "divisions": lambda n: "a/b/" * (n // 4),
    "bare-regex-in-holes": lambda n: 'let s = "' + "\\(f(/a/))" * (n // 11) + '"\n',
}


@pytest.mark.parametrize("kind", sorted(LARGE))
def test_swift_masking_is_linear(kind):
    """Four times the input takes at most eight times as long, the fastest of five runs each, with the baseline
    counted as at least 100 milliseconds"""
    small, large = _best(_mask, LARGE[kind](1 << 16)), _best(_mask, LARGE[kind](1 << 18))
    assert large < 8 * max(small, 0.1), f"{kind}: 64K took {small:.4f}s, 256K took {large:.4f}s"


def test_entries_masked_before_try_await_in_opened_a_literal_are_parsed_again(tmp_path):
    """Follow-up item 9: with the earlier rule the " inside try /a\"\"\"/ opened a string that hid the rest of the
    file, so an entry an earlier program wrote lacks g and Later, and is not reused"""
    import os

    from headrace import scanning
    from headrace.scanner import FileInfo
    (tmp_path / "Package.swift").write_text("", encoding="utf-8")
    source = tmp_path / "Sources" / "App" / "A.swift"
    source.parent.mkdir(parents=True)
    source.write_text('func f(s: String) throws -> Bool {\n    try /a"""/.wholeMatch(in: s) != nil\n}\n'
                      'func g() {}\nstruct Later {}\n', encoding="utf-8")
    past = time.time() - 3600
    os.utime(source, (past, past))
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        entry["functions"], entry["classes"] = ["f"], []
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        scanning.ProjectScanning(tmp_path, "swift", gitignore=None).project_map
        scanning.ProjectScanning(tmp_path, "swift", gitignore=None).scan_parallel()
    for project_map in (scanning.ProjectScanning(tmp_path, "swift", gitignore=None).project_map,
                        scanning.ProjectScanning(tmp_path, "swift", gitignore=None).scan_parallel()):
        entry = next(e for e in project_map["files"] if e["path"] == "Sources/App/A.swift")
        assert (entry["functions"], entry["classes"]) == (["f", "g"], ["Later"])
