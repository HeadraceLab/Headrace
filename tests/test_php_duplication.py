"""Duplicate detection for PHP files (checkers/duplication.py).

- Free functions (function name( outside every class and function) with the same fully qualified name (namespace
  plus name) in different files are reported as "function name '...'", in both directions (a clash when both are
  loaded); class-like types (class, interface, trait, enum) with the same fully qualified name likewise, as "class
  name '...'" (an autoload clash), each kind against its own kind. PHP names are case-insensitive, and so is the
  comparison.
- The namespace disambiguates: App\\Models\\User and App\\Http\\Resources\\User are never compared.
- Methods, anonymous classes, functions inside functions, functions guarded by if (!function_exists(...)), test files
  (by their path, or in the autoload-dev paths of the Composer packages, as the test-file check counts them) and
  generated files take no part, either way (php_symbols.takes_part_in_duplicates and the entry's generated).
- The nested packages of one repository are compared with each other (one autoloader at runtime).
- PHP_COMMON_TYPE_NAMES and PHP_COMMON_FUNCTION_NAMES are empty (the namespace does the work); duplication.ignore
  applies to both sides, without regard to case.
"""
import os
import time

import pytest

from headrace import Headrace
from headrace.checkers.duplication import DuplicationChecker

COMPOSER = '{"autoload": {"psr-4": {"App\\\\": "src/"}}}'


def _write(tmp_path, files, rules=""):
    root = tmp_path / "proj"
    root.mkdir(parents=True, exist_ok=True)
    if "composer.json" not in files:
        (root / "composer.json").write_text(COMPOSER, encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(rules + "test_presence:\n  enabled: false\n", encoding="utf-8")
    past = time.time() - 3600
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (past, past))
    return root


def _dups(result):
    return [(v.line, v.message) for v in result.violations if v.type == "duplication"]


def _both(guard, rel):
    code = (guard.project_path / rel).read_text(encoding="utf-8")
    return [_dups(guard.check_file(rel)), _dups(guard.check_new_code(rel, code))]


def _function(name, others):
    return f"function name '{name}' is already defined in other files: {others}"


def _class(name, others):
    return f"class name '{name}' is already defined in other files: {others}"


def _php(namespace, body):
    return f"<?php\nnamespace {namespace};\n\n{body}\n" if namespace else f"<?php\n\n\n{body}\n"


def test_php_is_supported():
    assert DuplicationChecker.supports("php")


# ---------- 1. What takes part ----------

@pytest.mark.parametrize("namespace", ["App\\Support", ""])
def test_free_functions_of_one_namespace_in_two_files_are_reported_both_ways(tmp_path, namespace):
    root = _write(tmp_path, {"src/a.php": _php(namespace, "function format() {}"),
                             "src/b.php": _php(namespace, "\nfunction format() {}")})
    guard = Headrace(str(root))
    assert guard.language == "php"
    assert _both(guard, "src/a.php") == [[(4, _function("format", "src/b.php"))]] * 2
    assert _both(guard, "src/b.php") == [[(5, _function("format", "src/a.php"))]] * 2


@pytest.mark.parametrize("kind", ["class", "interface", "trait", "enum", "final class", "abstract class",
                                  "readonly class"])
def test_types_of_one_namespace_in_two_files_are_reported_both_ways(tmp_path, kind):
    root = _write(tmp_path, {"src/Models/User.php": _php("App\\Models", "class User {}"),
                             "src/Legacy/User.php": _php("App\\Models", f"{kind} User {{}}")})
    guard = Headrace(str(root))
    assert _both(guard, "src/Models/User.php") == [[(4, _class("User", "src/Legacy/User.php"))]] * 2
    assert _both(guard, "src/Legacy/User.php") == [[(4, _class("User", "src/Models/User.php"))]] * 2


def test_the_namespace_disambiguates_the_laravel_pattern(tmp_path):
    """A model, a resource, a policy and a request named User live in their own namespaces: never compared"""
    root = _write(tmp_path, {
        "src/Models/User.php": _php("App\\Models", "class User {}"),
        "src/Http/Resources/User.php": _php("App\\Http\\Resources", "class User {}"),
        "src/Policies/User.php": _php("App\\Policies", "class User {}"),
        "src/Http/Requests/User.php": _php("App\\Http\\Requests", "class User {}\nfunction helper() {}"),
        "src/helpers.php": _php("App", "function helper() {}"),
    })
    guard = Headrace(str(root))
    for rel in ("src/Models/User.php", "src/Http/Resources/User.php", "src/Policies/User.php",
                "src/Http/Requests/User.php", "src/helpers.php"):
        assert _both(guard, rel) == [[], []], rel


