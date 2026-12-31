"""The facts init and the rules' defaults asked by comparing a family with a literal now ask the table of languages
(stream lang-guard-family, cluster C9: init's per-family proposals and defaults).

Each fact is a column of the family rows (language_table.FamilyRow), and each site reads it:
- test_dir_names: the names (and name forms) of the test directories init proposes (config_proposal_globs);
- naming_inferred: init infers the family's naming from the project's code, by infer_<family>_naming (config_infer,
  config_infer_families, config_fallback);
- test_presence_default: the built-in test_presence.enabled of the family (config_deviations, config_lint_families);
- checks_constants: the family's reader checks the names of constants, so naming.constants reaches it (config_keys);
- layer_dir_names and mirrored_header_root: the layer directory names a project of the family also takes, and the
  root below which its headers mirror the layers (config_infer);
- py_js_reach: a shared value of a key whose reach is primary+py/js reaches the family's files whatever the primary
  family is (config_keys.reaches). It is a field of its own, not the families every scan reads: the designer's
  warning of 2026-12-14 (section 5 point 1), a reach and a scan set are two concepts that are equal today.

For each site, two halves (the pattern of tests/test_language_comparisons_ask_the_table.py): the answer is the one
main 1c699365's comparison gave, for every name of the table, every family by itself and values outside it (the
_main_* functions below are main's literals, written once here); and a family row changed at run time changes the
answer (the table decides, not a literal beside the code).
"""
import ast
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import language_table
from headrace.language_table import FAMILY_ROWS, ROWS

ROOT = Path(__file__).resolve().parent.parent
NAMES = tuple(row.name for row in ROWS)
FAMILIES = tuple(row.name for row in FAMILY_ROWS)
# Every language and family name, the titles (a name in another case: R, C++), and values outside the table
VALUES = tuple(dict.fromkeys(NAMES + FAMILIES + tuple(row.title for row in ROWS) + (
    None, "", "cobol", "tsx", "c_sharp", "CPP", "Cpp", "JS", "Python")))
# The values a site that takes any value of a rules file or a caller may also receive (no hash)
UNHASHABLE = ([], {}, ["r"])


def _replace(monkeypatch, family: str, **columns) -> None:
    """The family row of family with columns changed, for the test's duration"""
    monkeypatch.setitem(language_table.FAMILY_ROW, family, language_table.FAMILY_ROW[family]._replace(**columns))


def _main_family(value):
    """languages.language_family on main"""
    if value in ("javascript", "typescript"):
        return "js"
    if value in ("java", "kotlin"):
        return "jvm"
    return value


# ---------- test_dir_names: config_proposal_globs._family_directories ----------

_GENERIC = ("tests", "test", "__tests__", "spec", "testdata")
_MAIN_DIRECTORIES = {
    "php": ("Test", "Tests", "__tests__", "spec", "test", "tests"),
    "csharp": ("Test", "Tests", "test", "tests", "*Tests", "*Test", "*Specs"),
    "swift": ("Tests", "Test", "UITests", "tests", "test", "*Tests", "*Test", "*Specs"),
    "cpp": ("gtest", "test", "testing", "tests", "unittest", "unittests"),
    "r": ("tests", "inst/tinytest"),
}


def _main_directories(family):
    """config_proposal_globs._family_directories on main (its constants' values written out)"""
    if family in ("python", "js", "go"):
        return _GENERIC
    return _MAIN_DIRECTORIES.get(family, ()) if isinstance(family, str) else ()


@pytest.mark.parametrize("family", VALUES, ids=repr)
def test_the_test_directories_init_proposes_are_main_s(family):
    from headrace.config_proposal_globs import _family_directories
    assert _family_directories(family) == _main_directories(family)


@pytest.mark.parametrize("language", NAMES)
def test_the_test_directory_globs_of_each_language_are_main_s(language):
    from headrace.config_proposal_globs import directory_globs_of_tests
    assert directory_globs_of_tests(language) == tuple(
        f"**/{name}/**" for name in _main_directories(_main_family(language)))


