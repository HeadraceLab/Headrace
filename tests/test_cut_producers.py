"""The producers of the record of a cut (design K3, "a reader's cut is recorded once and named in the result", its
second commit, and the fourth): every place that said a check ran on less in a sentence of its own hands the one
record instead (result_notes.Cut), whose note is that sentence, word for word; and the exemption gate drops a cut by
the KIND names of its checks, never by the beginning of its text.

What is held here, producer by producer: the record each one hands (its cause, its rule, its checks by KIND name, the
file or the source it names, its line, limit and measure) and that its note is the sentence of before; and, for all of
them, that a cut names its checks by the words the exemptions use (core_findings.EXEMPTIBLE).
"""
import ast
from pathlib import Path

import pytest

from headrace import budgets
from headrace.budgets import (NotUsed, QualifiedWeight, Where, checks_of, over_budget_words, say_over_budget,
                              symbols_of_another_file)
from headrace.core_findings import EXEMPTIBLE
from headrace.guard import Headrace
from headrace.repository_files import FILE_KINDS, read_repository_file
from headrace.result_notes import Cut, check_in_hand, cuts_in_hand, notes_in_hand

from cycle_commits import git, git_env  # noqa: F401  (git_env: a fixture)

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
# The checks a cut leaves short when an import is not resolved or not recorded
IMPORTS = ("dependency", "dependency_cycle")
_CAP = 1048576  # the read cap of a Swift manifest and of a pnpm-workspace.yaml (repository_files.FILE_KINDS)


# ---------- budgets: a budget a manifest reached ----------

# (row, kind, the manifest shown, what is not used, held, the checks its cut leaves short)
MANIFEST_BUDGETS = (
    ("swift bound arrays", "", "Package.swift", "its targets are not used to resolve Swift imports", _CAP, IMPORTS),
    ("xcode model", "", "App.xcodeproj/project.pbxproj", "its targets are not used to resolve Swift imports", None,
     IMPORTS),
    ("yaml aliases", "pnpm-workspace.yaml", "pnpm-workspace.yaml",
     "its workspace packages are not used to resolve JS/TS imports", _CAP, IMPORTS),
)


@pytest.mark.parametrize("row, kind, shown, consequence, held, checks", MANIFEST_BUDGETS,
                         ids=[row[0] for row in MANIFEST_BUDGETS])
def test_a_budget_a_manifest_reached_is_handed_as_its_record(row, kind, shown, consequence, held, checks):
    with check_in_hand():
        say_over_budget(shown, row, consequence, kind=kind, held=held)
        records, notes = cuts_in_hand(), notes_in_hand()
    assert records == (Cut(cause="budget", rule=row, words=over_budget_words(row, kind, None, held),
                           consequence=consequence, checks=checks, source=shown,
                           limit=budgets.limit(row, kind, held)),)
    assert notes == (f"{shown}: {over_budget_words(row, kind, None, held)}; {consequence}",)


def test_a_row_names_its_checks_and_a_row_of_another_file_s_reader_takes_them_from_it():
    assert checks_of("rust use trees") == IMPORTS
    assert checks_of("yaml aliases", "pnpm-workspace.yaml") == IMPORTS
    assert checks_of("yaml aliases", "rules file") == ()  # a rules file not loaded: every check
    assert checks_of("names", "segments", passed=["pattern"]) == ("pattern",)
    with pytest.raises(ValueError, match="passes the checks"):
        checks_of("qualified names")
    with pytest.raises(ValueError, match="none is passed"):
        checks_of("rust use trees", passed=("naming",))


def test_a_row_names_what_a_cut_leaves_short_when_its_part_cut_holds_something():
    """The row "#if depth" holds two sets for C++ (line K16 Qt): asked with holding=, checks_of gives the second, and the
    record is made with it; a thing or a kind the row does not name is an error, never a guess"""
    assert "holding" in budgets.Budget._fields, "the table holds one set of checks alone"
    assert checks_of("#if depth", "cpp") == ("duplication",)
    assert checks_of("#if depth", "cpp", holding="include") == ("duplication", "dependency_cycle")
    made = [budgets.over_budget_cut("src/a.h", "#if depth", "c", "cpp", at=66, own=True, holding=holding).checks
            for holding in ("", "include")]
    assert made == [("duplication",), ("duplication", "dependency_cycle")]
    for name, kind, holding in (("#if depth", "cpp", "class"), ("#if depth", "swift", "include"),
                                ("rust use trees", "", "include"), ("names", "segments", "include")):
        with pytest.raises(ValueError, match="names no checks for a cut that holds"):
            checks_of(name, kind, holding=holding)
    with pytest.raises(ValueError, match="none is passed"):  # a row of its own checks given others (k16qtd-2)
        checks_of("#if depth", "cpp", passed=("naming",), holding="include")


