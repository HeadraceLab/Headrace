"""Final wording pass: descriptions agree with the code, and "only ..." style limitation wording is gone.

- The example layer dependency messages in CONFIG.md must be identical to the messages a real check produces (an
  earlier example had a mangled word, and the text in the parentheses did not match the code); comparing them
  verbatim also rules out words glued together, so there is no separate check for that;
- limitation wording such as "only checks naming", "only supports GET" or "only checks critical issues" does not appear
  in the source or in the public documents, nor in MCP tool descriptions (parameter descriptions included) or rule
  template descriptions; "not supported" and "unsupported" do not appear in the public documents, tool descriptions or
  template descriptions either; a technical note such as "checks only and does not write files" is not caught;
- the docstring of detect_language speaks of "languages this tool does not recognize" rather than "unsupported
  languages".

The example messages, rule template descriptions and the layer dependency messages asserted below are program output
and are quoted verbatim, as the program prints them.
"""
import json
import re
from pathlib import Path

import pytest

from headrace.language_checks import CLASS_WALK_WORDS  # the seven's words (class-methods-check)
from headrace import Headrace, detection
from headrace.rule_ui import RuleUI
from headrace.tools import get_all_tools
from headrace.utils import detect_language

ROOT = Path(__file__).resolve().parent.parent
CONFIG_MD = ROOT / "CONFIG.md"

# Exact phrases, matched case-insensitively; technical notes such as "checks only and does not write files" do not
# contain them
LIMIT_PHRASES = ("only checks naming", "only checks the naming", "naming checks only", "only does naming checks",
                 "only supports", "supports only", "only checks critical", "only critical issues")
# Also kept out of the public documents and of the descriptions users read (the source may use them in technical
# comments)
DOC_PHRASES = LIMIT_PHRASES + ("not supported", "unsupported")

LAYER_RULES = """layers:
  - name: {src}
    pattern: src/{src}/**
    forbidden_dependencies: [{dst}]
  - name: {dst}
    pattern: src/{dst}/**
    forbidden_dependencies: []
"""
# The module path of the Go example in CONFIG.md
GO_MODULE = "example.com/m"
# A Java import of a project type, as the Java and Kotlin example in CONFIG.md writes it: a dotted package and a type
JVM_IMPORT = re.compile(r"[a-z]\w*(?:\.[a-z]\w*)+\.(?P<type>[A-Z]\w*)")
# A C# namespace of the project, as the C# example in CONFIG.md writes it
CSHARP_NAMESPACE = re.compile(r"[A-Z]\w*(?:\.[A-Z]\w*)+")
# A Swift import of a module, as the message shows it (the module model of feat/swift-B resolves it)
SWIFT_IMPORT = re.compile(r"import (?P<module>[A-Z]\w*)")
EXAMPLE_LINE = re.compile(r"^dependency from the '(?P<src>\w+)' layer on the '(?P<dst>\w+)' layer is forbidden \((?P<quoted>.+)\)$")


def _found(text, phrases):
    lowered = text.lower()
    return [phrase for phrase in phrases if phrase in lowered]


# ---------- W1: the layer dependency messages in CONFIG.md ----------

def _config_example_lines():
    return [line for line in CONFIG_MD.read_text(encoding="utf-8").splitlines() if line.startswith("dependency from the ")]


def _swift_example(quoted, swift, src, dst):
    """A Swift example: a package whose imported module is the target layer's directory"""
    module = swift["module"]
    suffix, language = "swift", "swift"
    code = f"{quoted}\n\nstruct Page {{ let r = Repository() }}\n"
    extra = (("Package.swift", f'import PackageDescription\nlet package = Package(name: "App", targets: ['
                               f'.target(name: "{module}", path: "src/{dst}"), .target(name: "Page", '
                               f'dependencies: ["{module}"], path: "src/{src}")])\n'),
             (f"src/{dst}/Repository.swift", "public struct Repository { public init() {} }\n"))
    return suffix, language, code, extra


def _python_example(quoted):
    """A Python example: the import line itself"""
    suffix, code = "py", quoted + "\n"
    return suffix, None, code, ()


