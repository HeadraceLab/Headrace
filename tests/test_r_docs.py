"""The public documents describe the R support the way the code behaves (design section 13; review round 1, F16 and
F22; decisions Addenda 6-9): GUIDE.md, CONFIG.md, docs/API.md, docs/CHANGELOG.md, docs/TESTING.md and
docs/CONTRIBUTING.md, as tests/test_cpp_docs.py and the other language docs tests do for theirs.

Each statement is pinned literally, together with the code it describes where the code holds the value (a message
constant, a default, a list), so that a change of either side fails here. Each docstring names the mutant (an edit
of the document or the code) the test catches.
"""
import re
from pathlib import Path
from typing import Dict, Optional, get_type_hints

import _changelog

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
TESTING = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
CONTRIBUTING = (ROOT / "docs" / "CONTRIBUTING.md").read_text(encoding="utf-8")


def _unreleased() -> str:
    return _changelog.section("internal 0.1.2")


def _entry(text: str, opening: str) -> str:
    """The bullet of a document that begins with opening"""
    start = text.index("\n- " + opening) + 1
    end = text.find("\n", start)
    return text[start:end if end >= 0 else len(text)]


# ---------- docs/CHANGELOG.md ----------

def test_the_arrow_entry_names_the_multi_language_presentation():
    """A repository that becomes multi-language when R is detected (Apache Arrow) gains the multi-language
    presentation: the suffix of a duplicate in another sub-project, written as duplication.subproject_suffix writes
    it, and the summary keys languages and subprojects (decisions Addendum 8, regression ruling; review F41, F44).
    Mutant: the clause left out of the entry"""
    from headrace.checkers import duplication
    entry = _entry(_unreleased(), "Language detection with R:")
    assert "Apache Arrow (`r/DESCRIPTION`) beside C++" in entry
    assert "gains the multi-language presentation" in entry
    assert "`(sub-project <root>)`" in entry and "`languages` and `subprojects`" in entry
    assert 'f" (sub-project {theirs})"' in Path(duplication.__file__).read_text(encoding="utf-8")


# ---------- CONFIG.md section 14 and docs/API.md: the r section ----------

# ---------- GUIDE.md ----------

def test_the_mcp_table_names_every_type_explain_violation_explains():
    """The explain_violation row of the GUIDE's MCP tool table names each type of VIOLATION_EXPLANATIONS, the four R
    types and duplicate_content among them, in the tool's order (review F15). Mutant: a type left out of the row"""
    from headrace.tools.explain_tools import ExplainViolationTool
    row = next(line for line in README.splitlines() if line.startswith("| `explain_violation` |"))
    named = re.findall(r"`([a-z_]+)`", row.split("violations and how to fix them")[0])[1:]
    assert named == list(ExplainViolationTool.VIOLATION_EXPLANATIONS)


# ---------- docs/API.md ----------

def _signature(function) -> str:
    """name(parameter, parameter=default, ...) of a method, self left out, defaults by repr"""
    import inspect
    parts = []
    for parameter in list(inspect.signature(function).parameters.values())[1:]:
        empty = parameter.default is inspect.Parameter.empty
        parts.append(parameter.name if empty else f"{parameter.name}={parameter.default!r}")
    return f"{function.__name__}({', '.join(parts)})"


def test_the_index_methods_are_documented_with_their_signatures():
    """docs/API.md writes each public method of RPackageIndex the R rules use with its parameters as the code has
    them: undeclared with attached (rework Y) and the tidyverse sentence, own_package and is_manual_document of the
    evaluation rulings (review F34; Addenda 8 (1) and 9). Mutants: a parameter left out of the document; a method
    renamed in the code"""
    from headrace.r_packages import RPackageIndex
    paragraph = next(line for line in API.splitlines() if line.startswith("`headrace.r_packages` holds"))
    assert _signature(RPackageIndex.undeclared) == "undeclared(imp, importer, form='::', attached=())"
    assert "`undeclared(imp, importer, form=\"::\", attached=())`" in paragraph
    assert "one of the packages the tidyverse installs (`TIDYVERSE_INSTALLS`) when the sub-project declares " \
           "`tidyverse` or `attached` (the packages the file attaches) holds it" in paragraph
    assert _signature(RPackageIndex.own_package) == "own_package(path)"
    assert "`own_package(path)`" in paragraph
    assert _signature(RPackageIndex.is_manual_document) == "is_manual_document(path)"
    assert "`is_manual_document(path)`" in paragraph


