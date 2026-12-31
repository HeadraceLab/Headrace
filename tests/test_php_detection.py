"""PHP project detection, the PHP extension and the scan scope.

A composer.json whose JSON holds an autoload or autoload-dev table marks a PHP project ahead of package.json, go.mod,
the Gradle and Maven files and Cargo.toml (Laravel and Symfony applications ship a root package.json for their
assets); the Python markers stay first. Any other composer.json (a tool manifest without autoloading, or one that is
not valid JSON) stays where it was, last. .php is the only PHP extension, and PHP is a family of its own. vendor/
next to a composer.json and the framework output directories var/cache, var/log (Symfony), bootstrap/cache and
storage/framework (Laravel) next to a composer.json are skipped at any depth.
"""
from pathlib import Path

import pytest

from headrace.languages import EXTENSION_MAP, PHP_SUFFIXES, family_suffixes, language_family
from headrace.source_walk import should_skip_dir, walk_source_files
from headrace import detection
from headrace.utils import detect_language

AUTOLOAD = '{"name": "acme/app", "autoload": {"psr-4": {"App\\\\": "app/"}}}'
AUTOLOAD_DEV = '{"autoload-dev": {"psr-4": {"Tests\\\\": "tests/"}}}'


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.mark.parametrize("composer", [AUTOLOAD, AUTOLOAD_DEV, '{"autoload": {}}'])
@pytest.mark.parametrize("other", ["package.json", "go.mod", "build.gradle", "build.gradle.kts", "settings.gradle",
                                   "settings.gradle.kts", "pom.xml", "Cargo.toml", "tsconfig.json"])
def test_a_composer_json_with_autoloading_wins_over_the_other_build_files(tmp_path, composer, other):
    """Package.swift comes before it, directly after C# (tests/test_swift_detection.py)"""
    assert detect_language(_write(tmp_path, {"composer.json": composer, other: ""}), gitignore=None) == "php"


def test_a_laravel_application_with_a_package_json_is_php(tmp_path):
    root = _write(tmp_path, {"composer.json": AUTOLOAD, "package.json": '{"scripts": {"dev": "vite"}}',
                             "vite.config.js": "export default {}\n", "app/Models/User.php": "<?php\n"})
    assert detect_language(root, gitignore=None) == "php"


@pytest.mark.parametrize("marker", ["setup.py", "pyproject.toml", "requirements.txt"])
def test_the_python_markers_stay_first(tmp_path, marker):
    assert detect_language(_write(tmp_path, {"composer.json": AUTOLOAD, marker: ""}), gitignore=None) == "python"


@pytest.mark.parametrize("composer", ['{"name": "acme/tool", "require": {"php": ">=8.1"}}', "", "{not json",
                                      '{"autoload": ["src/"]}', '{"autoload": "src/"}', "[1, 2]"])
def test_any_other_composer_json_stays_last(tmp_path, composer):
    assert detect_language(_write(tmp_path / "with-js", {"composer.json": composer, "package.json": ""}), gitignore=None) == "javascript"
    assert detect_language(_write(tmp_path / "with-rust", {"composer.json": composer, "Cargo.toml": ""}), gitignore=None) == "rust"
    assert detect_language(_write(tmp_path / "alone", {"composer.json": composer}), gitignore=None) == "php"


def test_a_composer_json_directory_is_no_marker_with_autoloading(tmp_path):
    root = _write(tmp_path, {"composer.json/x": "", "package.json": ""})
    assert detect_language(root, gitignore=None) == "javascript"


def test_vendor_alone_is_no_marker(tmp_path):
    assert detect_language(_write(tmp_path, {"vendor/autoload.php": "<?php\n"}), gitignore=None) == "python"


