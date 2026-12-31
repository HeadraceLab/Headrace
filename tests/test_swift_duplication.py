"""Duplicate detection for Swift files (checkers/duplication.py).

- Types only: class, struct, enum, actor, protocol and typealias declared at file level (no type or function holds
  them), by name, case-sensitively, reported as "class name '...'". Extensions, nested types, free functions,
  methods, overloads and extension members never take part; neither do private and fileprivate types (file-scoped,
  they can never clash; Addendum 4, point 2), generated files and test code (the Swift path rule, or a file of a test
  module: SwiftModuleIndex.is_test), either way.
- Within one module (the same module key, or SwiftModuleIndex.compile_together): the same name in two files is a
  duplicate, reported in both files, unless the two declarations' #if stacks are exclusive.
- Across modules: reported only when SwiftModuleIndex.sees(checked file, other file) holds and the declaration in the
  other file is open or public, or package when both files are targets of one manifest (same_package, B-2); internal
  types never clash across modules; a file of an implicit module is compared only with the modules it imports.
- Exclusive #if stacks: at some depth where all shallower frames have the same condition, (a) the branches of one
  directive (same file, same #if line, different branch), (b) os(X) against !os(X), (c) os(X) against a condition
  whose every top-level || term is an os(Y) with Y != X or a canImport(Z) of a module that does not exist on X
  (Darwin on Windows and Linux, Glibc and Musl on the Apple platforms, WinSDK outside Windows); everything else is
  compared, !os(X) against anything else, a textual negation of another condition and a pair where only one side is
  gated included (Addendum 4, point 3).
- No common names are skipped; duplication.ignore applies to the type names, case-sensitively.

The checks read the module index of swift_packages (through _StubIndex, which records the calls to sees and
compile_together), over a model dict of the shape swift_packages documents.
"""
import time

import pytest

from headrace import Headrace
from headrace.checkers.duplication import DuplicationChecker, swift_gates_exclusive
from _timing import fastest
from _swift_duplication import _target, _write, _scan, _check, _class, _both
from _swift_duplication import stub_index  # noqa: F401  (a pytest fixture)


# ---------- 1. What takes part ----------

def test_swift_is_supported():
    assert DuplicationChecker.supports("swift")


def test_two_files_of_one_module_declaring_a_type_are_reported_in_both(tmp_path):
    """Without a module model every file belongs to one implicit module (the foundation's empty model)"""
    root = _write(tmp_path, {"Sources/App/A.swift": "import Foundation\n\nstruct User {}\n",
                             "Sources/App/B.swift": "public final class User {}\n"})
    guard = Headrace(str(root))
    assert guard.language == "swift"
    assert _both(guard, "Sources/App/A.swift") == [[(3, _class("User", "Sources/App/B.swift"))]] * 2
    assert _both(guard, "Sources/App/B.swift") == [[(1, _class("User", "Sources/App/A.swift"))]] * 2


@pytest.mark.parametrize("declaration", ["class User {}", "struct User {}", "enum User {}", "actor User {}",
                                         "protocol User {}", "typealias User = Int", "indirect enum User {}",
                                         "@MainActor final class User: NSObject {}", "struct `User` {}"])
