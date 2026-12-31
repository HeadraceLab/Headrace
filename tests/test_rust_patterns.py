"""Forbidden patterns for Rust.

- custom patterns apply to Rust files: matched line by line on the masked source (comments, doc comments and the
  contents of string, raw-string, byte-string and char literals blanked, see source_masking), so a pattern finds
  code, not text about code; a pattern without languages applies to Rust too, and languages accepts rust (also in
  `headrace rules check`).
- dangerous_calls: true reports a std::process::Command (or tokio's, async-std's, smol's or async-process's) whose
  program is a shell (sh, bash, cmd and the other shells of the Go list) and whose first argument is -c, /c or /C,
  given by .arg(...) or as the first element of .args([...]) (also &[...] and vec![...]), in the call chain on
  Command::new(...) or, for a `let` binding, in the first .arg / .args call on that name; and libc::system. The name
  Command counts only where the file's use declarations bind it to one of those types (an alias, a group, a glob
  unless the file declares a type Command), or through a bound process module, or written out in full, so clap's
  Command and a local type of that name are not reported. Each is reported as "forbidden pattern '<name>': dangerous
  call" with a safer form.
- No JS/TS rule reads a Rust file.
"""
import logging
import time

import pytest

from headrace import Headrace
from headrace.checkers.patterns import PATTERN_LANGUAGES, ForbiddenPatternChecker
from headrace.cli_commands import lint_rules

NO_TESTS = "test_presence:\n  enabled: false\n"
NO_UNSAFE = ("forbidden_patterns:\n  custom:\n    - id: no-unsafe\n      regex: '\\bunsafe\\b'\n      languages: rust\n"
             "      message: keep unsafe code in the sys crate\n" + NO_TESTS)
ANY_LANGUAGE = "forbidden_patterns:\n  custom:\n    - id: no-legacy\n      regex: 'legacy_api'\n" + NO_TESTS
PRESET = "forbidden_patterns:\n  dangerous_calls: true\n" + NO_TESTS
SHELL = "forbidden pattern 'Command with a shell': dangerous call"
SYSTEM = "forbidden pattern 'libc::system': dangerous call"
SHELL_SUGGESTION = "pass the program and its arguments directly"
SYSTEM_SUGGESTION = "use std::process::Command"


