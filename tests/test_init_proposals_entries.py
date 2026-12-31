"""init's path proposals, tests 5 to 8 of the refresh's "Tests to write first" (design-init-proposals-refresh-20261129.md,
section 5), at the level of generate_rules and headrace init: (5) every proposed entry matches marked files only, with a
directory of test files that holds one unmarked file (the directory is not named) and a C++ file that only the content
rule calls a test (the lead's ruling L7: not marked); (6) the import rule of ruling 4, both ways; (7) the cap of ten
single files and not_named; (8) names with glob characters, a comma and a line break. The small forms of 5 to 8 are in
test_config_proposal_cover.py and test_config_proposal_marks.py. Each test names the mutant it kills."""
import yaml

from headrace import Headrace
from headrace.checkers.path_globs import glob_match
from headrace.config import RulesYamlLoader
from headrace.config_lint import rules_problems
from headrace.checkers.path_globs import literal_glob as escaped
from headrace.config_proposal_marks import project_marks
from proposal_projects import write
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)
from test_init_proposals_trial import run

from proposal_projects import BIG, SMALL  # noqa: E402  (past every family's range, design A)


def _go(lines: int) -> str:
    return "package e2e\n\n" + "".join(f"var V{i} = {i}\n" for i in range(lines))


def _java(name: str, lines: int) -> str:
    return "package app;\n\nclass Holder {\n" + "".join(f"    int f{i} = {i};\n" for i in range(lines)) + "}\n"


def _proposal(answer, name):
    return next((item for item in answer.get("proposals", []) if item["proposal"] == name), None)


def assert_entries_match_marked_files_only(root, answer) -> None:
    """Every entry of every proposal matches a scanned file, and only files of its mark (oracle point 2)"""
    marks = project_marks(Headrace(str(root)))
    for item in answer.get("proposals", []):
        mark = marks.test if item["proposal"] == "test_files_size" else marks.vendored
        for entry in item["entries"]:
            found = [path for path in marks.files if glob_match(entry["pattern"], path)]
            assert found, entry
            assert set(found) <= mark, (entry, sorted(set(found) - mark))


def test_a_directory_of_test_files_with_one_unmarked_file_is_not_named(tmp_path):
    """Test 5. Mutant: the cover names a directory whose files are not all marked"""
    root = tmp_path / "p"
    write(root, "go.mod", "module example.com/p\n\ngo 1.22\n")
    write(root, "pkg/store/store.go", "package store\n\nvar Store = 1\n")
    write(root, "e2e/big_test.go", _go(BIG))
    write(root, "e2e/other_test.go", _go(SMALL))
    write(root, "e2e/helper.go", _go(SMALL))
    answer = Headrace(str(root)).generate_rules()
    assert [entry["pattern"] for entry in _proposal(answer, "test_files_size")["entries"]] == ["**/*_test.go"]
    assert_entries_match_marked_files_only(root, answer)


def test_a_cpp_file_only_the_content_rule_calls_a_test_is_not_marked(tmp_path):
    """Test 5, ruling L7. Mutant: the mark takes the C++ content rule of the duplicate body check"""
    root = tmp_path / "p"
    write(root, "CMakeLists.txt", "cmake_minimum_required(VERSION 3.10)\n")
    write(root, "src/core.cc", "int core = 1;\n")
    write(root, "src/checks.cc", "#include <gtest/gtest.h>\n\nTEST(Core, Works) {\n}\n\n"
          + "".join(f"int c{i} = {i};\n" for i in range(BIG)))
    write(root, "tests/core_test.cc", "".join(f"int t{i} = {i};\n" for i in range(BIG)))
    answer = Headrace(str(root)).generate_rules()
    assert "src/checks.cc" not in project_marks(Headrace(str(root))).test
    assert [entry["pattern"] for entry in _proposal(answer, "test_files_size")["entries"]] == ["tests/**"]
    assert_entries_match_marked_files_only(root, answer)


