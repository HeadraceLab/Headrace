"""R language tables, detection and scan scope (design sections 0.2, 2 and 5; tests 16-20 of section 14, cluster B).

- 16: the suffix tables (R_SOURCE_SUFFIXES, R_DOCUMENT_SUFFIXES, R_SUFFIXES, EXTENSION_MAP["r"]), LANGUAGE_NAMES,
  normalize_languages("r"), the --language help, is_r_document and family_marker_suffixes;
- 17: _r_markers (a root DESCRIPTION, renv.lock, _targets.R or *.Rproj with an .R/.r within three levels) after the
  Composer autoload entry and before package.json, the step-4 fallback (an .R/.r within two levels of a marker-less
  root) that never overrides a confirmed family;
- 18: the characterisation pin over every detection fixture of the multi-language milestone;
- 19: the R candidates below the root (arrow gives ("cpp", "r")); a documents-only directory confirms nothing;
- 20: R_OUTPUT_DIRS, packrat.lock and the configuration names.

Each docstring names the mutant the test catches.
"""
import argparse
from pathlib import Path

import pytest

from headrace import cli, detection, masking_r
from headrace.detected_languages import DetectedLanguages, detect_languages
from headrace.gitignore import GitignoreIndex
from headrace.languages import (EXTENSION_MAP, LANGUAGE_NAMES, R_DOCUMENT_SUFFIXES, R_SOURCE_SUFFIXES, R_SUFFIXES,
                              family_marker_suffixes, family_suffixes, is_r_document, language_family,
                              normalize_languages, scan_extensions)
from headrace.utils import DETECTION_ORDER, detect_language


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _detect(root: Path, **kwargs) -> DetectedLanguages:
    return detect_languages(root, gitignore=GitignoreIndex(root), **kwargs)


# ---------- 16. the tables ----------

def test_the_r_suffixes_as_written():
    """Decision 1: .R, .r, .Rmd, .rmd, .qmd, compared as written. Mutant: a suffix missing or .RMD added"""
    assert R_SOURCE_SUFFIXES == (".R", ".r")
    assert R_DOCUMENT_SUFFIXES == (".Rmd", ".rmd", ".qmd")
    assert R_SUFFIXES == R_SOURCE_SUFFIXES + R_DOCUMENT_SUFFIXES
    assert EXTENSION_MAP["r"] == set(R_SUFFIXES)
    assert language_family("r") == "r" and family_suffixes("r") == set(R_SUFFIXES)
    assert set(R_SUFFIXES) <= scan_extensions("r") and ".RMD" not in scan_extensions("r")


def test_r_is_a_language_name_the_user_can_give():
    """Mutant: r is missing from LANGUAGE_NAMES (normalize_languages then raises)"""
    assert LANGUAGE_NAMES[-1] == "r" and LANGUAGE_NAMES[:-1] == (
        "python", "javascript", "typescript", "go", "java", "kotlin", "rust", "php", "csharp", "swift", "cpp")
    assert normalize_languages("r") == ("r",)
    assert normalize_languages("R, python") == ("r", "python")
    assert normalize_languages(["cpp", "r"]) == ("cpp", "r")


def test_the_language_help_lists_r():
    """M14: the --language help of check and report reads LANGUAGE_NAMES. Mutant: the help is written by hand"""
    for command in ("check", "report"):
        sub = next(a for a in cli.create_parser()._actions if isinstance(a, argparse._SubParsersAction))
        option = next(a for a in sub.choices[command]._actions if "--language" in a.option_strings)
        assert option.help.split(":", 1)[1].replace(",", " ").split()[-1] == "r"
        assert "r" in option.choices
    assert cli.create_parser().parse_args(["check", ".", "--language", "r"]).language == "r"


@pytest.mark.parametrize("path, expected", [
    ("a.Rmd", True), ("a.rmd", True), ("a.qmd", True), ("A.RMD", True), ("x/y.QMD", True), ("a.R", False),
    ("a.r", False), ("Rmd", False), ("a.Rmd.R", False), ("a.py", False), ("", False),
])
def test_is_r_document_is_case_insensitive_over_the_document_suffixes(path, expected):
    """One rule, defined in languages and read through masking_r. Mutant: .qmd missing, or a case-sensitive
    comparison"""
    assert is_r_document(path) is expected
    assert masking_r.is_r_document(path) is expected


