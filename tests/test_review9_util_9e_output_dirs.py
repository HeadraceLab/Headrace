"""Round 9, fourth follow-up fix (9e) r9/util: fixture copies in IDE output directories (out/, bin/) also take no part
in language detection; a directory named build/out/bin that has its own build script is a Gradle subproject, not output.

When IntelliJ does not delegate builds to Gradle it copies resources to <subproject>/out/<source set>/resources/, and
Eclipse Buildship outputs to <subproject>/bin/ by default (TestKit projects may land there too); the copies bring
their own build scripts and count as separate projects, so a Kotlin plugin product was again classified as Java (main
says kotlin).
Fix: the build-output directory names grow from build to build, out and bin (the parent must still have a build
script); a directory with its own build script is not output (a Gradle subproject that happens to be named build,
under a parent that is also a Gradle project, follows main's verdict).
Counterexample: out/ and bin/ whose parent has no build script count as usual.

Also closes a test gap found by both 9d verifiers: directories named build inside a subproject but not directly under
the project directory (a package named build, tools/build) count as usual.
"""
from pathlib import Path

import pytest

from headrace import utils
from headrace import jvm_detection
from headrace.utils import detect_language

JAVA = "package a;\npublic class A {}\n"
KT = "package a\nclass A\n"
JGP_KT_PRODUCT = 'plugins {\n    `java-gradle-plugin`\n    kotlin("jvm") version "1.9.0"\n}\n'
JGP_JAVA_PRODUCT = "plugins {\n    `java-gradle-plugin`\n}\n"
FIXTURE_KTS = "plugins { java }\n"
FIXTURE_GROOVY = "plugins { id 'java' }\n"
FIXTURE_KT = 'plugins { kotlin("jvm") }\n'


def _layout(root: Path, files: dict):
    """files is {relative path: content}; adds an empty build.gradle.kts when no root build script is given"""
    files = dict(files)
    files.setdefault("build.gradle.kts", "")
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


# ---------- IDE output directories out/ and bin/ ----------

OUTPUT_DIR_CASES = {
    # IntelliJ without Gradle delegation: resources copied to <subproject>/out/<source set>/resources/
    "intellij-out-fixture-copy": ("kotlin", {
        "settings.gradle.kts": 'include("plugin")\n', "plugin/build.gradle.kts": JGP_KT_PRODUCT,
        "plugin/src/main/kotlin/G.kt": KT,
        "plugin/src/test/resources/simple/build.gradle.kts": FIXTURE_KTS,
        "plugin/src/test/resources/simple/src/main/java/App.java": JAVA,
        "plugin/out/test/resources/simple/build.gradle.kts": FIXTURE_KTS,
        "plugin/out/test/resources/simple/src/main/java/App.java": JAVA}),
    "intellij-out-groovy-fixture-copy": ("kotlin", {
        "settings.gradle.kts": 'include("plugin")\n', "plugin/build.gradle.kts": JGP_KT_PRODUCT,
        "plugin/src/main/kotlin/G.kt": KT,
        "plugin/src/test/resources/fixture/build.gradle": FIXTURE_GROOVY,
        "plugin/src/test/resources/fixture/src/main/java/App.java": JAVA,
        "plugin/out/test/resources/fixture/build.gradle": FIXTURE_GROOVY,
        "plugin/out/test/resources/fixture/src/main/java/App.java": JAVA}),
    # Eclipse Buildship: output to <subproject>/bin/<source set>/
    "eclipse-bin-fixture-copy": ("kotlin", {
        "settings.gradle.kts": 'include("plugin")\n', "plugin/build.gradle.kts": JGP_KT_PRODUCT,
        "plugin/src/main/kotlin/G.kt": KT,
        "plugin/src/functionalTest/resources/simple/build.gradle.kts": FIXTURE_KTS,
        "plugin/src/functionalTest/resources/simple/src/main/java/App.java": JAVA,
        "plugin/bin/functionalTest/simple/build.gradle.kts": FIXTURE_KTS,
        "plugin/bin/functionalTest/simple/src/main/java/App.java": JAVA}),
    "eclipse-bin-testkit-project": ("kotlin", {
        "settings.gradle.kts": 'include("plugin")\n', "plugin/build.gradle.kts": JGP_KT_PRODUCT,
        "plugin/src/main/kotlin/G.kt": KT,
        "plugin/bin/functionalTest/javaProject/settings.gradle.kts": "",
        "plugin/bin/functionalTest/javaProject/build.gradle.kts": FIXTURE_KTS,
        "plugin/bin/functionalTest/javaProject/src/main/java/App.java": JAVA}),
    # The other way round: a Java plugin / Java application with Kotlin fixtures or templates, copied into out/ and bin/
    "java-plugin-kotlin-fixture-copy-in-out": ("java", {
        "settings.gradle.kts": 'include("plugin")\n', "plugin/build.gradle.kts": JGP_JAVA_PRODUCT,
        "plugin/src/main/java/G.java": JAVA,
        "plugin/src/test/resources/kt/build.gradle.kts": FIXTURE_KT,
        "plugin/src/test/resources/kt/src/main/kotlin/App.kt": KT,
        "plugin/out/test/resources/kt/build.gradle.kts": FIXTURE_KT,
        "plugin/out/test/resources/kt/src/main/kotlin/App.kt": KT}),
    "java-plugin-kotlin-fixture-copy-in-eclipse-bin": ("java", {
        "settings.gradle.kts": 'include("plugin")\n', "plugin/build.gradle.kts": JGP_JAVA_PRODUCT,
        "plugin/src/main/java/G.java": JAVA,
        "plugin/src/test/resources/kt/build.gradle.kts": FIXTURE_KT,
        "plugin/src/test/resources/kt/src/main/kotlin/App.kt": KT,
        "plugin/bin/test/kt/build.gradle.kts": FIXTURE_KT,
        "plugin/bin/test/kt/src/main/kotlin/App.kt": KT}),
    "java-app-kt-template-copy-in-eclipse-bin": ("java", {
        "settings.gradle.kts": 'include("app")\n', "app/build.gradle.kts": "plugins { java }\n",
        "app/src/main/java/App.java": JAVA, "app/src/main/resources/t/T.kt": KT,
        "app/bin/main/t/T.kt": KT}),
    # A directory with its own build script is a Gradle subproject, not output: a subproject happens to be named build under a parent that is also a Gradle project (same verdict as main)
    "subproject-named-build-under-gradle-project": ("kotlin", {
        "settings.gradle.kts": 'include("tools", "tools:build")\n', "src/main/java/App.java": JAVA,
        "tools/build.gradle.kts": "plugins { java }\n",
        "tools/build/build.gradle.kts": 'plugins { kotlin("jvm") }\n',
        "tools/build/src/main/kotlin/K.kt": KT}),
    "subproject-named-build-nested-only-java": ("java", {
        "settings.gradle.kts": 'include("libs:build")\n', "libs/build.gradle.kts": "",
        "libs/build/build.gradle.kts": "plugins { java }\n",
        "libs/build/src/main/java/A.java": JAVA}),
    # Counterexample: out/ and bin/ whose parent has no build script count as usual
    "out-dir-under-non-gradle-dir-counts": ("kotlin", {
        "build.gradle.kts": "plugins { java }\n", "src/main/java/App.java": JAVA,
        "tools/out/Gen.kt": KT}),
    "bin-dir-under-non-gradle-dir-counts": ("kotlin", {
        "build.gradle.kts": "plugins { java }\n", "src/main/java/App.java": JAVA,
        "tools/bin/Gen.kt": KT}),
    "bin-dir-under-non-gradle-dir-counts-java": ("java", {
        "build.gradle.kts": 'plugins { kotlin("jvm") }\n',
        "tools/bin/Gen.java": JAVA}),
}


