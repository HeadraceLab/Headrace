"""The test-file check for PHP.

A PHP file is a test file when it lies below a directory named tests, test, Tests, Test, spec or __tests__ at any
depth, or when its name ends in Test.php (PHPUnit) or .test.php. A PHP source file counts as tested when
<Stem>Test.php exists below any of those test directories (PHPUnit mirrors src/Http/Controller.php to
tests/Unit/Http/ControllerTest.php) or next to it, or when test_presence.patterns names one; the index of test files
is built with the PHP rule (a PHP file below testdata/ is no test). Needs no test: a file that declares no class-like
type and no function (configuration arrays, routes, templates, front controllers), a file that declares only
interfaces, bootstrap.php, and the files below database/migrations; these are read from the file's content. The
suggestion names tests/<Stem>Test.php.
"""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers.base import is_test_path
from headrace.checkers.coverage import PHP_TEST_NAMES, TestCoverageChecker
from headrace.checkers.coverage_rules import NO_TEST_FILE_READING_MESSAGE
from headrace.language_checks import TEST_FILE_READS

# The finding of a file without a test: what the check reads of a php file's code (language_checks.TEST_FILE_READS)
MISSING_MESSAGE = NO_TEST_FILE_READING_MESSAGE.format(words=TEST_FILE_READS["php"])

CLASS = "<?php\nnamespace App\\Http;\n\nfinal class Controller\n{\n    public function index() {}\n}\n"
MISSING = (MISSING_MESSAGE, "consider adding a test file (for example tests/ControllerTest.php), or name the project's test files in test_presence.patterns")


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _tests(root: Path, rel: str, code=None, config=None):
    if code is None and (root / rel).is_file():
        code = (root / rel).read_text(encoding="utf-8")
    return [(v.message, v.suggestion) for v in TestCoverageChecker(root, "php", config, gitignore=None).check(rel, code)]


def test_php_has_test_patterns():
    assert TestCoverageChecker.has_patterns("php")
    assert TestCoverageChecker.LANGUAGE_TEST_PATTERNS["php"] == ["{stem}Test.php"]
    assert PHP_TEST_NAMES == ("{stem}Test.php",)
    assert TestCoverageChecker.expected_test_names("Controller.php") == {"ControllerTest.php"}
    assert TestCoverageChecker.example_test_name("Controller.php") == "tests/ControllerTest.php"


@pytest.mark.parametrize("path, expected", [
    ("tests/Unit/Http/ControllerTest.php", True), ("tests/bootstrap.php", True), ("test/a.php", True),
    ("src/Tests/a.php", True), ("src/Test/a.php", True), ("spec/a.php", True), ("app/__tests__/a.php", True),
    ("src/ControllerTest.php", True), ("src/controller.test.php", True),
    ("src/Controller.php", False), ("src/Testing/a.php", False), ("testdata/a.php", False),
    ("TESTS/a.php", False), ("src/Contest.php", False), ("src/test_helpers.php", False),
])
def test_php_test_paths(path, expected):
    assert is_test_path(path) is expected


def test_a_file_without_a_test_is_reported(tmp_path):
    root = _write(tmp_path, {"src/Http/Controller.php": CLASS})
    assert _tests(root, "src/Http/Controller.php") == [MISSING]


@pytest.mark.parametrize("test_path", ["tests/Unit/Http/ControllerTest.php", "tests/ControllerTest.php",
                                       "src/Http/ControllerTest.php", "src/Http/Tests/ControllerTest.php",
                                       "spec/ControllerTest.php"])
def test_a_test_file_named_after_the_source_counts(tmp_path, test_path):
    root = _write(tmp_path, {"src/Http/Controller.php": CLASS, test_path: "<?php\nclass ControllerTest {}\n"})
    assert _tests(root, "src/Http/Controller.php") == []


@pytest.mark.parametrize("test_path", ["testdata/ControllerTest.php", "src/Other/ControllerTest.php",
                                       "tests/Controller.php", "tests/Controller.test.php"])
def test_other_files_are_no_test_of_the_source(tmp_path, test_path):
    root = _write(tmp_path, {"src/Http/Controller.php": CLASS, test_path: "<?php\n"})
    assert _tests(root, "src/Http/Controller.php") == [MISSING]


