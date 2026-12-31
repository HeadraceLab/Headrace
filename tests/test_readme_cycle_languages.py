"""The "Applies to" cell of the "Circular dependencies" row in the GUIDE feature table matches what cycle
detection actually does.

File-level cycles are built from the edges left after imports are resolved to files in the project
(ImportResolver: Python module imports, relative paths starting with ./ or ../, Go import paths through go.mod,
Java and Kotlin imports through the package index of the scanned files, Rust `use` paths through the module tree of
the crate, PHP `use` imports through the Composer autoload tables, C# `using` directives through the namespaces the
project's files declare, Swift imports through the modules of the package manifests, C++ includes through the include roots, and imports that exactly equal the relative path of a file in the project); layer-level cycles
follow the layers in the rules file. Small projects with the default layers below show that Python, JS/TS, Go, Java,
Kotlin, Rust, PHP, C#, Swift and C++ detect file-level and layer-level cycles, which are exactly the entries in the GUIDE's
language column. The
Java project imports a type (`import a.b.C`), the Kotlin project a type in one direction and a package-level function
in the other (`import a.b.f`), and neither keeps its files in directories that spell the package, which Kotlin allows
and the package index does not need. The Rust crate root declares the two modules (`mod views; mod services;`), each
of which uses a type of the other through `use crate::...`; the crate root is not part of the cycle. The PHP project
maps `App\\` to `src/` with PSR-4, and each of the two classes imports the other with `use App\\...`. The C# project
holds one `App.csproj` at its root, and each of the two classes names the other through a `using` of the other's
namespace. The Swift package declares a views and a services target in its `Package.swift`, each depending on the
other, and each of the two types imports the other's module and uses its type, resolved through the module model of
the package manifests. The C++ project holds a `CMakeLists.txt` at its root, and each of the two headers includes the
other by its path below the include root `src`.
"""
import re
from pathlib import Path

import pytest

from headrace import Headrace

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")

