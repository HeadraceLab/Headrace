"""The public documents describe the Rust support the way the code behaves.

- GUIDE.md: the "Supported languages" table gives the Rust extension and project marker (the marker detects Rust, and
  `Cargo.lock` alone does not), the parsing, detection and mixed-projects paragraphs name Rust, the overview's
  conventions bullet, the install texts and the MCP paragraph name it; the "Features" rows give the Rust naming
  defaults, test names, dangerous calls and skipped-check sentences; "Known limitations" has the Rust recognition item
  and names Rust in the dependency item, the scan scope names the Rust build output, and the project layout lists the
  Rust modules;
- CONFIG.md: section 2 (resolution through the module tree of the crate, `::` prefixes for `forbidden_packages`),
  section 3 (the Rust defaults column, the `#[allow]` exemptions, the generated-file rule), section 4 (functions from
  the `fn` line, every function a leaf), section 5 (public items across modules and crates, the common names),
  section 6 (inline tests, test names, test paths) and section 11 (dangerous calls, the widening of custom patterns);
- docs/API.md: the Rust scan entry (`module`, `crate`, `constants`, `modules`, `has_tests`) and the `skipped_checks`
  sentences;
- docs/CHANGELOG.md: the [Unreleased] section has one entry per Rust feature, in the style of the Go and JVM entries,
  and the changed scan entries and imports.

The markers, extensions, naming defaults, exemptions, test names, the generated-file rule and the outside-project note
are read from the code, so the documents quote what the checks do. The statements about import resolution,
duplicate detection, function length and dangerous calls describe the module tree, duplicate and tree-sitter work
of the Rust milestone; the tests below that read those parts of the code are marked as such.

This file keeps the GUIDE parts, the docs/API.md scan entry, the CHANGELOG, docs/TESTING.md, and the helpers that
hold an assert; the other parts are in tests/test_rust_docs_*.py, and the shared header is in tests/_rust_docs.py.
"""
import re

import pytest

from headrace import Headrace
from headrace.checkers.base import language_family
from headrace.checkers.naming import NamingChecker
from headrace.core import GENERATED_FILE_SKIPS
from headrace.languages import EXTENSION_MAP
from headrace.rust_symbols import GENERATED_HEADER_LINES, module_path, rust_symbols
from headrace.source_walk import RUST_OUTPUT_DIRS, should_skip_dir
from headrace.utils import detect_language

from _rust_docs import (ROOT, README, CONFIG, API, OUTSIDE_NOTE, RUST_LINTS, RUST_TEST_NAMES, RUST_COMMON_NAMES,
                        SHELL_MESSAGE, UNREADABLE_NOTE, _section, _cells, _write, _unreleased)


def _line(text, start):
    """The line (a list item, a table row or a paragraph) that starts with the given text"""
    found = [line for line in text.splitlines() if line.startswith(start)]
    assert len(found) == 1, (start, len(found))
    return found[0]


def _feature_row(name):
    return _cells(_line(_section(README, "## Features"), f"| {name} |"))


# ---------- GUIDE: Supported languages ----------

def test_language_row_gives_the_extension_and_the_marker(tmp_path):
    cells = _cells(_line(_section(README, "## Supported languages"), "| Rust |"))
    assert set(re.findall(r"`(\.[a-z]+)`", cells[1])) == EXTENSION_MAP["rust"] == {".rs"}
    markers = re.findall(r"`([^`]+)`", cells[2])
    assert markers == ["Cargo.toml"] and "a package or a workspace" in cells[2]
    _write(tmp_path / "package", {"Cargo.toml": "[package]\nname = \"app\"\n"})
    _write(tmp_path / "workspace", {"Cargo.toml": "[workspace]\nmembers = [\"crates/*\"]\n"})
    _write(tmp_path / "lock", {"Cargo.lock": "\n"})
    assert detect_language(tmp_path / "package", gitignore=None) == detect_language(tmp_path / "workspace", gitignore=None) == "rust"
    assert detect_language(tmp_path / "lock", gitignore=None) != "rust"
    assert language_family("rust") == "rust"