def _guard(tmp_path, rules):
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    (root / "Cargo.toml").write_text('[package]\nname = "demo"\n', encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return Headrace(str(root))


def _found(guard, rel, code):
    return [(v.line, v.message) for v in guard.check_new_code(rel, code).violations if v.type == "pattern"]


def _calls(code):
    return [(v.line, v.message) for v in ForbiddenPatternChecker({"dangerous_calls": True}).check(code, "rust")]


RUST_CODE = (
    "// unsafe in a comment\n"                      # 1
    "/* unsafe /* nested\n"                         # 2
    "   unsafe */ unsafe */\n"                      # 3
    "/// unsafe in a doc comment\n"                 # 4
    "fn run() {\n"                                  # 5
    "    let s = \"unsafe\";\n"                     # 6
    "    let r = r#\"unsafe \" unsafe\"#;\n"        # 7
    "    let c = 'u';\n"                            # 8
    "    unsafe { libc::getpid() };\n"              # 9
    "}\n"                                           # 10
)


# ---------- custom patterns ----------

def test_rust_is_a_pattern_language():
    assert "rust" in PATTERN_LANGUAGES
    assert ForbiddenPatternChecker.supports("rust")


def test_custom_pattern_reports_rust_code_line_by_line(tmp_path):
    guard = _guard(tmp_path, NO_UNSAFE)
    assert guard.language == "rust"
    assert [item["languages"] for item in guard.config["forbidden_patterns"]["custom"]] == [["rust"]]
    assert _found(guard, "src/lib.rs", RUST_CODE) == [(9, "forbidden pattern 'no-unsafe': keep unsafe code in the "
                                                          "sys crate")]


def test_check_file_applies_custom_patterns_to_rust(tmp_path):
    guard = _guard(tmp_path, NO_UNSAFE)
    (guard.project_path / "src").mkdir()
    (guard.project_path / "src" / "lib.rs").write_text(RUST_CODE, encoding="utf-8")
    assert [(v.line, v.type) for v in guard.check_file("src/lib.rs").violations if v.type == "pattern"] == [
        (9, "pattern")]


def test_rust_pattern_does_not_apply_to_other_languages(tmp_path):
    guard = _guard(tmp_path, NO_UNSAFE)
    assert _found(guard, "tools/gen.py", "unsafe = True\n") == []


def test_custom_pattern_without_languages_applies_to_rust(tmp_path):
    guard = _guard(tmp_path, ANY_LANGUAGE)
    assert _found(guard, "src/lib.rs", "fn f() {\n    legacy_api();\n}\n") == [(2, "forbidden pattern 'no-legacy'")]


def test_pattern_limited_to_python_does_not_apply_to_rust(tmp_path):
    guard = _guard(tmp_path, NO_UNSAFE.replace("languages: rust", "languages: python"))
    assert _found(guard, "src/lib.rs", RUST_CODE) == []


def test_crlf_and_lone_cr_line_endings_keep_rust_line_numbers(tmp_path):
    guard = _guard(tmp_path, NO_UNSAFE)
    assert [line for line, _ in _found(guard, "src/lib.rs", RUST_CODE.replace("\n", "\r\n"))] == [9]
    assert [line for line, _ in _found(guard, "src/lib.rs", RUST_CODE.replace("\n", "\r"))] == [9]


def test_languages_rust_is_accepted_without_a_warning(tmp_path, caplog):
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _guard(tmp_path, NO_UNSAFE.replace("languages: rust", "languages: [rust, python]"))
    assert guard.config["forbidden_patterns"]["custom"][0]["languages"] == ["rust", "python"]
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING and "languages" in r.getMessage()]


def test_rules_check_accepts_languages_rust(tmp_path):
    guard = _guard(tmp_path, NO_UNSAFE)
    findings = lint_rules(guard.project_path)
    assert not [f for f in findings if f["level"] != "info" and "languages" in f["message"]]


def test_a_rust_file_lists_no_forbidden_patterns_note(tmp_path):
    guard = _guard(tmp_path, NO_UNSAFE)
    assert not any(n.startswith("forbidden patterns") for n in guard.check_new_code("src/lib.rs", RUST_CODE)
                   .skipped_checks)


def test_no_js_rule_reads_a_rust_file(tmp_path):
    guard = _guard(tmp_path, PRESET)
    code = "fn f() {\n    eval(\"x\");\n    setTimeout(\"y\", 1);\n    let f = new Function(\"z\");\n}\n"
    assert _found(guard, "src/lib.rs", code) == []


# ---------- dangerous calls: Command with a shell ----------

STD = "use std::process::Command;\n\n"


