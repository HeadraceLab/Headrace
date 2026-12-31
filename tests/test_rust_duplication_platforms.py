"""Duplicate detection for Rust files, continued: platform modules under cfg predicates (only mutually exclusive
predicates part two sibling modules), doctests, private inline modules, files declared under cfg(test), separate
workspaces, binary crates and what other crates can name.

Split out of tests/test_rust_duplication.py, whose module docstring describes the rules.
"""
import pytest

from headrace import Headrace
from headrace.rust_symbols import module_verdicts, rust_symbols, takes_part_in_duplicates

from _rust_duplication import _write, _dups, _both, _function, _class
import _cache_tokens


# ---------- 5. Platform modules, doctests, private modules, test-only files, workspaces ----------

def test_sibling_modules_under_different_cfg_predicates_are_not_compared(tmp_path):
    """The platform-backend layout: sys/mod.rs declares #[cfg(unix)] mod unix; and #[cfg(windows)] mod windows;,
    of which rustc compiles one, so the same API in both is no duplicate"""
    files = {"src/lib.rs": "mod sys;\n",
             "src/sys/mod.rs": ("#[cfg(unix)]\nmod unix;\n#[cfg( windows )]\nmod windows;\n#[cfg(unix)]\nmod extra;\n"
                                "mod plain;\n"),
             "src/sys/unix.rs": "pub fn home_dir() {}\npub(crate) fn page_size() {}\n",
             "src/sys/windows.rs": "pub fn home_dir() {}\npub(crate) fn page_size() {}\n",
             "src/sys/extra.rs": "pub fn helper() {}\n",
             "src/sys/plain.rs": "pub fn helper() {}\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    assert _both(guard, "src/sys/unix.rs") == [[], []]
    assert _both(guard, "src/sys/windows.rs") == [[], []]
    # One side gated, the other not: compared as before
    assert _both(guard, "src/sys/extra.rs") == [[(1, _function("helper", "src/sys/plain.rs"))]] * 2
    entry = next(e for e in guard.project_map["files"] if e["path"] == "src/sys/mod.rs")
    assert entry["gated_modules"] == [["unix", "unix", False], ["windows", "windows", False], ["extra", "unix", False]]
    assert "gated_modules" not in next(e for e in guard.project_map["files"] if e["path"] == "src/lib.rs")


def test_sibling_modules_under_the_same_cfg_predicate_are_compared(tmp_path):
    files = {"src/lib.rs": "#[cfg(feature = \"x\")]\nmod a;\n#[cfg(feature=\"x\")]\nmod b;\nmod c;\nmod d;\n",
             "src/a.rs": "pub fn parse() {}\n", "src/b.rs": "pub fn parse() {}\n",
             "src/c.rs": "pub fn load() {}\n", "src/d.rs": "pub fn load() {}\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    assert _both(guard, "src/a.rs") == [[(1, _function("parse", "src/b.rs"))]] * 2
    assert _both(guard, "src/c.rs") == [[(1, _function("load", "src/d.rs"))]] * 2


def test_doctest_items_and_items_of_private_inline_modules_take_no_part(tmp_path):
    code = ("#[cfg(doctest)]\npub struct ReadmeDoctests;\nmod sealed {\n    pub trait Sealed {}\n}\n"
            "#[cfg(doctest)]\npub mod docs {\n    pub fn shown() {}\n}\npub(crate) mod inner {\n    pub struct Inner;\n}\n")
    root = _write(tmp_path, {"src/a.rs": code, "src/b.rs": code})
    assert _both(Headrace(str(root)), "src/a.rs") == [[(11, _class("Inner", "src/b.rs"))]] * 2
    symbols = rust_symbols(code)
    verdicts = module_verdicts(symbols.modules)
    assert [t.name for t in symbols.types if takes_part_in_duplicates(t, verdicts)] == ["Inner"]
    assert [f.name for f in symbols.functions if takes_part_in_duplicates(f, verdicts)] == []


def test_a_file_declared_under_cfg_test_takes_no_part(tmp_path):
    """ripgrep's #[cfg(test)] mod testutil;: the file is compiled in tests only, and so is the file of a module it
    declares"""
    files = {"src/lib.rs": "pub mod matcher;\n#[cfg(test)]\nmod testutil;\n#[cfg(test)]\nmod support {\n    mod fixtures;\n}\n",
             "src/support/fixtures.rs": "pub struct RegexMatcher;\n",
             "src/matcher.rs": "pub struct RegexMatcher;\n",
             "src/testutil.rs": "pub struct RegexMatcher;\nmod deep;\n",
             "src/testutil/deep.rs": "pub struct RegexMatcher;\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    assert _both(guard, "src/matcher.rs") == [[], []]
    assert _both(guard, "src/testutil.rs") == [[], []]
    assert _both(guard, "src/testutil/deep.rs") == [[], []]
    assert _both(guard, "src/support/fixtures.rs") == [[], []]
    assert _dups(guard.check_new_code("src/testutil/other.rs", "pub struct RegexMatcher;\n")) == []


WORKSPACES = {
    "Cargo.toml": '[workspace]\nmembers = ["core"]\nexclude = ["examples"]\n',
    "core/Cargo.toml": '[package]\nname = "core"\n',
    "core/src/lib.rs": "pub mod json;\n",
    "core/src/json.rs": "pub struct Json;\npub fn handler() {}\n",
    "examples/Cargo.toml": '[workspace]\nmembers = ["*"]\n',
    "examples/ex1/Cargo.toml": '[package]\nname = "ex1"\n',
    "examples/ex1/src/main.rs": "mod custom;\nmod other;\nfn main() {}\n",
    "examples/ex1/src/custom.rs": "pub struct Json;\npub fn handler() {}\n",
    "examples/ex1/src/other.rs": "pub fn handler() {}\n",
    "examples/ex2/Cargo.toml": '[package]\nname = "ex2"\n',
    "examples/ex2/src/main.rs": "mod custom;\nfn main() {}\n",
    "examples/ex2/src/custom.rs": "pub struct Json;\npub fn handler() {}\n",
    "examples/lib1/Cargo.toml": '[package]\nname = "lib1"\n',
    "examples/lib1/src/lib.rs": "pub struct Json;\n",
    "examples/lib2/Cargo.toml": '[package]\nname = "lib2"\n',
    "examples/lib2/src/lib.rs": "pub struct Json;\n",
}


def test_separate_workspaces_and_binary_only_packages_are_not_compared_with_other_crates(tmp_path):
    guard = Headrace(str(_write(tmp_path, WORKSPACES)))
    # core is in a workspace of its own: nothing of examples/ is compared with it
    assert _both(guard, "core/src/json.rs") == [[], []]
    # ex1 is binary-only: its modules are compared with each other, not with ex2 or the libraries
    assert _both(guard, "examples/ex1/src/custom.rs") == [[(2, _function("handler", "examples/ex1/src/other.rs"))]] * 2
    assert _both(guard, "examples/ex2/src/custom.rs") == [[], []]
    # Two library crates of one workspace are compared
    assert _both(guard, "examples/lib1/src/lib.rs") == [[(1, _class("Json", "examples/lib2/src/lib.rs"))]] * 2


def test_entries_written_before_the_gated_modules_were_recorded_are_parsed_again(tmp_path):
    from headrace.scanner import FileInfo
    from headrace.scanning import ProjectScanning
    root = _write(tmp_path, {"src/lib.rs": "#[cfg(unix)]\nmod unix;\n#[cfg(test)]\nmod testutil;\n",
                             "src/unix.rs": "", "src/testutil.rs": ""})
    original = FileInfo.to_entry

    def earlier(self):
        entry = original(self)
        entry.pop("gated_modules", None)
        return entry

    with pytest.MonkeyPatch.context() as mp:
        _cache_tokens.another_program(mp)
        mp.setattr(FileInfo, "to_entry", earlier)
        ProjectScanning(root, "rust", gitignore=None).project_map
        ProjectScanning(root, "rust", gitignore=None).scan_parallel()
    for project_map in (ProjectScanning(root, "rust", gitignore=None).project_map, ProjectScanning(root, "rust", gitignore=None).scan_parallel()):
        entry = next(entry for entry in project_map["files"] if entry["path"] == "src/lib.rs")
        assert entry["gated_modules"] == [["unix", "unix", False], ["testutil", "", True]]


# ---------- 6. Only mutually exclusive predicates part two sibling modules ----------

def test_sibling_modules_under_different_values_of_one_platform_key_are_not_compared(tmp_path):
    """Two different values of one single-valued platform key (target_os, target_family with unix and windows,
    target_arch, ...), or X and not(X), are never compiled together"""
    files = {"src/lib.rs": ('#[cfg(target_os = "linux")]\nmod linux;\n#[cfg(any(target_os = "macos", target_os = "ios"))]\n'
                            "mod apple;\n#[cfg(feature = \"fast\")]\nmod fast;\n#[cfg(not(feature = \"fast\"))]\nmod slow;\n"
                            '#[cfg(target_pointer_width = "64")]\nmod wide;\n#[cfg(target_pointer_width = "32")]\nmod narrow;\n'
                            "#[cfg(unix)]\nmod posix;\n#[cfg(windows)]\nmod win;\n"),
             "src/linux.rs": "pub fn page_size() {}\n", "src/apple.rs": "pub fn page_size() {}\n",
             "src/fast.rs": "pub fn hash() {}\n", "src/slow.rs": "pub fn hash() {}\n",
             "src/wide.rs": "pub fn word() {}\n", "src/narrow.rs": "pub fn word() {}\n",
             "src/posix.rs": "pub fn home_dir() {}\n", "src/win.rs": "pub fn home_dir() {}\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    for path in ("src/linux.rs", "src/apple.rs", "src/fast.rs", "src/slow.rs", "src/wide.rs", "src/narrow.rs",
                 "src/posix.rs", "src/win.rs"):
        assert _both(guard, path) == [[], []], path


def test_sibling_modules_under_overlapping_platform_predicates_are_compared(tmp_path):
    """Predicates of different platform keys, or a family and an operating system of it, hold together in one build
    (x86_64 Linux, 64-bit Windows with MSVC)"""
    files = {"src/sys/mod.rs": ('#[cfg(unix)]\npub mod unix;\n#[cfg(target_os = "linux")]\npub mod linux;\n'
                                '#[cfg(target_arch = "x86_64")]\npub mod x86;\n'
                                '#[cfg(target_pointer_width = "64")]\npub mod wide;\n#[cfg(windows)]\npub mod win;\n'
                                '#[cfg(target_env = "msvc")]\npub mod msvc;\n'),
             "src/lib.rs": "pub mod sys;\n",
             "src/sys/unix.rs": "pub fn page_size() {}\n", "src/sys/linux.rs": "pub fn page_size() {}\n",
             "src/sys/x86.rs": "pub fn page_size() {}\n",
             "src/sys/wide.rs": "pub fn word() {}\n", "src/sys/win.rs": "pub fn word() {}\n",
             "src/sys/msvc.rs": "pub fn word() {}\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    assert _both(guard, "src/sys/linux.rs") == [[(1, _function("page_size", "src/sys/unix.rs, src/sys/x86.rs"))]] * 2
    assert _both(guard, "src/sys/win.rs") == [[(1, _function("word", "src/sys/msvc.rs, src/sys/wide.rs"))]] * 2


def test_sibling_modules_under_different_feature_predicates_are_compared(tmp_path):
    """Cargo features add up, so two modules under different features can be compiled together (axum's Part in
    response/multiple.rs and multipart.rs); so can a platform module and a feature module"""
    files = {"src/lib.rs": ('#[cfg(feature = "multipart")]\nmod multiple;\n'
                            '#[cfg(any(feature = "file-stream", feature = "multipart"))]\nmod multipart;\n'
                            '#[cfg(unix)]\nmod unix_io;\n#[cfg(feature = "tokio")]\nmod tokio_io;\n'
                            '#[cfg(unix)]\nmod unix_net;\n#[cfg(any(unix, windows))]\nmod any_net;\n'),
             "src/multiple.rs": "pub struct Part;\n", "src/multipart.rs": "pub struct Part;\n",
             "src/unix_io.rs": "pub fn open() {}\n", "src/tokio_io.rs": "pub fn open() {}\n",
             "src/unix_net.rs": "pub fn bind() {}\n", "src/any_net.rs": "pub fn bind() {}\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    assert _both(guard, "src/multiple.rs") == [[(1, _class("Part", "src/multipart.rs"))]] * 2
    assert _both(guard, "src/unix_io.rs") == [[(1, _function("open", "src/tokio_io.rs"))]] * 2
    assert _both(guard, "src/unix_net.rs") == [[(1, _function("bind", "src/any_net.rs"))]] * 2


@pytest.mark.parametrize("first, second, expected", [
    ("unix", "windows", True),
    ('target_os="linux"', 'target_os="macos"', True),
    ('any(target_os="macos",target_os="ios")', 'target_os="linux"', True),
    ('all(unix,target_arch="x86_64")', "windows", True),
    ('target_family="wasm"', 'target_family="unix"', True),
    ('target_env="musl"', 'target_env="gnu"', True),
    ('target_vendor="apple"', 'target_endian="big"', False),
    ('target_arch="x86_64"', 'target_arch="aarch64"', True),
    ('target_pointer_width="32"', 'target_pointer_width="64"', True),
    ('target_family="windows"', "unix", True),
    ('any(target_os="linux",target_os="android")', 'any(target_os="macos",target_os="ios")', True),
    ('all(unix,feature="x")', "windows", True),
    ('unix, feature="x"', "windows", True),
    ("not(any(unix,windows))", "any(unix,windows)", True),
    # Different keys, or a family and one of its operating systems, hold together in one build
    ("unix", 'target_os="linux"', False),
    ('target_family="unix"', "unix", False),
    ('target_os="linux"', 'target_arch="x86_64"', False),
    ('target_pointer_width="64"', "windows", False),
    ("any(unix,windows)", "unix", False),
    ('all(unix,target_arch="x86_64")', "unix", False),
    ("windows", 'target_env="msvc"', False),
    ('target_os="linux"', 'target_pointer_width="64"', False),
    ('feature="x"', 'not(feature="x")', True),
    ("not(unix)", "unix", True),
    ("unix", "unix", False),
    ('feature="x"', 'feature="y"', False),
    ('feature="x"', "unix", False),
    ('any(unix,feature="x")', "windows", False),
    ("", "unix", False),
    ('not(feature="x")', 'not(feature="y")', False),
])
def test_mutually_exclusive_cfg_predicates(first, second, expected):
    from headrace.rust_symbols import cfg_mutually_exclusive
    assert cfg_mutually_exclusive(first, second) is expected
    assert cfg_mutually_exclusive(second, first) is expected


def test_a_file_declared_under_any_test_or_a_feature_is_main_code(tmp_path):
    """#[cfg(any(test, feature = "mock"))] mod mock; also compiles in a normal build with the feature, so mock.rs
    takes part in duplicate detection; #[cfg(all(test, unix))] mod gt; compiles in the tests only"""
    files = {"Cargo.toml": '[package]\nname = "app"\n',
             "src/lib.rs": ('#[cfg(any(test, feature = "mock"))]\npub mod mock;\npub mod real;\n'
                            "#[cfg(all(test, unix))]\nmod gt;\n"),
             "src/mock.rs": "pub fn connect() {}\n", "src/real.rs": "pub fn connect() {}\n",
             "src/gt.rs": "pub fn connect() {}\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    assert _both(guard, "src/mock.rs") == [[(1, _function("connect", "src/real.rs"))]] * 2
    assert _both(guard, "src/gt.rs") == [[], []]


def test_a_cfg_that_names_test_without_requiring_it_is_a_gate_against_an_exclusive_sibling(tmp_path):
    """#[cfg(all(unix, any(test, feature = "x")))] mod a; compiles only where unix holds, so it is never compiled
    with #[cfg(windows)] mod b;, in either direction; #[cfg(any(test, unix))] mod c; compiles with b in a test build
    on Windows, so that pair is compared"""
    files = {"src/lib.rs": ('#[cfg(all(unix, any(test, feature = "x")))]\nmod a;\n#[cfg(windows)]\nmod b;\n'
                            '#[cfg(any(test, unix))]\nmod c;\n'),
             "src/a.rs": "pub fn f() {}\n", "src/b.rs": "pub fn f() {}\npub fn g() {}\n", "src/c.rs": "pub fn g() {}\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    assert _both(guard, "src/a.rs") == [[], []]
    assert _both(guard, "src/b.rs") == [[(2, _function("g", "src/c.rs"))]] * 2
    assert _both(guard, "src/c.rs") == [[(1, _function("g", "src/b.rs"))]] * 2


def test_the_modules_of_a_binary_crate_are_compared_within_that_binary_only(tmp_path):
    """Library versus binary per crate root: the modules of src/main.rs, or of a [[bin]] target, in a package that
    also has a library are a binary crate no other crate can name, compared within that binary only"""
    files = {
        "Cargo.toml": '[workspace]\nmembers = ["a", "both", "libbins"]\n',
        "a/Cargo.toml": '[package]\nname = "a"\n', "a/src/lib.rs": "pub fn home_dir() {}\n",
        "both/Cargo.toml": '[package]\nname = "both"\n',
        "both/src/lib.rs": "pub mod l;\n", "both/src/l.rs": "pub fn home_dir() {}\n",
        "both/src/main.rs": "mod m;\nmod n;\nfn main() {}\n",
        "both/src/m.rs": "pub fn home_dir() {}\n", "both/src/n.rs": "pub fn home_dir() {}\n",
        "libbins/Cargo.toml": '[package]\nname = "libbins"\n\n[[bin]]\nname = "tool"\npath = "src/bin/tool/main.rs"\n',
        "libbins/src/lib.rs": "", "libbins/src/bin/tool/main.rs": "mod cmd;\nfn main() {}\n",
        "libbins/src/bin/tool/cmd.rs": "pub fn home_dir() {}\n",
    }
    guard = Headrace(str(_write(tmp_path, files)))
    assert _both(guard, "a/src/lib.rs") == [[(1, _function("home_dir", "both/src/l.rs"))]] * 2
    assert _both(guard, "both/src/m.rs") == [[(1, _function("home_dir", "both/src/n.rs"))]] * 2
    assert _both(guard, "libbins/src/bin/tool/cmd.rs") == [[], []]


def test_across_crates_only_items_other_crates_can_name_are_compared(tmp_path):
    """pub(crate) and pub(super) items stay within their crate (ripgrep's two pub(crate) fn file_name); plain pub
    items of two library crates of one workspace are compared"""
    code = ("pub(crate) fn helper_x() {}\npub(crate) struct Inner;\npub fn shown_y() {}\n"
            "pub(crate) mod restricted {\n    pub fn in_restricted() {}\n}\n")
    files = {
        "Cargo.toml": '[workspace]\nmembers = ["a", "b"]\n',
        "a/Cargo.toml": '[package]\nname = "a"\n', "a/src/lib.rs": "pub mod x;\n" + code + "pub(crate) fn half() {}\npub fn wide() {}\n",
        "a/src/x.rs": "pub(crate) fn helper_x() {}\n",
        "b/Cargo.toml": '[package]\nname = "b"\n', "b/src/lib.rs": code + "pub fn half() {}\npub(crate) fn wide() {}\n",
    }
    guard = Headrace(str(_write(tmp_path, files)))
    assert _both(guard, "b/src/lib.rs") == [[(3, _function("shown_y", "a/src/lib.rs"))]] * 2
    # Within one crate the restricted items are compared
    assert _both(guard, "a/src/x.rs") == [[(1, _function("helper_x", "a/src/lib.rs"))]] * 2


def test_an_inline_module_under_a_platform_cfg_is_a_gate_against_a_sibling_module_file(tmp_path):
    """#[cfg(unix)] pub mod unix { pub fn home_dir() {} } beside #[cfg(windows)] pub mod windows; (sys/windows.rs):
    never compiled together, in either direction; an ungated inline module is compared"""
    files = {"src/lib.rs": "pub mod sys;\n",
             "src/sys/mod.rs": ("#[cfg(unix)]\npub mod unix {\n    pub fn home_dir() {}\n}\n"
                                "#[cfg(windows)]\npub mod windows;\n"
                                "pub mod open {\n    pub fn temp_dir() {}\n}\n"),
             "src/sys/windows.rs": "pub fn home_dir() {}\npub fn temp_dir() {}\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    assert _both(guard, "src/sys/mod.rs") == [[(8, _function("temp_dir", "src/sys/windows.rs"))]] * 2
    assert _both(guard, "src/sys/windows.rs") == [[(2, _function("temp_dir", "src/sys/mod.rs"))]] * 2


def test_a_name_also_declared_outside_a_gated_inline_module_is_compared_with_the_exclusive_sibling(tmp_path):
    """home_dir both in #[cfg(unix)] pub mod unix { ... } and at file level of sys/mod.rs: the ungated one compiles
    with #[cfg(windows)] mod windows; (sys/windows.rs), so the pair is compared, in both directions"""
    files = {"src/lib.rs": "pub mod sys;\n",
             "src/sys/mod.rs": ("#[cfg(unix)]\npub mod unix {\n    pub fn home_dir() {}\n}\npub fn home_dir() {}\n"
                                "#[cfg(windows)]\npub mod windows;\n"),
             "src/sys/windows.rs": "pub fn home_dir() {}\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    assert _both(guard, "src/sys/mod.rs") == [[(3, _function("home_dir", "src/sys/windows.rs"))]] * 2
    assert _both(guard, "src/sys/windows.rs") == [[(1, _function("home_dir", "src/sys/mod.rs"))]] * 2


def test_mod_declarations_inside_inline_modules_under_exclusive_predicates_are_not_compared(tmp_path):
    files = {"src/lib.rs": ("#[cfg(unix)]\nmod sys {\n    pub mod imp;\n}\n"
                            "#[cfg(windows)]\nmod sysw {\n    pub mod imp;\n}\n"),
             "src/sys/imp.rs": "pub fn home_dir() {}\n", "src/sysw/imp.rs": "pub fn home_dir() {}\n"}
    guard = Headrace(str(_write(tmp_path, files)))
    assert _both(guard, "src/sys/imp.rs") == [[], []]
    assert _both(guard, "src/sysw/imp.rs") == [[], []]


def test_a_private_item_of_the_same_name_does_not_make_a_pub_item_crate_local(tmp_path):
    """ripgrep's globset: pub fn escape at the top and a private fn escape test in mod tests; the pub one is compared
    with the pub fn escape of another crate in both directions"""
    files = {
        "Cargo.toml": '[workspace]\nmembers = ["a", "b"]\n',
        "a/Cargo.toml": '[package]\nname = "a"\n',
        "a/src/lib.rs": ("pub fn escape() {}\n#[cfg(unix)]\npub fn split() {}\n#[cfg(windows)]\npub(crate) fn split() {}\n"),
        "b/Cargo.toml": '[package]\nname = "b"\n',
        "b/src/lib.rs": "pub fn escape() {}\n#[cfg(test)]\nmod tests {\n    fn escape() {}\n}\n",
    }
    guard = Headrace(str(_write(tmp_path, files)))
    assert _both(guard, "b/src/lib.rs") == [[(1, _function("escape", "a/src/lib.rs"))]] * 2
    assert _both(guard, "a/src/lib.rs") == [[(1, _function("escape", "b/src/lib.rs"))]] * 2
    # A pub item of a name keeps the name comparable across crates, whatever other items of it the file holds
    assert _dups(guard.check_new_code("b/src/split.rs", "pub fn split() {}\n")) == [
        (1, _function("split", "a/src/lib.rs"))]