@pytest.mark.parametrize("code", [
    "<?php\nreturn ['debug' => true, 'name' => 'app'];\n",
    "<?php\nRoute::get('/', fn () => view('welcome'));\n$router->get('/x', function () { return 1; });\n",
    "<p>Hello {{ $name }}</p>\n@if($x) class Fake {} @endif\n",
    "<?php\nrequire __DIR__ . '/../vendor/autoload.php';\n$app = new App();\n$app->run();\n",
    "<?php\nnamespace App\\Contracts;\n\ninterface Repository\n{\n    public function find(int $id);\n}\n"
    "interface Other {}\n",
    "<?php\n$anonymous = new class { public function handle() {} };\n",
])
def test_files_that_declare_nothing_to_test_need_no_test(tmp_path, code):
    root = _write(tmp_path, {"src/thing.php": code})
    assert _tests(root, "src/thing.php") == []


@pytest.mark.parametrize("code", [
    "<?php\nfunction helper() {}\n",
    "<?php\ninterface I {}\nclass C implements I {}\n",
    "<?php\ntrait Greets {}\n",
    "<?php\nenum Suit { case Hearts; }\n",
])
def test_files_that_declare_a_function_or_a_non_interface_type_need_a_test(tmp_path, code):
    root = _write(tmp_path, {"src/thing.php": code})
    assert [message for message, _ in _tests(root, "src/thing.php")] == [MISSING_MESSAGE]


@pytest.mark.parametrize("path", ["bootstrap.php", "app/bootstrap.php", "database/migrations/2024_01_01_create_users.php",
                                  "packages/a/database/migrations/x.php"])
def test_bootstrap_files_and_migrations_need_no_test(tmp_path, path):
    code = "<?php\nreturn new class extends Migration { public function up() {} };\nfunction setup_env() {}\n"
    root = _write(tmp_path, {path: code})
    assert _tests(root, path) == []


def test_a_migration_like_directory_elsewhere_needs_a_test(tmp_path):
    root = _write(tmp_path, {"src/migrations/Runner.php": CLASS})
    assert [message for message, _ in _tests(root, "src/migrations/Runner.php")] == [MISSING_MESSAGE]


def test_the_content_decides_and_the_disk_is_not_read(tmp_path):
    # The file on disk is a class; the content given to the check (a file being written) is a configuration array
    root = _write(tmp_path, {"config/app.php": CLASS})
    assert _tests(root, "config/app.php", code="<?php\nreturn [];\n") == []
    assert len(_tests(root, "config/app.php", code=CLASS)) == 1


def test_configured_patterns_replace_the_defaults(tmp_path):
    root = _write(tmp_path, {"src/Http/Controller.php": CLASS, "tests/Http/ControllerCest.php": "<?php\n"})
    assert _tests(root, "src/Http/Controller.php", config={"patterns": ["{stem}Cest.php"]}) == []
    assert _tests(root, "src/Http/Controller.php") == [MISSING]


def test_a_php_project_reports_through_the_guard(tmp_path):
    root = _write(tmp_path, {"composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}}',
                             "src/Http/Controller.php": CLASS, "src/Http/Kernel.php": CLASS.replace("Controller", "Kernel"),
                             "tests/Feature/KernelTest.php": "<?php\nclass KernelTest {}\n",
                             "config/app.php": "<?php\nreturn [];\n"})
    guard = Headrace(str(root))
    assert [v.suggestion for v in guard.check_file("src/Http/Controller.php").violations
            if v.type == "test_presence"] == [MISSING[1]]
    assert [v for v in guard.check_file("src/Http/Kernel.php").violations if v.type == "test_presence"] == []
    assert [v for v in guard.check_file("config/app.php").violations if v.type == "test_presence"] == []
    assert not any("test file" in note for note in guard.check_file("src/Http/Controller.php").skipped_checks)


# ---------- The autoload-dev directories of the Composer packages are test directories ----------

def _composer(dev: dict = None, autoload: dict = None) -> str:
    import json
    manifest = {"autoload": autoload or {"psr-4": {"App\\": "src/"}}}
    if dev is not None:
        manifest["autoload-dev"] = dev
    return json.dumps(manifest)


QA = {"psr-4": {"App\\Qa\\": "qa/"}}


def _checked(root: Path, rel: str, config=None, scanned: bool = True):
    """The test-file findings of a file, with the scan results of the project (scanned) or without any"""
    project_map = Headrace(str(root), language="php").scan_project() if scanned else None
    code = (root / rel).read_text(encoding="utf-8")
    return [(v.message, v.suggestion) for v in TestCoverageChecker(root, "php", config, gitignore=None).check(rel, code, project_map)]