@pytest.mark.parametrize("code, line", [
    (STD + "fn f(c: &str) {\n    Command::new(\"sh\").arg(\"-c\").arg(c).status();\n}\n", 4),
    (STD + "fn f(c: &str) {\n    Command::new(\"bash\").args([\"-c\", c]).status();\n}\n", 4),
    (STD + "fn f(c: &str) {\n    Command::new(\"sh\").args(&[\"-c\", c]).output();\n}\n", 4),
    (STD + "fn f(c: &str) {\n    Command::new(\"cmd\").args(vec![\"/C\", c]).spawn();\n}\n", 4),
    (STD + "fn f(c: &str) {\n    Command::new(\"cmd.exe\").args(&vec![\"/c\", c]).spawn();\n}\n", 4),
    (STD + "fn f(c: &str) {\n    Command::new(r\"sh\").arg(r#\"-c\"#).arg(c);\n}\n", 4),
    # The chain may set other things first, across lines
    (STD + "fn f(c: &str, d: &str) {\n    let out = Command::new(\"sh\")\n        .current_dir(d)\n"
           "        .env(\"A\", \"1\")\n        .arg(\"-c\")\n        .arg(c)\n        .output();\n}\n", 4),
    # A let binding and a later call on it
    (STD + "fn f(c: &str) {\n    let mut cmd = Command::new(\"sh\");\n    cmd.arg(\"-c\").arg(c);\n}\n", 4),
    # The call may sit in a block inside the one that holds the binding
    (STD + "fn f(c: &str, x: bool) {\n    let mut cmd = Command::new(\"sh\");\n    if x {\n        cmd.arg(\"-c\");\n"
           "    }\n}\n", 4),
    # A let of the same name inside a nested block (a block, a closure body, a match arm) that closed before the call
    # shadows the binding in that block only
    (STD + "fn f() {\n    let mut c = Command::new(\"sh\");\n    {\n        let c = 5;\n    }\n    c.arg(\"-c\");\n}\n", 4),
    (STD + "fn f() {\n    let mut c = Command::new(\"sh\");\n    let g = |x: u8| { let c = x; c };\n"
           "    c.arg(\"-c\");\n}\n", 4),
    (STD + "fn f() {\n    let mut c = Command::new(\"sh\");\n    match 1 {\n        _ => { let c = 2; }\n    }\n"
           "    c.arg(\"-c\");\n}\n", 4),
    # The calls on the inner binding are its own; the first call on the outer one counts
    (STD + "fn f() {\n    let mut c = Command::new(\"sh\");\n    {\n        let c = Command::new(\"ls\");\n"
           "        c.arg(\"x\");\n    }\n    c.arg(\"-c\");\n}\n", 4),
    ("fn f(c: &str) {\n    std::process::Command::new(\"sh\").arg(\"-c\").arg(c);\n}\n", 2),
    ("fn f(c: &str) {\n    ::std::process::Command::new(\"sh\").arg(\"-c\").arg(c);\n}\n", 2),
    ("fn f(c: &str) {\n    tokio::process::Command::new(\"sh\").arg(\"-c\").arg(c);\n}\n", 2),
    ("use std::process;\n\nfn f(c: &str) {\n    process::Command::new(\"sh\").arg(\"-c\").arg(c);\n}\n", 4),
    ("use tokio::process as proc;\n\nfn f(c: &str) {\n    proc::Command::new(\"sh\").arg(\"-c\").arg(c);\n}\n", 4),
    ("use std::process::Command as Cmd;\n\nfn f(c: &str) {\n    Cmd::new(\"sh\").arg(\"-c\").arg(c);\n}\n", 4),
    ("use std::process::{Command, Stdio};\n\nfn f(c: &str) {\n    Command::new(\"sh\").arg(\"-c\").arg(c);\n}\n", 4),
    ("use std::{io, process::{self, Command}};\n\nfn f(c: &str) {\n    Command::new(\"sh\").arg(\"-c\");\n}\n", 4),
    ("use std::process::*;\n\nfn f(c: &str) {\n    Command::new(\"sh\").arg(\"-c\").arg(c);\n}\n", 4),
    ("use std::process::{self, Stdio};\n\nfn f(c: &str) {\n    process::Command::new(\"sh\").arg(\"-c\");\n}\n", 4),
    ("use ::std::process::Command;\n\nfn f(c: &str) {\n    Command::new(\"sh\").arg(\"-c\").arg(c);\n}\n", 4),
    ("use async_process::Command;\n\nfn f(c: &str) {\n    Command::new(\"sh\").arg(\"-c\").arg(c);\n}\n", 4),
])
def test_a_command_with_a_shell_is_reported_at_its_line(tmp_path, code, line):
    assert _calls(code) == [(line, SHELL)]
    guard = _guard(tmp_path, PRESET)
    result = guard.check_new_code("src/lib.rs", code)
    assert [(v.line, v.message, v.suggestion) for v in result.violations if v.type == "pattern"] == [
        (line, SHELL, SHELL_SUGGESTION)]