def _go_example(quoted, src):
    """A Go example: a Go module example.com/m in src/"""
    suffix, code, language = "go", f"package {src}\n\nimport \"{quoted}\"\n", "go"
    package_dir = "src/" + quoted[len(GO_MODULE) + 1:]
    extra = (("src/go.mod", f"module {GO_MODULE}\n"), (f"{package_dir}/app.go", "package app\n"))
    return suffix, language, code, extra


def _java_example(quoted, src, dst):
    """A Java example: the imported type in its package"""
    package, type_name = quoted.rsplit(".", 1)
    suffix, language = "java", "java"
    code = f"package com.acme.{src};\n\nimport {quoted};\n\npublic class Page {{}}\n"
    extra = (("pom.xml", "<project/>\n"),
             (f"src/{dst}/{type_name}.java", f"package {package};\n\npublic class {type_name} {{}}\n"))
    return suffix, language, code, extra


def _rust_example(quoted, src, dst):
    """A Rust example: a crate whose module tree holds both layers"""
    suffix, code, language = "rs", f"use {quoted};\n", "rust"
    module, item = quoted.split("::")[2:4]
    extra = (("Cargo.toml", '[package]\nname = "app"\n'), ("src/lib.rs", f"pub mod {src};\npub mod {dst};\n"),
             (f"src/{src}/mod.rs", "pub mod page;\n"), (f"src/{dst}/mod.rs", f"pub mod {module};\n"),
             (f"src/{dst}/{module}.rs", f"pub struct {item};\n"))
    return suffix, language, code, extra


def _csharp_example(quoted, src, dst):
    """A C# example: a project with the namespace in the target layer"""
    suffix, language = "cs", "csharp"
    code = f"using {quoted};\n\nnamespace App.{src.title()};\n\npublic class Page {{ Repository r; }}\n"
    extra = (("App.csproj", '<Project Sdk="Microsoft.NET.Sdk">\n</Project>\n'),
             (f"src/{dst}/Repository.cs", f"namespace {quoted};\n\npublic class Repository {{ }}\n"))
    return suffix, language, code, extra


def _cpp_example(quoted):
    """A C++ example: a CMake project with the header below src/"""
    suffix, language = "cpp", "cpp"
    code = f'#include {quoted}\n\nint page() {{ return 0; }}\n'
    extra = (("CMakeLists.txt", "project(app CXX)\n"),
             (f"src/{quoted.strip(chr(34))}", "#pragma once\nint user_repository();\n"))
    return suffix, language, code, extra


def _php_example(quoted, src, dst):
    """A PHP example: a Composer project with a PSR-4 prefix"""
    namespace, type_name = quoted.rsplit("\\", 1)
    suffix, language = "php", "php"
    code = f"<?php\nnamespace App\\{src};\n\nuse {quoted};\n\nclass Page {{}}\n"
    extra = (("composer.json", json.dumps({"autoload": {"psr-4": {namespace + "\\": f"src/{dst}/"}}})),
             (f"src/{dst}/{type_name}.php", f"<?php\nnamespace {namespace};\n\nclass {type_name} {{}}\n"))
    return suffix, language, code, extra


def _js_example(quoted):
    """A JS example: the import line itself"""
    suffix, code = "js", f"import {{ item }} from '{quoted}';\n"
    return suffix, None, code, ()


def _example_for(quoted, src, dst):
    """The page's suffix, the language to check it as, its code and the further files of the project, by the form of
    the quoted import; the conditions are tried in this order"""
    swift = SWIFT_IMPORT.fullmatch(quoted)
    if swift:
        return _swift_example(quoted, swift, src, dst)
    if quoted.startswith(("from ", "import ")):
        return _python_example(quoted)
    if quoted.startswith(GO_MODULE + "/"):
        return _go_example(quoted, src)
    if JVM_IMPORT.fullmatch(quoted):
        return _java_example(quoted, src, dst)
    if quoted.startswith("crate::"):
        return _rust_example(quoted, src, dst)
    if CSHARP_NAMESPACE.fullmatch(quoted):
        return _csharp_example(quoted, src, dst)
    if quoted.startswith('"') and quoted.endswith(('.h"', '.hpp"')):
        return _cpp_example(quoted)
    if "\\" in quoted:
        return _php_example(quoted, src, dst)
    return _js_example(quoted)


