"""The Rust shares of K7 (line L-Rust; design K7, section 3): two places of the Rust recognizer whose work grew faster
than the file, made linear by sharing work, with every answer unchanged.

- Row N-70: the verdicts of a file's inline modules (does an item inside them take part in duplicate detection; is it
  "pub" all the way) are decided once per file (rust_symbols.module_verdicts), and the scan entry and the duplicate
  check ask them, instead of each item building a table of all the file's modules by name (items x modules). The
  count held is the module records the work visits (reads of RustModule.inline) and the steps of the lookups in the
  verdicts' table, on the two roads a user's file takes: the scan entry and the duplicate check. These two tests are
  red at the base for the quadratic reason. The count of calls of the verdict function (once per file) and the
  nested verdicts only hold the structure: they are red at the base because the function does not exist there, and
  prove no repair.
- The pin of the last module of a path: two inline modules of one path (twins behind #[cfg(...)]) are judged by the
  one written last, as the base judges them; with pub(in path), pub(super) and a mod inside a function. The answers
  were taken from a run on the base (main 60129f6f, logs/pin-base-answers.log of the line's account). Green on the
  base and on the head by intent; red under "the first module of a path decides".
- Row 14-17: an impl header with N for<'a> bounds before its { is no longer copied from each for to its end
  (rust_syntax._impl_header matches `\\s*<` at the position). Held by the CPU time of this process, driven through
  rust_symbols(code), the road a user's file takes, against the floor of CPU time (10 ms, design K7, ruling 4).
- The answers themselves: the verdicts of nested inline modules and of impl headers, each with its twin.
"""
import contextlib

import pytest

from headrace import Headrace
from headrace.file_info import FileInfo
from headrace.rust_symbols import RustModule, crate_visibility, rust_symbols, takes_part_in_duplicates
from headrace.rust_syntax import _impl_header
from headrace.scanner import ProjectScanner

from _rust_duplication import _write, _both, _function
from _timing import THIS_PROCESS, assert_linear, calls, cpu, work


# ---------- N-70: the module verdicts once per file ----------

def _inline_modules(count: int) -> str:
    """count inline modules, each holding a pub function and a pub struct: count modules and 2 x count items inside
    them"""
    return "".join(f"pub mod m{k} {{\n    pub fn f{k}() {{}}\n    pub struct S{k};\n}}\n" for k in range(count))


def _counted_table(seen):
    """A dict that counts, in seen, every key asked of it or gone over: the steps of a lookup in the table"""
    class Counted(dict):
        def __contains__(self, key):
            seen[0] += 1
            return super().__contains__(key)

        def __getitem__(self, key):
            seen[0] += 1
            return super().__getitem__(key)

        def get(self, key, default=None):
            seen[0] += 1
            return super().get(key, default)

        def __iter__(self):
            for key in super().__iter__():
                seen[0] += 1
                yield key

        def keys(self):
            seen[0] += len(self)
            return super().keys()

        def values(self):
            seen[0] += len(self)
            return super().values()

        def items(self):
            seen[0] += len(self)
            return super().items()
    return Counted


@contextlib.contextmanager
def _module_visits():
    """Count, while entered, the work of the module verdicts: every read of a module record's inline field
    (RustModule.inline: the module records the work visits) and every step of a lookup in the table of a
    ModuleVerdicts made meanwhile (the keys asked of it or gone over, by a counting table put in at the class's binding
    of _known when an instance is made: k7lr-4). Both bindings are put back on exit. At the base there is no
    ModuleVerdicts (and no module_verdicts): there the count is the module records alone"""
    import headrace.rust_symbols as symbols_module
    held = RustModule.__dict__["inline"]
    seen = [0]

    def visit(module):
        seen[0] += 1
        return held.__get__(module, RustModule)
    verdicts_class = getattr(symbols_module, "ModuleVerdicts", None)
    if verdicts_class is None:
        assert not hasattr(symbols_module, "module_verdicts"), "module_verdicts without ModuleVerdicts: name the table"
    slot = None if verdicts_class is None else verdicts_class.__dict__["_known"]
    counted = _counted_table(seen)
    RustModule.inline = property(visit)
    if slot is not None:
        verdicts_class._known = property(lambda self: slot.__get__(self, verdicts_class),
                                         lambda self, table: slot.__set__(self, counted(table)))
    try:
        yield seen
    finally:
        RustModule.inline = held
        if slot is not None:
            verdicts_class._known = slot