def test_the_r_saves_field_records_a_save_whose_path_is_not_literal():
    """r_saves records a save of a path that is not literal with the path null, as r_loads does (review F35).
    Mutant: the sentence limited to literal paths"""
    from headrace.r_symbols import r_symbols
    saves = r_symbols("saveRDS(x, p)\nsave(a, file = f)\nsaveRDS(y, 'out/y.rds')\n", "a.R").saves
    assert [(save[0], save[1]) for save in saves] == [("saveRDS", None), ("save", None), ("saveRDS", "out/y.rds")]
    assert "`r_saves` (`[kind, path, [names], line]` for `save(..., file =)`, `saveRDS()`, and `write_rds()`, the " \
           "path `null` when it is not literal)" in API


def _names(text: str) -> list:
    return re.findall(r"`([\w.]+)\(\)`", text)


def test_the_read_only_rule_names_each_writers_path_position():
    """CONFIG.md section 14 names the writers whose path is the second positional argument, those whose path is the
    first, those read by name alone, and the names of the path arguments, as checkers.r_structure.WRITE_PATHS has
    them (review F36). Mutants: the earlier "first positional argument" text; a writer moved in WRITE_PATHS"""
    from headrace.checkers.r_structure import WRITE_PATHS
    paragraph = next(line for line in CONFIG.splitlines() if line.startswith("`read_only` lists directories"))
    assert "first positional argument or as" not in paragraph
    second = paragraph.split("the second positional argument of ")[1].split(";")[0]
    first = paragraph.split("the first of ")[1].split(";")[0]
    named = paragraph.split("by name alone for ")[1].split("), and also built")[0]
    assert sorted(_names(second)) == sorted(name for name, (_, at) in WRITE_PATHS.items() if at == 1)
    assert sorted(_names(first)) == sorted(name for name, (_, at) in WRITE_PATHS.items() if at == 0)
    assert sorted(_names(named)) == sorted(name for name, (_, at) in WRITE_PATHS.items() if at is None)
    argument_names = sorted({parameter for parameter, _ in WRITE_PATHS.values()})
    assert "by the name of its path argument (" + ", ".join(f"`{n}`" for n in argument_names[:-1]) + \
           f", or `{argument_names[-1]}`" in paragraph


# ---------- CONFIG.md sections 1, 5 and 14 ----------

def test_init_writes_the_inferred_naming_for_cpp_and_r():
    """Section 1 names both languages whose written naming takes the project's own styles, the ones
    ConfigInferrer._naming_and_decided infers for (review F37): the family rows whose naming_inferred is set (the
    table of languages, since lang-guard-family cluster C9). Mutants: the paragraph naming C++ alone; R dropped from
    the inference table"""
    from headrace.language_table import FAMILY_ROWS
    assert [row.name for row in FAMILY_ROWS if row.naming_inferred] == ["cpp", "r"]
    assert "for a C++ project, the written `naming` also takes the styles the project's own code uses (section 3). " \
           "For an R project, the written `naming` takes the styles the project's own code uses as well (section 3)." \
        in CONFIG


