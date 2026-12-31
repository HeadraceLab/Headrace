"""Review round 8, wrap-up: leftovers found while verifying the two clusters that belong to the other cluster
or fall between them.

- When pre_flight_check does not pass a file, its recommendation used to name the levels differently from
  the summary in the same result; it now says "fix all error-level and warning-level violations before
  committing".
- The mermaid diagram for a graph.json without circular dependencies used to be B[OK], inconsistent with the
  same diagram from the project scan (B[✅]).
- Messages and refactoring suggestions about oversized files, functions and classes read
  "file exceeds 500 lines (600 lines)"; "unknown action" is followed by a colon and a space.
- Round 8 changed how JS/TS functions and classes are identified (comments, strings and regex literals are
  masked first). The cache format number was not bumped, so users with an existing cache still got stale
  results for unchanged JS/TS files; cache entries another program wrote are no longer reused.
- The level column of the Markdown violation table from check and of the HTML report used to be worded
  differently from the summary table of the same report; all of them now use the same severity names
  (error, warning, info; the HTML class is the level name too, for styling).
- An anonymous class (export default class extends Base {}) used to be recorded as a class named extends, by
  both scanning and checking; it is no longer recorded.
- When the top level of an enforcement layer config file was not a mapping, it used to be treated as absent,
  with no warning; it now warns and falls back to the defaults. enforcement.json written as [1, 2], null or a
  string warns; an empty rules.yaml is still treated as absent, and a top-level list or similar also warns.
  When --config points to another rules file, nothing else reads .headrace/rules.yaml, so enforcement layer
  settings must not be dropped silently.
- Locks down two outputs that had no tests: several files that do not pass are separated by ", " in the
  report verdict; a violation without a location is written as "[type] message".
- A project with only build.gradle.kts: with .java files and no .kt files it is still detected as Java.
  Since Gradle 8.2, gradle init generates the Kotlin DSL by default, so such pure Java projects are common;
  detecting them as Kotlin would skip .java files, and check would pass with a score of 0, silently missing
  violations.
"""
import json
import os
import time
from pathlib import Path

import pytest

from _size_limits import FUNCTION, limit, over
from headrace import Headrace, scanner
from headrace.checkers.base import js_symbols
from headrace.checkers.size import SizeChecker
from headrace.graph_json import GraphJsonReader, GraphJsonVisualizer
from headrace.scanning import ProjectScanning
from headrace.tools.check_tools import PreFlightCheckTool
from headrace.tools.enforcement_tools import EnforcementConfigTool
from headrace.utils import detect_language

from _review8_tails import write, run
from _review8_tails import project  # noqa: F401  (a pytest fixture)
import _cache_tokens


# ---------- Terminology and punctuation ----------

def test_pre_flight_recommendation_names_the_levels(project):  # noqa: F811  (the fixture)
    gate = PreFlightCheckTool().execute(Headrace(str(project)),
                                        {"file_path": "pkg/broken.py", "code": "def broken(:\n"})
    assert gate["go_ahead"] is False
    assert "fix all error-level and warning-level violations before committing" in gate["recommendations"]


def test_graph_json_acyclic_mermaid_matches_project_scan(project):  # noqa: F811  (the fixture)
    graph = {"directed": True, "nodes": [{"id": "a"}, {"id": "b"}],
             "links": [{"source": "a", "target": "b", "relation": "imports"}]}
    write(project / ".headrace" / "external-graph.json", json.dumps(graph))
    reader = GraphJsonReader(str(project))
    assert reader.load()
    theirs = GraphJsonVisualizer(reader).generate_circular_mermaid()
    ours = Headrace(str(project)).visualize("cycles")
    assert "A[No circular dependencies] --> B[✅]" in theirs
    assert theirs.splitlines()[-2:] == ours.splitlines()[-2:]


def test_size_messages_use_ascii_parentheses():
    checker = SizeChecker({"max_file_lines": 5, "max_function_lines": 2, "max_class_methods": 1})
    code = "class C:\n    def a(self):\n        x = 1\n        return x\n    def b(self):\n        return 2\n"
    messages = {v.message for v in checker.check(code, file_path="m.py")}
    assert messages == {"file exceeds 5 lines (6 lines)", "function 'a' exceeds 2 lines (3 lines)", "class 'C' exceeds 1 method (2 methods)"}


def test_refactoring_suggestions_use_ascii_parentheses(project):  # noqa: F811  (the fixture)
    guard = Headrace(str(project))
    big, long = limit("python") + 100, limit("python", FUNCTION) + 10  # over Python's limits (design A)
    project_map = {"files": [{"path": "big.py", "lines": big}],
                   "functions": {"f": {"file": "big.py", "lines": long}}, "classes": {}, "imports": {}}
    texts = {s["type"]: s["suggestion"] for s in guard._checker.suggest_refactoring(project_map)}
    assert texts["large_file"] == (f"file exceeds {limit('python')} lines ({big} lines), look at whether the file holds "
                                   "more than one responsibility; if it is one unit, say so in overrides with a reason")
    assert texts["large_function"] == (f"function 'f' exceeds {limit('python', FUNCTION)} lines ({long} lines), look at "
                                       "whether the function does more than one thing; if it is one unit, say so in "
                                       "overrides with a reason")


