"""The shared header of tests/test_cpp_api_docs.py and its parts, split out of tests/test_cpp_api_docs.py: the four
documents and pyproject.toml, the C++ skipped-check sentences, the sample project, and the helpers that hold no
assert (`_line` and `_entry`, which do, stay in tests/test_cpp_api_docs.py)."""
import json
import re
from pathlib import Path

from headrace.core import CPP_FILE_OUTSIDE_CPP_PROJECT, FUNCTION_LENGTH_SKIPS

import _changelog


ROOT = Path(__file__).resolve().parents[1]
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
TESTING = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
CONTRIBUTING = (ROOT / "docs" / "CONTRIBUTING.md").read_text(encoding="utf-8")
PYPROJECT = (ROOT / "pyproject.toml").read_text(encoding="utf-8")

OUTSIDE_NOTE = CPP_FILE_OUTSIDE_CPP_PROJECT.format(language="<language>")
CPP_SKIPS = FUNCTION_LENGTH_SKIPS["C++"]


def _section(text, heading):
    start = text.index(heading)
    level = len(heading) - len(heading.lstrip("#"))
    following = re.search(r"^#{1,%d} " % level, text[start + len(heading):], re.M)
    return text[start:start + len(heading) + (following.start() if following else len(text))]


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _measures_cpp() -> bool:
    """Whether this installation measures C++ functions (tree-sitter with its C++ grammar, here and in the worker)"""
    from headrace.tree_sitter_parser import get_tree_sitter_parser
    parser = get_tree_sitter_parser()
    return parser.is_available() and parser.supports_file("a.cpp")


HEADER = ("#pragma once\n#include <string>\n\nnamespace app {\n\nconstexpr int kMaxLines = 50;\n\nclass Order {\n"
          "public:\n    explicit Order(int id);\n    std::string label() const;\n};\n\n}  // namespace app\n")
ORDER = ('#include "app/order.hpp"\n#include <vector>\n#ifdef _WIN32\n#include <windows.h>\n#endif\n\n'
         "namespace app {\n\nenum class Kind { Admin, Guest };\n\nOrder::Order(int id) {\n}\n\n"
         'std::string Order::label() const {\n    return "order";\n}\n\n#ifdef _WIN32\nint open_port(int number) {\n'
         "    return number;\n}\n#endif\n\n}  // namespace app\n")
PROJECT = {"CMakeLists.txt": "project(app CXX)\nadd_library(app src/order.cpp)\n",
           "include/app/order.hpp": HEADER, "src/order.cpp": ORDER}


def _database_project(tmp_path):
    root = _write(tmp_path, dict(PROJECT, **{
        "modules/net/CMakeLists.txt": "add_library(net socket.cpp)\n",
        "modules/net/socket.cpp": '#include "socket.h"\nint net_open() { return 0; }\n',
        "modules/net/socket.h": "int net_open();\n",
        "tools/gen/CMakeLists.txt": "add_executable(gen main.cpp)\n",
        "tools/gen/main.cpp": "int main() { return 0; }\n"}))
    base = root.resolve()
    (root / "build").mkdir()
    (root / "build" / "compile_commands.json").write_text(json.dumps([
        {"directory": f"{base}/build", "file": f"{base}/src/order.cpp",
         "command": f"c++ -I{base}/include -c {base}/src/order.cpp"},
        {"directory": f"{base}/build", "file": f"{base}/modules/net/socket.cpp",
         "command": f"c++ -I{base}/include -I{base}/modules/net -c {base}/modules/net/socket.cpp"}]), encoding="utf-8")
    return root


def _unreleased(kind):
    """The entries of that kind in every section above 0.1.1: [Unreleased] and 0.1.2"""
    return _changelog.since("internal 0.1.1", kind)