def _visits(road):
    """run for assert_linear: the module records visited while road(made) runs"""
    def run(made):
        with _module_visits() as seen:
            road(made)
        return seen[0]
    return run


def _scan_entry(tmp_path):
    """make for the scan road: (a scanner of a project, the file's entry, its content) for a file of n inline
    modules; the entry is made by ProjectScanner._extract_rust, as a scan makes it"""
    root = _write(tmp_path, {"src/lib.rs": "\n"})
    scanner = ProjectScanner(root, "rust", gitignore=None)
    scanner._use_tree_sitter = False

    def make(size):
        return scanner, FileInfo(path="src/lib.rs", language="rust"), _inline_modules(size)
    return make


def _extract(made):
    scanner, info, content = made
    scanner._extract_rust(info, content)
    return info


def test_the_scan_entry_visits_the_module_records_in_step_with_the_file(tmp_path):
    """RED at the base for the quadratic reason: each of the 2n items rebuilt a table of the n modules (twice: takes
    part, visibility class)"""
    assert_linear(_scan_entry(tmp_path), _visits(_extract), (8, 32, 128), work(), where=THIS_PROCESS)


def test_the_duplicate_check_visits_the_module_records_in_step_with_the_file(tmp_path):
    """The road of the single-file check (check_new_code: the scan of the project, then the duplicate check of the
    code handed in). RED at the base for the quadratic reason, as the scan entry"""
    def make(size):
        root = _write(tmp_path / f"size{size}", {"src/lib.rs": "\n"})
        return Headrace(str(root)), _inline_modules(size)

    def check(made):
        guard, code = made
        guard.check_new_code("src/lib.rs", code)
    assert_linear(make, _visits(check), (8, 32, 128), work(), where=THIS_PROCESS)


def test_the_module_verdicts_are_decided_once_per_file(tmp_path):
    """The calls of the verdict function on the scan road, counted at every binding of it (the lead's ruling 3): one
    for each file, of any size. It holds the structure only: red at the base because the function does not exist there
    (it proves no repair; the two counts above do)"""
    bindings = ("headrace.rust_symbols:module_verdicts", "headrace.scan_entries.rust:module_verdicts")
    measured = assert_linear(_scan_entry(tmp_path), _extract, (8, 32, 128),
                             calls("headrace.rust_symbols:module_verdicts", bindings), where=THIS_PROCESS)
    assert [value for _, value in measured] == [1, 1, 1]


# ---------- N-70: the answers, unchanged ----------

NESTED = ("pub mod wide {\n    pub mod deeper {\n        pub fn far() {}\n    }\n}\n"
          "pub mod open {\n    pub(crate) mod inner {\n        pub fn deep() {}\n    }\n}\n"
          "mod sealed {\n    pub mod inside {\n        pub fn hid() {}\n    }\n}\n"
          "#[cfg(doctest)]\npub mod docs {\n    pub mod shown {\n        pub fn told() {}\n    }\n}\n")


def test_nested_inline_modules_decide_for_the_items_inside_them():
    """Parents before children: an item takes part only when every inline module that holds it is pub, pub(crate) or
    pub(super) and none is under #[cfg(doctest)]; it is "pub" only when every one of them is pub"""
    from headrace.rust_symbols import module_verdicts  # imported here: the base has no such function
    symbols = rust_symbols(NESTED)
    verdicts = module_verdicts(symbols.modules)
    taking = {item.name: crate_visibility(item, verdicts) for item in symbols.functions
              if takes_part_in_duplicates(item, verdicts)}
    assert taking == {"far": "pub", "deep": "crate"}
    assert verdicts.of(("sealed", "inside")) == (False, False)
    assert verdicts.of(("docs", "shown")) == (False, True)
    # An item of no inline module, and an item whose scope no module of the file names, are decided by what the file
    # holds above them
    assert verdicts.of(()) == (True, True)
    assert verdicts.of(("wide", "deeper", "unknown")) == (True, True)


