"""The pieces of the test file index walk (checkers/coverage_walk.py, split out of checkers/coverage.py)."""
from headrace.checkers import coverage, coverage_walk


def test_the_walk_pieces_stay_importable_from_the_coverage_module():
    for name in ("_gitignore_entered", "_note_php_files", "_note_path_rule_files", "_note_test_directory_files"):
        assert getattr(coverage, name) is getattr(coverage_walk, name)


def test_php_files_outside_test_directories_are_noted_by_name():
    paths = {}
    coverage_walk._note_php_files(False, ("src", "Service"), ["Mailer.php", "notes.txt"], paths)
    assert paths == {"Mailer.php": ["src/Service/Mailer.php"]}
    coverage_walk._note_php_files(True, ("tests",), ["MailerTest.php"], paths)
    assert "MailerTest.php" not in paths


def test_path_rule_files_go_to_the_names_or_to_their_language():
    names, csharp, swift, cpp, styles = set(), {}, {}, [], {}
    coverage_walk._note_path_rule_files(("tests",), ["CartTests.cs", "Cart.cs"], names, csharp, swift, cpp, styles)
    coverage_walk._note_path_rule_files(("src",), ["Cart.cs", "store.cpp"], names, csharp, swift, cpp, styles)
    coverage_walk._note_path_rule_files(("tests",), ["store_test.cpp"], names, csharp, swift, cpp, styles)
    assert {"CartTests.cs", "store_test.cpp"} <= names
    assert csharp["Cart.cs"] == ["src/Cart.cs"]
    assert cpp == ["src/store.cpp"]
    assert sum(styles.values()) == 1


def test_files_below_a_test_directory_are_named_for_the_generic_families():
    names = set()
    coverage_walk._note_test_directory_files(("tests",), ["test_views.py", "views.test.js"], False, False, names)
    assert names == {"test_views.py", "views.test.js"}
    other = set()
    coverage_walk._note_test_directory_files(("src",), ["test_views.py"], False, False, other)
    assert other == set()