def test_unknown_enforcement_action_uses_ascii_colon(project):  # noqa: F811  (the fixture)
    # A direct call is validated as the server validates it (A-6d of 2026-11-24)
    result = EnforcementConfigTool().execute_tool(Headrace(str(project)), {"action": "rename"})
    assert result == {"error": "invalid arguments: argument action must be one of: 'get'"}


# ---------- Entries another program cached ----------

def _stale_round7_cache(root: Path):
    """Writes the incremental and parallel caches as the program of round 7 would, with entries that contain an
    extra function only the old rules would find"""
    real = scanner.parse_js_symbols

    def round7_rules(code):
        functions, classes, imports = real(code)
        return functions + [("x", 1)], classes, imports

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(scanner, "parse_js_symbols", round7_rules)
        old = ProjectScanning(root, gitignore=None)
        assert "x" in old.project_map["functions"]
        assert "x" in old.scan_parallel()["functions"]


@pytest.fixture
def js_project(tmp_path):
    root = tmp_path / "web"
    write(root / "package.json", "{}")
    source = root / "lib" / "a.js"
    write(source, "const x = (1 + 2);\nfunction real() {\n  return x;\n}\n")
    # A file just written falls in the "may be rewritten within the same second" window, so the cache always
    # re-parses it; only with its mtime set an hour back is the cache entry reused
    past = time.time() - 3600
    os.utime(source, (past, past))
    return root


def test_round7_incremental_cache_entries_are_not_reused(js_project):
    _stale_round7_cache(js_project)
    functions = ProjectScanning(js_project, gitignore=None).project_map["functions"]
    assert "real" in functions and "x" not in functions, sorted(functions)


def test_round7_parallel_cache_entries_are_not_reused(js_project):
    _stale_round7_cache(js_project)
    functions = ProjectScanning(js_project, gitignore=None).scan_parallel()["functions"]
    assert "real" in functions and "x" not in functions, sorted(functions)


# ---------- Projects with only build.gradle.kts ----------

def test_kotlin_dsl_with_only_java_sources_is_java(tmp_path):
    for name in ("build.gradle.kts", "settings.gradle.kts", "src/main/java/com/acme/App.java"):
        write(tmp_path / name)
    assert detect_language(tmp_path, gitignore=None) == "java"


@pytest.mark.parametrize("sources", [
    ["app/src/main/java/com/acme/Main.kt"],                      # Android often puts .kt under src/main/java
    ["src/main/kotlin/App.kt", "src/main/java/com/acme/Legacy.java"],  # a mixed project is still Kotlin
    ["build/generated/Gen.java"],                                # build/ at the root is build output, not evidence
    [],
])
def test_kotlin_dsl_otherwise_is_kotlin(tmp_path, sources):
    for name in ["build.gradle.kts", *sources]:
        write(tmp_path / name)
    assert detect_language(tmp_path, gitignore=None) == "kotlin"


PLUGIN_BUILD = "plugins {\n    `kotlin-dsl`\n}\n"


def _layout(root, names):
    """Each item in names is a path or a (path, content) pair; the root always has build.gradle.kts"""
    for item in ["build.gradle.kts", *names]:
        name, text = item if isinstance(item, tuple) else (item, "")
        write(root / name, text)


@pytest.mark.parametrize("names", [
    # Build logic written in Java, Kotlin application code in an included build: .java in build logic does not
    # count, just like .kt
    ["buildSrc/src/main/java/P.java", "app/settings.gradle.kts", "app/src/main/kotlin/App.kt"],
    ["build-logic/settings.gradle.kts", ("build-logic/build.gradle.kts", PLUGIN_BUILD), "build-logic/src/main/java/P.java",
     "app/settings.gradle.kts", "app/src/main/kotlin/App.kt", "app/src/main/kotlin/Svc.kt"],
    # Three Kotlin components plus one Java component, all included builds: any Kotlin application code means Kotlin
    ["a/settings.gradle.kts", "a/src/main/kotlin/A.kt", "b/settings.gradle.kts", "b/src/main/kotlin/B.kt",
     "c/settings.gradle.kts", "c/src/main/kotlin/C.kt", "d/settings.gradle.kts", "d/src/main/java/D.java"],
], ids=["java-buildSrc", "java-build-logic", "mostly-kotlin-components"])
def test_kotlin_application_in_included_builds_stays_kotlin(tmp_path, names):
    _layout(tmp_path, names)
    assert detect_language(tmp_path, gitignore=None) == "kotlin"


