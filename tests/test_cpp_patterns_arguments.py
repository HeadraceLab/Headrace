"""Forbidden patterns for C++: the own-definition rule (R31), and the argument positions, builders, casts
and literal shapes of the round-1 rework (sections 3 and 5 of the C++ pattern suite, split out of
tests/test_cpp_patterns.py, whose docstring describes the rules)."""
import os

import pytest

from headrace.checkers.patterns import _cpp_leading_name

from _cpp_patterns import PRESET, SHELL, _message, _found, _calls, _names, _body, _scan


# ---------- 3. The own-definition rule (R31) ----------

OWN_SYSTEM = "#include <cstdlib>\nint system(const char* cmd) {\n  return 0;\n}\n"
CALLER = _body("system(cmd);", "std::system(cmd);", "::system(cmd);")


def test_an_own_global_definition_silences_a_bare_call_only(tmp_path):
    guard = _scan(tmp_path, {"src/compat/system.cc": OWN_SYSTEM, "src/run.cc": CALLER})
    for result in (guard.check_file("src/run.cc"), guard.check_new_code("src/run.cc", CALLER)):
        assert _found(result) == [(3, _message("shell command")), (4, _message("shell command"))]


def test_an_extern_c_definition_silences_too(tmp_path):
    own = "namespace compat {\nextern \"C\" int system(const char* cmd) {\n  return 0;\n}\n}\n"
    guard = _scan(tmp_path, {"src/compat/system.cc": own, "src/run.cc": CALLER})
    assert _found(guard.check_file("src/run.cc")) == [(3, _message("shell command")), (4, _message("shell command"))]


@pytest.mark.parametrize("rel, code", [
    ("third_party/compat/system.cc", OWN_SYSTEM),
    ("src/compat/system.pb.cc", OWN_SYSTEM),
    ("tests/compat_test.cc", OWN_SYSTEM),
    ("src/compat/system.cc", "namespace compat {\nint system(const char* cmd) {\n  return 0;\n}\n}\n"),
    ("src/compat/system.cc", "struct Shell {\n  int system(const char* cmd);\n};\nint Shell::system(const char* c) {\n"
                             "  return 0;\n}\n"),
    ("src/compat/system.cc", "static int system(const char* cmd) {\n  return 0;\n}\n"),
    ("src/compat/system.cc", "int system(const char* cmd);\n"),
])
def test_vendored_generated_test_namespaced_and_member_definitions_silence_nothing(tmp_path, rel, code):
    """spdlog's bundled fmt::printf silences nothing (R31)"""
    guard = _scan(tmp_path, {rel: code, "src/run.cc": CALLER})
    assert [line for line, _ in _found(guard.check_file("src/run.cc"))] == [2, 3, 4]


def test_the_checked_file_s_own_definition_counts(tmp_path):
    guard = _scan(tmp_path, {"src/main.cc": ""})
    code = OWN_SYSTEM + _body("system(cmd);")
    assert _found(guard.check_new_code("src/run.cc", code)) == []


def test_scoped_and_unscoped_checks_agree(tmp_path):
    """With a scope the scan results leave src/compat out; the set is read from every C++ file on disk all the same"""
    files = {"src/compat/system.cc": OWN_SYSTEM, "src/app/run.cc": CALLER}
    scoped = _scan(tmp_path / "scoped", files, PRESET + "scope:\n  - src/app/**\n")
    unscoped = _scan(tmp_path / "unscoped", files)
    assert {entry["path"] for entry in scoped.scan_project()["files"]} == {"src/app/run.cc"}
    for guard in (scoped, unscoped):
        assert _found(guard.check_file("src/app/run.cc")) == [(3, _message("shell command")),
                                                              (4, _message("shell command"))]


def test_the_set_follows_an_edit_of_the_defining_file_with_a_scope(tmp_path):
    files = {"src/compat/system.cc": OWN_SYSTEM, "src/app/run.cc": CALLER}
    guard = _scan(tmp_path, files, PRESET + "scope:\n  - src/app/**\n")
    assert len(_found(guard.check_file("src/app/run.cc"))) == 2
    path = guard.project_path / "src/compat/system.cc"
    path.write_text("namespace compat {\nint system(const char* cmd) {\n  return 0;\n}\n}\n", encoding="utf-8")
    os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 5_000_000_000))
    assert len(_found(guard.check_file("src/app/run.cc"))) == 3


# ---------- 5. Argument positions, builders, casts and literal shapes (round-1 rework) ----------