def test_section_5_says_r_skips_no_common_name(tmp_path):
    """Two files of one package's R/ defining setup are duplicates under the default skip_common_names: true, and
    section 5 says R skips no common name, in the skip_common_names row and the Skipped bullet (review F38).
    Mutants: R left out of the row; the R clause left out of the bullet"""
    from headrace import Headrace
    files = {"DESCRIPTION": "Package: pkg\nVersion: 0.1\n", "R/a.R": "setup <- function() 1\n",
             "R/b.R": "setup <- function() 2\n"}
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    messages = [v.message for v in Headrace(str(tmp_path), language="r").check_file("R/a.R").violations
                if v.type == "duplication"]
    assert messages == ["function name 'setup' is already defined in other files: R/b.R"]
    row = next(line for line in CONFIG.splitlines() if line.startswith("| `skip_common_names` |"))
    assert "for R: none, since every top-level function of one namespace is loaded into it" in row
    bullet = next(line for line in CONFIG.splitlines() if line.startswith("- Skipped: in Python and JS/TS"))
    assert "as described above; R skips class members and nested functions);" in bullet


def test_the_implicit_global_check_covers_scripts_outside_r_and_the_tests():
    """The implicit-global check reads neither a package's R/ nor the test files (checkers.r_structure: not
    package_code and not is_test_path); CONFIG.md section 14 and the CHANGELOG say both are outside it (review F39).
    Mutants: the earlier sentences, readable as covering the test files"""
    import inspect
    from headrace.checkers import r_structure
    assert 'get("enabled") and not package_code and not is_test_path(rel)' in inspect.getsource(r_structure)
    assert "The check covers the R scripts outside a package's `R/` directory and outside the test files," in CONFIG
    assert "an R script outside a package's `R/` and outside the tests that uses a name" in CHANGELOG


# ---------- docs/TESTING.md and docs/CONTRIBUTING.md ----------

def test_the_testing_paragraph_names_every_r_test_file():
    """The R paragraph of docs/TESTING.md names each tests/test_r_*.py file, the ones of the integration, the reworks
    and review round 1 included (review F40, F16). Mutant: a file left out of the paragraph (a new R test file
    added without naming it there)"""
    paragraph = next(line for line in TESTING.splitlines() if line.startswith("R is read by Headrace's own reader"))
    named = set(re.findall(r"`tests/(test_r_\w+\.py)`", paragraph))
    on_disk = {path.name for path in (ROOT / "tests").glob("test_r_*.py")}
    assert on_disk - named == set()
    assert named - on_disk == set()


def test_the_changelog_names_the_r_entry_fields_and_the_test_patterns():
    """The R support entry names each R field of a scan entry (file_info.R_FIELDS), and the R test-file entry says
    that test_presence.patterns replaces the default test names of R files, as coverage_languages applies it (review
    F42). Mutants: a field left out of the entry; the patterns clause left out"""
    import inspect
    from headrace.checkers import coverage_languages
    from headrace.file_info import R_FIELDS
    support = _entry(_unreleased(), "R support, the family and its resolution")
    fields = support.split("each R entry of a scan result carries ")[1].split(";")[0]
    assert re.findall(r"`(r_\w+)`", fields) == list(R_FIELDS)
    # as docs/API.md describes them (round 2 G21): r_free_names absent above 4,000 names, two fields only with a value
    assert "`r_free_names` (absent above 4,000 names)" in fields
    assert "`r_opaque_from` (when it has a value)" in fields and "`r_test_framework` (when it has a value)" in fields
    assert 'self.patterns is not None and language_family(self.language) == "r"' in \
        inspect.getsource(coverage_languages)
    tests_entry = _entry(_unreleased(), "R test-file check")
    assert "`test_coverage.patterns` replaces these names for R files as it does for the other languages" in tests_entry


def test_the_changelog_says_every_scan_result_carries_r_packages(tmp_path):
    """A scan of a project without R files carries r_packages with the empty model, which the CHANGELOG says, as
    docs/API.md does (review F48). Mutant: the sentence left out"""
    from headrace import Headrace
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    assert Headrace(str(tmp_path)).scan_project()["r_packages"] == {"subprojects": {}, "workdirs": [], "loose": 0}
    support = _entry(_unreleased(), "R support, the family and its resolution")
    assert 'every scan result carries `r_packages`, `{"subprojects": {}, "workdirs": [], "loose": 0}` when it ' \
           "holds no R file" in support