def test_is_r_document_has_one_definition():
    """masking_r and source_masking offer the languages function itself (ruling F2 of the self-compliance work)"""
    from headrace import languages, source_masking
    assert masking_r.is_r_document is languages.is_r_document
    assert source_masking.is_r_document is languages.is_r_document


def test_family_marker_suffixes_are_the_r_scripts_alone_for_r():
    """M8: a document confirms and counts nothing. Mutant: the documents count, or another family changes"""
    assert family_marker_suffixes("r") == {".R", ".r"}
    for family in ("python", "js", "go", "jvm", "rust", "php", "csharp", "swift", "cpp"):
        assert family_marker_suffixes(family) == family_suffixes(family)


# ---------- 17. the markers and the fallback ----------

CSPROJ_SLNX = '<Solution>\n  <Project Path="src/App/App.csproj" />\n</Solution>\n'
AUTOLOAD = '{"name": "acme/app", "autoload": {"psr-4": {"App\\\\": "app/"}}}'
GO_MOD = "module example.com/x\n\ngo 1.22\n"


@pytest.mark.parametrize("marker", ["DESCRIPTION", "renv.lock", "_targets.R", "proj.Rproj", "Proj.rproj"])
def test_a_root_marker_with_an_r_script_within_three_levels_is_r(tmp_path, marker):
    """Decision 2. Mutant: a marker missing, or the script searched within two levels"""
    assert detect_language(_write(tmp_path / "a", {marker: "", "R/a.R": "f <- function() 1\n"}), gitignore=None) == "r"
    assert detect_language(_write(tmp_path / "b", {marker: "", "a/b/c/x.r": ""}), gitignore=None) == "r"
    assert detect_language(_write(tmp_path / "c", {marker: "", "a/b/c/d/x.R": ""}), gitignore=None) == \
        ("r" if marker == "_targets.R" else "python")


def test_a_marker_without_a_script_or_with_documents_only_is_no_marker(tmp_path):
    """M8: a document confirms nothing. A DESCRIPTION directory marks R by its name as a DESCRIPTION file does (the
    lead's ruling E1 of 2026-12-18, line R-C), with an R script within three levels. Mutant: documents count"""
    assert detect_language(_write(tmp_path / "a", {"DESCRIPTION": ""}), gitignore=None) == "python"
    assert detect_language(_write(tmp_path / "b", {"DESCRIPTION": "", "vignettes/a.Rmd": "", "x.qmd": ""}),
                           gitignore=None) == "python"
    assert detect_language(_write(tmp_path / "c", {"DESCRIPTION/x": "", "a/b/c/x.R": ""}), gitignore=None) == "r"


def test_r_comes_after_the_composer_autoload_entry_and_before_package_json(tmp_path):
    """The shiny shape (DESCRIPTION beside package.json and tsconfig.json) is R; the Python markers and a Composer
    autoload table come first. Mutant: R after package.json, or before the Composer entry"""
    shiny = {"DESCRIPTION": "Package: shiny\n", "R/app.R": "", "package.json": "{}", "tsconfig.json": "{}",
             "srcts/a.ts": ""}
    assert detect_language(_write(tmp_path / "shiny", shiny), gitignore=None) == "r"
    assert _detect(tmp_path / "shiny").languages == ("r",)
    for marker in ("pyproject.toml", "setup.py", "requirements.txt"):
        assert detect_language(_write(tmp_path / marker, {"DESCRIPTION": "", "R/a.R": "", marker: ""}),
                               gitignore=None) == "python"
    assert detect_language(_write(tmp_path / "php", {"DESCRIPTION": "", "R/a.R": "", "composer.json": AUTOLOAD}),
                           gitignore=None) == "php"
    for other, expected in (("go.mod", "r"), ("Cargo.toml", "r"), ("pom.xml", "r"), ("build.gradle.kts", "r"),
                            ("App.csproj", "csharp"), ("Package.swift", "swift")):
        files = {"DESCRIPTION": "", "R/a.R": "", other: ""}
        if other == "App.csproj":
            files["A.cs"] = ""
        if other == "Package.swift":
            files["Sources/A/a.swift"] = ""
        assert detect_language(_write(tmp_path / other, files), gitignore=None) == expected, other


