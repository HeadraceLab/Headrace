"""The facts of import resolution the dependency checker and the core checker asked by comparing a language or a family
with a literal now ask the table of languages (stream lang-guard-family, cluster C1: import resolution).

Three columns of the family rows (language_table.FamilyRow, read through language_table.language_family_row), one
column of the table of checks and one subset already there:
- imports_by_own_index: an import of the family is resolved by the family's own index: whether it is external, through
  the checker's _is_external_<family> (checkers/dependency_classify._DependencyClassify._is_external), and its layer,
  through _classify_<family> (_DependencyClassify._classify); Python and JS/TS resolve through the resolver, the
  derived candidates and the rule of the project's files;
- imports_as_paths: an import names a path (JS/TS): external when it reaches no candidate path
  (_DependencyClassify._is_external), its candidates the path candidates (_DependencyClassify._candidates, which
  also gives them to an import of any family written with a /);
- import_links_several: an import links several files, each judged by its layer (R: a directory source), through the
  family's index (DependencyChecker.layers_of_import, layer_edges);
- the cell of layer dependencies (language_checks.CELLS, its reader): the family whose check reads the file,
  DependencyChecker._check_<reader> (DependencyChecker.check; JS/TS's check is _check_js);
- MANIFEST_INDEX_FAMILIES: the fallback reads the model of each such family of the project from disk, through
  _fallback_<family> (core_families._CoreFamilies._fallback_resolution).

For each site, two halves (the pattern of tests/test_init_family_facts_ask_the_table.py): the answer is the one main
28f5b6af's comparison gave, for every name of the table, every family by itself and values outside it (the _MAIN_*
tables below are main's literals, written once here); and a row changed at run time changes the answer (the table
decides, not a literal beside the code). The indexes are stand-ins that record how they are asked, so the arguments
each family's index takes (the JVM index's own package before the importer, C#'s aliases, R's package: prefix) are
held too.

One answer differs from main on purpose (the lead's ruling M1 on the look of 2026-12-15): _is_external with a C++ name
asks the C++ index (_is_external_cpp), as DependencyChecker.forbidden_package and _package_violations judge a C++
include, where main's _is_external gave it the rule of the project's files. No product code reaches _is_external with
C++ (its one caller, _package_violations, decides C++ itself before it), so no output changes; _HEAD_EXTERNAL below
holds the new answer beside main's.
"""
import types

import pytest

from headrace import language_checks, language_table
from headrace.checkers import dependency_classify
from headrace.checkers.dependency import LAYER_CHECK, DependencyChecker
from headrace.language_table import FAMILY_ROWS, ROWS
from headrace.python_places import PythonPlaces

NAMES = tuple(row.name for row in ROWS)
FAMILIES = tuple(row.name for row in FAMILY_ROWS)
# Every language and family name, the titles (a name in another case: R, C++), and values outside the table
VALUES = tuple(dict.fromkeys(NAMES + FAMILIES + tuple(row.title for row in ROWS) + (
    None, "", "cobol", "tsx", "c_sharp", "CPP", "JS", "Python", "GO", "R")))
# Values of no hash
UNHASHABLE = ([], {}, ["r"], ["go"])


def _main(table: dict, value, default):
    """A literal's answer on main for a value: the table's entry for a name, the default for anything else"""
    return table.get(value, default) if isinstance(value, str) else default


def _replace(monkeypatch, family: str, **columns) -> None:
    """The family row of family with columns changed, for the test's duration"""
    monkeypatch.setitem(language_table.FAMILY_ROW, family, language_table.FAMILY_ROW[family]._replace(**columns))


def _replace_language(monkeypatch, language: str, **columns) -> None:
    """The language row of language with columns changed, for the test's duration"""
    monkeypatch.setitem(language_table.ROW, language, language_table.ROW[language]._replace(**columns))


def _outcome(function, *arguments):
    """What a call gives: its value, or the type of what it raised"""
    try:
        return function(*arguments)
    except Exception as error:  # noqa: BLE001  (the comparison is of outcomes)
        return ("raised", type(error))


# ---------- The stand-ins: a family's index, the JS/TS workspaces, the resolver and the context ----------

INDEX_FIELDS = {"jvm": "jvm_packages", "rust": "rust_crates", "php": "php_packages", "csharp": "csharp_projects",
                "swift": "swift_packages", "cpp": "cpp_projects", "r": "r_packages"}


