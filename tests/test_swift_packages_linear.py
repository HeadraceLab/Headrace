"""Linear time of the Swift module model and its resolution (design section 4, superlinear shapes; map lesson 8):
the Package.swift reader on thousands of targets on one line, parentheses that never close, long concatenations,
deep #if nesting and strings left open; the model over hundreds of manifests; the visibility closure over a chain and a
diamond of targets and a long @_exported chain; the implicit same-module links over thousands of files.
Four times the input in at most eight times the time, the fastest of five runs, the baseline counted as at least
100 milliseconds. No input here is built to exhaust memory."""

from headrace.swift_packages import read_package_manifest
from _timing import fastest_and_result as _best


def _ratio(small: float, large: float, what: str) -> None:
    assert large < 8 * max(small, 0.1), f"{what}: {large:.3f}s for four times the input, {small:.3f}s"


def _linear(make, check, what: str, base: int) -> None:
    small_text, large_text = make(base), make(4 * base)
    small, found = _best(lambda: read_package_manifest(small_text))
    check(found, base)
    large, found = _best(lambda: read_package_manifest(large_text))
    check(found, 4 * base)
    _ratio(small, large, what)


# ---------- the manifest reader ----------

def test_thousands_of_targets_on_one_line():
    """Mutant: look for each string's end of line from the string onward (quadratic on one long line)"""
    def make(count):
        return 'let package = Package(name: "p", targets: [' + ", ".join(
            f'.target(name: "T{i}", dependencies: ["T{i - 1}", .product(name: "X", package: "x")], '
            f'exclude: ["a", "b"])' for i in range(count)) + "])"

    def check(found, count):
        assert len(found["targets"]) == count

    _linear(make, check, "targets on one line", 2000)

    # Follow-up item 11: thousands of targets bound in let and var, listed by name and through bound arrays
    def bound(count):
        return "".join(f'let t{i}: Target = .target(name: "T{i}", dependencies: ["T{i - 1}"])\n'
                       f'var a{i} = [t{i}, .target(name: "U{i}")]\n' for i in range(count)) + \
            'let package = Package(name: "p", targets: [' + ", ".join(f"t{i}" for i in range(count)) + "])\n" + \
            "".join(f"package.targets += a{i}\n" for i in range(count))

    def check_bound(found, count):
        assert len(found["targets"]) == 2 * count

    _linear(bound, check_bound, "bound targets", 1000)


def test_one_large_binding_named_many_times():
    """Review round 1 H3, the reviewer's shape: one bound target call with n arguments named n times in targets:.
    The call is read once, however often it is named (on 3e6c081 every name read it again: 10.7 s at 70 KB).
    Mutant: no memo of the read openings"""
    def make(count):
        return (f'let t = .target(name: "A", {", ".join(["p: 1"] * count)})\n'
                f'let package = Package(name: "P", targets: [{", ".join(["t"] * count)}])\n')

    def check(found, count):
        assert list(found["targets"]) == ["A"]

    _linear(make, check, "one binding named many times", 1000)


def test_parentheses_that_never_close():
    """Mutant: read each call's arguments by scanning forward for its closing parenthesis (quadratic when none
    closes)"""
    def make(count):
        return 'let package = Package(name: "p", targets: [' + "".join(
            f'.target(name: "T{i}", dependencies: [' for i in range(count))

    def check(found, count):
        assert found["name"] == "p" and found["targets"] == {}

    _linear(make, check, "unclosed calls", 60)  # nesting stays under the bound

    def flat(count):
        return 'let package = Package(name: "p", targets: [' + '.target(name: "A", path: "a", ' * count

    _linear(flat, check, "unclosed calls on one level", 5000)  # 4 x 5000 calls stay under the 1 MB cap


def test_long_concatenations_and_strings_left_open():
    """Mutant: find each string's closing quote past the end of its line"""
    def make(count):
        return 'let package = Package(name: "p", targets: [.target(name: "A", path: ' + \
            " + ".join(f'"s{i}"' for i in range(count)) + ")])\n" + '"open\n' * count

    def check(found, count):
        assert found["targets"]["A"]["path"] is None

    _linear(make, check, "concatenations", 5000)