@pytest.mark.parametrize("statement", [
    "CreateProcessAsUserA(token, nullptr, \"cmd.exe /c dir\", nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi);",
    "CreateProcessAsUserW(token, nullptr, L\"cmd /c dir\", nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi);",
    "CreateProcessAsUserW(token, L\"C:\\\\Windows\\\\System32\\\\cmd.exe\", line, nullptr, nullptr, FALSE, 0, nullptr, "
    "nullptr, &si, &pi);",
])
def test_create_process_as_user_reads_the_application_and_the_command_line(statement):
    """Design 2.11: the AsUser forms take the token first, so the application is argument 1 and the command line
    argument 2 (behaviour-C finding 2). Mutant: arguments 0 and 1 for every name miss the first two lines"""
    assert _names(_body(statement)) == ["shell command"]


def test_create_process_as_user_does_not_read_the_token():
    assert _names(_body("CreateProcessAsUserA(\"cmd.exe\", nullptr, \"app.exe\", nullptr, nullptr, FALSE, 0, nullptr, "
                        "nullptr, &si, &pi);")) == []


@pytest.mark.parametrize("statement", [
    "CreateProcessA(nullptr, \"cmd /c dir\", nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi);",
    "CreateProcessA(nullptr, \"/c dir\", nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi);",
    "CreateProcessA(nullptr, \"CMD /C dir\", nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi);",
    "CreateProcess(nullptr, TEXT(\"cmd.exe /c dir\"), nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi);",
    "CreateProcessW(nullptr, _T(\"cmd /c dir\"), nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi);",
])
def test_create_process_with_the_slash_c_switch_is_reported(statement):
    """The /c rule (tdd finding 4), and a literal read through an all-caps macro call such as TEXT( or _T( as the
    format rule reads it (behaviour-C finding 11). Mutants: dropping /c from the rule silences the first three lines;
    reading no macro call silences the last two"""
    assert _names(_body(statement)) == ["shell command"]


@pytest.mark.parametrize("statement", [
    "CreateProcessA(nullptr, \"app.exe /config x\", nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi);",
    "CreateProcessW(L\"tools/c/tool.exe\", nullptr, nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi);",
    "CreateProcessA(nullptr, \"tool.exe out/c/x\", nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi);",
    "CreateProcess(nullptr, TEXT(\"app.exe --run\"), nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi);",
])
def test_slash_c_inside_a_word_or_a_path_is_no_shell_switch(statement):
    """/c counts at the start of the text or after whitespace, as a word of its own (behaviour-C finding 11). Mutant:
    the old /c\\b rule reports the path lines"""
    assert _names(_body(statement)) == []


