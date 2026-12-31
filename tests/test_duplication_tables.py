"""The tables of duplicate detection (checkers/duplication_tables.py): which files take part, a method of the mixin
since the self-compliance cut of _tables (design E-rest, section 5), read by both the scan-results format and the
old format of the tables. The method is read through the checker, so each test fails on its own; the tables of each
family are tested in the duplication tests of that family."""
from headrace.checkers.duplication import DuplicationChecker

PROJECT_MAP = {"files": [{"path": path, "top_level_functions": ["f"]}
                         for path in ("src/a.ts", "./src/b.js", "src/a.test.ts", "types/x.d.ts", "tool.py", "")]}


def test_a_file_of_the_checked_family_takes_part_under_its_normalized_path():
    """Planted change: the path kept as written"""
    usable = DuplicationChecker("typescript")._usable
    assert usable("src/a.ts", "js") == "src/a.ts"
    assert usable("./src/b.js", "js") == "src/b.js"


def test_test_code_declaration_files_other_families_and_empty_paths_take_no_part():
    """Planted change: a file of another family taking part"""
    usable = DuplicationChecker("typescript")._usable
    assert [usable(path, "js") for path in ("src/a.test.ts", "types/x.d.ts", "tool.py", "", "..")] == [""] * 5


def test_the_family_asked_for_decides_not_the_checked_language():
    """Planted change: the family of the checked language read instead of the family passed"""
    assert DuplicationChecker("typescript")._usable("tool.py", "python") == "tool.py"


def test_both_formats_of_the_scan_results_read_the_same_rule():
    """Planted change: the old format reading every file"""
    assert DuplicationChecker("typescript")._tables(PROJECT_MAP)[0] == {"f": {"src/a.ts", "src/b.js"}}
    old = {"functions": {"f": {"file": "./src/a.ts"}, "g": {"file": "tool.py"}, "h": "not a record"}}
    assert DuplicationChecker("typescript")._tables(old)[0] == {"f": {"src/a.ts"}}
