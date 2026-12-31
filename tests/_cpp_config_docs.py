"""The shared header of tests/test_cpp_config_docs.py and its parts, split out of tests/test_cpp_config_docs.py:
CONFIG.md, the skipped-check notes and the suggestions of the dangerous calls, and the helpers that hold no assert
(`_line` and `_resolution`, which reads through it, stay in tests/test_cpp_config_docs.py)."""
from pathlib import Path

from headrace.checkers.naming import NamingChecker
from headrace.checkers.patterns import ForbiddenPatternChecker
from headrace.cpp_projects import CppProjectIndex


ROOT = Path(__file__).resolve().parents[1]
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")


OUTSIDE_NOTE = "all checks (the project language is <language>; set --language cpp to check C++ files)"
INSTALL_NOTE = ("function length for C++ (install the tree-sitter extra: '/path/to/headrace[tree-sitter]' "
                "with pip install, pipx install --force or uv tool install)")
UNREADABLE_NOTE = "function length for C++ (tree-sitter could not read N functions of this file)"
SHELL_SUGGESTION = ("run the program directly with execv or CreateProcess and an argument array, without a shell, and "
                    "validate every argument")
DLOPEN_SUGGESTION = "load only libraries from a fixed, verified location, or link them at build time"
SQL_SUGGESTION = "use a literal statement with bound parameters (sqlite3_bind, mysql_stmt_bind_param or PQexecParams)"
UNBOUNDED_SUGGESTION = ("use a bounded call (fgets, strncpy, snprintf with the buffer size, or std::string) and check "
                        "the length")
FORMAT_SUGGESTION = 'pass a literal format string and the value as an argument (printf("%s", text))'
NO_TESTS = "test_presence:\n  enabled: false\n"


def _config_section(number):
    start = CONFIG.index(f"\n## {number}. ")
    return CONFIG[start:CONFIG.index("\n## ", start + 1)]


def _cells(row):
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _cpp_project(root: Path, files: dict, rules: str = NO_TESTS) -> Path:
    return _write(root, {"CMakeLists.txt": "project(app CXX)\n", ".headrace/rules.yaml": rules, **files})


def _messages(guard, path, kind):
    return [(v.line, v.message) for v in guard.check_file(path).violations if v.type == kind]


def _index(paths, model=None):
    model = model if model is not None else {"include_roots": ["include", "src", "."], "cmake_roots": ["tools"],
                                             "databases": {}, "files": {}}
    return CppProjectIndex(model, [{"path": path, "imports": []} for path in paths])


def _names(code, path="src/a.cpp", config=None):
    return [(v.line, v.message.split(" does not")[0]) for v in NamingChecker(config or {}, "cpp").check(code, path)]


def _calls(code, path="src/a.cpp", project_map=None):
    checker = ForbiddenPatternChecker({"dangerous_calls": True})
    return [(v.line, v.message, v.suggestion) for v in checker.check(code, "cpp", file_path=path,
                                                                       project_map=project_map)]


def _kinds(code, path="src/a.cpp"):
    return [message.split("'")[1] for _, message, _ in _calls(code, path)]