class _Index:
    """A family's index: records each call (family, method, arguments) and answers with its family's tag"""

    def __init__(self, family: str, calls: list):
        self.family, self.calls = family, calls

    def is_external(self, *arguments):
        self.calls.append((self.family, "is_external", arguments))
        return ("external by", self.family, arguments)

    def targets(self, *arguments):
        self.calls.append((self.family, "targets", arguments))
        return [f"{self.family}/target"]

    def locate(self, *arguments):
        self.calls.append((self.family, "locate", arguments))
        return [f"{self.family}/target"]


class _Workspaces:
    """The JS/TS workspaces of a project that declares none"""

    def reads(self, name, importer):
        return False

    def layer_bases(self, *arguments):
        return []

    def package_of(self, *arguments):
        return None


class _Resolver:
    def __init__(self, calls: list):
        self.calls = calls

    def resolve(self, importer, name):
        return "nowhere"

    def go_package_targets(self, module, importer):
        self.calls.append(("go", "go_package_targets", (module, importer)))
        return ["go/target"]

    def resolve_targets(self, importer, imp):
        return ["cs/target"]

    def implicit_targets(self, importer):
        return []


def _context(known: bool):
    """A context of stand-ins; known: whether the project's files are known (pkg is a top-level name of the project)"""
    calls: list = []
    resolution = types.SimpleNamespace(js_workspaces=_Workspaces(), go_links="the Go links",
                                       **{field: _Index(family, calls) for family, field in INDEX_FIELDS.items()})
    return types.SimpleNamespace(known=known, files=set(), directories=set(), top_names={"pkg"}, src_names=set(),
                                 python_places=PythonPlaces({"pkg/__init__.py"} if known else set(), frozenset()),
                                 go_modules={"": "the Go modules"}, resolver=_Resolver(calls),
                                 resolution=resolution, calls=calls)


# The layers of the targets the stand-ins give, then the layers of the two rules of the project's files: the Python
# candidates of pkg.mod (pkg/mod.py ...) and its path candidates (pkg.mod, pkg.mod.js ...)
_LAYERS = [{"name": family, "pattern": f"{family}/**"} for family in ("go",) + tuple(INDEX_FIELDS)] + [
    {"name": "cs", "pattern": "cs/**"}, {"name": "src", "pattern": "src/**"},
    {"name": "python rule", "pattern": "pkg/**"}, {"name": "path rule", "pattern": "pkg.mod*"}]


def _checker(language="python", languages=("python",)) -> DependencyChecker:
    return DependencyChecker(_LAYERS, language, languages=languages)


@pytest.fixture
def go_external(monkeypatch):
    """go_modules.is_go_external as the checker calls it, recorded"""
    def is_go_external(*arguments):
        return ("external by", "go", arguments)
    monkeypatch.setattr(dependency_classify, "is_go_external", is_go_external)


# ---------- _is_external: the family's index, then the rule of the project's files (paths for JS/TS) ----------

# main: `if language == "go"`, `in JVM_LANGUAGES`, `== "rust"`, `"php"`, `"csharp"`, `"swift"`, `"r"`, then (when the
# files are known) `language in JS_FAMILY` takes the path rule, and every other value the Python rule
_MAIN_EXTERNAL = {"go": "go", "java": "jvm", "kotlin": "jvm", "rust": "rust", "php": "php", "csharp": "csharp",
                  "swift": "swift", "r": "r", "javascript": "path rule", "typescript": "path rule"}
# main's _is_external gave a C++ name the Python rule; it asks the C++ index now (the module's docstring: M1)
_HEAD_EXTERNAL = {**_MAIN_EXTERNAL, "cpp": "cpp"}
# What each way answered for the import pkg of app/x, with own_package own.pkg and the C# aliases [[A, B]]
_EXTERNAL_ANSWER = {
    "go": ("external by", "go", ("pkg", {"": "the Go modules"}, "app/x", "the Go links")),
    "jvm": ("external by", "jvm", ("pkg", "own.pkg", "app/x")),
    "rust": ("external by", "rust", ("pkg", "app/x")),
    "php": ("external by", "php", ("pkg", "app/x")),
    "csharp": ("external by", "csharp", ("pkg", "app/x", [["A", "B"]])),
    "swift": ("external by", "swift", ("pkg", "app/x")),
    "r": ("external by", "r", ("package:pkg", "app/x")),
    "cpp": ("external by", "cpp", ("pkg", "app/x")),
    # pkg reaches no path below the project: external by the path rule; pkg is a top-level name: own by the Python rule
    "path rule": True,
    "python rule": False,
}