# language value -> (language name in the GUIDE, the two files that form a views <-> services cycle)
CYCLE_PROJECTS = {
    "python": ("Python", {
        "src/views/v.py": "import src.services.s\n",
        "src/services/s.py": "from src.views.v import render\n",
    }),
    "javascript": ("JS/TS", {
        "src/views/v.js": "import { s } from '../services/s';\n",
        "src/services/s.js": "import { v } from '../views/v.js';\n",
    }),
    "typescript": ("JS/TS", {
        "tsconfig.json": "{}\n",
        "src/views/v.ts": "import { s } from '../services/s.js';\n",
        "src/services/s.ts": "import { v } from '../views/v';\n",
    }),
    "go": ("Go", {
        "go.mod": "module example.com/m\n",
        "src/views/v.go": "package views\n\nimport \"example.com/m/src/services\"\n",
        "src/services/s.go": "package services\n\nimport \"example.com/m/src/views\"\n",
    }),
    "java": ("Java", {
        "pom.xml": "<project/>\n",
        "src/views/UserView.java": ("package com.acme.views;\n\nimport com.acme.services.UserService;\n\n"
                                    "public class UserView {\n    UserService service;\n}\n"),
        "src/services/UserService.java": ("package com.acme.services;\n\nimport com.acme.views.UserView;\n\n"
                                          "public class UserService {\n    UserView view;\n}\n"),
    }),
    "kotlin": ("Kotlin", {
        "build.gradle.kts": "plugins {\n    kotlin(\"jvm\")\n}\n",
        "src/views/UserView.kt": ("package com.acme.views\n\nimport com.acme.services.loadUser\n\n"
                                  "class UserView {\n    fun show() = loadUser()\n}\n"),
        "src/services/UserService.kt": ("package com.acme.services\n\nimport com.acme.views.UserView\n\n"
                                        "fun loadUser(): UserView? = null\n"),
    }),
    "rust": ("Rust", {
        "Cargo.toml": "[package]\nname = \"app\"\nversion = \"0.1.0\"\nedition = \"2021\"\n",
        "src/lib.rs": "mod views;\nmod services;\n",
        "src/views/mod.rs": "use crate::services::S;\n\npub struct V {\n    pub service: Option<S>,\n}\n",
        "src/services/mod.rs": "use crate::views::V;\n\npub struct S {\n    pub view: Option<V>,\n}\n",
    }),
    "php": ("PHP", {
        "composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}}\n',
        "src/views/UserView.php": ("<?php\nnamespace App\\views;\n\nuse App\\services\\UserService;\n\n"
                                   "class UserView\n{\n    public ?UserService $service = null;\n}\n"),
        "src/services/UserService.php": ("<?php\nnamespace App\\services;\n\nuse App\\views\\UserView;\n\n"
                                         "class UserService\n{\n    public ?UserView $view = null;\n}\n"),
    }),
    "csharp": ("C#", {
        "App.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\">\n</Project>\n",
        "src/views/UserView.cs": ("using App.Services;\n\nnamespace App.Views;\n\n"
                                  "public class UserView\n{\n    public UserService? Service { get; set; }\n}\n"),
        "src/services/UserService.cs": ("using App.Views;\n\nnamespace App.Services;\n\n"
                                        "public class UserService\n{\n    public UserView? View { get; set; }\n}\n"),
    }),
    "swift": ("Swift", {
        "Package.swift": ('// swift-tools-version:5.9\nimport PackageDescription\n\nlet package = Package(\n'
                          '    name: "App",\n    targets: [\n'
                          '        .target(name: "Views", dependencies: ["Services"], path: "src/views"),\n'
                          '        .target(name: "Services", dependencies: ["Views"], path: "src/services"),\n'
                          '    ]\n)\n'),
        "src/views/UserView.swift": ("import Services\n\npublic final class UserView {\n"
                                     "    public var service: UserService?\n}\n"),
        "src/services/UserService.swift": ("import Views\n\npublic final class UserService {\n"
                                           "    public var view: UserView?\n}\n"),
    }),
    "cpp": ("C++", {
        "CMakeLists.txt": "project(app CXX)\n",
        "src/views/user_view.h": '#pragma once\n#include "services/user_service.h"\n\nclass UserView {};\n',
        "src/services/user_service.h": '#pragma once\n#include "views/user_view.h"\n\nclass UserService {};\n',
    }),
    "r": ("R", {
        "renv.lock": "{}\n",
        "src/views/user_view.R": 'source("../services/user_service.R")\nshow_user <- function() 1\n',
        "src/services/user_service.R": 'source("../views/user_view.R")\nload_user <- function() 1\n',
    }),
}
# Project marker files of the fixtures, and the Rust crate root that only declares the modules: not part of a cycle
MARKER_FILES = {"tsconfig.json", "go.mod", "pom.xml", "build.gradle.kts", "Cargo.toml", "composer.json", "App.csproj",
                "Package.swift", "CMakeLists.txt", "renv.lock"}
OUTSIDE_THE_CYCLE = MARKER_FILES | {"src/lib.rs"}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.mark.parametrize("language", sorted(CYCLE_PROJECTS))
def test_file_and_layer_cycles_detected(language, tmp_path):
    _, files = CYCLE_PROJECTS[language]
    report = Headrace(str(_write(tmp_path, files)), language=language).get_dependency_report()
    sources = sorted(path for path in files if path not in OUTSIDE_THE_CYCLE)
    assert report["file_cycles"] == [sources]
    assert report["layer_cycles"] == [["services", "views"]]


def _feature_row(name):
    m = re.search(r"^## Features\n(.*?)(?=^## )", README, re.S | re.M)
    assert m, "GUIDE has no \"Features\" section"
    rows = [[c.strip() for c in line.strip().strip("|").split("|")]
            for line in m.group(1).splitlines() if line.startswith("|")]
    header = rows[0]
    row = next((r for r in rows[2:] if r[0] == name), None)
    assert row, f"the feature table has no \"{name}\" row"
    return dict(zip(header, row))


def test_cycle_row_lists_verified_languages():
    cell = _feature_row("Circular dependencies")["Applies to"]
    assert not cell.lower().startswith("see"), f"the \"Applies to\" column should name the languages: {cell}"
    assert set(cell.split(", ")) == {name for name, _ in CYCLE_PROJECTS.values()}
