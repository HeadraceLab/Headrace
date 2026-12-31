"""GUIDE.md, CONFIG.md, docs/API.md, docs/CHANGELOG.md and docs/TESTING.md describe the multi-language repositories
(wishlist item 24; design test 53) the way the code behaves: every output the documents quote is produced by the
source (a report line, a log line, a message constant), and the sentences the milestone added are pinned literally,
with the behaviour they state run on a fixture where one is cheap. Added in rework R1 (review M4, with L1, L2, L3
and L8)."""
from pathlib import Path
from unittest.mock import patch

import pytest

from headrace import Headrace, cli

import _changelog

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
TESTING = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")

TS_GO = {
    "package.json": "{}\n", "tsconfig.json": "{}\n", "src/a.ts": "export const a = 1;\n",
    "pkg/x/go.mod": "module example.com/x\n\ngo 1.21\n",
    "pkg/x/x.go": "package x\n\nfunc F() int { return 1 }\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _report(root: Path, fmt: str, capsys) -> str:
    with patch("sys.argv", ["headrace", "report", str(root), "-f", fmt]):
        cli.main()
    return capsys.readouterr().out


# ---------- the Languages line (review L1) ----------

LANGUAGES_LINE = "- **Languages**: typescript (primary), go"
# The HTML report names the same languages as the Markdown line; the server's log names the project languages alone,
# in the same form (final check L5)
SAME_FORM = ("(the HTML report names the same languages, and the MCP server's log names the project languages in the "
             "same form)")
LANGUAGES_SENTENCE = f"`report` writes the line `{LANGUAGES_LINE}` in Markdown {SAME_FORM} and a \"Sub-projects\" table"


def test_the_documents_quote_the_markdown_languages_line(tmp_path, capsys):
    for name, text in (("docs/GUIDE.md", README), ("docs/CHANGELOG.md", CHANGELOG)):
        assert LANGUAGES_SENTENCE in text, name
    assert f"and the Markdown report writes the line `{LANGUAGES_LINE}` {SAME_FORM} and a \"Sub-projects\" table" in API
    for text in (README, API, CHANGELOG):
        assert 'writes "Languages: typescript (primary), go"' not in text
        assert "in the same words" not in text
    root = _write(tmp_path, TS_GO)
    assert LANGUAGES_LINE + "\n" in _report(root, "markdown", capsys)
    assert "<p><strong>Languages</strong>: typescript (primary), go</p>" in _report(root, "html", capsys)
    from headrace.mcp_server import languages_log_line
    assert languages_log_line(Headrace(str(root))) == "Languages: typescript (primary), go"


# ---------- TESTING.md: the timing tests of the sub-project links (review L3) ----------

TIMING_TESTS = (
    ("test_go_workspace_resolution_is_linear_in_the_modules", "800 modules of one `go.work` with 3,200"),
    ("test_php_monorepo_resolution_is_linear_in_the_packages", "1,000 path-repository packages with 4,000"),
    ("test_swift_local_dependency_resolution_is_linear_in_the_packages",
     "300 packages with a local dependency with 1,200"),
    ("test_the_manifest_signature_of_a_php_repository_is_linear_in_its_files",
     "the warm accesses of 400 PHP files with 1,600"),
    ("test_the_sub_project_summary_is_linear_in_the_files_and_roots",
     "1,000 Go modules and as many C++ roots, one file each, with 4,000"),
    ("test_php_path_repository_closures_are_computed_once_per_component",
     "a ring of 1,000 packages, each naming the next, with 4,000"),
    ("test_php_path_repository_fan_out_is_linear_in_the_packages_and_links",
     "500 packages, each naming every sibling, with 1,000: four times the links"),
    ("test_the_php_package_model_reads_literal_path_repositories_in_linear_time",
     "1,000 packages, each naming one sibling, with 4,000"),
    ("test_the_php_package_model_reads_a_wildcard_path_repository_per_package_in_linear_time",
     "1,000 packages, each naming the shared packages with a url whose wildcard sits in its last component, with "
     "4,000"),
    ("test_php_class_resolution_is_linear_in_the_psr4_prefixes",
     "a package of 1,000 PSR-4 prefixes, one per namespace, with 4,000"),
)


def test_testing_names_the_timing_tests_of_the_sub_project_links():
    import ast
    sentence = ("The timing tests of the multi-language repositories take the fastest of 5 runs and compare four times "
                "the input at a ratio of at most 8 (with the baseline counted as at least 100 milliseconds), with no "
                "absolute bound: in `tests/test_subproject_visibility_timing.py`, "
                + ", ".join(f"`{name}` ({what})" for name, what in TIMING_TESTS[:-1])
                + f", and `{TIMING_TESTS[-1][0]}` ({TIMING_TESTS[-1][1]}).")
    assert sentence in TESTING
    source = (ROOT / "tests" / "test_subproject_visibility_timing.py").read_text(encoding="utf-8")
    defined = {node.name for node in ast.parse(source).body if isinstance(node, ast.FunctionDef)}
    assert {name for name in defined if name.startswith("test_")} == {name for name, _ in TIMING_TESTS}
    assert "assert large <= 8 * max(small, 0.1)" in source and "assert large < 8" not in source


# ---------- TESTING.md: the recipe of the language-set tests (review L2, M4) ----------

def test_testing_gives_the_shapes_of_the_language_set_fixtures():
    paragraph = [line for line in TESTING.splitlines() if line.startswith("The tests of a language set build")]
    assert paragraph == [
        "The tests of a language set build synthetic trees in `tmp_path`: a root of one language with a sub-project "
        "of another below it (a TypeScript root with a Go module in `pkg/x/` in `tests/test_multilang_cli.py`, a "
        "Python root with a Go module in `services/api/` in `tests/test_multilang_scan.py`, and a TypeScript root "
        "with a Rust crate in `tests/test_multilang_checks.py`), so that the scan, the checks, the directory mode, "
        "`report`, and the MCP tools each see both languages; `tests/test_multilang_duplicate_bodies.py` runs the "
        "duplicate body check across two Go modules with the `tree-sitter` extra. To compare a change on real "
        "repositories, run `headrace report --format json` on read-only clones before and after it and compare the "
        "outputs: the `languages` and `subprojects` keys of the summary appear only for repositories with several "
        "project languages, and the report of a repository with one language stays the same."]
    tests = ROOT / "tests"
    assert '"pkg/x/go.mod"' in (tests / "test_multilang_cli.py").read_text(encoding="utf-8")
    assert '"services/api/go.mod"' in (tests / "test_multilang_scan.py").read_text(encoding="utf-8")
    checks = (tests / "test_multilang_checks.py").read_text(encoding="utf-8")
    assert '"tsconfig.json"' in checks and '"crate/Cargo.toml"' in checks


# ---------- the scan scope with several languages (review L8) ----------

SCOPE_API = ("and in a Swift project the `.swift` files (the package manifests left out); a project of several "
             "languages is covered as each of its languages' projects would be, so the scan holds the files of "
             "every project language;")
SCOPE_CONFIG = ("and a C++ file is compared with the other C++ files. With several project languages (section 9), the "
                "scan results hold the files of every project language. Files of any other language")


def test_the_scope_sentences_cover_every_project_language(tmp_path):
    assert SCOPE_API in API
    assert SCOPE_CONFIG in CONFIG
    files = dict(TS_GO, **{"crate/Cargo.toml": '[package]\nname = "c"\nversion = "0.1.0"\n',
                           "crate/src/lib.rs": "pub fn f() {}\n"})
    result = Headrace(str(_write(tmp_path, files)), language="typescript,go,rust").scan_project()
    assert result["languages"] == {"typescript": 1, "go": 1, "rust": 1}


# ---------- the sentences the milestone added (review M4) ----------

DOCS = {"README": README, "CONFIG": CONFIG, "API": API, "CHANGELOG": CHANGELOG}
SENTENCES = (
    ('README', (
        'A repository can hold several of these languages in sub-projects, for example a TypeScript '
        'application with a Go module in `services/api/`. Each project language is scanned and checked in its'
        ' own sub-projects: the Go module (`go.mod`), the JVM build (a Gradle settings directory, else the '
        'outermost `pom.xml`), the Cargo package, the Composer package, the C# project (`*.csproj`), the '
        'Swift package (`Package.swift`), and, for C++, the outermost directory holding a C++ build file. '
        'The packages of a JS/TS workspace are sub-projects of their family as well: each directory a '
        "workspace root names whose `package.json` has a `name`, listed with the root that declares it. "
        'Each file is checked in the language its extension names, with the rules of that language, and links'
        ' between sub-projects follow what the manifests declare: `go.work` and local `replace` directives '
        'for Go, path repositories and enclosing packages for PHP, and `.package(path:)` dependencies for '
        'Swift. With several project languages, the scan results name them in `project_languages` (primary '
        'first) and list the sub-projects in `subprojects`, `report` writes the line `- **Languages**: '
        "typescript (primary), go` in Markdown (the HTML report names the same languages, and the MCP server's "
        'log names the project languages in the same form) and a "Sub-projects" table, the JSON report and '
        '`dependency_report` add the files'
        ' per language (`languages`) and the sub-projects per family (`subprojects`), and a duplicate found '
        'in another sub-project is written `path (sub-project root)`. When C++ is a project language but not '
        "the primary, a `.h` header outside every C++ sub-project belongs to the other language's code (the "
        'header of an extension module, or of a cgo package) and is left out of the scan and the checks.'
    )),
    ('README', (
        '- **Several languages in one repository**: auto-detection looks for markers up to five levels below '
        'the root, reads at most 50,000 directory entries and tries at most 32 candidate directories for each'
        ' language; when it stops early, the scan warnings say "language detection stopped early (50000 '
        'directory entries, or 32 candidate directories for one language); name the project languages with '
        'language, --language or HEADRACE_LANGUAGE to scan the others". C++ include resolution covers the whole'
        ' repository rather than each C++ sub-project, and the vendored-directory rule of C++ looks at the '
        'first path component only. When C++ is a project language but not the primary, a `.h` header outside'
        ' every C++ sub-project is left out of the scan and the checks (C++ includes of it still resolve).'
    )),
    ('CONFIG', (
        'The top-level key `language` names the project languages: one name, a comma-separated string, or a '
        'list, with the primary first. The names are those of `--language` (`python`, `javascript`, '
        '`typescript`, `go`, `java`, `kotlin`, `rust`, `php`, `csharp`, `swift`, `cpp`, `r`), without regard to '
        'case, and a name given twice counts once. The languages named are exactly the project languages: '
        'their files are scanned and checked, and the primary decides the default naming rules (section 3). '
        'The key applies to `check`, `report`, `pre-commit`, `rules check`, `headrace init`, the Git hooks, and'
        ' the MCP server, unless `--language`, `HEADRACE_LANGUAGE`, or the `language` parameter of the Python '
        'API names the languages (section 9); `null` or an empty list is the same as omitting it, and the '
        'languages are then detected.'
    )),
    ('CONFIG', (
        '| `language` is not a language name, a comma-separated string of them, or a list of them (an unknown'
        ' name, a number, a mapping) | A refusal, whose reason gives the value as written and, as a right value, '
        '`a language name (<names>) or a list of them`; the Python API and `--language` refuse such a value with '
        '`language should be <takes>, not <given>`, which says once what the key takes and then what was given: '
        '`<takes>` is `a language name (<names>) or a list of them`, `<names>` the names of `--language` joined '
        'with commas, and `<given>` an unknown name as given, lower-cased and without the blanks around it '
        '(`\'pyhton\'`) or the kind of a value that is '
        'neither a name nor a list (`a number`, `a mapping`, `a list holding a number`); each element of a list '
        'is one name, so an element that holds a comma is refused with the same warning, in which `<given>` is '
        '`a list holding` and the element as written, followed by `(each language is an entry of its own)` '
        '(section 9) |'
    )),
    ('CONFIG', (
        '- With several project languages (section 9), a file listed from another sub-project of the same '
        'family (another Go module, Cargo package, Composer package, C# project, Swift package, JVM build, C++'
        ' sub-project, or JS/TS workspace package) is written with its sub-project, `path (sub-project root)`, for'
        ' example '
        '`pkg/b/config.go (sub-project pkg/b)`; the duplicate body messages write it after the line, '
        '`pkg/b/y.go:3 (sub-project pkg/b)`. Each family keeps its own scope: Rust compares within one '
        'workspace, Go across modules, Java and Kotlin by package, and C# and Swift by visibility.'
    )),
    ('CONFIG', (
        '- With several project languages (section 9), `patterns` applies to the source files of the primary '
        "language's family and to the Python and JS/TS files; the files of the other families keep their "
        'default test file names.'
    )),
    ('CONFIG', (
        'When `language` is omitted, the `language` key of the rules file (section 1) names the project '
        'languages, and without it they are auto-detected as described in "Supported languages" in '
        'docs/GUIDE.md: the primary from the markers at the root, then every language whose markers lie up to five '
        'levels below the root with source files below them; where the rule at the root ends in Python and '
        'the root has no marker, a language found below it with more source files than Python is the primary; '
        'at a tie, the first of them in this order: C#, Swift, C++, PHP, R, Go, Kotlin, Java, Rust, whichever of its markers found it.'
        ' For repositories where auto-detection misjudges the languages, specify them explicitly here; on the'
        ' command line, use the `--language` option of `check` and `report`, and for the MCP server, use '
        '`HEADRACE_LANGUAGE`. Each takes one language or several (a comma-separated string, or a list in the '
        'API and the rules file) with the primary first, and the languages named are exactly the project '
        'languages. The primary decides the default naming rules: the naming rules of the rules file apply to'
        " the primary language's family, and the files of the other project languages use their own defaults "
        '(section 3). `Headrace.languages` holds the project languages (a tuple, primary first), '
        '`Headrace.language` the primary.'
    )),
    ('CONFIG', (
        'The scan enters every directory these rules leave in, and the files of each project language belong '
        'to the nearest sub-project of their family: the Go module, the JVM build, the Cargo package, the '
        'Composer package outside `vendor`, the C# project, the Swift package or Xcode project (for a Swift '
        'file, the package of the manifest target that holds it, else the Xcode project whose target compiles'
        ' it, else the nearest package or Xcode project directory around it), and, for C++, the outermost '
        'directory of a chain of C++ build files; files under none keep the rules of the repository root. '
        'In a repository that declares JS/TS workspaces (step 1 of section 2), a JS/TS file belongs to the '
        'nearest workspace package above it: the scan result lists each package with the kind `package` and '
        'each workspace root with the kind `workspace`, its manifest the file that declares the packages, and '
        'counts the JS/TS files in no package as loose. '
        'When C++ is a project language but not the primary, a `.h` header outside every C++ sub-project is '
        'left out of the scan, the directory mode of `check` and `report`, the pre-commit check, and '
        "`safe_write`'s code-file rule, as it belongs to the other language's code (an extension module, or a"
        ' cgo package); C++ includes of such a header still resolve, and a check of the header alone gives '
        'the skipped check "all checks (a .h outside every C++ sub-project root is not checked as C++; see '
        'the .h rule in CONFIG.md section 13)". Language detection itself reads at most 50,000 directory '
        'entries and tries at most 32 candidate directories for each language below the root (docs/GUIDE.md, '
        '"Supported languages").'
    )),
    ('API', (
        'With several project languages, each file is scanned and checked in the language its extension names'
        ' (`checkers.base.language_for_path(path, project_language, cpp_roots)`, project_language a language'
        ' name or a list of them, the primary first), within the sub-project of its '
        'family. Every scan result holds `project_languages` (the project languages, primary first), '
        '`subprojects` (`{"roots": {family: [{"root", "manifest", "kind"}, ...]}, "loose": {family: files '
        'under no sub-project}}`, with the functions `subproject_roots`, `subproject_of` and '
        '`subprojects_summary` of `headrace.subprojects`; for JS/TS the sub-projects are the packages of the '
        'workspaces the repository declares, kind `package`, and the workspace roots, kind `workspace`, and '
        '`loose` counts its files only when the scan has a workspace root) and `go_links` (`{"workspaces": '
        '{go.work directory: '
        '[module directories]}, "replaces": {module directory: {import prefix: target directory}}}`), for one'
        ' language as well. `go_modules.go_package_dir(import_path, modules, importer=None, links=None)` '
        'resolves an import path for its importer through these links. With several project languages, '
        '`get_dependency_report()`, the MCP tool `dependency_report` and the JSON report add `languages` (the'
        ' files per language) and `subprojects` (the sub-projects per family), and the Markdown report writes'
        " the line `- **Languages**: typescript (primary), go` (the HTML report names the same languages, and"
        " the MCP server's log names the project languages in the same form) and a \"Sub-projects\" table. "
        '`CoreChecker(..., languages=None, '
        "cpp_roots=None)` and `DependencyChecker(..., languages=None)` take the project's set as `Headrace` "
        'passes it.'
    )),
    ('CHANGELOG', (
        '- Several languages in one repository: language detection also finds the languages of '
        'sub-directories, markers up to five levels below the root with a source file of the language below '
        'the marker, and every language found is scanned and checked, each file in the language its extension'
        ' names, within the sub-project of its family (the Go module, the JVM build, the Cargo package, the '
        'Composer package, the C# project, the Swift package or, for a Swift file no package target holds, '
        'the Xcode project around it, and for C++ the outermost directory holding a C++ build file). The '
        'detection reads at most 50,000 directory entries and 32 candidate directories per language; when it '
        'stops early, the scan warnings say "language detection stopped early (50000 directory entries, or 32'
        ' candidate directories for one language); name the project languages with language, --language or '
        'HEADRACE_LANGUAGE to scan the others". Where the rule at the root ends in Python and the root has no '
        'marker, a language found below it with more source files than Python is the primary.'
    )),
    ('CHANGELOG', (
        '- Project languages as a list: the rules file reads a `language` key, one language name or a list of'
        ' them with the primary first (`language: [typescript, go]`), which `ConfigManager.get_languages()` '
        'returns as a tuple and `headrace rules check` lints (`language should be a language name or a list of '
        'them (<reason>), detecting the languages instead`); `--language` (on `check` and, new, on `report`), '
        '`HEADRACE_LANGUAGE`, and the `language` parameter of the Python API take one name or a comma-separated'
        ' list (`-l typescript,go`), and the languages named are exactly the project languages; '
        '`Headrace.languages` and `ConfigManager.languages` hold them, primary first, `Headrace.cpp_roots` the '
        "C++ roots of the `.h` rule, and `Headrace.checker_for(path)` the layer dependency checker of a file's "
        'own language.'
    )),
    ('CHANGELOG', (
        '- The scan results gain `project_languages`, `subprojects`, and `go_links`, also for one language.'
    )),
    ('CHANGELOG', (
        '- With several project languages, the outside-project note of a file of another language names them '
        "and the `--language` list that adds the file's language, a duplicate in another sub-project is "
        'written `path (sub-project root)`, `report` writes the line `- **Languages**: typescript (primary), '
        "go` in Markdown (the HTML report names the same languages, and the MCP server's log names the project "
        "languages in the same form) and "
        'a "Sub-projects" table (a family whose one sub-project is the repository root, such as C++ with a '
        'root `CMakeLists.txt`, lists it at `.`), and the JSON report, `get_dependency_report()` and the MCP '
        "tool `dependency_report` gain `languages` and `subprojects`; the MCP server's log names the "
        'languages.'
    )),
    ('CHANGELOG', (
        '- The directory mode of `check` and `report`, `pre-commit` and the pre-commit hook, `safe_write`, '
        '`headrace rules check`, and `headrace init` cover every project language; when C++ is a project language'
        ' but not the primary, a `.h` header outside every C++ sub-project is left out (C++ includes of it '
        'still resolve, and a check of it alone says so in `skipped_checks`).'
    )),
    ('CHANGELOG', (
        '- Go imports resolve into another module of the repository through go.work (use, replace) and the '
        'local replace directives of go.mod; the longest module path wins among the modules the importer '
        'sees, and the MCP tool `check_dependency` resolves them the same way.'
    )),
    ('CHANGELOG', (
        "- PHP imports resolve through the importer's own Composer package, the packages enclosing it and "
        'their path repositories.'
    )),
    ('CHANGELOG', (
        '- Swift product dependencies resolve through `.package(path:)` and `.package(name:, path:)` '
        'dependencies.'
    )),
    ('CHANGELOG', (
        '- C++: each C++ sub-project root below the repository root reads its own compilation database (up to'
        ' 8, 64 MB in all), and its files look at its include, src, source, lib and root directories after '
        'their database roots.'
    )),
    ('CHANGELOG', (
        '- An edit of composer.json, Cargo.toml, pom.xml or a Gradle build or settings file alone rebuilds '
        'the scan results.'
    )),

)


def test_the_sentences_of_the_milestone_are_pinned():
    for doc, parts in SENTENCES:
        assert "".join(parts) in DOCS[doc].splitlines(), (doc, parts[0])


# ---------- every quoted output is produced by the source (review M4) ----------

def test_the_detection_bounds_and_their_warning_are_the_source_s():
    from headrace import detected_languages
    from headrace.detected_languages import DETECTION_STOPPED_EARLY
    quoted = f'"{DETECTION_STOPPED_EARLY}"'
    assert quoted in README and quoted in CHANGELOG
    assert DETECTION_STOPPED_EARLY.startswith("language detection stopped early (50000 directory entries, or 32 ")
    names = vars(detected_languages)
    assert 50000 in names.values() and 32 in names.values()


def test_the_rules_key_warning_is_the_source_s(tmp_path):
    from headrace.config import ConfigManager
    from headrace.config_infer import DETECTING_INSTEAD, INVALID_LANGUAGE
    from headrace.languages import LANGUAGE_TAKES
    quoted = "`" + INVALID_LANGUAGE.replace(LANGUAGE_TAKES, "<takes>").format(given="<given>") + "`"
    # a wrong language of the rules file is a refusal now (design K1, line A1): CONFIG quotes the sentence the Python
    # API and --language give, the CHANGELOG's released sections the warning of before
    assert quoted.replace(DETECTING_INSTEAD, "") in CONFIG and quoted in CHANGELOG
    opened, closed = LANGUAGE_TAKES.index("("), LANGUAGE_TAKES.index(")")
    assert "`" + LANGUAGE_TAKES[:opened + 1] + "<names>" + LANGUAGE_TAKES[closed:] + "`" in CONFIG
    fixed = _changelog.since("internal 0.1.2", "Fixed")  # said where it changed, [0.1.3]; [0.1.2] says what v0.1.2 shipped
    assert quoted in fixed and "(`'pyhton'`)" in CONFIG
    from headrace.languages import normalize_languages
    with pytest.raises(ValueError, match=r"^language should be a language name \(python, javascript, typescript, go, "
                                         r"java, kotlin, rust, php, csharp, swift, cpp, r\) or a list of them, "
                                         "not 'pyhton'$"):
        normalize_languages("pyhton")
    rules = tmp_path / ".headrace" / "rules.yaml"
    rules.parent.mkdir()
    rules.write_text("language: [typescript, go, Go]\n", encoding="utf-8")
    assert ConfigManager(tmp_path).get_languages() == ("typescript", "go")
    rules.write_text("language: 3\n", encoding="utf-8")
    assert ConfigManager(tmp_path).get_languages() == ()


def test_the_duplicate_suffixes_are_the_source_s():
    from headrace.checkers.duplication import subproject_suffix
    project_map = {"project_languages": ["typescript", "go"], "files": [],
                   "go_modules": {"": "example.com/a", "pkg/b": "example.com/b"}}
    suffix = subproject_suffix("pkg/b/config.go", "main.go", "go", project_map)
    assert suffix == " (sub-project pkg/b)"
    assert f"`pkg/b/config.go{suffix}`" in CONFIG and f"`pkg/b/y.go:3{suffix}`" in CONFIG
    assert subproject_suffix("pkg/b/config.go", "pkg/b/other.go", "go", project_map) == ""
    assert subproject_suffix("pkg/b/config.go", "main.go", "go", dict(project_map, project_languages=["go"])) == ""


def test_the_outside_note_with_several_languages_names_them():
    from headrace.skip_notes import RUST_FILE_OUTSIDE_RUST_PROJECT, outside_project_note
    assert outside_project_note(RUST_FILE_OUTSIDE_RUST_PROJECT, ("typescript", "go")) == (
        "all checks (the project languages are typescript and go; set --language typescript,go,rust to check Rust "
        "files)")
    assert ("the outside-project note of a file of another language names them and the `--language` list that adds "
            "the file's language") in CHANGELOG


def test_the_dropped_header_note_is_the_source_s():
    from headrace.skip_notes import DROPPED_HEADER_NOTE
    assert f'gives the skipped check "{DROPPED_HEADER_NOTE}"' in CONFIG


def test_the_api_names_of_the_several_languages_paragraph_exist():
    import inspect
    from headrace import subprojects
    from headrace.checkers.base import language_for_path
    from headrace.go_modules import go_package_dir
    assert len(inspect.signature(language_for_path).parameters) == 3
    assert language_for_path("svc/a.go", ["typescript", "go"], ()) == "go"
    assert language_for_path("objc/z.h", ["python", "cpp"], ("native",)) is None
    assert list(inspect.signature(go_package_dir).parameters) == ["import_path", "modules", "importer", "links"]
    for name in ("subproject_roots", "subproject_of", "subprojects_summary"):
        assert callable(getattr(subprojects, name)), name


def test_api_names_the_parameters_of_language_for_path():
    import inspect
    from headrace.checkers.base import language_for_path
    names = ", ".join(inspect.signature(language_for_path).parameters)
    assert names == "path, project_language, cpp_roots"
    assert f"`checkers.base.language_for_path({names})`" in " ".join(API.split())


def test_language_for_path_takes_the_languages_as_the_api_says():
    """docs/API.md: project_language is a language name or a list of them, the primary first (older-leftovers row
    L4). The order decides the primary: a .h header outside every C++ root is C++ only when cpp comes first, so a set,
    whose order is not the caller's, could make cpp the primary of a Python project. Mutant: the sentence back to
    'the set of them'"""
    from headrace.checkers.base import language_for_path
    assert "project_language a language name or a list of them, the primary first" in " ".join(API.split())
    assert "the set of them" not in API
    assert language_for_path("lib/x.h", ["python", "cpp"]) is None
    assert language_for_path("lib/x.h", ["cpp", "python"]) == "cpp"
    assert language_for_path("lib/x.h", ["python", "cpp"], ["lib"]) == "cpp"
    assert language_for_path("src/a.cpp", ["python", "cpp"]) == "cpp"
    assert language_for_path("src/a.cpp", "cpp") == "cpp"


def _unreleased_list(heading: str) -> list:
    """The entries of every subsection named heading above [0.1.2] ([Unreleased] and [0.1.3]: a later stream's
    [Unreleased] may hold a subsection of the same name first)"""
    return [line for line in _changelog.since("internal 0.1.2", heading).splitlines() if line.startswith("- ")]


def test_the_api_s_changed_language_words_are_under_changed_and_true_of_each_entry_point(tmp_path):
    """the Python API said what a language takes once before (not int): its new words are a change (Changed), and the
    entry quotes what rules_for_language, Headrace(language=...) and normalize_languages raise, checked by a run"""
    from headrace.languages import normalize_languages
    assert not any("Python API" in line for line in _unreleased_list("Fixed") if "wrong `language` key" in line)
    entry = next(line for line in _unreleased_list("Changed") if "`LanguageValueError`" in line)
    assert "`Headrace.rules_for_language`" in entry
    (tmp_path / "main.py").write_text("VALUE = 1\n", encoding="utf-8")
    guard = Headrace(str(tmp_path), baseline=False)
    names = "python, javascript, typescript, go, java, kotlin, rust, php, csharp, swift, cpp, r"
    for call, words in (
            (lambda: Headrace(str(tmp_path), language=5, baseline=False), "language should be <takes>, not a number"),
            (lambda: normalize_languages(["go", 3]), "language should be <takes>, not a list holding a number"),
            (lambda: guard.rules_for_language(5), "language should be <one>, not a number"),
            (lambda: guard.rules_for_language(None), "language should be <one>, not null"),
            (lambda: guard.rules_for_language(["go"]), "language should be <one>, not a list")):
        assert f"`{words}`" in entry
        with pytest.raises(ValueError) as raised:
            call()
        assert str(raised.value) == words.replace("<takes>", f"a language name ({names}) or a list of them").replace(
            "<one>", f"a language name ({names})")
    assert "`<one>` is `a language name (<names>)`" in entry