def _is_external(language, known=True):
    return _outcome(_checker()._is_external, _context(known), "app/x", ["pkg"], language, "own.pkg", [["A", "B"]])


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_is_external_answers_as_main(language, go_external):
    """Main's answer for every value, but C++'s (the module's docstring: M1)"""
    assert _is_external(language) == _EXTERNAL_ANSWER[_main(_HEAD_EXTERNAL, language, "python rule")]


def test_forbidden_package_asks_the_cpp_index_with_the_include_as_given(tmp_path):
    """The look's M3: DependencyChecker.forbidden_package judges a C++ include external by the C++ index asked with the
    include as given (_is_external_cpp), never with its compared name. With forbidden_packages: [app], an own include
    under app (it resolves to a scanned header) is no forbidden package, in every form it may be given; an include of
    that name that reaches no project file is (the control). Main 28f5b6af answers the same"""
    from test_cpp_dependency import LAYER_RULES, LAYERED, _guard
    guard = _guard(tmp_path, {**LAYERED, ".headrace/rules.yaml": LAYER_RULES + "forbidden_packages: [app]\n"})
    checker, importer = guard._checker.dep_checker, "src/app/main.cpp"
    for module in ('"app/infra/repo.h"', "local:app/domain/order.h", "<app/domain/order.h>"):
        assert checker.forbidden_package(importer, module, guard.project_map) is None, module
    for module in ('"app/missing.h"', "<app/missing.h>", "system:app/missing.h"):
        found = checker.forbidden_package(importer, module, guard.project_map)
        assert found is not None and "the package 'app'" in found.message, module


def test_is_external_of_cpp_is_the_answer_forbidden_package_s_index_gives(go_external):
    """C++: the C++ index's answer for the name as given (main gave the rule of the project's files: False here, pkg
    being a top-level name of the project)"""
    assert _main(_MAIN_EXTERNAL, "cpp", "python rule") == "python rule"
    assert _is_external("cpp") == ("external by", "cpp", ("pkg", "app/x"))


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_is_external_with_the_files_unknown_answers_as_main(language, go_external):
    """Without the project's files, every import of a family without an index of its own is external (main's `if not
    ctx.known: return True` stands after the families' indexes)"""
    way = _main(_HEAD_EXTERNAL, language, "python rule")
    assert _is_external(language, known=False) == (True if way in ("path rule", "python rule")
                                                   else _EXTERNAL_ANSWER[way])


@pytest.mark.parametrize("family", FAMILIES)
def test_is_external_of_each_family_by_itself(family, go_external):
    """Every family by itself: its name given as a language (a name of no language but go, rust, php, csharp, swift,
    cpp, r and python takes the Python rule), and each of its languages"""
    assert _is_external(family) == _EXTERNAL_ANSWER[_main(_HEAD_EXTERNAL, family, "python rule")]
    for language in language_table.FAMILY_ROW[family].languages:
        assert _is_external(language) == _EXTERNAL_ANSWER[_main(_HEAD_EXTERNAL, language, "python rule")]


def test_is_external_asks_the_family_row(monkeypatch, go_external):
    _replace(monkeypatch, "go", imports_by_own_index=False)
    assert _is_external("go") is False
    _replace(monkeypatch, "python", imports_as_paths=True)
    assert _is_external("python") is True
    _replace(monkeypatch, "js", imports_as_paths=False)
    assert _is_external("typescript") is False


def test_is_external_asks_the_index_of_the_language_s_family(monkeypatch, go_external):
    """A language pointed at another family takes that family's index"""
    _replace_language(monkeypatch, "kotlin", family="rust")
    assert _is_external("kotlin") == _EXTERNAL_ANSWER["rust"]
    _replace_language(monkeypatch, "javascript", family="r")
    assert _is_external("javascript") == _EXTERNAL_ANSWER["r"]


@pytest.mark.parametrize("language", NAMES)
def test_is_external_asks_the_row_of_every_language_s_family(language, monkeypatch, go_external):
    """Every language by itself (so every family): its family row's two columns decide, whatever the language; a family
    marked imports_by_own_index without an index of its own has no _is_external_<family> to call"""
    family = language_table.ROW[language].family
    _replace(monkeypatch, family, imports_by_own_index=False, imports_as_paths=True)
    assert _is_external(language) is True
    _replace(monkeypatch, family, imports_by_own_index=False, imports_as_paths=False)
    assert _is_external(language) is False
    _replace(monkeypatch, family, imports_by_own_index=True)
    assert _is_external(language) == (_EXTERNAL_ANSWER[family] if family in _EXTERNAL_ANSWER
                                      else ("raised", AttributeError))


