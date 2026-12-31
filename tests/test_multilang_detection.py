"""Detecting the languages of a multi-language repository (design item 24, cluster C1, section 3).

detect_languages keeps today's primary (detect_language: the root markers, then the fallbacks), computed exactly as
today outside any budget; a budgeted breadth-first walk over levels 0-5 then finds the candidate directories of the
other languages, and a candidate confirms its language only when the language's root predicate holds there (at=D)
and a budgeted search below it finds a source file of the family. Only where today's rule would end in the Python
default does the confirmed language with the most source files win (step 4).

Design tests 2-14, in TDD order. Fixtures are small synthetic tmp_path trees.
"""
from pathlib import Path

import pytest

from headrace.detected_languages import (DETECTION_STOPPED_EARLY, BudgetSpent, DetectedLanguages, WalkBudget,
                                       detect_languages)
from headrace.detection import _source_file_within, detect_language
from headrace.gitignore import GitignoreIndex
from headrace.source_walk import walk_source_files


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _detect(root: Path, **kwargs) -> DetectedLanguages:
    return detect_languages(root, gitignore=GitignoreIndex(root), **kwargs)


GO_MOD = "module example.com/x\n\ngo 1.22\n"
PY_ROOT = {"pyproject.toml": "[project]\nname = 'x'\n", "app/main.py": "print(1)\n"}
TS_ROOT = {"package.json": "{}", "tsconfig.json": "{}", "src/index.ts": "export const a = 1;\n"}


# ---------- 2. a Go root ----------

def test_a_go_root_is_go_alone(tmp_path):
    found = _detect(_write(tmp_path, {"go.mod": GO_MOD, "main.go": "package main\n"}))
    assert found == DetectedLanguages(primary="go", languages=("go",), markers={"go": "."},
                                      file_counts={"go": 1}, truncated=False)
    assert detect_language(tmp_path, gitignore=None) == "go"


# ---------- 3. a Python root with a Go module below ----------

def test_a_python_root_with_a_go_module_below_gives_python_and_go(tmp_path):
    root = _write(tmp_path, {**PY_ROOT, "services/api/go.mod": GO_MOD, "services/api/cmd/main.go": "package main\n"})
    found = _detect(root)
    assert found.primary == "python"
    assert found.languages == ("python", "go")
    assert found.markers == {"python": ".", "go": "services/api"}
    assert found.file_counts == {"python": 1, "go": 1}
    assert not found.truncated


# ---------- 4. a TypeScript root with a Go module below ----------

def test_a_typescript_root_with_a_go_module_below_stays_typescript_primary(tmp_path):
    files = {**TS_ROOT, "pkg/x/go.mod": GO_MOD}
    files.update({f"pkg/x/f{i}.go": "package x\n" for i in range(5)})
    found = _detect(_write(tmp_path, files))
    assert found.primary == "typescript"
    assert found.languages == ("typescript", "go")
    assert found.markers["go"] == "pkg/x"
    assert detect_language(tmp_path, gitignore=None) == "typescript"


# ---------- 5. characterisation pin: every detect_language fixture keeps its primary and its set of one ----------