def test_names_are_compared_without_regard_to_case(tmp_path):
    """PHP resolves function, class and namespace names case-insensitively, so these clash when both load"""
    root = _write(tmp_path, {"src/a.php": _php("App\\Support", "function Format() {}\nclass Token {}"),
                             "src/b.php": _php("app\\support", "function format() {}\ninterface TOKEN {}")})
    guard = Headrace(str(root))
    assert _both(guard, "src/a.php") == [[(4, _function("Format", "src/b.php")),
                                          (5, _class("Token", "src/b.php"))]] * 2


@pytest.mark.parametrize("item", [
    "class S {\n    public function format() {}\n}",                 # a method
    "trait T {\n    public static function format() {}\n}",         # a trait method
    "$a = new class {\n    public function format() {}\n};",        # an anonymous class's method
    "function outer() {\n    function format() {}\n}",              # a function inside a function
    "if (!function_exists('format')) {\n    function format() {}\n}",  # the helper idiom
    "$f = function () {};\n$format = fn () => 1;",                    # closures
])
def test_these_functions_take_no_part(tmp_path, item):
    root = _write(tmp_path, {"src/a.php": _php("App", "function format() {}"), "src/b.php": _php("App", item)})
    guard = Headrace(str(root))
    assert _both(guard, "src/a.php") == [[], []]
    assert _both(guard, "src/b.php") == [[], []]


def test_an_anonymous_class_is_no_type(tmp_path):
    root = _write(tmp_path, {"src/a.php": _php("App", "class Handler {}"),
                             "src/b.php": _php("App", "$h = new class extends Handler {};")})
    assert _both(Headrace(str(root)), "src/a.php") == [[], []]


def test_a_type_and_a_function_of_one_name_do_not_meet(tmp_path):
    root = _write(tmp_path, {"src/a.php": _php("App", "class format {}"), "src/b.php": _php("App", "function format() {}")})
    guard = Headrace(str(root))
    assert _both(guard, "src/a.php") == [[], []] and _both(guard, "src/b.php") == [[], []]


def test_a_braced_namespace_block_gives_its_own_namespace(tmp_path):
    root = _write(tmp_path, {
        "src/a.php": "<?php\nnamespace App\\One {\n    function format() {}\n}\nnamespace App\\Two {\n"
                     "    function format() {}\n}\n",
        "src/b.php": _php("App\\Two", "function format() {}"),
    })
    assert _both(Headrace(str(root)), "src/a.php") == [[(6, _function("format", "src/b.php"))]] * 2


def test_test_files_take_no_part(tmp_path):
    root = _write(tmp_path, {"src/a.php": _php("App", "function format() {}\nclass Token {}"),
                             "tests/Unit/a.php": _php("App", "function format() {}\nclass Token {}"),
                             "src/TokenTest.php": _php("App", "function format() {}\nclass Token {}")})
    guard = Headrace(str(root))
    assert _both(guard, "src/a.php") == [[], []]
    assert _dups(guard.check_file("tests/Unit/a.php")) == []
    assert _dups(guard.check_file("src/TokenTest.php")) == []


def test_generated_files_take_no_part(tmp_path):
    root = _write(tmp_path, {"src/a.php": _php("App", "class Token {}\nfunction format() {}"),
                             "src/Gen.php": "<?php\n// @generated by protoc\nnamespace App;\nclass Token {}\n"
                                            "function format() {}\n"})
    guard = Headrace(str(root))
    assert _both(guard, "src/a.php") == [[], []]
    assert _both(guard, "src/Gen.php") == [[], []]


def test_a_new_file_is_compared_with_the_scan_results(tmp_path):
    root = _write(tmp_path, {"src/a.php": _php("App", "function format() {}")})
    guard = Headrace(str(root))
    assert _dups(guard.check_new_code("src/b.php", _php("App", "function format() {}"))) == [
        (4, _function("format", "src/a.php"))]
    assert _dups(guard.check_new_code("src/b.php", _php("App\\Other", "function format() {}"))) == []


def test_the_checked_content_decides_its_own_names(tmp_path):
    root = _write(tmp_path, {"src/a.php": _php("App", "function format() {}"),
                             "src/b.php": _php("App", "function other() {}")})
    guard = Headrace(str(root))
    assert _dups(guard.check_new_code("src/b.php", _php("App", "function format() {}"))) == [
        (4, _function("format", "src/a.php"))]
    assert _dups(guard.check_new_code("src/a.php", _php("App", "class S { function format() {} }"))) == []