def test_the_order_puts_r_between_the_composer_entry_and_package_json():
    """R's strong markers are tried after PHP's composer.json entry and before package.json, its weak ones (renv.lock,
    *.Rproj) after every other family's code manifest (decisions Addendum 12, rework R2). Mutant: r after javascript
    in DETECTION_ORDER (a Shiny package with a package.json detected as JavaScript)"""
    assert [language for language, _ in DETECTION_ORDER] == [
        "python", "csharp", "swift", "cpp", "php", "r", "javascript", "go", "kotlin", "java", "rust", "php", "r",
        "cpp"]


def test_the_docstring_names_r_in_the_order():
    """detect_language's docstring names the R entry and the step-four count in their place. Mutant: the R clause
    left out of the docstring"""
    doc = " ".join(detection.__doc__.split())
    assert ("PHP (a composer.json with an autoload or autoload-dev table), R (a DESCRIPTION or _targets.R file in the "
            "root with an .R or .r file within three directory levels), JavaScript (TypeScript when tsconfig.json is "
            "also present)") in doc
    assert "PHP (any other composer.json), R again (a renv.lock or *.Rproj file) and C++ again" in doc
    assert ("R when the .R and .r files within two directory levels of the root are at least as many as the Python "
            "files there") in doc


def test_the_step_four_fallback_takes_the_numbered_script_shape(tmp_path):
    """The mouse_aging shape: no marker, scripts one level down, a Python helper two levels down. Mutant: the
    fallback is missing (Python), or it reads three levels"""
    mouse = {"README.md": "", "analysis_scripts/01_prelim.R": "x <- 1\n", "analysis_scripts/02_cluster.R": "",
             "analysis_scripts/functions/run_umap.py": "", "analysis_scripts/functions/helpers.R": ""}
    root = _write(tmp_path / "mouse", mouse)
    assert detect_language(root, gitignore=None) == "r"
    found = _detect(root)
    assert found.primary == "r" and found.languages == ("r",) and found.markers == {"r": "."}
    assert found.file_counts == {"python": 1, "r": 3}
    deep = _write(tmp_path / "deep", {"README.md": "", "a/b/c/x.R": ""})
    assert detect_language(deep, gitignore=None) == "python"
    two = _write(tmp_path / "two", {"README.md": "", "a/b/x.r": ""})
    assert detect_language(two, gitignore=None) == "r"


def test_the_fallback_never_overrides_a_confirmed_family(tmp_path):
    """A Go module below with scripts/plot.R stays Go; the BenchmarkDotNet shape (a solution naming a .csproj,
    BuildPlots.R three levels down) stays C#. Mutant: the fallback runs before step 4 or over a marker"""
    go = _write(tmp_path / "go", {"svc/go.mod": GO_MOD, "svc/a.go": "package a\n", "scripts/plot.R": "plot(1)\n"})
    assert detect_language(go, gitignore=None) == "go"
    assert _detect(go).languages == ("go",)
    bench = _write(tmp_path / "bench", {"App.slnx": CSPROJ_SLNX, "src/App/App.csproj": "<Project/>",
                                        "src/App/A.cs": "", "src/App/Templates/BuildPlots.R": ""})
    assert detect_language(bench, gitignore=None) == "csharp"
    assert _detect(bench).languages == ("csharp",)


def test_the_fallback_reads_no_ignored_or_skipped_script(tmp_path):
    """Mutant: the fallback ignores .gitignore or enters node_modules"""
    root = _write(tmp_path, {".gitignore": "out/\n", "out/x.R": "", "node_modules/p/y.R": "", "a.py": ""})
    assert detect_language(root, gitignore=GitignoreIndex(root)) == "python"
    assert detect_language(root, gitignore=None) == "python"
    _write(root, {"keep/z.R": ""})
    assert detect_language(root, gitignore=GitignoreIndex(root)) == "r"


