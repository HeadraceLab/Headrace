"""Round 9 follow-up fix (9b) r9/util: backtracking in the plugin regexes; id(…) counts only inside a plugins block.

- The \\s*\\(?\\s* pattern in _PLUGIN_APPLIED and _PLUGIN_IN_BLOCK backtracks quadratically on long whitespace; a
  crafted 64 KB build script took 4–7 seconds each to classify. With \\s*(?:\\(\\s*)? it is linear and accepts the
  same forms.
- Closes a test gap: id("…") and the backtick form count as plugin declarations only inside a plugins block.
"""
import time
from pathlib import Path

import pytest

from headrace import utils
from headrace.utils import detect_language

JAVA = "package a;\npublic class A {}\n"
KT = "package a\nclass A\n"


def _layout(root: Path, files: dict):
    """files is {relative path: content}; adds an empty build.gradle.kts when no root build script is given"""
    files = dict(files)
    files.setdefault("build.gradle.kts", "")
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


# ---------- Plugin regexes: long whitespace must not make classification quadratic ----------

N = 64 * 1024
LONG_WHITESPACE = {
    "apply-spaces": "apply" + " " * N,
    "apply-newlines": "apply" + "\n" * N,
    "apply-spaces-plugin-spaces": "apply" + " " * (N // 2) + "plugin" + " " * (N // 2),
    "apply-paren-spaces": "apply(" + " " * N,
    "plugins-id-spaces": "plugins { id" + " " * N + "}",
    "plugins-id-paren-spaces": "plugins { id(" + " " * N + "}",
}


def _best_seconds(func, limit, repeat=3):
    """Runs up to repeat times and keeps the fastest; stops early once a run is within limit, or over 10x limit (clearly degraded)"""
    best = float("inf")
    for _ in range(repeat):
        start = time.perf_counter()
        func()
        best = min(best, time.perf_counter() - start)
        if best < limit or best > limit * 10:
            break
    return best


@pytest.mark.parametrize("kotlin", [True, False], ids=["kts", "groovy"])
@pytest.mark.parametrize("case", sorted(LONG_WHITESPACE))
def test_long_whitespace_is_judged_quickly(case, kotlin):
    text = LONG_WHITESPACE[case]
    assert utils._applies_plugin_build(text, kotlin) is False
    seconds = _best_seconds(lambda: utils._applies_plugin_build(text, kotlin), 0.1)
    assert seconds < 0.1, (case, seconds)


def test_long_whitespace_scripts_do_not_slow_down_detection(tmp_path):
    """End to end: 5 subprojects, each with a crafted script under 64 KB (about 35 seconds before the fix)"""
    script = "apply" + " " * 32000 + "plugin" + " " * 32000 + "\n"
    files = {}
    for i in range(5):
        files[f"m{i}/build.gradle.kts"] = script
        files[f"m{i}/src/main/java/A{i}.java"] = JAVA
    _layout(tmp_path, files)
    start = time.perf_counter()
    assert detect_language(tmp_path, gitignore=None) == "java"
    assert time.perf_counter() - start < 2.0


# After the regex rewrite, forms with whitespace or newlines around the parentheses are still recognized
STILL_APPLIES = [
    ("build.gradle.kts", 'apply  (\n    plugin = "java-gradle-plugin"\n)\n'),
    ("build.gradle.kts", 'apply(plugin="kotlin-dsl")\n'),
    ("build.gradle.kts", 'plugins {\n    id  (  "java-gradle-plugin"  )\n}\n'),
    ("build.gradle.kts", 'plugins {\n    id(\n        "org.gradle.kotlin.kotlin-dsl"\n    )\n}\n'),
    ("build.gradle", "apply   plugin :   'groovy-gradle-plugin'\n"),
    ("build.gradle", "plugins {\n    id    'java-gradle-plugin'\n}\n"),
    ("build.gradle", "plugins { id( 'kotlin-dsl' ) }\n"),
]


@pytest.mark.parametrize("name, text", STILL_APPLIES, ids=[f"applies-{i:02d}" for i in range(len(STILL_APPLIES))])
def test_spacing_around_parentheses_still_counts(name, text):
    assert utils._applies_plugin_build(text, kotlin=name.endswith(".kts")), text


# ---------- id("…") and the backtick form count only inside a plugins block ----------

OUTSIDE_PLUGINS_BLOCK = [
    ("build.gradle.kts", 'plugins { java }\nid("java-gradle-plugin")\n'),
    ("build.gradle.kts", 'plugins { java }\ntasks.register("x") { id("kotlin-dsl") }\n'),
    ("build.gradle.kts", 'plugins { java }\n{ id("org.gradle.java-gradle-plugin") }\n'),
    ("build.gradle.kts", 'my_plugins { id("java-gradle-plugin") }\nplugins { java }\n'),
    ("build.gradle.kts", "plugins { java }\nfun `java-gradle-plugin`() = Unit\n"),
    ("build.gradle", "apply plugin: 'java'\next { id 'groovy-gradle-plugin' }\n"),
    ("build.gradle", "plugins { id 'java' }\nconfigure(project) { id('kotlin-dsl') }\n"),
]


@pytest.mark.parametrize("name, text", OUTSIDE_PLUGINS_BLOCK,
                         ids=[f"outside-{i:02d}" for i in range(len(OUTSIDE_PLUGINS_BLOCK))])
def test_plugin_ids_outside_plugins_block_do_not_count(tmp_path, name, text):
    assert utils._applies_plugin_build(text, kotlin=name.endswith(".kts")) is False, text
    # End to end: tools is not build logic, so its .kt files are application code
    _layout(tmp_path, {f"tools/{name}": text, "tools/src/main/kotlin/T.kt": KT, "src/main/java/App.java": JAVA})
    assert detect_language(tmp_path, gitignore=None) == "kotlin"