@pytest.mark.parametrize("code", [
    STD + "fn f() {\n    Command::new(\"sh\").arg(\"script.sh\").status();\n}\n",
    STD + "fn f() {\n    Command::new(\"sh\").arg(\"script.sh\").arg(\"-c\").status();\n}\n",
    STD + "fn f() {\n    Command::new(\"ls\").arg(\"-c\").status();\n}\n",
    STD + "fn f() {\n    Command::new(\"sh\").status();\n}\n",
    STD + "fn f(flag: &str) {\n    Command::new(\"sh\").arg(flag).status();\n}\n",
    STD + "fn f(p: &str) {\n    Command::new(p).arg(\"-c\").status();\n}\n",
    STD + "fn f() {\n    Command::new(\"sh\").args([\"script.sh\", \"-c\"]).status();\n}\n",
    STD + "fn f() {\n    let mut cmd = Command::new(\"sh\");\n    cmd.arg(\"script.sh\");\n    cmd.arg(\"-c\");\n}\n",
    # clap's Command builds a command line parser
    "use clap::Command;\n\nfn cli() {\n    Command::new(\"sh\").arg(\"-c\");\n}\n",
    # No use binds Command: a type of the crate's own
    "fn f() {\n    Command::new(\"sh\").arg(\"-c\");\n}\n",
    "use crate::shell::Command;\n\nfn f() {\n    Command::new(\"sh\").arg(\"-c\");\n}\n",
    # A glob import is shadowed by a type of that name the file declares
    "use std::process::*;\n\nstruct Command;\nfn f() {\n    Command::new(\"sh\").arg(\"-c\");\n}\n",
    # process:: without a use of std::process is a module of the crate's own
    "fn f() {\n    process::Command::new(\"sh\").arg(\"-c\");\n}\n",
    "fn f() {\n    my::std::process::Command::new(\"sh\").arg(\"-c\");\n}\n",
    # The calls on a name before its binding belong to an earlier value
    STD + "fn f() {\n    let cmd = Command::new(\"ls\");\n    cmd.arg(\"-c\");\n    let cmd = Command::new(\"sh\");\n"
          "    cmd.arg(\"x\");\n}\n",
    # A later binding of the same name shadows the shell Command: its calls are not the shell's
    STD + "fn f() {\n    let c = Command::new(\"sh\");\n    drop(c);\n    let c = Command::new(\"ls\");\n"
          "    c.arg(\"-c\");\n}\n",
    # A call inside the nested block after a let of the same name there is the inner binding's
    STD + "fn f() {\n    let c = Command::new(\"sh\");\n    {\n        let c = Command::new(\"ls\");\n"
          "        c.arg(\"-c\");\n    }\n}\n",
    # The calls on that name in another function belong to another value
    STD + "fn shell() -> Command {\n    let cmd = Command::new(\"sh\");\n    cmd\n}\n"
          "fn list() {\n    let mut cmd = Command::new(\"ls\");\n    cmd.arg(\"-c\");\n}\n",
    STD + "fn shell() -> Command {\n    let cmd = Command::new(\"sh\");\n    cmd\n}\n"
          "fn list(cmd: &mut Command) {\n    cmd.arg(\"-c\");\n}\n",
    # A binding of what the chain returns is no Command
    STD + "fn f() {\n    let child = Command::new(\"sh\").spawn()?;\n    child.arg(\"-c\");\n}\n",
    # Comments and strings
    STD + "// Command::new(\"sh\").arg(\"-c\")\n/* std::process::Command::new(\"sh\").arg(\"-c\") */\n"
          "const S: &str = \"std::process::Command::new(\\\"sh\\\").arg(\\\"-c\\\")\";\n",
])
def test_these_commands_are_not_reported(code):
    assert _calls(code) == []


