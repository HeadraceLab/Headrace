"""The Composer autoload index (headrace.php_packages.PhpPackageIndex): Composer's order of the classmap, PSR-4
and PSR-0, and the project's own names (split out of tests/test_php_packages.py, whose docstring describes the
package model and the rule for the project's own)."""
import time

import pytest

from headrace.php_packages import PhpPackageIndex

from test_php_packages import _write, _composer, _php, MAIN, _index


# ---------- Composer's order: the classmap, then psr-4 longest first, then psr-0 longest first ----------

ORDER = {
    "composer.json": _composer(autoload={"psr-4": {"App\\": "src/", "": "fb/", "Shared\\": "s4/"},
                                         "psr-0": {"App\\Models\\": "lib/", "Legacy\\": "old/", "Shared\\": "s0/"},
                                         "classmap": ["cm/"]}),
    "src/Models/User.php": _php("App\\Models", "class User {}"),
    "lib/App/Models/User.php": _php("App\\Models", "class User {}"),
    "fb/Legacy/Thing.php": _php("Legacy", "class Thing {}"),
    "old/Legacy/Thing.php": _php("Legacy", "class Thing {}"),
    "cm/Post.php": _php("App\\Models", "class Post {}"),
    "src/Models/Post.php": _php("App\\Models", "class Post {}"),
    "s4/Foo.php": _php("Shared", "class Foo {}"),
    "s0/Shared/Foo.php": _php("Shared", "class Foo {}"),
    "src/Http/Controller.php": _php("App\\Http", "class Controller {}"),
}


def test_a_shorter_psr4_prefix_wins_over_a_longer_psr0_prefix(tmp_path):
    index = _index(tmp_path, ORDER)
    assert index.targets("App\\Models\\User", MAIN) == ["src/Models/User.php"]


def test_the_empty_psr4_prefix_wins_over_a_psr0_prefix(tmp_path):
    index = _index(tmp_path, ORDER)
    assert index.targets("Legacy\\Thing", MAIN) == ["fb/Legacy/Thing.php"]


def test_the_classmap_wins_over_a_psr4_prefix(tmp_path):
    index = _index(tmp_path, ORDER)
    assert index.targets("App\\Models\\Post", MAIN) == ["cm/Post.php"]


def test_one_prefix_in_both_standards_resolves_through_psr4(tmp_path):
    index = _index(tmp_path, ORDER)
    assert index.targets("Shared\\Foo", MAIN) == ["s4/Foo.php"]
    rows = [row[:3] for row in index.model["prefixes"]]
    assert rows == [["Shared\\", "psr-4", "s4"], ["App\\", "psr-4", "src"], ["", "psr-4", "fb"],
                    ["App\\Models\\", "psr-0", "lib"], ["Legacy\\", "psr-0", "old"], ["Shared\\", "psr-0", "s0"]]


def test_a_non_test_importer_skips_an_autoload_dev_prefix_into_an_autoload_directory(tmp_path):
    index = _index(tmp_path, {
        "composer.json": _composer(autoload={"psr-4": {"App\\": "src/"}},
                                   **{"autoload-dev": {"psr-4": {"App\\Tests\\": "src/"}}}),
        "src/Foo.php": "<?php\nclass Foo {}\n",
        "src/Tests/Foo.php": "<?php\nclass Foo {}\n",
    })
    assert index.resolve("App\\Tests\\Foo", "x.php") == (True, ["src/Tests/Foo.php"])


def test_a_composer_json_edited_between_two_cached_scans_changes_the_model_and_the_resolution(tmp_path):
    import os
    from headrace.scanning import ProjectScanning
    root = _write(tmp_path, {"composer.json": _composer(autoload={"psr-4": {"Old\\": "src/"}})})
    for rel, text in (("src/A.php", _php("New", "use New\\B;\nclass A {}")), ("src/B.php", _php("New", "class B {}"))):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        past = time.time() - 3600
        os.utime(path, (past, past))

    def resolved(project_map):
        index = PhpPackageIndex(project_map["php_packages"], project_map["files"], project_map["imports"])
        return [row[0] for row in project_map["php_packages"]["prefixes"]], index.targets("New\\B", "src/A.php")

    assert resolved(ProjectScanning(root, "php", gitignore=None).project_map) == (["Old\\"], [])
    (root / "composer.json").write_text(_composer(autoload={"psr-4": {"New\\": "src/"}}), encoding="utf-8")
    for project_map in (ProjectScanning(root, "php", gitignore=None).project_map, ProjectScanning(root, "php", gitignore=None).scan_parallel()):
        assert resolved(project_map) == (["New\\"], ["src/B.php"])


