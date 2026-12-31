"""Forbidden patterns for C++ (checkers/patterns.py, design 2.11, D17, P17, R31, R32).

- custom patterns apply to C++ files, matched line by line on the C++ masking (comments, the text of strings and
  characters, the bodies of directives and #if 0 groups blanked); a pattern without languages applies to C++ too,
  and languages accepts cpp.
- dangerous_calls reports five kinds of call, each by its name when it is bare (preceded by neither ., ->, :: nor an
  identifier character) or qualified by std:: or ::, without consulting the includes: shell command, dlopen, sql with
  built text, unbounded write and format string from values (the forms of the design's table). Declarations
  (int system(const char*);), #define bodies, member calls, enumerators and the operands of sizeof(, decltype( and
  noexcept( are no calls; one call gives one finding. A literal format is a string literal (adjacent literals with
  names such as PRIu64 between them), a function-like macro call whose arguments are all literal, a conditional
  whose both branches are literal, any of these in parentheses, or an all-caps identifier. A vendored file
  (is_cpp_vendored_path) takes no part in the dangerous calls.
- The own-definition rule (R31): a bare call is not reported when an own (non-vendored, non-generated, non-test) file
  defines a free function of that name at global scope or with C linkage (exported_functions entries whose key holds
  no :: or whose linkage is C, Addendum 3 item 7); namespaced functions and methods silence nothing, and ::name( and
  std::name( are always reported. The set comes from the scan results, or, with a scope, from every C++ file on
  disk, so scoped and unscoped checks agree. The checked file's own global definitions silence its calls whatever
  their linkage.
- Argument reading (round-1 rework): CreateProcessAsUserA/W read arguments 1 and 2 (the token comes first); /c is a
  switch at the start or after whitespace; a literal is read through an all-caps macro call (TEXT(, _T(); a cast
  before an argument's variable is skipped; a variable set by = (or an initializer) whose right side holds + with a
  non-literal operand, or <<, is built text; -c counts in a flag cluster (-ec); %*s and %% write no string.
"""
import pytest

from headrace import Headrace
from headrace.checkers.patterns import PATTERN_LANGUAGES, ForbiddenPatternChecker
from headrace.cpp_symbols import clear_cpp_symbols_cache
from _timing import fastest
from _cpp_patterns import NO_TESTS, SHELL, KINDS, _message, _write, _found, _calls, _names, _body, _scan


# ---------- 1. The language lists and custom patterns ----------

def test_cpp_is_a_pattern_language():
    assert "cpp" in PATTERN_LANGUAGES and ForbiddenPatternChecker.supports("cpp")


def test_a_custom_pattern_finds_code_not_comments_strings_or_directives(tmp_path):
    rules = ("forbidden_patterns:\n  custom:\n    - id: no-legacy\n      regex: 'LegacyApi'\n      languages: [cpp]\n"
             + NO_TESTS)
    guard = Headrace(str(_write(tmp_path, {"src/main.cc": ""}, rules)))
    code = ("// LegacyApi in a comment\nconst char* s = \"LegacyApi\";\n#define OLD LegacyApi()\n#if 0\nLegacyApi();\n"
            "#endif\nvoid f() { LegacyApi(); }\n")
    assert _found(guard.check_new_code("src/a.cc", code)) == [(7, "forbidden pattern 'no-legacy'")]


def test_a_custom_pattern_without_languages_applies_to_cpp(tmp_path):
    rules = "forbidden_patterns:\n  custom:\n    - id: no-legacy\n      regex: 'LegacyApi'\n" + NO_TESTS
    guard = Headrace(str(_write(tmp_path, {"src/main.cc": ""}, rules)))
    assert _found(guard.check_new_code("src/a.cc", "void f() { LegacyApi(); }\n")) == [
        (1, "forbidden pattern 'no-legacy'")]


def test_the_check_runs_through_the_guard(tmp_path):
    guard = Headrace(str(_write(tmp_path, {"src/main.cc": ""})))
    assert guard.language == "cpp"
    code = _body("system(cmd);")
    assert _found(guard.check_new_code("src/a.cc", code)) == [(2, _message("shell command"))]
    assert "forbidden patterns (not checked for cpp)" not in guard.check_new_code("src/a.cc", code).skipped_checks


# ---------- 2. The five kinds, one line per form ----------