# One fixture per DETECTION_ORDER entry and per fallback, and the shapes whose sub-directory markers have no source
# of their family below them (H4): each passes on today's code for the primary, and its set is the primary alone
SINGLE = [
    ({"setup.py": "", "a.py": ""}, "python"),
    ({"requirements.txt": "", "docs/examples/go.mod": GO_MOD}, "python"),
    ({"App.csproj": "<Project/>", "A.cs": "", "package.json": "{}"}, "csharp"),
    ({"Package.swift": "", "Sources/A/a.swift": "", "package.json": "{}"}, "swift"),
    ({"CMakeLists.txt": "", "src/a.cc": "", "go.mod": GO_MOD}, "cpp"),
    ({"composer.json": '{"autoload": {"psr-4": {}}}', "src/A.php": "", "package.json": "{}"}, "php"),
    ({"package.json": "{}", "index.js": ""}, "javascript"),
    ({"package.json": "{}", "tsconfig.json": "{}", "a.ts": "", "tools/Cargo.toml": ""}, "typescript"),
    ({"go.mod": GO_MOD, "a.go": "", "web/package.json": "{}", "web/a.ts": ""}, "go"),
    ({"go.work": "go 1.22\n", "api/go.mod": GO_MOD, "api/a.go": ""}, "go"),
    ({"build.gradle.kts": "", "src/main/kotlin/A.kt": ""}, "kotlin"),
    ({"build.gradle.kts": "", "src/main/java/A.java": ""}, "java"),
    ({"pom.xml": "", "src/main/java/A.java": "", "sub/pom.xml": "", "sub/src/main/java/B.java": ""}, "java"),
    ({"Cargo.toml": "", "src/lib.rs": "", "fuzz/Cargo.toml": "", "fuzz/src/a.rs": ""}, "rust"),
    ({"composer.json": "{}", "a.php": ""}, "php"),
    ({"Makefile": "", "src/a.cc": ""}, "cpp"),
    ({"tsconfig.json": "{}", "a.ts": ""}, "typescript"),
    ({"a.cpp": ""}, "cpp"),
    ({"src/App/App.csproj": "<Project/>", "src/App/A.cs": ""}, "csharp"),
    ({"ios/Package.swift": "", "ios/Sources/A/a.swift": ""}, "swift"),
    ({"src/Makefile": "", "src/a.cc": ""}, "cpp"),
    ({"a.py": "", "support/build.gradle": "", "support/README.md": ""}, "python"),
    ({}, "python"),
]


@pytest.mark.parametrize("files, expected", SINGLE, ids=[f"{i}-{e}" for i, (_, e) in enumerate(SINGLE)])
def test_characterisation_every_single_language_fixture_keeps_its_primary_and_its_set(tmp_path, files, expected):
    root = _write(tmp_path, files)
    assert detect_language(root, gitignore=None) == expected
    assert detect_language(root, gitignore=GitignoreIndex(root)) == expected
    found = _detect(root)
    assert found.primary == expected
    assert found.languages == (expected,)
    assert not found.truncated


# ---------- 6. markers that confirm nothing ----------

@pytest.mark.parametrize("files", [
    {"native/CMakeLists.txt": "", "native/a.c": "", "native/a.h": ""},
    {"native/Makefile": "", "native/a.cc": ""},
    {"native/BUILD": "", "native/a.cc": ""},
    {"native/BUILD.bazel": "", "native/sub/a.cc": ""},
])
def test_a_sub_directory_build_file_without_a_source_or_a_generic_one_confirms_nothing(tmp_path, files):
    found = _detect(_write(tmp_path, {**PY_ROOT, **files}))
    assert found.languages == ("python",)


# ---------- 7. the fmt shape ----------

def test_the_fmt_shape_is_cpp_alone(tmp_path):
    files = {"CMakeLists.txt": "", "src/format.cc": "", "include/fmt/core.h": "", "test/a-test.cc": "",
             "support/build.gradle": "apply plugin: 'com.android.library'\n", "support/AndroidManifest.xml": "",
             "support/python/mkdocstrings_handlers/cxx/__init__.py": "", "doc/conf.py": ""}
    found = _detect(_write(tmp_path, files))
    assert found.primary == "cpp"
    assert found.languages == ("cpp",)


# ---------- 7a. H1: a source 8 levels below its marker confirms it ----------

def test_a_gradle_sub_project_whose_only_source_lies_deep_below_confirms_kotlin(tmp_path):
    files = {**PY_ROOT, "app/build.gradle.kts": "", "app/src/main/kotlin/com/example/a/b/X.kt": "class X\n"}
    found = _detect(_write(tmp_path, files))
    assert found.languages == ("python", "kotlin")
    assert found.markers["kotlin"] == "app"
    assert found.file_counts.get("jvm", 0) == 0     # the walk stops at level 5; the search below the marker does not


# ---------- 8. a C++-only Package.swift ----------

def test_a_package_swift_of_cpp_sources_alone_confirms_no_swift(tmp_path):
    files = {**PY_ROOT, "lib/Package.swift": "", "lib/src/a.cpp": "", "lib/include/a.h": ""}
    assert _detect(_write(tmp_path, files)).languages == ("python",)


def test_a_package_swift_of_cpp_sources_beside_a_cmakelists_confirms_cpp_alone(tmp_path):
    files = {**PY_ROOT, "lib/Package.swift": "", "lib/CMakeLists.txt": "", "lib/src/a.cpp": ""}
    found = _detect(_write(tmp_path, files))
    assert found.languages == ("python", "cpp")
    assert found.markers["cpp"] == "lib"


