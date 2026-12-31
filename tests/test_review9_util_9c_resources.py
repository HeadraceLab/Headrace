"""Round 9, second follow-up fix (9c) r9/util: ignore .java and .kt under src/<source set>/resources/ when detecting
the language.

Functional tests of Gradle plugin products often keep a complete small project as a fixture under
src/functionalTest/resources/ or src/test/resources/, with its own build scripts and sources. With build logic
decided per project, the plugin subproject itself is excluded, while the fixture's sources belong to the fixture's
own build script and count as application code: a plugin product written in Kotlin with a Java fixture was classified
as Java and not a single .kt was scanned (and vice versa).
Fix: .java and .kt under src/<source set>/resources/ at any depth never take part in language detection; that is
never source to compile. Only this exact three-part form counts: a directory named resources, whose parent is a
source set, whose grandparent is named src; a package named resources (src/main/java/.../resources/) and a
resources/ directory at the root do not count.

Known limitation (not handled in this round): when a sample project is a separate build outside resources (e.g.
samples/java-app with its own settings file, referencing the plugin via includeBuild("../..")), the sample's sources
still count as application code, and a Kotlin plugin product is classified as Java.
"""
from pathlib import Path

import pytest

from headrace import utils
from headrace import jvm_detection
from headrace.utils import detect_language

JAVA = "package a;\npublic class A {}\n"
KT = "package a\nclass A\n"
# Plugin products written in Kotlin, in Java, and as kotlin-dsl precompiled script plugins; the fixture projects' own build scripts
JGP_KT_PRODUCT = ('plugins {\n    `java-gradle-plugin`\n    kotlin("jvm") version "1.9.0"\n}\n'
                  'gradlePlugin { plugins { create("g") { id = "org.example.g"; implementationClass = "org.example.G" } } }\n')
JGP_JAVA_PRODUCT = ('plugins {\n    `java-gradle-plugin`\n}\n'
                    'gradlePlugin { plugins { create("g") { id = "org.example.g"; implementationClass = "org.example.G" } } }\n')
KDSL = "plugins { `kotlin-dsl` }\n"
FIXTURE_BUILD_KTS = 'plugins {\n    java\n    id("org.example.g")\n}\n'
FIXTURE_BUILD_GROOVY = "plugins { id 'java'; id 'org.example.g' }\n"
FIXTURE_BUILD_KT = 'plugins { kotlin("jvm"); id("org.example.g") }\n'


def _layout(root: Path, files: dict):
    """files is {relative path: content}; adds an empty build.gradle.kts when no root build script is given"""
    files = dict(files)
    files.setdefault("build.gradle.kts", "")
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


# ---------- Verifier layouts C1, C3, C5, C6, C7: the expected language is always that of the product code ----------

