"""config_proposal_marks: the vendored directory rule with the import rule (ruling 4)."""
from headrace.config_proposal_marks import vendored_by_directory


def test_a_vendored_directory_that_imports_the_project_is_not_marked():
    """Test 6 in small, both ways"""
    files = ["market/vendor/a.py", "lib/third_party/b.py", "market/core.py"]
    edges = [("market/vendor/a.py", "market/core.py"), ("lib/third_party/b.py", "lib/third_party/b.py")]
    assert vendored_by_directory(files, edges) == {"lib/third_party/b.py": "lib/third_party"}
