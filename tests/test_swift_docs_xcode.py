"""The documents describe the targets read from Xcode project files, and docs/API.md the local dependencies of a
package (split out of tests/test_swift_docs.py, which keeps the GUIDE "Supported languages" part)."""
from headrace import Headrace

from _swift_docs import (ROOT, README, CONFIG, API, CHANGELOG, TESTING, CONTRIBUTING, _section, _write, _unreleased,
                         _config_section)
from test_swift_docs import _line


# ---------- the Xcode project file (design 2026-11-06, section 7; test B-9) ----------

XCODE_DOC_PHRASES = (
            (("(the targets the manifest lists, with their `path`, `exclude`, and `sources`, or by SwiftPM's "
              'conventions each directory under `Sources` and `Tests`), a target of an Xcode project file when '
              'one lists the file (`project.pbxproj`), an implicit module'),
             lambda: _section(README, "## Supported languages")),
            (('(a file of an implicit module, or of an Xcode target below a package, meets only the modules it '
              'imports)'),
             lambda: README),
            (('named after the folder, and one for the files directly in that subdirectory), a file that a '
              'target of an Xcode project file (`project.pbxproj`) compiles and no target of a manifest holds '
              'to that target, named after its module name and after the folder that holds its files, and in a '
              'repository without a `Package.swift` to the module of its top-level directory;'),
             lambda: _line(README, "- **Recognition of dependencies between files**:")),
            (('an implicit module the non-test targets of its package, of the packages above it, and of those '
              'nested in it, and the application folders of its package, and also the non-test Xcode targets of '
              'its package, an Xcode target what an implicit module of its place sees (every module when no '
              '`Package.swift` lies at or above its project), and a file'),
             lambda: _line(README, "- **Recognition of dependencies between files**:")),
            (('│   ├── swift_xcode.py         # Targets, their files, and their module names from Xcode project '
              'files'),
             lambda: README),
            (('A file that no target of a manifest holds belongs to the target of the Xcode project file '
              '(`project.pbxproj` of each `*.xcodeproj` on the way up to the project root) that compiles it, '
              "read from the target's Sources phases and Xcode 16 synchronized folders with their membership "
              "exceptions (a file that several targets hold, through a Sources phase, a synchronized folder, or "
              "a membership exception, to the first non-test one in the project's order, a deeper project "
              'first), named after its literal `PRODUCT_MODULE_NAME` or `PRODUCT_NAME` setting, else after the '
              "target, and after the folder that holds all of its files (an import of the folder name is own "
              "only when it reaches one of the target's types); unit-test and UI-testing "
              'bundles are test targets, and a test bundle tests the targets it depends on and those its files '
              '`@testable import`.'),
             lambda: _config_section(2)),
            (('so an import of the name of another application folder resolves to it, and it also sees the '
              'non-test Xcode targets of its package; an Xcode target sees what an implicit module of its place '
              'sees (outside every package, with no `Package.swift` at or above its project, every module).'),
             lambda: _config_section(2)),
            (('(section 2; a file of an implicit module, or of an Xcode target below a package, meets only the '
              'modules it imports)'),
             lambda: CONFIG),
            (("so that a file being written as the first file of a new app folder takes that folder's module; "
              '`projects` (present only when a project file gave targets) maps the path of each `*.xcodeproj` '
              'to its `name` and its `targets`, each with its `product_type`, `test`, `module_name`, `folder`, '
              '`folders` (the owned synchronized folders with their exclusions, relative to the folder), and '
              '`dependencies`, and a file '
              'of such a target maps to `<project>.xcodeproj/<target>`;'),
             lambda: _line(API, "`swift_packages` is the module model")),
            (('`<package dir>/<target>` (`./App`), `<project>.xcodeproj/<target>` for a target of an Xcode '
              'project file, `<dir>/` for'),
             lambda: _line(API, "`swift_packages` is the module model")),
            (('The `project.pbxproj` of each `*.xcodeproj` on the way up to the root is read too: a file that '
              'no manifest target holds belongs to the Xcode target that compiles it (its Sources phases, and '
              'its Xcode 16 synchronized folders with their membership exceptions), a module named after its '
              'literal `PRODUCT_MODULE_NAME` or `PRODUCT_NAME` setting, else after the target, and after the '
              'folder that holds all of its files, own by its module name and by the folder name when an import '
              "reaches one of its types. A change to a `Package.swift`, "
              '`Package@swift-*.swift`, or `project.pbxproj` alone refreshes the results (see section 2 of '
              'CONFIG.md).'),
             lambda: _line(_unreleased("Added"), "- Swift layer dependencies and import resolution:")),
            (("in a test target that depends on the file's module (through `dependencies` or a `@testable "
              'import`), or in a unit-test or UI-testing bundle of its Xcode project that depends on its target '
              'or `@testable import`s it,'),
             lambda: _line(_unreleased("Added"), "- Swift test-file check:")),
            (('a file of an implicit module, or of an Xcode target below a package, meeting only the modules it '
              'imports.'),
             lambda: _line(_unreleased("Added"), "- Swift duplicate detection:")),
            (('`headrace.swift_xcode` reads the targets of an Xcode project file (`read_pbxproj`), '
              '`headrace.swift_packages` reads the package manifests and the project files and gives'),
             lambda: _line(_unreleased("Added"), "- Swift modules:")),
            (('the module model of its `.swift` files (`packages`, `files`, and, when present, `xcode` and '
              '`projects`), built again on every scan'),
             lambda: _line(_unreleased("Added"), "- Swift modules:")),
            (('the Swift modules in `swift_packages.py` and the Xcode project files in `swift_xcode.py`,'),
             lambda: CONTRIBUTING),
            (("The Swift Xcode project file reader's tests take the fastest of 5 runs and compare four times "
              'the input at a ratio of at most 8 (with the baseline counted as at least 100 milliseconds): '
              '`tests/test_swift_xcode.py::test_reading_a_large_project_file_takes_linear_time` (2,000 build '
              'files with their references, groups, and configurations against 8,000), '
              '`test_an_unterminated_string_or_comment_is_read_in_linear_time`, '
              '`test_a_deep_chain_of_groups_is_linear` (20,000 chained groups against 80,000), and '
              '`test_a_phase_folder_or_configuration_list_shared_by_thousands_of_targets_reads_in_linear_time` '
              '(a read that would list more entries than the text has characters gives no targets) in that '
              'file, with no absolute bound, and `test_reading_takes_memory_linear_in_the_input` and '
              '`test_a_deep_chain_of_groups_takes_memory_linear_in_its_length` there compare the memory peak '
              '(`tracemalloc`) of four times the input at a ratio of at most 8, the first also bounding the '
              'peak of 4 MiB of `;` and of 65,536 objects of a kind that is not kept below 1 MiB each.'),
             lambda: _line(TESTING, "The timing tests (")),
            (('`test_thousands_of_groups_listing_one_large_set_read_in_linear_time` there compares 2,000 '
              'synchronized groups listing one set of 2,000 names with 8,000 on the same terms, and '
              '`test_hostile_folders_take_memory_linear_in_the_input_with_an_absolute_bound` there and '
              '`tests/test_swift_package_model.py::'
              'test_a_hostile_project_file_takes_model_memory_linear_in_its_size_with_an_absolute_bound` compare '
              'the memory peak (`tracemalloc`) of a project file of about 250 KB with one of about 1 MB (a '
              'folder path of 4,000 characters with thousands of exclusions or additions, and, for the reader, '
              'thousands of references below a chain of 250 groups) at a ratio of at most 8 and bound the '
              'larger below '
              '32 MB, the first also bounding a 0.1 MB file of 20,000 exclusions below 8 MB.'),
             lambda: _line(TESTING, "The timing tests (")),
)