# ---------- dangerous calls: libc::system ----------

@pytest.mark.parametrize("code, line", [
    ("fn f(c: *const i8) {\n    unsafe { libc::system(c) };\n}\n", 2),
    ("fn f(c: *const i8) {\n    unsafe { ::libc::system(c) };\n}\n", 2),
    ("use libc::system;\n\nfn f(c: *const i8) {\n    unsafe { system(c) };\n}\n", 4),
    ("use libc::{getpid, system as run_shell};\n\nfn f(c: *const i8) {\n    unsafe { run_shell(c) };\n}\n", 4),
    ("use libc::*;\n\nfn f(c: *const i8) {\n    unsafe { system(c) };\n}\n", 4),
])
def test_libc_system_is_reported(tmp_path, code, line):
    assert _calls(code) == [(line, SYSTEM)]
    guard = _guard(tmp_path, PRESET)
    assert [(v.line, v.suggestion) for v in guard.check_new_code("src/lib.rs", code).violations
            if v.type == "pattern"] == [(line, SYSTEM_SUGGESTION)]


@pytest.mark.parametrize("code", [
    "fn f() {\n    system(c);\n}\n",
    "fn f() {\n    libc::systemd(c);\n    my_libc::system(c);\n    nix::libc::system_x(c);\n}\n",
    "// libc::system(c)\nconst S: &str = \"libc::system(c)\";\n",
    "use libc::getpid;\n\nfn f() {\n    system(c);\n}\n",
    "use libc::*;\n\nfn system(c: u8) {}\nfn f() {\n    system(c);\n}\n",
])
def test_these_system_calls_are_not_reported(code):
    assert _calls(code) == []


def test_dangerous_calls_and_custom_patterns_come_out_in_line_order(tmp_path):
    rules = ("forbidden_patterns:\n  dangerous_calls: true\n  custom:\n    - id: no-unsafe\n      regex: "
             "'\\bunsafe\\b'\n" + NO_TESTS)
    guard = _guard(tmp_path, rules)
    code = ("fn f(c: *const i8) {\n    unsafe { libc::system(c) };\n    std::process::Command::new(\"sh\")"
            ".arg(\"-c\");\n}\n")
    assert _found(guard, "src/lib.rs", code) == [(2, SYSTEM), (2, "forbidden pattern 'no-unsafe'"), (3, SHELL)]


def test_rust_dangerous_calls_are_off_without_the_preset(tmp_path):
    guard = _guard(tmp_path, NO_TESTS)
    assert _found(guard, "src/lib.rs", "fn f() {\n    unsafe { libc::system(c) };\n}\n") == []


# ---------- Linear time on crafted input ----------

def _fastest(code, runs=3):
    checker = ForbiddenPatternChecker({"dangerous_calls": True})
    best = found = None
    for _ in range(runs):
        started = time.perf_counter()
        found = checker.check(code, "rust")
        took = time.perf_counter() - started
        best = took if best is None else min(best, took)
    return best, found


@pytest.mark.parametrize("shape, reported", [
    # Calls that never close
    ("Command::new(\"sh\", " * 4000 + "\n", 0),
    # Nested calls: every call's arguments span the calls inside it
    (("Command::new(" * 300 + ")" * 300 + "\n") * 40, 0),
    # Many bindings of a shell command, each with its own -c call: all are reported
    ("".join(f"let c{i} = Command::new(\"sh\");\nc{i}.arg(\"-c\");\n" for i in range(3000)), 3000),
    # Many bindings of one name and one call at the end
    ("let c = Command::new(\"sh\");\n" * 3000 + "c.arg(\"x\");\n", 0),
])
def test_rust_dangerous_calls_take_linear_time(shape, reported):
    code = "use std::process::Command;\n\nfn f() {\n" + shape + "}\n"
    took, found = _fastest(code)
    assert len(found) == reported
    assert took < 1.0, f"{took:.2f}s for {len(code) // 1024} KB"