def test_the_test_directories_ask_the_family_row(monkeypatch):
    """Mutant: the directories are chosen by `family == "php"` and the like again (a literal beside the code)"""
    from headrace.config_proposal_globs import _family_directories, directory_globs_of_tests
    _replace(monkeypatch, "go", test_dir_names=("checks",))
    _replace(monkeypatch, "jvm", test_dir_names=_MAIN_DIRECTORIES["r"])
    _replace(monkeypatch, "r", test_dir_names=())
    assert _family_directories("go") == ("checks",) and directory_globs_of_tests("go") == ("**/checks/**",)
    assert _family_directories("jvm") == ("tests", "inst/tinytest") and _family_directories("r") == ()


@pytest.mark.parametrize("old, names", [
    ("php_symbols", ("PHP_TEST_DIR_NAMES",)), ("csharp_symbols", ("CSHARP_TEST_DIR_NAMES", "CSHARP_TEST_SUFFIXES")),
    ("swift_symbols", ("SWIFT_TEST_DIR_NAMES", "SWIFT_TEST_DIR_SUFFIXES")), ("cpp_files", ("CPP_TEST_DIRS",))])
def test_the_family_modules_read_their_test_directories_from_the_table(old, names):
    """The constants moved into the table (as the test-file names did): each family module re-exports the table's
    object, so the rule that makes a test file and the directories init proposes cannot part"""
    from _split import assert_moved
    assert_moved("headrace." + old, "headrace.language_table", names)


def test_the_generic_test_directories_are_the_table_s():
    from headrace.checkers import family_test_rules
    assert family_test_rules.TEST_DIR_NAMES == frozenset(language_table.GENERIC_TEST_DIRS)
    assert isinstance(family_test_rules.TEST_DIR_NAMES, frozenset)


# ---------- naming_inferred: config_infer, config_infer_families, config_fallback ----------

class _Inferring:
    """A stand-in for the configuration manager: an inference for every family name (infer_<x>_naming answers its
    own name), so the answer shows which one the site chose, and none where it chose none"""
    loaded_from = None
    config: dict = {}
    defaulted_sections = ()
    gitignore = None

    def __init__(self, language=None, reach=None):
        self.language, self.reach_language = language, reach
        self.style_counts = {"functions": (1, 1)}

    def get_naming_config(self):
        return {"functions": "default"}

    def __getattr__(self, name):
        if name.startswith("infer_") and name.endswith("_naming"):
            return lambda gitignore: {"functions": name}
        raise AttributeError(name)


def _main_inferred(name):
    """The inference main's dict {"cpp": ..., "r": ...} chose for name (None: none)"""
    return f"infer_{name}_naming" if name in ("cpp", "r") else None


@pytest.mark.parametrize("value", VALUES, ids=repr)
def test_the_naming_inferred_for_the_reach_language_is_main_s(value):
    from headrace.config_infer import _ConfigInfer
    for manager in (_Inferring(language=value), _Inferring(language="python", reach=value)):
        chosen = _main_inferred(manager.reach_language or manager.language)
        expected = ({"functions": chosen}, {"functions"}) if chosen else ({"functions": "default"}, set())
        assert _ConfigInfer._naming_and_decided(manager) == expected


@pytest.mark.parametrize("family", VALUES, ids=repr)
def test_the_naming_inferred_per_family_is_main_s(family):
    from headrace.config_infer_families import _inferred_naming
    chosen = _main_inferred(family)
    assert _inferred_naming(_Inferring(), family, False) == ({"functions": chosen} if chosen else {})


@pytest.mark.parametrize("value", VALUES, ids=repr)
def test_the_fallback_note_is_main_s(value, monkeypatch):
    from headrace import config_fallback
    from headrace.languages import LANGUAGE_TITLES
    monkeypatch.setattr(config_fallback, "reach_of", lambda project_path: value)
    family = _main_family(value)
    expected = config_fallback.INFERRED_NAMING_NOTE.format(language=LANGUAGE_TITLES[family]) \
        if family in ("cpp", "r") else ""
    assert config_fallback.fallback_note("anywhere") == expected


