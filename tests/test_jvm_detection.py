"""Java and Kotlin project detection, and the build output the scan leaves out.

After the Python, JavaScript/TypeScript and Go markers (and Rust's, whose place is unchanged): kotlin when the
project root holds build.gradle.kts or settings.gradle.kts, or a src/main/kotlin directory exists; otherwise java
when the root holds pom.xml, build.gradle or settings.gradle. The Gradle refinement stays: a project whose Kotlin
marker comes with Java application sources only (a Kotlin DSL build of a Java project) is java, with Gradle build
logic, resources and build output left out of the count (see utils._java_sources_only).

The scan skips a build directory next to a build.gradle or build.gradle.kts, and a target directory next to a
pom.xml, at any depth (as it skips vendor next to go.mod); such a directory with its own build file is a subproject
and is scanned.
"""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.source_walk import should_skip_dir, walk_source_files
from headrace.utils import detect_language

JAVA = "package a;\n\npublic class A {}\n"
KT = "package a\n\nclass A\n"


def _write(root: Path, files) -> Path:
    for item in files:
        rel, text = item if isinstance(item, tuple) else (item, "")
        path = root / rel
        if rel.endswith("/"):
            path.mkdir(parents=True, exist_ok=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ---------- detection ----------

DETECTION = {
    "kotlin-dsl-build": (["build.gradle.kts"], "kotlin"),
    "kotlin-dsl-settings-only": (["settings.gradle.kts"], "kotlin"),
    "src-main-kotlin-directory": (["src/main/kotlin/"], "kotlin"),
    "src-main-kotlin-sources": ([("src/main/kotlin/a/A.kt", KT)], "kotlin"),
    "maven": (["pom.xml"], "java"),
    "groovy-build": (["build.gradle"], "java"),
    "groovy-settings-only": (["settings.gradle"], "java"),
    "maven-kotlin": (["pom.xml", ("src/main/kotlin/a/A.kt", KT)], "kotlin"),
    "groovy-build-kotlin": (["build.gradle", ("src/main/kotlin/a/A.kt", KT)], "kotlin"),
    "kotlin-dsl-before-maven": (["build.gradle.kts", "pom.xml"], "kotlin"),
    "kotlin-dsl-before-groovy": (["build.gradle.kts", "build.gradle"], "kotlin"),
    "kotlin-settings-before-groovy-build": (["settings.gradle.kts", "build.gradle"], "kotlin"),
    # The Gradle refinement: a Kotlin marker with Java application sources only is java
    "kotlin-dsl-java-sources": (["build.gradle.kts", ("src/main/java/a/A.java", JAVA)], "java"),
    "kotlin-settings-java-subproject": (["settings.gradle.kts", ("app/src/main/java/a/A.java", JAVA)], "java"),
    "empty-src-main-kotlin-java-sources": (["pom.xml", "src/main/kotlin/", ("src/main/java/a/A.java", JAVA)],
                                            "java"),
    # A file named src/main/kotlin is not the directory
    "src-main-kotlin-file": (["pom.xml", "src/main/kotlin"], "java"),
}


@pytest.mark.parametrize("case", sorted(DETECTION))
def test_jvm_detection(tmp_path, case):
    files, expected = DETECTION[case]
    assert detect_language(_write(tmp_path, files), gitignore=None) == expected


@pytest.mark.parametrize("earlier, language", [("pyproject.toml", "python"), ("requirements.txt", "python"),
                                               ("package.json", "javascript"), ("go.mod", "go"),
                                               ("go.work", "go")])
@pytest.mark.parametrize("marker", ["build.gradle.kts", "settings.gradle.kts", "src/main/kotlin/", "pom.xml",
                                    "build.gradle", "settings.gradle"])
def test_earlier_markers_still_come_first(tmp_path, earlier, language, marker):
    assert detect_language(_write(tmp_path, [earlier, marker]), gitignore=None) == language


@pytest.mark.parametrize("marker, language", [("build.gradle.kts", "kotlin"), ("settings.gradle.kts", "kotlin"),
                                              ("src/main/kotlin/", "kotlin"), ("pom.xml", "java"),
                                              ("build.gradle", "java"), ("settings.gradle", "java")])
def test_the_jvm_markers_win_over_the_markers_of_languages_not_described(tmp_path, marker, language):
    """The documented order is Python, PHP with a Composer autoload table, JavaScript/TypeScript, Go, Kotlin, Java;
    the other markers come after (an empty composer.json has no autoload table, see tests/test_php_detection.py),
    except Package.swift, which comes directly after C# (see tests/test_swift_detection.py)"""
    for other in ("Cargo.toml", "composer.json"):
        assert detect_language(_write(tmp_path / other, [other, marker]), gitignore=None) == language


def test_typescript_still_comes_first(tmp_path):
    assert detect_language(_write(tmp_path, ["package.json", "tsconfig.json", "pom.xml"]), gitignore=None) == "typescript"


@pytest.mark.parametrize("marker, expected", [("settings.gradle", "java"), ("settings.gradle.kts", "kotlin"),
                                              ("src/main/kotlin/", "kotlin")])
def test_a_project_with_only_the_new_markers_is_scanned_as_jvm(tmp_path, marker, expected):
    root = _write(tmp_path, [marker, ("app/src/main/kotlin/a/B.kt", KT), ("app/src/main/java/a/A.java", JAVA)])
    guard = Headrace(str(root))
    assert guard.language == expected
    paths = [entry["path"] for entry in guard.scan_project()["files"]]
    assert paths == ["app/src/main/java/a/A.java", "app/src/main/kotlin/a/B.kt"]


# ---------- build output skipped at any depth ----------

WALK_CASES = {
    "gradle-build-next-to-kotlin-dsl": (
        ["app/build.gradle.kts", ("app/src/main/java/a/A.java", JAVA), ("app/build/generated/a/Gen.java", JAVA)],
        ["app/src/main/java/a/A.java"]),
    "gradle-build-next-to-groovy-build": (
        ["lib/build.gradle", ("lib/src/main/kotlin/a/A.kt", KT), ("lib/build/tmp/a/Gen.kt", KT)],
        ["lib/src/main/kotlin/a/A.kt"]),
    "maven-target-next-to-pom": (
        ["svc/pom.xml", ("svc/src/main/java/a/A.java", JAVA), ("svc/target/generated-sources/a/G.java", JAVA)],
        ["svc/src/main/java/a/A.java"]),
    "deeper-gradle-build": (
        ["a/b/c/build.gradle.kts", ("a/b/c/build/x/G.kt", KT), ("a/b/c/src/K.kt", KT)],
        ["a/b/c/src/K.kt"]),
    # A build or target directory without the build file next to it is source
    "build-package-without-build-script": (
        [("lib/build/Builder.java", JAVA), ("lib/src/A.java", JAVA)],
        ["lib/build/Builder.java", "lib/src/A.java"]),
    "target-package-without-pom": (
        [("lib/target/Target.java", JAVA)], ["lib/target/Target.java"]),
    "target-next-to-gradle-build": (
        ["app/build.gradle.kts", ("app/target/T.java", JAVA)], ["app/target/T.java"]),
    "build-next-to-pom": (
        ["svc/pom.xml", ("svc/build/B.java", JAVA)], ["svc/build/B.java"]),
    # A directory with its own build file is a subproject, not output
    "subproject-named-build": (
        ["tools/build.gradle.kts", "tools/build/build.gradle.kts", ("tools/build/src/K.kt", KT)],
        ["tools/build/src/K.kt"]),
    "subproject-named-build-groovy": (
        ["tools/build.gradle", "tools/build/build.gradle", ("tools/build/src/K.java", JAVA)],
        ["tools/build/src/K.java"]),
    "module-named-target": (
        ["svc/pom.xml", "svc/target/pom.xml", ("svc/target/src/T.java", JAVA)],
        ["svc/target/src/T.java"]),
}


@pytest.mark.parametrize("case", sorted(WALK_CASES))
def test_build_output_is_skipped_at_any_depth(tmp_path, case):
    files, expected = WALK_CASES[case]
    root = _write(tmp_path, files)
    assert walk_source_files(root, (".java", ".kt"), gitignore=None) == expected
    assert [entry["path"] for entry in Headrace(str(root), language="java").scan_project()["files"]] == expected


@pytest.mark.parametrize("marker, language", [("pyproject.toml", "python"), ("package.json", "javascript"),
                                              ("go.mod", "go")])
def test_projects_of_every_language_skip_the_build_output_of_nested_modules(tmp_path, marker, language):
    """The rule does not depend on the project language: a Python, JS/TS or Go project with a nested Gradle or
    Maven module (a React Native android/app, a Java subproject) leaves that module's build output out of the scan,
    unless the directory holds a build file of its own"""
    root = _write(tmp_path, [(marker, "module example.com/x\n" if marker == "go.mod" else ""),
                             ("src/app.py", "def run():\n    return 1\n"),
                             "android/app/build.gradle", ("android/app/build/generated/gen.py", "X = 1\n"),
                             "svc/pom.xml", ("svc/target/classes/gen.js", "export const x = 1;\n"),
                             "tools/build.gradle.kts", "tools/build/build.gradle.kts",
                             ("tools/build/helper.py", "Y = 2\n")])
    guard = Headrace(str(root))
    assert guard.language == language
    paths = [entry["path"] for entry in guard.scan_project()["files"]]
    assert paths == ["src/app.py", "tools/build/helper.py"]


def test_should_skip_dir_agrees(tmp_path):
    root = _write(tmp_path, ["app/build.gradle.kts", "app/build/", "svc/pom.xml", "svc/target/", "lib/build/",
                             "tools/build.gradle", "tools/build/build.gradle"])
    assert should_skip_dir(str(root / "app"), "build", root=str(root), gitignore=None)
    assert should_skip_dir(str(root / "svc"), "target", root=str(root), gitignore=None)
    assert not should_skip_dir(str(root / "lib"), "build", root=str(root), gitignore=None)
    assert not should_skip_dir(str(root / "tools"), "build", root=str(root), gitignore=None)
    assert not should_skip_dir(str(root / "app"), "target", root=str(root), gitignore=None)


def test_check_of_a_directory_skips_build_output(tmp_path, monkeypatch, capsys):
    """Directory mode walks with the same rule"""
    import sys
    from headrace import cli
    root = _write(tmp_path, [".git/", "pom.xml", "svc/pom.xml", ("svc/src/main/java/a/A.java", JAVA),
                             ("svc/target/generated-sources/a/G.java", JAVA)])
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "svc", "--format", "json"])
    cli.main()
    out = capsys.readouterr().out
    assert "svc/src/main/java/a/A.java" in out and "G.java" not in out
