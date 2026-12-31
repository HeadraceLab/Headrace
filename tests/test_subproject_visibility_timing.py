"""Visibility and warm-access timing of the declared links between sub-projects (design test 42, sections 6 and 9):
the visibility closures are computed once per go.work, per package of PHP path repositories and per Swift package,
so resolving one import per module of a workspace of n modules, or per package of a monorepo of n packages, takes
linear time; and the manifest signature of a one-language repository, read on every warm access of the scan
results, takes linear time in its files; and the sub-project summary of a scan builds the roots of each family once,
so it takes linear time in the files and the roots (review M2). Four times the input in at most eight times the time, the fastest of five
runs, the baseline counted as at least 100 milliseconds."""
import json
from pathlib import Path

from headrace import Headrace
from headrace.go_modules import find_go_links, find_go_modules, go_package_dir
from headrace.php_packages import PhpPackageIndex, build_package_model, parse_manifest
from headrace.swift_packages import SwiftModuleIndex
from headrace.subprojects import subprojects_summary
from _timing import fastest_and_result as _best


def _linear(make, run, check, what: str, base: int, large_count: int = 0) -> None:
    """Time run on make(base) and make(large_count) (by default four times base), which must be four times the
    input"""
    large_count = large_count or 4 * base
    small_input, large_input = make(base), make(large_count)
    small, found = _best(lambda: run(small_input))
    check(found, base)
    large, found = _best(lambda: run(large_input))
    check(found, large_count)
    assert large <= 8 * max(small, 0.1), f"{what}: {large:.3f}s for four times the input, {small:.3f}s"


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def test_go_workspace_resolution_is_linear_in_the_modules(tmp_path):
    def make(count):
        root = tmp_path / f"go{count}"
        files = {"go.work": "go 1.22\n\nuse (\n" + "".join(f"\t./m{i}\n" for i in range(count)) + ")\n"}
        for i in range(count):
            files[f"m{i}/go.mod"] = f"module example.com/m{i}\n"
            files[f"m{i}/p/p.go"] = "package p\n"
        _write(root, files)
        paths = [f"m{i}/p/p.go" for i in range(count)]
        return root, paths, find_go_modules(root, paths)

    def run(made):
        root, paths, modules = made
        links = find_go_links(root, modules, paths)
        count = len(paths)
        return [go_package_dir(f"example.com/m{(i + 1) % count}/p", modules, paths[i], links) for i in range(count)]

    def check(found, count):
        assert found == [f"m{(i + 1) % count}/p" for i in range(count)]

    _linear(make, run, check, "go.work resolution", 800)


def test_php_monorepo_resolution_is_linear_in_the_packages():
    # the root maps the namespace (one prefix, as a Symfony-style monorepo does) and declares every package as a path
    # repository; each file imports a class of the next package and a missing one of its namespace
    def make(count):
        manifests = {"": parse_manifest(json.dumps({"name": "r/root", "autoload": {"psr-4": {"P\\": "packages/"}},
                                                    "repositories": [{"type": "path", "url": "packages/*"}]}))}
        entries = []
        for i in range(count):
            manifests[f"packages/p{i}"] = parse_manifest(json.dumps({"name": f"r/p{i}"}))
            entries.append({"path": f"packages/p{i}/C.php", "namespace": f"P\\p{i}", "classes": ["C"]})
        return build_package_model(manifests), entries

    def run(made):
        model, entries = made
        index = PhpPackageIndex(model, entries)
        count = len(entries)
        return [(index.targets(f"P\\p{(i + 1) % count}\\C", entries[i]["path"]),
                 index.resolve(f"P\\p{(i + 1) % count}\\Missing", entries[i]["path"])) for i in range(count)]

    def check(found, count):
        assert found == [([f"packages/p{(i + 1) % count}/C.php"], (True, [])) for i in range(count)]

    _linear(make, run, check, "PHP path repositories", 1000)