def test_the_two_roads_give_the_nested_verdicts_alike(tmp_path):
    """The scan entry and the duplicate check of two library crates of one workspace: far (pub all the way) is
    compared across the crates, in both directions; deep (inside a pub(crate) module) stays within its crate, and hid
    and told (a private module, a doctest module) take no part"""
    files = {"Cargo.toml": '[workspace]\nmembers = ["a", "b"]\n',
             "a/Cargo.toml": '[package]\nname = "a"\n', "a/src/lib.rs": NESTED,
             "b/Cargo.toml": '[package]\nname = "b"\n', "b/src/lib.rs": NESTED}
    root = _write(tmp_path, files)
    guard = Headrace(str(root))
    assert _both(guard, "b/src/lib.rs") == [[(3, _function("far", "a/src/lib.rs"))]] * 2
    assert _both(guard, "a/src/lib.rs") == [[(3, _function("far", "b/src/lib.rs"))]] * 2
    scanner = ProjectScanner(root, "rust", gitignore=None)
    scanner._use_tree_sitter = False
    entries = {entry["path"]: entry for entry in scanner.scan()["files"]}
    assert entries["b/src/lib.rs"]["exported_functions"] == [["far", "wide::deeper", "pub"],
                                                             ["deep", "open::inner", "crate"]]


def test_without_verdicts_an_item_inside_a_module_is_decided_by_itself():
    """The default of both functions: a file whose inline modules are not given decides by the item alone, as it
    did with no modules given"""
    symbols = rust_symbols(NESTED)
    assert [item.name for item in symbols.functions if takes_part_in_duplicates(item)] == ["far", "deep", "hid", "told"]
    assert {crate_visibility(item) for item in symbols.functions} == {"pub"}


# ---------- N-70: the pin of the last module of a path (k7lr-1) ----------

# code -> (exported_functions, exported_types) of its scan entry, as a run on the base gave them (main 60129f6f; the
# run is logs/pin-base-answers.log in the line's account). Two inline modules of one path: the last one written decides
# for the items of both (fault N-255, kept: no answer moves)
PINNED = {
    "cfg-twins-pub-first": (
        "#[cfg(unix)]\npub mod w {\n    pub fn f() {}\n    pub struct T;\n}\n"
        "#[cfg(windows)]\nmod w {\n    pub fn g() {}\n}\n",
        [], []),
    "cfg-twins-private-first": (
        "#[cfg(windows)]\nmod w {\n    pub fn g() {}\n}\n"
        "#[cfg(unix)]\npub mod w {\n    pub fn f() {}\n    pub struct T;\n}\n",
        [["g", "w", "pub"], ["f", "w", "pub"]], [["T", "w", "pub"]]),
    "cfg-twins-crate-then-pub": (
        "#[cfg(unix)]\npub(crate) mod w {\n    pub fn f() {}\n}\n#[cfg(windows)]\npub mod w {\n    pub fn g() {}\n}\n",
        [["f", "w", "pub"], ["g", "w", "pub"]], []),
    "pub-in-path": ("pub(in crate::a) mod p {\n    pub fn h() {}\n}\n", [], []),
    "pub-super": ("pub(super) mod s {\n    pub fn k() {}\n    pub struct U;\n}\n",
                  [["k", "s", "crate"]], [["U", "s", "crate"]]),
    "mod-in-fn": ("pub fn outer() {\n    mod inner {\n        pub fn deep() {}\n    }\n}\n",
                  [["outer", "", "pub"]], []),
    # A mod in the block of an initializer decides for no module of the file (j5m-1): the initializer is passed whole, as
    # by the base (these two answers: logs/main-m1-answers.log of the join's mends)
    "mod-in-const": ("pub mod w {\n    pub fn f() {}\n    pub struct T;\n}\nconst _: () = {\n    mod w {}\n};\n",
                     [["f", "w", "pub"]], [["T", "w", "pub"]]),
    "mod-in-static": ("pub mod w {\n    pub fn f() {}\n    pub struct T;\n}\nstatic S: () = {\n    mod w {}\n};\n",
                      [["f", "w", "pub"]], [["T", "w", "pub"]]),
    "nested-twins": ("pub mod a {\n    #[cfg(unix)]\n    pub mod b {\n        pub fn x() {}\n    }\n"
                     "    #[cfg(windows)]\n    mod b {\n        pub fn y() {}\n    }\n}\n", [], []),
}