# ---------- The project's own: a namespace a scanned file declares, or a mapped directory that holds files ----------

SHARED_VENDOR = {
    "composer.json": _composer(autoload={"psr-4": {"Composer\\": "src/Composer/"}}),
    "src/Composer/Command/Run.php": _php("Composer\\Command", "class Run {}"),
    "src/Composer/Util/Http.php": _php("Composer\\Util", "class Http {}"),
    "src/Composer/Legacy/Old.php": "<?php\nclass Old {}\n",
    # Declares Composer\Tools outside src/Composer/Tools/, which holds no file
    "src/Other/Tools.php": _php("Composer\\Tools", "class Tools {}"),
}
RUN = "src/Composer/Command/Run.php"


def test_a_vendor_package_under_the_project_prefix_is_external(tmp_path):
    index = _index(tmp_path, SHARED_VENDOR)
    # No scanned file declares Composer\Pcre or below it, and src/Composer/Pcre/ holds no file
    assert index.resolve("Composer\\Pcre\\Preg", RUN) == (False, [])
    assert index.is_external("Composer\\Semver\\Constraint\\Constraint", RUN)
    assert index.is_external("function:Composer\\Pcre\\match", RUN)


def test_a_name_in_a_namespace_the_project_declares_is_its_own(tmp_path):
    index = _index(tmp_path, SHARED_VENDOR)
    assert index.resolve("Composer\\Util\\Missing", RUN) == (True, [])
    # A namespace import of the project's own namespace
    assert index.resolve("Composer\\Command", RUN) == (True, [])
    assert index.resolve("Composer", RUN) == (True, [])
    assert index.resolve("function:Composer\\Util\\missing", RUN) == (True, [])
    # Only the declared namespace makes these own: the prefix maps them into src/Composer/Tools/, which holds no file
    assert index.resolve("Composer\\Tools\\Missing", RUN) == (True, [])
    assert index.resolve("function:Composer\\Tools\\x", RUN) == (True, [])


DEV_PATHS = {
    "composer.json": _composer(autoload={"psr-4": {"App\\": "src/"}},
                               **{"autoload-dev": {"psr-4": {"Fix\\": "fixtures/", "Both\\": "src/"},
                                                   "classmap": ["src/Dev/"], "files": ["src/Extra/dev.php"]}}),
    "src/Main.php": "<?php\nclass Main {}\n",
    "src/Dev/Tool.php": "<?php\nclass Tool {}\n",
    "src/Extra/dev.php": "<?php\nfunction dev_tool() {}\n",
    "fixtures/F.php": "<?php\nclass F {}\n",
    "tests/MainTest.php": "<?php\nclass MainTest {}\n",
}


@pytest.mark.parametrize("name", ["Fix\\Gone", "Both\\Gone", "App\\Dev\\Gone", "App\\Extra\\Gone"])
def test_the_directory_clause_sees_the_autoload_dev_paths_from_test_importers_only(tmp_path, name):
    index = _index(tmp_path, DEV_PATHS)
    # An autoload-dev prefix (also Both\\ on src/, a directory of both tables and so main code), or a directory that
    # only autoload-dev files hold (a classmap path, a files entry), makes the name the project's own for a test
    # importer and for no other
    assert index.resolve(name, "tests/MainTest.php") == (True, [])
    assert index.resolve(name, "src/Main.php") == (False, [])


def test_a_name_whose_mapped_directory_holds_scanned_files_is_its_own(tmp_path):
    index = _index(tmp_path, SHARED_VENDOR)
    # src/Composer/Legacy/Old.php declares no namespace, but the prefix maps Composer\Legacy to its directory
    assert index.resolve("Composer\\Legacy\\Gone", RUN) == (True, [])


