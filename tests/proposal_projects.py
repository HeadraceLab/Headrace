"""The generator of the projects the tests of init's path proposals run on (design-init-proposals-refresh-20261129.md,
section 4: "one description gives test files over the limits in a test directory or beside the sources, a vendored
directory, own files with findings"), one per language family. Generated code has no proposal (the designer's answer
4.3 of reply 10), so the generator writes no generated file.

A description is a set of parts (PARTS); each part writes a file of the family's layout: `big` parts hold more lines
than the end of the range above every family's built-in file limit (a size finding at its level, asked of the product:
design A), `small` parts hold a few lines. `own` is the family's own source file;
`own_big` gives it a size finding. Not a test module: the tests import it.
"""
from pathlib import Path
from typing import Dict, Iterable

from _size_limits import over
from headrace.languages import FAMILY_NAMES

# The parts a description may name
PARTS = ("own_big", "test_dir_big", "test_dir_small", "test_beside_big", "test_beside_small", "vendored_big",
         "vendored_small")
BIG, SMALL = max(over(family) for family in FAMILY_NAMES), 3


def _lines(statement: str, count: int, head: str = "", tail: str = "") -> str:
    body = [statement.format(i=i) for i in range(count)]
    return head + "\n".join(body) + "\n" + tail


class Family:
    """A family's layout: its marker files, the paths of each part (None: the family has no such place), and how a
    file of n statements is written"""

    def __init__(self, name, markers, own, test_dir, test_beside, vendored, write):
        self.name, self.markers, self.own = name, markers, own
        self.paths = {"test_dir": test_dir, "test_beside": test_beside, "vendored": vendored}
        self.write = write


_CSPROJ = '<Project Sdk="Microsoft.NET.Sdk"></Project>\n'
_CSHARP_MARKERS = {"Shop.sln": "\n", "src/Shop/Shop.csproj": _CSPROJ, "tests/Shop.Tests/Shop.Tests.csproj": _CSPROJ}

FAMILIES: Dict[str, Family] = {
    "python": Family("python", {"pyproject.toml": "[project]\nname = 'shop'\n"}, "shop/core.py",
                     "tests/test_core.py", "shop/core_test.py", "lib/third_party/dep/vendored.py",
                     lambda n: _lines("value_{i} = {i}", n)),
    "go": Family("go", {"go.mod": "module example.com/tgo\n\ngo 1.22\n"}, "pkg/store/store.go",
                 "test/e2e/big_test.go", "pkg/store/store_test.go", "third_party/forked/lib.go",
                 lambda n: _lines("var V{i} = {i}", n, "package x\n\n")),
    "js": Family("js", {"package.json": '{"name": "shop"}\n'}, "src/core.js", "test/core.test.js",
                 "src/core.spec.js", "lib/vendor/dep/vendored.js", lambda n: _lines("export const VALUE_{i} = {i};", n)),
    "jvm": Family("jvm", {"pom.xml": "<project></project>\n"}, "src/main/java/shop/Core.java",
                  "src/test/java/shop/CoreTest.java", None, "src/main/java/shop/third_party/Vendored.java",
                  lambda n: _lines("    int field{i} = {i};", n, "package shop;\n\nclass Holder {\n", "}\n")),
    "rust": Family("rust", {"Cargo.toml": "[package]\nname = \"shop\"\nversion = \"0.1.0\"\n"}, "src/core.rs",
                   "tests/integration.rs", "src/core_test.rs", "src/third_party/vendored.rs",
                   lambda n: _lines("pub const VALUE_{i}: i32 = {i};", n)),
    "php": Family("php", {"composer.json": '{"name": "shop/shop"}\n'}, "src/Core.php", "tests/CoreTest.php",
                  "src/CoreTest.php", "lib/third_party/Vendored.php", lambda n: _lines("$value{i} = {i};", n, "<?php\n")),
    "csharp": Family("csharp", _CSHARP_MARKERS, "src/Shop/Core.cs", "tests/Shop.Tests/CoreTests.cs",
                     "src/Shop/CoreTests.cs", "src/third_party/Vendored.cs",
                     lambda n: _lines("    public int Field{i} = {i};", n, "namespace Shop;\n\npublic class Holder\n{\n",
                                      "}\n")),
    "swift": Family("swift", {"Package.swift": "// swift-tools-version:5.9\nimport PackageDescription\n"},
                    "Sources/Shop/Core.swift", "Tests/ShopTests/CoreTests.swift", "Sources/Shop/CoreTests.swift",
                    "Sources/third_party/Vendored.swift", lambda n: _lines("let value{i} = {i}", n)),
    "cpp": Family("cpp", {"CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\n"}, "src/core.cc",
                  "tests/core_test.cc", "src/core_test.cc", "third_party/dep/vendored.cc",
                  lambda n: _lines("int value_{i} = {i};", n)),
    "r": Family("r", {"DESCRIPTION": "Package: shop\nVersion: 0.1\n"}, "R/core.R", "tests/testthat/test-core.R",
                "R/test-core.R", "inst/third_party/vendored.R", lambda n: _lines("value_{i} <- {i}", n)),
}


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def make_project(root: Path, family: str, parts: Iterable[str]) -> Path:
    """Write the project of family with the parts named (PARTS) below root; the family's own file is always written
    (with a size finding for own_big). A part the family has no place for (a test beside the sources in Java) is
    skipped"""
    layout = FAMILIES[family]
    parts = set(parts)
    unknown = parts - set(PARTS)
    assert not unknown, unknown
    for rel, text in layout.markers.items():
        write(root, rel, text)
    write(root, layout.own, layout.write(BIG if "own_big" in parts else SMALL))
    for part in sorted(parts - {"own_big"}):
        kind, size = part.rsplit("_", 1)
        rel = layout.paths[kind]
        if rel is not None:
            write(root, rel, layout.write(BIG if size == "big" else SMALL))
    return root


