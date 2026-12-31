"""The Cargo.toml reader (cargo_toml.py): the dependency helpers of parse_manifest, lifted out of it as module
functions (self-compliance design E-rest, section 5). The names are read through the module, so each test fails on its
own; the manifest facts themselves are tested in tests/test_rust_crates.py."""
from headrace import cargo_toml


def test_a_dependency_table_header_gives_the_rest_after_the_table_name():
    """Planted change: a [target.<cfg>.dependencies] header read as no dependency table"""
    table = cargo_toml._dependency_table
    assert table(("dependencies",)) == ()
    assert table(("dev-dependencies", "serde")) == ("serde",)
    assert table(("build_dependencies",)) == ()
    assert table(("target", "cfg(unix)", "dependencies")) == ()
    assert table(("target", "cfg(unix)", "dependencies", "libc")) == ("libc",)


def test_a_header_that_names_no_dependency_table_gives_none():
    """Planted change: every header but a [target.*] one read as a dependency table"""
    table = cargo_toml._dependency_table
    assert table(("workspace", "dependencies")) is None
    assert table(("package",)) is None
    assert table(("target", "cfg(unix)")) is None
    assert table(()) is None


def test_the_keys_of_a_dependency_table_are_grouped_by_name():
    """Planted change: an inline table's fields not merged"""
    items = {("serde",): "1", ("tokio",): {("version",): "1", ("path",): "../tokio"}, ("log", "workspace"): True,
             ("log", "path"): "log"}
    assert cargo_toml._keyed(items) == {"serde": {}, "tokio": {("version",): "1", ("path",): "../tokio"},
                                        "log": {("workspace",): True, ("path",): "log"}}


def test_a_dependency_is_recorded_by_its_name_with_its_path_and_inheritance():
    """Planted change: a dependency with workspace = true not recorded as inherited"""
    names, paths, inherited = set(), {}, set()
    cargo_toml._add_dependency("my-dep", {("path",): "../my-dep", ("workspace",): True}, paths, names, inherited)
    cargo_toml._add_dependency("plain", {("path",): ""}, paths, names, inherited)
    assert (names, paths, inherited) == ({"my_dep", "plain"}, {"my_dep": "../my-dep"}, {"my_dep"})


def test_a_workspace_dependency_records_only_its_path():
    """Planted change: a [workspace.dependencies] entry recorded as inherited"""
    paths, inherited = {}, set()
    cargo_toml._add_dependency("shared", {("path",): "crates/shared", ("workspace",): True}, paths, None, inherited)
    assert (paths, inherited) == ({"shared": "crates/shared"}, set())