# ---------- 9. one JVM name ----------

def test_a_maven_java_sub_project_is_named_java(tmp_path):
    files = {**PY_ROOT, "java/pom.xml": "", "java/src/main/java/org/a/A.java": "class A {}\n"}
    found = _detect(_write(tmp_path, files))
    assert found.languages == ("python", "java")
    assert found.markers == {"python": ".", "java": "java"}


def test_java_and_kotlin_sub_projects_give_one_jvm_name(tmp_path):
    files = {**PY_ROOT, "a/pom.xml": "", "a/src/main/java/A.java": "class A {}\n",
             "b/build.gradle.kts": "", "b/src/main/kotlin/B.kt": "class B\n"}
    found = _detect(_write(tmp_path, files))
    assert found.languages in (("python", "kotlin"), ("python", "java"))
    assert len(found.markers) == 2


def test_a_gradle_sub_project_of_java_and_kotlin_is_named_kotlin(tmp_path):
    files = {**PY_ROOT, "app/build.gradle.kts": "", "app/src/main/java/A.java": "class A {}\n",
             "app/src/main/kotlin/B.kt": "class B\n"}
    assert _detect(_write(tmp_path, files)).languages == ("python", "kotlin")


def test_a_jvm_primary_keeps_its_name_beside_jvm_sub_projects(tmp_path):
    files = {"build.gradle.kts": "", "src/main/kotlin/A.kt": "", "lib/pom.xml": "", "lib/src/main/java/B.java": ""}
    assert _detect(_write(tmp_path, files)).languages == ("kotlin",)


# ---------- 10. markers the walk does not see ----------

def test_a_marker_at_level_five_is_seen_and_one_at_level_six_is_not(tmp_path):
    seen = _write(tmp_path / "seen", {**PY_ROOT, "a/b/c/d/e/go.mod": GO_MOD, "a/b/c/d/e/x.go": ""})
    unseen = _write(tmp_path / "unseen", {**PY_ROOT, "a/b/c/d/e/f/go.mod": GO_MOD, "a/b/c/d/e/f/x.go": ""})
    assert _detect(seen).languages == ("python", "go")
    assert _detect(unseen).languages == ("python",)


def test_a_file_named_like_an_xcode_project_makes_no_swift_candidate_in_the_walk(tmp_path):
    """An Xcode project is a directory: in the walk of the other languages a FILE named App.xcodeproj makes no Swift
    candidate (main's behaviour, kept by the walk's one marker function; the fifth look's o5-12). Seen through the
    candidate limit: more such files than CANDIDATE_LIMIT, with a .swift file in the project, would stop detection
    early as if Swift had run out of candidates"""
    from headrace.detected_languages import CANDIDATE_LIMIT
    files = {**PY_ROOT, "tools/x.swift": "func a() {}\n"}
    files.update({f"m{i:02d}/App.xcodeproj": "not a directory\n" for i in range(CANDIDATE_LIMIT + 1)})
    found = _detect(_write(tmp_path, files))
    assert found.languages == ("python",), found
    assert not found.truncated, found


def test_a_marker_in_a_gitignored_directory_is_not_seen(tmp_path):
    root = _write(tmp_path, {**PY_ROOT, ".gitignore": "tools/\n", "tools/go.mod": GO_MOD, "tools/x.go": ""})
    assert _detect(root).languages == ("python",)
    assert detect_languages(root, gitignore=None).languages == ("python", "go")


def test_a_source_the_gitignore_files_ignore_confirms_nothing(tmp_path):
    root = _write(tmp_path, {**PY_ROOT, "tools/.gitignore": "*.go\n", "tools/go.mod": GO_MOD, "tools/x.go": ""})
    assert _detect(root).languages == ("python",)


@pytest.mark.parametrize("skipped", ["node_modules/pkg", "site-packages/pkg", ".hidden", "web/node_modules/pkg", "lib/__pycache__"])
def test_a_marker_in_a_directory_the_scan_skips_is_not_seen(tmp_path, skipped):
    root = _write(tmp_path, {**PY_ROOT, f"{skipped}/go.mod": GO_MOD, f"{skipped}/x.go": ""})
    assert _detect(root).languages == ("python",)