# ---------- budgets: another file too heavy to walk ----------

_WHERE = Where("a namespace or class path", "the namespace and class paths")
_DEFINITIONS = "its definitions are not used to tell the project's own functions from the dangerous calls"


def _refused_by(row, kind, measure=None):
    def walk(text):
        raise budgets._too_heavy(row, kind, measure, _WHERE)
    return walk


def _refused_by_qualified_weight(text):
    QualifiedWeight(10, _WHERE).add("a" * 200, "::")


# (the walk of the other file, its row, its limit, its measure)
TOO_HEAVY = (
    (_refused_by("names", "segments"), "names", 256, None),
    (_refused_by("names", "name", 3 * 1024 * 1024), "names", 1024 * 1024, 3 * 1024 * 1024),
    (_refused_by("names", "file", 20 * 1024 * 1024), "names", 16 * 1024 * 1024, 20 * 1024 * 1024),
    (_refused_by_qualified_weight, "qualified names", 16, 200),
)


@pytest.mark.parametrize("walk, row, limit, measure", TOO_HEAVY, ids=["segments", "name", "file", "qualified"])
def test_another_file_too_heavy_is_handed_as_its_record_with_the_checks_its_reader_passes(walk, row, limit, measure):
    with check_in_hand():
        refused = symbols_of_another_file(walk, "text", "src/other.cpp", _DEFINITIONS, checks=("pattern",))
        records, notes = cuts_in_hand(), notes_in_hand()
    assert isinstance(refused, NotUsed)
    assert records == (Cut(cause="budget", rule=row, words=refused.words, consequence=_DEFINITIONS,
                           checks=("pattern",), source="src/other.cpp", limit=limit, measure=measure),)
    assert notes == (f"src/other.cpp: {refused.words}; {_DEFINITIONS}",)
    with check_in_hand():  # a reader that keeps the refusal in a memo says it again, record and all
        refused.say()
        assert cuts_in_hand() == records


def test_the_reader_of_another_file_says_what_its_refusal_leaves_short():
    with pytest.raises(TypeError):
        symbols_of_another_file(_refused_by("names", "segments"), "text", "src/other.cpp", _DEFINITIONS)


def _calls(name):
    """(module, the constant checks= of the call) of every call of name in the package"""
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", None)) == name:
                given = next((keyword.value for keyword in node.keywords if keyword.arg == "checks"), None)
                yield str(path.relative_to(SRC)), ast.literal_eval(given) if given is not None else None


# Each reader of another file's symbols, and the checks it reads that file for: the definitions of the C++ files tell
# the project's own functions from the dangerous calls (pattern); the lints a Rust module allows are read by the naming
# check; the C++ naming styles are proposed for the naming check; a C++ part's bodies and a Swift module's @main tell
# whether a file needs a test (test_presence)
READERS_OF_ANOTHER_FILE = [
    ("checkers/coverage_languages.py", ("test_presence",)),
    ("checkers/coverage_languages.py", ("test_presence",)),
    ("config_infer.py", ("naming",)),
    ("core_families.py", ("pattern",)),
    ("rust_lints.py", ("naming",)),
]


def test_every_reader_of_another_file_passes_the_checks_it_reads_the_file_for():
    assert sorted(_calls("symbols_of_another_file")) == READERS_OF_ANOTHER_FILE


# ---------- repository_files: a file of a named kind not read ----------

