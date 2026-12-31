"""The PHP scan entries built from the symbol recognizer (headrace.php_symbols), with and without tree-sitter
(split out of tests/test_php_symbols.py, whose docstring describes the recognizer)."""
import time
from pathlib import Path

import pytest

import _cache_tokens


# ---------- scan entries ----------

def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _scan(root: Path, use_tree_sitter: bool) -> dict:
    from headrace.scanner import ProjectScanner
    scanner = ProjectScanner(root, "php", gitignore=None)
    scanner._use_tree_sitter = use_tree_sitter and scanner._use_tree_sitter
    return scanner.scan()


MODEL = '''<?php
namespace App\\Models;

use App\\Contracts\\{HasName, HasId as Id};
use function App\\Support\\format;
use const App\\Support\\LIMIT;

require_once __DIR__ . '/../helpers.php';

const VERSION = 1;
define('APP_STARTED', true);

interface Named { const PREFIX = 'n'; }

final class User implements Named
{
    use HasName;
    public const TABLE = 'users';
    public function name(): string { return format($this->name); }
    public static function find(int $id): ?self { return null; }
}

function user_count(): int { return 0; }

if (!function_exists('legacy_helper')) {
    function legacy_helper() {}
}

$anonymous = new class { const ANON = 1; public function handle() {} };
'''


def test_scan_entry_of_a_php_file(tmp_path):
    from headrace.scanner import ProjectScanner
    root = _write(tmp_path, {"composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}}',
                             "src/Models/User.php": MODEL})
    for use_tree_sitter in (False, True):
        project_map = _scan(root, use_tree_sitter)
        entry = next(e for e in project_map["files"] if e["path"] == "src/Models/User.php")
        # Tree-sitter, when installed, measures each one-line function; without it every length is 0
        measured = int(use_tree_sitter and ProjectScanner(root, "php", gitignore=None)._use_tree_sitter)
        assert entry == {
            "path": "src/Models/User.php", "language": "php", "lines": MODEL.count("\n"),
            "namespace": "App\\Models",
            "functions": ["name", "find", "user_count", "legacy_helper", "handle"],
            "top_level_functions": ["user_count", "legacy_helper"],
            "classes": ["Named", "User"],
            # A namespace-level const as its name, a define as its fully qualified name with a leading \\, a class
            # constant as Type::NAME (class@anonymous for an anonymous class)
            "constants": ["VERSION", "\\APP_STARTED", "Named::PREFIX", "User::TABLE", "class@anonymous::ANON"],
            "exported_functions": [["user_count", "App\\Models"]],
            "exported_types": [["Named", "App\\Models"], ["User", "App\\Models"]],
            "generated": False,
            "function_lines": {name: measured for name in ("name", "find", "user_count", "legacy_helper", "handle")},
            "nested_functions": {}, "own_function_lines": {},
        }, use_tree_sitter
        assert project_map["imports"]["src/Models/User.php"] == [
            "App\\Contracts\\HasName", "App\\Contracts\\HasId", "function:App\\Support\\format",
            "const:App\\Support\\LIMIT", "../helpers.php"]


def test_a_test_file_and_a_generated_file_export_nothing(tmp_path):
    root = _write(tmp_path, {"composer.json": "{}", "tests/UserTest.php": "<?php\nclass UserTest {}\nfunction f() {}\n",
                             "src/Proxy.php": "<?php\n// @generated\nclass Proxy { public function load() {} }\n"})
    entries = {e["path"]: e for e in _scan(root, True)["files"]}
    assert entries["tests/UserTest.php"]["exported_types"] == [] == entries["tests/UserTest.php"]["exported_functions"]
    # A generated file keeps what it declares (the check leaves it out by its generated field) and is not measured
    assert entries["src/Proxy.php"]["generated"] is True
    assert entries["src/Proxy.php"]["exported_types"] == [["Proxy", ""]]
    assert entries["src/Proxy.php"]["function_lines"] == {"load": 0}


def test_the_data_after_a_halt_compiler_call_gives_no_finding(tmp_path):
    from headrace import Headrace
    rules = "forbidden_patterns:\n  dangerous_calls: true\n  custom:\n    - id: no-dump\n      regex: 'var_dump'\n"
    declared = "class Gen {} function genfn() {}"
    root = _write(tmp_path, {"composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}}', ".headrace/rules.yaml": rules,
                             "src/B/Gen.php": f"<?php namespace App; {declared}\n",
                             "src/A/Phar.php": f"<?php namespace App; __halt_compiler(); {declared} eval($x); `ls`;"
                                               " var_dump(1);\n"})
    guard = Headrace(str(root))
    for rel, kinds in (("src/A/Phar.php", ("duplication", "pattern", "test_presence")), ("src/B/Gen.php", ("duplication",))):
        found = [(v.type, v.message) for v in guard.check_file(rel).violations if v.type in kinds]
        assert found == [], (rel, found)
    entry = next(e for e in guard.scan_project()["files"] if e["path"] == "src/A/Phar.php")
    assert entry["functions"] == [] and entry["classes"] == [] and entry["exported_types"] == []


