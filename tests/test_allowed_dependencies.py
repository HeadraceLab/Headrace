"""allowed_dependencies in a layer entry (the designer's answer 39 of 2026-11-27; design-rules-forms section 1, the
lead's rulings D1 to D3): an import of one file of a layer on one forbidden layer gives no layer finding when the
layer's entry allows it with a reason; every other import, the forbidden packages and the layer edge stay as they
are. This file holds the check and check_dependency (tests 1, 2, 7 and 8 of the design); the loader, rules check,
the schema and the outputs without the key are in tests/test_config_layers.py and tests/test_config_lint_layers.py."""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.tools import get_all_tools
from headrace.utils import to_dict

REASON = "the monthly report reads the table directly until the query service exists"


def _rules(allowance: str, forbidden: str = "[repositories]", extra: str = "") -> str:
    return ("layers:\n  - name: views\n    pattern: 'views/**'\n"
            f"    forbidden_dependencies: {forbidden}\n{extra}{allowance}"
            "  - name: services\n    pattern: 'services/**'\n"
            "  - name: repositories\n    pattern: 'repositories/**'\n")


def _allowance(source: str, to: str = "repositories", reason: str = REASON) -> str:
    return (f"    allowed_dependencies:\n      - from: {source}\n        to: {to}\n"
            f"        reason: {reason}\n")


def _guard(root: Path, files: dict) -> Headrace:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Headrace(str(root))


def _dependency(guard: Headrace, rel: str):
    return [v.message for v in guard.check_file(rel).violations if v.type == "dependency"]


PYTHON = {
    "pyproject.toml": "[project]\nname = 'layered'\n",
    "repositories/__init__.py": "", "repositories/table.py": "def rows():\n    return []\n",
    "services/__init__.py": "", "services/query.py": "def ask():\n    return 1\n",
    "views/__init__.py": "",
    "views/report.py": "from repositories.table import rows\n\n\ndef show():\n    return rows()\n",
    "views/other.py": "from repositories.table import rows\n\n\ndef show():\n    return rows()\n",
}
JS = {
    "package.json": '{"name": "layered"}\n',
    "repositories/table.js": "export function rows() { return []; }\n",
    "services/query.js": "export function ask() { return 1; }\n",
    "views/report.js": "import { rows } from '../repositories/table.js';\nexport const show = () => rows();\n",
    "views/other.js": "import { rows } from '../repositories/table.js';\nexport const show = () => rows();\n",
}
GO = {
    "go.mod": "module example.com/m\n\ngo 1.22\n",
    "repositories/table.go": "package repositories\n\nvar Rows = 1\n",
    "services/query.go": "package services\n\nvar Ask = 1\n",
    "views/report.go": ("package views\n\nimport \"example.com/m/repositories\"\n\n"
                        "var Report = repositories.Rows\n"),
    "views/other.go": "package views\n\nimport \"example.com/m/repositories\"\n\nvar Other = repositories.Rows\n",
}
R = {
    "DESCRIPTION": "Package: app\n", "NAMESPACE": "export(rows)\n",
    "repositories/table.R": "rows <- function() 1\n",
    "services/query.R": "ask <- function() 1\n",
    "views/report.R": 'source("../repositories/table.R")\nreport <- function() rows()\n',
    "views/other.R": 'source("../repositories/table.R")\nother <- function() rows()\n',
}


@pytest.mark.parametrize("files, suffix", [(PYTHON, "py"), (JS, "js"), (GO, "go"), (R, "R")],
                         ids=["python", "js", "go", "r"])
def test_1_the_allowed_file_has_no_finding_another_file_of_the_layer_has(files, suffix, tmp_path):
    """Mutant: the allowance not looked up (both files reported), or looked up by layer only (neither reported)"""
    rules = _rules(_allowance(f"views/report.{suffix}"))
    guard = _guard(tmp_path, {**files, ".headrace/rules.yaml": rules})
    assert _dependency(guard, f"views/report.{suffix}") == []
    other = _dependency(guard, f"views/other.{suffix}")
    assert len(other) == 1 and "'views' layer on the 'repositories' layer is forbidden" in other[0]


def test_1_without_the_allowance_both_files_are_reported(tmp_path):
    guard = _guard(tmp_path, {**PYTHON, ".headrace/rules.yaml": _rules("")})
    assert len(_dependency(guard, "views/report.py")) == 1 and len(_dependency(guard, "views/other.py")) == 1


