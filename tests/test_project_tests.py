"""checkers.project_tests: the one predicate of a test file by its path and the project's own test locations (the
lead's ruling L7), which init's proposals and the duplicate body check share."""
from headrace.checkers.project_tests import ProjectTestLocations, in_project_test_location


def test_the_path_rule_makes_a_test_file():
    assert ProjectTestLocations({}, None).is_test_file("pkg/store/store_test.go", "go")
    assert not ProjectTestLocations({}, None).is_test_file("pkg/store/store.go", "go")


def test_a_family_without_test_locations_asks_no_index():
    """Mutant: an index asked for a Go file"""
    class Never:
        def __getattr__(self, name):
            raise AssertionError(f"asked: {name}")
    assert not in_project_test_location("pkg/a.go", "go", Never())
