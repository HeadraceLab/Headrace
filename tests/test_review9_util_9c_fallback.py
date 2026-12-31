"""Round 9, second follow-up fix (9c) r9/util: closes two test gaps in the fallback rule (mutants that survived the 9b verifiers).

Fallback (see test_review9_util_9b_fallback.py): when no application code remains after excluding build logic, .java
counts wherever it is, while .kt counts only outside buildSrc (at any depth) and outside included builds that have
their own settings file. Two points no test pinned down:
- Java only inside an included build: when the Java plugin product itself is includeBuild("plugin"), its .java files
  must count too;
- the settings file that marks an included build may be Groovy's settings.gradle, not just settings.gradle.kts.
"""
from pathlib import Path

import pytest

from headrace.utils import detect_language

JAVA = "package a;\npublic class A {}\n"
KT = "package a\nclass A\n"
KDSL = "plugins { `kotlin-dsl` }\n"
JGP = "plugins { `java-gradle-plugin` }\n"
JGP_GROOVY = "plugins { id 'java-gradle-plugin' }\n"


def _layout(root: Path, files: dict):
    """files is {relative path: content}; adds an empty build.gradle.kts when no root build script is given"""
    files = dict(files)
    files.setdefault("build.gradle.kts", "")
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


CASES = {
    # Java only inside an included build: the plugin product itself is an included build
    "java-plugin-as-included-build": ("java", {
        "settings.gradle.kts": 'includeBuild("plugin")\n',
        "plugin/settings.gradle.kts": "", "plugin/build.gradle.kts": JGP,
        "plugin/src/main/java/P.java": JAVA, "plugin/src/test/java/PTest.java": JAVA}),
    "java-plugin-as-included-build-groovy": ("java", {
        "settings.gradle": "includeBuild('plugin')\n",
        "plugin/settings.gradle": "", "plugin/build.gradle": JGP_GROOVY,
        "plugin/src/main/java/P.java": JAVA}),
    # Groovy's settings.gradle marks an included build too: .kt files in build-logic do not count in the fallback
    "groovy-settings-marks-included-build-logic": ("java", {
        "settings.gradle.kts": 'pluginManagement { includeBuild("build-logic") }\ninclude("plugin")\n',
        "build-logic/settings.gradle": "", "build-logic/build.gradle.kts": KDSL,
        "build-logic/src/main/kotlin/Conventions.kt": KT,
        "plugin/build.gradle.kts": JGP, "plugin/src/main/java/P.java": JAVA}),
    "groovy-settings-everywhere": ("java", {
        "settings.gradle": "pluginManagement { includeBuild('build-logic') }\ninclude 'plugin'\n",
        "build-logic/settings.gradle": "rootProject.name = 'build-logic'\n", "build-logic/build.gradle": KDSL,
        "build-logic/src/main/kotlin/Conventions.kt": KT,
        "plugin/build.gradle": JGP_GROOVY, "plugin/src/main/java/P.java": JAVA}),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_fallback_counts_included_java_and_groovy_settings(tmp_path, case):
    expected, files = CASES[case]
    _layout(tmp_path, files)
    assert detect_language(tmp_path, gitignore=None) == expected
