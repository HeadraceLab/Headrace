"""The sub-project that owns a file, chosen by comparing a family with a literal, now asks the table of languages
(stream lang-guard-family, cluster C6: sub-project owners).

One site, a reader found by name (the designer's answer 1 of 2026-12-14: the table decides who takes part, the site
keeps a naming convention and no list of its own); no column is added, the existing family-row column `subprojects`
(language_table.SUBPROJECT_FAMILIES) says who takes part:
- subprojects._Owners.of (behind subproject_of and subprojects_summary): a family whose row has sub-projects has its
  reader _Owners._of_<family>, named after the row; every other value (Python, which has no sub-projects; a value
  outside the table) is owned by none.
Beside it, subproject_roots finds each family's roots by the same convention, _<family>_roots, where main held a dict
keyed by family (_ROOTS) that picked the functions (the designer: such a dict "whatever it is called" is the second
place that decides). The one site that stays: JS/TS files count as loose only when the scan declares a workspace
(subprojects_summary).

For each, two halves (the pattern of tests/test_function_recognizer_asks_the_table.py): the answer is the one main
28f5b6af gave, for every name of the table, every family by itself and values outside it (main's answers on one
project map with a sub-project of every family, written out below); and a row changed at run time changes the answer
(the table decides, not a literal beside the code).
"""
import pytest

from headrace import language_table, subprojects
from headrace.language_table import FAMILY_ROWS, ROWS
from headrace.subprojects import subproject_of, subproject_roots, subprojects_summary

NAMES = tuple(row.name for row in ROWS)
FAMILIES = tuple(row.name for row in FAMILY_ROWS)
# Every language and family name, the titles (a name in another case), and values outside the table
VALUES = tuple(dict.fromkeys(FAMILIES + NAMES + tuple(row.title for row in ROWS) + (
    None, "", "cobol", "tsx", "c_sharp", "Go", "JVM", "JS", "CPP", "Python", "R")))
# Values of no hash (main compared them with each literal and answered None)
UNHASHABLE = ([], {}, ["go"], ["js"], {"r": 1})


def _replace_family(monkeypatch, family: str, **columns) -> None:
    """The family row of family with columns changed, for the test's duration"""
    monkeypatch.setitem(language_table.FAMILY_ROW, family, language_table.FAMILY_ROW[family]._replace(**columns))


def _files(*paths):
    return [{"path": path} for path in paths]


# ---------- One project map with a sub-project of every family that has them ----------

def _project_map(declared: bool = True) -> dict:
    """A new map each call (subproject_of memoises on the identity of the models)"""
    return {
        "files": _files("g/a.go", "loose/b.go", "j/a.js", "loose/b.ts", "v/A.java", "loose/B.kt", "ru/a.rs",
                        "loose/b.rs", "p/a.php", "loose/b.php", "c/a.cs", "loose/b.cs", "s/a.swift", "loose/b.swift",
                        "cp/a.cpp", "loose/b.hpp", "rr/a.R", "rr/ign.R", "loose/b.R", "loose/c.py", "g/d.py"),
        "go_modules": {"g": "example.com/g"},
        "js_workspaces": {"packages": {"j": {}},
                          "roots": {"j": {"manifest": "j/pnpm-workspace.yaml"}} if declared else {}},
        "jvm_builds": {"v": "maven", "v/inner": "module"},
        "rust_crates": {"packages": {"ru": {}}, "manifests": {"ru": {}}},
        "php_packages": {"packages": {"p": {}}},
        "csharp_projects": {"projects": {"c": {"name": "C"}}, "files": {"x/owned.cs": "c"}},
        "swift_packages": {"packages": {"s": {}}, "files": {"z/m.swift": "s/Target"}},
        "cpp_projects": {"roots": ["cp"]},
        "r_packages": {"subprojects": {"rr": {"kind": "package", "manifests": ["rr/DESCRIPTION"],
                                              "build_ignored": ["rr/ign.R"]}}},
    }


# The paths asked: a file below each family's root, the JVM module nested in a Maven build, a C# file the project
# map says a project compiles, a Swift file of a module the model places, R's build-ignored file and a kept one, a
# loose file
PATHS = ("g/a/file", "j/a/file", "v/a/file", "v/inner/a/file", "ru/a/file", "p/a/file", "c/a/file", "s/a/file",
         "cp/a/file", "rr/a/file", "x/owned.cs", "z/m.swift", "rr/ign.R", "rr/keep.R", "loose/a/file")

# main 28f5b6af's subproject_of on _project_map(): for each family, the paths it owns and the owner; every other
# (value, path) is None
MAIN_OWNED = {
    "js": {"j/a/file": "j"},
    "go": {"g/a/file": "g"},
    "jvm": {"v/a/file": "v", "v/inner/a/file": "v"},
    "rust": {"ru/a/file": "ru"},
    "php": {"p/a/file": "p"},
    "csharp": {"c/a/file": "c", "x/owned.cs": "c"},
    "swift": {"s/a/file": "s", "z/m.swift": "s"},
    "cpp": {"cp/a/file": "cp"},
    "r": {"rr/a/file": "rr", "rr/keep.R": "rr"},
}