def test_the_project_root_paragraph_says_any_description_marks_the_root(tmp_path):
    """A DESCRIPTION of any kind (an Octave package's, with no R file near it) is a root marker of the third tier,
    which the GUIDE's Project root item says in those words (review F45: accepted and documented). Mutant: the
    clause left out"""
    from headrace.project_roots import FAMILY_ROOT_MARKERS, _marked_root
    assert {"DESCRIPTION", "renv.lock", "*.Rproj", "_targets.R"} <= set(FAMILY_ROOT_MARKERS)
    (tmp_path / "x" / "sub").mkdir(parents=True)
    (tmp_path / "x" / "DESCRIPTION").write_text("Name: octpkg\n", encoding="utf-8")
    (tmp_path / "x" / "sub" / "foo.py").write_text("x = 1\n", encoding="utf-8")
    assert _marked_root(tmp_path / "x" / "sub" / "foo.py") == (tmp_path / "x").resolve()
    assert "never splits a project. A `DESCRIPTION` of any kind counts as an R project file here, R or not." in README


def test_a_root_description_beside_package_json_keeps_the_js_files_checked(tmp_path):
    """A root DESCRIPTION with an R file beside a package.json makes the project R, and its JS files are still
    scanned and checked; the CHANGELOG's detection entry says it in those words (review F47). Mutant: the clause left
    out. A lone renv.lock or *.Rproj beside a package.json leaves JavaScript/TypeScript primary with R second, and
    the entry says so (round 2 G11). Mutant: the earlier entry naming renv.lock and *.Rproj among the files that
    make the project R"""
    from headrace import Headrace
    from headrace.utils import detect_language
    for marker in ("renv.lock", "app.Rproj"):
        lone = tmp_path / marker
        for rel, text in {"package.json": "{}\n", marker: "{}\n", "a.R": "x <- 1\n", "index.js": "x = 1\n"}.items():
            (lone / rel).parent.mkdir(parents=True, exist_ok=True)
            (lone / rel).write_text(text, encoding="utf-8")
        assert Headrace(str(lone)).languages == ("javascript", "r")
    tmp_path = tmp_path / "pkg"
    files = {"package.json": "{}\n", "DESCRIPTION": "Package: pkg\nVersion: 0.1\n", "NAMESPACE": "",
             "R/fix.R": "fix <- function() 1\n", "srcjs/main.js": "function main() { return 1 }\n"}
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    assert detect_language(tmp_path, gitignore=None) == "r"
    paths = {entry["path"] for entry in Headrace(str(tmp_path)).scan_project()["files"]}
    assert {"srcjs/main.js", "R/fix.R"} <= paths
    entry = _entry(_unreleased(), "Language detection with R:")
    assert ("a root `DESCRIPTION` or `_targets.R` with an `.R` file beside a `package.json` makes the project R, whose "
            "JS/TS files are scanned and checked as before, while a lone `renv.lock` or `*.Rproj` beside one comes "
            "after the other languages' project marker files (before the C++ Make and Bazel files), so "
            "JavaScript/TypeScript stays the primary language and R joins it as a second language.") in entry


# ---------- GUIDE.md: the R row, the R paragraph and the Known-limitations item (F16, F22) ----------

def _cells(row: str) -> list:
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def _ticked(text: str) -> list:
    return re.findall(r"`([^`]+)`", text)


