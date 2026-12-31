"""Section 11 of CONFIG.md describes the C++ dangerous calls and custom patterns the way the code behaves (split out
of tests/test_cpp_config_docs.py, whose module docstring describes the whole guard)."""
from headrace import Headrace
from _cpp_config_docs import (DLOPEN_SUGGESTION, FORMAT_SUGGESTION, NO_TESTS, OUTSIDE_NOTE, SHELL_SUGGESTION,
                              SQL_SUGGESTION, UNBOUNDED_SUGGESTION, _calls, _config_section, _cpp_project, _kinds,
                              _messages, _write)
from test_cpp_config_docs import _line


# ---------- section 11: patterns ----------

def test_the_pattern_section_names_cpp():
    block = _config_section(11)
    assert (f"A C++ file of a project whose language is not `cpp` lists `{OUTSIDE_NOTE}`, except a `.h` file and a "
            "part (`.ipp`, `.inl`, `.tpp`, `.tcc`), whose extensions other languages share, which list that they are "
            "checked as C++ only in a C++ project.") \
        in block
    row = _line(block, "| `languages` |")
    assert "`csharp`, `swift`, `cpp`, `r`, or a list of them" in row
    assert ("`csharp` covers `.cs` in a C# project; `cpp` covers the C++ sources, headers, parts, and module units in "
            "a C++ project; `swift` covers `.swift` in a Swift project) |") in row
    assert ("the `.cs` files of a C# project, and the `.swift` files of a Swift project included; so are the C++ "
            "files of a C++ project;") in block
    assert ("For C++, comments, the text of strings and character literals (raw strings included), the bodies of "
            "preprocessor directives, and `#if 0` groups take no part.") in block
    assert "A C++ finding reads, for example, `forbidden pattern 'shell command': dangerous call`." in block


def test_the_outside_note_and_custom_patterns_are_real(tmp_path):
    from headrace.core import CPP_FILE_OUTSIDE_CPP_PROJECT
    assert CPP_FILE_OUTSIDE_CPP_PROJECT.format(language="<language>") == OUTSIDE_NOTE
    root = _write(tmp_path / "py", {"pyproject.toml": "", "a.py": "", "x.cpp": "int x;\n", "y.h": "int y;\n",
                                    "z.ipp": "int z;\n"})
    guard = Headrace(str(root), language="python")
    assert guard.check_file("x.cpp").skipped_checks == [OUTSIDE_NOTE.replace("<language>", "python")]
    assert OUTSIDE_NOTE.replace("<language>", "python") not in guard.check_file("y.h").skipped_checks
    assert OUTSIDE_NOTE.replace("<language>", "python") not in guard.check_file("z.ipp").skipped_checks
    rules = ("forbidden_patterns:\n  custom:\n    - id: no-goto\n      languages: [cpp]\n      regex: '\\bgoto\\b'\n"
             + NO_TESTS)
    root = _cpp_project(tmp_path / "cpp", {
        "src/a.cpp": 'void f() {\n  goto end; // goto\n  auto s = "goto";\n  auto r = R"x(goto)x";\n#if 0\ngoto x;\n'
                     '#endif\n#define G goto\nend:;\n}\n',
        "third_party/v/b.cpp": "void g() { goto e; e:; }\n", "src/i.inl": "void h() { goto e; e:; }\n"}, rules)
    guard = Headrace(str(root))
    assert [line for line, _ in _messages(guard, "src/a.cpp", "pattern")] == [2]
    assert _messages(guard, "third_party/v/b.cpp", "pattern") and _messages(guard, "src/i.inl", "pattern")
    from headrace.checkers.patterns import PATTERN_LANGUAGES
    assert "cpp" in PATTERN_LANGUAGES


CALL_INTRO_PHRASES = (
    "as calls whose name stands bare or is qualified by `std::` or `::` (`system(cmd)`, "
    "`std::system(cmd)`, `::popen(cmd, \"r\")`), whatever the file includes; a member call "
    "(`obj.system(`, `p->system(`), a call qualified by another name (`fmt::printf(`), a declaration "
    "(`int system(const char*);`) or definition of the name, and the operand of `sizeof(`, "
    "`decltype(`, or `noexcept(` are no calls, and comments between the arguments are skipped.",
    "Each call is reported once, under the name of its kind:")


