"""Forbidden patterns for C#.

- custom patterns apply to C# files: matched line by line on the masked source (comments, the contents of regular,
  verbatim, raw and interpolated strings and their holes, and char literals blanked; preprocessor directives blanked
  after their name, see source_masking), so a pattern finds code, not text about code; a pattern without languages
  applies to C# too, and languages accepts csharp (also in `headrace rules check`).
- dangerous_calls: true reports, each as "forbidden pattern '<name>': dangerous call" with a safer form:
  - Process.Start with a shell: Process.Start(<shell>, <arguments>) and new ProcessStartInfo(<shell>, <arguments>), or
    a ProcessStartInfo whose object initializer sets FileName to a shell and Arguments, where the shell is a string
    literal cmd, cmd.exe, sh, bash, /bin/sh or /bin/bash (cmd in any case) and the arguments start with a literal
    /c, /C or -c (pwsh and powershell -Command are no shells here); the named arguments fileName: and arguments:
    bind by name in any order; comments between the arguments are left out; FileName and Arguments set in separate
    statements are not followed.
  - BinaryFormatter.Deserialize: every construction of a BinaryFormatter, and .Deserialize( in a file that
    constructs one, named by the construction last before it, unless the file declares the receiver with types other
    than BinaryFormatter and IFormatter only.
  - Assembly.Load, Assembly.LoadFrom, Assembly.LoadFile, Assembly.UnsafeLoadFrom and Assembly.LoadWithPartialName.
  - CSharpScript.EvaluateAsync, CSharpScript.RunAsync and CSharpScript.Create (type arguments allowed).
  - SqlCommand with concatenated text: new SqlCommand(<text>, ...) and CommandText = <text> (an assignment, or a
    member of an object initializer), where the text is a + concatenation with an operand that is no literal, or an
    interpolated string with a hole; CommandText += <text> unless the text is constant (a lone value included); CommandText only in a file whose usings bind System.Data.SqlClient,
    Microsoft.Data.SqlClient or System.Data.Common, or that constructs a SqlCommand.
- A class is dangerous through its namespace and the file's usings (the JVM model): its qualified name (with
  global:: or not) anywhere; its simple name where a using of its namespace (global or not) or a namespace the file
  is declared in binds it and neither a type of that name the file declares nor an alias of that name hides it; an
  alias of the class or of its namespace; using static of the class binds its methods bare. Declarations of a
  method of the same name, member accesses on other receivers (Foo.Process.Start) and anything inside nameof(...)
  are no calls. The global usings of the file's project count as its own usings: the global using directives of
  the C# files of the scan results in the same project (CsharpProjectIndex.project_of; without a project model,
  every file of the scan results) and the project's global_usings in the scan results' csharp_projects.
"""
import logging
import time

import pytest

from headrace import Headrace
from headrace.checkers.patterns import PATTERN_LANGUAGES, ForbiddenPatternChecker
from headrace.cli_commands import lint_rules
from _timing import fastest_and_result

NO_TESTS = "test_presence:\n  enabled: false\n"
NO_CONSOLE = ("forbidden_patterns:\n  custom:\n    - id: no-console\n      regex: 'Console\\.WriteLine'\n"
              "      languages: csharp\n      message: use the logger\n" + NO_TESTS)
ANY_LANGUAGE = "forbidden_patterns:\n  custom:\n    - id: no-legacy\n      regex: 'LegacyApi'\n" + NO_TESTS
PRESET = "forbidden_patterns:\n  dangerous_calls: true\n" + NO_TESTS
CSPROJ = '<Project Sdk="Microsoft.NET.Sdk" />\n'

SHELL = "pass the program and its arguments without a shell, through ProcessStartInfo.ArgumentList, and validate " \
        "every argument"
FORMATTER = "use System.Text.Json or another format without type information"
ASSEMBLY = "load only assemblies from a fixed, verified location"
SCRIPT = "remove the dynamic code; use a data format or a dispatch table"
SQL = "use parameters"

DIAGNOSTICS = "using System.Diagnostics;\n"
BINARY = "using System.Runtime.Serialization.Formatters.Binary;\n"
REFLECTION = "using System.Reflection;\n"
SCRIPTING = "using Microsoft.CodeAnalysis.CSharp.Scripting;\n"
SQLCLIENT = "using Microsoft.Data.SqlClient;\n"


def _message(name):
    return f"forbidden pattern '{name}': dangerous call"