# ---------- 11. the at and budget keywords ----------

def test_source_file_within_at_a_directory_reports_repository_paths_to_the_gitignore_index(tmp_path):
    # a source beside the candidate (lib/c.go) never confirms it (review L5)
    root = _write(tmp_path, {".gitignore": "svc/gen/\n", "svc/gen/a.go": "", "svc/b.txt": "", "lib/c.go": ""})
    assert not _source_file_within(root, (".go",), None, at="svc", gitignore=GitignoreIndex(root))
    assert _source_file_within(root, (".go",), None, at="svc", gitignore=None)


def test_source_file_within_at_a_directory_does_not_take_its_build_directory_for_the_root_one(tmp_path):
    root = _write(tmp_path, {"svc/build/a.go": "", "x.go": "", "web/readme.txt": ""})
    assert _source_file_within(root, (".go",), None, at="svc", gitignore=None)
    # the source at the root (x.go) is not below web (review L5)
    assert not _source_file_within(root, (".go",), None, at="web", gitignore=None)


def test_source_file_within_without_levels_searches_at_any_depth(tmp_path):
    root = _write(tmp_path, {"svc/" + "/".join("abcdefghij") + "/x.go": "", "y.go": ""})
    assert _source_file_within(root, (".go",), None, at="svc", gitignore=None)
    assert not _source_file_within(root, (".go",), 5, at="svc", gitignore=None)


def test_source_file_within_spends_the_budget(tmp_path):
    root = _write(tmp_path, {"x.go": "", **{f"svc/d{i}/n.txt": "" for i in range(20)}})
    with pytest.raises(BudgetSpent):
        _source_file_within(root, (".go",), None, at="svc", gitignore=None, budget=WalkBudget(30))
    assert not _source_file_within(root, (".go",), None, at="svc", gitignore=None, budget=WalkBudget(100))


def test_the_kotlin_source_directory_predicate_reads_below_the_candidate(tmp_path):
    root = _write(tmp_path, {**PY_ROOT, "mod/src/main/kotlin/A.kt": "class A\n"})
    found = _detect(root)
    assert found.languages == ("python", "kotlin")
    assert found.markers["kotlin"] == "mod"


def test_walk_source_files_from_a_start_directory_with_a_budget(tmp_path):
    root = _write(tmp_path, {"a/x.go": "", "a/b/y.go": "", "c/z.go": "", ".gitignore": "a/b/\n"})
    assert walk_source_files(root, (".go",), start="a", gitignore=None) == ["a/b/y.go", "a/x.go"]
    assert walk_source_files(root, (".go",), start="a", gitignore=GitignoreIndex(root)) == ["a/x.go"]
    with pytest.raises(BudgetSpent):
        walk_source_files(root, (".go",), start="a", gitignore=None, budget=WalkBudget(2))
    assert walk_source_files(root, (".go",), start="a", gitignore=None, budget=WalkBudget(3)) == ["a/b/y.go", "a/x.go"]


# ---------- 12. step 4: the confirmed language with the most source files ----------

def test_without_a_marker_the_confirmed_language_with_more_files_than_python_is_primary(tmp_path):
    files = {"tools/gen.py": "", "svc/go.mod": GO_MOD, "svc/a.go": "", "svc/b.go": ""}
    found = _detect(_write(tmp_path, files))
    assert found.primary == "go"
    assert found.languages == ("go",)
    assert found.markers == {"go": "svc"}
    assert detect_language(tmp_path, gitignore=None) == "go"


def test_without_a_marker_more_python_files_keep_python_primary(tmp_path):
    files = {"a.py": "", "b.py": "", "svc/go.mod": GO_MOD, "svc/a.go": ""}
    found = _detect(_write(tmp_path, files))
    assert found.primary == "python"
    assert found.languages == ("python", "go")
    assert detect_language(tmp_path, gitignore=None) == "python"


def test_step_four_compares_with_python_only(tmp_path):
    files = {f"web/f{i}.ts": "" for i in range(9)}
    files.update({"svc/go.mod": GO_MOD, "svc/a.go": ""})
    assert _detect(_write(tmp_path, files)).primary == "go"