BUILT_TEXT_PHRASES = (
    "or a call of `std::format`, `fmt::format`, `absl::StrFormat`, `absl::StrCat`, or `absl::Substitute` "
    "with an argument that is not literal by the rule for formats above (`std::format(\"SELECT * FROM t "
    "WHERE n = '{}'\", name)`), or reads a variable (a cast before it passed over: a C-style cast, a "
    "function-pointer type such as `(void(*)(int))` included, or `static_cast`, `const_cast`, "
    "`reinterpret_cast`, `dynamic_cast`, or `std::bit_cast`, nested template arguments included) that the "
    "same function builds before the call with `<<`, `+=`, `.append(`, or a `snprintf(`, `sprintf(`, or "
    "`strcat(` into it, or sets from an initializer or an assignment whose right side holds such a `+`, "
    "such a call, or a `<<` (`std::string q = \"SELECT \" + name;`), looking back at most 64 statements "
    "and 4,096 characters; a string literal alone, literals joined by `+` (a literal wrapped in a string "
    "type's constructor, `std::string(\"SELECT 1\")`, `std::string{\"x\"}`, or "
    "`std::string_view(\"x\")`, counts as a literal when nothing but the end of its operand follows it, "
    "so `std::string(\"x\").append(name)` is a value), a formatted call whose arguments are all literal "
    "(`std::format(\"SELECT 1\")`), and a variable no such statement builds are safe.",
    "In the checked file itself, its own functions with a body at global scope count whatever their "
    "linkage, so a file that defines `static int system(const char* cmd) { ... }` and calls "
    "`system(cmd)` is not reported.",
    "a function with a body, at global scope or with C linkage (`extern \"C\"`), in a C++ file of the "
    "project that is not vendored, generated, or test code, read from the scan results (with a "
    "`scope`, from every C++ file on disk), so an own `int system(const char* cmd) { ... }` leaves "
    "`system(cmd)` unreported, while `std::system(cmd)` and `::system(cmd)` are always reported.",
    "A function in a namespace, or a method, of the project counts for nothing here, so a library's "
    "own namespaced function that its namespace calls unqualified (fmt's `vsprintf`) is reported, and "
    "an `exemptions` entry (section 10) leaves its file out.",
    "Vendored files (section 2) take no part in the dangerous calls, and the custom patterns apply to "
    "them.")


def test_the_five_kinds_are_stated():
    block = _config_section(11)
    intro = _line(block, "C++ calls are recognized with regular expressions")
    for phrase in CALL_INTRO_PHRASES:
        assert phrase in intro, phrase
    for start, suggestion in (("- `shell command`:", SHELL_SUGGESTION), ("- `dlopen`:", DLOPEN_SUGGESTION),
                              ("- `sql with built text`:", SQL_SUGGESTION),
                              ("- `unbounded write`:", UNBOUNDED_SUGGESTION),
                              ("- `format string from values`:", FORMAT_SUGGESTION)):
        assert f"with the suggestion \"{suggestion}\"" in _line(block, start), start
    assert ("and `dlsym(` and `GetProcAddress(` whose symbol, the second argument, is not a string literal "
            "(`dlsym(handle, name)` is reported, `GetProcAddress(module, \"GetVersion\")` is not)") \
        in _line(block, "- `dlopen`:")
    assert ("and whose arguments hold `-c`, alone or in a flag cluster such as `-ec` (the literals that follow, or, for "
            "`execv`, `execvp`, and `execvpe`, the literals the same function sets its argument array to, a cast "
            "before the array such as `(char**)argv` passed over)") in _line(block, "- `shell command`:")
    assert ("whose application or command-line argument (the first or the second, and for the two `AsUser` forms, "
            "which take a token first, the second or the third) is a literal holding `cmd.exe` or the switch `/c` (at "
            "the start or after a space: `cmd /c dir`), also as the argument of an all-caps macro call "
            "(`TEXT(\"cmd.exe /c dir\")`), or a variable the same function sets from such a literal") in _line(
        block, "- `shell command`:")
    assert ("whose format is a literal holding `%s` or a scanset such as `%[a-z]` or `%[^\\n]` without a field width "
            "(`scanf(\"%20s\", s)`, `scanf(\"%20[a-z]\", s)`, `%*s` and `%*[a-z]`, which store nothing, and `%%s`, a "
            "percent sign followed by an `s`, are not reported)") in _line(
        block, "- `unbounded write`:")
    fmt = _line(block, "- `format string from values`:")
    assert ("A format is literal when it is one or more adjacent string literals (with or without a `u8`, `u`, `U`, "
            "or `L` prefix, raw strings included) with names (`\"%\" PRIu64`) or calls of all-caps macros "
            "(`\"x\" DETOURS_STRINGIFY(DETOURS_BITS) \".dll\"`) between them, a call of an all-caps macro whose "
            "arguments are all literal by this rule (`TEXT(\"x\")`), a conditional (`?:`) whose two branches are "
            "literal by this rule (`ok ? \"Inside\" : \"Outside\"`), any of these in parentheses, or an all-caps "
            "identifier alone (a macro constant such as `USAGE`).") in fmt
    rules = _line(block, "Text is built from values when the argument holds `+`")
    for phrase in BUILT_TEXT_PHRASES:
        assert phrase in rules, phrase


