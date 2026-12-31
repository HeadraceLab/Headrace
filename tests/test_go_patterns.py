"""Forbidden patterns for Go.

- custom patterns apply to Go files: matched line by line on the source with comments and the contents of string
  literals (interpreted and raw) masked, so a pattern finds code, not text about code; a pattern without languages
  applies to Go too, and languages accepts go (also in `headrace rules check`).
- A source file of a language the section does not cover lists "forbidden patterns (not checked for <language>)".
"""
import logging

import pytest

from headrace import Headrace
from headrace.checkers.patterns import PATTERN_LANGUAGES, ForbiddenPatternChecker
from headrace.cli_commands import lint_rules

NO_TESTS = "test_presence:\n  enabled: false\n"
NO_PANIC = ("forbidden_patterns:\n  custom:\n    - id: no-panic\n      regex: '\\bpanic\\('\n      languages: go\n"
            "      message: return an error instead\n" + NO_TESTS)
ANY_LANGUAGE = "forbidden_patterns:\n  custom:\n    - id: no-legacy\n      regex: 'legacyApi\\.'\n" + NO_TESTS


def _guard(tmp_path, rules):
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    (root / "go.mod").write_text("module example.com/demo\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return Headrace(str(root))


def _found(guard, rel, code):
    return [(v.line, v.message) for v in guard.check_new_code(rel, code).violations if v.type == "pattern"]


GO_CODE = (
    "package p\n"                     # 1
    "\n"                              # 2
    "// panic( in a comment\n"        # 3
    "/* panic(\n"                     # 4
    "   panic( */\n"                  # 5
    "func Run() {\n"                  # 6
    "\ts := \"panic(x)\"\n"           # 7
    "\tr := `\n"                      # 8
    "panic(y)\n"                      # 9
    "`\n"                             # 10
    "\tc := 'p'\n"                    # 11
    "\tpanic(s + r + string(c))\n"    # 12
    "}\n"                             # 13
)


def test_go_is_a_pattern_language():
    assert "go" in PATTERN_LANGUAGES
    assert ForbiddenPatternChecker.supports("go")


def test_custom_pattern_reports_go_code_line_by_line(tmp_path):
    guard = _guard(tmp_path, NO_PANIC)
    assert guard.language == "go"
    assert [item["languages"] for item in guard.config["forbidden_patterns"]["custom"]] == [["go"]]
    assert _found(guard, "p.go", GO_CODE) == [(12, "forbidden pattern 'no-panic': return an error instead")]


def test_check_file_applies_custom_patterns_to_go(tmp_path):
    guard = _guard(tmp_path, NO_PANIC)
    (guard.project_path / "p.go").write_text(GO_CODE, encoding="utf-8")
    result = guard.check_file("p.go")
    assert [(v.line, v.suggestion) for v in result.violations if v.type == "pattern"] == [(12, "remove or replace it")]
    assert not any(note.startswith("forbidden patterns") for note in result.skipped_checks)


def test_go_pattern_does_not_apply_to_other_languages(tmp_path):
    guard = _guard(tmp_path, NO_PANIC)
    assert _found(guard, "tool.py", "panic(x)\n") == []
    assert _found(guard, "web/a.js", "panic(x);\n") == []


def test_custom_pattern_without_languages_applies_to_go(tmp_path):
    guard = _guard(tmp_path, ANY_LANGUAGE)
    assert _found(guard, "p.go", "package p\n\nfunc Run() { legacyApi.Call() }\n") == [(3, "forbidden pattern 'no-legacy'")]
    assert _found(guard, "p.go", "package p\n\n// legacyApi.Call()\n") == []
    assert _found(guard, "tool.py", "legacyApi.call()\n") == [(1, "forbidden pattern 'no-legacy'")]


def test_pattern_limited_to_python_does_not_apply_to_go(tmp_path):
    rules = NO_PANIC.replace("languages: go", "languages: [python]")
    guard = _guard(tmp_path, rules)
    assert _found(guard, "p.go", GO_CODE) == []
    assert _found(guard, "tool.py", "panic(x)\n") == [(1, "forbidden pattern 'no-panic': return an error instead")]


def test_crlf_line_endings_keep_go_line_numbers(tmp_path):
    guard = _guard(tmp_path, NO_PANIC)
    code = GO_CODE.replace("\n", "\r\n")
    assert _found(guard, "p.go", code) == [(12, "forbidden pattern 'no-panic': return an error instead")]


def test_languages_go_is_accepted_without_a_warning(tmp_path, caplog):
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _guard(tmp_path, NO_PANIC.replace("languages: go", "languages: [go, python]"))
    assert guard.config["forbidden_patterns"]["custom"][0]["languages"] == ["go", "python"]
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING and "languages" in r.getMessage()]