def test_the_docstring_names_the_order():
    doc = " ".join(detection.__doc__.split())
    # C# and Swift come between Python and PHP, see tests/test_csharp_detection.py and tests/test_swift_detection.py
    assert ("Look for the markers of Python, C# (a *.csproj, or a *.sln or *.slnx that names a .csproj), Swift (a "
            "Package.swift, or an *.xcodeproj or *.xcworkspace directory with a .swift file within three directory "
            "levels), C++ (CMakeLists.txt, meson.build, vcpkg.json, conanfile.txt, conanfile.py, compile_commands.json, "
            "a *.vcxproj, or a *.sln or *.slnx that names a .vcxproj, with a C++ source within three directory "
            "levels), PHP (a composer.json with an autoload or autoload-dev table), R (a DESCRIPTION or _targets.R "
            "file in the root with an .R or .r file within three directory levels), JavaScript (TypeScript when "
            "tsconfig.json is also present), Go (go.mod, or go.work for a workspace whose modules lie below the "
            "root), Kotlin, Java, Rust, PHP (any other composer.json), R again (a renv.lock or *.Rproj file) and C++ "
            "again (a Makefile, GNUmakefile, BUILD, "
            "BUILD.bazel, WORKSPACE or MODULE.bazel with a C++ source within three directory levels) in that "
            "order") in doc
    assert "a composer.json that is not valid JSON has no autoload table" in doc


# ---------- extension and family ----------

def test_the_php_extension_and_family():
    assert PHP_SUFFIXES == (".php",)
    assert EXTENSION_MAP["php"] == {".php"}
    assert language_family("php") == "php" and family_suffixes("php") == {".php"}


# ---------- scan scope ----------

def test_vendor_next_to_a_composer_json_is_skipped_at_any_depth(tmp_path):
    root = _write(tmp_path, {"composer.json": AUTOLOAD, "packages/pay/composer.json": AUTOLOAD,
                             "packages/pay/src/A.php": "<?php\n", "packages/pay/vendor/x/y/B.php": "<?php\n",
                             "lib/vendor/Kept.php": "<?php\n"})
    files = walk_source_files(root, {".php"}, gitignore=None)
    assert files == ["lib/vendor/Kept.php", "packages/pay/src/A.php"]
    assert should_skip_dir(str(root / "packages/pay"), "vendor", root, gitignore=None)


@pytest.mark.parametrize("output", ["var/cache", "var/log", "bootstrap/cache", "storage/framework"])
def test_framework_output_next_to_a_composer_json_is_skipped_at_any_depth(tmp_path, output):
    first, second = output.split("/")
    root = _write(tmp_path, {"composer.json": AUTOLOAD, f"{output}/dev/Container.php": "<?php\n",
                             "apps/shop/composer.json": AUTOLOAD, f"apps/shop/{output}/views/a.php": "<?php\n",
                             "apps/shop/src/Kernel.php": "<?php\n",
                             f"{first}/kept/Other.php": "<?php\n",
                             f"lib/{output}/NotOutput.php": "<?php\n"})
    files = walk_source_files(root, {".php"}, gitignore=None)
    assert files == sorted(["apps/shop/src/Kernel.php", f"{first}/kept/Other.php", f"lib/{output}/NotOutput.php"])
    assert should_skip_dir(str(root / "apps/shop" / first), second, root, gitignore=None)
    assert not should_skip_dir(str(root / "lib" / first), second, root, gitignore=None)
    # The first directory itself (var, bootstrap, storage) is source: only the output directory inside it is skipped
    assert not should_skip_dir(str(root / "apps/shop"), first, root, gitignore=None)


def test_the_directory_above_the_project_root_is_never_read(tmp_path):
    # A project rooted at a Laravel application's bootstrap directory: its cache directory is source of this project
    root = _write(tmp_path, {"composer.json": AUTOLOAD, "bootstrap/cache/a.php": "<?php\n"})
    assert walk_source_files(root / "bootstrap", {".php"}, gitignore=None) == ["cache/a.php"]


def test_the_php_output_table():
    from headrace.source_walk import OUTPUT_DIRS, PHP_OUTPUT_DIRS, VENDOR_MARKERS
    assert PHP_OUTPUT_DIRS == {"var/cache": ("composer.json",), "var/log": ("composer.json",),
                               "bootstrap/cache": ("composer.json",), "storage/framework": ("composer.json",)}
    assert all(OUTPUT_DIRS[path] == (("composer.json",),) for path in PHP_OUTPUT_DIRS)
    assert VENDOR_MARKERS == ("go.mod", "Cargo.toml", "composer.json")