def test_a_psr0_prefix_without_a_separator_matches_on_a_segment_boundary_only(tmp_path):
    index = _index(tmp_path, {
        "composer.json": _composer(autoload={"psr-0": {"Twig": "legacy0/"}}),
        "legacy0/Twig/Environment.php": "<?php\nclass Twig_Environment {}\n",
        "src/A.php": "<?php\nclass A {}\n",
    })
    assert index.targets("Twig_Environment", "src/A.php") == ["legacy0/Twig/Environment.php"]
    assert index.resolve("Twig_Missing", "src/A.php") == (True, [])
    # a name exactly as long as the prefix is looked up by it too (the prefix index stops only past the name's
    # length): the project's own, through the directory the prefix maps it into
    assert index.resolve("Twig", "src/A.php") == (True, [])
    assert index.resolve("Twig\\X", "src/A.php") == (True, [])
    assert index.resolve("TwigBridge\\Foo", "src/A.php") == (False, [])
    assert index.resolve("Twigx", "src/A.php") == (False, [])


CLASSMAP_ONLY = {
    "composer.json": _composer(autoload={"classmap": ["src/"], "files": ["lib/Helpers.php"]},
                               **{"autoload-dev": {"classmap": ["tests/_files"],
                                                   "files": ["tests/unit/AbstractCase.php"]}}),
    "src/Event/Telemetry/Info.php": _php("Acme\\Event\\Telemetry", "final class Info {}"),
    "src/Event/Finished.php": _php("Acme\\Event", "use Acme\\Event\\Telemetry;\nfinal class Finished {}"),
    "lib/Helpers.php": _php("Acme\\Util", "final class Helper {}\nfunction helper_fn() {}"),
    "tests/unit/AbstractCase.php": _php("Acme\\Event", "abstract class AbstractCase {}"),
    "tests/unit/FinishedTest.php": _php("Acme\\Event", "final class FinishedTest extends AbstractCase {}"),
}


def test_the_classes_of_the_autoloaded_files_join_the_class_index(tmp_path):
    index = _index(tmp_path, CLASSMAP_ONLY)
    assert index.targets("Acme\\Util\\Helper", "src/Event/Finished.php") == ["lib/Helpers.php"]
    assert index.targets("Acme\\Event\\AbstractCase", "tests/unit/FinishedTest.php") == [
        "tests/unit/AbstractCase.php"]
    assert index.targets("function:Acme\\Util\\helper_fn", "src/Event/Finished.php") == ["lib/Helpers.php"]


def test_in_a_classmap_only_project_the_declared_namespaces_are_the_projects_own(tmp_path):
    index = _index(tmp_path, CLASSMAP_ONLY)
    assert index.targets("Acme\\Event\\Telemetry\\Info", "src/Event/Finished.php") == [
        "src/Event/Telemetry/Info.php"]
    assert index.resolve("Acme\\Event\\Telemetry", "src/Event/Finished.php") == (True, [])
    assert index.resolve("Acme\\Event\\Code", "src/Event/Finished.php") == (True, [])
    assert index.resolve("Exception", "src/Event/Finished.php") == (False, [])
    assert index.resolve("Vendor\\Lib\\Thing", "src/Event/Finished.php") == (False, [])
    # A bare name: its own when it or a namespace below it is declared
    assert index.resolve("Acme", "src/Event/Finished.php") == (True, [])
    assert index.resolve("Nothing", "src/Event/Finished.php") == (False, [])


def test_a_namespace_below_a_declared_one_makes_the_names_above_it_own(tmp_path):
    index = _index(tmp_path, {
        "composer.json": _composer(autoload={"classmap": ["src/"]}),
        "src/Event/Telemetry/Info.php": _php("Acme\\Event\\Telemetry", "final class Info {}"),
    })
    importer = "src/Event/Telemetry/Info.php"
    assert index.resolve("Acme\\Event\\Missing", importer) == (True, [])
    assert index.resolve("Acme", importer) == (True, [])
    assert index.resolve("Acme\\Other\\X", importer) == (False, [])