def test_the_readme_r_row_names_the_suffixes_and_the_markers():
    """The R row of the language table: the script and document suffixes of languages.R_SUFFIXES, the marker files of
    source_walk.R_MARKER_FILES, and the places in DETECTION_ORDER: the strong markers between the composer.json
    entry and package.json, renv.lock and *.Rproj after the other families and before the C++ Make and Bazel entry
    (decisions Addendum 12, rework R2); the CHANGELOG says the same (round 2 G19). Mutants: a suffix or a marker left
    out of the code or the row; r moved in the order; a document without the C++ clause"""
    from headrace.languages import R_DOCUMENT_SUFFIXES, R_SOURCE_SUFFIXES
    from headrace.source_walk import R_MARKER_FILES, R_STRONG_MARKER_FILES
    from headrace.utils import DETECTION_ORDER
    row = next(line for line in README.splitlines() if line.startswith("| R |"))
    files, markers, checks = _cells(row)[1:4]
    assert _ticked(files) == list(R_SOURCE_SUFFIXES) + list(R_DOCUMENT_SUFFIXES)
    assert _ticked(markers)[:4] == ["DESCRIPTION", "renv.lock", "_targets.R", "*.Rproj"]
    assert {"DESCRIPTION", "renv.lock", "_targets.R"} <= set(R_MARKER_FILES)
    order = [language for language, _ in DETECTION_ORDER]
    assert order.index("php") < order.index("r") < order.index("javascript")
    assert len(order) - 1 - order[::-1].index("r") > order.index("rust")
    assert R_STRONG_MARKER_FILES == ("DESCRIPTION", "_targets.R")
    assert ("a `DESCRIPTION` or `_targets.R` comes directly after the PHP `composer.json` with an `autoload` table, "
            "and before `package.json`; a `renv.lock` or `*.Rproj` alone comes after the other languages' project "
            "marker files, before the C++ Make and Bazel files") in markers
    assert order[-2:] == ["r", "cpp"]
    entries = {opening: _entry(_unreleased(), opening) for opening in ("R support, the family", "R detection order:")}
    assert "a `renv.lock` or `*.Rproj` alone after the other languages' project marker files, before the C++ Make " \
           "and Bazel files" in entries["R support, the family"]
    assert "places R after the other languages' project marker files, before the C++ Make and Bazel files, so" \
        in entries["R detection order:"]
    assert "undeclared packages" in checks and "the R structure checks of the `r` section" in checks


def test_the_known_limitations_item_describes_the_reader():
    """The GUIDE's "R recognition is approximate" item, one statement at a time, against the reader: pacman::p_load
    and lapply(..., library, character.only = TRUE) record no package beyond pacman; filter(df, x > cutoff) reads
    cutoff as a column; .Rprofile stays outside the scan; an upper-case document suffix is no R suffix (review
    F22). Mutants: a sentence of the item changed; the reader recording p_load's packages"""
    from headrace.languages import R_SUFFIXES
    from headrace.r_symbols import r_symbols
    item = next(line for line in README.splitlines() if "**R recognition is approximate**" in line)
    for phrase in ("a line break ends a statement unless the line ends in an operator or a comma, a bracket is open",
                   "so a package attached through `pacman::p_load()` or `lapply(pkgs, library, character.only = "
                   "TRUE)` is read as an ordinary call, outside the undeclared-package warning and the package edges",
                   "so a global a script uses there (`filter(df, x > cutoff)`) stays outside the check",
                   "counts as a targets file target, a heuristic of that idiom",
                   "`.Rprofile` is session configuration and stays outside the scan, and so do documents with "
                   "upper-case suffixes (`.RMD`, `.QMD`)"):
        assert phrase in item, phrase
    packages = r_symbols("pacman::p_load(dplyr)\nlapply(pkgs, library, character.only = TRUE)\n", "a.R").packages
    assert [package.name for package in packages] == ["pacman"]
    assert ".RMD" not in R_SUFFIXES and ".QMD" not in R_SUFFIXES and ".Rmd" in R_SUFFIXES


def test_the_rprofile_stays_outside_the_scan(tmp_path):
    """A project's .Rprofile is no scanned file (GUIDE Known limitations). Mutant: .Rprofile read as R"""
    from headrace import Headrace
    (tmp_path / "renv.lock").write_text("{}\n", encoding="utf-8")
    (tmp_path / "run.R").write_text("x <- 1\n", encoding="utf-8")
    (tmp_path / ".Rprofile").write_text("options(a = 1)\n", encoding="utf-8")
    paths = {entry["path"] for entry in Headrace(str(tmp_path), language="r").scan_project()["files"]}
    assert "run.R" in paths and ".Rprofile" not in paths