@pytest.mark.parametrize("statement, kind", [
    # shell command
    ("system(cmd);", "shell command"),
    ("std::system(\"ls\");", "shell command"),
    ("FILE* f = ::popen(cmd, \"r\");", "shell command"),
    ("_wsystem(L\"dir\");", "shell command"),
    ("_popen(cmd, \"r\");", "shell command"),
    ("execl(\"/bin/sh\", \"sh\", \"-c\", cmd, nullptr);", "shell command"),
    ("execlp(\"bash\", \"bash\", \"-c\", cmd, (char*)0);", "shell command"),
    ("execl(\"/usr/bin/env\", \"env\", \"sh\", \"-c\", cmd, nullptr);", "shell command"),
    ("ShellExecuteA(nullptr, \"open\", cmd, nullptr, nullptr, SW_SHOW);", "shell command"),
    ("ShellExecuteExW(&info);", "shell command"),
    ("CreateProcessA(\"C:\\\\Windows\\\\System32\\\\cmd.exe\", line, nullptr, nullptr, FALSE, 0, nullptr, nullptr, "
     "&si, &pi);", "shell command"),
    ("CreateProcessW(nullptr, L\"cmd.exe /c dir\", nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi);",
     "shell command"),
    # dlopen
    ("void* h = dlopen(path, RTLD_NOW);", "dlopen"),
    ("dlsym(handle, name);", "dlopen"),
    ("GetProcAddress(module, name);", "dlopen"),
    ("LoadLibraryW(path);", "dlopen"),
    ("LoadLibraryExA(path, nullptr, 0);", "dlopen"),
    # sql with built text
    ("sqlite3_exec(db, (\"SELECT \" + name).c_str(), nullptr, nullptr, nullptr);", "sql with built text"),
    ("sqlite3_prepare_v2(db, (\"SELECT \" + name).c_str(), -1, &stmt, nullptr);", "sql with built text"),
    ("mysql_query(conn, (\"DELETE FROM t WHERE id = \" + name).c_str());", "sql with built text"),
    ("PQexec(conn, (std::string(\"SELECT \") + name).c_str());", "sql with built text"),
    # unbounded write
    ("gets(buf);", "unbounded write"),
    ("strcpy(dst, src);", "unbounded write"),
    ("std::strcat(dst, src);", "unbounded write"),
    ("sprintf(buf, \"%d\", n);", "unbounded write"),
    ("vsprintf(buf, fmt, args);", "unbounded write"),
    ("scanf(\"%s\", s);", "unbounded write"),
    ("sscanf(line, \"%d %s\", &n, s);", "unbounded write"),
    ("fscanf(f, \"%s\", s);", "unbounded write"),
    # format string from values
    ("printf(cmd);", "format string from values"),
    ("fprintf(stderr, cmd);", "format string from values"),
    ("snprintf(buf, n, fmt, x);", "format string from values"),
    ("syslog(LOG_ERR, name.c_str());", "format string from values"),
    ("wprintf(text);", "format string from values"),
])
def test_dangerous_calls_are_reported(statement, kind):
    assert _calls(_body(statement)) == [(2, _message(kind), KINDS[kind])]


@pytest.mark.parametrize("statement", [
    "execv(\"/usr/bin/ls\", argv);",
    "execl(\"/bin/sh\", \"sh\", \"script.sh\", nullptr);",
    "execlp(\"ls\", \"ls\", \"-c\", nullptr);",
    "obj.system(cmd);",
    "p->system(cmd);",
    "mylib::system(cmd);",
    "fmt::printf(cmd);",
    "mydlopen(path);",
    "dlsym(handle, \"f\");",
    "GetProcAddress(module, \"GetSystemTimePreciseAsFileTime\");",
    "sqlite3_exec(db, \"SELECT 1\", nullptr, nullptr, nullptr);",
    "sqlite3_exec(db, \"SELECT \" \"1\", nullptr, nullptr, nullptr);",
    "sqlite3_exec(db, query, nullptr, nullptr, nullptr);",
    "scanf(\"%20s\", s);",
    "scanf(\"%d\", &n);",
    "printf(\"%s\", cmd);",
    "printf(\"%\" PRIu64 \"\\n\", v);",
    "printf(u8\"done\\n\");",
    "printf(R\"(raw %s)\", cmd);",
    "fprintf(stderr, \"a\" \"b\");",
    "snprintf(buf, sizeof(buf), \"%s\", cmd);",
    "CreateProcessA(\"C:\\\\tools\\\\app.exe\", line, nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi);",
    "size_t n = sizeof(system(cmd));",
    "using T = decltype(popen(cmd, \"r\"));",
    "bool b = noexcept(gets(buf));",
])
def test_safe_forms_are_not_reported(statement):
    assert _calls(_body(statement)) == []


