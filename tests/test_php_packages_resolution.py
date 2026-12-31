"""Resolution through the Composer autoload index (headrace.php_packages.PhpPackageIndex): PSR-4, PSR-0, the
classmap, the autoloaded files and includes, and the resolution context and import resolver (split out of
tests/test_php_packages.py, whose docstring describes the package model and the resolution order)."""
from headrace.php_packages import PhpPackageIndex, empty_php_package_model
from headrace.scanner import ProjectScanner

from test_php_packages import _write, _composer, _php, APP, MAIN, TEST, _index


# ---------- Resolution (PhpPackageIndex) ----------

def test_a_psr4_prefix_maps_the_rest_of_the_name_to_a_file_below_its_directory(tmp_path):
    index = _index(tmp_path)
    assert index.resolve("App\\Services\\Mailer", MAIN) == (True, ["src/Services/Mailer.php"])
    assert index.targets("App\\Http\\Controller", MAIN) == []
    assert index.targets("App\\Http\\Controller", "src/Services/Mailer.php") == ["src/Http/Controller.php"]
    # A file the prefix maps to that is not in the scan: internal, no file
    assert index.resolve("App\\Services\\Missing", MAIN) == (True, [])
    assert not index.is_external("App\\Services\\Missing", MAIN)


def test_a_psr4_prefix_with_several_directories_tries_each(tmp_path):
    index = _index(tmp_path)
    assert index.targets("Shared\\Thing", MAIN) == ["lib/a/Thing.php"]
    assert index.targets("Shared\\Other", MAIN) == ["lib/b/Other.php"]
    assert index.resolve("Shared\\Nothing", MAIN) == (True, [])


def test_the_empty_psr4_prefix_maps_the_root_namespace_and_makes_nothing_internal(tmp_path):
    index = _index(tmp_path)
    assert index.resolve("Plain", MAIN) == (True, ["global/Plain.php"])
    # A global class the project does not declare stays external, whatever the empty prefix maps
    assert index.resolve("Exception", MAIN) == (False, [])
    assert index.resolve("DateTimeImmutable", MAIN) == (False, [])
    assert index.is_external("Exception", MAIN)


def test_a_psr0_prefix_maps_the_whole_name_and_reads_underscores_as_directories(tmp_path):
    index = _index(tmp_path)
    assert index.targets("Twig_Environment", MAIN) == ["twig/Twig/Environment.php"]
    assert index.targets("Old\\Legacy\\Thing", MAIN) == ["old/Old/Legacy/Thing.php"]
    assert index.resolve("Twig_Missing", MAIN) == (True, [])
    # PSR-4 never reads an underscore as a directory
    assert index.targets("App\\Http_Controller", MAIN) == []


def test_the_classmap_finds_the_types_its_paths_declare(tmp_path):
    index = _index(tmp_path)
    assert index.targets("UserSeeder", MAIN) == ["database/seeds/UserSeeder.php"]
    assert index.targets("Db\\Factories\\Factory", MAIN) == ["database/factories/Factory.php"]
    assert index.targets("Extra\\Single", MAIN) == ["extra/Single.php"]
    # A missing name in a namespace a scanned file declares is the project's own; one no project prefix covers and
    # no scanned file declares is external
    assert index.resolve("Db\\Factories\\Missing", MAIN) == (True, [])
    assert index.resolve("Extra\\Double", MAIN) == (True, [])
    assert index.resolve("Db\\Seeds\\Missing", MAIN) == (False, [])


def test_a_stale_path_that_names_a_file_declaring_another_type_links_to_no_file(tmp_path):
    index = _index(tmp_path)
    # src/Services/Stale.php declares App\Services\Other, src/Services/Moved.php App\Elsewhere\Moved
    assert index.resolve("App\\Services\\Stale", MAIN) == (True, [])
    assert index.resolve("App\\Services\\Moved", MAIN) == (True, [])


def test_a_vendor_package_and_a_global_class_are_external(tmp_path):
    index = _index(tmp_path)
    assert index.resolve("Monolog\\Logger", MAIN) == (False, [])
    assert "vendor/monolog/monolog" not in index.model["manifests"]