def test_the_naming_inference_asks_the_family_row(monkeypatch):
    """Mutant: the inference is chosen by a dict {"cpp": ..., "r": ...} or the list _INFERRED again"""
    from headrace import config_fallback
    from headrace.config_infer import _ConfigInfer
    from headrace.config_infer_families import _inferred_naming
    _replace(monkeypatch, "go", naming_inferred=True)
    _replace(monkeypatch, "r", naming_inferred=False)
    assert _ConfigInfer._naming_and_decided(_Inferring(language="go"))[0] == {"functions": "infer_go_naming"}
    assert _ConfigInfer._naming_and_decided(_Inferring(language="r"))[0] == {"functions": "default"}
    assert _inferred_naming(_Inferring(), "go", False) == {"functions": "infer_go_naming"}
    assert _inferred_naming(_Inferring(), "r", False) == {}
    monkeypatch.setattr(config_fallback, "reach_of", lambda project_path: "go")
    assert "default styles of Go." in config_fallback.fallback_note("anywhere")
    monkeypatch.setattr(config_fallback, "reach_of", lambda project_path: "r")
    assert config_fallback.fallback_note("anywhere") == ""


def test_the_naming_inference_asks_the_family_of_the_language(monkeypatch):
    """A language of a family of two languages is asked through its family (mutant: _family_of or fallback_note asks
    the row of the language's own name, which only a family named after its one language answers)"""
    from headrace import config_fallback, languages
    from headrace.config_infer import _ConfigInfer
    _replace(monkeypatch, "jvm", naming_inferred=True)
    assert _ConfigInfer._naming_and_decided(_Inferring(language="kotlin"))[0] == {"functions": "infer_jvm_naming"}
    assert _ConfigInfer._naming_and_decided(_Inferring(language="python", reach="java"))[0] == {
        "functions": "infer_jvm_naming"}
    monkeypatch.setitem(languages.LANGUAGE_TITLES, "jvm", "Java or Kotlin")  # the note names the family's title
    monkeypatch.setattr(config_fallback, "reach_of", lambda project_path: "kotlin")
    assert "default styles of Java or Kotlin." in config_fallback.fallback_note("anywhere")


def test_each_family_whose_naming_is_inferred_has_its_inference():
    """The site calls infer_<family>_naming for a family the table marks: each has it, so a new mark is pointed
    here instead of failing at run time"""
    from headrace.config import ConfigManager
    marked = [row.name for row in FAMILY_ROWS if row.naming_inferred]
    assert marked
    for family in marked:
        assert callable(getattr(ConfigManager, f"infer_{family}_naming", None)), family


# ---------- test_presence_default: config_deviations, config_lint_families ----------

@pytest.mark.parametrize("family", VALUES + UNHASHABLE, ids=repr)
def test_the_family_default_of_test_presence_is_main_s(family):
    from headrace.config_deviations import _family_default
    assert _family_default(family, "test_presence.enabled") is (family != "r")


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_the_built_in_test_presence_of_a_language_is_main_s(language):
    from headrace.config_lint_families import built_in_value
    assert built_in_value("test_presence.enabled", language) is (language != "r")


def test_the_test_presence_default_asks_the_family_row(monkeypatch):
    """Mutant: `family != "r"` or `language != "r"` again"""
    from headrace.config_deviations import _family_default
    from headrace.config_lint_families import built_in_value
    _replace(monkeypatch, "jvm", test_presence_default=False)
    _replace(monkeypatch, "r", test_presence_default=True)
    assert _family_default("jvm", "test_presence.enabled") is False
    assert _family_default("r", "test_presence.enabled") is True
    assert built_in_value("test_presence.enabled", "kotlin") is False
    assert built_in_value("test_presence.enabled", "r") is True