# ---------- rework Y1: the step-4 fallback counts (decisions, Addendum 6 ruling (3)) ----------

def test_the_fallback_needs_as_many_r_files_as_python_files_within_two_levels(tmp_path):
    """A marker-less tree of 20 Python files and one scripts/plot.R detects what it detected before R existed
    (Python, and nothing else); three .R scripts and two .py files, or equal counts, detect r. Mutants: the count
    comparison left out (one .R gives r), > for >= (equal counts give python), the Python count left out"""
    many = {f"pkg/m{i}.py": "" for i in range(20)}
    many["scripts/plot.R"] = "plot(1)\n"
    root = _write(tmp_path / "many", many)
    assert detect_language(root, gitignore=None) == "python"
    found = _detect(root)
    assert found.primary == "python" and found.languages == ("python",) and found.markers == {"python": "."}
    more = _write(tmp_path / "more", {"a.R": "", "s/b.R": "", "s/t/c.r": "", "x.py": "", "s/y.py": ""})
    assert detect_language(more, gitignore=None) == "r"
    found = _detect(more)
    assert found.primary == "r" and found.languages == ("r",) and found.markers == {"r": "."}
    equal = _write(tmp_path / "equal", {"s/a.R": "", "s/b.R": "", "x.py": "", "s/t/y.py": ""})
    assert detect_language(equal, gitignore=None) == "r"
    assert _detect(equal).languages == ("r",)


def test_the_fallback_counts_only_the_files_within_two_levels(tmp_path):
    """R files deeper than two levels do not count, and neither do Python files there. Mutants: the counts over
    levels 0-5 (the deep R files win, or the deep Python files outnumber the R files), three levels for two"""
    deep_r = {"x.py": "", "y.py": "", "s/a.R": "", "a/b/c/d.R": "", "a/b/c/e.R": "", "a/b/c/f.R": ""}
    assert detect_language(_write(tmp_path / "deep_r", deep_r), gitignore=None) == "python"
    deep_py = {"s/a.R": "", "b.R": "", "x.py": "", "a/b/c/d.py": "", "a/b/c/e.py": "", "a/b/c/f.py": ""}
    root = _write(tmp_path / "deep_py", deep_py)
    assert detect_language(root, gitignore=None) == "r"
    assert _detect(root).file_counts == {"python": 4, "r": 2}


# ---------- 18. the characterisation pin over every detection fixture ----------