def _guard(tmp_path, rules):
    root = tmp_path / "proj"
    root.mkdir(parents=True)
    (root / "App.csproj").write_text(CSPROJ, encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return Headrace(str(root))


def _found(guard, rel, code):
    return [(v.line, v.message) for v in guard.check_new_code(rel, code).violations if v.type == "pattern"]


def _calls(code):
    return [(v.line, v.message) for v in ForbiddenPatternChecker({"dangerous_calls": True}).check(code, "csharp")]


def _names(code):
    return [message.split("'")[1] for _, message in _calls(code)]


def _in_method(usings, body):
    """A file with the usings and a method whose body is body (its first line is the number of using lines + 7)"""
    return usings + "namespace App;\nclass C\n{\n    void M()\n    {\n        " + body + "\n    }\n}\n"


# ---------- 1. Custom patterns ----------

def test_csharp_is_a_pattern_language():
    assert "csharp" in PATTERN_LANGUAGES
    assert ForbiddenPatternChecker.supports("csharp")


def test_custom_pattern_reports_csharp_code_line_by_line(tmp_path):
    guard = _guard(tmp_path, NO_CONSOLE)
    code = ('class C\n{\n    // Console.WriteLine in a comment\n    void M() { var s = "Console.WriteLine"; }\n'
            '    void N() { Console.WriteLine(s); }\n    string T => $"{Console.WriteLine}";\n}\n')
    result = guard.check_new_code("src/C.cs", code)
    # line 6: the code of a hole is code (answer 5 of 2026-12-12)
    assert [(v.line, v.message, v.suggestion) for v in result.violations if v.type == "pattern"] == [
        (5, "forbidden pattern 'no-console': use the logger", "remove or replace it"),
        (6, "forbidden pattern 'no-console': use the logger", "remove or replace it")]


def test_check_file_applies_custom_patterns_to_csharp(tmp_path):
    guard = _guard(tmp_path, NO_CONSOLE)
    (guard.project_path / "src").mkdir()
    (guard.project_path / "src" / "C.cs").write_text("class C { void M() { Console.WriteLine(1); } }\n",
                                                     encoding="utf-8")
    assert [(v.line, v.type) for v in guard.check_file("src/C.cs").violations if v.type == "pattern"] == [
        (1, "pattern")]


def test_a_csharp_pattern_does_not_apply_to_other_languages(tmp_path):
    guard = _guard(tmp_path, NO_CONSOLE)
    assert _found(guard, "tools/a.py", "Console.WriteLine(1)\n") == []


def test_custom_pattern_without_languages_applies_to_csharp(tmp_path):
    """The widening: a custom pattern without languages now applies to .cs files too"""
    guard = _guard(tmp_path, ANY_LANGUAGE)
    assert _found(guard, "src/C.cs", "class C { void M() { LegacyApi.Call(); } }\n") == [
        (1, "forbidden pattern 'no-legacy'")]


def test_pattern_limited_to_python_does_not_apply_to_csharp(tmp_path):
    rules = ("forbidden_patterns:\n  custom:\n    - id: py-only\n      regex: 'LegacyApi'\n      languages: python\n"
             + NO_TESTS)
    assert _found(_guard(tmp_path, rules), "src/C.cs", "class C { void M() { LegacyApi.Call(); } }\n") == []


@pytest.mark.parametrize("newline", ["\r\n", "\r"])
def test_crlf_and_lone_cr_line_endings_keep_csharp_line_numbers(tmp_path, newline):
    guard = _guard(tmp_path, NO_CONSOLE)
    code = newline.join(["class C", "{", "    // x", "    void M() { Console.WriteLine(1); }", "}", ""])
    assert _found(guard, "src/C.cs", code) == [(4, "forbidden pattern 'no-console': use the logger")]


def test_languages_csharp_is_accepted_without_a_warning(tmp_path, caplog):
    with caplog.at_level("WARNING", logger="headrace"):
        guard = _guard(tmp_path, NO_CONSOLE.replace("languages: csharp", "languages: [csharp, python]"))
    assert guard.config["forbidden_patterns"]["custom"][0]["languages"] == ["csharp", "python"]
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING and "languages" in r.getMessage()]


def test_rules_check_accepts_languages_csharp(tmp_path):
    guard = _guard(tmp_path, NO_CONSOLE)
    findings = lint_rules(guard.project_path)
    assert not [f for f in findings if f["level"] != "info" and "languages" in f["message"]]