def test_the_xcode_project_file_is_documented():
    """Section 7: the GUIDE's supported-languages paragraph, duplicate row, dependency item and layout, CONFIG.md
    sections 2 and 5, docs/API.md, the CHANGELOG's Swift bullets, docs/TESTING.md and docs/CONTRIBUTING.md describe
    the targets read from project.pbxproj (the limitations are pinned in LIMITATIONS)"""
    for phrase, text in XCODE_DOC_PHRASES:
        assert phrase in text(), phrase[:80]
    assert "(a file of an implicit module meets only the modules it imports)" not in README + CONFIG
    assert "a file of an implicit module meeting only the modules it imports" not in CHANGELOG
    xcode = (ROOT / "tests" / "test_swift_xcode.py").read_text(encoding="utf-8")
    for name in ("test_reading_a_large_project_file_takes_linear_time",
                 "test_an_unterminated_string_or_comment_is_read_in_linear_time", "test_a_deep_chain_of_groups_is_linear",
                 "test_a_phase_folder_or_configuration_list_shared_by_thousands_of_targets_reads_in_linear_time",
                 "test_reading_takes_memory_linear_in_the_input",
                 "test_a_deep_chain_of_groups_takes_memory_linear_in_its_length"):
        assert f"def {name}(" in xcode, name
    assert "_linear(_large_project, check, \"large project file\", 2000)" in xcode
    assert "_linear(_chain, check, \"a chain of groups\", 20_000)" in xcode
    assert "assert large < 1 << 20" in xcode and "(1 << 16)" in xcode and "assert top < 1 << 20" in xcode


def test_api_names_the_local_dependencies_of_a_package(tmp_path):
    # rework R1, review M3: the keys the multi-language milestone added to swift_packages
    paragraph = _line(API, "`swift_packages` is the module model of the scanned `.swift` files")
    assert ("a package's `local_dependencies` (present only when there is one) lists the package directories its "
            "`.package(path:)` and `.package(name:, path:)` dependencies name inside the repository (`.` for the "
            "root), sorted, and its `local_dependency_names` (present only when such a dependency is given a "
            "`name:`) maps that name to the package directory; a product dependency resolves into the package's own "
            "targets and those of these packages, transitively") in paragraph
    root = _write(tmp_path, {
        "App/Package.swift": ('import PackageDescription\nlet package = Package(name: "App", dependencies: [\n'
                              '  .package(path: "../Core"), .package(name: "UI", path: "../Kit"),\n'
                              '  .package(url: "https://example.com/x.git", from: "1.0.0")],\n'
                              '  targets: [.target(name: "App", dependencies: [.product(name: "Core", package: "Core")])])\n'),
        "App/Sources/App/a.swift": "import Core\nstruct A {}\n",
        "Core/Package.swift": ('import PackageDescription\nlet package = Package(name: "Core", products: '
                               '[.library(name: "Core", targets: ["Core"])], targets: [.target(name: "Core")])\n'),
        "Core/Sources/Core/c.swift": "public struct C {}\n",
        "Kit/Package.swift": 'import PackageDescription\nlet package = Package(name: "Kit", targets: [.target(name: "Kit")])\n',
        "Kit/Sources/Kit/k.swift": "public struct K {}\n"})
    packages = Headrace(str(root), language="swift").project_map["swift_packages"]["packages"]
    assert packages["App"]["local_dependencies"] == ["Core", "Kit"]
    assert packages["App"]["local_dependency_names"] == {"UI": "Kit"}
    assert "local_dependencies" not in packages["Core"]