def test_detection_paragraph_gives_the_order_and_the_marker(tmp_path):
    paragraph = next(p for p in _section(README, "## Supported languages").split("\n\n")
                     if p.startswith("Auto-detection"))
    assert "then Go, then Kotlin, then Java, then Rust, then PHP for any other `composer.json`, then R for a `renv.lock` or `*.Rproj` file at the project root with such an R file, and then C++ for a `Makefile`" in paragraph
    assert ("a project whose project marker file is `Cargo.toml` (a package or a workspace) is identified as Rust, and "
            "`Cargo.lock` alone marks no project") in paragraph
    for name, files, language in (("py", ("pyproject.toml", "Cargo.toml"), "python"),
                                  ("go", ("go.mod", "Cargo.toml"), "go"),
                                  ("java", ("pom.xml", "Cargo.toml"), "java")):
        _write(tmp_path / name, {rel: "\n" for rel in files})
        assert detect_language(tmp_path / name, gitignore=None) == language, name


def test_parsing_and_family_paragraphs_describe_rust():
    section = _section(README, "## Supported languages")
    parsing = next(p for p in section.split("\n\n") if p.startswith("Python is always parsed"))
    for phrase in ("Rust is parsed the same way", "nested block comments", "raw-string",
                   "lifetimes (`'a`) stay code", "(see \"Rust recognition is approximate\" under \"Known limitations\")",
                   "tree-sitter provides the function length (lines), the duplicate bodies, and the nesting depth of Rust functions"):
        assert phrase in parsing, phrase
    family = _line(section, "Rust is a language family of its own:")
    for phrase in ("`src/a/b.rs` and `src/a/b/mod.rs` are module `a::b`", "the `[package]` name of the nearest "
                   "`Cargo.toml`", "`-` read as `_`", "a `target` or `vendor` directory next to a `Cargo.toml`"):
        assert phrase in family, phrase
    assert module_path("src/a/b.rs") == module_path("src/a/b/mod.rs") == "a::b"


def test_mixed_projects_paragraph_covers_rust_projects():
    paragraph = _line(README, "A project can hold Python and JavaScript/TypeScript side by side.")
    assert ("in a Rust project, the scan covers the `.rs` files too, and its Python and JS/TS files are scanned and "
            "checked as well") in paragraph


# ---------- GUIDE: overview, install, MCP ----------

def test_conventions_bullet_for_rust():
    bullet = _line(_section(README, "## What Headrace checks"), "- **Rust**:")
    for phrase in ("from the line of `fn` to the closing brace", "attributes excluded", "every Rust function is a leaf",
                   "`skipped_checks`", "`#[test]` function", "`#[cfg(test)]` module", "the crate root",
                   "`// @generated` or `DO NOT EDIT`", f"first {GENERATED_HEADER_LINES} lines",
                   "skips naming, file length, function length and the test-file check"):
        assert phrase in bullet, phrase
    for lint in RUST_LINTS:
        assert f"`#[allow({lint})]`" in bullet, lint
    assert GENERATED_HEADER_LINES == 20 and len(GENERATED_FILE_SKIPS) == 4


def test_mcp_paragraph_covers_rust_files():
    paragraph = _line(README, "Five tools carry the everyday workflow:")
    assert ("its Rust files when Rust is a project language (detected from `Cargo.toml` when the project root has "
            "none of the earlier markers, or found the same way in a sub-directory, or set with `HEADRACE_LANGUAGE=rust`)") in paragraph


# ---------- GUIDE: Features ----------

def test_naming_row_gives_the_rust_defaults():
    defaults = NamingChecker.LANGUAGE_DEFAULTS["rust"]
    assert defaults["files"] == defaults["functions"]
    assert (f"for Rust, file names and function and method names in `{defaults['files']}`, type names (`struct`, "
            f"`enum`, `union`, `trait`, and type aliases) in `{defaults['classes']}`, and constants (`const` and "
            f"`static` items) in `{defaults['constants']}` by default") in _feature_row("Naming")[1]


def test_test_file_row_gives_the_rust_rule():
    row = _feature_row("Test-file check")[1]
    assert "for Rust, a file with inline tests (a `#[test]` function or a `#[cfg(test)]` module) counts as tested" in row
    for name in RUST_TEST_NAMES:
        assert f"`{name}`" in row, name