# ---------- _classify: the family's index, then the resolver and the derived candidates ----------

_MAIN_CLASSIFY = {**_MAIN_EXTERNAL, "cpp": "cpp"}
# What each way answered for the import pkg.mod of app/x, and how it asked the index: the targets lie in the layer of
# the family; the Python rule derives pkg/mod.py, the path rule pkg.mod (the files unknown)
_CLASSIFY_ANSWER = {
    "go": (("go", True), [("go", "go_package_targets", ("pkg.mod", "app/x"))]),
    "jvm": (("jvm", True), [("jvm", "targets", ("pkg.mod", "app/x"))]),
    "rust": (("rust", True), [("rust", "targets", ("pkg.mod", "app/x", None))]),
    "php": (("php", True), [("php", "targets", ("pkg.mod", "app/x"))]),
    "csharp": (("csharp", True), [("csharp", "locate", ("pkg.mod", "app/x"))]),
    "swift": (("swift", True), [("swift", "locate", ("pkg.mod", "app/x"))]),
    "cpp": (("cpp", True), [("cpp", "locate", ("pkg.mod", "app/x"))]),
    "r": (("r", True), [("r", "targets", ("pkg.mod", "app/x"))]),
    "path rule": (("path rule", False), []),
    "python rule": (("python rule", False), []),
}


def _classify(language):
    ctx = _context(known=False)
    return _outcome(_checker()._classify, ctx, "app/x", "pkg.mod", language), ctx.calls


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_classify_answers_as_main(language):
    assert _classify(language) == _CLASSIFY_ANSWER[_main(_MAIN_CLASSIFY, language, "python rule")]


@pytest.mark.parametrize("family", FAMILIES)
def test_classify_of_each_family_by_itself(family):
    assert _classify(family) == _CLASSIFY_ANSWER[_main(_MAIN_CLASSIFY, family, "python rule")]
    for language in language_table.FAMILY_ROW[family].languages:
        assert _classify(language) == _CLASSIFY_ANSWER[_main(_MAIN_CLASSIFY, language, "python rule")]


def test_classify_asks_the_family_row(monkeypatch):
    _replace(monkeypatch, "go", imports_by_own_index=False)
    assert _classify("go") == _CLASSIFY_ANSWER["python rule"]
    _replace(monkeypatch, "cpp", imports_by_own_index=False)
    assert _classify("cpp") == _CLASSIFY_ANSWER["python rule"]
    _replace(monkeypatch, "js", imports_as_paths=False)
    assert _classify("javascript") == _CLASSIFY_ANSWER["python rule"]
    _replace(monkeypatch, "python", imports_as_paths=True)
    assert _classify("python") == _CLASSIFY_ANSWER["path rule"]


def test_classify_asks_the_index_of_the_language_s_family(monkeypatch):
    _replace_language(monkeypatch, "kotlin", family="rust")
    assert _classify("kotlin") == _CLASSIFY_ANSWER["rust"]
    _replace_language(monkeypatch, "go", family="cpp")
    assert _classify("go") == _CLASSIFY_ANSWER["cpp"]


@pytest.mark.parametrize("language", NAMES)
def test_classify_asks_the_row_of_every_language_s_family(language, monkeypatch):
    family = language_table.ROW[language].family
    _replace(monkeypatch, family, imports_by_own_index=False, imports_as_paths=True)
    assert _classify(language) == _CLASSIFY_ANSWER["path rule"]
    _replace(monkeypatch, family, imports_by_own_index=False, imports_as_paths=False)
    assert _classify(language) == _CLASSIFY_ANSWER["python rule"]
    _replace(monkeypatch, family, imports_by_own_index=True)
    assert _classify(language) == (_CLASSIFY_ANSWER[family] if family in _CLASSIFY_ANSWER
                                   else (("raised", AttributeError), []))


# ---------- _candidates: the path candidates for JS/TS and for any import written with a / ----------

_EXTENSIONS = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts")


def _paths(*bases):
    return [path for base in bases for path in [base] + [base + ext for ext in _EXTENSIONS]
            + [f"{base}/index{ext}" for ext in _EXTENSIONS]]


_MAIN_CANDIDATES = {"javascript": "path rule", "typescript": "path rule"}
_CANDIDATES = {"path rule": _paths("pkg.mod", "src/pkg.mod"),
               "python rule": ["pkg/mod.py", "pkg/mod/__init__.py", "src/pkg/mod.py", "src/pkg/mod/__init__.py"]}