# ---------- CONFIG.md sections 3 and 14 ----------

def test_section_3_gives_the_r_naming_defaults():
    """The R defaults of section 3 are NamingChecker's for r, which reads them from the table of languages (stage S5).
    Mutant: a default changed on either side"""
    from headrace.checkers.naming import NamingChecker
    import inspect
    from headrace import language_table as naming
    source = inspect.getsource(naming)
    assert '{"files": "snake_case|kebab-case", "classes": "PascalCase", "functions": "snake_case",' in source
    assert '"variables": "snake_case", "constants": None}' in source
    assert NamingChecker is not None
    assert ("`files` is `snake_case|kebab-case`, `classes` (R6, Reference, S4, and S7 classes) is `PascalCase`, "
            "`functions` and `variables` are `snake_case`, and `constants` is not checked") in CONFIG


def test_section_14_quotes_the_messages_of_the_checks():
    """Each message of the r section that CONFIG.md section 14 quotes is the source constant, filled in as the check
    fills it; the _targets.R messages live in r_targets since rework R1-P. Mutant: a message changed in the code (or
    in the document) alone"""
    from headrace.checkers import r_structure as s
    from headrace.checkers import r_targets as t
    quoted = [s.RENV_MESSAGE, s.GITIGNORED_MESSAGE.format(directory="output/"),
              s.SOURCE_MESSAGE.format(entries="run.R"), t.TARGETS_MESSAGE, t.TARGETS_READS_MESSAGE]
    for message in quoted:
        assert message in CONFIG, message
    assert s.MISSING_ENTRY_MESSAGE.format(path="run.R") in CONFIG
    assert s.ARTIFACT_MESSAGE.split("{")[0] in CONFIG


def test_section_14_template_table_matches_the_templates():
    """The template table of section 14 against rule_templates_r: the entry points, the read-only directories, the
    artifact directories and the require keys of each template. Mutant: a template value changed in the code
    alone"""
    from headrace.rule_templates_r import R_TEMPLATE_CONFIGS
    table = {}
    for line in CONFIG.splitlines():
        if line.startswith("| `r.") or line.startswith("| `layers`") or line.startswith("| `forbidden_patterns`"):
            cells = _cells(line)
            table[cells[0].strip("`")] = dict(zip(("r_package", "r_targets", "r_pipeline"), cells[1:]))
    for name, _, config in R_TEMPLATE_CONFIGS:
        r = config["r"]
        entries = r.get("entry_points")
        assert (_ticked(table["r.entry_points"][name]) == entries) if entries else \
            table["r.entry_points"][name] == "none"
        read_only = r.get("read_only")
        assert (_ticked(table["r.read_only"][name]) == read_only) if read_only else table["r.read_only"][name] == "none"
        assert _ticked(table["r.artifacts.allowed"][name]) == r["artifacts"]["allowed"]
        assert _ticked(table["r.numbered_files"][name])[:1] == r["numbered_files"]
        assert ("on" if r.get("targets_file") else "off") == table["r.targets_file"][name]
        assert ("on" if r.get("implicit_globals", {}).get("enabled") else "off") == table["r.implicit_globals"][name]
        assert ("on" if r.get("file_targets") else "off") == table["r.file_targets"][name]


# ---------- docs/API.md and docs/CONTRIBUTING.md ----------

