"""Round 9, third follow-up fix (9d) r9/util: fixture copies in build output take no part in language detection;
neither do the root project's own resources.

Every Gradle build copies src/<source set>/resources/ verbatim to <project>/build/resources/<source set>/, and
TestKit often writes test projects under <plugin project>/build/; the scanner skips build/ only at the repository
root and walks subprojects' build/ as usual. So after 9c ignored resources, on a developer machine that had run a
build the fixture copies still brought their own build scripts and counted as separate projects, and a Kotlin plugin
product was again classified as Java.
Fix: .java and .kt under a directory named build whose parent is a Gradle project directory (with
build.gradle(.kts)) are treated like those in resources: excluded from detection, and build scripts there are not
read. This applies only to language detection; the scanner's walk is unchanged.
Counterexamples: the root's own build/ is skipped by the scanner anyway; a directory that happens to be named build
but whose parent has no build script counts as usual.

Also closes a test gap found by the 9c verifiers: the root project's (empty owning project) own
src/<source set>/resources/ is excluded from detection too.
"""
from pathlib import Path

import pytest

from headrace import utils
from headrace import jvm_detection
from headrace.utils import detect_language

JAVA = "package a;\npublic class A {}\n"
KT = "package a\nclass A\n"
JGP_KT_PRODUCT = 'plugins {\n    `java-gradle-plugin`\n    kotlin("jvm") version "1.9.0"\n}\n'
JGP_KT_PRODUCT_GROOVY = "plugins {\n    id 'java-gradle-plugin'\n    id 'org.jetbrains.kotlin.jvm' version '1.9.0'\n}\n"
JGP_JAVA_PRODUCT = "plugins {\n    `java-gradle-plugin`\n}\n"
KDSL = "plugins { `kotlin-dsl` }\n"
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


# ---------- Build output: source files under <Gradle project>/build/ take no part in detection ----------

BUILD_CASES = {
    # C1 after one build: processFunctionalTestResources copied the fixture to build/resources/functionalTest/
    "C1-after-gradle-build": ("kotlin", {
        "settings.gradle.kts": 'include("plugin")\n', "plugin/build.gradle.kts": JGP_KT_PRODUCT,
        "plugin/src/main/kotlin/G.kt": KT,
        "plugin/src/functionalTest/resources/simple/build.gradle.kts": FIXTURE_KTS,
        "plugin/src/functionalTest/resources/simple/src/main/java/App.java": JAVA,
        "plugin/build/resources/functionalTest/simple/build.gradle.kts": FIXTURE_KTS,
        "plugin/build/resources/functionalTest/simple/src/main/java/App.java": JAVA,
        "plugin/build/classes/kotlin/main/a/A.class": ""}),
    # C5 after one build: the fixture uses a Groovy script and has no settings
    "C5-after-gradle-build": ("kotlin", {
        "settings.gradle.kts": 'include("plugin")\n', "plugin/build.gradle.kts": JGP_KT_PRODUCT,
        "plugin/src/main/kotlin/G.kt": KT,
        "plugin/src/test/resources/fixture/build.gradle": FIXTURE_GROOVY,
        "plugin/src/test/resources/fixture/src/main/java/App.java": JAVA,
        "plugin/build/resources/test/fixture/build.gradle": FIXTURE_GROOVY,
        "plugin/build/resources/test/fixture/src/main/java/App.java": JAVA}),
    # C6 after one build: kotlin-dsl precompiled script plugin
    "C6-after-gradle-build": ("kotlin", {
        "settings.gradle.kts": 'include("plugin")\n', "plugin/build.gradle.kts": KDSL,
        "plugin/src/main/kotlin/my-conventions.gradle.kts": "plugins { java }\n", "plugin/src/main/kotlin/U.kt": KT,
        "plugin/src/test/resources/proj/build.gradle.kts": FIXTURE_KTS,
        "plugin/src/test/resources/proj/src/main/java/App.java": JAVA,
        "plugin/build/resources/test/proj/build.gradle.kts": FIXTURE_KTS,
        "plugin/build/resources/test/proj/src/main/java/App.java": JAVA}),
    # The plugin project's build script is Groovy; build/ does not count either
    "groovy-script-plugin-after-build": ("kotlin", {
        "settings.gradle.kts": 'include("plugin")\n', "plugin/build.gradle": JGP_KT_PRODUCT_GROOVY,
        "plugin/src/main/kotlin/G.kt": KT,
        "plugin/build/resources/test/fixture/build.gradle": FIXTURE_GROOVY,
        "plugin/build/resources/test/fixture/src/main/java/App.java": JAVA}),
    # TestKit writes a test project (with its own settings) under the plugin project's build/
    "testkit-project-written-under-build": ("kotlin", {
        "settings.gradle.kts": 'include("plugin")\n', "plugin/build.gradle.kts": JGP_KT_PRODUCT,
        "plugin/src/main/kotlin/G.kt": KT, "plugin/src/functionalTest/kotlin/GTest.kt": KT,
        "plugin/build/functionalTest/javaProject/build.gradle.kts": FIXTURE_KTS,
        "plugin/build/functionalTest/javaProject/settings.gradle.kts": "",
        "plugin/build/functionalTest/javaProject/src/main/java/App.java": JAVA}),
    # The other way round: a Java plugin product with a Kotlin fixture; the built copies do not count either
    "java-plugin-kotlin-fixture-after-build": ("java", {
        "settings.gradle.kts": 'include("plugin")\n', "plugin/build.gradle.kts": JGP_JAVA_PRODUCT,
        "plugin/src/main/java/G.java": JAVA,
        "plugin/src/functionalTest/resources/kt/build.gradle.kts": FIXTURE_KT,
        "plugin/src/functionalTest/resources/kt/src/main/kotlin/App.kt": KT,
        "plugin/build/resources/functionalTest/kt/build.gradle.kts": FIXTURE_KT,
        "plugin/build/resources/functionalTest/kt/src/main/kotlin/App.kt": KT}),
    # An ordinary Java application: .kt templates in resources are copied to build/resources/main/; still Java
    "java-app-kt-template-after-build": ("java", {
        "settings.gradle.kts": 'include("app")\n', "app/build.gradle.kts": "plugins { java }\n",
        "app/src/main/java/App.java": JAVA, "app/src/main/resources/t/T.kt": KT,
        "app/build/resources/main/t/T.kt": KT}),
    # Counterexample 1: the root's own build/ is skipped by the scanner anyway
    "root-build-dir-skipped-by-scanner": ("kotlin", {
        "settings.gradle.kts": "", "build.gradle.kts": JGP_KT_PRODUCT,
        "src/main/kotlin/G.kt": KT,
        "src/functionalTest/resources/simple/build.gradle.kts": FIXTURE_KTS,
        "src/functionalTest/resources/simple/src/main/java/App.java": JAVA,
        "build/resources/functionalTest/simple/build.gradle.kts": FIXTURE_KTS,
        "build/resources/functionalTest/simple/src/main/java/App.java": JAVA}),
    # Counterexample 2: a source directory that happens to be named build, whose parent has no build script, counts as usual (its .kt makes the project Kotlin)
    "build-dir-under-non-gradle-dir-counts": ("kotlin", {
        "build.gradle.kts": "plugins { java }\n", "src/main/java/App.java": JAVA,
        "tools/build/Gen.kt": KT}),
    "build-dir-under-non-gradle-dir-counts-java": ("java", {
        "build.gradle.kts": 'plugins { kotlin("jvm") }\n',
        "tools/build/Gen.java": JAVA}),
}


