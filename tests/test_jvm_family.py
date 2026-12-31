"""Java and Kotlin form one language family, jvm, as JavaScript and TypeScript form js.

In a Java or Kotlin project both .java and .kt files are scanned and checked, each parsed and labelled by its own
extension; Kotlin scripts (.kts, build scripts such as build.gradle.kts) are not scanned or checked. One shared
languages.language_family() names the family of a language: js for JavaScript and TypeScript, jvm for Java and
Kotlin, and every other language is its own family.
"""
from pathlib import Path

import pytest

from headrace import Headrace, languages
from headrace.checkers.base import is_code_file, language_for_path
from headrace.core import CoreChecker
from headrace.languages import EXTENSION_MAP, JVM_LANGUAGES, JVM_SUFFIXES, language_family, scan_extensions
from headrace.scanner import ProjectScanner, functions_by_family, scan_warnings


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ---------- language_family ----------

@pytest.mark.parametrize("language, family", [
    ("javascript", "js"), ("typescript", "js"), ("java", "jvm"), ("kotlin", "jvm"), ("python", "python"),
    ("go", "go"), ("rust", "rust"), ("csharp", "csharp"), (None, None),
])
def test_language_family(language, family):
    assert language_family(language) == family


def test_jvm_languages_and_suffixes():
    assert JVM_LANGUAGES == ("java", "kotlin")
    assert JVM_SUFFIXES == (".java", ".kt")
    assert EXTENSION_MAP["java"] == EXTENSION_MAP["kotlin"] == {".java", ".kt"}


def test_kotlin_scripts_are_not_source_files():
    assert not any(".kts" in suffixes for suffixes in EXTENSION_MAP.values())
    assert ".kts" not in scan_extensions("kotlin") and ".kts" not in scan_extensions("java")


@pytest.mark.parametrize("project", ["java", "kotlin"])
def test_scan_extensions_of_a_jvm_project(project):
    assert {".java", ".kt"} <= scan_extensions(project)


def test_the_four_family_helpers_are_gone():
    """One shared language_family replaces scanner._family, duplication._family, core._length_family and the
    same_family test of core._checkers_for"""
    from headrace import core, scanner
    from headrace.checkers import duplication
    assert not hasattr(scanner, "_family") and not hasattr(duplication, "_family")
    assert not hasattr(core, "_length_family")
    assert "same_family" not in Path(core.__file__).read_text(encoding="utf-8")
    assert languages.language_family is language_family


# ---------- labels per extension ----------

@pytest.mark.parametrize("project", ["java", "kotlin"])
@pytest.mark.parametrize("path, label", [("src/main/java/a/A.java", "java"), ("src/main/kotlin/a/B.kt", "kotlin"),
                                         ("lib/Lib.JAVA", "java"), ("build.gradle.kts", None),
                                         ("settings.gradle.kts", None), ("scripts/x.kts", None),
                                         ("tools/gen.py", "python"), ("web/app.ts", "typescript")])
def test_language_for_path_labels_each_jvm_file_by_its_extension(project, path, label):
    assert language_for_path(path, project) == label
    assert is_code_file(path, project) is (label is not None)


@pytest.mark.parametrize("project", ["python", "javascript", "typescript", "go", "rust"])
@pytest.mark.parametrize("path", ["A.java", "B.kt"])
def test_jvm_files_are_not_code_files_of_other_projects(project, path):
    assert language_for_path(path, project) is None
    assert not is_code_file(path, project)


# ---------- the scan ----------

MIXED = {
    "build.gradle.kts": 'plugins { kotlin("jvm") }\n',
    "settings.gradle.kts": 'rootProject.name = "demo"\n',
    "src/main/java/com/acme/Legacy.java": "package com.acme;\n\npublic class Legacy {\n    void run() {}\n}\n",
    "src/main/kotlin/com/acme/App.kt": "package com.acme\n\nclass App {\n    fun start() {}\n}\n",
    "tools/gen.py": "def generate():\n    return 1\n",
}


@pytest.mark.parametrize("project", ["java", "kotlin"])
def test_a_jvm_project_scans_both_extensions_and_no_scripts(tmp_path, project):
    root = _write(tmp_path, MIXED)
    guard = Headrace(str(root), language=project)
    project_map = guard.scan_project()
    entries = {entry["path"]: entry for entry in project_map["files"]}
    assert sorted(entries) == ["src/main/java/com/acme/Legacy.java", "src/main/kotlin/com/acme/App.kt", "tools/gen.py"]
    assert entries["src/main/java/com/acme/Legacy.java"]["language"] == "java"
    assert entries["src/main/kotlin/com/acme/App.kt"]["language"] == "kotlin"
    # each file is parsed by its own extension
    assert entries["src/main/java/com/acme/Legacy.java"]["classes"] == ["Legacy"]
    assert entries["src/main/java/com/acme/Legacy.java"]["functions"] == ["run"]
    assert entries["src/main/kotlin/com/acme/App.kt"]["classes"] == ["App"]
    assert entries["src/main/kotlin/com/acme/App.kt"]["functions"] == ["start"]
    assert project_map["languages"] == {"java": 1, "kotlin": 1, "python": 1}
    assert {".java", ".kt"} <= set(guard.get_supported_extensions())
    assert ".kts" not in guard.get_supported_extensions()