def test_a_non_test_importer_never_resolves_into_the_autoload_dev_paths(tmp_path):
    index = _index(tmp_path)
    # The main-only view holds for both clauses of the project's own names: an autoload-dev prefix or classmap path
    # makes nothing the project's own for a non-test importer
    assert index.resolve("App\\Tests\\Unit\\MailerTest", MAIN) == (False, [])
    assert index.resolve("Support\\Helper", MAIN) == (False, [])
    assert index.resolve("function:Support\\assist", MAIN) == (False, [])
    # A test importer sees both
    assert index.targets("App\\Tests\\Unit\\MailerTest", "tests/Unit/OtherTest.php") == [TEST]
    assert index.targets("Support\\Helper", TEST) == ["tests/support/Helper.php"]
    assert index.targets("App\\Services\\Mailer", TEST) == ["src/Services/Mailer.php"]
    assert index.targets("function:Support\\assist", TEST) == ["tests/support/Helper.php"]
    assert index.test_directories() == ["tests", "tests/support"]
    # Support is declared only by tests/support/Helper.php: the project's own for a test importer only
    assert index.resolve("Support\\Missing", TEST) == (True, [])
    assert index.resolve("Support\\Missing", MAIN) == (False, [])
    assert index.is_test_path(TEST) and index.is_test_path("tests/support/Helper.php")
    assert not index.is_test_path(MAIN)


def test_a_nested_package_is_its_own_package_and_the_root_prefix_may_cover_it(tmp_path):
    files = dict(APP)
    files["composer.json"] = files["composer.json"].replace('"App\\\\": "src/"',
                                                            '"App\\\\": "src/", "Acme\\\\Billing\\\\": '
                                                            '"packages/billing/src/"')
    # the root reaches the nested package's own prefix through a path repository (multi-language design, section 6)
    files["composer.json"] = files["composer.json"].replace('"name": "acme/app"', '"name": "acme/app", '
                                                            '"repositories": [{"type": "path", "url": "packages/billing"}]')
    files["packages/billing/src/Payment.php"] = _php("Acme\\Billing", "class Payment {}")
    index = _index(tmp_path, files)
    assert index.model["packages"]["packages/billing"]["name"] == "acme/billing"
    assert index.targets("Billing\\Invoice", MAIN) == ["packages/billing/src/Invoice.php"]
    assert index.targets("Acme\\Billing\\Payment", MAIN) == ["packages/billing/src/Payment.php"]
    # Each prefix needs the namespace its file declares
    assert index.resolve("Billing\\Payment", MAIN) == (True, [])
    assert index.resolve("Acme\\Billing\\Invoice", MAIN) == (True, [])
    assert index.locations("packages/billing/src/Payment.php") == [
        ("", "Acme\\Billing", False), ("packages/billing", "Billing", False)]
    assert index.locations("packages/billing/src/New/Draft.php") == [
        ("", "Acme\\Billing\\New", False), ("packages/billing", "Billing\\New", False)]
    assert index.locations("scripts/copy.php") == []


def test_function_and_const_imports_resolve_through_the_declarations_by_namespace(tmp_path):
    index = _index(tmp_path)
    assert index.targets("function:App\\Services\\send", MAIN) == ["src/Services/Mailer.php"]
    assert index.targets("function:App\\Services\\SEND", MAIN) == ["src/Services/Mailer.php"]
    assert index.targets("const:App\\Services\\LIMIT", MAIN) == ["src/Services/Mailer.php"]
    assert index.targets("const:App\\VERSION", MAIN) == ["src/helpers.php"]
    # Constant names keep their case
    assert index.resolve("const:App\\Services\\limit", MAIN) == (True, [])
    assert index.resolve("function:App\\Services\\missing", MAIN) == (True, [])
    assert index.resolve("function:strlen", MAIN) == (False, [])
    assert index.resolve("const:PHP_EOL", MAIN) == (False, [])
    assert index.resolve("function:Vendor\\helper", MAIN) == (False, [])


def test_a_constant_a_file_declares_twice_names_that_file_once(tmp_path):
    """Follow-up item 25: a namespace-level constant is noted with its file once, however often the file declares it
    (a const and a define, or a define in each branch of a version check); the second declaration in another file
    still adds that file. Mutant: noting the path for every declaration lists the file twice."""
    files = {
        "composer.json": _composer(name="acme/app", autoload={"psr-4": {"App\\": "src/"}}),
        "src/Http/Controller.php": _php("App\\Http", "class Controller {}"),
        "src/flags.php": _php("App", "const LEVEL = 1;\ndefine('App\\\\LEVEL', 2);\n"
                                     "if (PHP_VERSION_ID < 80000) {\n    define('App\\\\MODE', 'old');\n} else {\n"
                                     "    define('App\\\\MODE', 'new');\n}"),
        "src/more.php": _php("App", "const MODE = 'more';"),
    }
    index = _index(tmp_path, files)
    entry, = (entry for entry in ProjectScanner(tmp_path, "php", gitignore=None).scan()["files"]
              if entry["path"] == "src/flags.php")
    assert sorted(entry["constants"]) == ["LEVEL", "\\App\\LEVEL", "\\App\\MODE", "\\App\\MODE"]
    assert index.targets("const:App\\LEVEL", MAIN) == ["src/flags.php"]
    assert index.targets("const:App\\MODE", MAIN) == ["src/flags.php", "src/more.php"]