def _real_message(root, src, dst, quoted):
    """Create a real layer violation in a temporary project and return the dependency messages the check produces.
    A Go example (an import path under example.com/m) gets a Go project whose module example.com/m is src/; a Java
    example (a dotted package and a type) gets a Java project whose target layer declares that type in that package;
    a Rust example (a crate:: path) gets a Rust crate whose module tree holds both layers; a PHP example (a name with
    \\) gets a Composer project whose PSR-4 prefix for its namespace is the target layer's directory; a C++ example (a
    quoted header path) gets a CMake project whose header lies below the conventional root src/."""
    suffix, language, code, extra = _example_for(quoted, src, dst)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(LAYER_RULES.format(src=src, dst=dst), encoding="utf-8")
    for rel, text in ((f"src/{dst}/user_repo.py", "def get_user():\n    return 1\n"),
                      (f"src/{dst}/user_repo.js", "export const item = 1;\n"),
                      (f"src/{src}/page.{suffix}", code)) + extra:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    result = Headrace(str(root), language=language).check_file(f"src/{src}/page.{suffix}")
    return [v.message for v in result.violations if v.type == "dependency"]


def test_config_layer_message_examples_match_real_messages(tmp_path):
    lines = _config_example_lines()
    quoted = [EXAMPLE_LINE.fullmatch(line).group("quoted") for line in lines if EXAMPLE_LINE.fullmatch(line)]
    assert len(quoted) == len(lines) >= 2, f"the example messages in CONFIG.md do not match the code: {lines}"
    assert any(q.startswith(("from ", "import ")) for q in quoted), "no Python example"
    assert any(not q.startswith(("from ", "import ")) for q in quoted), "no JS/TS example"
    assert any(q.startswith("crate::") for q in quoted), "no Rust example"
    assert any("\\" in q for q in quoted), "no PHP example"
    assert any(CSHARP_NAMESPACE.fullmatch(q) for q in quoted), "no C# example"
    assert any(SWIFT_IMPORT.fullmatch(q) for q in quoted), "no Swift example"
    assert any(q.endswith(('.h"', '.hpp"')) for q in quoted), "no C++ example"
    for index, line in enumerate(lines):
        match = EXAMPLE_LINE.fullmatch(line)
        if SWIFT_IMPORT.fullmatch(match["quoted"]):
            continue   # test_config_swift_layer_message_example_is_real runs it
        root = tmp_path / f"case{index}"
        root.mkdir()
        assert _real_message(root, match["src"], match["dst"], match["quoted"]) == [line], line


def test_config_swift_layer_message_example_is_real(tmp_path):
    lines = [line for line in _config_example_lines()
             if EXAMPLE_LINE.fullmatch(line) and SWIFT_IMPORT.fullmatch(EXAMPLE_LINE.fullmatch(line)["quoted"])]
    assert lines
    for index, line in enumerate(lines):
        match = EXAMPLE_LINE.fullmatch(line)
        root = tmp_path / f"case{index}"
        root.mkdir()
        assert _real_message(root, match["src"], match["dst"], match["quoted"]) == [line], line


# Source form -> what actually appears in the parentheses of the message: for Python, the text in the parentheses is
# rebuilt from the imported names (aliases, parentheses and other names in the same statement are not kept); it is not
# the original statement
REBUILT_PYTHON_IMPORTS = [
    ("from src.repositories.user_repo import get_user as gu", "from src.repositories.user_repo import get_user"),
    ("from src.repositories.user_repo import get_user, other", "from src.repositories.user_repo import get_user"),
    ("from src.repositories.user_repo import other, get_user", "from src.repositories.user_repo import other"),
    ("from src.repositories.user_repo import (\n    get_user,\n)", "from src.repositories.user_repo import get_user"),
    ("import src.repositories.user_repo as ur", "import src.repositories.user_repo"),
    ("import os, src.repositories.user_repo", "import src.repositories.user_repo"),
]


@pytest.mark.parametrize("source,shown", REBUILT_PYTHON_IMPORTS, ids=range(len(REBUILT_PYTHON_IMPORTS)))
def test_python_layer_message_is_rebuilt_from_import_names(tmp_path, source, shown):
    """Measured: the parentheses of a Python violation message hold `import module` / `from module import name`,
    which differs from the original statement."""
    assert shown != source
    assert _real_message(tmp_path, "views", "repositories", source) == [
        f"dependency from the 'views' layer on the 'repositories' layer is forbidden ({shown})"]