def _main_owner(value, path):
    return MAIN_OWNED.get(value, {}).get(path) if isinstance(value, str) else None


@pytest.mark.parametrize("value", VALUES, ids=repr)
def test_the_owner_of_each_path_is_main_s(value):
    """main's owner for every value and every path (mutants: a family's reader reads another family's roots, R's
    build-ignored files kept, the C# file map or the Swift module model dropped)"""
    project_map = _project_map()
    assert {path: subproject_of(path, value, project_map) for path in PATHS} == {
        path: _main_owner(value, path) for path in PATHS}


@pytest.mark.parametrize("value", UNHASHABLE, ids=repr)
def test_a_value_of_no_hash_is_owned_by_none(value):
    """main compared the value with each literal; the table is asked without hashing it (mutant: the row asked
    without family_row's guard raises TypeError)"""
    project_map = _project_map()
    assert [subproject_of(path, value, project_map) for path in PATHS] == [None] * len(PATHS)


@pytest.mark.parametrize("family", FAMILIES)
def test_each_family_by_itself(family):
    """Every family of the table asked alone on a fresh map, so no memo of another family's answer stands in"""
    project_map = _project_map()
    for path in PATHS:
        assert subproject_of(path, family, project_map) == _main_owner(family, path), (family, path)


def test_python_has_no_sub_projects():
    """Python's row says it has none, so no reader is looked for (plan risk 16: a getattr tried for every family
    would raise)"""
    assert not language_table.FAMILY_ROW["python"].subprojects
    project_map = _project_map()
    assert [subproject_of(path, "python", project_map) for path in PATHS + ("g/d.py", "loose/c.py")] == [None] * (
        len(PATHS) + 2)


# ---------- The table decides who takes part and whose reader is read ----------

def test_every_family_with_sub_projects_has_its_reader():
    """The naming convention, both ways: each family row with sub-projects has _Owners._of_<family> and
    _<family>_roots; a family without (Python) has neither (mutant: a reader renamed)"""
    for row in FAMILY_ROWS:
        assert callable(getattr(subprojects._Owners, f"_of_{row.name}", None)) == row.subprojects, row.name
        assert callable(getattr(subprojects, f"_{row.name}_roots", None)) == row.subprojects, row.name


def test_main_s_dict_of_roots_is_gone():
    """subproject_roots asks the convention, not a dict keyed by family"""
    assert not hasattr(subprojects, "_ROOTS")


def test_a_family_the_row_gives_no_sub_projects_is_owned_by_none(monkeypatch):
    """Mutants: a literal back for go, js or r"""
    for family in ("go", "js", "r"):
        _replace_family(monkeypatch, family, subprojects=False)
    project_map = _project_map()
    assert subproject_of("g/a/file", "go", project_map) is None
    assert subproject_of("j/a/file", "js", project_map) is None
    assert subproject_of("rr/a/file", "r", project_map) is None
    assert subproject_of("ru/a/file", "rust", project_map) == "ru"


def test_a_family_pointed_at_another_family_s_row_reads_that_family_s_reader(monkeypatch):
    """The reader is named after the row the table gives: go given rust's row reads Rust's packages; Python given
    Go's row reads the Go modules (mutant: the reader named after the value asked, not the row)"""
    monkeypatch.setitem(language_table.FAMILY_ROW, "go", language_table.FAMILY_ROW["rust"])
    monkeypatch.setitem(language_table.FAMILY_ROW, "python", language_table.FAMILY_ROW["jvm"])
    project_map = _project_map()
    assert subproject_of("ru/a/file", "go", project_map) == "ru"
    assert subproject_of("g/a/file", "go", project_map) is None
    assert subproject_of("v/inner/a/file", "python", project_map) == "v"


def test_a_family_the_row_gives_sub_projects_takes_its_reader(monkeypatch):
    """Python given sub-projects by its row has its reader asked (a stand-in here), with the path as given"""
    _replace_family(monkeypatch, "python", subprojects=True)
    monkeypatch.setattr(subprojects._Owners, "_of_python", lambda self, path: "python:" + path, raising=False)
    assert subproject_of("loose/c.py", "python", _project_map()) == "python:loose/c.py"


# ---------- subproject_roots: main's roots, by the convention ----------

MAIN_ROOTS = {
    "js": [{"root": "j", "manifest": "j/package.json", "kind": "package"},
           {"root": "j", "manifest": "j/pnpm-workspace.yaml", "kind": "workspace"}],
    "go": [{"root": "g", "manifest": "g/go.mod", "kind": "module"}],
    "jvm": [{"root": "v", "manifest": "v/pom.xml", "kind": "maven"}],
    "rust": [{"root": "ru", "manifest": "ru/Cargo.toml", "kind": "package"}],
    "php": [{"root": "p", "manifest": "p/composer.json", "kind": "package"}],
    "csharp": [{"root": "c", "manifest": "c/C.csproj", "kind": "project"}],
    "swift": [{"root": "s", "manifest": "s/Package.swift", "kind": "package"}],
    "cpp": [{"root": "cp", "manifest": "", "kind": "build"}],
    "r": [{"root": "rr", "manifest": "rr/DESCRIPTION", "kind": "package"}],
}