def test_swift_local_dependency_resolution_is_linear_in_the_packages():
    def make(count):
        packages = {"Core": {"name": "Core", "products": {"Core": ["Core"]},
                             "targets": {"Core": {"kind": "target", "path": "Core/Sources/Core", "dependencies": [],
                                                  "test": False, "exported": []}}}}
        files = {"Core/Sources/Core/c.swift": "Core/Core"}
        for i in range(count):
            packages[f"P{i}"] = {"name": f"P{i}", "products": {}, "local_dependencies": ["Core"],
                                 "targets": {f"T{i}": {"kind": "target", "path": f"P{i}/Sources/T{i}",
                                                       "dependencies": ["product:Core/Core"], "test": False,
                                                       "exported": []}}}
            files[f"P{i}/Sources/T{i}/t.swift"] = f"P{i}/T{i}"
        return {"packages": packages, "files": files}

    def run(model):
        index = SwiftModuleIndex(model)
        paths = sorted(path for path in model["files"] if path.startswith("P"))
        return [("Core/Core" in index.visible(path), index.is_external("Core", path)) for path in paths]

    def check(found, count):
        assert found == [(True, False)] * count

    _linear(make, run, check, "Swift local dependencies", 300)


def test_the_manifest_signature_of_a_php_repository_is_linear_in_its_files(tmp_path):
    def make(count):
        root = tmp_path / f"php{count}"
        files = {"composer.json": json.dumps({"name": "a/b", "autoload": {"psr-4": {"App\\": "src/"}}})}
        files.update({f"src/D{i}/C{i}.php": f"<?php\nnamespace App\\D{i};\n\nclass C{i} {{}}\n" for i in range(count)})
        _write(root, files)
        guard = Headrace(str(root), language="php")
        guard.project_map
        return guard

    def run(guard):
        return [guard.project_map is guard.project_map for _ in range(20)]

    def check(found, count):
        assert all(found)

    _linear(make, run, check, "warm access", 400)


def _module_map(count):
    """A Python root with count Go modules m/mNNNNN, one .go file each, and as many C++ sub-project roots with one
    file each (the review's 10,000-go.mod layout, M2)"""
    files = [{"path": "app/a.py"}]
    files += [{"path": f"m/m{i:05d}/x.go"} for i in range(count)]
    files += [{"path": f"c/c{i:05d}/x.cc"} for i in range(count)]
    return {"files": files, "go_modules": {f"m/m{i:05d}": f"example.com/m{i}" for i in range(count)},
            "cpp_projects": {"include_roots": ["."], "databases": {},
                             "roots": [{"root": f"c/c{i:05d}", "manifest": f"c/c{i:05d}/CMakeLists.txt",
                                        "kind": "project"} for i in range(count)]}}


def test_the_sub_project_summary_is_linear_in_the_files_and_roots(tmp_path):
    # the root sets of each family are built once per scan, not once per file (review M2)
    def run(project_map):
        return subprojects_summary(project_map, tmp_path)

    def check(found, count):
        assert len(found["roots"]["go"]) == count and len(found["roots"]["cpp"]) == count
        assert found["loose"] == {}

    _linear(_module_map, run, check, "sub-project summary", 1000)


def _php_path_repositories(count: int, url) -> tuple:
    """A root mapping the namespace P to p/ (one prefix) and count packages p/pNNNNN, each with one class and the path
    repository url(i) names; the model (build_package_model, not timed) and the scan entries"""
    manifests = {"": parse_manifest(json.dumps({"name": "r/root", "autoload": {"psr-4": {"P\\": "p/"}}}))}
    entries = []
    for i in range(count):
        manifests[f"p/p{i:05d}"] = parse_manifest(json.dumps({"name": f"v/p{i:05d}",
                                                              "repositories": [{"type": "path", "url": url(i)}]}))
        entries.append({"path": f"p/p{i:05d}/A.php", "namespace": f"P\\p{i:05d}", "classes": ["A"]})
    return build_package_model(manifests), entries


def _resolve_halfway(made) -> list:
    """Each package's file resolves a class of the package halfway round, and a missing one of its namespace"""
    model, entries = made
    index = PhpPackageIndex(model, entries)
    count = len(entries)
    return [(index.targets(f"P\\p{(i + count // 2) % count:05d}\\A", entries[i]["path"]),
             index.resolve(f"P\\p{(i + count // 2) % count:05d}\\Missing", entries[i]["path"])) for i in range(count)]


def _check_halfway(found, count) -> None:
    assert found == [([f"p/p{(i + count // 2) % count:05d}/A.php"], (True, [])) for i in range(count)]