def test_rules_check_accepts_languages_go(tmp_path):
    guard = _guard(tmp_path, NO_PANIC)
    findings = lint_rules(guard.project_path)
    assert not [f for f in findings if f["level"] != "info" and "languages" in f["message"]]


def test_unsupported_language_still_lists_the_check_as_skipped(tmp_path, fake_language):
    guard = _guard(tmp_path, NO_PANIC)
    other = Headrace(str(guard.project_path), language=fake_language)
    result = other.check_new_code("src/lib.zig", "fn main() void {}\n")
    assert f"forbidden patterns (not checked for {fake_language})" in result.skipped_checks
    assert "forbidden patterns (not checked for go)" not in guard.check_new_code("p.go", GO_CODE).skipped_checks


# ---------- dangerous_calls: the built-in Go list ----------

PRESET = "forbidden_patterns:\n  dangerous_calls: true\n" + NO_TESTS
SHELL_SUGGESTION = "pass the program and its arguments directly"
TEMPLATE_SUGGESTION = "let html/template escape the value, or sanitize it first"


def _dangerous(name):
    return f"forbidden pattern '{name}': dangerous call"


def _go(imports, body):
    return f"package p\n\nimport (\n{imports})\n\nfunc Run(s string) {{\n{body}}}\n"


EXEC = '\t"os/exec"\n'
HTML = '\t"html/template"\n'


@pytest.mark.parametrize("imports, body, line, name", [
    (EXEC, '\texec.Command("sh", "-c", s).Run()\n', 8, "exec.Command with a shell"),
    (EXEC, '\texec.Command("bash", "-c", s)\n', 8, "exec.Command with a shell"),
    (EXEC, '\texec.Command("/bin/sh", "-c", s)\n', 8, "exec.Command with a shell"),
    (EXEC, '\texec.Command(`zsh`, `-c`, s)\n', 8, "exec.Command with a shell"),
    (EXEC, '\texec.Command("cmd.exe", "/C", s)\n', 8, "exec.Command with a shell"),
    (EXEC, '\texec.Command("cmd", "/c", s)\n', 8, "exec.Command with a shell"),
    (EXEC, '\texec.Command("powershell", "-c", s)\n', 8, "exec.Command with a shell"),
    (EXEC, '\texec.CommandContext(ctx, "sh", "-c", s)\n', 8, "exec.CommandContext with a shell"),
    (EXEC, '\tcmd := exec.Command(\n\t\t"sh",\n\t\t"-c",\n\t\ts,\n\t)\n', 8, "exec.Command with a shell"),
    ('\te "os/exec"\n', '\te.Command("bash", "-c", s)\n', 8, "exec.Command with a shell"),
    ('\t"fmt"\n' + EXEC, '\tfmt.Println(s)\n\texec.Command("sh", "-c", s)\n', 10, "exec.Command with a shell"),
    (HTML, '\t_ = template.HTML(s)\n', 8, "template.HTML"),
    (HTML, '\t_ = template.JS(s)\n', 8, "template.JS"),
    (HTML, '\t_ = template.URL(s)\n', 8, "template.URL"),
    (HTML, '\t_ = template.HTMLAttr(s)\n', 8, "template.HTMLAttr"),
    (HTML, '\t_ = template.CSS(s)\n', 8, "template.CSS"),
    (HTML, '\t_ = template.Srcset(s)\n', 8, "template.Srcset"),
    (HTML, '\t_ = template.HTML("<b>" + s + "</b>")\n', 8, "template.HTML"),
    ('\tht "html/template"\n', '\t_ = ht.HTML(s)\n', 8, "template.HTML"),
])
def test_go_dangerous_calls_are_reported_with_their_line(tmp_path, imports, body, line, name):
    guard = _guard(tmp_path, PRESET)
    assert _found(guard, "p.go", _go(imports, body)) == [(line, _dangerous(name))]