def test_functions_under_the_other_guard_forms_are_no_duplicates(tmp_path):
    from headrace import Headrace
    wordpress = "<?php\nif ( ! function_exists( 'theme_setup' ) ) :\n    function theme_setup() {}\nendif;\n"
    polyfill = "<?php\nif (\\PHP_VERSION_ID < 80000 && !function_exists('str_starts_with')) {\n" \
               "    function str_starts_with($a, $b) {}\n}\n"
    namespaced = "<?php\nnamespace App\\Support;\nif (!function_exists(__NAMESPACE__ . '\\money')) {\n    function money() {}\n}\n"
    files = {"composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}}', ".headrace/rules.yaml": "test_presence:\n  enabled: false\n"}
    for folder in ("a", "b"):
        files.update({f"src/{folder}/wp.php": wordpress, f"src/{folder}/poly.php": polyfill,
                      f"src/{folder}/money.php": namespaced})
    guard = Headrace(str(_write(tmp_path, files)))
    for rel in files:
        if rel.endswith(".php"):
            assert [v.message for v in guard.check_file(rel).violations if v.type == "duplication"] == [], rel


def test_other_languages_record_no_php_fields(tmp_path):
    root = _write(tmp_path, {"composer.json": "{}", "a.py": "def f():\n    return 1\n", "a.php": "<?php\nfunction f() {}\n"})
    for entry in _scan(root, False)["files"]:
        if entry["path"] == "a.py":
            for key in ("namespace", "constants", "exported_types", "exported_functions", "generated"):
                assert key not in entry, key


def _old_file(path: Path, text: str) -> None:
    import os
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    past = time.time() - 3600
    os.utime(path, (past, past))


def test_scan_caches_keep_the_php_fields(tmp_path):
    from headrace.scanning import ProjectScanning
    root = _write(tmp_path, {"composer.json": "{}"})
    _old_file(root / "src" / "A.php", "<?php\nnamespace App;\nconst LIMIT = 1;\nclass A {}\nfunction f() {}\n")
    for _ in range(2):
        for project_map in (ProjectScanning(root, "php", gitignore=None).project_map, ProjectScanning(root, "php", gitignore=None).scan_parallel()):
            entry = project_map["files"][0]
            assert entry["namespace"] == "App" and entry["constants"] == ["LIMIT"]
            assert entry["exported_types"] == [["A", "App"]] and entry["exported_functions"] == [["f", "App"]]
            assert entry["generated"] is False


def test_entries_of_the_earlier_php_extraction_are_parsed_again(tmp_path):
    from headrace.scanner import FileInfo
    from headrace.scanning import ProjectScanning
    root = _write(tmp_path, {"composer.json": "{}"})
    _old_file(root / "src" / "A.php", "<?php\nnamespace App;\nuse App\\Io\\Reader;\nfunction f() {}\n")
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        for key in ("namespace", "constants", "exported_types", "exported_functions", "generated"):
            entry.pop(key, None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        ProjectScanning(root, "php", gitignore=None).project_map
        ProjectScanning(root, "php", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(root, "php", gitignore=None).project_map, ProjectScanning(root, "php", gitignore=None).scan_parallel()):
        entry = project_map["files"][0]
        assert entry["namespace"] == "App" and entry["generated"] is False
        assert project_map["imports"]["src/A.php"] == ["App\\Io\\Reader"]


def test_entries_without_enum_cases_are_parsed_again(tmp_path):
    """An entry written before enum cases were recorded and before the walk went on after an unclosed #[ is not
    reused: the scan reads the file again"""
    from headrace.scanner import FileInfo
    from headrace.scanning import ProjectScanning
    root = _write(tmp_path, {"composer.json": "{}"})
    _old_file(root / "src" / "Suit.php", "<?php\nnamespace App;\nenum Suit { case Hearts; }\n#[A(\nfunction g() {}\n")
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        entry["constants"] = [c for c in entry.get("constants") or () if c != "Suit::Hearts"]
        entry["functions"] = [f for f in entry.get("functions") or () if f != "g"]
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        ProjectScanning(root, "php", gitignore=None).project_map
        ProjectScanning(root, "php", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(root, "php", gitignore=None).project_map, ProjectScanning(root, "php", gitignore=None).scan_parallel()):
        entry = project_map["files"][0]
        assert entry["constants"] == ["Suit::Hearts"] and "g" in entry["functions"]

def test_a_parse_error_resets_the_php_fields(tmp_path, monkeypatch):
    from headrace.scanner import ProjectScanner
    # The failure comes after the PHP fields are filled (is_generated_php runs last), so the reset must clear them
    root = _write(tmp_path, {"composer.json": "{}", "a.php": "<?php\nnamespace A;\nconst X = 1;\nclass C {}\n"})

    def broken(*args, **kwargs):
        raise ValueError("boom")

    monkeypatch.setattr("headrace.scan_entries.php.is_generated_php", broken)
    info = ProjectScanner(root, "php", gitignore=None).parse_path("a.php")
    assert info.parse_error
    assert (info.namespace, info.constants, info.exported_types, info.exported_functions, info.generated) == (None,) * 5
    entry = info.to_entry()
    for key in ("namespace", "constants", "exported_types", "exported_functions", "generated"):
        assert key not in entry, key


def test_the_tree_sitter_rules_extract_no_php_imports():
    from headrace.tree_sitter_parser import TreeSitterParser, _TS_LANGUAGE_RULES
    assert _TS_LANGUAGE_RULES["php"]["imports"] == {}
    assert not hasattr(TreeSitterParser, "_php_use") and not hasattr(TreeSitterParser, "_php_include")
