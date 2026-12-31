"""Small projects of every language family for the tests of the dependency_cycle finding (a cycle between files that
a write newly closes): the build files of each family, and the text of a file named alpha, beta, gamma or delta that
depends on the files of the names it is given, as that family's code does (an import, a use, an include, a source()
call, or a reference to a type of the same module)."""
from pathlib import Path
from typing import Dict, Iterable, Tuple

NAMES = ("alpha", "beta", "gamma", "delta")
# family -> (the language given to Headrace, the build files)
BASES: Dict[str, Tuple[str, Dict[str, str]]] = {
    "python": ("python", {"app/__init__.py": ""}),
    "js": ("javascript", {"package.json": '{"name": "demo"}\n'}),
    "go": ("go", {"go.mod": "module example.com/m\n\ngo 1.21\n"}),
    "jvm": ("java", {"settings.gradle": "rootProject.name = 'demo'\n"}),
    "rust": ("rust", {"Cargo.toml": '[package]\nname = "demo"\nversion = "0.1.0"\n',
                      "src/lib.rs": "".join(f"pub mod {name};\n" for name in NAMES)}),
    "php": ("php", {"composer.json": '{"name": "acme/app", "autoload": {"psr-4": {"App\\\\": "src/"}}}\n'}),
    "csharp": ("csharp", {"src/App/App.csproj": '<Project Sdk="Microsoft.NET.Sdk"></Project>\n'}),
    "swift": ("swift", {"Package.swift": ('// swift-tools-version:5.5\nimport PackageDescription\n\nlet package = '
                                          'Package(name: "Demo", targets: [.target(name: "App")])\n')}),
    "cpp": ("cpp", {"CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\nproject(demo)\n"}),
    "r": ("r", {"run.R": "main <- function() {\n  1\n}\n"}),
}
FAMILIES = tuple(BASES)


def _title(name: str) -> str:
    return name[0].upper() + name[1:]


_PATHS = {
    "python": "app/{name}.py", "js": "src/{name}.js", "go": "{name}/{name}.go",
    "jvm": "src/main/java/com/acme/{name}/{Name}.java", "rust": "src/{name}.rs", "php": "src/{Name}.php",
    "csharp": "src/App/{Name}.cs", "swift": "Sources/App/{Name}.swift", "cpp": "src/{name}.hpp",
    "r": "analysis/{name}.R",
}


def path(family: str, name: str) -> str:
    """The project-relative path of the file of name in a project of family"""
    return _PATHS[family].format(name=name, Name=_title(name))


def source(family: str, name: str, deps: Iterable[str] = (), extra: str = "", prefix: str = "") -> str:
    """The text of the file of name that depends on the files of deps (extra: lines added at its end; prefix: the
    directory of the project inside a larger one, which an R source() path names)"""
    deps, title = list(deps), _title(name)
    if family == "python":
        text = "".join(f"from . import {dep}\n" for dep in deps) + f"\n\nVALUE_{name.upper()} = {len(deps)}\n"
    elif family == "js":
        text = "".join(f"import {{ {dep} }} from './{dep}.js';\n" for dep in deps) + f"export const {name} = 1;\n"
    elif family == "go":
        block = "import (\n" + "".join(f'\t"example.com/m/{dep}"\n' for dep in deps) + ")\n\n" if deps else ""
        text = f"package {name}\n\n{block}var Value = 1\n"
    elif family == "jvm":
        text = (f"package com.acme.{name};\n\n" + "".join(f"import com.acme.{dep}.{_title(dep)};\n" for dep in deps)
                + f"\npublic class {title} {{}}\n")
    elif family == "rust":
        text = "".join(f"use crate::{dep}::{_title(dep)};\n" for dep in deps) + f"\npub struct {title};\n"
    elif family == "php":
        text = ("<?php\nnamespace App;\n\n" + "".join(f"use App\\{_title(dep)};\n" for dep in deps)
                + f"\nclass {title} {{}}\n")
    elif family == "csharp":
        fields = " ".join(f"{_title(dep)}Type f{i};" for i, dep in enumerate(deps))
        text = ("".join(f"using App.{_title(dep)};\n" for dep in deps)
                + f"\nnamespace App.{title};\n\npublic class {title}Type {{ {fields} }}\n")
    elif family == "swift":
        fields = "".join(f"    var f{i}: {_title(dep)}Type?\n" for i, dep in enumerate(deps))
        text = f"struct {title}Type {{\n{fields}}}\n"
    elif family == "cpp":
        text = "#pragma once\n" + "".join(f'#include "{dep}.hpp"\n' for dep in deps) + f"\nstruct {title} {{}};\n"
    else:
        text = "".join(f'source("{prefix}analysis/{dep}.R")\n' for dep in deps) + f"{name}_value <- function() {{\n  1\n}}\n"
    return text + extra


def write(root: Path, files: Dict[str, str]) -> Path:
    for rel, text in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return root


def project(root: Path, family: str, graph: Dict[str, Iterable[str]], rules: str = "") -> Path:
    """A project of family under root whose files (by name) depend on the files graph gives them; rules: the text of
    .headrace/rules.yaml beside the language key (the language is always written)"""
    language, base = BASES[family]
    files = dict(base)
    files[".headrace/rules.yaml"] = f"language: {language}\n{rules}"
    files.update({path(family, name): source(family, name, deps) for name, deps in graph.items()})
    return write(root, files)


def probe(family: str, prefix: str) -> Tuple[Dict[str, str], str, str]:
    """A probe of the dependency_cycle finding inside a larger project: (the files written under prefix: the build
    files and beta, which depends on alpha, not yet written; the path of alpha; the text of alpha, which depends on
    beta, so that writing it closes a cycle)"""
    files = {prefix + rel: text for rel, text in BASES[family][1].items()}
    files[prefix + path(family, "beta")] = source(family, "beta", ["alpha"], prefix=prefix)
    return files, prefix + path(family, "alpha"), source(family, "alpha", ["beta"], prefix=prefix)