def test_go_dangerous_calls_carry_a_safer_form(tmp_path):
    guard = _guard(tmp_path, PRESET)
    code = _go(EXEC + HTML, '\texec.Command("sh", "-c", s)\n\t_ = template.HTML(s)\n')
    violations = [v for v in guard.check_new_code("p.go", code).violations if v.type == "pattern"]
    assert [(v.line, v.suggestion, v.severity) for v in violations] == [
        (9, SHELL_SUGGESTION, "warning"), (10, TEMPLATE_SUGGESTION, "warning")]


@pytest.mark.parametrize("imports, body", [
    (EXEC, '\texec.Command("ls", "-l").Run()\n'),
    (EXEC, '\texec.Command("sh", "script.sh")\n'),
    (EXEC, '\texec.Command("git", "-c", "core.pager=cat", "log")\n'),
    (EXEC, '\texec.Command(shell, "-c", s)\n'),
    (EXEC, '\texec.Command("sh")\n'),
    (EXEC, '\texec.CommandContext(ctx, "ls", "-c")\n'),
    (EXEC, '\t// exec.Command("sh", "-c", s)\n'),
    (EXEC, '\tdoc := `exec.Command("sh", "-c", s)`\n'),
    (EXEC, '\tx.exec.Command("sh", "-c", s)\n'),
    ('\t"text/template"\n', '\t_ = template.HTML(s)\n'),
    (HTML, '\t_ = template.HTML("<br>")\n'),
    (HTML, '\t_ = template.HTMLEscapeString(s)\n'),
    (HTML, '\tt := template.New("x")\n\t_ = t\n'),
    ('\t"fmt"\n', '\texec.Command("sh", "-c", s)\n\t_ = template.HTML(s)\n'),
    ('\t_ "os/exec"\n', '\texec.Command("sh", "-c", s)\n'),
    ('\te "os/exec"\n', '\texec.Command("sh", "-c", s)\n'),
])
def test_go_calls_that_are_not_reported(tmp_path, imports, body):
    guard = _guard(tmp_path, PRESET)
    assert _found(guard, "p.go", _go(imports, body)) == []


def test_single_import_line_is_resolved(tmp_path):
    guard = _guard(tmp_path, PRESET)
    code = 'package p\n\nimport sh "os/exec"\n\nfunc Run(s string) { sh.Command("sh", "-c", s) }\n'
    assert _found(guard, "p.go", code) == [(5, _dangerous("exec.Command with a shell"))]


def test_dangerous_calls_and_custom_patterns_come_out_in_line_order(tmp_path):
    rules = PRESET.replace(NO_TESTS, "") + ("  custom:\n    - id: no-panic\n      regex: '\\bpanic\\('\n" + NO_TESTS)
    guard = _guard(tmp_path, rules)
    code = _go(EXEC, '\tpanic(s)\n\texec.Command("sh", "-c", s)\n\tpanic(s)\n')
    assert _found(guard, "p.go", code) == [(8, "forbidden pattern 'no-panic'"),
                                           (9, _dangerous("exec.Command with a shell")),
                                           (10, "forbidden pattern 'no-panic'")]


def test_go_dangerous_calls_are_off_without_the_preset(tmp_path):
    guard = _guard(tmp_path, ANY_LANGUAGE)
    assert _found(guard, "p.go", _go(EXEC, '\texec.Command("sh", "-c", s)\n')) == []