@pytest.mark.parametrize("code", [
    "int system(const char*);\n",
    "extern \"C\" FILE* popen(const char* command, const char* mode);\n",
    "struct Shell {\n  int system(const char* cmd);\n  void run() { this->system(\"x\"); }\n};\n",
    "enum Calls { system, popen };\n",
    "#define RUN(c) system(c)\n",
    "// system(cmd);\n/* printf(msg); */\nconst char* s = \"gets(buf)\";\n",
    "#if 0\nvoid f() { system(cmd); }\n#endif\n",
])
def test_declarations_directives_comments_and_dead_code_are_no_calls(code):
    assert _calls(code) == []


@pytest.mark.parametrize("statement", [
    "printf(\"x\" DETOURS_STRINGIFY(DETOURS_BITS) \".dll: %s\\n\", name);",
    "printf(TEXT(\"done\\n\"));",
    "wprintf(_T(\"done\\n\"));",
    "printf(STRINGIFY());",
    "fprintf(stderr, cond ? \"Inside\" : \"Outside\");",
    "printf(a ? \"x\" : b ? \"y\" : \"z\");",
    "printf((\"x\"));",
    "printf(((\"x\" \"y\")));",
    "printf(USAGE);",
    "printf(verbose ? USAGE_LONG : (\"short\" \"\\n\"));",
    "printf(n > 1 ? \"%d items\" : \"%d item\", n);",
    "snprintf(buf, n, ok ? \"%s\" : \"(%s)\", name.c_str());",
])
def test_literal_format_forms_are_not_reported(statement):
    """Addendum 5 item 2: a string literal, a function-like macro call whose arguments are all literal by this rule, a
    conditional whose both branches are literal, a parenthesized literal, an all-caps identifier (a macro constant)
    and concatenated literals are literal formats. Mutant: the old rule (adjacent literals and names only) reports
    every line"""
    assert _calls(_body(statement)) == []


@pytest.mark.parametrize("statement", [
    "printf(cond ? \"x\" : msg);",
    "printf(cond ? msg : \"x\");",
    "printf(tr(\"x\"));",
    "printf(STRINGIFY(msg));",
    "printf(\"x\" STRINGIFY(msg));",
    "printf(TEXT(\"x\", msg));",
    "printf(Usage);",
    "printf((msg));",
    "printf(USAGE + 1);",
    "fprintf(stderr, cond ? \"x\" : name.c_str());",
])
def test_formats_that_are_not_literal_by_the_rule_are_reported(statement):
    """A lower-case function call, a macro call with a non-literal argument, a conditional with one non-literal
    branch, a mixed-case or lower-case name and an expression stay format strings from values"""
    assert _names(_body(statement)) == ["format string from values"]


@pytest.mark.parametrize("rel", ["third_party/zlib/run.cc", "external/lib/run.h", "single_include/app/app.hpp",
                                 "src/app_amalgamated.cpp"])
def test_a_vendored_file_takes_no_part_in_the_dangerous_calls(rel):
    """D3 and Addendum 5 item 4: vendored code (is_cpp_vendored_path, amalgamations included) is no caller. Mutant:
    without the path rule every file reports its call"""
    assert _calls(_body("system(cmd);", "printf(cmd);"), file_path=rel) == []


@pytest.mark.parametrize("rel", ["src/third_party/run.cc", "include/spdlog/fmt/bundled/format.h"])
def test_a_vendored_directory_below_the_first_component_is_checked(rel):
    """Only the first path component names a vendored directory (D3)"""
    assert _names(_body("system(cmd);"), file_path=rel) == ["shell command"]


def test_the_guard_skips_a_vendored_file_and_checks_its_own_code(tmp_path):
    guard = _scan(tmp_path, {"third_party/lib/run.cc": _body("system(cmd);"), "src/run.cc": _body("system(cmd);")})
    assert _found(guard.check_file("third_party/lib/run.cc")) == []
    assert _found(guard.check_file("src/run.cc")) == [(2, _message("shell command"))]


def test_a_call_in_the_else_branch_of_if_0_is_reported():
    """R9: #if 0 blanks its own group only"""
    code = "#if 0\nvoid f() { }\n#else\nvoid f() { system(cmd); }\n#endif\n"
    assert _names(code) == ["shell command"]