def test_1_the_allowed_file_s_result_says_nothing_of_the_allowance(tmp_path):
    """D2: the result is that of a file whose import no rule forbids: no note, no finding"""
    allowed = _guard(tmp_path / "a", {**PYTHON, ".headrace/rules.yaml": _rules(_allowance("views/report.py"))})
    free = _guard(tmp_path / "b", {**PYTHON, ".headrace/rules.yaml": _rules("", forbidden="[]")})
    first, second = (to_dict(guard.check_file("views/report.py")) for guard in (allowed, free))
    first.pop("timestamp"), second.pop("timestamp")
    assert first == second
    assert "allowed" not in str(first)


def test_1_a_path_written_with_a_leading_dot_slash_names_the_same_file(tmp_path):
    guard = _guard(tmp_path, {**PYTHON, ".headrace/rules.yaml": _rules(_allowance("./views/report.py"))})
    assert _dependency(guard, "views/report.py") == []


def test_2_an_allowance_on_one_layer_does_not_allow_another_forbidden_layer_nor_a_package(tmp_path):
    """Mutant: an allowance clears the file's whole forbidden list, or its forbidden packages"""
    files = dict(PYTHON)
    files["views/report.py"] = ("import requests\nfrom repositories.table import rows\nfrom services.query import ask"
                                "\n\n\ndef show():\n    return rows(), ask(), requests\n")
    extra = "    forbidden_packages: [requests]\n"
    guard = _guard(tmp_path, {**files, ".headrace/rules.yaml": _rules(_allowance("views/report.py"),
                                                                     forbidden="[repositories, services]",
                                                                     extra=extra)})
    found = _dependency(guard, "views/report.py")
    assert len(found) == 2
    assert any("on the 'services' layer is forbidden" in message for message in found)
    assert any("requests" in message for message in found)
    assert not any("'repositories' layer" in message for message in found)


def _ask(guard: Headrace, source: str, target: str) -> dict:
    tool = next(t for t in get_all_tools() if t.get_name() == "check_dependency")
    return tool.execute_tool(guard, {"source": source, "target": target})


def test_7_check_dependency_answers_allowed_with_the_reason_and_as_today_for_another_file(tmp_path):
    """Mutant: check_dependency judged without the allowance (is_forbidden true for the allowed file)"""
    guard = _guard(tmp_path, {**PYTHON, ".headrace/rules.yaml": _rules(_allowance("views/report.py"))})
    allowed = _ask(guard, "views/report.py", "repositories/table.py")
    assert allowed["is_forbidden"] is False
    assert allowed["recommendation"] == (
        "allowed_dependencies allow this dependency the layer rules forbid: layer 'views': views/report.py may depend "
        f"on the 'repositories' layer: {REASON}")
    other = _ask(guard, "views/other.py", "repositories/table.py")
    assert other["is_forbidden"] is True
    assert other["recommendation"] == "the layer rules forbid this dependency; decouple through an interface"
    by_module = _ask(guard, "views/report.py", "repositories.table")
    assert by_module["is_forbidden"] is False and REASON in by_module["recommendation"]


def test_7_check_dependency_of_an_r_reference_takes_the_allowance(tmp_path):
    guard = _guard(tmp_path, {**R, ".headrace/rules.yaml": _rules(_allowance("views/report.R"))})
    allowed = _ask(guard, "views/report.R", "repositories/table.R")
    assert allowed["is_forbidden"] is False and REASON in allowed["recommendation"]
    assert _ask(guard, "views/other.R", "repositories/table.R")["is_forbidden"] is True


def test_8_the_layer_edge_and_a_layer_cycle_through_an_allowed_import_stay(tmp_path):
    """The allowance takes away the finding and nothing else: the edge views -> repositories is in the layer graph,
    and a cycle through it is found, as without the allowance. Mutant: layer_edges leaving out allowed imports"""
    files = dict(PYTHON)
    files["repositories/table.py"] = "from views.other import show\n\n\ndef rows():\n    return show\n"
    files["views/other.py"] = "def show():\n    return 1\n"  # views -> repositories through report.py only
    without = _guard(tmp_path / "a", {**files, ".headrace/rules.yaml": _rules("")})
    allowed = _guard(tmp_path / "b", {**files, ".headrace/rules.yaml": _rules(_allowance("views/report.py"))})
    for guard in (without, allowed):
        assert ("views", "repositories") in guard.dep_checker.layer_edges(guard.project_map)
    assert (sorted(allowed.dep_checker.layer_edges(allowed.project_map))
            == sorted(without.dep_checker.layer_edges(without.project_map)))
    assert allowed.dep_checker.detect_cycles(allowed.project_map) == without.dep_checker.detect_cycles(
        without.project_map) != []


# ---------- test 1 for each family: the allowance is fetched at one site per family ----------