def test_the_test_presence_default_is_the_checker_s_own_decision():
    """The column and the test-file check agree for every family. The check decides R's "off unless written" by itself
    (TestCoverageChecker.r_enabled gates the files of R_LOWER_SUFFIXES; checkers/coverage.py), and does not read the
    column yet: the cluster of the FAMILY stream that owns checkers/coverage.py is to make it read the column, and
    until then this test holds the two in step (the lead's ruling M3 on the look at cluster C9)"""
    from headrace.checkers.base import file_extension
    from headrace.checkers.coverage import TestCoverageChecker
    from headrace.checkers.coverage_languages import R_LOWER_SUFFIXES
    from headrace.languages import family_suffixes
    checker = TestCoverageChecker(ROOT, config={}, gitignore=None)
    assert checker.enabled is True and checker.r_enabled is False  # nothing written: on, but not for the gated files
    assert TestCoverageChecker(ROOT, config={"enabled": True}, gitignore=None).r_enabled is True
    for family in FAMILY_ROWS:  # every family by itself
        gated = any(file_extension("x" + suffix) in R_LOWER_SUFFIXES for suffix in family_suffixes(family.name))
        assert family.test_presence_default is not gated, family.name


# ---------- checks_constants: config_keys, the families naming.constants reaches ----------

def test_the_families_naming_constants_reaches_are_main_s():
    from headrace.config_keys import FAMILIES, row
    expected = tuple(family for family in FAMILIES if family != "r")
    assert row("naming.constants").families == expected
    assert row("overrides[].constants").families == expected
    for family in FAMILY_ROWS:  # every family by itself
        assert (family.name in row("naming.constants").families) is (family.name != "r"), family.name


def test_a_family_that_checks_no_constants_has_no_constants_style():
    """The two cells agree: a family whose reader checks no constant names has no default style for them"""
    for family in FAMILY_ROWS:
        if not family.checks_constants:
            assert all(language_table.ROW[name].naming.get("constants") is None for name in family.languages)


_RELOADED = """
import importlib, sys
sys.path.insert(0, {src!r})
from headrace import config_keys, language_table as table
changed = {{"go": False, "r": True}}
table.FAMILY_ROW.update((name, table.FAMILY_ROW[name]._replace(checks_constants=value)) for name, value in changed.items())
table.FAMILY_ROWS = tuple(table.FAMILY_ROW[row.name] for row in table.FAMILY_ROWS)
importlib.reload(config_keys)
print(",".join(config_keys.row("naming.constants").families))
"""


def test_the_families_naming_constants_reaches_ask_the_family_rows(tmp_path):
    """Mutant: `family != "r"` again. The key table is built when config_keys is imported, so a process of its own
    changes the rows and imports it again"""
    done = subprocess.run([sys.executable, "-I", "-c", _RELOADED.format(src=str(ROOT / "src"))], cwd=tmp_path,
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == ",".join(family for family in FAMILIES if family != "go")


# ---------- py_js_reach: config_keys.reaches ----------

def _main_reaches(reach, family, primary_family):
    from headrace.config_keys import ALL_REACH, PRIMARY_PY_JS
    return (reach == ALL_REACH or family == primary_family
            or (reach == PRIMARY_PY_JS and family in ("python", "js")))


@pytest.mark.parametrize("family", VALUES + UNHASHABLE, ids=repr)
def test_what_a_shared_value_reaches_is_main_s(family):
    from headrace.config_keys import REACHES, reaches
    for reach in REACHES + ("other", None):
        for primary in FAMILIES + (None, "cobol"):
            assert reaches(reach, family, primary) == _main_reaches(reach, family, primary), (reach, primary)


def test_the_reach_asks_its_own_column(monkeypatch):
    """Mutant: `family in ("python", "js")` again"""
    from headrace.config_keys import PRIMARY_PY_JS, reaches
    _replace(monkeypatch, "python", py_js_reach=False)
    _replace(monkeypatch, "go", py_js_reach=True)
    assert not reaches(PRIMARY_PY_JS, "python", "rust")
    assert reaches(PRIMARY_PY_JS, "go", "rust")
    assert reaches(PRIMARY_PY_JS, "js", "rust")


def test_the_reach_is_not_the_scan_set(monkeypatch):
    """A change of the families every scan reads changes no reach (mutant: the reach asks EVERY_SCAN_FAMILIES or the
    own_project column)"""
    from headrace.config_keys import PRIMARY_PY_JS, reaches
    _replace(monkeypatch, "python", own_project=True)
    _replace(monkeypatch, "go", own_project=False)
    monkeypatch.setattr(language_table, "EVERY_SCAN_FAMILIES", ("go",))
    assert reaches(PRIMARY_PY_JS, "python", "rust") and reaches(PRIMARY_PY_JS, "js", "rust")
    assert not reaches(PRIMARY_PY_JS, "go", "rust")


def _table_from(tree: ast.Module):
    """The table module made again from its syntax tree, beside the imported one (nothing in sys.modules changes)"""
    import importlib.util
    spec = importlib.util.spec_from_file_location("headrace.language_table", language_table.__file__)
    module = importlib.util.module_from_spec(spec)
    exec(compile(ast.fix_missing_locations(tree), language_table.__file__, "exec"), module.__dict__)
    return module


def _table_tree():
    """The table module's syntax tree, and its go row: the one `_family(...)` call whose first argument is the
    constant "go"; with every `_family(...)` call (the family rows)"""
    tree = ast.parse(Path(language_table.__file__).read_text(encoding="utf-8"))
    rows = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "_family"]
    go = [row for row in rows if row.args and isinstance(row.args[0], ast.Constant) and row.args[0].value == "go"]
    assert len(go) == 1
    return tree, go[0], rows