def test_deep_if_nesting():
    def make(count):
        return 'let package = Package(name: "p", targets: [\n' + "#if os(Linux)\n" * count + \
            "".join(f'.target(name: "T{i}"),\n' for i in range(count)) + "#endif\n" * count + "])"

    def check(found, count):
        assert len(found["targets"]) == count

    _linear(make, check, "deep #if", 3000)


def test_nesting_beyond_the_bound_on_long_input():
    """Brackets nested beyond the bound end the read: four times the input costs at most the tokenizing"""
    def make(count):
        return 'let package = Package(name: "p", targets: [.target(name: "A")])\n' + "[" * count

    def check(found, count):
        assert list(found["targets"]) == ["A"]

    _linear(make, check, "deep brackets", 20000)


# ---------- the model ----------

def _packages(root, count):
    """count packages Pkg<i>, each a manifest of two targets and one file per target, the last also holding a file
    outside every target"""
    paths = []
    for i in range(count):
        base = root / f"Pkg{i}"
        (base / "Sources" / "Core").mkdir(parents=True)
        (base / "Tests" / "CoreTests").mkdir(parents=True)
        (base / "Package.swift").write_text(
            f'let package = Package(name: "Pkg{i}", targets: [.target(name: "Core", dependencies: '
            f'[.product(name: "Core", package: "Pkg{max(i - 1, 0)}")]), .testTarget(name: "CoreTests", '
            f'dependencies: ["Core"])])\n', encoding="utf-8")
        for rel in ("Sources/Core/A.swift", "Tests/CoreTests/ATests.swift", "Scripts/x.swift"):
            (base / rel).parent.mkdir(parents=True, exist_ok=True)
            (base / rel).write_text("", encoding="utf-8")
            paths.append(f"Pkg{i}/{rel}")
    return paths


def test_hundreds_of_manifests(tmp_path):
    """Mutant: find each file's package by walking every package (manifests times files)"""
    from headrace.swift_packages import swift_package_model
    small_paths, large_paths = _packages(tmp_path / "s", 60), _packages(tmp_path / "l", 240)
    small, model = _best(lambda: swift_package_model(tmp_path / "s", small_paths))
    assert len(model["packages"]) == 60 and model["files"]["Pkg0/Scripts/x.swift"] == "Pkg0/"
    large, model = _best(lambda: swift_package_model(tmp_path / "l", large_paths))
    assert len(model["packages"]) == 240 and model["files"]["Pkg239/Sources/Core/A.swift"] == "Pkg239/Core"
    _ratio(small, large, "hundreds of manifests")


def test_thousands_of_exclude_paths_over_thousands_of_files(tmp_path):
    """RB-9: n exclude: paths and n files of the target (mutant: test every exclude path for every file, n x n)"""
    from headrace.swift_packages import swift_package_model

    def make(root, count):
        excluded = ", ".join(f'"Gen{i}"' for i in range(count))
        (root / "Sources" / "A").mkdir(parents=True)
        (root / "Package.swift").write_text(f'let package = Package(name: "p", targets: [.target(name: "A", '
                                            f'exclude: [{excluded}])])', encoding="utf-8")
        return [f"Sources/A/Dir{i}/f.swift" for i in range(count)] + ["Sources/A/Gen0/g.swift"]

    small_paths, large_paths = make(tmp_path / "s", 1000), make(tmp_path / "l", 4000)
    small, model = _best(lambda: swift_package_model(tmp_path / "s", small_paths))
    assert model["files"]["Sources/A/Dir1/f.swift"] == "./A" and model["files"]["Sources/A/Gen0/g.swift"] == "./"
    large, model = _best(lambda: swift_package_model(tmp_path / "l", large_paths))
    assert model["files"]["Sources/A/Dir3999/f.swift"] == "./A"
    _ratio(small, large, "exclude paths times files")


