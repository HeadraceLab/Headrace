"""Round 4, K3: type declaration and stub files (.d.ts, .d.mts, .d.cts, .pyi) are excluded from duplicate detection.

JS libraries commonly pair an index.js implementation with a hand-written index.d.ts declaration; Python packages commonly pair mod.py with a mod.pyi stub.
Every function in a declaration file has the same name as its implementation, so counting them as duplicate functions would block the implementation file (and the declaration file itself).
Declaration files take part in duplicate detection neither as a source of duplicates nor as files being checked; real duplicates are reported as usual.
"""
import json
import sys

import pytest

from headrace import Headrace, cli
from headrace.checkers import base
from headrace.checkers.duplication import DuplicationChecker
from headrace.checkers.coverage import TestCoverageChecker

NAMES = ["formatDate", "parseDate", "addDays", "diffDays", "isWeekend", "startOfMonth"]


def _js_impl():
    return "".join(f"function {n}(a) {{ return a }}\n" for n in NAMES) + \
        "module.exports = { " + ", ".join(NAMES) + " }\n"


def _js_decl():
    return "".join(f"export declare function {n}(a: any): any;\n" for n in NAMES)


def _js_library(root, impl="index.js", decl="index.d.ts", tsconfig=False):
    (root / "package.json").write_text('{"name": "datelib", "types": "%s"}\n' % decl, encoding="utf-8")
    if tsconfig:
        (root / "tsconfig.json").write_text("{}\n", encoding="utf-8")
    (root / impl).write_text(_js_impl(), encoding="utf-8")
    (root / decl).write_text(_js_decl(), encoding="utf-8")
    (root / "test").mkdir()
    (root / "test" / ("index.test" + impl[impl.rfind("."):])).write_text("require('../index')\n", encoding="utf-8")
    return root


def _dup(result):
    return [v for v in result.violations if v.type == "duplication"]


def run_cli(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out


# ---------- Detection ----------

@pytest.mark.parametrize("path", [
    "index.d.ts", "types/index.d.mts", "lib/x.d.cts", "INDEX.D.TS", "src/a.d.css.ts",
    "pkg/mod.pyi", "pkg/MOD.PYI", "index.d.ts::$DATA", "pkg/mod.pyi.",
])
def test_declaration_files(path):
    assert base.is_declaration_file(path)


@pytest.mark.parametrize("path", [
    "index.ts", "index.js", "d.ts", "pkg/mod.py", "index.d.js", "index.dts", "a.d.tsx", "a.pyw", "",
    "types.d/index.ts",
])
def test_not_declaration_files(path):
    assert not base.is_declaration_file(path)


# ---------- JS / TS libraries: implementation + declaration ----------

@pytest.mark.parametrize("impl,decl,tsconfig", [
    ("index.js", "index.d.ts", False),
    ("index.mjs", "index.d.mts", False),
    ("index.cjs", "index.d.cts", False),
    ("index.js", "index.d.ts", True),
    ("index.ts", "index.d.ts", True),
])
def test_js_library_with_declarations_is_not_blocked(tmp_path, impl, decl, tsconfig):
    root = _js_library(tmp_path, impl, decl, tsconfig)
    guard = Headrace(str(root))
    for target in (impl, decl):
        result = guard.check_file(target)
        assert _dup(result) == [], (target, [v.message for v in _dup(result)])
        assert result.go_ahead, (target, result.summary)
    new = guard.check_new_code(impl, _js_impl() + "function extra(b) { return b }\n")
    assert _dup(new) == [] and new.go_ahead, new.summary


def test_cli_directory_check_passes_js_library(tmp_path, monkeypatch, capsys):
    root = _js_library(tmp_path)
    code, out = run_cli(["check", ".", "--format", "json"], monkeypatch, capsys, root)
    data = json.loads(out)
    assert code == 0, out
    assert data["go_ahead"] is True
    assert all(f["go_ahead"] for f in data["files"]), data["files"]


def test_cli_single_file_check_passes_js_library(tmp_path, monkeypatch, capsys):
    root = _js_library(tmp_path)
    code, out = run_cli(["check", "index.js", "--format", "json"], monkeypatch, capsys, root)
    assert code == 0, out
    assert json.loads(out)["go_ahead"] is True


def test_real_js_duplicates_are_still_reported(tmp_path):
    """Duplicates between two implementation files are reported as usual (also when a declaration file is present)."""
    root = _js_library(tmp_path)
    (root / "other.js").write_text("function formatDate(x) { return x }\n", encoding="utf-8")
    guard = Headrace(str(root))
    dup = _dup(guard.check_file("other.js"))
    assert len(dup) == 1 and "index.js" in dup[0].message and "index.d.ts" not in dup[0].message


# ---------- Python: implementation + .pyi stub ----------

def _python_package(root):
    pkg = root / "pkg"
    pkg.mkdir()
    body = "".join(f"def func_{i}(a):\n    return a\n\n\n" for i in range(6))
    stub = "".join(f"def func_{i}(a: int) -> int: ...\n" for i in range(6))
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "mod.py").write_text(body, encoding="utf-8")
    (pkg / "mod.pyi").write_text(stub, encoding="utf-8")
    (root / "tests").mkdir()
    (root / "tests" / "test_mod.py").write_text("import pkg.mod\n", encoding="utf-8")
    return root