def test_comments_between_arguments_are_skipped():
    code = _body("printf(/* the format */ \"%s\", /* value */ cmd);",
                 "dlsym(handle, /* literal */ \"f\");",
                 "execl(\"/bin/sh\", \"sh\", /* flag */ \"-c\", cmd, nullptr);")
    assert _names(code) == ["shell command"]


def test_exec_with_an_argv_array_built_in_the_same_body():
    code = _body("char* argv[] = {(char*)\"sh\", (char*)\"-c\", (char*)cmd, nullptr};", "int unused = 0;",
                 "execvp(\"sh\", argv);")
    assert _calls(code) == [(4, _message("shell command"), SHELL)]
    safe = _body("char* argv[] = {(char*)\"sh\", (char*)\"script.sh\", nullptr};", "execvp(\"sh\", argv);")
    assert _calls(safe) == []


def test_create_process_with_a_command_line_built_from_cmd_exe():
    code = _body("std::string line = \"cmd.exe /c \" + name;", "CreateProcessA(nullptr, &line[0], nullptr, nullptr, "
                 "FALSE, 0, nullptr, nullptr, &si, &pi);")
    assert _names(code) == ["shell command"]
    built = _body("char line[256] = \"cmd.exe /c \";", "strncat(line, cmd, 100);",
                  "CreateProcessA(nullptr, line, nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi);")
    assert _names(built) == ["shell command"]
    plain = _body("std::string line = \"app.exe --run\";", "CreateProcessA(nullptr, &line[0], nullptr, nullptr, "
                  "FALSE, 0, nullptr, nullptr, &si, &pi);")
    assert _names(plain) == []


@pytest.mark.parametrize("statements", [
    ("std::ostringstream query;", "query << \"SELECT * FROM t WHERE name = '\" << name << \"'\";",
     "sqlite3_exec(db, query.str().c_str(), nullptr, nullptr, nullptr);"),
    ("std::string query = \"SELECT \";", "query += name;", "mysql_query(conn, query.c_str());"),
    ("std::string query;", "query.append(name);", "PQexec(conn, query.c_str());"),
    ("char query[256];", "snprintf(query, sizeof(query), \"SELECT %s\", cmd);",
     "sqlite3_prepare_v2(db, query, -1, &stmt, nullptr);"),
])
def test_sql_with_a_variable_built_earlier_in_the_body(statements):
    assert _names(_body(*statements)) == ["sql with built text"]


def test_sql_with_a_variable_built_in_another_function_is_not_reported():
    code = ("void build(std::string& query) {\n  query += name;\n}\n"
            "void run(std::string query) {\n  sqlite3_exec(db, query.c_str(), nullptr, nullptr, nullptr);\n}\n")
    assert _names(code) == []


def test_one_call_gives_one_finding():
    """sprintf is an unbounded write whatever its format: one finding per call"""
    assert _names(_body("sprintf(buf, fmt, x);")) == ["unbounded write"]


# ---------- 4. Linear time (section 4) ----------

def _fastest(make, size, project_map=None):
    code = make(size)

    def setup():
        checker = ForbiddenPatternChecker({"dangerous_calls": True})
        clear_cpp_symbols_cache()  # item 28: every run walks the code
        return checker
    return fastest(lambda checker: checker.check(code, "cpp", file_path="src/a.cc", project_map=project_map),
                   setup=setup)


