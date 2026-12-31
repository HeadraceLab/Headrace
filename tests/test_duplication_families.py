"""The per-family checks of the duplicate checker (checkers/duplication_families.py): the steps the self-compliance cut
lifted out of _check_rust and _check_swift as module functions (design E-rest, section 5). The names are read through
the module, so each test fails on its own; the checks themselves are tested in the duplication tests of each
family."""
from headrace.checkers import duplication_families


def test_the_checked_rust_file_is_placed_by_the_tables_first():
    """Planted change: the location worked out again although the tables hold it"""
    locations = {"app/src/net/tcp.rs": ("my_app", "net::tcp")}
    assert duplication_families._rust_location(locations, "app/src/net/tcp.rs", None) == ("my_app", "net::tcp")


def test_a_rust_file_the_tables_do_not_hold_is_placed_from_the_project(tmp_path):
    """Planted change: the project root not read"""
    (tmp_path / "app" / "src" / "net").mkdir(parents=True)
    (tmp_path / "app" / "Cargo.toml").write_text('[package]\nname = "my-app"\n', encoding="utf-8")
    (tmp_path / "app" / "src" / "lib.rs").write_text("", encoding="utf-8")
    assert duplication_families._rust_location({}, "app/src/net/tcp.rs", tmp_path) == ("my_app", "net::tcp")


def test_without_a_project_root_a_rust_file_is_placed_by_its_path():
    """Planted change: no fallback to the module the path gives"""
    assert duplication_families._rust_location({}, "src/net/tcp.rs", None) == ("", "net::tcp")


class _SwiftIndex:
    """The three questions _swift_approximate asks of the Swift module index, answered from tables"""

    def __init__(self, kinds, packages):
        self.kinds, self.packages = kinds, packages

    def owner(self, path):
        return path.rsplit("/", 1)[0]

    def module_kind(self, owner):
        return self.kinds[owner]

    def package_of(self, path):
        return self.packages.get(path)


class _Import:
    def __init__(self, module):
        self.module = module


class _Symbols:
    imports = [_Import("Foundation"), _Import("Core"), _Import("Core")]


def test_an_implicit_module_or_an_xcode_target_below_a_package_is_an_approximation():
    """Planted change: an Xcode target below a package read as exact"""
    index = _SwiftIndex({"App": "implicit", "Pkg/Target": "xcode_target", "Xcode/Target": "xcode_target",
                         "Pkg/Sources/Lib": "package"},
                        {"Pkg/Target/A.swift": "Pkg", "Pkg/Sources/Lib/A.swift": "Pkg"})
    approximate = [duplication_families._swift_approximate(index, path, _Symbols())[0]
                   for path in ("App/A.swift", "Pkg/Target/A.swift", "Xcode/Target/A.swift", "Pkg/Sources/Lib/A.swift")]
    assert approximate == [True, True, False, False]


def test_the_modules_the_checked_swift_file_imports_are_listed_once_and_no_file_is_exact():
    """Planted change: a file without a path asked for its module"""
    found = duplication_families._swift_approximate(_SwiftIndex({}, {}), "", _Symbols())
    assert found == (False, {"Foundation", "Core"})