def test_skipped_checks_row_quotes_the_rust_sentence():
    row = _feature_row("Skipped checks")[1]
    assert f'a `.rs` file of a project whose language is not `rust` lists `{OUTSIDE_NOTE}`' in row
    assert "(the Kotlin, Rust, PHP, C#, Swift, and C++ sentences name their language)" in row


def test_layer_size_duplicate_and_pattern_rows_describe_rust():
    assert ("by crate-name prefix on `::` segments in Rust, for example `tokio` or `std::process`"
            in _feature_row("Layer dependencies")[1])
    assert ("and so does Rust function length, for functions from the line of `fn` to the closing brace, attributes "
            "excluded, each a leaf") in _feature_row("Size limits")[1]
    duplicates = _feature_row("Duplicate detection")[1]
    assert "In Rust, the check compares public free functions and public types in files of different modules" in duplicates
    for phrase in ("across the library crates of a workspace as well", "sibling modules under different values of "
                   "one platform key", "or under a predicate and its `not(...)`",
                   "sibling modules under different Cargo features are compared", "`#[cfg(doctest)]` items",
                   "the files a `mod` declaration whose `#[cfg(...)]` requires `test` puts in the tests"):
        assert phrase in duplicates, phrase
    assert "names such as `Error`, `Config`, `new`, and `main` are common names" in duplicates
    patterns = _feature_row("Forbidden patterns")[1]
    assert "in Rust a `Command::new` that runs a shell (such as `sh`, `bash`, or `cmd`) with `-c`, and `libc::system`" in patterns


# ---------- GUIDE: known limitations, scan scope, layout ----------

def test_known_limitations_give_the_rust_rules():
    item = _line(_section(README, "## Known limitations"), "- **Rust recognition is approximate**:")
    for phrase in ("nested block comments", "a lone CR counts as a line break",
                   "the `fn` items at every level", "the `const` and `static` items",
                   "the `use` paths with `::` kept, groups (`{a, b}`) expanded to one path each, globs (`*`) kept, "
                   "and each `as` alias recorded beside the original path", "`extern crate` names (and their aliases)",
                   "inside an inline module, `self` and `super` paths are read relative to the file's module",
                   "closures are part of the function that holds them", "items that macros define",
                   "a `macro_rules!` macro is a name of its file (and a `#[macro_export]` one a name of its crate root)",
                   "a file that invokes a macro at item level", "may declare any name",
                   "`include!` is not followed", "`#[path = \"...\"]`", "for that module alone",
                   "`mod` declarations under `#[cfg(...)]` are all taken",
                   "gets its path relative to the package directory as its module path",
                   "every Rust function is a leaf", f'"{UNREADABLE_NOTE}"'):
        assert phrase in item, phrase
    symbols = rust_symbols("use a::{b, c as d, e::*};\nextern crate serde;\nmod inner {\n    use super::x;\n}\n")
    assert [imported.path for imported in symbols.imports] == ["a::b", "a::c", "a::e::*", "serde", "self::x"]
    assert module_path("tools/gen.rs") == "tools::gen"
    for root in ("src/lib.rs", "src/main.rs", "build.rs", "src/bin/cli.rs", "tests/api.rs", "examples/demo.rs",
                 "benches/speed.rs", "tests/suite/main.rs"):
        assert module_path(root) == "", root


def test_dependency_and_container_items_cover_rust():
    limitations = _section(README, "## Known limitations")
    dependencies = _line(limitations, "- **Recognition of dependencies between files**:")
    for phrase in ("Rust `use` paths, PHP `use` imports and includes, C# `using` directives", "through the module tree of its crate",
                   "the file of the longest module prefix that is a file",
                   "a `mod name;` declaration builds the module tree and links to no file", "`std`, `core`, `alloc`",
                   "links to no file"):
        assert phrase in dependencies, phrase
    containers = _line(limitations, "- **Container and leaf functions**:")
    assert "every Go function, Java method, Rust function, PHP function, C# function, Swift function, and R function is a leaf" in containers


def test_no_document_says_a_mod_declaration_is_a_dependency():
    """Design section 5: a mod name; declaration builds the module tree and is no dependency edge; the old wording
    of the dependency item says the opposite and stays out of GUIDE and CONFIG"""
    for text in (README, CONFIG):
        for stale in ("declaration links the declaring file", "`use` paths and `mod` declarations"):
            assert stale not in text, stale