def test_the_roots_are_main_s():
    """Every family's roots and main's order of the families (the table's SUBPROJECT_FAMILIES)"""
    roots = subproject_roots(_project_map())
    assert roots == MAIN_ROOTS
    assert tuple(roots) == ("js", "go", "jvm", "rust", "php", "csharp", "swift", "cpp", "r")


def test_the_roots_of_a_family_are_found_by_its_name(monkeypatch):
    """A family's roots are read by _<family>_roots (mutant: the dict of main back, or a reader named otherwise)"""
    monkeypatch.setattr(subprojects, "_go_roots", lambda project_map, root: [
        {"root": "here", "manifest": "here/go.mod", "kind": "module"}])
    assert subproject_roots(_project_map())["go"] == [{"root": "here", "manifest": "here/go.mod", "kind": "module"}]


# ---------- subprojects_summary: the loose files of each family (and the site that stays) ----------

MAIN_LOOSE = {"js": 1, "go": 1, "jvm": 1, "rust": 1, "php": 1, "csharp": 1, "swift": 1, "cpp": 1, "r": 2}


def test_the_loose_files_are_main_s():
    """One loose file of each family, R's build-ignored file loose too, Python's never counted"""
    summary = subprojects_summary(_project_map())
    assert summary == {"roots": MAIN_ROOTS, "loose": MAIN_LOOSE}
    assert tuple(summary["loose"]) == tuple(MAIN_LOOSE)


def test_js_ts_files_are_loose_only_where_a_workspace_is_declared():
    """The site that stays (JS/TS's declared workspaces): without a workspace root no JS/TS file is loose"""
    summary = subprojects_summary(_project_map(declared=False))
    assert summary["loose"] == {family: count for family, count in MAIN_LOOSE.items() if family != "js"}


def test_the_loose_files_ask_the_family_row(monkeypatch):
    """A family the row gives no sub-projects owns none of its files in the summary's count (the count itself is over
    SUBPROJECT_FAMILIES, as on main); go pointed at rust's row reads Rust's packages for Go's files"""
    monkeypatch.setitem(language_table.FAMILY_ROW, "go", language_table.FAMILY_ROW["rust"])
    assert subprojects_summary(_project_map())["loose"]["go"] == 2


# ---------- The table decides, every family by itself ----------

SUBPROJECT_ROWS = tuple(row.name for row in FAMILY_ROWS if row.subprojects)
# main's own path of each family with sub-projects (the first path MAIN_OWNED gives it), and its owner
OWN_PATH = {family: next(iter(owned.items())) for family, owned in MAIN_OWNED.items()}


@pytest.mark.parametrize("family", SUBPROJECT_ROWS)
def test_each_family_the_row_gives_no_sub_projects_is_owned_by_none(family, monkeypatch):
    """Every family with sub-projects, by itself: its row saying it has none, no path of it is owned, and the other
    families keep their owners (mutant: a literal back for any one family)"""
    _replace_family(monkeypatch, family, subprojects=False)
    project_map = _project_map()
    assert [subproject_of(path, family, project_map) for path in PATHS] == [None] * len(PATHS)
    for other in SUBPROJECT_ROWS:
        if other != family:
            path, owner = OWN_PATH[other]
            assert subproject_of(path, other, project_map) == owner, other


@pytest.mark.parametrize("family", FAMILIES)
def test_each_family_pointed_at_another_family_s_row_reads_that_reader(family, monkeypatch):
    """Every family, by itself, given the row of another family with sub-projects reads that family's reader and no
    longer its own (mutant: a literal back for any one family, or the reader named after the value asked)"""
    other = "go" if family != "go" else "rust"
    monkeypatch.setitem(language_table.FAMILY_ROW, family, language_table.FAMILY_ROW[other])
    project_map = _project_map()
    path, owner = OWN_PATH[other]
    assert subproject_of(path, family, project_map) == owner
    if family in OWN_PATH:
        assert subproject_of(OWN_PATH[family][0], family, project_map) is None


@pytest.mark.parametrize("family", SUBPROJECT_ROWS)
def test_each_family_s_roots_are_found_by_its_name(family, monkeypatch):
    """Every family with sub-projects, by itself: its roots are read by _<family>_roots (mutant: a literal or main's
    dict back for any one family)"""
    entry = {"root": "here", "manifest": "here/" + family, "kind": "stand-in"}
    monkeypatch.setattr(subprojects, f"_{family}_roots", lambda project_map, root: [entry])
    roots = subproject_roots(_project_map())
    assert roots[family] == [entry]
    assert {name: value for name, value in roots.items() if name != family} == {
        name: value for name, value in MAIN_ROOTS.items() if name != family}