def _candidates(language, module="pkg.mod"):
    return _outcome(_checker()._candidates, _context(known=False), "app/x", module, language)


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_candidates_are_main_s(language):
    assert _candidates(language) == _CANDIDATES[_main(_MAIN_CANDIDATES, language, "python rule")]
    # main's `or "/" in module`: an import of any family written with a / takes the path candidates
    assert _candidates(language, "app/y") == _paths("app/y", "src/app/y")
    assert _candidates(language, "") == []


@pytest.mark.parametrize("family", FAMILIES)
def test_candidates_of_each_family_by_itself(family):
    assert _candidates(family) == _CANDIDATES["python rule"]
    for language in language_table.FAMILY_ROW[family].languages:
        assert _candidates(language) == _CANDIDATES[_main(_MAIN_CANDIDATES, language, "python rule")]


def test_candidates_ask_the_family_row(monkeypatch):
    _replace(monkeypatch, "js", imports_as_paths=False)
    assert _candidates("typescript") == _CANDIDATES["python rule"]
    assert _candidates("typescript", "app/y") == _paths("app/y", "src/app/y")
    _replace(monkeypatch, "go", imports_as_paths=True)
    assert _candidates("go") == _CANDIDATES["path rule"]


@pytest.mark.parametrize("language", NAMES)
def test_candidates_ask_the_row_of_every_language_s_family(language, monkeypatch):
    family = language_table.ROW[language].family
    _replace(monkeypatch, family, imports_as_paths=True)
    assert _candidates(language) == _CANDIDATES["path rule"]
    _replace(monkeypatch, family, imports_as_paths=False)
    assert _candidates(language) == _CANDIDATES["python rule"]
    assert _candidates(language, "app/y") == _paths("app/y", "src/app/y")


# ---------- DependencyChecker.check: the family's check, as the cell of layer dependencies names it ----------

# main: python by read_by_ast, `language in JS_FAMILY` -> _check_js_ts, a family of OWN_PROJECT_FAMILIES ->
# _check_<family>; a value the cell does not run for (supports) gets []
_MAIN_CHECK = {"python": "python", "javascript": "js", "typescript": "js", "go": "go", "java": "jvm",
               "kotlin": "jvm", "rust": "rust", "php": "php", "csharp": "csharp", "swift": "swift", "cpp": "cpp",
               "r": "r"}
_CHECKS = ("python", "js", "js_ts", "go", "jvm", "rust", "php", "csharp", "swift", "cpp", "r")


@pytest.fixture
def recorded_checks(monkeypatch):
    """Each family check of DependencyChecker answers with its family (JS/TS's as js, by its name on main and now)"""
    def check_of(family):
        def check(self, file_path, code, project_map, *tree):
            return [("checked by", family, file_path, code, project_map) + tree]
        return check
    for name in _CHECKS:
        monkeypatch.setattr(DependencyChecker, f"_check_{name}", check_of("js" if name == "js_ts" else name),
                            raising=False)


def _check(language):
    return _outcome(DependencyChecker([{"name": "a", "pattern": "**"}], language).check, "a.x", "code", {"files": []},
                    "the tree")


def _main_check(language):
    family = _main(_MAIN_CHECK, language, None)
    if family is None:
        return []
    return [("checked by", family, "a.x", "code", {"files": []}) + (("the tree",) if family == "python" else ())]


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_check_calls_main_s_family_check(language, recorded_checks):
    assert _check(language) == _main_check(language)


@pytest.mark.parametrize("family", FAMILIES)
def test_check_of_each_family_by_itself(family, recorded_checks):
    """A family's name given as a language runs no check unless it is also a language's; each language of the family
    runs its family's check"""
    assert _check(family) == _main_check(family)
    for language in language_table.FAMILY_ROW[family].languages:
        assert _check(language) == _main_check(language) != []


def test_check_asks_the_cell_s_reader(monkeypatch, recorded_checks):
    cell = language_checks.CELLS[("kotlin", LAYER_CHECK)]
    monkeypatch.setitem(language_checks.CELLS, ("kotlin", LAYER_CHECK), cell._replace(reader="rust"))
    assert _check("kotlin")[0][1] == "rust"
    monkeypatch.setitem(language_checks.CELLS, ("typescript", LAYER_CHECK),
                        language_checks.CELLS[("typescript", LAYER_CHECK)]._replace(reader="go"))
    assert _check("typescript")[0][1] == "go"