def _multilang_single():
    import importlib.util
    spec = importlib.util.spec_from_file_location("_multilang_detection", Path(__file__).parent / "test_multilang_detection.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.SINGLE


R_SINGLE = [
    ({"DESCRIPTION": "Package: a\n", "NAMESPACE": "", "R/a.R": ""}, "r"),
    ({"renv.lock": "{}", "run.R": ""}, "r"),
    ({"_targets.R": "list()\n", "R/functions.R": ""}, "r"),
    ({"book.Rproj": "", "index.qmd": "", "_common.R": ""}, "r"),
    ({"scripts/01_load.R": "", "scripts/02_plot.R": ""}, "r"),
    ({"DESCRIPTION": "", "R/a.R": "", "package.json": "{}", "tsconfig.json": "{}"}, "r"),
    ({"go.mod": GO_MOD, "a.go": "", "scripts/plot.R": ""}, "go"),
]


@pytest.mark.parametrize("files, expected", R_SINGLE, ids=[f"r{i}-{e}" for i, (_, e) in enumerate(R_SINGLE)])
def test_characterisation_the_r_fixtures(tmp_path, files, expected):
    """Each R fixture gives its language with and without the .gitignore index, as the only language, untruncated.
    Characterisation of B's detection. Mutant: the R entry dropped from DETECTION_ORDER (the r fixtures fall to
    another language)"""
    root = _write(tmp_path, files)
    assert detect_language(root, gitignore=None) == expected
    assert detect_language(root, gitignore=GitignoreIndex(root)) == expected
    found = _detect(root)
    assert found.primary == expected and found.languages == (expected,) and not found.truncated


def test_a_python_root_with_a_description_confirms_r_at_the_root(tmp_path):
    """The root markers come first for the primary; the R marker at the root then confirms r as a second family
    (the multi-language rule for a candidate at "."). Mutant: a root candidate is skipped"""
    found = _detect(_write(tmp_path, {"pyproject.toml": "", "a.py": "", "DESCRIPTION": "", "R/a.R": ""}))
    assert found.primary == "python" and found.languages == ("python", "r") and found.markers["r"] == "."


@pytest.mark.parametrize("files, expected", _multilang_single(), ids=lambda value: value if isinstance(value, str) else "")
def test_characterisation_every_fixture_of_the_multi_language_milestone_keeps_its_primary(tmp_path, files, expected):
    """None of the fixtures holds an R file or marker: each keeps its primary and its set of one with R in the
    order (mutant: the R entry before another marker, or the fallback over a confirmed family)"""
    root = _write(tmp_path, files)
    assert detect_language(root, gitignore=None) == expected
    found = _detect(root)
    assert found.primary == expected and found.languages == (expected,)


# ---------- 19. the candidates below the root ----------

def test_the_r_candidates_are_the_four_markers_after_php():
    """Mutant: a marker missing from the candidate files, or R before PHP among the candidates"""
    from headrace.detected_languages import _CANDIDATES
    names = [language for language, *_ in _CANDIDATES]
    assert names.index("r") == names.index("php") + 1
    language, files, directories, predicate = next(item for item in _CANDIDATES if item[0] == "r")
    assert set(files) == {"DESCRIPTION", "renv.lock", "_targets.R", "*.Rproj"} and directories == ()
    from headrace.detection import _r_markers
    assert predicate is _r_markers


def test_the_arrow_shape_gives_cpp_and_r(tmp_path):
    """arrow: a CMakeLists.txt with C++ sources at the root and an R package under r/ (decision 2). Mutant: no R
    candidate, or the documents counted"""
    files = {"CMakeLists.txt": "", "cpp/src/a.cc": "", "r/DESCRIPTION": "Package: arrow\n", "r/NAMESPACE": "",
             "r/R/arrow.R": "", "r/vignettes/v.Rmd": "", "python/setup.py": "", "python/a.py": ""}
    found = _detect(_write(tmp_path, files))
    assert found.primary == "cpp"
    assert found.languages == ("cpp", "r")
    assert found.markers == {"cpp": ".", "r": "r"}
    assert found.file_counts == {"cpp": 1, "python": 2, "r": 1}


def test_the_arrow_adbc_shape_gives_r_among_its_families(tmp_path):
    """Four packages under r/: one R entry, the shallowest candidate confirms it. Mutant: the candidates per language
    are not tried"""
    files = {"App.csproj": "<Project/>", "A.cs": "", "go/go.mod": GO_MOD, "go/a.go": "package a\n"}
    for name in ("adbcdrivermanager", "adbcflightsql", "adbcpostgresql", "adbcsqlite"):
        files[f"r/{name}/DESCRIPTION"] = f"Package: {name}\n"
        files[f"r/{name}/{name}.Rproj"] = ""
        files[f"r/{name}/R/{name}.R"] = ""
    found = _detect(_write(tmp_path, files))
    assert found.languages == ("csharp", "r", "go")
    assert found.markers["r"] == "r/adbcdrivermanager"


def test_a_documents_only_directory_confirms_nothing(tmp_path):
    """M8: a DESCRIPTION beside .Rmd and .qmd files alone is no candidate hit, and the documents count no file.
    Mutant: family_suffixes used for the search or the counts"""
    files = {"pyproject.toml": "", "app/main.py": "", "book/DESCRIPTION": "Package: book\n", "book/index.Rmd": "",
             "book/ch/a.qmd": ""}
    found = _detect(_write(tmp_path, files))
    assert found.languages == ("python",)
    assert found.file_counts == {"python": 1}
    _write(tmp_path, {"book/R/helpers.R": ""})
    found = _detect(tmp_path)
    assert found.languages == ("python", "r") and found.markers["r"] == "book"
    assert found.file_counts == {"python": 1, "r": 1}


# ---------- 20. the scan scope ----------

def test_the_r_output_table():
    """Section 2: renv next to renv.lock, _targets next to _targets.R, revdep next to DESCRIPTION, each skipped only
    beside its marker. Mutant: a pair missing, or not joined into OUTPUT_DIRS"""
    from headrace.source_walk import OUTPUT_DIRS, R_OUTPUT_DIRS, SKIP_DIR_MARKERS_ANYWHERE
    assert R_OUTPUT_DIRS == {"renv": ("renv.lock",), "_targets": ("_targets.R",), "revdep": ("DESCRIPTION",)}
    assert all(R_OUTPUT_DIRS[name] in OUTPUT_DIRS[name] for name in R_OUTPUT_DIRS)
    assert SKIP_DIR_MARKERS_ANYWHERE == ("CMakeCache.txt", "packrat.lock")


@pytest.mark.parametrize("directory, marker", [("renv", "renv.lock"), ("_targets", "_targets.R"),
                                               ("revdep", "DESCRIPTION")])
def test_an_r_output_directory_is_skipped_only_beside_its_marker(tmp_path, directory, marker):
    """Mutant: the directory skipped everywhere, or never"""
    from headrace.source_walk import should_skip_dir, walk_source_files
    root = _write(tmp_path, {marker: "", f"{directory}/x/a.R": "", f"lib/{directory}/b.R": "",
                             "R/c.R": "", f"nested/{marker}": "", f"nested/{directory}/d.R": ""})
    expected = ["R/c.R", f"lib/{directory}/b.R"] + ([marker, f"nested/{marker}"] if marker.endswith(".R") else [])
    assert walk_source_files(root, {".R"}, gitignore=None) == sorted(expected)
    assert should_skip_dir(str(root), directory, root, gitignore=None)
    assert should_skip_dir(str(root / "nested"), directory, root, gitignore=None)
    assert not should_skip_dir(str(root / "lib"), directory, root, gitignore=None)


def test_a_directory_holding_packrat_lock_is_skipped_at_any_depth(tmp_path):
    """M11: packrat/ holds its own marker. Mutant: packrat.lock not among SKIP_DIR_MARKERS_ANYWHERE"""
    from headrace.source_walk import walk_source_files
    root = _write(tmp_path, {"packrat/packrat.lock": "", "packrat/init.R": "", "a/packrat/packrat.lock": "",
                             "a/packrat/lib/x.R": "", "a/run.R": "", "other/packrat/kept.R": ""})
    assert walk_source_files(root, {".R"}, gitignore=None) == ["a/run.R", "other/packrat/kept.R"]


def test_the_r_manifests_are_configuration_names():
    """Kept by a walk whatever .gitignore says. Mutant: a manifest missing from CONFIGURATION_NAMES"""
    from headrace.source_walk import R_MANIFESTS, is_configuration_name
    assert R_MANIFESTS == ("DESCRIPTION", "renv.lock", "NAMESPACE", ".Rbuildignore", "*.Rproj", "_targets.R")
    for name in ("DESCRIPTION", "renv.lock", "NAMESPACE", ".Rbuildignore", "dplyr.Rproj", "_targets.R"):
        assert is_configuration_name(name), name
    assert not is_configuration_name("Rproj") and not is_configuration_name("DESCRIPTION.bak")


def test_an_ignored_r_manifest_is_still_walked(tmp_path):
    """Mutant: the R manifests take the .gitignore verdict of a source"""
    from headrace.source_walk import walk_source_files
    root = _write(tmp_path, {".gitignore": "*.Rproj\nrenv.lock\n", "a.Rproj": "", "renv.lock": "", "R/a.R": ""})
    found = walk_source_files(root, {".R", ".Rproj", "renv.lock"}, gitignore=GitignoreIndex(root))
    assert found == ["R/a.R", "a.Rproj", "renv.lock"]