@pytest.mark.parametrize("case", sorted(BUILD_CASES))
def test_sources_under_gradle_build_dir_do_not_decide_language(tmp_path, case):
    expected, files = BUILD_CASES[case]
    _layout(tmp_path, files)
    assert detect_language(tmp_path, gitignore=None) == expected


def test_build_scripts_under_gradle_build_dir_are_not_read(tmp_path, monkeypatch):
    """Source files under build/ do not count, so build scripts there (fixture copies, TestKit projects) need not be read"""
    _layout(tmp_path, BUILD_CASES["testkit-project-written-under-build"][1])
    reads = []
    real = utils._read_script_head
    monkeypatch.setattr(jvm_detection, "_read_script_head", lambda root, rel: reads.append(Path(root, rel)) or real(root, rel))
    assert detect_language(tmp_path, gitignore=None) == "kotlin"
    shown = sorted(Path(p).relative_to(tmp_path).as_posix() for p in reads)
    assert shown == ["plugin/build.gradle.kts"], shown


# ---------- Test gap: the root project's own resources ----------

ROOT_RESOURCES_CASES = {
    # Single-project repository: root build.gradle.kts, a Java application, and .kt templates (Maven-archetype style) under the root src/main/resources/
    "single-project-java-app-kt-template-in-root-resources": ("java", {
        "build.gradle.kts": "plugins { java }\n", "src/main/java/A.java": JAVA,
        "src/main/resources/archetype-resources/src/main/kotlin/App.kt": KT}),
    "single-project-kotlin-codegen-java-templates-in-root-resources": ("kotlin", {
        "build.gradle.kts": 'plugins { kotlin("jvm") }\n', "src/main/kotlin/Gen.kt": KT,
        "src/main/resources/templates/Entity.java": JAVA, "src/main/resources/templates/Dao.java": JAVA}),
}


@pytest.mark.parametrize("case", sorted(ROOT_RESOURCES_CASES))
def test_root_project_resources_do_not_decide_language(tmp_path, case):
    expected, files = ROOT_RESOURCES_CASES[case]
    _layout(tmp_path, files)
    assert detect_language(tmp_path, gitignore=None) == expected