@pytest.mark.parametrize("language", NAMES)
def test_check_asks_the_cell_of_every_language(language, monkeypatch, recorded_checks):
    """Every language but Python (read by the ast, read_by_ast) runs the check its cell's reader names"""
    other = "go" if language_table.ROW[language].family != "go" else "rust"
    monkeypatch.setitem(language_checks.CELLS, (language, LAYER_CHECK),
                        language_checks.CELLS[(language, LAYER_CHECK)]._replace(reader=other))
    assert _check(language)[0][1] == ("python" if language == "python" else other)


@pytest.mark.parametrize("language", ("cobol", "", None, "jvm", "js", "tsx") + UNHASHABLE, ids=repr)
def test_check_of_a_value_supports_lets_through_by_force(language, monkeypatch, recorded_checks):
    """The look's L2: with supports forced open, a value outside the table gets no check and raises nothing, a value of
    no hash included, as on main. A family name that names no language (jvm, js) gets none either; main ran
    _check_jvm for "jvm" there (language_family gives a family name itself), which supports never lets through"""
    monkeypatch.setattr(DependencyChecker, "supports", staticmethod(lambda language: True))
    assert _check(language) == []


def test_js_ts_s_check_is_named_after_its_family():
    from headrace.checkers.dependency_languages import _DependencyLanguages
    assert "_check_js" in vars(_DependencyLanguages)
    assert not hasattr(DependencyChecker, "_check_js_ts")


# ---------- layers_of_import and layer_edges: an import that links several files ----------

def _layers_of_import(language, monkeypatch, importer="", languages=("python",)):
    checker, ctx = _checker(language, languages), _context(known=False)
    monkeypatch.setattr(checker, "_context", lambda project_map, importer=None: ctx)
    monkeypatch.setattr(checker, "layer_of_import", lambda importer, module, project_map=None: "one layer")
    return _outcome(checker.layers_of_import, importer, "pkg.mod"), ctx.calls


_MAIN_SEVERAL = {"r": "r"}


def _main_layers_of_import(language):
    family = _main(_MAIN_SEVERAL, language, None)
    return ((["one layer"], []) if family is None
            else ([family], [(family, "targets", ("pkg.mod", ""))]))


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_layers_of_import_are_main_s(language, monkeypatch):
    assert _layers_of_import(language, monkeypatch) == _main_layers_of_import(language)


@pytest.mark.parametrize("family", FAMILIES)
def test_layers_of_import_of_each_family_by_itself(family, monkeypatch):
    assert _layers_of_import(family, monkeypatch) == _main_layers_of_import(family)
    for language in language_table.FAMILY_ROW[family].languages:
        assert _layers_of_import(language, monkeypatch) == _main_layers_of_import(language)


def test_layers_of_import_ask_the_family_row(monkeypatch):
    _replace(monkeypatch, "jvm", import_links_several=True)
    assert _layers_of_import("java", monkeypatch) == (["jvm"], [("jvm", "targets", ("pkg.mod", ""))])
    _replace(monkeypatch, "r", import_links_several=False)
    assert _layers_of_import("r", monkeypatch) == (["one layer"], [])


@pytest.mark.parametrize("language", NAMES)
def test_layers_of_import_ask_the_row_of_every_language_s_family(language, monkeypatch):
    """With import_links_several the files come from the family's index (a stand-in for the families of INDEX_FIELDS;
    the Go modules, the JS/TS workspaces and Python have no targets to give)"""
    family = language_table.ROW[language].family
    _replace(monkeypatch, family, import_links_several=False)
    assert _layers_of_import(language, monkeypatch) == (["one layer"], [])
    _replace(monkeypatch, family, import_links_several=True)
    found = _layers_of_import(language, monkeypatch)
    if family in INDEX_FIELDS:
        assert found == ([family], [(family, "targets", ("pkg.mod", ""))])
    else:
        assert found[0][0] == "raised"


def _layer_edges(language, monkeypatch, importer="src/a.zz", languages=("python",)):
    """The edges of one import of importer (src/a.zz: its extension names no language, so the checker's language is its
    language); each way of layer_edges answers with a layer of its own"""
    checker, ctx = _checker(language, languages), _context(known=False)
    monkeypatch.setattr(checker, "_context", lambda project_map, importer=None: ctx)
    monkeypatch.setattr(checker, "_python_target_layers", lambda *arguments: ["python"])
    monkeypatch.setattr(checker, "_classify_rust", lambda *arguments: ("rust", True))
    monkeypatch.setattr(checker, "layers_of_import", lambda importer, module, project_map=None: ["several", "more"])
    monkeypatch.setattr(checker, "_classify", lambda *arguments: ("classified", True))
    return _outcome(checker.layer_edges, {"imports": {importer: ["m"]}, "files": []})