def test_every_type_kind_takes_part(tmp_path, stub_index, declaration):  # noqa: F811  (the fixture)
    files = {"Sources/App/A.swift": declaration + "\n", "Sources/App/B.swift": "struct User {}\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "Sources/App/A.swift") == [(1, _class("User", "Sources/App/B.swift"))]


@pytest.mark.parametrize("declaration", [
    "extension User {}",
    "extension User: Codable { struct Nested {} }",
    "struct Outer { struct User {} }",
    "enum Outer { class User {} }",
    "func make() { struct User {} }",
    "func User() {}",
    "struct Other { func User() {} }",
    "let User = 1",
])
def test_extensions_nested_types_and_functions_take_no_part(tmp_path, stub_index, declaration):  # noqa: F811  (the fixture)
    """Mutant: counting extensions (the name is the extended type) or nested types reports each of these"""
    files = {"Sources/App/A.swift": declaration + "\n", "Sources/App/B.swift": "struct User {}\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "Sources/App/A.swift") == []
    assert _check(project_map, files, "Sources/App/B.swift") == []


def test_free_functions_and_overloads_are_never_compared(tmp_path, stub_index):  # noqa: F811  (the fixture)
    files = {"Sources/App/A.swift": "func helper(_ a: Int) {}\n", "Sources/App/B.swift": "func helper(_ a: Int) {}\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "Sources/App/A.swift") == []


@pytest.mark.parametrize("access", ["private", "fileprivate"])
def test_private_and_fileprivate_types_take_no_part_either_way(tmp_path, stub_index, access):  # noqa: F811  (the fixture)
    """Addendum 4, point 2: a file-scoped type can never clash. Mutant: no access filter reports both files"""
    files = {"Sources/App/A.swift": f"{access} struct User {{}}\n", "Sources/App/B.swift": "struct User {}\n",
             "Sources/App/C.swift": f"{access} struct User {{}}\n"}
    project_map = _scan(tmp_path, files)
    for rel in files:
        assert _check(project_map, files, rel) == [], rel
    assert ["User", access] in next(e for e in project_map["files"] if e["path"] == "Sources/App/A.swift")[
        "exported_types"]


def test_generated_files_take_no_part_either_way(tmp_path, stub_index):  # noqa: F811  (the fixture)
    files = {"Sources/App/Gen.swift": "// DO NOT EDIT\nstruct User {}\n", "Sources/App/B.swift": "struct User {}\n",
             "Sources/App/User.pb.swift": "struct User {}\n"}
    project_map = _scan(tmp_path, files)
    for rel in files:
        assert _check(project_map, files, rel) == [], rel


def test_test_code_takes_no_part_either_way(tmp_path, stub_index):  # noqa: F811  (the fixture)
    """By the path rule (Tests/, *Tests.swift) and by the module index (a file of a test target outside the path
    rule's directories). Mutants: is_test by the path rule only, for the checked file or for the indexed files,
    reports the file of the test target or the main file"""
    files = {"Sources/App/B.swift": "struct User {}\n", "Tests/AppTests/UserTests.swift": "struct User {}\n",
             "Sources/App/UserSpec.swift": "struct User {}\n", "Sources/AppTests/Fixture.swift": "struct User {}\n"}
    project_map = _scan(tmp_path, files)
    project_map["swift_packages"]["packages"]["."]["targets"]["AppTests"]["path"] = "Sources/AppTests"
    for rel in files:
        assert _check(project_map, files, rel) == [], rel
    # The module index alone: a test target whose path the path rule does not name, with public types in two modules
    # that see each other (the stub follows any dependency), so only is_test keeps them apart on either side
    files = {"Sources/App/B.swift": "public struct User {}\n",
             "Sources/Support/Helper.swift": "public struct User {}\n"}
    project_map = _scan(tmp_path / "second", files)
    targets = project_map["swift_packages"]["packages"]["."]["targets"]
    targets["Support"] = _target("Sources/Support", ["App"], test=True)
    targets["App"]["dependencies"] = ["Support"]
    for rel in files:
        assert _check(project_map, files, rel) == [], rel


def test_ignore_is_case_sensitive_and_common_names_are_not_skipped(tmp_path, stub_index):  # noqa: F811  (the fixture)
    files = {"Sources/App/A.swift": "struct User {}\nstruct Config {}\n",
             "Sources/App/B.swift": "struct User {}\nstruct Config {}\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "Sources/App/A.swift", {"ignore": ["User"]}) == [
        (2, _class("Config", "Sources/App/B.swift"))]
    assert _check(project_map, files, "Sources/App/A.swift", {"ignore": ["user"], "skip_common_names": True}) == [
        (1, _class("User", "Sources/App/B.swift")), (2, _class("Config", "Sources/App/B.swift"))]


def test_names_are_case_sensitive(tmp_path, stub_index):  # noqa: F811  (the fixture)
    files = {"Sources/App/A.swift": "struct User {}\n", "Sources/App/B.swift": "struct user {}\n"}
    project_map = _scan(tmp_path, files)
    assert _check(project_map, files, "Sources/App/A.swift") == []


# ---------- 4. Performance ----------

def _group_map(size):
    """A group of size files declaring public struct User, spread over 50 modules, each depending on the next"""
    targets = {f"M{i}": _target(f"Sources/M{i}", [f"M{i + 1}"] if i + 1 < 50 else []) for i in range(50)}
    files = {f"Sources/M{i % 50}/F{i}.swift": f"./M{i % 50}" for i in range(size)}
    entries = [{"path": path, "language": "swift", "exported_types": [["User", "public"]], "gated_types": None}
               for path in files]
    return {"files": entries, "swift_packages": {"packages": {".": {"name": "App", "products": {}, "targets": targets}},
                                                 "files": files}}


def _group_time(size):
    project_map = _group_map(size)
    code = "public struct User {}\n"

    def run(checker):
        for number in range(20):
            checker.check(code, project_map, current_file=f"Sources/M0/F{number * 50}.swift")
    return fastest(run, setup=lambda: DuplicationChecker("swift"))


def test_a_large_group_of_one_name_across_modules_is_checked_in_linear_time():
    """k same-name types cost k visibility tests per checked file: four times the group in at most eight times the
    time (fastest of five, the baseline at least 100 ms), with the real module index (RB-10). Mutant: testing every
    pair of the group is quadratic"""
    small = max(_group_time(500), 0.1)
    large = _group_time(2000)
    assert large <= 8 * small, (small, large)


def _condition_time(terms):
    condition = " || ".join(f"os(P{i})" for i in range(terms))
    a = ((1, 0, condition),) * 50
    b = ((1, 0, condition),) * 49 + ((2, 0, "os(Linux)"),)

    def run():
        for _ in range(20):
            swift_gates_exclusive(a, b, False)
    return fastest(run)


def test_long_or_conditions_and_deep_stacks_are_linear():
    small = max(_condition_time(500), 0.1)
    large = _condition_time(2000)
    assert large <= 8 * small, (small, large)


def test_extensions_of_one_type_in_many_files_cost_nothing(tmp_path):
    """Extensions never enter the index: thousands of files extending one type give no candidate"""
    entries = [{"path": f"Sources/App/E{i}.swift", "language": "swift", "exported_types": [], "gated_types": None}
               for i in range(5000)]
    checker = DuplicationChecker("swift")
    start = time.perf_counter()
    found = checker.check("extension User {}\npublic struct User {}\n", {"files": entries},
                          current_file="Sources/App/U.swift")
    assert found == [] and time.perf_counter() - start < 2.0