def test_claims_over_thousands_of_listed_files_and_folders_are_linear(tmp_path):
    """H3 (design 2026-11-06, B-2): an Xcode project listing n files and about 0.6 n synchronized folders (one at the
    project's directory, many nested a/a/a..., the rest apart), over 41 n scanned files (half of the 40 n below no
    folder but the root): each file walks up its own directories and looks each one up once; n = 1,000 and 4,000, so the baseline is above the 100 ms floor (the
    project file is parsed once, the claims are what is timed) and a lookup that scans every folder costs folders x
    files (Addendum 5, M3; mutants: test every folder for every file; look a folder up by scanning every folder)"""
    import sys
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
    from _xcode_projects import folder, target, xcode_project
    from headrace.swift_packages import swift_package_model

    def make(root, count):
        targets, folders = [], []
        for number in range(count // 10):
            owned = []
            for part in range(10):
                if part == 0:   # the root folder, owned by the last target (decision 3: the listings rank first)
                    path = "." if number == count // 10 - 1 else f"c{number}"
                elif part < 6:
                    path = "/".join(["a"] * ((number * 5 + part) % 200 + 1))
                else:
                    path = f"b{number}_{part}"
                if path not in owned:
                    owned.append(path)
            folders.extend(folder(path, {f"T{number}": [f"x{number}.swift"]}) for path in owned)
            targets.append(target(f"T{number}", [f"L/f{number}_{item}.swift" for item in range(10)], owns=owned))
        root.mkdir(parents=True)
        (root / "App.xcodeproj").mkdir()
        (root / "App.xcodeproj" / "project.pbxproj").write_text(xcode_project(targets, folders), encoding="utf-8")
        return [f"L/f{number}_{item}.swift" for number in range(count // 10) for item in range(10)] + \
            ["/".join(["a"] * (number % 200 + 1)) + f"/y{number}.swift" for number in range(0, 40 * count, 2)] + \
            [f"z{number % 500}/y{number}.swift" for number in range(1, 40 * count, 2)]

    small_paths, large_paths = make(tmp_path / "s", 1000), make(tmp_path / "l", 4000)
    small, model = _best(lambda: swift_package_model(tmp_path / "s", small_paths))
    assert model["files"]["L/f3_4.swift"] == "App.xcodeproj/T3" and model["files"]["a/y0.swift"].startswith("App.")
    large, model = _best(lambda: swift_package_model(tmp_path / "l", large_paths))
    assert model["files"]["L/f399_9.swift"] == "App.xcodeproj/T399"
    _ratio(small, large, "Xcode claims over listed files and folders")


def test_claims_and_owner_with_thousands_of_targets_owning_one_folder_are_linear(tmp_path):
    """Addendum 5, H3 (the review's doubling shape, 0.27 / 1.01 / 3.97 s): n targets own folder A, each excluding all
    of it (explicitFolders "."), over n scanned files under A, then owner() for n new files (n = 2,000 and 8,000, so
    the baseline is above the 100 ms floor): each folder's owners are
    collapsed by exclusion set once, so a file costs its depth, not the number of owners (mutant: every owner tested
    for every file, n x n)"""
    import sys
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
    from _xcode_projects import folder, target, xcode_project
    from headrace.swift_packages import SwiftModuleIndex, swift_package_model

    def make(root, count):
        root.mkdir(parents=True)
        (root / "App.xcodeproj").mkdir()
        (root / "App.xcodeproj" / "project.pbxproj").write_text(xcode_project(
            [target(f"T{number}", owns=["A"]) for number in range(count)] + [target("Last", owns=["A"])],
            [folder("A", explicit=["."])]), encoding="utf-8")
        return [f"A/f{number}.swift" for number in range(count)]

    def run(root, paths):
        model = swift_package_model(root, paths)
        index = SwiftModuleIndex(model)
        return model, [index.owner(f"A/new{number}.swift") for number in range(len(paths))]

    small_paths, large_paths = make(tmp_path / "s", 2000), make(tmp_path / "l", 8000)
    small, (model, owners) = _best(lambda: run(tmp_path / "s", small_paths))
    assert model["files"]["A/f0.swift"] == "A/" and set(owners) == {"A/"}
    large, (model, owners) = _best(lambda: run(tmp_path / "l", large_paths))
    assert model["files"]["A/f0.swift"] == "A/" and set(owners) == {"A/"}
    _ratio(small, large, "claims and owner() with thousands of owners of one folder")


# ---------- visibility and resolution ----------

def _chain_model(count, exported=False):
    targets = {f"T{i}": {"kind": "target", "path": f"Sources/T{i}", "test": False,
                         "dependencies": [f"T{i + 1}"] if i + 1 < count and not exported else [],
                         "exported": [f"T{i + 1}"] if i + 1 < count and exported else []} for i in range(count)}
    return {"packages": {".": {"name": "p", "products": {}, "targets": targets}},
            "files": {f"Sources/T{i}/a.swift": f"./T{i}" for i in range(count)}}


def test_a_chain_and_a_diamond_of_targets():
    """The closure per strongly connected component: every target of a chain sees the rest (mutant: a walk per
    target, quadratic walks)"""
    from headrace.swift_packages import SwiftModuleIndex

    def visible_all(count, exported=False):
        index = SwiftModuleIndex(_chain_model(count, exported))
        return sum(len(index.visible(f"Sources/T{i}/a.swift")) for i in range(count))

    small, total = _best(lambda: visible_all(150))
    assert total == 150 * 151 // 2
    large, total = _best(lambda: visible_all(600))
    assert total == 600 * 601 // 2
    _ratio(small, large, "a chain of targets")
    small, total = _best(lambda: visible_all(150, exported=True))
    large, total = _best(lambda: visible_all(600, exported=True))
    assert total == 600 * 601 // 2
    _ratio(small, large, "a chain of @_exported imports")

    def diamond(layers):
        """layers of four targets, each depending on the four of the next layer"""
        targets = {}
        for layer in range(layers):
            for j in range(4):
                below = [f"L{layer + 1}_{k}" for k in range(4)] if layer + 1 < layers else []
                targets[f"L{layer}_{j}"] = {"kind": "target", "path": f"L{layer}_{j}", "dependencies": below,
                                            "test": False, "exported": []}
        model = {"packages": {".": {"name": "p", "products": {}, "targets": targets}},
                 "files": {f"L{layer}_{j}/a.swift": f"./L{layer}_{j}" for layer in range(layers) for j in range(4)}}
        return len(SwiftModuleIndex(model).visible("L0_0/a.swift"))

    small, found = _best(lambda: diamond(100))
    assert found == 4 * 99 + 1
    large, found = _best(lambda: diamond(400))
    _ratio(small, large, "a diamond of targets")


def test_tested_by_over_many_test_targets_and_files():
    """RB-8: n test targets each naming one of n targets, 5n files (mutant: walk every test module for every file)"""
    from headrace.swift_packages import SwiftModuleIndex

    def tested(count):
        targets = {}
        for i in range(count):
            targets[f"T{i}"] = {"kind": "target", "path": f"Sources/T{i}", "dependencies": [], "test": False,
                                "exported": []}
            targets[f"T{i}Tests"] = {"kind": "testTarget", "path": f"Tests/T{i}Tests",
                                     "dependencies": [f"byName:T{i}"], "test": True, "exported": []}
        files = {f"Sources/T{i % count}/F{i}.swift": f"./T{i % count}" for i in range(5 * count)}
        index = SwiftModuleIndex({"packages": {".": {"name": "p", "products": {}, "targets": targets}},
                                  "files": files})
        return sum(len(index.tested_by(path)) for path in files)

    small, found = _best(lambda: tested(200))
    assert found == 1000
    large, found = _best(lambda: tested(800))
    assert found == 4000
    _ratio(small, large, "tested_by")


def _module_entries(count):
    """count files of one module, each declaring T<i> and referencing T<i+1>, T<i+2> and a common Shared"""
    model = {"packages": {".": {"name": "p", "products": {}, "targets": {
        "M": {"kind": "target", "path": "Sources/M", "dependencies": [], "test": False, "exported": []}}}},
        "files": {f"Sources/M/F{i}.swift": "./M" for i in range(count)}}
    model["files"]["Sources/M/Shared.swift"] = "./M"
    entries = [{"path": f"Sources/M/F{i}.swift", "top_level_types": [[f"T{i}", "internal"]],
                "referenced_names": [f"T{(i + 1) % count}", f"T{(i + 2) % count}", "Shared", "String", "Int"],
                "qualified_references": [["Foundation", "Date"], [f"T{i}", "Kind"]], "imports": ["Foundation"]}
               for i in range(count)]
    entries.append({"path": "Sources/M/Shared.swift", "top_level_types": [["Shared", "public"]],
                    "referenced_names": [], "imports": []})
    return model, entries


def test_thousands_of_files_for_the_implicit_links():
    """Mutant: test the module's declared types against each file's names by scanning every declared type (types
    times files)"""
    from headrace.swift_packages import SwiftModuleIndex

    def links(count):
        model, entries = _module_entries(count)
        index = SwiftModuleIndex(model, entries)
        return sum(len(index.implicit_targets(entry["path"])) for entry in entries)

    small, found = _best(lambda: links(1500))
    assert found == 1500 * 3
    large, found = _best(lambda: links(6000))
    assert found == 6000 * 3
    _ratio(small, large, "implicit links")


def test_one_name_declared_by_many_files():
    """A name many files declare (#if branches, or a clash) links each referencing file to all of them: the links of
    one referencing file are linear in the declaring files"""
    from headrace.swift_packages import SwiftModuleIndex

    def links(count):
        model = {"packages": {}, "files": {f"App/F{i}.swift": "App/" for i in range(count)}}
        entries = [{"path": f"App/F{i}.swift", "top_level_types": [["Clash", "internal"]], "referenced_names": []}
                   for i in range(count)]
        entries.append({"path": "App/User.swift", "top_level_types": [], "referenced_names": ["Clash"]})
        model["files"]["App/User.swift"] = "App/"
        return len(SwiftModuleIndex(model, entries).implicit_targets("App/User.swift"))

    small, found = _best(lambda: links(5000))
    assert found == 5000
    large, found = _best(lambda: links(20000))
    _ratio(small, large, "one name in many files")


def _reexport_model(count, shape):
    """count targets T<i>, each with one file declaring X<i>: a cycle of @_exported imports (each file re-exports and
    references the next target), a chain of them (T<i> re-exports T<i+1>; T0's importers reach every X), or an
    umbrella U re-exporting all of them, imported by count files of App that each reference one X"""
    targets = {f"T{i}": {"kind": "target", "path": f"Sources/T{i}", "test": False, "dependencies": [], "exported": []}
               for i in range(count)}
    files = {f"Sources/T{i}/a.swift": f"./T{i}" for i in range(count)}
    entries = []
    for i in range(count):
        exported = [f"exported:T{(i + 1) % count}"] if shape == "cycle" or (shape == "chain" and i + 1 < count) else []
        entries.append({"path": f"Sources/T{i}/a.swift", "imports": exported, "top_level_types": [[f"X{i}", "public"]],
                        "referenced_names": [f"X{(i + 1) % count}"] if shape == "cycle" else []})
    if shape == "umbrella":
        targets["U"] = {"kind": "target", "path": "Sources/U", "test": False,
                        "dependencies": [f"T{i}" for i in range(count)], "exported": []}
        files["Sources/U/u.swift"] = "./U"
        entries.append({"path": "Sources/U/u.swift", "imports": [f"exported:T{i}" for i in range(count)],
                        "top_level_types": [], "referenced_names": []})
    if shape in ("umbrella", "chain"):
        targets["App"] = {"kind": "target", "path": "Sources/App", "test": False,
                          "dependencies": ["U" if shape == "umbrella" else "T0"], "exported": []}
        for j in range(count):
            path = f"Sources/App/f{j}.swift"
            files[path] = "./App"
            entries.append({"path": path, "imports": ["U" if shape == "umbrella" else "T0"], "top_level_types": [],
                            "referenced_names": [f"X{j}"]})
    return {"packages": {".": {"name": "p", "products": {}, "targets": targets}}, "files": files}, entries


def _shared_name_model(count):
    """count targets F<i>, each with one file declaring the same public X and re-exporting Core (which declares
    CoreT), and count targets A<i>, each with one file importing F<i> and referencing X and CoreT: two links each"""
    targets = {"Core": {"kind": "target", "path": "Sources/Core", "test": False, "dependencies": [], "exported": []}}
    files = {"Sources/Core/c.swift": "./Core"}
    entries = [{"path": "Sources/Core/c.swift", "imports": [], "top_level_types": [["CoreT", "public"]],
                "referenced_names": []}]
    for i in range(count):
        targets[f"F{i}"] = {"kind": "target", "path": f"Sources/F{i}", "test": False, "dependencies": ["Core"],
                            "exported": []}
        files[f"Sources/F{i}/a.swift"] = f"./F{i}"
        entries.append({"path": f"Sources/F{i}/a.swift", "imports": ["exported:Core"],
                        "top_level_types": [["X", "public"]], "referenced_names": []})
        targets[f"A{i}"] = {"kind": "target", "path": f"Sources/A{i}", "test": False, "dependencies": [f"F{i}"],
                            "exported": []}
        files[f"Sources/A{i}/m.swift"] = f"./A{i}"
        entries.append({"path": f"Sources/A{i}/m.swift", "imports": [f"F{i}"], "top_level_types": [],
                        "referenced_names": ["X", "CoreT"]})
    return {"packages": {".": {"name": "p", "products": {}, "targets": targets}}, "files": files}, entries


def _with_members(built):
    """Follow-up items 12 and 16: the same model and entries, each type also declared as a public free function of its
    lower-case name, each referenced name also called bare, so every type link gains a function link"""
    model, entries = built
    for entry in entries:
        entry["declared_members"] = [[name.lower(), "public", "func"] for name, _ in entry.get("top_level_types") or ()]
        entry["function_calls"] = [name.lower() for name in entry.get("referenced_names") or ()]
    return model, entries


def test_links_through_re_exports_are_linear():
    """R2R-3 (Addendum 7): an import reaches the types of the modules it re-exports through one lookup per referenced
    name, the declarations precomputed once per index, so a cycle of @_exported imports, a chain of them and an
    umbrella re-exporting n modules imported by n files cost linear time, and so do the free-function links of
    follow-up item 12 (mutant: every module of the closure looked up per import, closure size times
    importers)"""
    from headrace.swift_packages import SwiftModuleIndex

    def links(count, shape, members):
        model, entries = _reexport_model(count, shape)
        if members:
            model, entries = _with_members((model, entries))
        index = SwiftModuleIndex(model, entries)
        return sum(len(index.links(entry["path"])) for entry in entries)

    for members, per in ((False, 1), (True, 2)):
        for shape, base in (("cycle", 500), ("chain", 500), ("umbrella", 500)):
            small, found = _best(lambda: links(base, shape, members))
            assert found == per * base, shape
            large, found = _best(lambda: links(4 * base, shape, members))
            assert found == per * 4 * base, shape
            _ratio(small, large, f"links through an @_exported {shape}")


def test_links_through_re_exports_when_many_modules_declare_one_name():
    """R3-2: an import through re-exports looks a referenced name up only among the modules of its closure (or the
    declarers of the name, whichever is fewer), so n modules declaring the same name, each re-exporting one shared
    module and imported by one file, cost linear time (mutant: every declarer of the name tried per import, the
    declarers times the importers); the free-function links of follow-up item 12 likewise
    """
    from headrace.swift_packages import SwiftModuleIndex

    def links(count, members):
        model, entries = _shared_name_model(count)
        if members:
            model, entries = _with_members((model, entries))
        index = SwiftModuleIndex(model, entries)
        return sum(len(index.links(entry["path"])) for entry in entries)

    base = 2000
    for members, per in ((False, 2), (True, 4)):
        small, found = _best(lambda: links(base, members))
        assert found == per * base
        large, found = _best(lambda: links(4 * base, members))
        assert found == per * 4 * base
        _ratio(small, large, "links through @_exported imports when many modules declare one name")