def test_the_import_rule_both_ways(tmp_path):
    """Test 6: a directory named vendor whose file imports the project is not proposed; one named third_party whose
    file imports nothing outside it is, and said. Mutant: the import rule left out (both directories proposed), or
    applied to every directory (none proposed)"""
    root = tmp_path / "p"
    write(root, "pyproject.toml", "[project]\nname = 'market'\n")
    write(root, "market/__init__.py", "")
    write(root, "market/core.py", "VALUE = 1\n")
    write(root, "market/vendor/__init__.py", "")
    write(root, "market/vendor/adapter.py", "from market import core\n" + "".join(f"a_{i} = core.VALUE\n"
                                                                                  for i in range(BIG)))
    write(root, "lib/third_party/dep/vendored.py", "".join(f"v_{i} = {i}\n" for i in range(BIG)))
    answer = Headrace(str(root)).generate_rules()
    vendored = _proposal(answer, "vendored_code")
    assert vendored is not None and vendored["files"] == 1
    patterns = [entry["pattern"] for entry in vendored["entries"]]
    assert any(glob_match(pattern, "lib/third_party/dep/vendored.py") for pattern in patterns)
    assert not any(glob_match(pattern, "market/vendor/adapter.py") for pattern in patterns)
    assert "proposed exemptions for vendored code: " in " ".join(answer["notes"])
    assert_entries_match_marked_files_only(root, answer)


def _java_tests(root, names):
    write(root, "pom.xml", "<project></project>\n")
    write(root, "app/Own.java", _java("Own", SMALL))
    for name in names:
        write(root, f"app/{name}", _java(name, BIG))


def test_the_cap_of_ten_single_files_and_not_named(tmp_path, monkeypatch, capsys):
    """Test 7: twelve test files that only single entries can name (Java test names outside a source set, beside an
    unmarked file): ten entries, two counted, in the report, the note and the comment. Mutant: no cap, or the rest not
    counted"""
    root = tmp_path / "p"
    names = [f"Case{index:02d}Test.java" for index in range(12)]
    _java_tests(root, names)
    item = _proposal(Headrace(str(root)).generate_rules(), "test_files_size")
    assert [entry["pattern"] for entry in item["entries"]] == [f"app/{name}" for name in names[:10]]
    assert (item["files"], item["not_named"]) == (10, 2)
    lines = run(monkeypatch, capsys, "init", str(root))[1].splitlines()
    note = next(line for line in lines if line.startswith("note: proposed overrides"))
    assert note.endswith("; 2 more test files with findings are not named"), note
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert "2 more test files with findings are not named." in " ".join(text.replace("# ", "").split())


def test_names_with_glob_characters_a_comma_and_a_line_break(tmp_path, monkeypatch, capsys):
    """Test 8: each entry matches its own file alone, the rules file reads back as written, no console line breaks,
    and the lint has nothing to say. A file whose own name holds a line break is no test file by the rule (the mark), so
    the line break is put in a directory; that directory makes no test file itself (Java names its tests by name), so
    its file is named by itself too (the lead's ruling of 2026-11-30). Mutant: a name written without escaping its glob
    characters"""
    root = tmp_path / "p"
    names = ["Odd[1]Test.java", "Star*Test.java", "Q?Test.java", "A,BTest.java"]
    _java_tests(root, names + ["Line\nBreak/CaseTest.java"])
    answer = Headrace(str(root)).generate_rules()
    files = project_marks(Headrace(str(root))).files
    patterns = [entry["pattern"] for entry in _proposal(answer, "test_files_size")["entries"]]
    assert sorted(patterns) == sorted(escaped(f"app/{name}") for name in names + ["Line\nBreak/CaseTest.java"])
    for pattern in patterns:
        expected = [pattern.replace("[*]", "*").replace("[?]", "?").replace("[[]", "[")]
        assert [path for path in files if glob_match(pattern, path)] == expected, pattern
    assert_entries_match_marked_files_only(root, answer)
    lines = run(monkeypatch, capsys, "init", str(root))[1].splitlines()
    note = next(line for line in lines if line.startswith("note: proposed overrides"))
    assert "Line\\nBreak" in note and lines[lines.index(note) + 1].startswith(("note:", "created")), note
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    written = yaml.load(text, Loader=RulesYamlLoader)
    assert sorted(entry["pattern"] for entry in written["overrides"]) == sorted(patterns)
    assert rules_problems(str(root)) == []