def test_php_path_repository_closures_are_computed_once_per_component():
    # a ring: each package names the next one, so every package reaches every other through one component; the
    # closure is computed once for the component, not once per package (review M1, design section 6)
    def make(count):
        return _php_path_repositories(count, lambda i: f"../p{(i + 1) % count:05d}")

    _linear(make, _resolve_halfway, _check_halfway, "PHP path-repository ring", 1000)


def test_php_path_repository_fan_out_is_linear_in_the_packages_and_links():
    # the review's fan-out: every package names every sibling ("../*"), so the links grow with the square of the
    # packages and twice the packages is four times the input
    def make(count):
        return _php_path_repositories(count, lambda i: "../*")

    _linear(make, _resolve_halfway, _check_halfway, "PHP path-repository fan-out", 500, large_count=1000)


def test_the_php_package_model_reads_literal_path_repositories_in_linear_time():
    # a path repository without a wildcard names one directory, looked up rather than matched against every package
    def make(count):
        return {"": parse_manifest(json.dumps({"name": "r/root"})),
                **{f"p/p{i:05d}": parse_manifest(json.dumps({
                    "name": f"v/p{i:05d}", "repositories": [{"type": "path", "url": f"../p{(i + 1) % count:05d}"}]}))
                   for i in range(count)}}

    def check(found, count):
        assert [found["packages"][f"p/p{i:05d}"]["path_repositories"] for i in range(count)] == \
            [[f"p/p{(i + 1) % count:05d}"] for i in range(count)]

    _linear(make, build_package_model, check, "PHP literal path repositories", 1000)


def test_the_php_package_model_reads_a_wildcard_path_repository_per_package_in_linear_time():
    # follow-up item 29 (review L2): every package names the shared packages with a url whose wildcard sits in its
    # last component ("../../shared/*"); the url is matched against the packages directly below its parent, not
    # against every package of its depth
    def make(count):
        return {"": parse_manifest(json.dumps({"name": "r/root"})),
                **{f"shared/s{j}": parse_manifest(json.dumps({"name": f"v/s{j}"})) for j in range(3)},
                **{f"p/p{i:05d}": parse_manifest(json.dumps({
                    "name": f"v/p{i:05d}", "repositories": [{"type": "path", "url": "../../shared/*"}]}))
                   for i in range(count)}}

    def check(found, count):
        assert [found["packages"][f"p/p{i:05d}"]["path_repositories"] for i in range(count)] == \
            [["shared/s0", "shared/s1", "shared/s2"]] * count

    _linear(make, build_package_model, check, "PHP wildcard path repositories", 1000)


def test_php_class_resolution_is_linear_in_the_psr4_prefixes():
    # follow-up item 36: a package of thousands of PSR-4 prefixes, one per namespace; each file imports a class of the
    # next namespace, a missing one of its namespace, and a missing one of a namespace no file declares whose
    # directory holds a file: only the prefixes the name starts with are tried, not every prefix per import
    def make(count):
        manifest = {"name": "r/root", "autoload": {"psr-4": {f"N{i:05d}\\": f"src/n{i:05d}/" for i in range(count)}}}
        entries = []
        for i in range(count):
            entries.append({"path": f"src/n{i:05d}/C.php", "namespace": f"N{i:05d}", "classes": ["C"]})
            entries.append({"path": f"src/n{i:05d}/Loose/f.php", "namespace": ""})
        return build_package_model({"": parse_manifest(json.dumps(manifest))}), entries

    def run(made):
        model, entries = made
        index = PhpPackageIndex(model, entries)
        count = len(entries) // 2
        return [(index.targets(f"N{(i + 1) % count:05d}\\C", entries[2 * i]["path"]),
                 index.resolve(f"N{(i + 1) % count:05d}\\Missing", entries[2 * i]["path"]),
                 index.resolve(f"N{(i + 1) % count:05d}\\Loose\\Missing", entries[2 * i]["path"]),
                 index.resolve(f"N{(i + 1) % count:05d}\\Nowhere\\Missing", entries[2 * i]["path"]))
                for i in range(count)]

    def check(found, count):
        assert found == [([f"src/n{(i + 1) % count:05d}/C.php"], (True, []), (True, []), (False, []))
                         for i in range(count)]

    _linear(make, run, check, "PHP PSR-4 prefixes", 1000)