def _family_rules(views: str, repositories: str, source: str) -> str:
    return (f"layers:\n  - name: views\n    pattern: '{views}'\n    forbidden_dependencies: [repositories]\n"
            f"{_allowance(source)}  - name: repositories\n    pattern: '{repositories}'\n")


SWIFT_MANIFEST = ('// swift-tools-version:5.9\nimport PackageDescription\n\nlet package = Package(\n    name: "app",\n'
                  '    targets: [\n        .target(name: "Views", dependencies: ["Repositories"]),\n'
                  '        .target(name: "Repositories"),\n    ]\n)\n')
FAMILIES = {
    "java": ({"pom.xml": "<project><artifactId>app</artifactId></project>\n",
              "repositories/Table.java": "package app.repositories;\n\npublic class Table {}\n",
              "views/Report.java": "package app.views;\n\nimport app.repositories.Table;\n\npublic class Report { Table t; }\n",
              "views/Other.java": "package app.views;\n\nimport app.repositories.Table;\n\npublic class Other { Table t; }\n"},
             "views/**", "repositories/**", "views/Report.java", "views/Other.java"),
    "rust": ({"Cargo.toml": '[package]\nname = "app"\nversion = "0.1.0"\n',
              "src/lib.rs": "pub mod views;\npub mod repositories;\n",
              "src/repositories/mod.rs": "pub struct Table;\n",
              "src/views/mod.rs": "pub mod report;\npub mod other;\n",
              "src/views/report.rs": "use crate::repositories::Table;\n\npub fn report(_t: Table) {}\n",
              "src/views/other.rs": "use crate::repositories::Table;\n\npub fn other(_t: Table) {}\n"},
             "src/views/**", "src/repositories/**", "src/views/report.rs", "src/views/other.rs"),
    "php": ({"composer.json": '{"name": "acme/app", "autoload": {"psr-4": {"App\\\\": "src/"}}}\n',
             "src/repositories/Table.php": "<?php\nnamespace App\\repositories;\n\nclass Table {}\n",
             "src/views/Report.php": "<?php\nnamespace App\\views;\n\nuse App\\repositories\\Table;\n",
             "src/views/Other.php": "<?php\nnamespace App\\views;\n\nuse App\\repositories\\Table;\n"},
            "src/views/**", "src/repositories/**", "src/views/Report.php", "src/views/Other.php"),
    "csharp": ({"src/App.csproj": '<Project Sdk="Microsoft.NET.Sdk"></Project>\n',
                "src/Repositories/Table.cs": "namespace App.Repositories;\n\npublic class Table {}\n",
                "src/Views/Report.cs": ("using App.Repositories;\n\nnamespace App.Views;\n\npublic class Report\n{\n"
                                        "    Table table;\n}\n"),
                "src/Views/Other.cs": ("using App.Repositories;\n\nnamespace App.Views;\n\npublic class Other\n{\n"
                                       "    Table table;\n}\n")},
               "src/Views/**", "src/Repositories/**", "src/Views/Report.cs", "src/Views/Other.cs"),
    "swift": ({"Package.swift": SWIFT_MANIFEST,
               "Sources/Repositories/Table.swift": "public struct Table {}\n",
               "Sources/Views/Report.swift": "import Repositories\n\npublic struct Report {\n    let table: Table\n}\n",
               "Sources/Views/Other.swift": "import Repositories\n\npublic struct Other {\n    let table: Table\n}\n"},
              "Sources/Views/**", "Sources/Repositories/**", "Sources/Views/Report.swift", "Sources/Views/Other.swift"),
    "cpp": ({"CMakeLists.txt": "cmake_minimum_required(VERSION 3.16)\nproject(app CXX)\n",
             "include/repositories/table.h": "#pragma once\nint table();\n",
             "src/views/report.cpp": '#include "repositories/table.h"\n\nint report() { return table(); }\n',
             "src/views/other.cpp": '#include "repositories/table.h"\n\nint other() { return table(); }\n'},
            "src/views/**", "include/repositories/**", "src/views/report.cpp", "src/views/other.cpp"),
}


@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_1_each_family_takes_the_allowance_and_judges_the_neighbour_as_today(family, tmp_path):
    """The other six families beside Python, JS/TS, Go and R. Mutant: the family's site fetching the forbidden
    layers without the file (the neighbour and the allowed file both reported)"""
    files, views, repositories, allowed, neighbour = FAMILIES[family]
    guard = _guard(tmp_path, {**files, ".headrace/rules.yaml": _family_rules(views, repositories, allowed)})
    assert _dependency(guard, allowed) == []
    found = _dependency(guard, neighbour)
    assert len(found) == 1 and "'views' layer on the 'repositories' layer is forbidden" in found[0]