# Each kind of file whose refusal is named in the result, and the checks its refusal leaves short: a manifest whose facts
# resolve imports, the file's layer dependencies and forbidden packages and the cycles on the edges its imports give;
# the declared packages of an R project, its undeclared ones; the R files the package build leaves out, the checks that
# tell package code from the rest or leave such a file out; a file that tells the project's languages, every check
NAMED_KINDS_CHECKS = {
    "cargo_manifest": IMPORTS, "go_mod": IMPORTS, "go_work": IMPORTS, "composer": IMPORTS, "msbuild": IMPORTS,
    "r_description": ("dependency",), "r_namespace": IMPORTS, "renv_lock": ("dependency",),
    "rbuildignore": ("dependency", "duplication", "test_presence"), "swift_manifest": IMPORTS, "pbxproj": IMPORTS,
    "compile_db": IMPORTS, "gradle_head": (), "solution": (), "detect_composer": (), "js_manifest": IMPORTS,
    "js_config": IMPORTS,
}
_CRATES = "its crates are not used to resolve Rust imports"


def test_every_named_kind_names_the_checks_its_refusal_leaves_short_and_its_name_is_its_key():
    assert {name: kind.checks for name, kind in FILE_KINDS.items() if kind.named} == NAMED_KINDS_CHECKS
    assert [name for name, kind in FILE_KINDS.items() if kind.name != name] == []


def test_a_file_of_a_named_kind_not_read_is_handed_as_its_record(tmp_path):
    (tmp_path / "Cargo.toml").write_text("x" * 11, encoding="utf-8")
    with check_in_hand():
        read = read_repository_file(tmp_path, "Cargo.toml", FILE_KINDS["cargo_manifest"]._replace(cap=10))
        records, notes = cuts_in_hand(), notes_in_hand()
    assert read.data is None
    assert records == (Cut(cause="not_read", rule="cargo_manifest", words="Cargo.toml is larger than 10 bytes",
                           consequence=_CRATES, checks=IMPORTS, source="Cargo.toml"),)
    assert notes == (f"Cargo.toml is larger than 10 bytes; {_CRATES}",)


def test_a_refusal_for_a_reason_is_its_record_and_a_caller_s_words_are_its_consequence(tmp_path):
    (tmp_path / "go.mod").mkdir()
    with check_in_hand():
        read_repository_file(tmp_path, "go.mod", FILE_KINDS["go_mod"], what="it is not used here")
        records, notes = cuts_in_hand(), notes_in_hand()
    assert records == (Cut(cause="not_read", rule="go_mod", words="cannot read go.mod: not a regular file",
                           consequence="it is not used here", checks=IMPORTS, source="go.mod"),)
    assert notes == ("cannot read go.mod: not a regular file; it is not used here",)


def test_a_refusal_of_a_kind_not_named_hands_nothing(tmp_path):
    (tmp_path / "rules.yaml").write_text("x" * 11, encoding="utf-8")
    with check_in_hand():
        read_repository_file(tmp_path, "rules.yaml", FILE_KINDS["rules_like"]._replace(cap=10))
        assert cuts_in_hand() == () and notes_in_hand() == ()