def test_the_importer_s_language_decides_not_the_checker_s(monkeypatch):
    """The look's L1: an R file of a project whose checker is Python's links several files, and a Python file of one
    whose checker is R's does not (main asked the importer's language, language_for_path, as now)"""
    project = ("python", "r")
    assert _layers_of_import("python", monkeypatch, "src/a.R", project) == (
        ["r"], [("r", "targets", ("pkg.mod", "src/a.R"))])
    assert _layers_of_import("r", monkeypatch, "src/a.py", ("r", "python")) == (["one layer"], [])
    assert _layer_edges("python", monkeypatch, "src/a.R", project) == [("src", "more"), ("src", "several")]
    assert _layer_edges("r", monkeypatch, "src/b.zz", ("r", "go")) == [("src", "more"), ("src", "several")]
    assert _layer_edges("r", monkeypatch, "src/a.go", ("r", "go")) == [("src", "classified")]


# main: `language in ("csharp", "swift")` (every file it links, implicit ones too), read_by_ast, `== "rust"`, `== "r"`
_MAIN_EDGES = {"csharp": [("src", "cs")], "swift": [("src", "cs")], "python": [("src", "python")],
               "rust": [("src", "rust")], "r": [("src", "more"), ("src", "several")]}


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_layer_edges_are_main_s(language, monkeypatch):
    assert _layer_edges(language, monkeypatch) == _main(_MAIN_EDGES, language, [("src", "classified")])


@pytest.mark.parametrize("family", FAMILIES)
def test_layer_edges_of_each_family_by_itself(family, monkeypatch):
    assert _layer_edges(family, monkeypatch) == _main(_MAIN_EDGES, family, [("src", "classified")])
    for language in language_table.FAMILY_ROW[family].languages:
        assert _layer_edges(language, monkeypatch) == _main(_MAIN_EDGES, language, [("src", "classified")])


def test_layer_edges_ask_the_family_row(monkeypatch):
    _replace(monkeypatch, "go", import_links_several=True)
    assert _layer_edges("go", monkeypatch) == [("src", "more"), ("src", "several")]
    _replace(monkeypatch, "r", import_links_several=False)
    assert _layer_edges("r", monkeypatch) == [("src", "classified")]


@pytest.mark.parametrize("language", NAMES)
def test_layer_edges_ask_the_row_of_every_language_s_family(language, monkeypatch):
    """C#, Swift, Python and Rust take their own way before the column is asked (main's order); every other language
    takes the several files where import_links_several holds"""
    family = language_table.ROW[language].family
    first = {"csharp": [("src", "cs")], "swift": [("src", "cs")], "python": [("src", "python")],
             "rust": [("src", "rust")]}
    _replace(monkeypatch, family, import_links_several=True)
    assert _layer_edges(language, monkeypatch) == first.get(language, [("src", "more"), ("src", "several")])
    _replace(monkeypatch, family, import_links_several=False)
    assert _layer_edges(language, monkeypatch) == first.get(language, [("src", "classified")])


# ---------- core_families._fallback_resolution: the manifest families' models read from disk ----------

class _JsIndex:
    def __init__(self, workspaces, aliases):
        self.given = (workspaces, aliases)


def _fallback(language, languages, monkeypatch, tmp_path):
    """The fallback context of a project of languages for language: (its Go modules, Go links, the JS/TS workspaces'
    models or None), every model read by a stand-in"""
    from headrace import core_families, go_modules, js_workspaces
    from headrace.core_families import _CoreFamilies
    monkeypatch.setattr(core_families, "walk_source_files", lambda root, suffixes, gitignore=None: ["a"])
    monkeypatch.setattr(go_modules, "find_go_modules", lambda root, files: {"": "example.com/m"})
    monkeypatch.setattr(go_modules, "find_go_links", lambda root, modules, files: {"the": "links"})
    monkeypatch.setattr(js_workspaces, "js_workspace_model", lambda root, files: "workspaces")
    monkeypatch.setattr(js_workspaces, "js_alias_model", lambda root, files: "aliases")
    monkeypatch.setattr(js_workspaces, "JsWorkspaceIndex", _JsIndex)

    class Core(_CoreFamilies):
        def _disk_families(self, language):
            return []

    core = Core()
    core.languages, core.project_path, core.gitignore, core.config = languages, tmp_path, None, {}
    found = _outcome(core._fallback_resolution, language)
    if isinstance(found, tuple):
        return found
    workspaces = found.js_workspaces
    return found.go_modules, found.go_links, workspaces.given if isinstance(workspaces, _JsIndex) else None