def test_a_csharp_file_lists_no_forbidden_patterns_note(tmp_path):
    guard = _guard(tmp_path, PRESET)
    notes = guard.check_new_code("src/C.cs", "class C { }\n").skipped_checks
    assert not any(note.startswith("forbidden patterns") for note in notes)


def test_preprocessor_text_is_no_code(tmp_path):
    guard = _guard(tmp_path, NO_CONSOLE)
    code = "#region Console.WriteLine\n#error Console.WriteLine\nclass C { }\n#endregion\n"
    assert _found(guard, "src/C.cs", code) == []


# ---------- 6. The global usings of the project ----------

GLOBALS = "global using System.Reflection;\nglobal using static System.Diagnostics.Process;\n"
LOADER = "namespace App;\nclass Loader\n{\n    void M()\n    {\n        Assembly.Load(name);\n        Start(\"cmd\", \"/c x\");\n    }\n}\n"


def test_a_global_using_of_another_file_binds_the_names(tmp_path):
    """serilog's GlobalUsings.cs holds global using System.Reflection; and KeyValuePairSettings.cs calls
    Assembly.Load. Mutant: reading only the file's own usings misses both calls"""
    guard = _guard(tmp_path, PRESET)
    (guard.project_path / "src").mkdir()
    (guard.project_path / "src" / "GlobalUsings.cs").write_text(GLOBALS, encoding="utf-8")
    (guard.project_path / "src" / "Loader.cs").write_text(LOADER, encoding="utf-8")
    guard = Headrace(str(guard.project_path))
    expected = [(6, _message("Assembly.Load")), (7, _message("Process.Start with a shell"))]
    assert [(v.line, v.message) for v in guard.check_file("src/Loader.cs").violations if v.type == "pattern"] == \
        expected
    assert _found(guard, "src/Loader.cs", LOADER) == expected
    # Without the scan results the file's own usings are all there is
    assert _calls(LOADER) == []


def _project_map(model=None):
    files = [{"path": "src/A/GlobalUsings.cs", "language": "csharp",
              "imports": ["global:System.Reflection", "global:static:System.Diagnostics.Process"]},
             {"path": "src/A/Loader.cs", "language": "csharp", "imports": []},
             {"path": "src/B/Loader.cs", "language": "csharp", "imports": []}]
    project_map = {"files": files, "imports": {f["path"]: f["imports"] for f in files}}
    if model is not None:
        project_map["csharp_projects"] = model
    return project_map


def _checked(project_map, path):
    checker = ForbiddenPatternChecker({"dangerous_calls": True})
    return [v.message.split("'")[1] for v in checker.check(LOADER, "csharp", file_path=path, project_map=project_map)]


def test_the_global_usings_of_one_project_do_not_reach_another():
    model = {"projects": {"src/A": {"name": "A", "references": [], "test": False, "global_usings": []},
                          "src/B": {"name": "B", "references": ["src/A"], "test": False, "global_usings": []}},
             "files": {"src/A/GlobalUsings.cs": "src/A", "src/A/Loader.cs": "src/A", "src/B/Loader.cs": "src/B"}}
    assert _checked(_project_map(model), "src/A/Loader.cs") == ["Assembly.Load", "Process.Start with a shell"]
    assert _checked(_project_map(model), "src/B/Loader.cs") == []
    # Without a model every file of the scan results is one project
    assert _checked(_project_map(), "src/B/Loader.cs") == ["Assembly.Load", "Process.Start with a shell"]


def test_the_global_usings_of_the_project_model_bind_the_names():
    """The project file's <Using Include> items, as the project index records them"""
    model = {"projects": {"src/B": {"name": "B", "references": [], "test": False,
                                    "global_usings": ["System.Reflection", "static:System.Diagnostics.Process"]}},
             "files": {"src/B/Loader.cs": "src/B"}}
    project_map = {"files": [{"path": "src/B/Loader.cs", "language": "csharp", "imports": []}],
                   "csharp_projects": model}
    assert _checked(project_map, "src/B/Loader.cs") == ["Assembly.Load", "Process.Start with a shell"]