def test_the_api_names_the_r_templates_and_types():
    """docs/API.md: generate_rules(template=None), init_project(root, force=False, template=None, enforcement=True), the four R
    violation types on Violation.type, and the three R framework templates, against the code. Mutant: a signature
    changed in the code alone"""
    import inspect
    from headrace import Headrace
    from headrace.cli_commands import init_project
    from headrace.rule_ui import RuleUI
    # Compared as objects, not as printed text: from Python 3.14 on inspect prints Optional[str] as str | None
    assert [(name, p.default) for name, p in inspect.signature(Headrace.generate_rules).parameters.items()] == [
        ("self", inspect.Parameter.empty), ("template", None), ("layers_from", "auto"), ("proposals", True)]
    assert get_type_hints(Headrace.generate_rules) == {"template": Optional[str], "layers_from": str, "proposals": bool,
                                                       "return": Dict}
    assert "| `generate_rules(template=None, layers_from=\"auto\", proposals=True) -> Dict` |" in API
    # enforcement: init --no-enforcement (ruling V6, 2026-11-13); layers_from (design A7); single_file (D3, R1);
    # schema: init --schema (Q7 d); proposals (init-paths)
    assert list(inspect.signature(init_project).parameters) == ["root", "force", "template", "enforcement",
                                                                  "layers_from", "single_file", "schema", "proposals"]
    assert ("`init_project(root, force=False, template=None, enforcement=True, layers_from=\"auto\", "
            "single_file=False, schema=False, proposals=True)`") in API
    assert "script_structure, implicit_global, side_effect, artifact_placement" in API
    names = [template.name for template in RuleUI.TEMPLATES]
    assert {"r_standard", "r_package", "r_targets", "r_pipeline"} <= set(names)
    assert "The templates `r_package`, `r_targets`, and `r_pipeline` (category `framework`" in API


def test_contributing_names_the_r_docs_test():
    """CONTRIBUTING step 7 lists tests/test_r_docs.py among the language docs tests (review F16). Mutant: the file
    left out"""
    assert "`tests/test_swift_docs.py` do (`tests/test_r_docs.py` does the same for R)" in CONTRIBUTING


# ---------- docs/CHANGELOG.md: forbidden patterns ----------

def test_the_custom_pattern_line_holds_for_r_files(tmp_path):
    """An entry of forbidden_patterns.custom without languages matches an .R file and the R chunk of a document,
    not its prose, as the CHANGELOG's Changed line says (review F22). Mutant: the R families left out of the
    default languages"""
    from headrace import Headrace
    line = "- `forbidden_patterns.custom`: an entry without `languages` now matches `.R` and `.r` files and the R " \
           "chunks of R Markdown and Quarto documents too."
    assert line in _unreleased()
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(
        "forbidden_patterns:\n  custom:\n    - {id: no-browser, regex: 'browser\\(', message: no browser}\n", encoding="utf-8")
    (tmp_path / "a.R").write_text("f <- function() browser()\n", encoding="utf-8")
    (tmp_path / "b.Rmd").write_text("Call browser( in prose.\n\n```{r}\nbrowser()\n```\n", encoding="utf-8")
    guard = Headrace(str(tmp_path), language="r")
    assert [v.line for v in guard.check_file("a.R").violations if v.type == "pattern"] == [1]
    assert [v.line for v in guard.check_file("b.Rmd").violations if v.type == "pattern"] == [4]


def test_section_14_says_the_project_findings_honour_scope_and_exemptions():
    """CONFIG.md section 14 says that the project and artifact findings leave out the files the checks leave out, the
    requirements aside, as core_directory._with_project_findings filters them (decisions Addendum 11, D1). Mutant: the
    sentence left out"""
    from headrace.core_directory import REQUIREMENT_FILES
    assert REQUIREMENT_FILES == ("renv.lock", ".gitignore")
    assert "A finding on a file the checks leave out (outside `scope`, named by an exemption or by " \
           "`ignore_patterns`, or ignored by `.gitignore`, section 10) is left out as well" in CONFIG


def test_section_14_says_how_report_counts_the_project_files():
    """CONFIG.md section 14 and the CHANGELOG describe report's project_findings key, and the quoted verdict is the
    one cli_report writes (decisions Addendum 11, D2). Mutant: the verdict wording changed in the code alone"""
    from headrace.cli_report import _verdict_text
    results = [{"file": "scripts/load.R", "go_ahead": False, "violations": [1]},
               {"file": "renv.lock", "go_ahead": False, "violations": [1], "project": True},
               {"file": ".gitignore", "go_ahead": False, "violations": [1], "project": True},
               {"file": "results.rds", "go_ahead": True, "violations": [1], "project": True}]
    verdict = _verdict_text(results)
    assert verdict == "❌ 1 file does not pass: scripts/load.R; 3 project findings (renv.lock, .gitignore, results.rds)"
    assert f"(`{verdict}`)" in CONFIG
    assert "In `report`, `total_files` and `failed_files` count the source files, and the summary adds " \
           "`project_findings`" in CONFIG
    assert "under `project_findings` in its summary" in CHANGELOG


