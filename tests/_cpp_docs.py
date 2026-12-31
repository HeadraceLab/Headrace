"""The shared header of tests/test_cpp_docs.py and its parts, split out of tests/test_cpp_docs.py: GUIDE.md and
CONFIG.md, the notes, the solution samples, and the helpers that hold no assert (`_line`, `_export_links` and the
helpers that read through `_line` stay in tests/test_cpp_docs.py, and so does the `cpp_grammar` fixture, which each
test file that uses it defines)."""
import re
from pathlib import Path

from headrace import Headrace
from headrace.checkers.naming import NamingChecker
from headrace.checkers.patterns import ForbiddenPatternChecker


ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")


OUTSIDE_NOTE = "all checks (the project language is <language>; set --language cpp to check C++ files)"
UNREADABLE_NOTE = "function length for C++ (tree-sitter could not read N functions of this file)"
NO_TESTS = "test_presence:\n  enabled: false\n"
SLN_VCXPROJ = ('Project("{8BC9CEB8-8B4A-11D0-8D11-00A0C91BC942}") = "App", "App\\App.vcxproj", "{1}"\nEndProject\n')
SLN_CSPROJ = ('Project("{FAE04EC0-301F-11D3-BF4B-00C04F79EFBC}") = "Lib", "Lib\\Lib.csproj", "{2}"\nEndProject\n')


def _section(text, heading):
    start = text.index(heading)
    level = len(heading) - len(heading.lstrip("#"))
    following = re.search(r"^#{1,%d} " % level, text[start + len(heading):], re.M)
    return text[start:start + len(heading) + (following.start() if following else len(text))]


def _cells(row):
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def _readme_languages():
    return _section(README, "## Supported languages")


def _paragraph(start):
    return next(p for p in _readme_languages().split("\n\n") if p.startswith(start))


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


def _names(code, path="src/a.cpp"):
    return [(v.line, v.message.split(" does not")[0]) for v in NamingChecker({}, "cpp").check(code, path)]


def _kinds(code, path="src/a.cpp"):
    checker = ForbiddenPatternChecker({"dangerous_calls": True})
    return [v.message.split("'")[1] for v in checker.check(code, "cpp", file_path=path)]


def _long(tmp_path, code):
    root = _cpp_project(tmp_path, {"src/a.cpp": code}, "size:\n  max_function_lines: 5\n" + NO_TESTS)
    result = Headrace(str(root)).check_file("src/a.cpp")
    return [(v.line, v.message.split(" exceeds")[0]) for v in result.violations if v.type == "size"], \
        result.skipped_checks


BODY = "".join(f"  x += {i};\n" for i in range(6))
