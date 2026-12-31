"""No reader reads a source file the project does not hold (the designer's letter 8 (a) of 2026-12-22, "a file the
project does not hold is not read", which the lead's ruling of the same day carries from the scan to every reader of a
source file): the row "source" of repository_files.FILE_KINDS follows a link only inside the project, so every reader
asks the one judge (project_place.contains) through the one reader, and the one reader SAYS such a file to the check
in hand, as the record of a link not read (repository_files.not_held_record), whatever the reader does next.

One test per reader: the source file is a symbolic link to a file outside the project, which holds text that would
change the reader's answer; the reader's answer is the answer it gives with no such file at all (nothing of the
target's text reaches it), and the record of the link not read is in the check in hand."""
import os
import sys
from types import SimpleNamespace

import pytest

from headrace.result_notes import Cut, check_in_hand, cuts_in_hand

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links of POSIX")

CONSEQUENCE = ("its names, imports and bodies are not in the scan's results and no check of another file reads it, so a "
               "duplicate body with it is not found and a dependency cycle through its imports is not seen")
CHECKS = ("dependency", "duplication", "duplicate_content", "dependency_cycle", "naming", "pattern", "test_presence")


def _record(rel: str) -> Cut:
    return Cut(cause="not_read", rule="source", words=f"cannot read {rel}: a symbolic link that leads outside the project",
               consequence=CONSEQUENCE, checks=CHECKS, source=rel)


def _project(tmp_path, files=None):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    for rel, text in (files or {}).items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _linked(root, rel: str, text: str):
    """root/rel a symbolic link to a file outside the project holding text"""
    outside = root.parent / "outside" / rel.replace("/", "_")
    outside.parent.mkdir(exist_ok=True)
    outside.write_text(text, encoding="utf-8")
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    os.symlink(outside, root / rel)


def _said(call):
    """(call()'s answer, the records of the cuts in hand when it returned)"""
    with check_in_hand():
        value = call()
        return value, cuts_in_hand()


def _as_if_absent(root, rel: str, call, value) -> None:
    """The answer with the link is the answer with no file at rel"""
    os.unlink(root / rel)
    assert value == _said(call)[0]


def test_the_one_decoding_reader_refuses_the_file_and_says_it(tmp_path):
    """source_decoding.read_source_file: the reader of core_families, core_report, config_infer and the C++ and Swift
    test-presence lookups"""
    from headrace.source_decoding import read_source_file
    root = _project(tmp_path)
    _linked(root, "src/a.cpp", "int outside_mark() { return 1; }\n")
    with check_in_hand():
        with pytest.raises(ValueError):
            read_source_file(root, "src/a.cpp", "cpp")
        assert _record("src/a.cpp") in cuts_in_hand()


def test_the_check_of_the_link_refuses_it_with_the_path_finding_and_quotes_nothing(tmp_path):
    """core.check_file (now read with the project's root): the link is refused before any read, by its path finding"""
    from headrace import Headrace
    root = _project(tmp_path)
    _linked(root, "src/a.py", "def outside_mark():\n    return 1\n")
    result = Headrace(str(root)).check_file("src/a.py")
    assert [v.type for v in result.violations] == ["path"] and result.go_ahead is False
    assert "outside_mark" not in repr(result)


def test_the_cpp_definitions_of_the_dangerous_calls_take_nothing_of_it(tmp_path):
    """core_families._cpp_disk_definitions: a C++ file's own definition of a dangerous call's name"""
    from headrace import Headrace
    root = _project(tmp_path, {"src/main.cpp": "int main() { return 0; }\n"})
    _linked(root, "src/a.cpp", "int system(const char* c) { return 0; }\n")
    call = Headrace(str(root), language="cpp")._checker._cpp_disk_definitions
    value, said = _said(call)
    assert "system" not in value and _record("src/a.cpp") in said
    _as_if_absent(root, "src/a.cpp", Headrace(str(root), language="cpp")._checker._cpp_disk_definitions, value)


def test_the_lines_of_an_r_document_take_nothing_of_it(tmp_path):
    """core_report._document_lines: the scan's count stands"""
    from headrace import Headrace
    root = _project(tmp_path)
    _linked(root, "src/a.Rmd", "```{r}\noutside_mark <- 1\n```\n")
    value, said = _said(lambda: Headrace(str(root), language="r")._checker._document_lines("src/a.Rmd", 7))
    assert value == 7 and _record("src/a.Rmd") in said


def test_the_cpp_naming_styles_init_proposes_take_nothing_of_it(tmp_path):
    """config_infer.infer_cpp_naming"""
    from headrace.config import ConfigManager
    root = _project(tmp_path, {"src/main.cpp": "int main() { return 0; }\n"})
    _linked(root, "src/a.cpp", "".join(f"void outsideMark{n}() {{}}\n" for n in range(8)))

    def call():
        return ConfigManager(root, language="cpp").infer_cpp_naming(gitignore=None)
    value, said = _said(call)
    assert _record("src/a.cpp") in said
    _as_if_absent(root, "src/a.cpp", call, value)


def test_the_r_naming_styles_init_proposes_take_nothing_of_it(tmp_path):
    """config_infer.infer_r_naming"""
    from headrace.config import ConfigManager
    root = _project(tmp_path, {"R/main.R": "main <- function() 1\n"})
    _linked(root, "R/a.R", "".join(f"outsideMark{n} <- function() {n}\n" for n in range(8)))

    def call():
        return ConfigManager(root, language="r").infer_r_naming(gitignore=None)
    value, said = _said(call)
    assert _record("R/a.R") in said
    _as_if_absent(root, "R/a.R", call, value)