@pytest.mark.parametrize("statements", [
    ("std::string q = \"SELECT \" + name;", "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    ("std::string q;", "q = \"SELECT \" + name;", "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    ("std::string q(\"SELECT \" + name);", "mysql_query(conn, q.c_str());"),
    ("std::string q{std::string(\"SELECT \") + name};", "PQexec(conn, q.c_str());"),
    ("std::string q = (std::ostringstream() << \"SELECT \" << name).str();", "PQexec(conn, q.c_str());"),
])
def test_sql_set_from_values_with_plus_or_shift_is_built_text(statements):
    """Addendum 9 (R3): an initializer or an assignment whose right side holds + with a non-literal operand, or <<,
    builds the statement (behaviour-C finding 4). Mutant: without the set rule no line is reported"""
    assert _names(_body(*statements)) == ["sql with built text"]


@pytest.mark.parametrize("statements", [
    ("std::string q = \"SELECT \" \"1\";", "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    ("std::string q = \"SELECT 1\";", "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    ("int n = a + b;", "std::string q = \"SELECT 1\";", "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    ("const char* q = flag ? \"SELECT 1\" : \"SELECT 2\";", "sqlite3_exec(db, q, nullptr, nullptr, nullptr);"),
    ("const std::string q = std::string(\"SELECT 1\") + \";\";", "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    ("std::string q = \"SELECT \" + std::string{\"1\"};", "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    ("std::string q = std::string_view(\"SELECT 1\") + std::wstring(L\";\");",
     "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    ("std::string q = \"SELECT \" + std::string(\"1\") + \";\";", "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    ("std::string q{\"SELECT \" + std::string(\"1\")};", "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    ("sqlite3_exec(db, (\"SELECT \" + std::string(\"1\")).c_str(), nullptr, nullptr, nullptr);",),
    # review round 1, tdd M9: a wrapped literal ended by a , (the next argument)
    ("std::string q = pick(\"SELECT \" + std::string(\"1\"), 2);", "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
])
def test_sql_set_from_literals_is_not_built_text(statements):
    """behaviour round 2, L3: a string literal wrapped in std::string(...), std::string{...}, std::string_view(...) or
    std::wstring(...) counts as a literal operand of +. Mutant: any operand other than a bare literal builds text"""
    assert _names(_body(*statements)) == []


@pytest.mark.parametrize("statements", [
    ("std::string q = std::string(\"SELECT \") + name;", "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    ("std::string q = std::string(prefix) + \";\";", "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    ("std::string q = \"SELECT \" + std::string(name);", "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    ("std::string q = \"SELECT \" + std::string(\"x\").append(name);",
     "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    ("std::string q = \"SELECT \" + std::string{\"x\"} .append(name) + \";\";",
     "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    ("std::string q = to_string(\"SELECT 1\") + \";\";", "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    ("std::string q = my::string(\"SELECT 1\") + \";\";", "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    # review round 1, tdd M9: += or ++ after a wrapped literal: the operand does not end there
    ("std::string q = \"SELECT \" + std::string(\"x\") += name;", "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
    ("std::string q = \"SELECT \" + std::string(\"x\") ++ + name;", "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"),
])
def test_a_wrapped_value_is_still_built_text(statements):
    """L3: only a wrapped literal counts as a literal; a wrapped variable or a value beside a wrapped literal builds
    the text. A wrapped literal on the right of + counts only when the operand ends after it (round 3, L1:
    std::string("x").append(name) is a value), and on the left only when no name character or :: stands before it
    (round 3, L3: to_string("SELECT 1") and my::string("SELECT 1") are calls of other functions). Mutants: any
    std::string(...) operand counts as a literal; the right operand anchored only at its start; the left operand's
    word boundary removed"""
    assert _names(_body(*statements)) == ["sql with built text"]


EXEC = "sqlite3_exec(db, q.c_str(), nullptr, nullptr, nullptr);"


@pytest.mark.parametrize("statements", [
    ("std::string q = std::format(\"SELECT * FROM t WHERE n = '{}'\", name);", EXEC),
    ("std::string q = fmt::format(\"SELECT * FROM t WHERE n = '{}'\", name);", EXEC),
    ("auto q = ::fmt::format(FMT_STRING(\"SELECT {}\"), name);", EXEC),
    ("std::string q;", "q = absl::StrFormat(\"SELECT * FROM t WHERE n = '%s'\", name);", EXEC),
    ("const std::string q = absl::StrCat(\"SELECT * FROM t WHERE n = '\", name, \"'\");", EXEC),
    ("std::string q{absl::StrCat(prefix, \" WHERE 1\")};", EXEC),
    ("std::string q(absl::Substitute(\"SELECT * FROM t WHERE n = '$0'\", name));", EXEC),
    ("sqlite3_exec(db, std::format(\"SELECT {}\", name).c_str(), nullptr, nullptr, nullptr);",),
    ("mysql_query(conn, absl::StrCat(\"SELECT \", n).c_str());",),
    ("PQexec(conn, fmt::format(\"SELECT {}\", id).c_str());",),
])
def test_formatted_text_from_values_is_built_text(statements):
    """Follow-up item 23: std::format, fmt::format, absl::StrFormat, absl::StrCat and absl::Substitute with an
    argument that is not literal (by the literal-format rule) build the statement, in the argument itself or in the
    initializer or assignment of the variable it reads. Mutant: formatted text is never read as built"""
    assert _names(_body(*statements)) == ["sql with built text"]


@pytest.mark.parametrize("statements", [
    ("std::string q = std::format(\"SELECT 1\");", EXEC),
    ("std::string q = fmt::format(\"SELECT {}\", \"1\");", EXEC),
    ("std::string q = absl::StrCat(\"SELECT * FROM \", TABLE);", EXEC),
    ("std::string q = absl::Substitute(\"SELECT $0\", kTable ? \"a\" : \"b\");", EXEC),
    ("std::string q = mylib::format(\"SELECT {}\", name);", EXEC),
    ("std::string q = x.fmt::format(\"SELECT {}\", name);", EXEC),
    ("std::string q = std::format_to(out, \"SELECT {}\", name);", EXEC),
    ("std::string q = absl::StrJoin(parts, \",\");", EXEC),
    ("std::string q = \"SELECT 1\";", "std::string log = std::format(\"ran {}\", q);", EXEC),
])
def test_formatted_text_from_literals_or_other_calls_is_not_built_text(statements):
    """The bounded list only (other names, member calls and other qualifiers count for nothing), and a call whose
    arguments are all literal (FMT_STRING(\"...\"), an all-caps constant, a conditional of literals) is safe"""
    assert _names(_body(*statements)) == []


@pytest.mark.parametrize("statements", [
    ("const char* av[] = {\"sh\", \"-c\", cmd, nullptr};", "execvp(\"sh\", (char**)av);"),
    ("const char* av[] = {\"sh\", \"-c\", cmd, nullptr};", "execvp(\"sh\", (char* const*)av);"),
    ("const char* av[] = {\"sh\", \"-c\", cmd, nullptr};", "execv(\"/bin/sh\", (char *const *) av);"),
    ("const char* av[] = {\"sh\", \"-c\", cmd, nullptr};", "execvp(\"sh\", const_cast<char**>(av));"),
    ("std::string line = \"cmd.exe /c \" + name;",
     "CreateProcessA(nullptr, (LPSTR)line.c_str(), nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi);"),
    ("std::string q;", "q += name;", "sqlite3_exec(db, (const char*)q.c_str(), nullptr, nullptr, nullptr);"),
    ("std::string q;", "q += name;", "sqlite3_exec(db, (q).c_str(), nullptr, nullptr, nullptr);"),
])
def test_a_cast_before_an_argument_is_skipped(statements):
    """Addendum 8 item 3: a C-style cast ((char**)argv, (char* const*)argv) or a named cast before the variable an
    argument reads is skipped (behaviour-C finding 6), and a parenthesized name followed by . is no cast. Mutants:
    the old reading takes the cast's type as the name; a cast without the check of what follows it reads (q) as
    one"""
    assert len(_names(_body(*statements))) == 1


@pytest.mark.parametrize("argument, name", [
    ("dynamic_cast<const Query&>(q).text()", "q"),
    ("std::bit_cast<char**>(av)", "av"),
    ("::std::bit_cast<char**>(av)", "av"),
    ("std :: bit_cast < char ** > ( av )", "av"),
    ("reinterpret_cast<std::add_pointer_t<char*>>(av)", "av"),
    ("static_cast<std::basic_string<char, std::char_traits<char>>&>(q).c_str()", "q"),
    ("static_cast<void(*)(int)>(f)", "f"),
    ("(void(*)(int))f", "f"),
    ("(int (*)(const char*, std::size_t))fn", "fn"),
    ("(char** (&)(void)) av", "av"),
    ("(std::vector<char*>*)av", "av"),
    ("static_cast<decltype(a < b)>(x)", "x"),  # review round 1, tdd L7: < and > inside parentheses are no brackets
    ("static_cast<decltype(a > b)>(x)", "x"),
])
def test_the_cast_forms_are_passed_over(argument, name):
    """Follow-up item 23: dynamic_cast, std::bit_cast, nested template arguments and parenthesised function-pointer
    types are read as casts before the variable an argument reads (rework R3, left for the wishlist). Mutants: the
    three named casts only; template arguments without nesting; a C-style cast closed at its first )"""
    assert _cpp_leading_name(argument, 0, len(argument)) == name


@pytest.mark.parametrize("argument, name", [
    ("(get(x))(y)", "get"),
    ("(f(x)).c_str()", "f"),
    ("(void(*)(int))", "void"),
    ("my_cast<char**>(av)", "my_cast"),
    ("obj.dynamic_cast_of(av)", "obj"),
])
def test_what_is_no_cast_stays_read_as_before(argument, name):
    assert _cpp_leading_name(argument, 0, len(argument)) == name


@pytest.mark.parametrize("statements", [
    ("const char* av[] = {\"sh\", \"-c\", cmd, nullptr};", "execvp(\"sh\", std::bit_cast<char**>(av));"),
    ("const char* av[] = {\"sh\", \"-c\", cmd, nullptr};",
     "execvp(\"sh\", reinterpret_cast<std::add_pointer_t<char*>>(av));"),
    ("const char* av[] = {\"sh\", \"-c\", cmd, nullptr};", "execvp(\"sh\", (char** (*)(int))av);"),
    ("std::string q;", "q += name;", "sqlite3_exec(db, dynamic_cast<const std::string&>(q).c_str(), 0, 0, 0);"),
    ("std::string line = \"cmd.exe /c \" + name;",
     "CreateProcessA(nullptr, static_cast<std::vector<char>::pointer>(line), 0, 0, 0, 0, 0, 0, &si, &pi);"),
])
def test_a_named_cast_or_a_function_pointer_cast_before_an_argument_is_skipped(statements):
    assert len(_names(_body(*statements))) == 1


def test_a_cast_alone_is_no_finding():
    """The cast forms are read only where a rule reads an argument; a cast is never reported by itself"""
    assert _names(_body("auto p = std::bit_cast<char*>(x);", "auto q = dynamic_cast<A*>(p);",
                        "auto g = (void(*)(int))f;", "auto r = reinterpret_cast<std::add_pointer_t<char>>(v);")) == []


@pytest.mark.parametrize("statements", [
    ("const char* av[] = {\"sh\", \"script.sh\", nullptr};", "execvp(\"sh\", (char**)av);"),
    ("std::string q = \"SELECT 1\";", "sqlite3_exec(db, (query).c_str(), nullptr, nullptr, nullptr);"),
])
def test_a_cast_before_a_safe_argument_stays_safe(statements):
    assert _names(_body(*statements)) == []


@pytest.mark.parametrize("statement", [
    "execlp(\"sh\", \"sh\", \"-ec\", cmd, nullptr);",
    "execl(\"/bin/bash\", \"bash\", \"-xc\", cmd, nullptr);",
])
def test_a_flag_cluster_holding_c_runs_a_shell(statement):
    """behaviour-C finding 11: sh -ec runs its argument as a command as sh -c does. Mutant: only an exact -c"""
    assert _names(_body(statement)) == ["shell command"]


@pytest.mark.parametrize("statement", [
    "execlp(\"sh\", \"sh\", \"--norc\", \"script.sh\", nullptr);",
    "execlp(\"sh\", \"sh\", \"-e\", \"script.sh\", nullptr);",
])
def test_flags_without_c_run_no_command(statement):
    assert _names(_body(statement)) == []


@pytest.mark.parametrize("statement", [
    "scanf(\"%*s %d\", &x);",
    "scanf(\"%%s %d\", &x);",
    "sscanf(line, \"100%% %d\", &x);",
])
def test_scanf_without_a_written_string_is_safe(statement):
    """%*s writes nothing and %% is a literal percent sign (behaviour-C finding 11). Mutant: the old rule reports
    the first two lines"""
    assert _names(_body(statement)) == []


@pytest.mark.parametrize("statement", ["scanf(\"%%%s\", s);", "scanf(\"%*d %s\", s);", "scanf(\"%1$s\", s);"])
def test_scanf_with_a_written_string_after_those_is_reported(statement):
    assert _names(_body(statement)) == ["unbounded write"]


@pytest.mark.parametrize("statement", [
    "scanf(\"%[a-z]\", s);",
    "sscanf(line, \"%[^\\n]\", s);",
    "fscanf(f, \"%d %l[^,]\", &n, s);",
    "scanf(\"%1$[a-z]\", s);",
    "scanf(\"%%%[a-z]\", s);",
])
def test_scanf_with_a_scanset_without_a_field_width_is_reported(statement):
    """Follow-up item 23: a scanset conversion (%[a-z], %[^\\n]) writes a string as %s does, so without a field width
    it is an unbounded write. Mutant: only %s counts"""
    assert _names(_body(statement)) == ["unbounded write"]


@pytest.mark.parametrize("statement", [
    "scanf(\"%20[a-z]\", s);",
    "scanf(\"%*[a-z] %d\", &n);",
    "scanf(\"%%[a-z]\");",
    "sscanf(line, \"%1$20[^\\n]\", s);",
])
def test_scanf_with_a_bounded_or_suppressed_scanset_is_safe(statement):
    assert _names(_body(statement)) == []


def test_a_static_definition_in_the_checked_file_silences_its_own_call():
    """behaviour-C finding 12: the call resolves to the file's own global function whatever its linkage; another
    file's static definition still silences nothing (above). Mutant: only exported definitions count"""
    code = "static int system(const char* cmd) {\n  return 0;\n}\n" + _body("system(cmd);", "std::system(cmd);")
    assert _calls(code) == [(6, _message("shell command"), SHELL)]
    inline = "inline int system(const char* cmd) {\n  return 0;\n}\n" + _body("system(cmd);")
    assert _calls(inline) == []
    declared = "static int system(const char* cmd);\n" + _body("system(cmd);")
    assert _names(declared) == ["shell command"]
    namespaced = "namespace n {\nstatic int system(const char* cmd) {\n  return 0;\n}\n}\n" + _body("system(cmd);")
    assert _names(namespaced) == ["shell command"]