def test_scan_scope_names_the_rust_build_output(tmp_path):
    scope = _line(README, "- **Scan scope**:")
    assert "a `vendor` directory next to a `go.mod`, a `Cargo.toml`, or a `composer.json`" in scope
    assert "or a `Cargo.toml` (the build output of a Rust crate or workspace)" in scope
    assert RUST_OUTPUT_DIRS == {"target": ("Cargo.toml",)}
    crate = tmp_path / "crates" / "core"
    (crate / "target").mkdir(parents=True)
    (crate / "vendor").mkdir()
    (crate / "Cargo.toml").write_text("[package]\nname = \"core\"\n", encoding="utf-8")
    assert should_skip_dir(str(crate), "target", root=str(tmp_path), gitignore=None)
    assert should_skip_dir(str(crate), "vendor", root=str(tmp_path), gitignore=None)
    assert not should_skip_dir(str(tmp_path / "crates"), "core", root=str(tmp_path), gitignore=None)


def test_project_layout_lists_the_rust_modules():
    layout = re.search(r"^## Project layout\n+```\n(.*?)```", README, re.S | re.M).group(1)
    assert "rust_symbols.py        # Rust functions, types, constants, imports, modules, and tests, with lines" in layout
    assert "rust_crates.py" in layout
    assert (ROOT / "src" / "headrace" / "rust_symbols.py").is_file()


# ---------- docs/API.md ----------

def test_api_documents_the_rust_scan_entry(tmp_path):
    structure = _section(API, "### Scanning and analysis")
    assert '"language": "rust", "module": "store", "crate": "app"' in structure
    paragraph = _line(API, "In `function_lines`, 0 means the line count is unknown")
    for phrase in ("For Rust, `module` holds the file's module path from its crate root",
                   "`crate` holds the `[package]` name of the nearest `Cargo.toml`, with `-` read as `_`",
                   "`constants` lists the `const` and `static` items", "`modules` lists the modules the file declares",
                   "`has_tests` says whether the file holds a `#[test]` function or a `#[cfg(test)]` module",
                   "Rust imports keep `::`"):
        assert phrase in paragraph, phrase
    _write(tmp_path, {"Cargo.toml": "[package]\nname = \"app\"\n",
                      "src/lib.rs": "pub mod store;\npub const MAX: u32 = 1;\n",
                      "src/store.rs": ("use crate::MAX;\n\npub struct Store;\n\n#[cfg(test)]\nmod tests {\n"
                                       "    #[test]\n    fn works() {}\n}\n")})
    project_map = Headrace(str(tmp_path)).scan_project()
    entries = {entry["path"]: entry for entry in project_map["files"]}
    store = entries["src/store.rs"]
    assert (store["language"], store["module"], store["crate"], store["has_tests"]) == ("rust", "store", "app", True)
    assert store["modules"] == [["tests", "inline", ""]] and entries["src/lib.rs"]["constants"] == ["MAX"]
    assert entries["src/lib.rs"]["module"] == "" and "crate::MAX" in project_map["imports"]["src/store.rs"]


def test_api_skipped_checks_quote_the_rust_sentences():
    block = _section(API, "### CheckResult")
    assert f'`{OUTSIDE_NOTE}`' in block
    assert "a Rust file with `// @generated` or `DO NOT EDIT` in a comment in its first 20 lines" in block
    assert f'- "{UNREADABLE_NOTE}": a Rust file' in block


# ---------- docs/CHANGELOG.md ----------

ADDED_ENTRIES = ("- Rust support:", "- Rust naming rules:", "- Rust test-file check:", "- Generated Rust files:",
                 "- Rust layer dependencies and import resolution:", "- Rust function length:",
                 "- Rust duplicate detection:", "- Rust forbidden patterns:", "- Rust files in other projects:",
                 "- Rust modules:")
CHANGED_ENTRIES = ("- Rust scan entries", "- Rust imports keep `::`", "- The `rust_standard` template",
                   "- Rust build output in every project:")


@pytest.mark.parametrize("start", ADDED_ENTRIES)
def test_changelog_adds_one_entry_per_rust_feature(start):
    _line(_unreleased("Added"), start)