# ---------- the shapes of the two framework templates with candidates (stream init-candidates) ----------

_PHP_CLASS = ("<?php\n\nnamespace {namespace};\n\nclass {name}\n{{\n    public function run(): void\n    {{\n    }}\n"
              "}}\n")
_LARAVEL_COMPOSER = ('{"name": "example/bookings", "autoload": {"psr-4": {"App\\\\": "app/", '
                     '"Database\\\\Seeders\\\\": "database/seeders/"}}, "autoload-dev": {"psr-4": {"Tests\\\\": '
                     '"tests/"}}}\n')


def _php(namespace: str, name: str) -> str:
    return _PHP_CLASS.format(namespace=namespace, name=name)


# A part of a shape: path -> text. own: the project's own files without a finding of test_presence; own_finding: an
# own file with one (no candidate names it); the candidates' places (migration_big and seeder_big also with a size
# finding, which no candidate takes); vendored: a vendored file with findings (a size
# finding and the test-file finding); vendored_<candidate>: a vendored file a candidate also matches
FRAMEWORK_SHAPES: Dict[str, Dict[str, Dict[str, str]]] = {
    "django": {
        "own": {"shop/__init__.py": "", "shop/models.py": "class Product:\n    name = 'tea'\n",
                "shop/tests/__init__.py": "", "shop/tests/test_models.py": "from shop.models import Product\n"},
        "own_finding": {"shop/views.py": "def index():\n    return 1\n"},
        "manage": {"manage.py": "import sys\n\n\ndef main():\n    print(sys.argv)\n"},
        "migration": {"shop/migrations/__init__.py": "", "shop/migrations/0001_initial.py": "OPERATIONS = []\n"},
        "migration_package": {"shop/migrations/__init__.py": ""},
        "migration_big": {"shop/migrations/0003_big.py": _lines("value_{i} = {i}", BIG)},
        "vendored": {"lib/third_party/dep/vendored.py": _lines("value_{i} = {i}", BIG)},
        "vendored_migration": {"lib/third_party/legacy/migrations/0002_legacy.py": "OPERATIONS = []\n"},
    },
    "laravel": {
        "own": {"composer.json": _LARAVEL_COMPOSER, "app/Models/Booking.php": _php("App\\Models", "Booking"),
                "tests/Feature/BookingTest.php": _php("Tests\\Feature", "BookingTest")},
        "own_finding": {"app/Http/Controllers/BookingController.php": _php("App\\Http\\Controllers",
                                                                           "BookingController")},
        "seeder": {"database/seeders/BookingSeeder.php": _php("Database\\Seeders", "BookingSeeder")},
        "provider": {"app/Providers/AppServiceProvider.php": _php("App\\Providers", "AppServiceProvider")},
        "seeder_big": {"database/seeders/BigSeeder.php": _lines("$value{i} = {i};", BIG, "<?php\n")},
        "vendored": {"lib/third_party/Vendored.php": _lines("$value{i} = {i};", BIG, "<?php\n")},
        "vendored_provider": {"app/Providers/third_party/Dep.php": _php("Dep", "Dep")},
    },
}


