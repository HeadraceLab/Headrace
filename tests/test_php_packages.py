"""The Composer package model (headrace.php_packages): every composer.json on the way from each .php file up to the
project root is read (its name and the psr-4, psr-0, classmap and files tables of autoload and autoload-dev; vendor/
never), the model gives the autoload prefixes, classmap paths and files of every package relative to the project
root, and PhpPackageIndex resolves the use imports the scan records (design section 2.3) in the order Composer's
class loader tries them: the class index of the classmap paths and the autoloaded files, then every PSR-4 prefix
longest first, then every PSR-0 prefix longest first, each mapping the name to a file that must exist in the scan and,
when it declares a namespace, declare the namespace and the type. A name that reaches no file is the project's own
(internal, no file) when a scanned file declares its namespace or one below it, or when a prefix maps it into a
directory that holds scanned files; anything else is external. A non-test importer never resolves into the
autoload-dev directories. The scan records the model in
project_map["php_packages"], as it records rust_crates and jvm_builds."""
import ast
import json
from pathlib import Path

import pytest

from headrace import php_packages

from headrace.php_packages import (
    PhpPackageIndex,
    build_package_model,
    empty_php_package_model,
    find_composer_manifests,
    parse_manifest,
    php_package_model,
    project_php_packages,
)
from headrace.scanner import ProjectScanner
from _timing import fastest_and_result


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _composer(**tables) -> str:
    return json.dumps(tables)


# The modules of the PHP package model: php_packages, the Composer reader and the visibility of packages split out of it
PACKAGE_MODULES = ("php_packages.py", "php_composer.py", "php_visibility.py")