def test_the_named_subsets_are_built_from_own_project_not_from_the_reach():
    """The subsets the table builds when it is imported (EVERY_SCAN_FAMILIES, OWN_PROJECT_FAMILIES) follow own_project
    and not py_js_reach (mutant: EVERY_SCAN_FAMILIES derived from py_js_reach); built again from the table's syntax
    tree with the reach moved from Python and JS/TS to Go, and with Go's own_project (the row's positional argument 1)
    turned off. The edits are made on the tree, so no layout and no order of the rows' keywords matters"""
    tree, go, rows = _table_tree()
    dropped = 0
    for row in rows:
        kept = [keyword for keyword in row.keywords if keyword.arg != "py_js_reach"]
        dropped += len(row.keywords) - len(kept)
        row.keywords = kept
    assert dropped == 2
    go.keywords.append(ast.keyword(arg="py_js_reach", value=ast.Constant(True)))
    table = _table_from(tree)
    assert [row.name for row in table.FAMILY_ROWS if row.py_js_reach] == ["go"]
    assert table.EVERY_SCAN_FAMILIES == ("python", "js")
    assert table.OWN_PROJECT_FAMILIES == ("go", "jvm", "rust", "php", "csharp", "swift", "cpp", "r")
    tree, go, _ = _table_tree()
    go.args[1] = ast.Constant(False)
    table = _table_from(tree)
    assert table.EVERY_SCAN_FAMILIES == ("python", "js", "go")
    assert table.OWN_PROJECT_FAMILIES == ("jvm", "rust", "php", "csharp", "swift", "cpp", "r")
    assert [row.name for row in table.FAMILY_ROWS if row.py_js_reach] == ["python", "js"]


@pytest.fixture
def go_project_with_python(tmp_path):
    (tmp_path / "go.mod").write_text("module example.com/x\n\ngo 1.21\n")
    (tmp_path / "main.go").write_text("package main\n\nfunc Main() {}\n")
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "x.py").write_text("def f():\n    return 1\n")
    return tmp_path


def test_the_scan_set_is_not_the_reach(go_project_with_python, monkeypatch):
    """A change of the reach changes no scan set at run time: the scan reads the own_project column's set (mutant: the
    scan asks py_js_reach when it runs; the subsets built at import: the test before)"""
    from headrace import Headrace
    from headrace.config_infer_families import scanned_languages
    _replace(monkeypatch, "python", py_js_reach=False)
    _replace(monkeypatch, "go", py_js_reach=True)
    assert language_table.EVERY_SCAN_FAMILIES == tuple(row.name for row in FAMILY_ROWS if not row.own_project)
    assert scanned_languages(Headrace(str(go_project_with_python)), "python_standard").languages == ("go", "python")
    assert [row.name for row in FAMILY_ROWS if row.py_js_reach] == ["python", "js"]
    assert language_table.EVERY_SCAN_FAMILIES == ("python", "js")  # equal today, two columns