def make_framework_project(root: Path, template: str, parts: Iterable[str]) -> Path:
    """Write the shape of template (django or laravel) with its own files and the parts named below root"""
    shape = FRAMEWORK_SHAPES[template]
    for part in ("own", *sorted(set(parts) - {"own"})):
        for rel, text in shape[part].items():
            write(root, rel, text)
    return root


# ---------- the shapes of the test-file names proposal (stream init-names) ----------

_PY = "def run():\n    return 1\n"
_JS = "export function run() {\n  return 1;\n}\n"
_PHP_TEST = "<?php\n\nclass {name}\n{{\n    public function testRun(): void\n    {{\n    }}\n}}\n"


def _php_test(name: str) -> str:
    return _PHP_TEST.format(name=name)


# A part of a shape: path -> text. own: a source file with its default test file; gain: a source file whose only test
# file is named by a candidate of the family; finding: a source file without any test file; claimed: a source file
# whose only candidate-named test file also fits a longer stem's name (the lead's ruling 2 of 2026-12-01: it belongs
# to the longer stem alone); vendored_gain: a candidate-named test of the vendored file the path proposals'
# generator writes (FAMILIES[family].paths["vendored"]), which the vendored exemption takes out of every check
NAMES_SHAPES: Dict[str, Dict[str, Dict[str, str]]] = {
    "python": {
        "own": {"pyproject.toml": "[project]\nname = 'shop'\n", "shop/core.py": _PY, "tests/test_core.py": _PY},
        "gain": {"shop/orders.py": _PY, "tests/test_orders_create.py": _PY, "tests/test_orders_cancel.py": _PY},
        "gain_2": {"shop/billing.py": _PY, "tests/test_monthly_billing.py": _PY},
        "finding": {"shop/views.py": _PY},
        "claimed": {"shop/package.py": _PY, "shop/alias_package.py": _PY, "tests/test_alias_package.py": _PY,
                    "tests/test_root_alias_package.py": _PY},
        "vendored_gain": {"tests/test_vendored_legacy.py": _PY},
    },
    "js": {
        "own": {"package.json": '{"name": "shop"}\n', "src/core.js": _JS, "test/core.test.js": _JS},
        "gain": {"src/orders.ts": _JS, "test/orders-test.ts": _JS},
        "gain_2": {"src/billing.js": _JS, "test/billing.monthly.spec.js": _JS},
        "finding": {"src/views.js": _JS},
        "vendored_gain": {"test/vendored-test.js": _JS},
    },
    "php": {
        "own": {"composer.json": '{"name": "shop/shop"}\n', "src/Core.php": _php("Shop", "Core"),
                "tests/CoreTest.php": _php_test("CoreTest")},
        "gain": {"src/Auth/Gate.php": _php("Shop\\Auth", "Gate"), "tests/Auth/AuthGateTest.php": _php_test("AuthGateTest")},
        "gain_2": {"src/Auth/Guard.php": _php("Shop\\Auth", "Guard"),
                   "tests/Auth/AuthGuardTest.php": _php_test("AuthGuardTest")},
        "finding": {"src/Views.php": _php("Shop", "Views")},
        "claimed": {"src/AliasPackage.php": _php("Shop", "AliasPackage"),
                    "src/RootAliasPackage.php": _php("Shop", "RootAliasPackage"),
                    "tests/RootAliasPackageTest.php": _php_test("RootAliasPackageTest")},
        "vendored_gain": {"tests/AuthVendoredTest.php": _php_test("AuthVendoredTest")},
    },
}


def make_names_project(root: Path, family: str, parts: Iterable[str]) -> Path:
    """Write the names shape of family with its own files and the parts named below root"""
    shape = NAMES_SHAPES[family]
    for part in ("own", *sorted(set(parts) - {"own"})):
        for rel, text in shape[part].items():
            write(root, rel, text)
    return root
