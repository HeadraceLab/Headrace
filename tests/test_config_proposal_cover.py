"""config_proposal_cover: the cover rule of init's path proposals (design-init-proposals.md, section 3, the cover rule)."""
from headrace.checkers.path_globs import literal_glob
from headrace.config_proposal_cover import FILES_NAMED, cover


def test_a_directory_with_an_unmarked_file_is_not_named():
    """Test 5 in small: the entries match marked files only"""
    files = ["tests/a_test.py", "tests/helper.py", "src/b.py", "src/b_test.py"]
    found = cover(files, {"tests/a_test.py", "src/b_test.py"}, {"tests/a_test.py"}, ["**/*_test.py"], [])
    assert found.globs == ("**/*_test.py",) and found.not_named == 0


def test_two_directories_with_one_tail_are_written_once():
    files = ["a/test/x.py", "b/test/y.py", "a/m.py", "b/n.py"]
    found = cover(files, {"a/test/x.py", "b/test/y.py"}, {"a/test/x.py"}, [], ["**/test/**"])
    assert found.globs == ("**/test/**",)


def test_at_most_ten_single_files_and_the_rest_counted():
    files = [f"d/f{i}.py" for i in range(12)] + ["d/own.py"]
    marked = set(files[:12])
    found = cover(files, marked, marked, [], [])
    assert len(found.globs) == FILES_NAMED and found.not_named == 2


def test_glob_characters_are_escaped():
    """the one escape of a glob of the rules file (checkers.path_globs.literal_glob, design K12 line G)"""
    assert literal_glob("a*b?[c]") == "a[*]b[?][[]c]"
