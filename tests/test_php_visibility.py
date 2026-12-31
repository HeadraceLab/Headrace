"""Which Composer packages a PHP file sees (headrace.php_visibility, moved out of php_packages by stream size-headroom
with no change of behaviour): its own package, the packages enclosing it, and their path-repository packages,
transitively."""
from headrace.php_packages import PhpPackageIndex
from headrace.php_visibility import _PackageVisibility

MODEL = {"packages": {"": {}, "lib/a": {"path_repositories": ["lib/b"]}, "lib/b": {}, "lib/c": {}}}


def test_the_index_sees_through_the_visibility_mixin():
    assert _PackageVisibility in PhpPackageIndex.__mro__


def test_a_file_sees_its_package_the_enclosing_ones_and_their_path_repositories():
    index = PhpPackageIndex(model=MODEL)
    assert index.package_of("lib/a/src/X.php") == "lib/a" and index.package_of("README.php") == ""
    view = index._view("lib/a/src/X.php")
    assert view == ("lib/a", "")
    assert index._in_view(view, "lib/b") and not index._in_view(view, "lib/c")