def test_python_stub_is_not_a_duplicate(tmp_path):
    root = _python_package(tmp_path)
    guard = Headrace(str(root), language="python")
    for target in ("pkg/mod.py", "pkg/mod.pyi"):
        result = guard.check_file(target)
        assert _dup(result) == [], (target, [v.message for v in _dup(result)])
        assert result.go_ahead, (target, result.summary)
    new = guard.check_new_code("pkg/mod.py", (root / "pkg" / "mod.py").read_text() + "def extra():\n    pass\n")
    assert _dup(new) == [] and new.go_ahead


def test_python_real_duplicates_are_still_reported(tmp_path):
    root = _python_package(tmp_path)
    (root / "pkg" / "other.py").write_text("def func_0(a):\n    return a\n", encoding="utf-8")
    guard = Headrace(str(root), language="python")
    dup = _dup(guard.check_file("pkg/other.py"))
    assert len(dup) == 1 and "pkg/mod.py" in dup[0].message and ".pyi" not in dup[0].message


# ---------- Checker level (independent of whether the scanner collected declaration files) ----------

@pytest.mark.parametrize("language,impl,decl,decl_code", [
    ("javascript", "index.js", "index.d.ts", "export declare function render(a: any): any;\n"),
    ("typescript", "index.ts", "index.d.mts", "export declare function render(a: any): any;\n"),
    ("python", "pkg/mod.py", "pkg/mod.pyi", "def render(a: int) -> int: ...\n"),
])
def test_duplication_checker_ignores_declarations_both_ways(language, impl, decl, decl_code):
    project_map = {"files": [
        {"path": impl, "functions": ["render"], "top_level_functions": ["render"]},
        {"path": decl, "functions": ["render"], "top_level_functions": ["render"]},
    ]}
    checker = DuplicationChecker(language)
    impl_code = "def render(a):\n    return a\n" if language == "python" else "function render(a) { return a }\n"
    # Declaration files are not a source of duplicates
    assert checker.check(impl_code, project_map, current_file=impl) == []
    # Declaration files themselves are not checked for duplicates either
    assert checker.check(decl_code, project_map, current_file=decl) == []


def test_legacy_functions_map_ignores_declarations():
    """In the old format (only a functions mapping), names attributed to declaration files likewise do not count as a source of duplicates."""
    project_map = {"functions": {"render": {"file": "index.d.ts", "lines": 1}}}
    checker = DuplicationChecker("javascript")
    assert checker.check("function render(a) { return a }\n", project_map, current_file="index.js") == []


# ---------- Coverage check: no declaration file requires a test ----------

@pytest.mark.parametrize("name", ["index.d.ts", "index.d.mts", "index.d.cts", "mod.pyi"])
def test_declarations_need_no_tests(tmp_path, name):
    checker = TestCoverageChecker(tmp_path, "typescript" if name.endswith("ts") else "python", gitignore=None)
    assert checker.check(name) == []