CASES = {
    # C1: Kotlin plugin product; the functional-test fixture is a Java project with a settings file
    "C1-kotlin-plugin-java-fixture-with-settings": ("kotlin", {
        "settings.gradle.kts": 'include("plugin")\n',
        "plugin/build.gradle.kts": JGP_KT_PRODUCT,
        "plugin/src/main/kotlin/org/example/G.kt": KT, "plugin/src/main/kotlin/org/example/H.kt": KT,
        "plugin/src/test/kotlin/org/example/GTest.kt": KT,
        "plugin/src/functionalTest/resources/simple/settings.gradle.kts": "",
        "plugin/src/functionalTest/resources/simple/build.gradle.kts": FIXTURE_BUILD_KTS,
        "plugin/src/functionalTest/resources/simple/src/main/java/App.java": JAVA}),
    # C3: the other way round, a Java plugin product with a Kotlin fixture
    "C3-java-plugin-kotlin-fixture": ("java", {
        "settings.gradle.kts": 'include("plugin")\n',
        "plugin/build.gradle.kts": JGP_JAVA_PRODUCT,
        "plugin/src/main/java/org/example/G.java": JAVA, "plugin/src/test/java/org/example/GTest.java": JAVA,
        "plugin/src/functionalTest/resources/kt/settings.gradle.kts": "",
        "plugin/src/functionalTest/resources/kt/build.gradle.kts": FIXTURE_BUILD_KT,
        "plugin/src/functionalTest/resources/kt/src/main/kotlin/App.kt": KT}),
    # C5: the fixture has no settings file and a Groovy build script
    "C5-kotlin-plugin-java-fixture-no-settings": ("kotlin", {
        "settings.gradle.kts": 'include("plugin")\n',
        "plugin/build.gradle.kts": JGP_KT_PRODUCT,
        "plugin/src/main/kotlin/org/example/G.kt": KT,
        "plugin/src/test/resources/fixture/build.gradle": FIXTURE_BUILD_GROOVY,
        "plugin/src/test/resources/fixture/src/main/java/App.java": JAVA}),
    # C6: the plugin product is written with kotlin-dsl (precompiled script plugin)
    "C6-kotlin-dsl-precompiled-product-java-fixture": ("kotlin", {
        "settings.gradle.kts": 'include("plugin")\n',
        "plugin/build.gradle.kts": KDSL,
        "plugin/src/main/kotlin/my-conventions.gradle.kts": "plugins { java }\n",
        "plugin/src/main/kotlin/org/example/Util.kt": KT,
        "plugin/src/test/resources/proj/build.gradle.kts": FIXTURE_BUILD_KTS,
        "plugin/src/test/resources/proj/src/main/java/App.java": JAVA}),
    # C7: the root itself is a Kotlin plugin product, with the fixture under the root project's src/functionalTest/resources
    "C7-root-kotlin-plugin-java-fixture": ("kotlin", {
        "settings.gradle.kts": 'rootProject.name = "g"\n',
        "build.gradle.kts": JGP_KT_PRODUCT,
        "src/main/kotlin/org/example/G.kt": KT,
        "src/functionalTest/resources/simple/settings.gradle.kts": "",
        "src/functionalTest/resources/simple/build.gradle.kts": FIXTURE_BUILD_KTS,
        "src/functionalTest/resources/simple/src/main/java/App.java": JAVA}),
    # Fixtures nested deeper, or source files placed directly in the resources directory, do not count either
    "deeper-fixture": ("kotlin", {
        "settings.gradle.kts": 'include("plugin")\n',
        "plugin/build.gradle.kts": JGP_KT_PRODUCT,
        "plugin/src/main/kotlin/org/example/G.kt": KT,
        "plugin/src/functionalTest/resources/cases/multi/app/build.gradle.kts": FIXTURE_BUILD_KTS,
        "plugin/src/functionalTest/resources/cases/multi/app/src/main/java/App.java": JAVA}),
    "java-template-directly-in-resources": ("kotlin", {
        "settings.gradle.kts": 'include("plugin")\n',
        "plugin/build.gradle.kts": JGP_KT_PRODUCT,
        "plugin/src/main/kotlin/org/example/G.kt": KT,
        "plugin/src/main/resources/Template.java": JAVA}),
    # Source templates under resources of an ordinary application (not a plugin) do not count either: a Java application with Kotlin templates is still Java, and vice versa
    "java-app-with-kotlin-template-in-resources": ("java", {
        "app/build.gradle.kts": "plugins { java }\n",
        "app/src/main/java/App.java": JAVA,
        "app/src/main/resources/templates/Generated.kt": KT}),
    "kotlin-app-with-java-template-in-resources": ("kotlin", {
        "app/build.gradle.kts": 'plugins { kotlin("jvm") }\n',
        "app/src/main/kotlin/App.kt": KT,
        "app/src/main/resources/templates/Generated.java": JAVA}),
    # Only the src/<source set>/resources form is recognized: a package named resources and a root-level resources/ count as usual
    "package-named-resources-counts": ("java", {
        "settings.gradle.kts": 'include("plugin")\n',
        "plugin/build.gradle.kts": JGP_JAVA_PRODUCT,
        "plugin/src/main/java/org/example/resources/Loader.java": JAVA,
        "plugin/src/functionalTest/resources/kt/build.gradle.kts": FIXTURE_BUILD_KT,
        "plugin/src/functionalTest/resources/kt/src/main/kotlin/App.kt": KT}),
    "top-level-resources-dir-counts": ("java", {
        "resources/App.java": JAVA}),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_sources_under_resources_do_not_decide_language(tmp_path, case):
    expected, files = CASES[case]
    _layout(tmp_path, files)
    assert detect_language(tmp_path, gitignore=None) == expected


def test_fixture_build_scripts_under_resources_are_not_read(tmp_path, monkeypatch):
    """Sources in fixtures do not count, so the fixtures' own build scripts need not be read: only the product project's build script is read"""
    _layout(tmp_path, CASES["C1-kotlin-plugin-java-fixture-with-settings"][1])
    reads = []
    real = utils._read_script_head
    monkeypatch.setattr(jvm_detection, "_read_script_head", lambda root, rel: reads.append(Path(root, rel)) or real(root, rel))
    assert detect_language(tmp_path, gitignore=None) == "kotlin"
    shown = sorted(Path(p).relative_to(tmp_path).as_posix() for p in reads)
    assert shown == ["plugin/build.gradle.kts"], shown
