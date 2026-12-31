"""The one place where the file of a Python absolute import is looked for (headrace.python_places.PythonPlaces; register
row C07-5, step 1): its own answer, one project file or none; the paths at which a module that is not written would lie;
and whether a first name stands at the project's top. Each test asks for the module inside itself."""
import sys

import pytest

from _python_layouts import LAYOUTS, made_imports, main_s_table
from _python_lookup_of_main import file_of_import

TOP, SRC = ["app/x.py", "app/x/__init__.py"], ["src/app/x.py", "src/app/x/__init__.py"]


def _places(files, standard_library=sys.stdlib_module_names):
    from headrace.python_places import PythonPlaces
    return PythonPlaces(set(files), standard_library)


# ---------- own: one file, or none ----------

@pytest.mark.parametrize("name", LAYOUTS)
def test_its_own_answer_is_main_s(name):
    row = main_s_table()[name]
    places = _places(path for path in LAYOUTS[name].files if path.endswith(".py"))
    for importer, modules in row["imports"].items():
        for readings in modules.values():
            for reading, target in readings.items():
                assert places.own(importer, reading) == target, (importer, reading)


def test_its_own_answer_on_made_trees_is_the_second_program_s():
    differ, last, places = [], None, None
    for files, importer, module in made_imports():
        if files is not last:
            last, places, held = files, _places(files), set(files)
        answer = places.own(importer, module)
        if answer != file_of_import(held, importer, module):
            differ.append((files, importer, module, answer))
    assert differ == []


def test_its_own_answer_asks_for_names_and_no_standard_library_module():
    files = ["app/x.py", "app/not-a-name.py", "json.py", "vendorlib.py"]
    assert _places(files).own("main.py", "app.x") == "app/x.py"
    assert _places(files).own("main.py", "app.not-a-name") is None
    assert _places(files).own("main.py", "json") is None
    assert _places(files).own("main.py", "vendorlib") == "vendorlib.py"
    assert _places(files, {"vendorlib"}).own("main.py", "vendorlib") is None


def test_a_package_goes_before_a_module_of_its_name():
    places = _places(["app.py", "app/__init__.py", "one.py", "__init__.py"])
    assert places.file_of("app") == "app/__init__.py" and places.file_of("one") == "one.py"
    assert places.file_of("") == "__init__.py" and places.file_of("two") is None


# ---------- unwritten: where a module that is not written would lie ----------

@pytest.mark.parametrize("files, module, paths", [
    (["app/page.py"], "app.x", TOP),
    (["src/app/page.py"], "app.x", SRC),
    (["app/page.py", "src/app/page.py"], "app.x", TOP + SRC),
    (["app/page.ts"], "app.x", TOP),  # a first name counts whatever the language of its files
    (["app.js"], "app.x", TOP),
    (["src/app.js"], "app.x", SRC),
    (["backend/app/page.py"], "app.x", []),  # the name stands nowhere at the top
    (["app/page.py", "json/page.py"], "json.x", []),  # a standard-library name
    (["app/page.py"], "app.not-a-name", ["app/not-a-name.py", "app/not-a-name/__init__.py"]),  # it asks for no names
    ([], "app.x", TOP + SRC),  # no files known: every first name but the standard library's
    ([], "json.x", []),
], ids=["top", "src", "both", "another-language", "a-file-at-the-top", "a-file-in-src", "nowhere", "standard-library",
        "no-identifier", "no-files", "no-files-standard-library"])
def test_where_a_module_that_is_not_written_would_lie(files, module, paths):
    assert _places(files).unwritten(module) == paths


# ---------- the first names of the project's top ----------

@pytest.mark.parametrize("files, name, stands", [
    (["app/page.py"], "app", True), (["app.py"], "app", True), (["src/app/page.py"], "app", True),
    (["src/app.py"], "app", True), (["app/page.ts"], "app", True), (["src/app.py"], "src", True),
    (["backend/app/page.py"], "app", False), (["backend/src/app.py"], "app", False), ([], "app", False),
    # a file's name counts up to its last dot
    (["app.config.js"], "app", False), (["app.config.js"], "app.config", True), (["src/app.config.js"], "app", False)])
def test_whether_a_first_name_stands_at_the_top(files, name, stands):
    assert _places(files).at_the_top(name) is stands


def test_the_names_at_the_top_and_those_under_src():
    places = _places(["src/pkg/mod.py", "app.py", "lib/x/y.js", "src/one.py"])
    assert places.names_at_the_top == {"src", "app", "lib"} and places.names_under_src == {"pkg", "one"}