@pytest.mark.parametrize("names", [
    # A convention plugin written as a Kotlin class in the root buildSrc
    ["buildSrc/build.gradle.kts", "buildSrc/src/main/kotlin/JavaConventionsPlugin.kt", "src/main/java/App.java"],
    # An included build (build-logic) with its own settings file that applies kotlin-dsl or similar plugins
    ["settings.gradle.kts", "build-logic/settings.gradle.kts", ("build-logic/convention/build.gradle.kts", PLUGIN_BUILD),
     "build-logic/convention/src/main/kotlin/P.kt", "app/src/main/java/com/acme/App.java"],
    ["build-logic/settings.gradle", ("build-logic/build.gradle", "apply plugin: 'java-gradle-plugin'\n"),
     "build-logic/src/main/kotlin/P.kt", "src/main/java/App.java"],
    # Review round 9, F4: buildSrc at any depth is build logic (every build can have its own buildSrc; only the
    # root one used to be excluded)
    ["lib/buildSrc/X.kt", "src/main/java/App.java"],
])
def test_gradle_build_logic_kotlin_does_not_hide_java_sources(tmp_path, names):
    _layout(tmp_path, names)
    assert detect_language(tmp_path, gitignore=None) == "java"


@pytest.mark.parametrize("names", [
    # Composite build: all Java application code lives in included builds (each with its own settings file)
    ["settings.gradle.kts", "server/settings.gradle.kts", "server/src/main/java/com/acme/App.java"],
    ["settings.gradle.kts", "build-logic/settings.gradle.kts", ("build-logic/build.gradle.kts", PLUGIN_BUILD),
     "build-logic/src/main/kotlin/P.kt", "user-feature/settings.gradle.kts", "user-feature/src/main/java/com/acme/User.java"],
])
def test_java_sources_in_included_builds_still_count(tmp_path, names):
    _layout(tmp_path, names)
    assert detect_language(tmp_path, gitignore=None) == "java"


@pytest.mark.parametrize("names", [
    ["buildSrc/src/main/kotlin/X.kt", "src/main/kotlin/App.kt"],          # a Kotlin application with its own buildSrc
    ["lib/buildSrc-tools/X.kt", "src/main/java/App.java"],                # a directory not named buildSrc counts as usual
    ["tools/settings.txt", "tools/src/main/kotlin/T.kt", "src/main/java/App.java"],  # not settings.gradle
])
def test_other_kotlin_sources_still_count(tmp_path, names):
    for name in ["build.gradle.kts", *names]:
        write(tmp_path / name)
    assert detect_language(tmp_path, gitignore=None) == "kotlin"


def test_java_project_with_kotlin_dsl_is_checked_as_java(tmp_path):
    write(tmp_path / "build.gradle.kts")
    write(tmp_path / "src" / "main" / "java" / "App.java",
          "public class App {\n    public void run() {}\n}\n" + "// line\n" * 600)
    guard = Headrace(str(tmp_path))
    assert guard.language == "java"
    assert [f["path"] for f in guard.scan_project()["files"]] == ["src/main/java/App.java"]
    result = guard.check_file("src/main/java/App.java")
    assert any(v.type == "size" for v in result.violations), result.violations


# ---------- Report level column, list separator, violations without a location ----------

def _two_broken(project):  # noqa: F811  (the fixture)
    write(project / "pkg" / "a.py", "def a(:\n")
    write(project / "pkg" / "b.py", "def b(:\n")


def test_markdown_check_table_uses_severity_names(project, monkeypatch, capsys):  # noqa: F811  (the fixture)
    write(project / "pkg" / "__main__.py", "def BadName():\n    return 1\n")
    code, out = run(["check", "pkg/__main__.py", "--format", "markdown"], monkeypatch, capsys, project)
    rows = [line for line in out.splitlines() if line.startswith("| naming |")]
    assert len(rows) == 1 and rows[0].startswith("| naming | warning | "), out


def test_html_report_uses_severity_names(project, monkeypatch, capsys):  # noqa: F811  (the fixture)
    _two_broken(project)
    code, out = run(["report", "--format", "html"], monkeypatch, capsys, project)
    assert out.count('<td class="error">error</td>') == 2, out


def test_report_verdict_lists_blocked_files_separated_by_commas(project, monkeypatch, capsys):  # noqa: F811  (the fixture)
    _two_broken(project)
    code, out = run(["report"], monkeypatch, capsys, project)
    assert "- **Verdict**: ❌ 2 files do not pass: pkg/a.py, pkg/b.py" in out.splitlines(), out


def test_violation_without_location_has_one_space(project, monkeypatch, capsys):  # noqa: F811  (the fixture)
    write(project / "pkg" / "__main__.py", "x = 1\n" * over("python"))
    code, out = run(["check", "pkg/__main__.py"], monkeypatch, capsys, project)
    assert f"⚠️ [size] file exceeds {limit('python')} lines ({over('python')} lines)" in [
        line.strip() for line in out.splitlines()], out


@pytest.mark.parametrize("code", ["export default class extends Base {}\n",
                                  "const Foo = class extends Base {};\n",
                                  "module.exports = class implements Shape {};\n"])
def test_anonymous_class_is_not_named_after_keyword(code):
    _functions, classes, _imports = scanner.parse_js_symbols(code)
    assert classes == [], classes
    assert js_symbols(code)[1] == [], js_symbols(code)


@pytest.mark.parametrize("name", ["Shape", "extendsBase", "implements_", "extendsé"])
def test_named_class_still_recognised(name):
    _functions, classes, _imports = scanner.parse_js_symbols(f"export default class {name} extends Base {{}}\n")
    assert [found for found, _line in classes] == [name]