@pytest.mark.parametrize("start", CHANGED_ENTRIES)
def test_changelog_records_the_changed_rust_behaviour(start):
    _line(_unreleased("Changed"), start)


def test_changelog_entries_quote_the_rust_sentences():
    added = _unreleased("Added")
    support = _line(added, "- Rust support:")
    for phrase in ("`Cargo.toml`", "`Cargo.lock` alone", "`--language rust`", "`.rs`"):
        assert phrase in support, phrase
    assert f'`{OUTSIDE_NOTE}`' in _line(added, "- Rust files in other projects:")
    generated = _line(added, "- Generated Rust files:")
    for note in GENERATED_FILE_SKIPS:  # the entry of 0.1.2: file length joined the notes later ([Unreleased], Changed)
        assert f'"{note}"' in generated or note.startswith("file length"), note
    assert "`tree-sitter-rust`" in _line(added, "- Rust function length:")
    assert f'"{UNREADABLE_NOTE}"' in _line(added, "- Rust function length:")
    assert RUST_COMMON_NAMES in _line(added, "- Rust duplicate detection:")
    patterns = _line(added, "- Rust forbidden patterns:")
    assert f"`{SHELL_MESSAGE}`" in patterns
    assert "A custom pattern without `languages` now applies to the `.rs` files of a Rust project" in patterns
    assert "on `::` segments" in _line(added, "- Rust layer dependencies and import resolution:")
    modules = _line(added, "- Rust modules:")
    assert "`headrace.rust_symbols`" in modules and "`headrace.rust_crates`" in modules
    entries = _line(_unreleased("Changed"), "- Rust scan entries")
    for field in ("module", "crate", "constants", "modules", "has_tests", "generated", "top_level_functions"):
        assert f"`{field}`" in entries, field
    assert "The scan cache formats moved on" in entries


def test_changelog_names_the_rust_build_output_rule():
    entry = _line(_unreleased("Changed"), "- Rust build output in every project:")
    assert "a `target` or `vendor` directory next to a `Cargo.toml` below the project root" in entry
    assert "unless a `target` directory holds a `Cargo.toml` of its own" in entry


# ---------- docs/TESTING.md ----------

def test_testing_tree_sitter_group_names_rust_function_lengths():
    testing = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
    group = _line(testing, "- **tree-sitter (")
    assert "(JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ function lengths," in group


def test_testing_timing_paragraph_gives_the_rust_rules():
    testing = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
    paragraph = _line(testing, "The timing tests (")
    assert ("The Rust timing tests follow the Java and Kotlin ones: `tests/test_rust_symbols.py::test_recognizer_is_linear` "
            "takes the fastest of 5 runs and compares 64K with 256K at a ratio of at most 8 (with the baseline counted "
            "as at least 100 milliseconds), and `tests/test_rust_crates.py::test_reading_a_long_manifest_takes_linear_time` "
            "takes the fastest of 5 runs and compares 5,000 dependencies with 20,000 on the same terms") in paragraph
    source = (ROOT / "tests" / "test_rust_symbols.py").read_text(encoding="utf-8")
    assert "from _timing import fastest as _best" in source and "large < 8 * max(small, 0.1)" in source
    crates = (ROOT / "tests" / "test_rust_crates.py").read_text(encoding="utf-8")
    assert "large < 8 * max(small, 0.1)" in crates
    assert ("The baselines of the Rust `test_recognizer_is_linear` (64K) and "
            "`test_reading_a_long_manifest_takes_linear_time` (5,000 dependencies) run in well under 100 "
            "milliseconds, so in practice their ratio check bounds the larger input at 0.8 seconds.") in paragraph
    assert ("`tests/test_rust_masking.py::test_rust_masking_is_linear` takes the fastest of 5 runs, compares 64K with "
            "256K at a ratio of at most 8 (with the baseline counted as at least 100 milliseconds), and bounds 256K "
            "at 1 second") in paragraph
    source = (ROOT / "tests" / "test_rust_masking.py").read_text(encoding="utf-8")
    assert "from _timing import fastest as _best" in source and "large_time < 8 * max(small_time, 0.1)" in source
    assert "large_time < 1.0" in source