def test_a_name_declared_twice_in_the_checked_file_is_reported_once(tmp_path):
    root = _write(tmp_path, {"src/a.php": _php("App", "function format() {}")})
    code = _php("App", "if (PHP_OS === 'Linux') {\n    function format() {}\n} else {\n    function format() {}\n}")
    assert _dups(Headrace(str(root)).check_new_code("src/b.php", code)) == [(5, _function("format", "src/a.php"))]


def test_php_files_meet_only_php_files(tmp_path):
    root = _write(tmp_path, {"src/a.php": _php("", "function format() {}"),
                             "tools/format.py": "def format():\n    pass\n", "web/format.js": "function format() {}\n"})
    guard = Headrace(str(root))
    assert _both(guard, "src/a.php") == [[], []]
    assert _dups(guard.check_file("tools/format.py")) == []


def test_entries_without_the_exported_names_take_no_part():
    entry = {"path": "src/b.php", "language": "php", "namespace": "App", "functions": ["format"],
             "top_level_functions": ["format"], "classes": ["Token"]}
    assert DuplicationChecker("php").check(_php("App", "function format() {}\nclass Token {}"), {"files": [entry]},
                                           current_file="src/a.php") == []


# ---------- 2. Nested packages ----------

def test_the_nested_packages_of_a_monorepo_are_compared(tmp_path):
    root = _write(tmp_path, {
        "composer.json": '{"autoload": {"psr-4": {"Illuminate\\\\": "src/Illuminate/"}}}',
        "src/Illuminate/Support/composer.json": '{"name": "illuminate/support", "autoload": {"psr-4": '
                                                '{"Illuminate\\\\Support\\\\": ""}}}',
        "src/Illuminate/Support/helpers.php": _php("Illuminate\\Support", "function value() {}"),
        "src/Illuminate/Collections/composer.json": '{"name": "illuminate/collections", "autoload": {"psr-4": '
                                                    '{"Illuminate\\\\Support\\\\": ""}}}',
        "src/Illuminate/Collections/helpers.php": _php("Illuminate\\Support", "function value() {}"),
    })
    guard = Headrace(str(root))
    assert _both(guard, "src/Illuminate/Support/helpers.php") == [
        [(4, _function("value", "src/Illuminate/Collections/helpers.php"))]] * 2


# ---------- 3. Common names and ignore ----------

def test_the_common_names_are_empty():
    assert DuplicationChecker.PHP_COMMON_TYPE_NAMES == set()
    assert DuplicationChecker.PHP_COMMON_FUNCTION_NAMES == set()


@pytest.mark.parametrize("skip", [True, False])
def test_skip_common_names_changes_nothing_for_php(tmp_path, skip):
    code = _php("App", "class Controller {}\nclass Kernel {}\nfunction main() {}\nfunction setUp() {}")
    rules = f"duplication:\n  skip_common_names: {str(skip).lower()}\n"
    root = _write(tmp_path, {"src/a.php": code, "src/b.php": code}, rules=rules)
    for found in _both(Headrace(str(root)), "src/a.php"):
        assert len(found) == 4


def test_duplication_ignore_applies(tmp_path):
    rules = "duplication:\n  ignore: ['format*', 'Tok*']\n"
    code = _php("App", "function format_all() {}\nclass Token {}\nfunction keep() {}")
    root = _write(tmp_path, {"src/a.php": code, "src/b.php": code}, rules=rules)
    assert _both(Headrace(str(root)), "src/a.php") == [[(6, _function("keep", "src/b.php"))]] * 2


def test_more_than_three_files_are_summed_up(tmp_path):
    files = {f"src/f{number}.php": _php("App", "function format() {}") for number in range(5)}
    root = _write(tmp_path, files)
    assert _dups(Headrace(str(root)).check_file("src/f0.php")) == [
        (4, _function("format", "src/f1.php, src/f2.php, src/f3.php and others (4 files in all)"))]


def test_the_skip_helper_has_a_neutral_name():
    assert hasattr(DuplicationChecker, "_skip_listed_name") and not hasattr(DuplicationChecker, "_skip_jvm_name")


# ---------- 4. Performance ----------

