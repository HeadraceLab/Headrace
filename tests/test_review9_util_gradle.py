"""Round 9 r9/util: in projects with only build.gradle.kts, which source files count as Gradle build logic (F3, F4,
F5, F6).

detect_language classifies a project with only build.gradle.kts as Java when application code has .java and no .kt;
build logic is not application code. The old criteria had several problems:
- F3: substring matching over the first 64 KB of the build script hit gradlePluginPortal(), the version-catalog alias
  libs.android.gradlePlugin and kotlin-dsl in comments, so application components were taken for build logic; when a
  Java application lived entirely in included builds, not a single .java was scanned.
- F4: one marked build script anywhere deep inside an included build (its own buildSrc, a nested build-logic, some
  plugin subproject) excluded the whole included build.
- F5: groovy-gradle-plugin was not recognized; an unreadable build script was silently treated as not build logic,
  without a warning.
- F6: the cost was included builds x files, and the same build script was read once per enclosing included build.

Decisions are now per project: each source file belongs to its nearest ancestor directory containing
build.gradle(.kts) (its Gradle project directory). A source file is build logic if and only if it is under a
directory named buildSrc (at any depth), or its project's build script (with // and /* */ comments removed) applies
kotlin-dsl, java-gradle-plugin or groovy-gradle-plugin (in a plugins block or via apply plugin), or has a
gradlePlugin { block. The root project's build script takes no part; settings files no longer take part in the
per-project decision (since 9b they are used only in the fallback for "no application code left after excluding
build logic", see test_review9_util_9b_fallback.py).
"""
import logging
import os
import sys
from pathlib import Path

import pytest

from headrace import utils
from headrace import jvm_detection
from headrace.utils import detect_language
from _timing import fastest

JAVA = "package a;\npublic class App {}\n"
KT = "package a\nclass App\n"
KDSL = "plugins {\n    `kotlin-dsl`\n}\nrepositories { gradlePluginPortal() }\n"
JGP = ("plugins {\n    `java-gradle-plugin`\n}\n"
       "gradlePlugin { plugins { create(\"x\") { id = \"x\"; implementationClass = \"X\" } } }\n")
JAVA_APP = "plugins {\n    java\n    application\n}\nrepositories { mavenCentral() }\n"
JAVA_LIB = "plugins {\n    `java-library`\n}\nrepositories { mavenCentral() }\n"


def _layout(root: Path, files: dict):
    """files is {relative path: content}; adds an empty build.gradle.kts when no root build script is given"""
    files = dict(files)
    files.setdefault("build.gradle.kts", "")
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


# ---------- Counterexamples and controls from the re-checkers (F3 re-check k1–k13, F4 re-check c05–c13 and x01–x05, review c00–c13) ----------