def test_section_14_says_where_the_entry_point_finding_shows():
    """The source() finding of r.entry_points comes with every check of the file (RStructureChecker.check), no longer
    as a project finding of directory mode; section 14, the GUIDE and the CHANGELOG say so, and the pre-commit
    check applies the artifact rule to the staged paths that are no source files (decisions Addendum 17, which
    replaces Addendum 11 D3). Mutants: the earlier "project findings as well" sentence kept; the source() calls
    reported by project_findings again"""
    import inspect
    from headrace.checkers import r_structure
    assert "found += self._entry_point(rel, symbols)" in inspect.getsource(r_structure.RStructureChecker.check)
    assert "sources" not in inspect.getsource(r_structure.project_findings).split('"""')[2]
    assert "project findings as well" not in CONFIG
    assert "The findings of an R file (top-level statements, `_targets.R`, numbered files, implicit globals, side " \
           "effects, and the `source()` calls outside the entry points) come with every check of the file: `check`, " \
           "`check_file`, `check_new_code`, `pre_flight_check`, `safe_write`, and the pre-commit check; a generated " \
           "file gets the `source()` findings only." in CONFIG
    assert "With `entry_points`, each `source()`, `sys.source()`, `tar_source()`, or directory loader in another R " \
           "file, test files and R Markdown and Quarto documents (which an entry point renders) aside, is a " \
           "`script_structure` error of that file at its line: `only run.R may source() files; call functions " \
           "instead`, with the suggestion \"define functions in this file and call them from the entry point\"." in CONFIG
    assert "and the pre-commit check applies it to each staged path that is no source file" in CONFIG
    assert "every check of an R file reports a `source()` call outside the entry points, and the pre-commit hook " \
           "applies the artifact rule to the staged paths that are no source files" in README
    assert "R entry points in every check of the file:" in _unreleased()


def test_section_14_describes_the_template_header():
    """Section 14 names the template on the header's first line and keeps the naming note on the second (end-to-end
    campaign 1, P-018), and the R rows (decisions Addendum 11, D7). Mutant: the earlier "starts with a header line"
    text"""
    assert "The first line of the rules file's header names the template, `# Headrace rules file, created by headrace " \
           "init from the template r_package`, and the second keeps the naming note, `# Template: r_package (headrace " \
           "init --template r_package); naming as inferred from the project`, and the header describes the `r` " \
           "section and the `variables` key of `naming` when the rules hold them" in CONFIG


def test_rules_check_levels_of_the_r_section_are_documented():
    """CONFIG section 1 lists an unknown key of the r section among the warnings and a wrong value among the errors,
    section 14 and the CHANGELOG say the same, as config_lint_problems.verdict_findings reports them (decisions
    Addendum 11, D8). Mutant: the earlier text naming both errors"""
    from headrace.cli_rules import R_UNKNOWN_KEY_TAIL
    assert R_UNKNOWN_KEY_TAIL == " is not a key of the r section, ignored"
    assert "- `warning`: an unknown key of the `r` section (`r.<key> is not a key of the r section, ignored`)" in CONFIG
    assert "a value of the wrong shape in the `r` section, once (section 14);" in CONFIG
    # a wrong value is a refusal since design K1, line A1, as the program does; an unknown key stays a warning
    assert ("A key with a value of the wrong shape, and a section that is not a mapping, are a refusal") in CONFIG
    assert "reports each of its unknown keys once, as a warning, and each of its wrong values once, as an error" \
        in CHANGELOG