def test_the_cpp_test_presence_takes_nothing_of_a_part_outside(tmp_path):
    """coverage_languages._cpp_needs_no_test: a header without a body whose part (foo-inl.h) is a link outside"""
    from headrace.checkers.coverage_languages import _CoverageLanguages
    root = _project(tmp_path)
    _linked(root, "src/foo-inl.h", "inline int outside_mark() { return 1; }\n")
    lookup = SimpleNamespace(project_path=root, _cpp_pairs=None, _cpp_parts={("src", "foo"): ["src/foo-inl.h"]})

    def call():
        return _CoverageLanguages._cpp_needs_no_test(lookup, "src/foo.h", "foo.h", "int f();\n")
    value, said = _said(call)
    assert value is True and _record("src/foo-inl.h") in said
    _as_if_absent(root, "src/foo-inl.h", call, value)


def test_the_swift_test_presence_takes_nothing_of_a_module_file_outside(tmp_path):
    """coverage_languages._swift_program_module: a module file outside the project is not read for its @main"""
    from headrace.checkers.coverage_languages import _CoverageLanguages
    root = _project(tmp_path)
    _linked(root, "Sources/App/Entry.swift", "@main\nstruct App {\n    static func main() {}\n}\n")
    swift = SimpleNamespace(owner=lambda rel: "App", module_files=lambda key: ["Sources/App/Entry.swift"])

    def call():
        return _CoverageLanguages._swift_program_module(SimpleNamespace(project_path=root, _swift_programs={}),
                                                        "Sources/App/Other.swift", swift)
    value, said = _said(call)
    assert value is False and _record("Sources/App/Entry.swift") in said
    _as_if_absent(root, "Sources/App/Entry.swift", call, value)


def test_the_module_bindings_of_the_dependency_check_take_nothing_of_it(tmp_path):
    """checkers/package_names.read_project_file (the reader of dependency_classify's module bindings)"""
    from headrace.checkers.package_names import read_project_file
    root = _project(tmp_path)
    _linked(root, "src/a.py", "outside_mark = 1\n")
    value, said = _said(lambda: read_project_file(root, "src/a.py", None))
    assert value is None and _record("src/a.py") in said


def test_the_rust_lints_take_nothing_of_it(tmp_path):
    """rust_lints._file_lints (now read with its base as the root)"""
    from headrace.rust_lints import _file_lints
    root = _project(tmp_path)
    _linked(root, "src/lib.rs", "#![allow(dead_code)]\n\npub fn f() {}\n")
    value, said = _said(lambda: _file_lints(str(root), "src/lib.rs"))
    assert value is None and _record("src/lib.rs") in said


def test_the_override_bases_init_proposes_take_nothing_of_it(tmp_path):
    """config_override_bases._file_table_imports (now given the project's root)"""
    from headrace.config_override_bases import _file_table_imports
    root = _project(tmp_path)
    _linked(root, "app.py", "from PyQt5 import QtWidgets\n")
    value, said = _said(lambda: _file_table_imports(root, "app.py"))
    assert value == () and _record("app.py") in said


def test_the_layers_generate_rules_infers_take_nothing_of_it(tmp_path):
    """layer_graph_infer.unit_edges: the imports of a file outside give no edge between the provisional layers"""
    from headrace import Headrace
    from headrace.layer_graph_infer import unit_edges
    from headrace.layer_graph_units import Unit
    root = _project(tmp_path, {"src/__init__.py": "", "src/views/__init__.py": "", "src/views/v.py": "x = 1\n",
                               "src/models/__init__.py": "", "src/models/m.py": "y = 1\n"})
    _linked(root, "src/views/a.py", "from src.models import m\n")
    units = [Unit("views", "src/views/**", ("src/views/__init__.py", "src/views/a.py", "src/views/v.py")),
             Unit("models", "src/models/**", ("src/models/__init__.py", "src/models/m.py"))]

    def call():
        guard = Headrace(str(root))
        return unit_edges(guard, units, guard.scan_project())
    value, said = _said(call)
    assert value == {} and _record("src/views/a.py") in said
    _as_if_absent(root, "src/views/a.py", call, value)


def test_the_test_files_init_measures_take_nothing_of_it(tmp_path):
    """config_proposal_names._Measure._checked: the files the first check tests for a test file"""
    from headrace import Headrace
    from headrace.config_proposal_names import _Measure
    root = _project(tmp_path)
    _linked(root, "src/a.py", "def outside_mark():\n    return 1\n")
    guard = Headrace(str(root))
    value, said = _said(lambda: list(_Measure._checked(None, guard, root, ["src/a.py"])))
    assert value == [] and _record("src/a.py") in said


def test_the_method_owners_of_the_baseline_take_nothing_of_it(tmp_path):
    """cli_baseline._owners: the owners of a function size finding"""
    from headrace import Headrace
    from headrace.cli_baseline import _owners
    root = _project(tmp_path)
    _linked(root, "src/a.py", "class OutsideMark:\n    def f(self):\n        return 1\n")
    found = [SimpleNamespace(type="size", message="function 'f' (lines 2-3) is long")]
    value, said = _said(lambda: _owners(Headrace(str(root)), root, "src/a.py", found))
    assert value is None and _record("src/a.py") in said