def test_the_global_usings_are_gathered_once_per_scan_result():
    """Checking many files against large scan results reads the imports once: 300 checks against 5,000 entries"""
    files = [{"path": f"src/F{number}.cs", "language": "csharp", "imports": [f"global:App.N{number}", "System"]}
             for number in range(5000)]
    project_map = {"files": files}
    checker = ForbiddenPatternChecker({"dangerous_calls": True})
    start = time.perf_counter()
    for number in range(300):
        checker.check(LOADER, "csharp", file_path=f"src/G{number}.cs", project_map=project_map)
    assert time.perf_counter() - start < 5.0


# ---------- 7. Order, the preset, and the guard ----------

def test_dangerous_calls_and_custom_patterns_come_out_in_line_order(tmp_path):
    rules = ("forbidden_patterns:\n  dangerous_calls: true\n  custom:\n    - id: no-console\n"
             "      regex: 'Console\\.WriteLine'\n" + NO_TESTS)
    guard = _guard(tmp_path, rules)
    code = _in_method(DIAGNOSTICS + REFLECTION, 'Assembly.Load(b);\n        Console.WriteLine(1);\n'
                                                '        Process.Start("cmd", "/c x");')
    assert _found(guard, "src/C.cs", code) == [(8, _message("Assembly.Load")), (9, "forbidden pattern 'no-console'"),
                                               (10, _message("Process.Start with a shell"))]


def test_csharp_dangerous_calls_are_off_without_the_preset(tmp_path):
    guard = _guard(tmp_path, NO_TESTS)
    assert _found(guard, "src/C.cs", _in_method(REFLECTION, "Assembly.Load(b);")) == []


def test_no_js_rule_reads_a_csharp_file():
    assert _calls(_in_method("", "eval(x);\n        setTimeout(\"x\", 1);")) == []


# ---------- 8. Linear time ----------

def _time(code):
    checker = ForbiddenPatternChecker({"dangerous_calls": True})
    best, found = fastest_and_result(checker.check, code, "csharp")
    return best, len(found)


# One statement repeated on one line: (head, statement, tail, findings per statement)
SHAPES = {
    "shell calls": (DIAGNOSTICS, 'Process.Start("cmd", "/c x"); ', 1),
    "constructions and reads": (BINARY, "f.Deserialize(s); new BinaryFormatter(); ", 2),
    "reads on declared receivers": (BINARY, "JsonSerializer j = new JsonSerializer(); j.Deserialize(r); "
                                            "new BinaryFormatter(); ", 1),
    "initializers": (DIAGNOSTICS, 'var p = new ProcessStartInfo { FileName = "cmd", Arguments = "/c x" }; ', 1),
    "command texts": (SQLCLIENT, 'c.CommandText = "a" + b; ', 1),
    "sql commands": (SQLCLIENT, 'new SqlCommand($"a{b}", c); ', 1),
    "assembly loads": (REFLECTION, "Assembly.Load(b); ", 1),
}


@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_csharp_dangerous_calls_take_linear_time(shape):
    """Four times the input in at most eight times the time (fastest of five runs, baseline counted as at least
    100 ms), every statement on one line"""
    usings, statement, per = SHAPES[shape]

    def code(count):
        return usings + "class C { void M() { " + statement * count + "} }\n"
    small, found = _time(code(500))
    assert found == 500 * per
    large, found = _time(code(2000))
    assert found == 2000 * per
    assert large <= 8 * max(small, 0.1), (small, large)


def test_a_long_chain_of_command_texts_is_read_within_a_bound():
    """Each CommandText assignment reads at most a bounded stretch of its statement, so a chain of n assignments costs
    n times the bound at most: n and 4n in at most eight times the time. Mutant: an unbounded read of each assignment
    to the end of its statement is quadratic"""
    def chain(count):
        return SQLCLIENT + "class C { void M() { c.CommandText = " + "d.CommandText = " * count + '"a" + b; } }\n'
    small, _ = _time(chain(2000))
    large, _ = _time(chain(8000))
    assert large <= 8 * max(small, 0.1), (small, large)


def test_long_concatenations_and_deep_parentheses_take_linear_time():
    def concatenation(count):
        return SQLCLIENT + 'class C { void M() { var c = new SqlCommand("a"' + " + x" * count + "); } }\n"

    def nested(count):
        return SQLCLIENT + "class C { void M() { c.CommandText = " + "(" * count + '"a" + b' + ")" * count + "; } }\n"
    for build, count in ((concatenation, 5000), (nested, 1000)):
        small, _ = _time(build(count))
        large, _ = _time(build(4 * count))
        assert large <= 8 * max(small, 0.1), (build.__name__, small, large)