CASES = {
    # F3: gradlePluginPortal(), version-catalog aliases or mentions in comments in an application component's build script do not make it build logic
    "k1-portal-kts": ("java", {
        "settings.gradle.kts": 'includeBuild("server")\n',
        "server/settings.gradle.kts": 'rootProject.name = "server"\n',
        "server/build.gradle.kts": "plugins { java }\nrepositories {\n    mavenCentral()\n    gradlePluginPortal()\n}\n",
        "server/src/main/java/a/App.java": JAVA}),
    "k2-portal-groovy-buildscript": ("java", {
        "settings.gradle.kts": 'includeBuild("server")\n',
        "server/settings.gradle": "rootProject.name = 'server'\n",
        "server/build.gradle": ("buildscript {\n  repositories { gradlePluginPortal() }\n"
                                "  dependencies { classpath 'com.github.ben-manes:gradle-versions-plugin:0.51.0' }\n}\n"
                                "apply plugin: 'java'\n"),
        "server/src/main/java/a/App.java": JAVA}),
    "k3-catalog-alias": ("java", {
        "settings.gradle.kts": 'includeBuild("app")\n',
        "app/settings.gradle.kts": "",
        "app/build.gradle.kts": "buildscript { dependencies { classpath(libs.android.gradlePlugin) } }\nplugins { java }\n",
        "app/src/main/java/a/App.java": JAVA}),
    "k4-comment-kotlin-dsl": ("java", {
        "settings.gradle.kts": 'includeBuild("server")\n',
        "server/settings.gradle.kts": "",
        "server/build.gradle.kts": "// migrated from Groovy to kotlin-dsl\n" + JAVA_APP,
        "server/src/main/java/a/App.java": JAVA}),
    "k5-plain-included-build": ("java", {
        "settings.gradle.kts": 'includeBuild("server")\n',
        "server/settings.gradle.kts": "", "server/build.gradle.kts": JAVA_APP,
        "server/src/main/java/a/App.java": JAVA}),
    "k6-portal-and-root-java": ("java", {
        "settings.gradle.kts": 'includeBuild("server")\n',
        "src/main/java/a/Root.java": JAVA,
        "server/settings.gradle.kts": "", "server/build.gradle.kts": "repositories { gradlePluginPortal() }\n",
        "server/src/main/java/a/App.java": JAVA}),
    "k7-portal-in-settings-only": ("java", {
        "settings.gradle.kts": 'includeBuild("server")\n',
        "server/settings.gradle.kts": "pluginManagement { repositories { gradlePluginPortal() } }\n",
        "server/build.gradle.kts": JAVA_APP,
        "server/src/main/java/a/App.java": JAVA}),
    "k8-two-components-one-portal": ("java", {
        "settings.gradle.kts": 'includeBuild("server")\nincludeBuild("client")\n',
        "server/settings.gradle.kts": "", "server/build.gradle.kts": "repositories { gradlePluginPortal() }\n",
        "server/src/main/java/a/App.java": JAVA,
        "client/settings.gradle.kts": "", "client/build.gradle.kts": JAVA_APP,
        "client/src/main/java/a/C.java": JAVA}),
    # F3 re-check additions, F4: an included build's own buildSrc and a nested build-logic exclude only themselves
    "k9-nested-buildSrc": ("java", {
        "settings.gradle.kts": 'includeBuild("server")\n',
        "server/settings.gradle.kts": "", "server/build.gradle.kts": 'plugins { id("my.java-conventions") }\n',
        "server/buildSrc/build.gradle.kts": KDSL,
        "server/buildSrc/src/main/kotlin/my.java-conventions.gradle.kts": "plugins { java }\n",
        "server/src/main/java/a/App.java": JAVA}),
    "k9b-nested-buildSrc-class-plugin": ("java", {
        "settings.gradle.kts": 'includeBuild("server")\n',
        "server/settings.gradle.kts": "", "server/build.gradle.kts": 'plugins { id("my.conv") }\n',
        "server/buildSrc/build.gradle.kts": "plugins {\n    `kotlin-dsl`\n}\n",
        "server/buildSrc/src/main/kotlin/ConvPlugin.kt": KT,
        "server/src/main/java/a/App.java": JAVA}),
    "k10-nested-build-logic": ("java", {
        "settings.gradle.kts": 'includeBuild("server")\n',
        "server/settings.gradle.kts": 'pluginManagement { includeBuild("build-logic") }\n',
        "server/build.gradle.kts": 'plugins { id("my.java-conventions") }\n',
        "server/build-logic/settings.gradle.kts": "",
        "server/build-logic/build.gradle.kts": "plugins {\n    `kotlin-dsl`\n}\n",
        "server/build-logic/src/main/kotlin/Conventions.kt": KT,
        "server/src/main/java/a/App.java": JAVA}),
    "k11-true-build-logic": ("java", {
        "settings.gradle.kts": 'includeBuild("build-logic")\n',
        "build-logic/settings.gradle.kts": "", "build-logic/build.gradle.kts": KDSL,
        "build-logic/src/main/kotlin/P.kt": KT,
        "src/main/java/a/App.java": JAVA}),
    "k12-kotlin-app-with-portal-and-root-java": ("kotlin", {
        "settings.gradle.kts": 'includeBuild("app")\n',
        "src/main/java/a/Legacy.java": JAVA,
        "app/settings.gradle.kts": "", "app/build.gradle.kts": "repositories { gradlePluginPortal() }\n",
        "app/src/main/kotlin/a/App.kt": KT}),
    "k13-groovy-id-single-quoted": ("java", {
        "settings.gradle.kts": 'includeBuild("build-logic")\n',
        "build-logic/settings.gradle": "",
        "build-logic/build.gradle": "plugins { id 'org.gradle.kotlin.kotlin-dsl' version '4.5.0' }\n",
        "build-logic/src/main/kotlin/P.kt": KT,
        "src/main/java/a/App.java": JAVA}),
    "c05-included-build-with-buildSrc": ("java", {
        "settings.gradle.kts": 'rootProject.name = "root"\nincludeBuild("server")\n',
        "server/settings.gradle.kts": 'rootProject.name = "server"\n',
        "server/build.gradle.kts": JAVA_APP,
        "server/src/main/java/com/acme/App.java": JAVA,
        "server/buildSrc/build.gradle.kts": KDSL,
        "server/buildSrc/src/main/kotlin/JavaConventions.kt": KT}),
    "c06-nested-build-logic-in-platform": ("java", {
        "settings.gradle.kts": 'includeBuild("platform")\n',
        "platform/settings.gradle.kts": 'pluginManagement { includeBuild("build-logic") }\ninclude("app", "core")\n',
        "platform/build-logic/settings.gradle.kts": 'rootProject.name = "build-logic"\n',
        "platform/build-logic/build.gradle.kts": KDSL,
        "platform/build-logic/src/main/kotlin/JavaConventions.kt": KT,
        "platform/app/build.gradle.kts": JAVA_APP,
        "platform/app/src/main/java/com/acme/App.java": JAVA,
        "platform/core/build.gradle.kts": JAVA_LIB,
        "platform/core/src/main/java/com/acme/Core.java": JAVA}),
    # One subproject of an application included build is a plugin project: only that subproject is excluded
    "c07-plugin-subproject-in-included-build": ("java", {
        "settings.gradle.kts": 'includeBuild("tools")\n',
        "tools/settings.gradle.kts": 'include("plugin", "cli", "lib")\n',
        "tools/plugin/build.gradle.kts": JGP,
        "tools/plugin/src/main/java/com/acme/MyPlugin.java": JAVA,
        "tools/plugin/src/main/kotlin/com/acme/Helper.kt": KT,
        "tools/cli/build.gradle.kts": JAVA_APP,
        "tools/cli/src/main/java/com/acme/Cli.java": JAVA,
        "tools/lib/build.gradle.kts": JAVA_LIB,
        "tools/lib/src/main/java/com/acme/Lib.java": JAVA}),
    "c07b-sibling-of-plugin-subproject-is-kotlin": ("kotlin", {
        "settings.gradle.kts": 'includeBuild("tools")\n',
        "tools/settings.gradle.kts": 'include("plugin", "cli")\n',
        "tools/plugin/build.gradle.kts": JGP,
        "tools/plugin/src/main/java/com/acme/MyPlugin.java": JAVA,
        "tools/cli/build.gradle.kts": 'plugins { kotlin("jvm") }\n',
        "tools/cli/src/main/kotlin/com/acme/Cli.kt": KT,
        "src/main/java/com/acme/Root.java": JAVA}),
    "c09-groovy-gradle-plugin": ("java", {
        "settings.gradle.kts": "", "src/main/java/App.java": JAVA,
        "build-logic/settings.gradle": "",
        "build-logic/build.gradle": "plugins { id 'groovy-gradle-plugin'; id 'org.jetbrains.kotlin.jvm' version '1.9.0' }\n",
        "build-logic/src/main/kotlin/Helper.kt": KT}),
    "x01-app-build-mentions-gradlePluginPortal": ("java", {
        "settings.gradle.kts": 'includeBuild("server")\n',
        "server/settings.gradle.kts": 'rootProject.name = "server"\n',
        "server/build.gradle.kts": "plugins { java; application }\nrepositories { mavenCentral(); gradlePluginPortal() }\n",
        "server/src/main/java/com/acme/App.java": JAVA}),
    "x02-nested-buildSrc-plus-root-java": ("java", {
        "settings.gradle.kts": 'includeBuild("server")\n',
        "build.gradle.kts": JAVA_APP,
        "src/main/java/com/acme/Root.java": JAVA,
        "server/settings.gradle.kts": "", "server/build.gradle.kts": JAVA_APP,
        "server/src/main/java/com/acme/App.java": JAVA,
        "server/buildSrc/build.gradle.kts": KDSL}),
    "x03-kotlin-app-in-other-included-build": ("kotlin", {
        "settings.gradle.kts": 'includeBuild("server"); includeBuild("web")\n',
        "server/settings.gradle.kts": "", "server/build.gradle.kts": JAVA_APP,
        "server/src/main/java/com/acme/App.java": JAVA,
        "server/buildSrc/build.gradle.kts": KDSL,
        "web/settings.gradle.kts": "", "web/build.gradle.kts": 'plugins { kotlin("jvm") }\n',
        "web/src/main/kotlin/com/acme/Web.kt": KT}),
    # The other way round: an included build has its own buildSrc, which must not take the Kotlin application code in that included build with it
    "x04-kotlin-app-in-included-build-with-buildSrc": ("kotlin", {
        "settings.gradle.kts": 'includeBuild("web")\n',
        "build.gradle.kts": "plugins { java }\n",
        "src/main/java/com/acme/Root.java": JAVA,
        "web/settings.gradle.kts": "", "web/build.gradle.kts": 'plugins { kotlin("jvm") }\n',
        "web/src/main/kotlin/com/acme/Web.kt": KT,
        "web/buildSrc/build.gradle.kts": "plugins {\n    `kotlin-dsl`\n}\n",
        "web/buildSrc/src/main/kotlin/Conv.kt": KT}),
    "x05-marker-only-in-comment": ("java", {
        "settings.gradle.kts": 'includeBuild("server")\n',
        "server/settings.gradle.kts": "",
        "server/build.gradle": "// TODO: move conventions to a kotlin-dsl build-logic\napply plugin: 'java'\n",
        "server/src/main/java/com/acme/App.java": JAVA}),
    # A marker in the root project's (repository root's) build script does not count either: that is the Gradle plugin project itself, and its code is the product
    "c10-root-is-plugin-project-java": ("java", {
        "settings.gradle.kts": "", "build.gradle.kts": "plugins { `kotlin-dsl` }\n",
        "src/main/java/P.java": JAVA}),
    "root-is-plugin-project-kotlin": ("kotlin", {
        "settings.gradle.kts": "", "build.gradle.kts": JGP,
        "src/main/kotlin/P.kt": KT, "src/main/java/Legacy.java": JAVA}),
    "c10b-root-settings-plugin-subproject": ("java", {
        "settings.gradle.kts": 'include("plugin", "app")\n',
        "plugin/build.gradle.kts": JGP,
        "plugin/src/main/kotlin/com/acme/P.kt": KT,
        "app/build.gradle.kts": JAVA_APP,
        "app/src/main/java/com/acme/App.java": JAVA}),
    "c11-android-kotlin-app": ("kotlin", {
        "settings.gradle.kts": 'pluginManagement { includeBuild("build-logic") }\ninclude(":app")\n',
        "build-logic/settings.gradle.kts": "",
        "build-logic/convention/build.gradle.kts": KDSL,
        "build-logic/convention/src/main/kotlin/AndroidApplicationConventionPlugin.kt": KT,
        "app/build.gradle.kts": 'plugins { id("com.android.application") }\n',
        "app/src/main/java/com/acme/MainActivity.kt": KT}),
    "c12-android-java-app-kotlin-build-logic": ("java", {
        "settings.gradle.kts": 'pluginManagement { includeBuild("build-logic") }\ninclude(":app")\n',
        "build-logic/settings.gradle.kts": "",
        "build-logic/convention/build.gradle.kts": KDSL,
        "build-logic/convention/src/main/kotlin/Conv.kt": KT,
        "app/build.gradle.kts": 'plugins { id("com.android.application") }\n',
        "app/src/main/java/com/acme/MainActivity.java": JAVA}),
    "c13-kmp": ("kotlin", {
        "settings.gradle.kts": 'include(":shared")\n',
        "shared/build.gradle.kts": 'plugins { kotlin("multiplatform") }\n',
        "shared/src/commonMain/kotlin/com/acme/Shared.kt": KT,
        "androidApp/build.gradle.kts": "", "androidApp/src/main/java/A.java": JAVA}),
    # Per project: a source file belongs to its nearest directory with a build script
    "project-inside-plugin-project-is-app": ("kotlin", {
        "tools/build.gradle.kts": JGP, "tools/src/main/kotlin/P.kt": KT,
        "tools/app/build.gradle.kts": 'plugins { kotlin("jvm") }\n', "tools/app/src/main/kotlin/A.kt": KT,
        "src/main/java/App.java": JAVA}),
    "plugin-project-nested-in-app-project": ("java", {
        "server/build.gradle.kts": JAVA_APP, "server/src/main/java/App.java": JAVA,
        "server/gradle-plugin/build.gradle": "apply plugin: 'java-gradle-plugin'\n",
        "server/gradle-plugin/src/main/kotlin/P.kt": KT}),
    "buildSrc-at-any-depth": ("java", {
        "a/b/c/buildSrc/src/main/kotlin/X.kt": KT, "src/main/java/App.java": JAVA}),
    "subproject-of-buildSrc-is-build-logic": ("java", {
        "buildSrc/build.gradle.kts": KDSL, "buildSrc/conventions/build.gradle.kts": 'plugins { kotlin("jvm") }\n',
        "buildSrc/conventions/src/main/kotlin/C.kt": KT, "src/main/java/App.java": JAVA}),
    "settings-files-no-longer-matter": ("kotlin", {
        "build-logic/settings.gradle.kts": "", "build-logic/src/main/kotlin/P.kt": KT,
        "src/main/java/App.java": JAVA}),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_build_logic_is_judged_per_project(tmp_path, case):
    expected, files = CASES[case]
    _layout(tmp_path, files)
    assert detect_language(tmp_path, gitignore=None) == expected


# ---------- Which build-script forms count as "applying a plugin" (F3, F5) ----------

def _is_build_logic(tmp_path: Path, name: str, text: str) -> bool:
    """tools/ is a Gradle project containing only Kotlin; the only application code is the Java at the root. Classified as java when tools counts as build logic"""
    _layout(tmp_path, {f"tools/{name}": text, "tools/src/main/kotlin/T.kt": KT, "src/main/java/App.java": JAVA})
    language = detect_language(tmp_path, gitignore=None)
    assert language in ("java", "kotlin")
    return language == "java"


APPLIES = [
    ("build.gradle.kts", "plugins {\n    `kotlin-dsl`\n}\n"),
    ("build.gradle.kts", 'plugins {\n    id("kotlin-dsl")\n}\n'),
    ("build.gradle.kts", 'plugins { id("org.gradle.kotlin.kotlin-dsl") version "4.5.0" }\n'),
    ("build.gradle.kts", "plugins {\n    `java-gradle-plugin`\n    `maven-publish`\n}\n"),
    ("build.gradle.kts", 'plugins {\n    id("java-gradle-plugin")\n}\n'),
    ("build.gradle.kts", 'plugins { id("org.gradle.java-gradle-plugin") }\n'),
    ("build.gradle.kts", "plugins {\n    `groovy-gradle-plugin`\n}\n"),
    ("build.gradle.kts", 'plugins {\n    id("groovy-gradle-plugin")\n    kotlin("jvm") version "1.9.0"\n}\n'),
    ("build.gradle.kts", 'apply(plugin = "java-gradle-plugin")\n'),
    ("build.gradle.kts", 'pluginManager.apply("java-gradle-plugin")\n'),
    ("build.gradle.kts", 'gradlePlugin {\n    plugins { create("x") { id = "x"; implementationClass = "X" } }\n}\n'),
    ("build.gradle.kts", "plugins { java }\ngradlePlugin{}\n"),
    ("build.gradle", "plugins {\n    id 'java-gradle-plugin'\n}\n"),
    ("build.gradle", 'plugins {\n    id "groovy-gradle-plugin"\n}\n'),
    ("build.gradle", "plugins { id('kotlin-dsl') }\n"),
    ("build.gradle", "apply plugin: 'java-gradle-plugin'\n"),
    ("build.gradle", 'apply plugin: "groovy-gradle-plugin"\n'),
    ("build.gradle", "gradlePlugin {\n    plugins { greeting { id = 'org.example.greeting' } }\n}\n"),
    # // and /* inside strings are not comments and must not hide a real plugin declaration after them
    ("build.gradle", "buildscript { repositories { maven { url 'https://repo.example.com/m2/' } } }\n"
                     "sourceSets { main { java { exclude '**/*.tmp' } } }\n"
                     "apply plugin: 'java-gradle-plugin'\n"),
    ("build.gradle", "repositories { maven { url \"https://repo.example.com/m2/\" } }; apply plugin: 'java-gradle-plugin'\n"),
    ("build.gradle", "def s = 'it\\'s /* not a comment'\napply plugin: 'java-gradle-plugin'\n"),
    ("build.gradle", "description = '''see **/*.md'''\napply plugin: 'java-gradle-plugin'\n"),
    ("build.gradle.kts", 'description = """see **/*.md"""\ngradlePlugin { }\n'),
    ("build.gradle.kts", 'tasks.jar { exclude("**/*.tmp") }\ngradlePlugin {\n}\n'),
    ("build.gradle.kts", "/* note */ plugins { `kotlin-dsl` } // convention plugin\n"),
    # Groovy block comments do not nest: the first */ ends the comment
    ("build.gradle", "/* outer /* Groovy block comments do not nest */\napply plugin: 'java-gradle-plugin'\n"),
]


def _ids(cases, prefix):
    return [f"{prefix}-{'kts' if name.endswith('.kts') else 'groovy'}-{i:02d}" for i, (name, _) in enumerate(cases)]


@pytest.mark.parametrize("name, text", APPLIES, ids=_ids(APPLIES, "applies"))
def test_plugin_application_counts(tmp_path, name, text):
    assert _is_build_logic(tmp_path, name, text), text


NOT_APPLIED = [
    ("build.gradle.kts", "repositories {\n    mavenCentral()\n    gradlePluginPortal()\n}\n"),
    ("build.gradle.kts", "buildscript { dependencies { classpath(libs.android.gradlePlugin) } }\nplugins { java }\n"),
    ("build.gradle.kts", "dependencies { implementation(libs.kotlin.gradlePlugin) }\n"),
    ("build.gradle.kts", "// migrated from Groovy to kotlin-dsl\nplugins { java }\n"),
    ("build.gradle.kts", "/* later, write the convention plugin with `kotlin-dsl`:\n   plugins { `java-gradle-plugin` }\n   gradlePlugin { } */\n"
                         "plugins { java }\n"),
    ("build.gradle.kts", "/* outer /* nested */ still a comment: plugins { `kotlin-dsl` } */\nplugins { java }\n"),
    ("build.gradle.kts", "plugins { java }\n// gradlePlugin {\n"),
    ("build.gradle.kts", 'plugins { java }\nval note = "kotlin-dsl"\n'),
    ("build.gradle.kts", 'plugins { java }\nprintln("gradlePlugin { }")\n'),
    ("build.gradle.kts", 'plugins { java }\nplugins.withId("java-gradle-plugin") { }\n'),
    ("build.gradle.kts", 'plugins { id("com.example.kotlin-dsl-helper") }\n'),
    ("build.gradle", "buildscript {\n  repositories { gradlePluginPortal() }\n}\napply plugin: 'java'\n"),
    ("build.gradle", "// TODO: move conventions to a kotlin-dsl build-logic\napply plugin: 'java'\n"),
    ("build.gradle", "/* apply plugin: 'java-gradle-plugin' */\napply plugin: 'java'\n"),
    ("build.gradle", "def url = 'https://example.com/a' // apply plugin: 'java-gradle-plugin'\n"),
    ("build.gradle", "apply plugin: 'java'\ndef id = 'java-gradle-plugin'\n"),
]


@pytest.mark.parametrize("name, text", NOT_APPLIED, ids=_ids(NOT_APPLIED, "mention"))
def test_mentions_that_do_not_apply_a_plugin_do_not_count(tmp_path, name, text):
    assert not _is_build_logic(tmp_path, name, text), text


# ---------- F5: unreadable build script ----------

@pytest.mark.skipif(sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="needs POSIX permission bits and a non-root user")
def test_unreadable_build_script_warns_once_and_counts_as_application(tmp_path, caplog):
    _layout(tmp_path, {"tools/build.gradle.kts": KDSL, "tools/src/main/kotlin/T.kt": KT, "src/main/java/App.java": JAVA})
    script = tmp_path / "tools" / "build.gradle.kts"
    script.chmod(0)
    try:
        with caplog.at_level(logging.DEBUG, logger="headrace"):
            first = detect_language(tmp_path, gitignore=None)
            second = detect_language(tmp_path, gitignore=None)
    finally:
        script.chmod(0o644)
    assert first == second == "kotlin"           # treated as not build logic: .kt in tools counts as application code
    warnings = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert len(warnings) == 1, warnings
    assert "tools/build.gradle.kts" in warnings[0] and str(tmp_path) not in warnings[0], warnings
    assert "Permission denied" in warnings[0], warnings


# ---------- F6: each build script is read once, linear in file count ----------

def test_each_build_script_is_read_at_most_once(tmp_path, monkeypatch):
    _layout(tmp_path, {
        "settings.gradle.kts": "", "build.gradle.kts": KDSL,
        "a/settings.gradle.kts": "", "a/build.gradle.kts": JAVA_APP, "a/src/main/java/A.java": JAVA,
        "a/b/settings.gradle.kts": "", "a/b/build.gradle.kts": JAVA_APP, "a/b/src/main/java/B.java": JAVA,
        "a/b/c/settings.gradle.kts": "", "a/b/c/build.gradle": "apply plugin: 'java'\n",
        "a/b/c/src/main/java/C1.java": JAVA, "a/b/c/src/main/java/C2.java": JAVA,
        "a/b/c/buildSrc/build.gradle.kts": KDSL, "a/b/c/buildSrc/src/main/kotlin/K.kt": KT,
        "docs/build.gradle.kts": KDSL})
    reads = []
    real = utils._read_script_head
    monkeypatch.setattr(jvm_detection, "_read_script_head", lambda root, rel: reads.append(Path(root, rel)) or real(root, rel))
    assert detect_language(tmp_path, gitignore=None) == "java"
    shown = sorted(Path(p).relative_to(tmp_path).as_posix() for p in reads)
    # Build scripts of the root project, of buildSrc and of projects without source files need not be read
    assert shown == ["a/b/build.gradle.kts", "a/b/c/build.gradle", "a/build.gradle.kts"], shown


def _synthetic_tree(included: int, per_build: int):
    files = ["build.gradle.kts", "settings.gradle.kts"]
    for i in range(included):
        files += [f"inc{i:04d}/settings.gradle.kts", f"inc{i:04d}/build.gradle.kts"]
        files += [f"inc{i:04d}/src/main/java/p/C{j}.java" for j in range(per_build)]
    return sorted(files)


def test_build_logic_detection_is_linear_in_files(tmp_path, monkeypatch):
    """F6: four times the included builds (and so four times the files) should take only about four times as long, not sixteen times"""
    trees = {n: _synthetic_tree(n, 40) for n in (100, 400)}
    current = {}

    def fake_walk(root, extensions=None, unreadable=None, *, gitignore):
        suffixes = tuple(extensions) if extensions is not None else None
        return [rel for rel in current["files"] if suffixes is None or rel.endswith(suffixes)]
    monkeypatch.setattr(jvm_detection, "walk_source_files", fake_walk)
    monkeypatch.setattr(jvm_detection, "_read_script_head", lambda root, rel: "plugins { java }\n", raising=False)

    def best(n):
        current["files"] = trees[n]

        def run():
            assert utils._java_sources_only(tmp_path, gitignore=None) is True
        return fastest(run)  # review round 1, docs L3: the fastest of 5, a 100 ms floor
    small, large = best(100), best(400)
    assert large < 8 * max(small, 0.1), (small, large)