def test_a_dot_import_makes_the_names_bare(tmp_path):
    guard = _guard(tmp_path, PRESET)
    code = _go('\t. "os/exec"\n', '\tCommand("sh", "-c", s)\n\tx.Command("sh", "-c", s)\n')
    assert _found(guard, "p.go", code) == [(8, _dangerous("exec.Command with a shell"))]


# ---------- The documents ----------

def _doc(name):
    from pathlib import Path
    return (Path(__file__).resolve().parents[1] / name).read_text(encoding="utf-8")


def test_config_section_11_gives_go():
    config = _doc("CONFIG.md")
    block = config[config.index("## 11. Forbidden patterns"):config.index("## 12. ")]
    assert "It covers Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R files" in block
    assert "| `languages` | `python`, `javascript`, `typescript`, `go`, `java`, `kotlin`, `rust`, `php`, `csharp`, `swift`, `cpp`, `r`, or a list of them |" in block
    assert "- `exec.Command` and `exec.CommandContext` of `os/exec` whose program is a shell" in block
    assert "`template.HTML`, `template.JS`, `template.URL`, `template.HTMLAttr`, `template.CSS`, and `template.Srcset`" in block
    assert f"`{_dangerous('exec.Command with a shell')}`" in block
    assert f'"{SHELL_SUGGESTION}"' in block and f'"{TEMPLATE_SUGGESTION}"' in block


def test_readme_forbidden_patterns_row_applies_to_go():
    row = next(line for line in _doc("docs/GUIDE.md").splitlines() if line.startswith("| Forbidden patterns |"))
    assert "in Go `exec.Command` and `exec.CommandContext` that run a shell with `-c`" in row
    assert row.rstrip().endswith("| Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R |")


# ---------- Linear time on crafted input ----------

def _fastest(code, runs=3):
    import time
    checker = ForbiddenPatternChecker({"dangerous_calls": True})
    best = None
    for _ in range(runs):
        started = time.perf_counter()
        found = checker.check(code, "go", file_path="p.go")
        took = time.perf_counter() - started
        best = took if best is None else min(best, took)
    return best, found


@pytest.mark.parametrize("shape, reported", [
    # Nested calls: every call's arguments span the calls inside it; no argument is a shell literal
    (("exec.Command(" * 300 + ")" * 300 + "\n") * 60, 0),
    # Calls that never close
    ("exec.Command(\"sh\", " * 4000 + "\n", 0),
    # Nested calls that each mark a non-literal value as safe: all 300 per line are reported
    (("template.HTML(" * 300 + "s" + ")" * 300 + "\n") * 60, 18000),
])
def test_go_dangerous_calls_take_linear_time(shape, reported):
    """A regression guard rather than a red-first case: it was green before the Go dangerous calls existed (the
    check found nothing and took no time), and it failed only against an unmerged draft that scanned from each call
    to its closing parenthesis (1.1 s and 4.0 s for these shapes). The number of reported calls makes it exercise
    the detection, so a check that skipped large input could not pass it by doing nothing."""
    code = 'package p\n\nimport (\n\t"html/template"\n\t"os/exec"\n)\n\nvar x = ' + shape
    took, found = _fastest(code)
    assert len(found) == reported
    assert took < 1.0, f"{took:.2f}s for {len(code) // 1024} KB"


# ---------- Package-level calls ----------

def test_package_level_calls_are_reported(tmp_path):
    """A call outside every function body (a package-level var initializer) is a call like any other"""
    guard = _guard(tmp_path, PRESET)
    code = ('package p\n\nimport (\n\t"html/template"\n\t"os/exec"\n)\n\n'
            'var cmd = exec.Command("sh", "-c", "ls")\n\n'
            'var safe = exec.Command("ls", "-l")\n\n'
            'var title = template.HTML(os.Getenv("TITLE"))\n\n'
            'var (\n\tlisting = exec.CommandContext(ctx, "bash", "-c", script)\n\tconstant = template.HTML("<br>")\n)\n')
    assert _found(guard, "p.go", code) == [(8, _dangerous("exec.Command with a shell")),
                                           (12, _dangerous("template.HTML")),
                                           (15, _dangerous("exec.CommandContext with a shell"))]