LINEAR_SHAPES = {
    "long concatenation": lambda n: _body("x = " + " + ".join(["a"] * n) + ";", "sqlite3_exec(db, (\"S\" + "
                                          + " + ".join(["b"] * n) + ").c_str(), 0, 0, 0);"),
    "deep parentheses": lambda n: _body("printf(" + "(" * n + "cmd" + ")" * n + ");"),
    "long conditional chain": lambda n: _body("printf(" + "c ? \"x\" : " * n + "\"y\");"),
    "nested macro calls": lambda n: _body("printf(" + "M(" * n + "\"x\"" + ")" * n + ");"),
    "long literal concatenation": lambda n: _body("printf(" + "\"x\" M(\"y\") " * n + ");"),
    "many calls per line": lambda n: _body(" ".join(["printf(cmd); system(cmd); dlsym(h, n);"] * n)),
    "bounded scans": lambda n: _body(*(["query += name;"] * n + ["sqlite3_exec(db, query.c_str(), 0, 0, 0);"] * n)),
    "bounded backward scans without a builder": lambda n: _body(
        *(["CreateProcessA(nullptr, line, 0, 0, 0, 0, 0, 0, &si, &pi);"] * n)),
    "long enumerator list": lambda n: "enum E {\n" + "".join(f"  case_{i},\n" for i in range(n)) + "};\n"
                                      + _body("system(c);"),
    "a parenthesized argument of many qualifiers": lambda n: _body("sqlite3_exec(db, (" + "const   " * n
                                                                   + "q).c_str(), 0, 0, 0);"),
    "a cast of many pointers": lambda n: _body("execvp(\"sh\", (char" + " *  const" * n + " x);"),
    "a formatted call of many literal arguments": lambda n: _body(
        "sqlite3_exec(db, absl::StrCat(" + ", ".join(["\"a\" B"] * n) + ").c_str(), 0, 0, 0);"),
    "a named cast of many template arguments": lambda n: _body(
        "sqlite3_exec(db, static_cast<" + ", ".join(["A<B, C<D>>"] * n) + ">(q).c_str(), 0, 0, 0);"),
    "an unclosed named cast": lambda n: _body("sqlite3_exec(db, static_cast<" + "A<(b) " * n + "q, 0, 0, 0);"),
    "a function-pointer cast of many parameters": lambda n: _body(
        "execvp(\"sh\", (char** (*)(" + ", ".join(["const char*"] * n) + "))av);"),
    "a parenthesized argument of many groups": lambda n: _body("sqlite3_exec(db, (" + "(a) " * n + ")q, 0, 0, 0);"),
    "bounded scans of formatted sets": lambda n: _body(*(["q = fmt::format(\"a{}\", \"b\");"] * n
                                                         + ["sqlite3_exec(db, q.c_str(), 0, 0, 0);"] * n)),
}


@pytest.mark.parametrize("shape", list(LINEAR_SHAPES))
def test_dangerous_calls_take_linear_time(shape):
    """Four times the input in at most eight times the time (fastest of five, the baseline at least 100 ms). Each
    measurement runs in a child process with a wall-clock budget, so a backtracking regression fails the test
    instead of stalling the run (tdd round 2, finding 5: with aca422a reverted the suite ran for 18 CPU minutes)"""
    small = max(_bounded_fastest(shape, 1000), 0.1)
    large = _bounded_fastest(shape, 4000)
    assert large <= 8 * small, (small, large)


_MEASUREMENT_BUDGET = 20.0  # seconds of wall clock for one _fastest measurement (about 2 s on an idle machine)


def _bounded_fastest(shape, size):
    """_fastest(LINEAR_SHAPES[shape], size), measured in a child Python process (this file imported there) that is
    stopped after _MEASUREMENT_BUDGET seconds, which fails the test"""
    import os
    import subprocess
    import sys
    from pathlib import Path
    here = Path(__file__).resolve()
    program = ("import sys; sys.path[:0] = [sys.argv[1], sys.argv[2]]; import test_cpp_patterns as t; "
               "print(t._fastest(t.LINEAR_SHAPES[sys.argv[3]], int(sys.argv[4])))")
    source = str(here.parents[1] / "src")
    environment = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, [source, os.environ.get("PYTHONPATH")])))
    try:
        result = subprocess.run([sys.executable, "-c", program, str(here.parent), source, shape, str(size)],
                                capture_output=True, text=True, timeout=_MEASUREMENT_BUDGET, env=environment)
    except subprocess.TimeoutExpired:
        pytest.fail(f"{shape}: {size} took longer than {_MEASUREMENT_BUDGET:.0f} s: not linear")
    assert result.returncode == 0, result.stderr[-2000:]
    return float(result.stdout.split()[-1])


def test_an_own_definition_set_of_thousands_of_names_is_linear():
    def entries(count):
        return {"files": [{"path": f"src/f{i}.cc", "language": "cpp",
                           "exported_functions": [[f"own_{i}_{j}", 1, "external"] for j in range(10)]}
                          for i in range(count)]}
    code = _body(*([f"own_{i}_0(cmd);" for i in range(50)] + ["system(cmd);"]))
    small = max(_fastest(lambda _: code, 0, entries(1000)), 0.1)
    large = _fastest(lambda _: code, 0, entries(4000))
    assert large <= 8 * small, (small, large)