def test_python_star_import_message_keeps_the_star(tmp_path):
    """Measured: a star import is written as `from module import *` in the message."""
    assert _real_message(tmp_path, "views", "repositories", "from src.repositories.user_repo import *") == [
        "dependency from the 'views' layer on the 'repositories' layer is forbidden (from src.repositories.user_repo import *)"]


def test_python_multi_name_statement_is_judged_name_by_name(tmp_path):
    """Measured: the names in one statement are judged one by one; names in two forbidden layers give one message
    each, and for a given layer only the first name that triggers a violation is reported."""
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(
        "layers:\n"
        "  - {name: views, pattern: 'src/views/**', forbidden_dependencies: [repositories, services]}\n"
        "  - {name: repositories, pattern: 'src/repositories/**', forbidden_dependencies: []}\n"
        "  - {name: services, pattern: 'src/services/**', forbidden_dependencies: []}\n", encoding="utf-8")
    for rel, text in (("src/repositories/user_repo.py", "x = 1\n"), ("src/repositories/other.py", "x = 1\n"),
                      ("src/services/svc.py", "x = 1\n"),
                      ("src/views/page.py", "import src.repositories.user_repo, src.repositories.other, src.services.svc\n")):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    result = Headrace(str(tmp_path)).check_file("src/views/page.py")
    assert [v.message for v in result.violations if v.type == "dependency"] == [
        "dependency from the 'views' layer on the 'repositories' layer is forbidden (import src.repositories.user_repo)",
        "dependency from the 'views' layer on the 'services' layer is forbidden (import src.services.svc)"]


@pytest.mark.parametrize("source", [
    "import { item } from '../repositories/user_repo';",
    'import { item } from "../repositories/user_repo.js";',
    "const m = require('../repositories/user_repo');",
])
def test_js_layer_message_keeps_module_path_as_written(tmp_path, source):
    """Measured: the parentheses of a JS/TS violation message hold the module path as written in the source, without
    quotes."""
    written = re.search(r"['\"](\.\./[^'\"]+)['\"]", source).group(1)
    root = tmp_path
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(LAYER_RULES.format(src="views", dst="repositories"), encoding="utf-8")
    for rel, text in (("src/repositories/user_repo.js", "export const item = 1;\n"), ("src/views/page.js", source + "\n")):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    result = Headrace(str(root)).check_file("src/views/page.js")
    assert [v.message for v in result.violations if v.type == "dependency"] == [
        f"dependency from the 'views' layer on the 'repositories' layer is forbidden ({written})"]


def _config_message_sentence():
    """The sentence in CONFIG.md that explains what the parentheses of the message contain (both the Python and the
    JS/TS half)."""
    text = CONFIG_MD.read_text(encoding="utf-8")
    start = text.index("The parentheses in the message contain the import that triggered the violation")
    return text[start:text.index("\n", start)]


def test_config_does_not_claim_python_import_is_verbatim():
    """The Python import in the parentheses is rebuilt from the names; the documents must not call it the original
    statement."""
    sentence = _config_message_sentence()
    python_half = sentence[:sentence.index("for JS/TS files")]
    for stale in ("verbatim", "as written", "original"):
        assert stale not in python_half, stale
    stale_statements = ("the original import statement", "the import statement as written", "the verbatim import")
    config = CONFIG_MD.read_text(encoding="utf-8")
    # The CHANGELOG entry on layer violation messages and the code that builds the message say the same
    changelog = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    for stale in stale_statements:
        assert stale not in config and stale not in changelog, stale
    from headrace.checkers.dependency import DependencyChecker
    doc = DependencyChecker._python_imports.__doc__ or ""
    assert "verbatim" not in doc and "as written" not in doc
    assert "rebuilt" in doc


def test_config_describes_how_python_message_is_rebuilt():
    """The document agrees with the measurements: written as `import module` or `from module import name`, aliases
    and parentheses are not kept, and when one statement has several names, the message shows the first name that
    triggers a violation; JS/TS uses the path as written in the source."""
    sentence = _config_message_sentence()
    for fragment in ("`import module`", "`from module import name`", "`from module import *`", "aliases", "parentheses",
                     "only the first name that triggers a violation",
                     "for JS/TS files, it is the imported module path (as written in the source)"):
        assert fragment in sentence, f"the explanation in CONFIG.md is missing {fragment!r}: {sentence}"