def test_the_autoloaded_files_win_over_other_declarations_of_a_function(tmp_path):
    index = _index(tmp_path)
    # src/helpers.php (in the files table) and scripts/copy.php both declare App\tap
    assert index.targets("function:App\\tap", MAIN) == ["src/helpers.php"]
    files = dict(APP)
    files["composer.json"] = files["composer.json"].replace('"files": ["src/helpers.php"]', '"files": []')
    index = _index(tmp_path / "without", files)
    assert index.targets("function:App\\tap", MAIN) == ["scripts/copy.php", "src/helpers.php"]


def test_includes_resolve_relative_to_the_importer(tmp_path):
    index = _index(tmp_path)
    assert index.resolve("../Services/Mailer.php", MAIN) == (True, ["src/Services/Mailer.php"])
    assert index.resolve("./Missing.php", MAIN) == (True, [])
    assert index.resolve("../../../x.php", MAIN) == (True, [])


def test_a_leading_separator_is_read_as_no_separator(tmp_path):
    index = _index(tmp_path)
    assert index.targets("\\App\\Services\\Mailer", MAIN) == ["src/Services/Mailer.php"]
    assert index.resolve("\\Exception", MAIN) == (False, [])


def test_an_empty_index_resolves_every_class_as_external_and_every_include_as_internal():
    index = PhpPackageIndex()
    assert index.model == empty_php_package_model()
    assert index.resolve("App\\X", "src/a.php") == (False, [])
    assert index.resolve("./b.php", "src/a.php") == (True, [])
    assert index.test_directories() == []


# ---------- The resolution context and the import resolver ----------

def test_the_import_resolver_resolves_php_imports_through_the_context(tmp_path):
    from headrace.sync import ImportResolver, ResolutionContext
    root = _write(tmp_path, APP)
    project_map = ProjectScanner(root, "php", gitignore=None).scan()
    context = ResolutionContext.from_project_map(project_map, root)
    assert isinstance(context.php_packages, PhpPackageIndex)
    resolver = ImportResolver([entry["path"] for entry in project_map["files"]], context=context)
    assert resolver.resolve_targets(MAIN, "App\\Services\\Mailer") == ["src/Services/Mailer.php"]
    assert resolver.resolve(MAIN, "App\\Services\\Mailer") == "src/Services/Mailer.php"
    assert resolver.resolve_targets(MAIN, "../Services/Mailer.php") == ["src/Services/Mailer.php"]
    assert resolver.resolve_targets(MAIN, "function:App\\Services\\send") == ["src/Services/Mailer.php"]
    # graph.json keeps the import string for external imports only
    assert resolver.resolve_targets(MAIN, "Monolog\\Logger") == []
    assert resolver.keeps_unresolved(MAIN, "Monolog\\Logger")
    assert resolver.keeps_unresolved(MAIN, "Exception")
    assert resolver.keeps_unresolved(MAIN, "function:strlen")
    assert not resolver.keeps_unresolved(MAIN, "App\\Services\\Missing")
    assert not resolver.keeps_unresolved(MAIN, "./Missing.php")
    assert resolver.resolve(MAIN, "App\\Services\\Missing") == "App\\Services\\Missing"


def test_the_context_of_scan_results_without_a_package_model_reads_the_manifests(tmp_path):
    from headrace.sync import ResolutionContext
    root = _write(tmp_path, APP)
    project_map = ProjectScanner(root, "php", gitignore=None).scan()
    without = {key: value for key, value in project_map.items() if key != "php_packages"}
    context = ResolutionContext.from_project_map(without, root)
    assert context.php_packages.model == project_map["php_packages"]
    assert context.php_packages.targets("App\\Services\\Mailer", MAIN) == ["src/Services/Mailer.php"]


def test_an_empty_context_holds_an_empty_package_index():
    from headrace.sync import ImportResolver, ResolutionContext
    context = ResolutionContext()
    assert context.php_packages.model == empty_php_package_model()
    resolver = ImportResolver(["lib/x.php", "lib/y.php"], context=context)
    assert resolver.resolve_targets("lib/x.php", "./y.php") == ["lib/y.php"]
    assert resolver.resolve_targets("lib/x.php", "App\\Y") == []
    assert resolver.keeps_unresolved("lib/x.php", "App\\Y")
