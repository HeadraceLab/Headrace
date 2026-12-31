"""init's path proposals: a directory entry never reaches above the directory whose name (or place) makes the mark
(the lead's ruling of 2026-11-30 on the cover rule's step 2). A vendored entry names the vendored directory itself
(`lib/third_party/**`, not `lib/**` when `lib` holds nothing else today), and a test-files entry names a directory only
where the directory itself makes its files test files (a test directory of the rule or a test location of the
project): a directory that holds only files marked by their names is named by the name form instead. A file written
there tomorrow is then not taken by an entry whose comment says "vendored" or "test files". Each test names the
mutant it kills."""
from headrace import Headrace
from proposal_projects import make_project, write

from proposal_projects import BIG  # noqa: E402  (past every family's range, design A)


def _patterns(root, proposal):
    answer = Headrace(str(root)).generate_rules()
    item = next(item for item in answer.get("proposals", []) if item["proposal"] == proposal)
    return [entry["pattern"] for entry in item["entries"]]


def test_a_vendored_entry_names_the_vendored_directory_not_its_parent(tmp_path):
    """Mutant: the outermost all-marked directory, whatever its name"""
    root = make_project(tmp_path / "p", "python", ("own_big", "vendored_big"))
    assert _patterns(root, "vendored_code") == ["lib/third_party/**"]


def test_a_test_entry_names_the_test_directory_not_its_parent(tmp_path):
    """pkg holds only its tests directory today: the entry is pkg/tests/**. Mutant: the outermost all-marked
    directory, whatever its name"""
    root = tmp_path / "p"
    write(root, "pyproject.toml", "[project]\nname = 'shop'\n")
    write(root, "shop/core.py", "VALUE = 1\n")
    write(root, "pkg/tests/check_core.py", "".join(f"value_{i} = {i}\n" for i in range(BIG)))
    assert _patterns(root, "test_files_size") == ["pkg/tests/**"]


def test_a_directory_of_files_marked_by_name_is_named_by_the_name_form(tmp_path):
    """e2e holds only *_test.go files today, and e2e itself makes no test file: the entry is **/*_test.go, not
    e2e/**. Mutant: the outermost all-marked directory, whatever its name"""
    root = tmp_path / "p"
    write(root, "go.mod", "module example.com/p\n\ngo 1.22\n")
    write(root, "pkg/store/store.go", "package store\n\nvar Store = 1\n")
    write(root, "e2e/big_test.go", "package e2e\n\n" + "".join(f"var V{i} = {i}\n" for i in range(BIG)))
    write(root, "e2e/other_test.go", "package e2e\n\nvar W = 1\n")
    assert _patterns(root, "test_files_size") == ["**/*_test.go"]
