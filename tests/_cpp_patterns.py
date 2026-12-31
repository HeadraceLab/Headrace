"""The shared header of the C++ forbidden-pattern tests: the rules, the suggestions of the five kinds, the
project writer, the scan helper and the helpers that read the findings (split out of
tests/test_cpp_patterns.py for it and its part)."""
import os
import time

from headrace import Headrace
from headrace.checkers.patterns import ForbiddenPatternChecker

NO_TESTS = "test_presence:\n  enabled: false\n"
PRESET = "forbidden_patterns:\n  dangerous_calls: true\n" + NO_TESTS
SHELL = "run the program directly with execv or CreateProcess and an argument array, without a shell, and validate " \
        "every argument"
DLOPEN = "load only libraries from a fixed, verified location, or link them at build time"
SQL = "use a literal statement with bound parameters (sqlite3_bind, mysql_stmt_bind_param or PQexecParams)"
UNBOUNDED = "use a bounded call (fgets, strncpy, snprintf with the buffer size, or std::string) and check the length"
FORMAT = "pass a literal format string and the value as an argument (printf(\"%s\", text))"
KINDS = {"shell command": SHELL, "dlopen": DLOPEN, "sql with built text": SQL, "unbounded write": UNBOUNDED,
         "format string from values": FORMAT}


def _message(name):
    return f"forbidden pattern '{name}': dangerous call"


def _write(tmp_path, files, rules=PRESET):
    root = tmp_path / "proj"
    root.mkdir(parents=True, exist_ok=True)
    (root / "CMakeLists.txt").write_text("project(app CXX)\n", encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    past = time.time() - 3600
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (past, past))
    return root


def _found(result):
    return [(v.line, v.message) for v in result.violations if v.type == "pattern"]


def _calls(code, project_map=None, file_path="src/a.cc"):
    return [(v.line, v.message, v.suggestion) for v in ForbiddenPatternChecker({"dangerous_calls": True}).check(
        code, "cpp", file_path=file_path, project_map=project_map)]


def _names(code, project_map=None, file_path="src/a.cc"):
    return [message[len("forbidden pattern '"):-len("': dangerous call")] for _, message, _ in
            _calls(code, project_map, file_path)]


def _body(*statements):
    """The statements as the body of one function"""
    return "void run(const char* cmd, std::string name) {\n" + "".join(f"  {s}\n" for s in statements) + "}\n"


def _scan(tmp_path, files, rules=PRESET):
    guard = Headrace(str(_write(tmp_path, files, rules)))
    return guard