# ---------- layer_dir_names and mirrored_header_root: config_infer.infer_layers ----------

_CPP_PROJECT = ("CMakeLists.txt", "src/views/a.cc", "include/proj/views/a.h", "src/core/b.cc", "include/proj/core/b.h",
                "gui/x.cc", "src/models/m.cc")
# infer_layers on main over _CPP_PROJECT with the project's languages ("cpp",), as the primary language is cpp or not
_MAIN_CPP = {"presentation": "gui/**, include/**/views/**, src/views/**",
             "services": "include/**/core/**, src/core/**", "models": "src/models/**"}
_MAIN_OTHER = {"presentation": "include/proj/views/**, src/views/**", "models": "src/models/**"}


@pytest.fixture
def cpp_project(tmp_path):
    for rel in _CPP_PROJECT:
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
    return tmp_path


def _layers(root, language):
    from headrace.config import ConfigManager
    manager = ConfigManager(root, language="cpp")
    manager.language, manager.languages = language, ("cpp",)
    return {layer["name"]: layer["pattern"] for layer in manager.infer_layers(gitignore=None)}


@pytest.mark.parametrize("language", VALUES, ids=repr)
def test_the_layers_a_project_s_language_takes_are_main_s(cpp_project, language):
    assert _layers(cpp_project, language) == (_MAIN_CPP if language == "cpp" else _MAIN_OTHER)


def test_the_layer_names_and_the_mirror_ask_the_family_row(cpp_project, monkeypatch):
    """Mutant: `self.language == "cpp"` again, at either site"""
    cpp = language_table.FAMILY_ROW["cpp"]
    _replace(monkeypatch, "go", layer_dir_names=cpp.layer_dir_names, mirrored_header_root=cpp.mirrored_header_root)
    assert _layers(cpp_project, "go") == _MAIN_CPP
    _replace(monkeypatch, "cpp", layer_dir_names=())
    assert _layers(cpp_project, "cpp") == {"presentation": "include/**/views/**, src/views/**",
                                           "models": "src/models/**"}
    _replace(monkeypatch, "cpp", layer_dir_names=cpp.layer_dir_names, mirrored_header_root=None)
    assert _layers(cpp_project, "cpp")["presentation"] == "gui/**, include/proj/views/**, src/views/**"


def test_the_layers_ask_the_family_of_the_language(cpp_project, monkeypatch):
    """A language of a family of two languages is asked through its family, and the mirror's root is the row's value
    wherever it is written (mutants: the row of the language's own name; "include" written back beside the root)"""
    cpp = language_table.FAMILY_ROW["cpp"]
    _replace(monkeypatch, "jvm", layer_dir_names=cpp.layer_dir_names, mirrored_header_root="include")
    assert _layers(cpp_project, "kotlin") == _MAIN_CPP
    (cpp_project / "inc" / "proj" / "views").mkdir(parents=True)
    (cpp_project / "inc" / "proj" / "views" / "b.h").write_text("", encoding="utf-8")
    _replace(monkeypatch, "go", mirrored_header_root="inc")
    assert _layers(cpp_project, "go")["presentation"] == "inc/**/views/**, include/proj/views/**, src/views/**"


def test_the_cpp_layer_names_are_the_table_s():
    from headrace.config import ConfigManager
    assert language_table.FAMILY_ROW["cpp"].layer_dir_names is language_table.CPP_LAYER_DIRS
    assert ConfigManager.CPP_LAYER_DIR_NAMES == dict(language_table.CPP_LAYER_DIRS)


def test_every_family_row_hashes_and_shares_nothing_mutable():
    """A value of a row cannot change through what a module re-exports, and a row hashes (the look at cluster C9, M2;
    mutant: a column holding a dict again)"""
    from headrace.config import ConfigManager
    for family in FAMILY_ROWS:
        hash(family)
        for value in family:
            assert not isinstance(value, (dict, list, set)), (family.name, value)
    assert ConfigManager.CPP_LAYER_DIR_NAMES is not language_table.FAMILY_ROW["cpp"].layer_dir_names