def test_a_kotlin_project_with_only_java_files_has_no_scan_warning():
    project_map = {"languages": {"java": 3}}
    assert scan_warnings(project_map, "kotlin") == []
    assert scan_warnings({"languages": {"kotlin": 1}}, "java") == []
    assert scan_warnings({"languages": {"python": 1}}, "java") == [
        "no java source files found under the project; the scan covered 1 python file"]


def test_functions_are_grouped_by_the_jvm_family():
    project_map = {"files": [
        {"path": "a/A.java", "language": "java", "functions": ["run"], "function_lines": {}},
        {"path": "b/B.kt", "language": "kotlin", "functions": ["run", "stop"], "function_lines": {}},
        {"path": "c/c.py", "language": "python", "functions": ["run"], "function_lines": {}},
    ]}
    groups = functions_by_family(project_map)
    assert sorted(groups) == ["jvm", "python"]
    assert groups["jvm"] == {"run": {"file": "a/A.java", "lines": 0}, "stop": {"file": "b/B.kt", "lines": 0}}


@pytest.mark.parametrize("project, other", [("kotlin", "java"), ("java", "kotlin"), ("javascript", "typescript")])
def test_the_other_language_of_the_family_keeps_the_configured_naming(tmp_path, project, other):
    config = {"naming": {"functions": "snake_case", "ignore": ["legacy_*"]}}
    core = CoreChecker(tmp_path, project, config, gitignore=None)
    naming = core._checkers_for(other)[0]
    assert naming.config["functions"] == "snake_case" and naming.ignore == ["legacy_*"]


@pytest.mark.parametrize("project, other", [("kotlin", "python"), ("python", "kotlin"), ("go", "java")])
def test_a_language_of_another_family_keeps_only_naming_ignore(tmp_path, project, other):
    config = {"naming": {"functions": "kebab-case", "ignore": ["legacy_*"]}}
    naming = CoreChecker(tmp_path, project, config, gitignore=None)._checkers_for(other)[0]
    assert naming.config.get("functions") != "kebab-case" and naming.ignore == ["legacy_*"]


def test_scanner_parses_each_jvm_file_by_its_extension(tmp_path):
    scanner = ProjectScanner(tmp_path, "java", gitignore=None)
    assert scanner.file_language("A.kt") == "kotlin" and scanner.file_language("A.java") == "java"


# ---------- safe_write ----------

def _enforcement(root: Path, marker: str, allow=None):
    import json
    from headrace.enforcement import EnforcementLayer
    _write(root, {marker: ""})
    if allow is not None:
        _write(root, {".headrace/enforcement.json": json.dumps({"safe_write": {"allow_extensions": allow}})})
    return EnforcementLayer(str(root))


@pytest.mark.parametrize("script", ["build.gradle.kts", "settings.gradle.kts", "gradle/plugins.kts"])
def test_safe_write_refuses_kotlin_scripts(tmp_path, script):
    """Gradle runs .kts scripts: they are not code files, so safe_write writes them only when a person lists .kts
    under safe_write.allow_extensions"""
    enforcement = _enforcement(tmp_path, "settings.gradle.kts")
    result = enforcement.safe_write(script, 'rootProject.name = "x"\n')
    assert result["action"] == "rejected" and "is not a code file" in result["error"], result
    assert enforcement.guard.check_new_code(script, "x\n").skipped_checks == [
        "all checks (Headrace has no checks for .kts files)"]


def test_safe_write_writes_kotlin_scripts_once_allowed(tmp_path):
    enforcement = _enforcement(tmp_path, "settings.gradle.kts", allow=[".kts"])
    result = enforcement.safe_write("build.gradle.kts", 'plugins { kotlin("jvm") }\n')
    assert result["action"] == "written", result
    assert (tmp_path / "build.gradle.kts").read_text(encoding="utf-8") == 'plugins { kotlin("jvm") }\n'


@pytest.mark.parametrize("marker, rel, code", [
    ("build.gradle.kts", "src/main/java/a/Legacy.java", "package a;\n\npublic class Legacy {\n}\n"),
    ("pom.xml", "src/main/kotlin/a/App.kt", "package a\n\nclass App\n"),
], ids=["java-in-kotlin-project", "kotlin-in-java-project"])
def test_safe_write_writes_the_other_language_of_the_family(tmp_path, marker, rel, code):
    enforcement = _enforcement(tmp_path, marker)
    result = enforcement.safe_write(rel, code)
    assert result["action"] == "written", result
    assert (tmp_path / rel).read_text(encoding="utf-8") == code