def _assert_the_built_text_and_process_cases():
    assert _kinds('void f() { std::string q = std::format("SELECT * FROM t WHERE n = \'{}\'", name);\n'
                  '  sqlite3_exec(db, q.c_str(), 0, 0, 0); }\n') == ["sql with built text"]
    assert _kinds('void f() { std::string q = std::format("SELECT 1");\n  sqlite3_exec(db, q.c_str(), 0, 0, 0); }\n'
                  ) == []
    assert _kinds('void f() { std::string q = "SELECT " + std::string("x").append(name);\n'
                  '  sqlite3_exec(db, q.c_str(), 0, 0, 0); }\n') == ["sql with built text"]
    assert _kinds('void f() { const char* av[] = {"sh", "-c", cmd, nullptr};\n'
                  '  execvp("sh", std::bit_cast<char**>(av)); execvp("sh", (char** (*)(int))av); }\n') == [
        "shell command"] * 2
    assert _kinds('void f() { execlp("sh", "sh", "-ec", cmd, nullptr); }\n') == ["shell command"]
    assert _kinds('void f() { const char* av[] = {"sh", "-c", cmd, nullptr};\n  execvp("sh", (char**)av); }\n') == [
        "shell command"]
    assert _kinds('void f() { CreateProcessAsUserW(tok, nullptr, L"cmd /c dir", 0, 0, 0, 0, 0, 0, &si, &pi); }\n'
                  'void g() { CreateProcess(nullptr, TEXT("cmd.exe /c dir"), 0, 0, 0, 0, 0, 0, &si, &pi); }\n') == [
        "shell command"] * 2
    assert _kinds('void f() { CreateProcessW(L"tools/c/tool.exe", nullptr, 0, 0, 0, 0, 0, 0, &si, &pi); }\n') == []
    assert _kinds('void f() { std::string q = "SELECT " + name;\n  sqlite3_exec(db, q.c_str(), 0, 0, 0); }\n') == [
        "sql with built text"]


