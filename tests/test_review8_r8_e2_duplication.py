"""Review round 8, E2-1: both sides of duplicate detection use the same definition.

Previously the file being checked contributed only the defs written directly in the module body, while
other files contributed the top_level_functions of the scan result (module-level definitions, including
defs inside compound statements such as if/elif/else, try/except/else/finally, with and for/while).
So when a.py defined shared inside a try and b.py defined shared at the top level, checking b.py
reported a duplicate but checking a.py did not.

Both sides now take "functions defined at module level": including definitions inside module-level
compound statements, excluding definitions inside class bodies and function bodies (methods, closures,
nested classes). The checked file and the scan result use the same walk
(scanner.module_level_function_nodes).
"""
import textwrap

import pytest

from headrace import Headrace
from headrace.checkers.duplication import DuplicationChecker
from headrace.scanner import ProjectScanner

TOP = "def shared():\n    return 1\n"

# definitions inside module-level compound statements: all count as module-level functions
WRAPPED = {
    "if": "if True:\n    def shared():\n        return 1\n",
    "elif": "import os\nif os.name == 'x':\n    pass\nelif os.name == 'y':\n    def shared():\n        return 1\n",
    "else": "import os\nif os.name == 'x':\n    pass\nelse:\n    def shared():\n        return 1\n",
    "try": "try:\n    def shared():\n        return 1\nexcept ImportError:\n    pass\n",
    "except": "try:\n    from fastlib import shared\nexcept ImportError:\n    def shared():\n        return 1\n",
    "try-else": "try:\n    import json\nexcept ImportError:\n    pass\nelse:\n    def shared():\n        return 1\n",
    "finally": "try:\n    pass\nfinally:\n    def shared():\n        return 1\n",
    "with": "import contextlib\nwith contextlib.suppress(Exception):\n    def shared():\n        return 1\n",
    "for": "for _i in range(1):\n    def shared():\n        return 1\n",
    "while": "while True:\n    def shared():\n        return 1\n    break\n",
    "async-def-in-if": "if True:\n    async def shared():\n        return 1\n",
    "nested-if-try": "if True:\n    try:\n        def shared():\n            return 1\n    except Exception:\n        pass\n",
    "match": "match 1:\n    case 1:\n        def shared():\n            return 1\n",
}

# definitions inside class bodies and function bodies: neither side counts them
INNER = {
    "method": "class Box:\n    def shared(self):\n        return 1\n",
    "closure": "def outer():\n    def shared():\n        return 1\n    return shared\n",
    "method-of-class-in-if": "if True:\n    class Box:\n        def shared(self):\n            return 1\n",
    "closure-in-try": "try:\n    def outer():\n        def shared():\n            return 1\n        return shared\nexcept Exception:\n    pass\n",
}


def _project(root, files):
    root.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    for rel, code in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(code, encoding="utf-8")
    return root


def _dup_names(result):
    return sorted(v.message.split("'")[1] for v in result.violations if v.type == "duplication")


@pytest.mark.parametrize("kind", sorted(WRAPPED))
def test_definitions_in_module_level_blocks_count_on_both_sides(tmp_path, kind):
    root = _project(tmp_path / "proj", {"pkg/a.py": WRAPPED[kind], "pkg/b.py": TOP})
    guard = Headrace(str(root), language="python")
    guard.scan_project()
    from_a = guard.check_file("pkg/a.py")
    from_b = guard.check_file("pkg/b.py")
    assert _dup_names(from_b) == ["shared"], from_b.violations
    assert _dup_names(from_a) == ["shared"], (kind, from_a.violations)
    violation = next(v for v in from_a.violations if v.type == "duplication")
    assert "pkg/b.py" in violation.message
    # the line number is the line of the def
    def_line = next(i for i, line in enumerate(WRAPPED[kind].splitlines(), 1) if "def shared" in line)
    assert violation.line == def_line


@pytest.mark.parametrize("kind", sorted(WRAPPED))
def test_new_code_with_definition_in_block_is_compared(tmp_path, kind):
    """check_new_code (the pre-write check of pre_flight_check and safe_write) and check_file use the same definition"""
    root = _project(tmp_path / "proj", {"pkg/b.py": TOP})
    guard = Headrace(str(root), language="python")
    guard.scan_project()
    assert _dup_names(guard.check_new_code("pkg/new.py", WRAPPED[kind])) == ["shared"]


@pytest.mark.parametrize("kind", sorted(INNER))
def test_definitions_inside_classes_and_functions_count_on_neither_side(tmp_path, kind):
    root = _project(tmp_path / "proj", {"pkg/a.py": INNER[kind], "pkg/b.py": TOP})
    guard = Headrace(str(root), language="python")
    guard.scan_project()
    assert _dup_names(guard.check_file("pkg/a.py")) == []
    assert _dup_names(guard.check_file("pkg/b.py")) == []


def test_duplication_is_symmetric_across_a_mixed_corpus(tmp_path, monkeypatch):
    """For any two files: a reports b as a duplicate if and only if b reports a"""
    monkeypatch.setattr(DuplicationChecker, "MAX_LISTED_FILES", 1000)  # list every file in the message
    files = {f"pkg/w_{kind.replace('-', '_')}.py": code for kind, code in WRAPPED.items()}
    files.update({f"pkg/i_{kind.replace('-', '_')}.py": code for kind, code in INNER.items()})
    files["pkg/top.py"] = TOP
    files["pkg/mixed.py"] = textwrap.dedent("""\
        import os
        if os.name == "nt":
            def helper():
                return 1
        else:
            def helper():
                return 2
        def other():
            def helper():
                return 3
            return helper
        """)
    files["pkg/helper_top.py"] = "def helper():\n    return 0\n"
    root = _project(tmp_path / "proj", files)
    guard = Headrace(str(root), language="python")
    project_map = guard.scan_project()
    checker = DuplicationChecker("python")
    reported = {}
    for rel in files:
        code = files[rel]
        found = set()
        for violation in checker.check(code, project_map, current_file=rel):
            others = violation.message.split(": ", 1)[1]
            found.update(part.strip() for part in others.split(",") if part.strip().startswith("pkg/"))
        reported[rel] = found
    for a, targets in reported.items():
        for b in targets:
            assert a in reported[b], f"{a} reports a duplicate with {b}, but {b} does not report {a}"
    assert reported["pkg/mixed.py"] == {"pkg/helper_top.py"}
    assert reported["pkg/helper_top.py"] == {"pkg/mixed.py"}


def test_checked_side_and_scanner_use_the_same_definitions(tmp_path):
    """The names taken from the checked file match the scan result's top_level_functions exactly (same walk, same order)"""
    code = "".join(WRAPPED.values()) + "".join(INNER.values()) + TOP
    code = code.replace("def shared", "def shared_x")  # the name does not matter
    root = _project(tmp_path / "proj", {"pkg/all.py": code})
    entry = ProjectScanner(root, "python", gitignore=None).scan()["files"][0]
    import ast
    names = [name for name, _ in DuplicationChecker._python_top_level(ast.parse(code))]
    assert names == entry["top_level_functions"]