@pytest.mark.parametrize("case", sorted(PINNED))
def test_the_last_module_of_a_path_decides_as_the_base_does(tmp_path, case):
    """A pin, green on the base and on the head by intent (it shows no repair): the scan entry's exported_functions
    and exported_types as the base gives them. Red under the mutation "the first module of a path decides"
    (logs/mutant-first-wins.log)"""
    code, functions, types = PINNED[case]
    info = _extract(_scan_entry(tmp_path)(0)[:2] + (code,))
    assert [info.exported_functions, info.exported_types] == [functions, types]


# ---------- 14-17: the impl header read without a copy for each for ----------

@pytest.mark.parametrize("header, expected", [
    (" Display for Point ", (True, "Point")),
    (" for<'a> Visitor<'a> for Walker ", (True, "Walker")),
    (" for <'a> Visitor<'a> for Walker ", (True, "Walker")),
    (" X for\u00a0<'a> for\u2003Y ", (True, "Y")),
    (" Point ", (False, "Point")),
])
def test_an_impl_header_names_its_trait_and_self_type(header, expected):
    """A for followed by < (spaces between, Unicode spaces too) opens a bound and separates nothing; the first other
    for at angle depth 0 separates the trait from the self type"""
    assert _impl_header(header) == expected


def test_the_methods_of_an_impl_with_bounds_belong_to_its_self_type():
    symbols = rust_symbols("impl for<'a> Visitor<'a> for Walker {\n    fn visit() {}\n}\n"
                           "impl Walker {\n    fn walk() {}\n}\n")
    assert [(f.name, f.container, f.owner) for f in symbols.functions] == [
        ("visit", "trait_impl", "Walker"), ("walk", "impl", "Walker")]


_HEADERS = 1  # impl headers per file
_PAD = " " * 64  # between bounds: text the copy carried for each for, where the walk reads it at C speed
_serial = [0]


def _bounded_impls(bounds: int) -> str:
    """_HEADERS impl blocks, each with a header of `bounds` for<'a> bounds before its {, new names at every call (the
    helper asks for content no earlier run has shown)"""
    _serial[0] += 1
    bounds_text = ("for<'a>" + _PAD) * bounds
    return "".join(f"impl {bounds_text}T{_serial[0]}x{k} {{}}\n" for k in range(_HEADERS))


def test_an_impl_header_with_n_bounds_takes_time_in_step_with_its_length():
    """RED at the base for the quadratic reason (each for<'a> copied the rest of the header: N x the header's length).
    The sizes, from a probe on the gate's machine (alone, best of 3): the head takes about 57 ms at 16384 bounds and
    228 ms at 65536, so the smaller value stands above twice the floor of CPU time (10 ms); the base about 170 ms and
    2 s, past the bound of 8 x. At smaller sizes the copy, done at C speed, does not yet outweigh the walk of the
    header. Two sizes, as CPU time allows: a third, larger one would cost the base minutes"""
    measured = assert_linear(_bounded_impls, rust_symbols, (16384, 65536), cpu(), where=THIS_PROCESS)
    print("CPU seconds by size:", measured)  # shown with pytest -rP: the figures a green run measured