def test_checking_many_files_against_large_scan_results_is_fast():
    """The index of the scan results is built once: checking 500 files against 5,000 entries of 40 names each takes
    well under the bound"""
    files = [{"path": f"src/M{number}/F.php", "language": "php", "namespace": f"App\\M{number}",
              "exported_functions": [[f"f{k}", f"App\\M{number}"] for k in range(20)],
              "exported_types": [[f"T{k}", f"App\\M{number}"] for k in range(20)]} for number in range(5000)]
    project_map = {"files": files}
    checker = DuplicationChecker("php")
    code = _php("App\\M7", "".join(f"function f{k}() {{}}\nclass T{k} {{}}\n" for k in range(20)))
    start = time.perf_counter()
    for number in range(500):
        found = checker.check(code, project_map, current_file=f"src/N{number}/F.php")
    elapsed = time.perf_counter() - start
    assert len(found) == 40
    assert elapsed < 5.0, elapsed


def test_files_of_an_autoload_dev_directory_take_no_part(tmp_path):
    composer = ('{"autoload": {"psr-4": {"App\\\\": "src/"}}, '
                '"autoload-dev": {"psr-4": {"App\\\\Dev\\\\": "devtools/"}}}')
    code = _php("App\\Service", "class Mailer {}\nfunction format() {}")
    root = _write(tmp_path, {"composer.json": composer, "src/Service/Mailer.php": code, "devtools/Mailer.php": code})
    guard = Headrace(str(root))
    entry = next(e for e in guard.project_map["files"] if e["path"] == "devtools/Mailer.php")
    assert entry["exported_types"] == [] and entry["exported_functions"] == []
    assert _both(guard, "src/Service/Mailer.php") == [[], []]
    assert _both(guard, "devtools/Mailer.php") == [[], []]
    # A file being written there takes no part either, and neither does its source against it
    assert _dups(guard.check_new_code("devtools/Other.php", code)) == []


@pytest.mark.parametrize("main_files, dev_only", [([], True), (["src/dev_helpers.php"], False)])
def test_an_autoload_dev_files_entry_is_test_code_unless_the_autoload_files_name_it_too(tmp_path, main_files,
                                                                                       dev_only):
    # The nearest path rule holds for the files entries as for the directories: a file that both files tables name
    # is main code
    composer = ('{"autoload": {"psr-4": {"App\\\\": "src/"}, "files": ' + repr(main_files).replace("'", '"') + '}, '
                '"autoload-dev": {"files": ["src/dev_helpers.php"]}}')
    root = _write(tmp_path, {"composer.json": composer, "src/helpers.php": _php("App", "function fmt() {}"),
                             "src/dev_helpers.php": _php("App", "function fmt() {}")})
    guard = Headrace(str(root))
    entry = next(e for e in guard.project_map["files"] if e["path"] == "src/dev_helpers.php")
    assert entry["exported_functions"] == ([] if dev_only else [["fmt", "App"]])
    expected = [[], []] if dev_only else [[(4, _function("fmt", "src/helpers.php"))]] * 2
    assert _both(guard, "src/dev_helpers.php") == expected


def test_duplication_ignore_applies_to_both_sides_without_regard_to_case(tmp_path):
    rules = "duplication:\n  ignore: ['ignored_*']\n"
    root = _write(tmp_path, {"src/a.php": _php("App", "function ignored_one() {}"),
                             "src/b.php": _php("App", "function Ignored_One() {}")}, rules=rules)
    guard = Headrace(str(root))
    assert _both(guard, "src/a.php") == [[], []]
    assert _both(guard, "src/b.php") == [[], []]
    rules = "duplication:\n  ignore: ['IGNORED_*']\n"
    root = _write(tmp_path / "upper", {"src/a.php": _php("App", "function ignored_one() {}"),
                                       "src/b.php": _php("App", "function Ignored_One() {}")}, rules=rules)
    assert _both(Headrace(str(root)), "src/b.php") == [[], []]


def test_scan_results_that_still_list_an_autoload_dev_file_do_not_make_it_a_source():
    from headrace.php_packages import build_package_model, parse_manifest
    model = build_package_model({"": parse_manifest('{"autoload-dev": {"psr-4": {"App\\\\Dev\\\\": "devtools/"}}}')})
    project_map = {"php_packages": model, "files": [
        {"path": "devtools/Mailer.php", "language": "php", "exported_types": [["Mailer", "App"]]},
        {"path": "lib/Mailer.php", "language": "php", "exported_types": [["Mailer", "App"]]}]}
    checker = DuplicationChecker("php")
    found = checker.check(_php("App", "class Mailer {}"), project_map, "src/Mailer.php")
    assert [v.message for v in found] == [_class("Mailer", "lib/Mailer.php")]
