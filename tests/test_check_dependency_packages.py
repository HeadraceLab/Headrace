"""The MCP tool check_dependency honours forbidden_packages: a target that is an external package named by the
top-level forbidden_packages or by those of the source's layer is forbidden, for every language, with the message the
layer check gives for such an import (with no line). The project's own imports and paths of project files stay with the
layer rules."""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.tools import get_all_tools


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _ask(guard: Headrace, source: str, target: str) -> dict:
    tool = next(t for t in get_all_tools() if t.get_name() == "check_dependency")
    return tool.execute_tool(guard, {"source": source, "target": target})


def _rules(layer_packages: str, top_packages: str) -> str:
    return ('layers:\n  - name: domain\n    pattern: "domain/**"\n    forbidden_dependencies: [web]\n'
            f"    forbidden_packages: [{layer_packages}]\n"
            '  - name: web\n    pattern: "web/**"\n'
            f"forbidden_packages: [{top_packages}]\n")


def _layer(entry: str, shown: str) -> str:
    return f"layer 'domain' must not import the package '{entry}' (imported as '{shown}')"


def _anywhere(entry: str, shown: str) -> str:
    return f"no file may import the package '{entry}' (imported as '{shown}')"


PROJECTS = {
    "python": ("domain/model.py", {
        "pyproject.toml": "[project]\nname = 'x'\n",
        ".headrace/rules.yaml": _rules("sqlalchemy", "requests"),
        "domain/__init__.py": "", "domain/model.py": "x = 1\n",
        "web/__init__.py": "", "web/views.py": "y = 2\n",
    }, [
        ("sqlalchemy.orm", _layer("sqlalchemy", "sqlalchemy.orm")),
        ("requests", _anywhere("requests", "requests")),
    ], ["sqlalchemyx", "os.path", "web.views"]),
    "typescript": ("domain/model.ts", {
        "package.json": "{}\n", "tsconfig.json": "{}\n",
        ".headrace/rules.yaml": _rules("express", "lodash"),
        "domain/model.ts": "export const x = 1;\n", "web/views.ts": "export const y = 2;\n",
    }, [
        ("express", _layer("express", "express")),
        ("lodash/fp", _anywhere("lodash", "lodash/fp")),
    ], ["expressive", "../web/views", "web/views.ts"]),
    "go": ("domain/model.go", {
        "go.mod": "module example.com/m\n\ngo 1.22\n",
        ".headrace/rules.yaml": _rules("database/sql", "os/exec"),
        "domain/model.go": "package domain\n", "web/views.go": "package web\n",
    }, [
        ("database/sql", _layer("database/sql", "database/sql")),
        ("os/exec", _anywhere("os/exec", "os/exec")),
    ], ["database/sqlx", "example.com/m/web", "web/views.go"]),
    "java": ("domain/Model.java", {
        "pom.xml": "<project/>\n",
        ".headrace/rules.yaml": _rules("org.springframework", "org.hibernate"),
        "domain/Model.java": "package com.x.domain;\n\npublic class Model {}\n",
        "web/Views.java": "package com.x.web;\n\npublic class Views {}\n",
    }, [
        ("org.springframework.stereotype.Service", _layer("org.springframework",
                                                          "org.springframework.stereotype.Service")),
        ("org.hibernate.*", _anywhere("org.hibernate", "org.hibernate.*")),
    ], ["org.springframeworkx.A", "com.x.web.Views", "java.util.List"]),
    "kotlin": ("domain/Model.kt", {
        "settings.gradle.kts": "",
        ".headrace/rules.yaml": _rules("io.ktor", "kotlinx.coroutines"),
        "domain/Model.kt": "package com.x.domain\n\nclass Model\n",
        "web/Views.kt": "package com.x.web\n\nclass Views\n",
    }, [
        ("io.ktor.server.Application", _layer("io.ktor", "io.ktor.server.Application")),
        ("kotlinx.coroutines.flow.Flow", _anywhere("kotlinx.coroutines", "kotlinx.coroutines.flow.Flow")),
    ], ["io.ktorx.A", "com.x.web.Views"]),
}


@pytest.mark.parametrize("language", sorted(PROJECTS))
def test_a_forbidden_package_is_a_forbidden_dependency(tmp_path, language):
    source, files, forbidden, _ = PROJECTS[language]
    guard = Headrace(str(_write(tmp_path, files)), language=language)
    for target, message in forbidden:
        result = _ask(guard, source, target)
        assert result["is_forbidden"] is True, (target, result)
        assert result["recommendation"] == message
        assert result["source_layer"] == "domain"


@pytest.mark.parametrize("language", sorted(PROJECTS))
def test_other_targets_keep_the_layer_answer(tmp_path, language):
    source, files, _, allowed = PROJECTS[language]
    guard = Headrace(str(_write(tmp_path, files)), language=language)
    for target in allowed:
        result = _ask(guard, source, target)
        web = result["target_layer"] == "web"
        assert result["is_forbidden"] is web, (target, result)
        # A target in no layer: no layer dependency rule applies (claim op-35 of 2026-11-20)
        allowed = ("no layer dependency rule applies: the target is in no layer"
                   if result["target_layer"] == "unknown" else "the dependency follows the layer rules")
        assert result["recommendation"] == ("the layer rules forbid this dependency; decouple through an interface"
                                            if web else allowed)


def test_a_source_in_no_layer_answers_for_the_top_level_entries_only(tmp_path):
    source, files, _, _ = PROJECTS["java"]
    files = {**files, "tools/Gen.java": "package com.x.tools;\n\npublic class Gen {}\n"}
    guard = Headrace(str(_write(tmp_path, files)), language="java")
    assert _ask(guard, "tools/Gen.java", "org.hibernate.Session")["recommendation"] == _anywhere(
        "org.hibernate", "org.hibernate.Session")
    assert _ask(guard, "tools/Gen.java", "org.springframework.stereotype.Service")["is_forbidden"] is False


def test_a_path_of_a_project_file_is_no_package(tmp_path):
    """A Go path under no module path is external as an import path, but as a path of a project file it is a file"""
    files = {"go.mod": "module example.com/m\n\ngo 1.22\n", ".headrace/rules.yaml": _rules("web", "web"),
             "domain/model.go": "package domain\n", "web/views.go": "package web\n", "tools/gen.go": "package tools\n"}
    guard = Headrace(str(_write(tmp_path, files)), language="go")
    result = _ask(guard, "tools/gen.go", "web/views.go")
    assert (result["target_layer"], result["is_forbidden"]) == ("web", False)
    assert _ask(guard, "tools/gen.go", "web/handlers")["recommendation"] == _anywhere("web", "web/handlers")
