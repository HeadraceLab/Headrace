"""Round 9, 9h r9/util: the root project's own IDE output directory bin/ is treated like a subproject's; adds tests
for the E8 mutant.

The scanner skips build/ and out/ only at the repository root, not bin/; the output-directory rule requires the
parent directory to have a build script (in scripts), but root build scripts are not in scripts (the root project
takes no part in plugin detection). So a single-project Java application (with .kt templates in resources) or a Java
plugin (with Kotlin fixtures in src/test/resources), once opened in Eclipse / VS Code, had the copies in the root bin/
counted and was classified as kotlin (main got it wrong too).
Fix: when the root has a build script, directories named build/out/bin directly under the root are treated like a
subproject's; without a root build script they count as usual (this only happens when _java_sources_only is called
directly: detect_language calls it only when the root has build.gradle.kts).

Also: a Gradle subproject that happens to be named bin or out, under a parent that is also a Gradle project, is
treated as a subproject ('a directory with its own build script is not output' applies to all three names).
"""
from pathlib import Path

import pytest

from headrace import utils
from headrace import jvm_detection
from headrace.utils import detect_language

JAVA = "package a;\npublic class A {}\n"
KT = "package a\nclass A\n"
JGP_JAVA_PRODUCT = "plugins {\n    `java-gradle-plugin`\n}\n"
FIXTURE_KT = 'plugins { kotlin("jvm") }\n'


def _layout(root: Path, files: dict, root_script: bool = True):
    """files is {relative path: content}; when root_script is true and no root build script is given, adds an empty build.gradle.kts"""
    files = dict(files)
    if root_script:
        files.setdefault("build.gradle.kts", "")
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


# ---------- The root project's own bin/ (Eclipse / VS Code output) ----------

ROOT_BIN_CASES = {
    "root-java-app-kt-template-eclipse-bin": ("java", {
        "build.gradle.kts": "plugins { java }\n",
        "src/main/java/App.java": JAVA, "src/main/resources/t/T.kt": KT,
        "bin/main/t/T.kt": KT}),
    "root-java-plugin-kotlin-fixture-eclipse-bin": ("java", {
        "build.gradle.kts": JGP_JAVA_PRODUCT,
        "src/main/java/G.java": JAVA,
        "src/test/resources/kt/build.gradle.kts": FIXTURE_KT,
        "src/test/resources/kt/src/main/kotlin/App.kt": KT,
        "bin/test/kt/build.gradle.kts": FIXTURE_KT,
        "bin/test/kt/src/main/kotlin/App.kt": KT}),
    # Control: the root out/ is skipped by the scanner anyway
    "root-java-app-kt-template-intellij-out": ("java", {
        "build.gradle.kts": "plugins { java }\n",
        "src/main/java/App.java": JAVA, "src/main/resources/t/T.kt": KT,
        "out/production/resources/t/T.kt": KT}),
    # The other way round: the root is a Kotlin plugin product, with Java fixture copies in the root bin/
    "root-kotlin-plugin-java-fixture-eclipse-bin": ("kotlin", {
        "build.gradle.kts": 'plugins {\n    `java-gradle-plugin`\n    kotlin("jvm") version "1.9.0"\n}\n',
        "src/main/kotlin/G.kt": KT,
        "bin/functionalTest/simple/build.gradle.kts": "plugins { java }\n",
        "bin/functionalTest/simple/src/main/java/App.java": JAVA}),
    # A directory named bin under the root that has its own build script is a subproject and counts as usual
    "root-subproject-named-bin": ("kotlin", {
        "settings.gradle.kts": 'include("bin")\n', "src/main/java/App.java": JAVA,
        "bin/build.gradle.kts": FIXTURE_KT, "bin/src/main/kotlin/K.kt": KT}),
}


@pytest.mark.parametrize("case", sorted(ROOT_BIN_CASES))
def test_root_project_bin_dir_does_not_decide_language(tmp_path, case):
    expected, files = ROOT_BIN_CASES[case]
    _layout(tmp_path, files)
    assert detect_language(tmp_path, gitignore=None) == expected


def test_root_bin_fixture_scripts_are_not_read(tmp_path, monkeypatch):
    """Build scripts of fixture copies in the root bin/ are not read; the root project's own build script takes no part in detection anyway"""
    _layout(tmp_path, ROOT_BIN_CASES["root-java-plugin-kotlin-fixture-eclipse-bin"][1])
    reads = []
    real = utils._read_script_head
    monkeypatch.setattr(jvm_detection, "_read_script_head", lambda root, rel: reads.append(Path(root, rel)) or real(root, rel))
    assert detect_language(tmp_path, gitignore=None) == "java"
    assert reads == [], sorted(Path(p).relative_to(tmp_path).as_posix() for p in reads)


def test_root_bin_counts_when_root_has_no_build_script(tmp_path):
    """Counterexample: without a root build script the root is not a Gradle project directory, so .kt under bin/ counts as usual (calls _java_sources_only directly)"""
    files = {"src/main/java/App.java": JAVA, "bin/main/t/T.kt": KT}
    _layout(tmp_path / "no-script", files, root_script=False)
    assert utils._java_sources_only(tmp_path / "no-script", gitignore=None) is False
    _layout(tmp_path / "with-script", files)
    assert utils._java_sources_only(tmp_path / "with-script", gitignore=None) is True


# ---------- E8: a subproject that happens to be named bin / out, under a parent that is also a Gradle project ----------

NAMED_SUBPROJECT_CASES = {
    "subproject-named-bin-under-gradle-project": ("kotlin", {
        "settings.gradle.kts": 'include("tools", "tools:bin")\n', "src/main/java/App.java": JAVA,
        "tools/build.gradle.kts": "plugins { java }\n",
        "tools/bin/build.gradle.kts": FIXTURE_KT, "tools/bin/src/main/kotlin/K.kt": KT}),
    "subproject-named-out-under-gradle-project": ("kotlin", {
        "settings.gradle.kts": 'include("tools", "tools:out")\n', "src/main/java/App.java": JAVA,
        "tools/build.gradle.kts": "plugins { java }\n",
        "tools/out/build.gradle.kts": FIXTURE_KT, "tools/out/src/main/kotlin/K.kt": KT}),
}


@pytest.mark.parametrize("case", sorted(NAMED_SUBPROJECT_CASES))
def test_subproject_named_like_output_dir_counts(tmp_path, case):
    expected, files = NAMED_SUBPROJECT_CASES[case]
    _layout(tmp_path, files)
    assert detect_language(tmp_path, gitignore=None) == expected