# ---------- W2: no "only ..." style limitation wording ----------

def _source_files():
    return [path for path in (ROOT / "src").rglob("*.py") if "__pycache__" not in path.parts]


def _public_docs():
    return [ROOT / "README.md", CONFIG_MD, *sorted((ROOT / "docs").glob("*.md"))]


def test_limit_phrases_absent_from_source_and_docs():
    found = [(path.relative_to(ROOT).as_posix(), phrase)
             for path in _source_files()
             for phrase in _found(path.read_text(encoding="utf-8"), LIMIT_PHRASES)]
    found += [(path.relative_to(ROOT).as_posix(), phrase)
              for path in _public_docs()
              for phrase in _found(path.read_text(encoding="utf-8"), DOC_PHRASES)]
    assert found == []


def test_limit_phrase_scan_leaves_technical_notes_alone():
    for note in ("Checks content that is about to be written against the enforcement layer rules. "
                 "Checks only and does not write files", "Pre-write check tool (checks only, does not write files)"):
        assert not _found(note, DOC_PHRASES), note


def test_limit_phrase_scan_catches_limitation_wording():
    for text in ("This tool only checks naming.", "Only supports GET requests", "Fortran is not supported",
                 "Unsupported language"):
        assert _found(text, DOC_PHRASES), text


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings(item)


@pytest.mark.parametrize("tool", get_all_tools(), ids=lambda tool: tool.get_tool_name())
def test_mcp_tool_schemas_have_no_limit_phrases(tool):
    schema = tool.get_tool_schema()
    assert schema["description"]
    for text in _strings(schema):
        assert not _found(text, DOC_PHRASES), f"the description of {tool.get_tool_name()} has limitation wording: {text}"


def test_rule_template_descriptions_have_no_limit_phrases(tmp_path):
    templates = RuleUI(str(tmp_path)).get_templates()
    assert {t["name"] for t in templates} >= {"strict", "relaxed"}
    for template in templates:
        assert not _found(template["description"], DOC_PHRASES), template


def test_relaxed_template_description_states_what_it_changes(tmp_path):
    """relaxed differs from strict only in the size limits, and its description says exactly that, and that its limit
    of methods per class switches that check on for the seven languages beyond Python (the designer's reading 3 of
    2026-12-05: "The preset's description says so")."""
    descriptions = {t["name"]: t["description"] for t in RuleUI(str(tmp_path)).get_templates()}
    assert descriptions["relaxed"] == ("relaxed mode - relaxes the size limits for files, functions, and classes"
                                       + f"; its limit of methods per class also switches that check on for {CLASS_WALK_WORDS}")
    configs = {t.name: t.config for t in RuleUI.TEMPLATES}
    assert set(configs["relaxed"]) == set(configs["strict"]) == {"size"}
    for key, strict_value in configs["strict"]["size"].items():
        assert configs["relaxed"]["size"][key] > strict_value, key


def test_changelog_records_relaxed_template_description(tmp_path):
    """The "Team rules and rule templates" subsection of the CHANGELOG (0.1.0) records the change to the relaxed
    template description, and the code's description begins with the quoted text (class-methods-check added a clause
    on methods per class, recorded under [Unreleased])."""
    text = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    start = text.index("#### Team rules and rule templates\n")
    section = text[start:text.index("\n#### ", start + 1)]
    description = {t["name"]: t["description"] for t in RuleUI(str(tmp_path)).get_templates()}["relaxed"]
    recorded = "relaxed mode - relaxes the size limits for files, functions, and classes"
    assert f'"{recorded}"' in section and description.startswith(recorded + "; its limit of methods per class")


# ---------- W3: the docstring of detect_language ----------

def test_detect_language_docstring_wording():
    doc = detect_language.__doc__
    for text in (doc, detection.__doc__):
        assert not _found(text, ("not supported", "unsupported"))
    assert "languages this tool does not recognize" in doc
    assert "Fortran" in doc
