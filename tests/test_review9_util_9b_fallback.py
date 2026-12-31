"""Round 9 follow-up fix (9b) r9/util: the fallback rule of language detection.

With build logic decided per project, repositories where the Gradle plugin is the product and lives in a non-root
subproject (gradle init --type java-gradle-plugin plus a root build script; multi-plugin repositories like
plugins/foo, plugins/bar) had all their sources excluded as build logic, leaving no application code at all, so Java
repositories were classified as Kotlin and not a single .java was scanned. Fallback: when, after excluding build
logic, application code has neither .java nor .kt, fall back to the old rule: .java counts wherever it is; .kt counts
only outside build logic, which here means buildSrc at any depth and included builds with their own settings file
(.kt in plugin subprojects counts).
"""
from pathlib import Path

import pytest

from headrace import utils
from headrace import jvm_detection
from headrace.utils import detect_language
from _timing import fastest

JAVA = "package a;\npublic class A {}\n"
KT = "package a\nclass A\n"
KDSL = "plugins {\n    `kotlin-dsl`\n}\n"
JGP_KTS = ('plugins {\n    `java-gradle-plugin`\n}\n'
           'gradlePlugin {\n    val greeting by plugins.creating {\n        id = "org.example.greeting"\n'
           '        implementationClass = "org.example.GreetingPlugin"\n    }\n}\n')
JGP_GROOVY = ("plugins {\n    id 'java-gradle-plugin'\n}\n"
              "gradlePlugin {\n    plugins { greeting { id = 'org.example.greeting'; implementationClass = 'G' } }\n}\n")
JAVA_APP = "plugins {\n    java\n    application\n}\n"


def _layout(root: Path, files: dict):
    """files is {relative path: content}; adds an empty build.gradle.kts when no root build script is given"""
    files = dict(files)
    files.setdefault("build.gradle.kts", "")
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


# ---------- Fallback: no application code left after excluding build logic ----------

FALLBACK = {
    # Verifier layout (a): gradle init --type java-gradle-plugin (Kotlin DSL) plus a root build script; the plugin itself is the product
    "a-init-java-plugin-subproject": ("java", {
        "settings.gradle.kts": 'rootProject.name = "greeting"\ninclude("plugin")\n',
        "plugin/build.gradle.kts": JGP_KTS,
        "plugin/src/main/java/org/example/GreetingPlugin.java": JAVA,
        "plugin/src/test/java/org/example/GreetingPluginTest.java": JAVA,
        "plugin/src/functionalTest/java/org/example/GreetingPluginFunctionalTest.java": JAVA}),
    # Verifier layout (b): two Java plugin subprojects
    "b-multi-plugin-repo-java": ("java", {
        "settings.gradle.kts": 'include("plugins:foo", "plugins:bar")\n',
        "plugins/foo/build.gradle.kts": JGP_KTS, "plugins/foo/src/main/java/Foo.java": JAVA,
        "plugins/bar/build.gradle.kts": "plugins { `java-gradle-plugin` }\n", "plugins/bar/src/main/java/Bar.java": JAVA}),
    "a-groovy-plugin-subproject": ("java", {
        "settings.gradle.kts": 'include("plugin")\n',
        "plugin/build.gradle": JGP_GROOVY, "plugin/src/main/java/org/example/GreetingPlugin.java": JAVA}),
    # In the fallback, .kt in build logic does not count: included builds with their own settings file, and buildSrc at any depth
    "java-plugin-with-kotlin-included-build-logic": ("java", {
        "settings.gradle.kts": 'pluginManagement { includeBuild("build-logic") }\ninclude("plugin")\n',
        "build-logic/settings.gradle.kts": "", "build-logic/build.gradle.kts": KDSL,
        "build-logic/src/main/kotlin/Conventions.kt": KT,
        "plugin/build.gradle.kts": JGP_KTS, "plugin/src/main/java/P.java": JAVA}),
    "java-plugin-with-kotlin-buildSrc": ("java", {
        "settings.gradle.kts": 'include("plugin")\n',
        "buildSrc/build.gradle.kts": KDSL, "buildSrc/src/main/kotlin/Conventions.kt": KT,
        "plugin/build.gradle.kts": JGP_KTS, "plugin/src/main/java/P.java": JAVA}),
    "java-plugin-with-kotlin-nested-buildSrc": ("java", {
        "plugin/build.gradle.kts": JGP_KTS, "plugin/src/main/java/P.java": JAVA,
        "lib/buildSrc/src/main/kotlin/X.kt": KT}),
    # Same as the old rule: Java even when only build logic has .java
    "only-build-logic-java": ("java", {
        "buildSrc/build.gradle.kts": KDSL, "buildSrc/src/main/java/X.java": JAVA}),
    # In the fallback, .kt in plugin subprojects (not included builds) counts: plugin products written in Kotlin, or in mixed Java and Kotlin
    "kotlin-plugin-subproject": ("kotlin", {
        "settings.gradle.kts": 'include("plugin")\n',
        "plugin/build.gradle.kts": 'plugins {\n    `java-gradle-plugin`\n    kotlin("jvm") version "1.9.0"\n}\n',
        "plugin/src/main/kotlin/org/example/GreetingPlugin.kt": KT}),
    "mixed-plugin-subproject": ("kotlin", {
        "settings.gradle.kts": 'include("plugin")\n',
        "plugin/build.gradle.kts": JGP_KTS,
        "plugin/src/main/java/P.java": JAVA, "plugin/src/main/kotlin/Helper.kt": KT}),
    "java-and-kotlin-plugin-subprojects": ("kotlin", {
        "plugins/foo/build.gradle.kts": JGP_KTS, "plugins/foo/src/main/java/Foo.java": JAVA,
        "plugins/bar/build.gradle.kts": JGP_KTS, "plugins/bar/src/main/kotlin/Bar.kt": KT}),
    "kotlin-plugin-in-included-build": ("kotlin", {
        "settings.gradle.kts": 'includeBuild("plugin")\n',
        "plugin/settings.gradle.kts": "", "plugin/build.gradle.kts": KDSL, "plugin/src/main/kotlin/P.kt": KT}),
    "no-sources": ("kotlin", {"plugin/build.gradle.kts": JGP_KTS}),
    # No fallback when there is application code: .kt in application code means Kotlin, and .java in plugin subprojects does not count
    "kotlin-app-with-java-plugin-subproject": ("kotlin", {
        "plugin/build.gradle.kts": JGP_KTS, "plugin/src/main/java/P.java": JAVA,
        "app/build.gradle.kts": 'plugins { kotlin("jvm") }\n', "app/src/main/kotlin/App.kt": KT}),
    "java-app-with-kotlin-plugin-subproject": ("java", {
        "plugin/build.gradle.kts": JGP_KTS, "plugin/src/main/kotlin/P.kt": KT,
        "app/build.gradle.kts": JAVA_APP, "app/src/main/java/App.java": JAVA}),
}