@pytest.mark.parametrize("scanned", [True, False], ids=["scan-results", "composer-on-disk"])
def test_a_file_in_an_autoload_dev_directory_is_test_code(tmp_path, scanned):
    root = _write(tmp_path, {"composer.json": _composer(QA), "qa/Support/Factory.php": CLASS.replace("Controller", "Factory")})
    assert _checked(root, "qa/Support/Factory.php", scanned=scanned) == []


def test_the_same_directory_outside_autoload_dev_is_main_code(tmp_path):
    root = _write(tmp_path, {"composer.json": _composer(), "qa/Support/Factory.php": CLASS.replace("Controller", "Factory")})
    assert [message for message, _ in _checked(root, "qa/Support/Factory.php")] == [MISSING_MESSAGE]


@pytest.mark.parametrize("scanned", [True, False], ids=["scan-results", "composer-on-disk"])
def test_a_test_in_an_autoload_dev_directory_tests_the_source(tmp_path, scanned):
    root = _write(tmp_path, {"composer.json": _composer(QA), "src/Http/Controller.php": CLASS,
                             "qa/Unit/Http/ControllerTest.php": "<?php\nclass ControllerTest {}\n"})
    assert _checked(root, "src/Http/Controller.php", scanned=scanned) == []


def test_a_test_outside_the_autoload_dev_directories_tests_nothing(tmp_path):
    root = _write(tmp_path, {"composer.json": _composer(), "src/Http/Controller.php": CLASS,
                             "qa/Unit/Http/ControllerTest.php": "<?php\nclass ControllerTest {}\n"})
    assert _checked(root, "src/Http/Controller.php") == [MISSING]


def test_a_directory_of_both_tables_is_main_code(tmp_path):
    # The nearest autoload path decides: src/ is named by autoload and autoload-dev alike, so it stays main code
    root = _write(tmp_path, {"composer.json": _composer({"classmap": ["src/"]}), "src/Http/Controller.php": CLASS,
                             "src/Http/Kernel.php": CLASS.replace("Controller", "Kernel"),
                             "src/Other/ControllerTest.php": "<?php\nclass ControllerTest {}\n"})
    assert _checked(root, "src/Http/Kernel.php") == [MISSING[0:1] + ("consider adding a test file (for example "
                                                                       "tests/KernelTest.php), or name the project's test files in test_presence.patterns",)]
    assert _checked(root, "src/Http/Controller.php") == [MISSING]


def test_a_nested_package_names_its_own_autoload_dev_directories(tmp_path):
    root = _write(tmp_path, {"composer.json": _composer(),
                             "packages/billing/composer.json": _composer({"psr-4": {"Billing\\Checks\\": "checks/"}},
                                                                         {"psr-4": {"Billing\\": "src/"}}),
                             "packages/billing/src/Invoice.php": CLASS.replace("Controller", "Invoice"),
                             "packages/billing/checks/InvoiceTest.php": "<?php\nclass InvoiceTest {}\n"})
    assert _checked(root, "packages/billing/src/Invoice.php") == []
    assert _checked(root, "packages/billing/checks/InvoiceTest.php") == []


def test_configured_patterns_find_tests_in_autoload_dev_directories_but_never_the_source_itself(tmp_path):
    root = _write(tmp_path, {"composer.json": _composer(QA), "src/Http/Controller.php": CLASS})
    config = {"patterns": ["{name}"]}
    missing = [(f"no test file matching test_presence.patterns was found (the check reads {TEST_FILE_READS['php']})", "consider adding a test file (for example Controller.php), or adjust test_presence.patterns")]
    assert _checked(root, "src/Http/Controller.php", config) == missing
    _write(root, {"qa/Http/Controller.php": "<?php\nclass ControllerCheck {}\n"})
    assert _checked(root, "src/Http/Controller.php", config) == []


def test_a_php_project_reads_the_autoload_dev_directories_through_the_guard(tmp_path):
    root = _write(tmp_path, {"composer.json": _composer(QA), "src/Http/Controller.php": CLASS,
                             "src/Http/Kernel.php": CLASS.replace("Controller", "Kernel"),
                             "qa/Unit/KernelTest.php": "<?php\nclass KernelTest {}\n",
                             "qa/Support/Factory.php": CLASS.replace("Controller", "Factory")})
    guard = Headrace(str(root))
    findings = {rel: [v.suggestion for v in guard.check_file(rel).violations if v.type == "test_presence"]
                for rel in ("src/Http/Controller.php", "src/Http/Kernel.php", "qa/Support/Factory.php")}
    assert findings == {"src/Http/Controller.php": [MISSING[1]], "src/Http/Kernel.php": [], "qa/Support/Factory.php": []}