def test_module_imports_only_the_logger_the_glob_matchers_and_the_php_symbols():
    """The package model imports only the logger, the glob matchers (globs: line R-D, change 1), php_symbols and the
    one reader of repository files (line R-C) from the package, besides its own modules, and budgets (the one table of
    what may be built, whose PrefixIndex keeps the declared namespaces: repair line R-E), and project_paths (the one
    judge of a path written in a file, K2 line 3)"""
    for name in PACKAGE_MODULES:
        tree = ast.parse((Path(php_packages.__file__).parent / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level:
                assert node.module in ("globs", "log", "php_symbols", "repository_files", "budgets",
                                       "project_paths") + tuple(module[:-3] for module in PACKAGE_MODULES), \
                    (name, ast.dump(node))
            elif isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("headrace"), (name, ast.dump(node))


# ---------- Reading composer.json ----------

MANIFEST = json.dumps({
    "name": "acme/app",
    "autoload": {
        "psr-4": {"App\\": "src/", "Lib\\": ["lib/", "legacy/lib"], "": "fallback/"},
        "psr-0": {"Twig_": "twig/", "\\Old\\Ns": ["old/"]},
        "classmap": ["database/", "extra/Single.php"],
        "files": ["src/helpers.php"],
        "exclude-from-classmap": ["/database/legacy/", "extra/Old"],
    },
    "autoload-dev": {"psr-4": {"App\\Tests\\": "tests/"}, "classmap": ["tests/fixtures"]},
    "require": {"php": ">=8.1"},
})


def test_a_manifest_gives_its_name_and_both_autoload_tables():
    facts = parse_manifest(MANIFEST)
    assert facts["name"] == "acme/app"
    assert facts["autoload"] == {
        "psr-4": {"App\\": ["src/"], "Lib\\": ["lib/", "legacy/lib"], "": ["fallback/"]},
        "psr-0": {"Twig_": ["twig/"], "Old\\Ns": ["old/"]},
        "classmap": ["database/", "extra/Single.php"],
        "files": ["src/helpers.php"],
        "exclude-from-classmap": ["/database/legacy/", "extra/Old"],
    }
    assert facts["autoload-dev"] == {"psr-4": {"App\\Tests\\": ["tests/"]}, "psr-0": {},
                                     "classmap": ["tests/fixtures"], "files": [], "exclude-from-classmap": []}


def test_a_psr4_prefix_without_its_trailing_separator_gets_one():
    facts = parse_manifest(_composer(autoload={"psr-4": {"App": "src", "\\Lead\\": "lead"}}))
    assert facts["autoload"]["psr-4"] == {"App\\": ["src"], "Lead\\": ["lead"]}


def test_an_invalid_or_oversized_manifest_is_an_empty_manifest(tmp_path):
    """parse_manifest is the model of a text: it raises for one that is no JSON object, and the one load
    (_read_manifest) decides that such a file, or one over the cap, cannot be read: an empty manifest, said"""
    from headrace.php_composer import _empty_manifest, _read_manifest
    from headrace.repository_files import TOO_LARGE, UNPARSED, recorded_refusals
    from headrace.result_notes import check_in_hand
    empty = _empty_manifest()
    assert empty == {"name": "", "autoload": {"psr-4": {}, "psr-0": {}, "classmap": [], "files": [],
                                              "exclude-from-classmap": []},
                     "autoload-dev": {"psr-4": {}, "psr-0": {}, "classmap": [], "files": [],
                                      "exclude-from-classmap": []}}
    for text in ("", "{not json", "[1, 2]", '"text"'):
        with pytest.raises(ValueError):
            parse_manifest(text)
    for text in ('{"autoload": [1]}', '{"name": 3, "autoload": {"psr-4": {"A\\\\": 5}, "classmap": "x", "files": [7]}}'):
        facts = parse_manifest(text)
        assert facts["autoload"] == empty["autoload"] and facts["name"] == "", text
    big = json.dumps({"name": "big/one", "autoload": {"psr-4": {"A\\": "src/"}},
                      "extra": {"pad": "x" * (1 << 20)}})
    for text, kind in (("{not json", UNPARSED), (big, TOO_LARGE)):
        (tmp_path / "composer.json").write_text(text, encoding="utf-8")
        with check_in_hand(), recorded_refusals() as found:
            assert _read_manifest(tmp_path, "") == empty
        assert [refusal.kind for refusal in found] == [kind]
    # A byte order mark is read as no character
    assert parse_manifest("\ufeff" + MANIFEST)["name"] == "acme/app"


def test_the_manifests_on_the_way_from_each_php_file_are_read_once_and_vendor_never(tmp_path):
    root = _write(tmp_path, {
        "composer.json": _composer(name="root/app"),
        "packages/billing/composer.json": _composer(name="acme/billing"),
        "packages/billing/src/Invoice.php": "<?php\n",
        "src/A.php": "<?php\n",
        "vendor/monolog/monolog/composer.json": _composer(name="monolog/monolog"),
        "other/composer.json": _composer(name="never/read"),
        "other/readme.txt": "",
    })
    files = ["src/A.php", "packages/billing/src/Invoice.php", "vendor/monolog/monolog/src/Logger.php",
             "other/readme.txt"]
    manifests = find_composer_manifests(root, files)
    assert sorted(manifests) == ["", "packages/billing"]
    assert manifests[""]["name"] == "root/app" and manifests["packages/billing"]["name"] == "acme/billing"
    assert find_composer_manifests(root, ["other/readme.txt"]) == {}


# ---------- The model ----------

def test_the_model_places_every_autoload_path_relative_to_the_project_root():
    model = build_package_model({"": parse_manifest(MANIFEST),
                                 "packages/billing": parse_manifest(_composer(
                                     name="acme/billing", autoload={"psr-4": {"Billing\\": "src/"},
                                                                    "files": ["../../../outside.php", "boot.php"]}))})
    assert sorted(model) == ["classmap", "exclude-from-classmap", "files", "manifests", "packages", "prefixes"]
    assert model["prefixes"] == [
        ["App\\Tests\\", "psr-4", "tests", True, ""],
        ["Billing\\", "psr-4", "packages/billing/src", False, "packages/billing"],
        ["App\\", "psr-4", "src", False, ""],
        ["Lib\\", "psr-4", "lib", False, ""],
        ["Lib\\", "psr-4", "legacy/lib", False, ""],
        ["", "psr-4", "fallback", False, ""],
        ["Old\\Ns", "psr-0", "old", False, ""],
        ["Twig_", "psr-0", "twig", False, ""],
    ]
    assert model["classmap"] == [["database", False, ""], ["extra/Single.php", False, ""],
                                 ["tests/fixtures", True, ""]]
    # Relative to the project root, with or without a leading /
    assert model["exclude-from-classmap"] == [["database/legacy", False, ""], ["extra/Old", False, ""]]
    # A path outside the project is left out
    assert model["files"] == [["src/helpers.php", False, ""], ["packages/billing/boot.php", False, "packages/billing"]]
    assert model["packages"] == {
        "": {"name": "acme/app", "directories": ["database", "extra/Single.php", "fallback", "legacy/lib", "lib",
                                                 "old", "src", "twig"],
             "test_directories": ["tests", "tests/fixtures"]},
        "packages/billing": {"name": "acme/billing", "directories": ["packages/billing/src"],
                             "test_directories": []},
    }
    assert json.loads(json.dumps(model)) == model


def test_the_scan_records_the_package_model(tmp_path):
    root = _write(tmp_path, {"composer.json": _composer(name="p/p", autoload={"psr-4": {"App\\": "src/"}}),
                             "src/A.php": "<?php\nnamespace App;\nclass A {}\n"})
    project_map = ProjectScanner(root, "php", gitignore=None).scan()
    model = project_map["php_packages"]
    assert model["prefixes"] == [["App\\", "psr-4", "src", False, ""]]
    assert project_php_packages(project_map, None) == model
    without = {key: value for key, value in project_map.items() if key != "php_packages"}
    assert project_php_packages(without, root) == model
    assert project_php_packages(without, None) == empty_php_package_model()
    assert php_package_model(root, project_map["files"]) == model


def test_a_project_without_php_files_has_an_empty_package_model(tmp_path):
    root = _write(tmp_path, {"composer.json": _composer(name="p/p", autoload={"psr-4": {"App\\": "src/"}}),
                             "app.py": "x = 1\n"})
    assert ProjectScanner(root, "python", gitignore=None).scan()["php_packages"] == empty_php_package_model()
    assert empty_php_package_model() == {"manifests": {}, "packages": {}, "prefixes": [], "classmap": [], "files": [],
                                     "exclude-from-classmap": []}


def _php(namespace: str, body: str) -> str:
    return f"<?php\nnamespace {namespace};\n\n{body}\n" if namespace else f"<?php\n{body}\n"


APP = {
    "composer.json": _composer(
        name="acme/app",
        autoload={"psr-4": {"App\\": "src/", "Shared\\": ["lib/a/", "lib/b/"], "": "global/"},
                  "psr-0": {"Twig_": "twig/", "Old\\": "old/"},
                  "classmap": ["database/", "extra/Single.php"],
                  "files": ["src/helpers.php"]},
        **{"autoload-dev": {"psr-4": {"App\\Tests\\": "tests/"}, "classmap": ["tests/support"]}}),
    "src/Http/Controller.php": _php("App\\Http", "class Controller {}"),
    "src/Services/Mailer.php": _php("App\\Services", "const LIMIT = 3;\nfunction send() {}\nclass Mailer {}"),
    "src/Services/Stale.php": _php("App\\Services", "class Other {}"),
    "src/Services/Moved.php": _php("App\\Elsewhere", "class Moved {}"),
    "src/helpers.php": _php("App", "if (!function_exists('App\\\\tap')) {\n    function tap() {}\n}"
                                   "\ndefine('App\\\\VERSION', '1');"),
    "scripts/copy.php": _php("App", "function tap() {}"),
    "lib/a/Thing.php": _php("Shared", "class Thing {}"),
    "lib/b/Other.php": _php("Shared", "interface Other {}"),
    "global/Plain.php": _php("", "class Plain {}"),
    "twig/Twig/Environment.php": _php("", "class Twig_Environment {}"),
    "old/Old/Legacy/Thing.php": _php("Old\\Legacy", "class Thing {}"),
    "database/seeds/UserSeeder.php": _php("", "class UserSeeder {}"),
    "database/factories/Factory.php": _php("Db\\Factories", "abstract class Factory {}"),
    "extra/Single.php": _php("Extra", "trait Single {}"),
    "tests/Unit/MailerTest.php": _php("App\\Tests\\Unit", "class MailerTest {}"),
    "tests/support/Helper.php": _php("Support", "class Helper {}\nfunction assist() {}"),
    "packages/billing/composer.json": _composer(name="acme/billing", autoload={"psr-4": {"Billing\\": "src/"}}),
    "packages/billing/src/Invoice.php": _php("Billing", "class Invoice {}"),
    "vendor/monolog/monolog/composer.json": _composer(name="monolog/monolog",
                                                      autoload={"psr-4": {"Monolog\\": "src/"}}),
    "vendor/monolog/monolog/src/Logger.php": _php("Monolog", "class Logger {}"),
}

MAIN = "src/Http/Controller.php"
TEST = "tests/Unit/MailerTest.php"


def _index(tmp_path, files=None) -> PhpPackageIndex:
    root = _write(tmp_path, files or APP)
    project_map = ProjectScanner(root, "php", gitignore=None).scan()
    return PhpPackageIndex(project_map["php_packages"], project_map["files"], project_map["imports"])

# ---------- Linear time ----------

def _synthetic(count: int) -> tuple:
    """A PSR-4 project of count classes below src/ (App\\M<i>\\C<i>, each importing the next class, a function of its
    own namespace, an external class and an include) and count / 100 nested packages with prefixes of their own"""
    manifests = {"": parse_manifest(_composer(autoload={"psr-4": {"App\\": "src/"}, "files": ["src/helpers.php"]},
                                              **{"autoload-dev": {"psr-4": {"App\\Tests\\": "tests/"}}}))}
    entries, imports = [], {}
    for i in range(count):
        path = f"src/M{i}/C{i}.php"
        entries.append({"path": path, "language": "php", "namespace": f"App\\M{i}", "classes": [f"C{i}"],
                        "top_level_functions": [f"f{i}"], "constants": [f"K{i}"]})
        imports[path] = [f"App\\M{(i + 1) % count}\\C{(i + 1) % count}", f"function:App\\M{i}\\f{i}",
                         f"const:App\\M{(i + 2) % count}\\K{(i + 2) % count}", "Vendor\\Lib\\Thing",
                         f"../M{(i + 3) % count}/C{(i + 3) % count}.php"]
    for k in range(count // 100):
        manifests[f"packages/p{k}"] = parse_manifest(_composer(autoload={"psr-4": {f"Pkg{k}\\": "src/"}}))
        entries.append({"path": f"packages/p{k}/src/Thing.php", "language": "php", "namespace": f"Pkg{k}",
                        "classes": ["Thing"]})
    return manifests, entries, imports


def _best_time(count: int) -> tuple:
    manifests, entries, imports = _synthetic(count)

    def run():
        index = PhpPackageIndex(build_package_model(manifests), entries, imports)
        return [index.targets(path, importer) for importer, paths in imports.items() for path in paths]
    return fastest_and_result(run)


def test_the_package_model_and_resolution_take_linear_time_in_the_number_of_files():
    small, _ = _best_time(750)
    best, found = _best_time(3000)
    assert found[:5] == [["src/M1/C1.php"], [], ["src/M2/C2.php"], [], ["src/M3/C3.php"]]
    assert len(found) == 15000
    # Four times the files: about four times the time (a quadratic step would take about sixteen times), the fastest of
    # five runs each, with the baseline counted as at least 100 milliseconds
    assert best < 2.0, f"{best:.2f}s"
    assert best < 8 * max(small, 0.1), f"{best:.3f}s for 3000 files, {small:.3f}s for 750"


def test_wildcard_path_repositories_match_one_component_wherever_the_wildcard_sits():
    # follow-up item 29: a url whose wildcards sit in its last component is matched against the packages directly
    # below its parent, any other wildcard url against the packages of its depth; both read * within one component
    def repositories(*urls):
        return parse_manifest(_composer(name="x/y", repositories=[{"type": "path", "url": url} for url in urls]))

    manifests = {
        "": repositories("*", "libs/?", "libs/[ab]x"),
        "libs/a": repositories("../*", "../../libs/a"),
        "libs/b": repositories("../../*/b", "../../*/*/deep"),
        "libs/ax": repositories("../../nowhere/*", "../../libs/*/deep"),
        "libs/a/deep": repositories("../../../*"),
        "tools": repositories("../libs/*x", "../*"),
        "tools/b": parse_manifest(_composer(name="x/z")),
    }
    packages = build_package_model(manifests)["packages"]
    assert packages[""]["path_repositories"] == ["libs/a", "libs/ax", "libs/b", "tools"]
    assert packages["libs/a"]["path_repositories"] == ["libs/ax", "libs/b"]
    assert packages["libs/b"]["path_repositories"] == ["libs/a/deep", "tools/b"]
    assert packages["libs/ax"]["path_repositories"] == ["libs/a/deep"]
    assert packages["libs/a/deep"]["path_repositories"] == ["tools"]
    assert packages["tools"]["path_repositories"] == ["libs/ax"]
    assert "path_repositories" not in packages["tools/b"]


def test_only_the_prefixes_a_name_starts_with_are_tried_and_in_composers_order(tmp_path):
    # follow-up item 36: a class name is looked up by its leading parts, not tried against every prefix; the
    # prefixes it starts with keep Composer's order (longest psr-4 first, the empty one last among them, then psr-0),
    # and a name that is a prefix without its trailing separator is the project's own when the prefix's directory
    # holds a file
    index = _index(tmp_path, {
        "composer.json": _composer(autoload={"psr-4": {"App\\": "src/", "App\\Deep\\": "deep/", "": "fb/",
                                                       "Acme\\Tools\\": "tools/", "Ap\\": "ap/"},
                                             "psr-0": {"App_": "zero/"}}),
        "src/A.php": _php("App", "class A {}"),
        "deep/Thing.php": _php("App\\Deep", "class Thing {}"),
        "src/Deep/Other.php": _php("App\\Deep", "class Other {}"),
        "deep/Dup.php": _php("App\\Deep", "class Dup {}"),
        "src/Deep/Dup.php": _php("App\\Deep", "class Dup {}"),
        "fb/Free/Item.php": _php("Free", "class Item {}"),
        "zero/App/Old.php": "<?php\nclass App_Old {}\n",
        "tools/f.php": "<?php\nfunction f() {}\n",
    })
    assert index.targets("App\\Deep\\Thing", "src/A.php") == ["deep/Thing.php"]
    assert index.targets("App\\Deep\\Other", "src/A.php") == ["src/Deep/Other.php"]
    # a class two prefixes could reach resolves through the longer psr-4 prefix first (review M1 of the batch):
    # the lookup by leading parts must keep Composer's order, not the order the lengths were tried in
    assert index.targets("App\\Deep\\Dup", "src/A.php") == ["deep/Dup.php"]
    assert index.targets("Free\\Item", "src/A.php") == ["fb/Free/Item.php"]
    assert index.targets("App_Old", "src/A.php") == ["zero/App/Old.php"]
    assert index.resolve("Acme\\Tools", "src/A.php") == (True, [])
    assert index.resolve("Acme\\Tool", "src/A.php") == (False, [])