def _project(root, files):
    for rel, text in files.items():
        path = root / rel
        if text is None:
            path.mkdir(parents=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    return root


def test_the_records_the_detection_and_the_scan_s_map_keep_are_named_in_every_result_of_the_guard(tmp_path):
    """The detection reads the root's composer.json, the map's build reads it for the PHP autoload tables: each keeps
    the record of its refusal with what it built, and every result of the guard names both, each note once, inside a
    check and outside one"""
    root = _project(tmp_path / "p", {"composer.json": None, "src/A.php": "<?php\nnamespace App;\nclass A {}\n"})
    guard = Headrace(str(root))
    words = "cannot read composer.json: not a regular file"
    expected = [Cut(cause="not_read", rule="detect_composer", words=words,
                    consequence="its autoload tables are not used to tell the project's languages",
                    source="composer.json"),
                Cut(cause="not_read", rule="composer", words=words,
                    consequence="its autoload tables are not used to resolve PHP imports", checks=IMPORTS,
                    source="composer.json")]
    for result in (guard.check_file("src/A.php"), guard._checker.make_result("src/A.php", [])):
        assert sorted(result.skips, key=lambda record: record.rule) == sorted(expected, key=lambda record: record.rule)
        assert [result.skipped_checks.count(record.note()) for record in expected] == [1, 1]


# ---------- r_manifests: the patterns of an R manifest not used ----------

def test_the_patterns_of_an_r_manifest_not_used_are_handed_as_one_record_for_each_manifest(tmp_path):
    """A pattern that does not compile is not read as R reads it: one record for each manifest, its note the one of
    before, its rule and checks those of the manifest's kind of file (what the file not read would leave short)"""
    root = _project(tmp_path / "rpkg", {"DESCRIPTION": "Package: demo\nVersion: 0.1\n",
                                        "NAMESPACE": 'export(f)\nexportPattern("[[:nope:]]")\n',
                                        ".Rbuildignore": "(\n^data-raw$\n", "R/f.R": "f <- function(x) {\n  x\n}\n"})
    result = Headrace(str(root)).check_file("R/f.R")
    unread = "is not a regular expression Headrace can read"
    expected = [Cut(cause="not_as_language", rule="rbuildignore", source=".Rbuildignore",
                    words=f"1 pattern is not used: the pattern '(' {unread}",
                    checks=("dependency", "duplication", "test_presence")),
                Cut(cause="not_as_language", rule="r_namespace", source="NAMESPACE",
                    words=f"1 pattern is not used: the exportPattern '[[:nope:]]' {unread}", checks=IMPORTS)]
    assert [record for record in result.skips if record.cause == "not_as_language"] == expected
    assert [result.skipped_checks.count(record.note()) for record in expected] == [1, 1]
    assert expected[0].note() == f".Rbuildignore: 1 pattern is not used: the pattern '(' {unread}"


# ---------- the Rust carrier: a use tree past its budget ----------

_TREE = "::".join(f"segment_{i:03d}" for i in range(18)) + "::{" + ", ".join(f"leaf{i}" for i in range(150)) + "}"
RUST = {"Cargo.toml": '[package]\nname = "a"\nversion = "0.1.0"\n', "src/lib.rs": f"pub fn f() {{}}\n\nuse {_TREE};\n",
        "src/other.rs": "pub fn g() {}\n"}
USE_TREE = Cut(cause="budget", rule="rust use trees", words=over_budget_words("rust use trees", at=3),
               consequence="it records no import, as a statement longer than that limit does", checks=IMPORTS,
               file="src/lib.rs", at=3, limit=20000)


def test_the_rust_walk_returns_the_record_of_a_use_tree_past_its_budget():
    from headrace.rust_walk import rust_symbols
    assert rust_symbols(RUST["src/lib.rs"]).cuts == (USE_TREE._replace(file=""),)
    assert USE_TREE.note() == ("src/lib.rs: the use tree at line 3 expands to more than 20000 characters, the limit of "
                               "a statement; it records no import, as a statement longer than that limit does")


def test_the_scan_entry_keeps_the_record_and_every_result_of_the_project_names_it_once(tmp_path):
    """A use tree that records no import leaves an edge out of the graph that every file's cycles read: the build of
    the results says it, so the check of another file names it too, as before (each note once)"""
    guard = Headrace(str(_project(tmp_path / "p", RUST)), language="rust")
    entry = next(entry for entry in guard.project_map["files"] if entry["path"] == "src/lib.rs")
    assert entry.get("cuts") == [USE_TREE.as_entry()] and "use_trees_over_budget" not in entry
    for rel in ("src/lib.rs", "src/other.rs"):
        result = guard.check_file(rel)
        assert result.skips == [USE_TREE], rel
        assert result.skipped_checks.count(USE_TREE.note()) == 1, rel


def test_a_cut_of_a_file_s_content_that_leaves_no_edge_short_is_named_in_its_own_result_only(tmp_path, monkeypatch):
    from headrace.scanner import ProjectScanner
    own = USE_TREE._replace(rule="a reader's row", checks=("size",))
    original = ProjectScanner._extract_symbols

    def extracted(self, info, content):
        original(self, info, content)
        if info.path == "src/lib.rs":
            info.cuts = [own.as_entry()]
    monkeypatch.setattr(ProjectScanner, "_extract_symbols", extracted)
    guard = Headrace(str(_project(tmp_path / "p", dict(RUST, **{"src/lib.rs": "pub fn f() {}\n"}))), language="rust")
    assert guard.check_file("src/lib.rs").skips == [own]
    assert guard.check_file("src/other.rs").skips == []


# ---------- the cut of the edges: one record, on every output that reads the edges ----------

def _edge_record(file, limit=1000):
    """The record of a search through Rust glob uses cut for one importer"""
    from headrace.rust_globs import edge_search_note
    return Cut(cause="budget", rule="rust glob search", words=edge_search_note(file), checks=("dependency_cycle",),
               limit=limit)


def test_the_cut_of_the_edges_is_one_record_whose_note_names_some_files_and_counts_the_rest(monkeypatch):
    from headrace import resolution
    files = frozenset(f"src/m{index}.rs" for index in range(7))
    monkeypatch.setattr(resolution, "edge_cut_files", lambda project_map, root=None: files if project_map else
                        frozenset())
    record = resolution.edge_cut({"files": []}, None)
    assert set(record.checks) <= set(EXEMPTIBLE) and record.files == tuple(sorted(files))
    assert (record.cause, record.rule, record.limit) == ("budget", "rust glob search", 1000)
    assert record.note() == ("dependency edges and the dependency cycles found on them: 7 files (src/m0.rs, src/m1.rs, "
                             "src/m2.rs, and 4 more) are cut (limits reached: rust glob search 7), so an edge, and a "
                             "cycle through it, may be missing")
    assert resolution.edge_cut_notes({"files": []}, None) == [record.note()]
    # one record for the two sides of a comparison, the same cuts counted once; those of the other side alone said so
    assert resolution.edge_cut({"files": []}, None, also={"files": []}) == record
    before = resolution.edge_cut({}, None, also={"files": []})
    assert before.files == record.files and "only in the state before the change" in before.note()
    assert resolution.edge_cut({}, None) is None and resolution.edge_cut_notes({}, None) == []


# The project of tests/test_rust_glob_cut_named.py: with a glob search budget of 3, the search of src/b.rs's use of
# crate::Thing through six globbed modules is cut
GLOBS = {"Cargo.toml": '[package]\nname = "demo"\nversion = "0.1.0"\nedition = "2021"\n',
         "src/lib.rs": "mod b;\n" + "".join(f"mod a{i};\npub use a{i}::*;\n" for i in range(6)),
         ".headrace/rules.yaml": "dependency_cycles:\n  enabled: true\n  commits: true\n",
         "src/b.rs": "pub struct Other;\n", **{f"src/a{i}.rs": f"pub struct T{i};\n" for i in range(5)},
         "src/a5.rs": "use crate::b::Other;\npub struct Thing;\n"}
USES_THING = "use crate::Thing;\npub struct Other;\n"


@pytest.fixture
def glob_cut(monkeypatch):
    from headrace import rust_globs
    monkeypatch.setattr(rust_globs, "GLOB_SEARCH_BUDGET", 3, raising=False)
    return _edge_record("src/b.rs", 3)


def test_a_write_whose_cycle_step_reads_cut_edges_names_the_record_once(tmp_path, glob_cut):
    guard = Headrace(str(_project(tmp_path / "p", GLOBS)), language="rust")
    result = guard.check_new_code("src/b.rs", USES_THING)
    assert result.skips == [glob_cut]
    assert result.skipped_checks.count(glob_cut.note()) == 1


def test_the_comparison_with_a_revision_names_the_record_on_each_result_whose_cycle_step_ran(tmp_path, glob_cut,
                                                                                            git_env):  # noqa: F811
    """check --base and pre-commit read the edges of both sides (cli_cycles._findings): the record of their cut rides
    with the findings, and each result whose cycle step ran gets it, record and note, once"""
    from headrace.cli_cycles import base_findings, note_cut_edges
    root = _project(tmp_path / "p", GLOBS)
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    (root / "src" / "b.rs").write_text(USES_THING, encoding="utf-8")
    guard = Headrace(str(root), language="rust")
    found = base_findings(guard, root, "HEAD", git(root, "rev-parse", "HEAD").strip())
    assert found.cuts == [glob_cut]
    result = guard.check_file("src/b.rs")
    for _ in range(2):
        note_cut_edges(guard, result, found.cuts)
    assert result.skips.count(glob_cut) == 1 and result.skipped_checks.count(glob_cut.note()) == 1

# ---------- the exemption drops a cut by the KIND names of its checks (the design's fourth commit, its test 4) ----------

def _exempt(root, checks):
    rules = root / ".headrace" / "rules.yaml"
    rules.parent.mkdir(parents=True, exist_ok=True)
    rules.write_text("exemptions:\n  - pattern: src/lib.rs\n    reason: generated\n    checks: [" + ", ".join(checks)
                     + "]\n", encoding="utf-8")
    return root


def test_a_file_exempt_from_every_check_a_cut_leaves_short_names_it_neither_as_record_nor_as_note(tmp_path):
    guard = Headrace(str(_exempt(_project(tmp_path / "p", RUST), ["dependency", "dependency_cycle"])), language="rust")
    result = guard.check_file("src/lib.rs")
    assert result.skips == [] and USE_TREE.note() not in result.skipped_checks
    other = guard.check_file("src/other.rs")  # another file, exempt from nothing: the cut is named there
    assert other.skips == [USE_TREE] and other.skipped_checks.count(USE_TREE.note()) == 1
    # one gate, whatever makes the result: a result of the file made again (no checked path, as a directory's answer
    # makes it, core_directory.shown_result) names it neither (finding k3road-2)
    again = guard._checker.make_result("src/lib.rs", [])
    assert again.skips == [] and USE_TREE.note() not in again.skipped_checks


def test_a_file_exempt_from_some_of_the_checks_a_cut_leaves_short_names_it(tmp_path):
    guard = Headrace(str(_exempt(_project(tmp_path / "p", RUST), ["dependency"])), language="rust")
    result = guard.check_file("src/lib.rs")
    assert result.skips == [USE_TREE] and result.skipped_checks.count(USE_TREE.note()) == 1


def test_the_gate_reads_the_names_of_a_cut_s_checks_never_the_words_of_its_note(tmp_path, monkeypatch):
    """Exempt from dependency: a cut of the naming check whose note begins as the dependency check's notes do is
    kept; a cut of the dependency check whose note begins otherwise is dropped; a cut of every check is kept"""
    from headrace.config_exemptions import CHECK_NOTE_PREFIXES
    from headrace.scanner import ProjectScanner
    looks_like = Cut(cause="budget", rule="a row", words=f"{CHECK_NOTE_PREFIXES['dependency'][0]}a naming cut)",
                     checks=("naming",))
    of_dependency = Cut(cause="budget", rule="a row", words="a dependency cut", checks=("dependency",))
    of_every = Cut(cause="budget", rule="a row", words="a cut of every check")
    original = ProjectScanner._extract_symbols

    def extracted(self, info, content):
        original(self, info, content)
        if info.path == "src/lib.rs":
            info.cuts = [record.as_entry() for record in (looks_like, of_dependency, of_every)]
    monkeypatch.setattr(ProjectScanner, "_extract_symbols", extracted)
    files = dict(RUST, **{"src/lib.rs": "pub fn f() {}\n"})
    result = Headrace(str(_exempt(_project(tmp_path / "p", files), ["dependency"])), language="rust").check_file(
        "src/lib.rs")
    assert sorted(result.skips) == sorted([looks_like, of_every])
    assert of_dependency.note() not in result.skipped_checks
    assert [result.skipped_checks.count(record.note()) for record in (looks_like, of_every)] == [1, 1]

# ---------- every cut names its checks by the words the exemptions use ----------

def _named_checks():
    """(where, checks) of every place that names the checks of a cut"""
    for row in budgets.TABLE:
        for value in row.checks.values() if isinstance(row.checks, dict) else (row.checks,):
            # a row said on the record it shortens makes no cut (budgets.OnTheRecord): it names no checks
            if value != budgets.PASSED_BY_THE_READER and not isinstance(value, budgets.OnTheRecord):
                yield f"budgets.TABLE: {row.name}", tuple(value)
        for held in row.holding.values():
            for holding, checks in held.items():
                yield f"budgets.TABLE: {row.name} (holding {holding})", checks
    for module, checks in _calls("symbols_of_another_file"):
        yield module, checks
    for name, kind in FILE_KINDS.items():
        if kind.named:
            yield f"repository_files.FILE_KINDS: {name}", kind.checks


def test_every_cut_names_its_checks_by_the_words_the_exemptions_use():
    """A cut's checks are KIND names (core_findings), the names an exemption's checks give (config_exemptions), so
    that the exemption gate can drop a cut by them; result_notes cannot ask core_findings, so it is held here"""
    found = list(_named_checks())
    assert len(found) >= 10, found
    assert [(where, checks) for where, checks in found if checks is None or not set(checks) <= set(EXEMPTIBLE)] == []