# main: `if "go" in families`, `if "js" in families`, families being language_family of the project's languages and
# of language (a family name given as a language is itself)
_MAIN_FALLBACK = {"go": "go", "javascript": "js", "typescript": "js", "js": "js"}
_FALLBACK = {"go": ({"": "example.com/m"}, {"the": "links"}, None), "js": ({}, None, ("workspaces", "aliases")),
             None: ({}, None, None)}


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_the_fallback_reads_main_s_models(language, monkeypatch, tmp_path):
    expected = (("raised", TypeError) if not isinstance(language, (str, type(None)))
                else _FALLBACK[_main(_MAIN_FALLBACK, language, None)])
    assert _fallback(language, (), monkeypatch, tmp_path) == expected


@pytest.mark.parametrize("family", FAMILIES)
def test_the_fallback_of_each_family_by_itself(family, monkeypatch, tmp_path):
    assert _fallback(family, (), monkeypatch, tmp_path) == _FALLBACK[_main(_MAIN_FALLBACK, family, None)]
    for language in language_table.FAMILY_ROW[family].languages:
        assert _fallback("python", (language,), monkeypatch, tmp_path) == _FALLBACK[
            _main(_MAIN_FALLBACK, language, None)]


def test_the_fallback_of_a_project_of_go_and_typescript_reads_both(monkeypatch, tmp_path):
    assert _fallback("python", ("typescript", "go"), monkeypatch, tmp_path) == (
        {"": "example.com/m"}, {"the": "links"}, ("workspaces", "aliases"))


def test_the_fallback_asks_the_table(monkeypatch, tmp_path):
    from headrace import core_families
    monkeypatch.setattr(core_families, "MANIFEST_INDEX_FAMILIES", ("js",))
    assert _fallback("go", (), monkeypatch, tmp_path) == _FALLBACK[None]
    monkeypatch.setattr(core_families, "MANIFEST_INDEX_FAMILIES", ("go", "js"))
    _replace_language(monkeypatch, "kotlin", family="go")
    assert _fallback("kotlin", (), monkeypatch, tmp_path) == _FALLBACK["go"]


@pytest.mark.parametrize("language", NAMES)
def test_the_fallback_asks_the_table_for_every_language(language, monkeypatch, tmp_path):
    """The subset decides for every language: left out, no model is read; put in, the family's model is read (a family
    without one has no _fallback_<family> to call)"""
    from headrace import core_families
    family = language_table.ROW[language].family
    monkeypatch.setattr(core_families, "MANIFEST_INDEX_FAMILIES", ())
    assert _fallback(language, (), monkeypatch, tmp_path) == _FALLBACK[None]
    monkeypatch.setattr(core_families, "MANIFEST_INDEX_FAMILIES", (family,))
    assert _fallback(language, (), monkeypatch, tmp_path) == _FALLBACK.get(family, ("raised", AttributeError))


# ---------- The columns and what the dispatches call ----------

def test_the_columns_are_main_s_literals():
    """The families each column names are the ones main's literals named (imports_by_own_index: those of main's
    _classify, which are main's _is_external's and C++)"""
    def having(column):
        return {row.name for row in FAMILY_ROWS if getattr(row, column)}
    assert having("imports_by_own_index") == {"go", "jvm", "rust", "php", "csharp", "swift", "cpp", "r"}
    assert having("imports_as_paths") == {"js"}
    assert having("import_links_several") == {"r"}
    assert language_table.MANIFEST_INDEX_FAMILIES == ("js", "go")
    assert {language: language_checks.CELLS[(language, LAYER_CHECK)].reader for language in NAMES} == _MAIN_CHECK


def test_each_family_the_table_names_has_what_the_dispatch_calls():
    """So that a new row is pointed here instead of failing at run time"""
    from headrace.core import CoreChecker
    from headrace.sync import RESOLUTION_INDEXES
    for row in FAMILY_ROWS:
        if row.imports_by_own_index:
            assert callable(getattr(DependencyChecker, f"_is_external_{row.name}", None)), row.name
            assert callable(getattr(DependencyChecker, f"_classify_{row.name}", None)), row.name
        if row.import_links_several:
            assert row.name in RESOLUTION_INDEXES, row.name
        if row.manifest_index:
            assert callable(getattr(CoreChecker, f"_fallback_{row.name}", None)), row.name
    for language in language_checks.languages_running(LAYER_CHECK):
        reader = language_checks.CELLS[(language, LAYER_CHECK)].reader
        assert callable(getattr(DependencyChecker, f"_check_{reader}", None)), language