@pytest.mark.parametrize("case", sorted(OUTPUT_DIR_CASES))
def test_sources_under_ide_output_dirs_do_not_decide_language(tmp_path, case):
    expected, files = OUTPUT_DIR_CASES[case]
    _layout(tmp_path, files)
    assert detect_language(tmp_path, gitignore=None) == expected


def test_build_scripts_under_ide_output_dirs_are_not_read(tmp_path, monkeypatch):
    """TestKit projects under bin/ do not count, so their build scripts need not be read: only the plugin project's build script is read"""
    _layout(tmp_path, OUTPUT_DIR_CASES["eclipse-bin-testkit-project"][1])
    reads = []
    real = utils._read_script_head
    monkeypatch.setattr(jvm_detection, "_read_script_head", lambda root, rel: reads.append(Path(root, rel)) or real(root, rel))
    assert detect_language(tmp_path, gitignore=None) == "kotlin"
    shown = sorted(Path(p).relative_to(tmp_path).as_posix() for p in reads)
    assert shown == ["plugin/build.gradle.kts"], shown


# ---------- Test gap: directories named build inside a subproject but not directly under the project directory count as usual ----------

NESTED_BUILD_CASES = {
    "package-named-build-under-subproject": ("java", {
        "settings.gradle.kts": 'include("app")\n', "app/build.gradle.kts": "plugins { java }\n",
        "app/src/main/java/com/x/build/Builder.java": JAVA}),
    "non-gradle-dir-named-build-under-subproject": ("kotlin", {
        "settings.gradle.kts": 'include("app")\n', "app/build.gradle.kts": "plugins { java }\n",
        "app/src/main/java/App.java": JAVA, "app/tools/build/Gen.kt": KT}),
    "kotlin-subproject-package-named-build": ("kotlin", {
        "settings.gradle.kts": 'include("app")\n', "app/build.gradle.kts": 'plugins { kotlin("jvm") }\n',
        "app/src/main/kotlin/com/acme/build/Main.kt": KT, "app/src/test/java/Helper.java": JAVA}),
}


@pytest.mark.parametrize("case", sorted(NESTED_BUILD_CASES))
def test_nested_build_dirs_inside_subproject_count(tmp_path, case):
    expected, files = NESTED_BUILD_CASES[case]
    _layout(tmp_path, files)
    assert detect_language(tmp_path, gitignore=None) == expected