@pytest.mark.parametrize("case", sorted(FALLBACK))
def test_fallback_when_build_logic_leaves_no_application_code(tmp_path, case):
    expected, files = FALLBACK[case]
    _layout(tmp_path, files)
    assert detect_language(tmp_path, gitignore=None) == expected


def test_fallback_reads_each_build_script_at_most_once(tmp_path, monkeypatch):
    """The fallback must not read the build scripts a second time"""
    _layout(tmp_path, {
        "settings.gradle.kts": 'include("plugins:foo", "plugins:bar")\n',
        "plugins/foo/build.gradle.kts": JGP_KTS, "plugins/foo/src/main/java/Foo.java": JAVA,
        "plugins/foo/src/test/java/FooTest.java": JAVA,
        "plugins/bar/build.gradle": JGP_GROOVY, "plugins/bar/src/main/java/Bar.java": JAVA})
    reads = []
    real = utils._read_script_head
    monkeypatch.setattr(jvm_detection, "_read_script_head", lambda root, rel: reads.append(Path(root, rel)) or real(root, rel))
    assert detect_language(tmp_path, gitignore=None) == "java"
    shown = sorted(Path(p).relative_to(tmp_path).as_posix() for p in reads)
    assert shown == ["plugins/bar/build.gradle", "plugins/foo/build.gradle.kts"], shown


def _plugin_tree(projects: int, per_project: int):
    """projects plugin subprojects: half are subprojects of the root build, all Java; half sit in included builds with
    their own settings file, all Kotlin (not counted in the fallback). Plus one .kt in buildSrc"""
    files = ["build.gradle.kts", "settings.gradle.kts", "buildSrc/src/main/kotlin/K.kt"]
    for i in range(projects):
        if i % 2:
            base = f"inc{i:04d}/plugin"
            files.append(f"inc{i:04d}/settings.gradle.kts")
            files += [f"{base}/src/main/kotlin/p/K{j}.kt" for j in range(per_project)]
        else:
            base = f"plugins/p{i:04d}"
            files += [f"{base}/src/main/java/p/C{j}.java" for j in range(per_project)]
        files.append(f"{base}/build.gradle.kts")
    return sorted(files)


def test_fallback_is_linear_in_files(tmp_path, monkeypatch):
    """The fallback is linear in file count too: four times the projects (and so four times the files) should take only about four times as long"""
    trees = {n: _plugin_tree(n, 5) for n in (200, 800)}
    current = {}

    def fake_walk(root, extensions=None, unreadable=None, *, gitignore):
        suffixes = tuple(extensions) if extensions is not None else None
        return [rel for rel in current["files"] if suffixes is None or rel.endswith(suffixes)]
    monkeypatch.setattr(jvm_detection, "walk_source_files", fake_walk)
    monkeypatch.setattr(jvm_detection, "_read_script_head", lambda root, rel: JGP_KTS)

    def best(n):
        current["files"] = trees[n]

        def run():
            assert utils._java_sources_only(tmp_path, gitignore=None) is True
        return fastest(run)  # review round 1, docs L3: the fastest of 5, a 100 ms floor
    small, large = best(200), best(800)
    assert large < 8 * max(small, 0.1), (small, large)