def test_step_four_ties_go_by_the_detection_order(tmp_path):
    files = {"r/Cargo.toml": "", "r/src/a.rs": "", "g/go.mod": GO_MOD, "g/a.go": ""}
    found = _detect(_write(tmp_path, files))
    assert found.primary == "go"
    assert found.languages == ("go", "rust")


def test_a_root_marker_wins_over_more_files_below(tmp_path):
    files = {"requirements.txt": "", "svc/go.mod": GO_MOD, "svc/a.go": "", "svc/b.go": ""}
    assert _detect(_write(tmp_path, files)).primary == "python"


def test_confirmed_languages_follow_the_detection_order(tmp_path):
    files = {"r/Cargo.toml": "", "r/src/a.rs": "", "g/go.mod": GO_MOD, "g/a.go": "", "a/b/c/App.csproj": "<Project/>",
             "a/b/c/A.cs": "", "p/composer.json": "{}", "p/A.php": "", "a.py": "", "b.py": ""}
    assert _detect(_write(tmp_path, files)).languages == ("python", "csharp", "php", "go", "rust")


# ---------- 13. the budget ----------

def test_the_search_below_a_candidate_stops_at_the_budget(tmp_path):
    files = {**PY_ROOT, "svc/go.mod": GO_MOD}
    files.update({f"svc/a/b/c/d/e/f/n{i}.txt": "" for i in range(300)})
    files["svc/a/b/c/d/e/f/zz/x.go"] = ""
    root = _write(tmp_path, files)
    assert _detect(root).languages == ("python", "go")
    found = _detect(root, budget=200)
    assert found.languages == ("python",)
    assert found.truncated


def test_the_walk_spends_the_budget_and_stops_the_phase(tmp_path):
    files = {**PY_ROOT, "svc/go.mod": GO_MOD, "svc/a.go": ""}
    files.update({f"docs/n{i}.txt": "" for i in range(300)})
    root = _write(tmp_path, files)
    assert _detect(root, budget=1000).languages == ("python", "go")
    found = _detect(root, budget=100)
    assert found.languages == ("python",)
    assert found.truncated
    assert found.warnings() == [DETECTION_STOPPED_EARLY]


def test_a_kotlin_marker_root_with_more_entries_than_the_budget_keeps_today_s_primary(tmp_path):
    files = {"build.gradle.kts": "", "src/main/java/org/A.java": "class A {}\n"}
    files.update({f"docs/d{i}/n.txt": "" for i in range(300)})
    root = _write(tmp_path, files)
    found = _detect(root, budget=100)
    assert found.primary == "java" == detect_language(root, gitignore=None)
    assert found.languages == ("java",)


# ---------- 14. M2: the candidate cap ----------

def test_thirty_two_failing_candidates_of_a_family_with_sources_set_truncated(tmp_path):
    files = {**PY_ROOT, "tools/x.rs": ""}
    files.update({f"c{i:02d}/Cargo.toml": "" for i in range(33)})
    found = _detect(_write(tmp_path, files))
    assert found.languages == ("python",)
    assert found.truncated
    assert found.warnings() == [DETECTION_STOPPED_EARLY]
    assert DETECTION_STOPPED_EARLY == (
        "language detection stopped early (50000 directory entries, or 32 candidate directories for one language); "
        "name the project languages with language, --language or HEADRACE_LANGUAGE to scan the others")


def test_thirty_two_failing_candidates_are_evaluated_and_the_next_is_not(tmp_path):
    files = {**PY_ROOT}
    files.update({f"c{i:02d}/Cargo.toml": "" for i in range(33)})
    files["c32/src/lib.rs"] = ""
    found = _detect(_write(tmp_path, files))
    assert found.languages == ("python",)
    assert found.truncated
    files.pop("c32/src/lib.rs")
    files["c31/src/lib.rs"] = ""
    assert _detect(_write(tmp_path / "b", files)).languages == ("python", "rust")


def test_forty_src_directories_without_a_jvm_file_give_no_warning(tmp_path):
    files = {**PY_ROOT}
    files.update({f"p{i:02d}/src/a.py": "" for i in range(40)})
    found = _detect(_write(tmp_path, files))
    assert found.languages == ("python",)
    assert not found.truncated
    assert found.warnings() == []