def test_the_five_kinds_are_real():
    found = _calls('void f(const char* cmd) {\n  system(cmd);\n  std::system("ls");\n  ::popen(cmd, "r");\n}\n')
    assert [(line, message, suggestion) for line, message, suggestion in found] == [
        (n, "forbidden pattern 'shell command': dangerous call", SHELL_SUGGESTION) for n in (2, 3, 4)]
    for code in ('void f() { execl("/bin/sh", "sh", "-c", cmd, nullptr); }\n',
                 'void f() { execl("/usr/bin/env", "env", "bash", "-c", cmd, nullptr); }\n',
                 'void f() { const char* argv[] = {"sh", "-c", cmd, nullptr};\n  execvp("sh", argv); }\n',
                 'void f() { ShellExecuteA(0, "open", path, 0, 0, 1); }\n',
                 'void f() { std::string cmd = "cmd.exe /c " + x;\n  CreateProcessA(nullptr, &cmd[0]); }\n'):
        assert _kinds(code) == ["shell command"], code
    for code in ('void f() { execv("/usr/bin/ls", argv); }\n', 'void f() { obj.system(cmd); p->system(cmd); }\n',
                 'int system(const char*);\n', 'void f() { fmt::printf(msg); }\n',
                 'void f() { auto n = sizeof(system(cmd)); }\n', 'void f() {\n  // system(cmd);\n}\n'):
        assert _kinds(code) == [], code
    assert _kinds('void f() { dlopen(path, RTLD_NOW); dlsym(h, name); GetProcAddress(m, name); '
                  'LoadLibraryW(path); }\n') == ["dlopen"] * 4
    assert _kinds('void f() { dlsym(h, "f"); GetProcAddress(m, "GetVersion"); }\n') == []
    assert _kinds('void f() { sqlite3_exec(db, ("SELECT " + name).c_str(), 0, 0, 0); }\n') == ["sql with built text"]
    assert _kinds('void f() { std::ostringstream q;\n  q << "SELECT " << name;\n  PQexec(conn, q.str().c_str()); }\n'
                  ) == ["sql with built text"]
    assert _kinds('void f() { mysql_query(c, "SELECT 1"); mysql_query(c, query); '
                  'sqlite3_exec(db, "A" "B", 0, 0, 0); }\n') == []
    assert _kinds('void f() { gets(b); strcpy(d, s); sprintf(b, "%d", 1); scanf("%s", s); }\n') == \
        ["unbounded write"] * 4
    assert _kinds('void f() { scanf("%20s", s); scanf("%*s %d", &n); scanf("%%s %d", &n); }\n') == []
    assert _kinds('void f() { scanf("%[a-z]", s); scanf("%[^\\n]", s); }\n') == ["unbounded write"] * 2
    assert _kinds('void f() { scanf("%20[a-z]", s); scanf("%*[a-z] %d", &n); }\n') == []
    _assert_the_built_text_and_process_cases()
    assert _kinds('void f() { const std::string q = std::string("SELECT 1") + ";";\n'
                  '  sqlite3_exec(db, q.c_str(), 0, 0, 0); }\n') == []
    assert _kinds('void f() { sqlite3_exec(db, (std::string{"SELECT "} + name).c_str(), 0, 0, 0); }\n') == [
        "sql with built text"]
    assert _kinds('static int system(const char* c) { return 0; }\nvoid f() { system(cmd); }\n') == []
    assert _kinds('void f() { strcpy(/* a, */ d, s); }\nint system(const char* c) { return 0; }\n') == \
        ["unbounded write"]
    from headrace.checkers.patterns import _CPP_SCAN_CHARACTERS, _CPP_SCAN_STATEMENTS
    assert (_CPP_SCAN_STATEMENTS, _CPP_SCAN_CHARACTERS) == (64, 4096)
    assert _kinds('void f() { printf(msg); fprintf(stderr, msg); snprintf(b, n, fmt, x); }\n') == \
        ["format string from values"] * 3
    assert _kinds('void f() { printf("%s", msg); printf("%" PRIu64, v); printf(u8"x" L"y"); '
                  'printf(R"x(%d)x", 1); }\n') == []


def test_the_own_definition_rule_is_real(tmp_path):
    own = 'int system(const char* cmd) { return 0; }\n'
    calls = 'void f(const char* c) {\n  system(c);\n  std::system(c);\n  ::system(c);\n}\n'
    for files, lines in (({"src/own.cpp": own}, [3, 4]),
                         ({"src/own.cpp": "namespace app { " + own + "}\n"}, [2, 3, 4]),
                         ({"third_party/v/own.cpp": own}, [2, 3, 4]),
                         ({"tests/own.cpp": own}, [2, 3, 4]),
                         ({"src/own.cpp": "extern \"C\" " + own}, [3, 4])):
        root = _cpp_project(tmp_path / str(len(list(tmp_path.iterdir()))), {"src/call.cpp": calls, **files},
                            "forbidden_patterns:\n  dangerous_calls: true\n" + NO_TESTS)
        assert [line for line, _ in _messages(Headrace(str(root)), "src/call.cpp", "pattern")] == lines, files
    # With a scope, the own definitions come from every C++ file on disk
    root = _cpp_project(tmp_path / "scoped", {"src/call.cpp": calls, "lib/own.cpp": own},
                        "scope: [src/call.cpp]\nforbidden_patterns:\n  dangerous_calls: true\n" + NO_TESTS)
    assert [line for line, _ in _messages(Headrace(str(root)), "src/call.cpp", "pattern")] == [3, 4]


def test_the_literal_formats_are_real():
    """Addendum 5 item 2 [F1]"""
    assert _kinds('void f() { printf("x" DETOURS_STRINGIFY(DETOURS_BITS) ".dll"); printf(TEXT("x")); '
                  'fprintf(stderr, ok ? "Inside" : "Outside"); printf(("x")); printf(USAGE); }\n') == []
    assert _kinds('void f() { printf(tr("x")); printf(ok ? "a" : msg); }\n') == ["format string from values"] * 2


def test_vendored_files_skip_the_dangerous_calls():
    """Addendum 5 item 4 [F1]"""
    assert _kinds('void f() { system(cmd); }\n', "third_party/lib/a.cpp") == []
    assert _kinds('void f() { system(cmd); }\n', "src/a.cpp") == ["shell command"]