EXCLUDED = {
    "composer.json": _composer(autoload={"classmap": ["src/", "lib/Kept.php"], "files": ["src/Fixtures/boot.php"],
                                         "exclude-from-classmap": ["src/Fixtures/", "/lib/Kept.php"]},
                               **{"autoload-dev": {"exclude-from-classmap": ["src/Dev"]}}),
    "src/A.php": _php("Acme", "use Acme\\Fix\\F;\nclass A {}"),
    "src/Fixtures/F.php": _php("Acme\\Fix", "use Acme\\A;\nclass F {}"),
    "src/Fixtures/boot.php": _php("Acme\\Fix", "class Boot {}"),
    "src/Dev/D.php": _php("Acme\\Dev", "class D {}"),
    "src/FixturesOther/G.php": _php("Acme\\Other", "class G {}"),
    "lib/Kept.php": _php("Acme\\Lib", "class Kept {}"),
}


def test_the_class_index_leaves_out_the_classmap_files_under_an_excluded_path(tmp_path):
    index = _index(tmp_path, EXCLUDED)
    assert index.model["exclude-from-classmap"] == [["src/Fixtures", False, ""], ["lib/Kept.php", False, ""],
                                                    ["src/Dev", True, ""]]
    # Excluded in either section, the leading / read as relative to the manifest: the name is the project's own
    # (a scanned file declares its namespace) and reaches no file
    for name in ("Acme\\Fix\\F", "Acme\\Lib\\Kept", "Acme\\Dev\\D"):
        assert index.resolve(name, "src/A.php") == (True, []), name
    assert index.targets("Acme\\A", "src/Fixtures/F.php") == ["src/A.php"]
    # A prefix on a path segment boundary only, and the files tables are never excluded
    assert index.targets("Acme\\Other\\G", "src/A.php") == ["src/FixturesOther/G.php"]
    assert index.targets("Acme\\Fix\\Boot", "src/A.php") == ["src/Fixtures/boot.php"]



WILDCARDS = {
    "composer.json": _composer(autoload={"classmap": ["src/", "lib/"],
                                         "exclude-from-classmap": ["src/Tests/*", "**/Fixtures/**", "src/*/Legacy",
                                                                   "lib/Old"]}),
    "src/A.php": _php("Acme", "class A {}"),
    "src/B.php": _php("Acme", "class B {}"),
    "src/Tests/T.php": _php("Acme\\Tests", "class T {}"),
    "src/Tests/Unit/U.php": _php("Acme\\Tests\\Unit", "class U {}"),
    "src/TestsKit/K.php": _php("Acme\\TestsKit", "class K {}"),
    "lib/src/Tests/N.php": _php("Acme\\Nested", "class N {}"),
    "src/Fixtures/F.php": _php("Acme\\Fixtures", "class F {}"),
    "lib/deep/Fixtures/data/G.php": _php("Acme\\Deep", "class G {}"),
    "src/FixturesKit/H.php": _php("Acme\\FixturesKit", "class H {}"),
    "src/Core/Legacy/L.php": _php("Acme\\Core\\Legacy", "class L {}"),
    "src/Core/Deep/Legacy/M.php": _php("Acme\\Core\\Deep\\Legacy", "class M {}"),
    "lib/Old/O.php": _php("Acme\\Old", "class O {}"),
    "lib/OldKit/P.php": _php("Acme\\OldKit", "class P {}"),
}


@pytest.mark.parametrize("name, excluded", [
    # * matches within one path segment, and the pattern is a prefix on a segment boundary
    ("Acme\\Tests\\T", True),
    ("Acme\\Tests\\Unit\\U", True),
    ("Acme\\TestsKit\\K", False),
    # ... a prefix of the project-relative path, not a substring of it: src/Tests/* reaches no lib/src/Tests/
    ("Acme\\Nested\\N", False),
    ("Acme\\Core\\Legacy\\L", True),
    ("Acme\\Core\\Deep\\Legacy\\M", False),
    # ** matches across segments
    ("Acme\\Fixtures\\F", True),
    ("Acme\\Deep\\G", True),
    ("Acme\\FixturesKit\\H", False),
    # A plain entry stays a path prefix
    ("Acme\\Old\\O", True),
    ("Acme\\OldKit\\P", False),
    ("Acme\\A", False),
])
def test_exclude_from_classmap_reads_composers_wildcards(tmp_path, name, excluded):
    index = _index(tmp_path, WILDCARDS)
    assert (index.targets(name, "src/B.php") == []) is excluded, index.targets(name, "src/B.php")
