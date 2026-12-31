"""One resolution context per project: sync.ResolutionContext holds what the imports of a project resolve through (the
Go modules and the package index of its Java and Kotlin files), is built from the scan results, and is what the import
resolver, the layer check, cycle detection, the dependency graph and the graph.json export are given instead of the
Go modules alone."""
from pathlib import Path

from headrace import Headrace
from headrace.sync import ImportResolver, JvmPackageIndex, ResolutionContext

GO_MOD = "module example.com/m\n\ngo 1.22\n"

GO_PROJECT = {
    "go.mod": GO_MOD,
    "a/a.go": "package a\n\nimport \"example.com/m/b\"\n",
    "b/b.go": "package b\n",
    "b/c.go": "package b\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def test_an_empty_context_resolves_nothing_of_go_or_jvm():
    context = ResolutionContext()
    assert context.go_modules == {}
    assert isinstance(context.jvm_packages, JvmPackageIndex)
    assert context.jvm_packages.packages == {}


def test_the_context_of_scan_results_holds_their_go_modules(tmp_path):
    guard = Headrace(str(_write(tmp_path, GO_PROJECT)), language="go")
    context = ResolutionContext.from_project_map(guard.project_map, guard.project_path)
    assert context.go_modules == {"": "example.com/m"}


def test_scan_results_without_go_modules_are_completed_from_the_go_mod_files(tmp_path):
    guard = Headrace(str(_write(tmp_path, GO_PROJECT)), language="go")
    project_map = {k: v for k, v in guard.project_map.items() if k != "go_modules"}
    assert ResolutionContext.from_project_map(project_map, guard.project_path).go_modules == {"": "example.com/m"}
    assert ResolutionContext.from_project_map(project_map).go_modules == {}


def test_the_import_resolver_takes_a_context():
    files = ["a/a.go", "b/b.go", "b/c.go", "b/b_test.go"]
    resolver = ImportResolver(files, context=ResolutionContext(go_modules={"": "example.com/m"}))
    assert resolver.resolve_targets("a/a.go", "example.com/m/b") == ["b/b.go", "b/c.go"]
    assert resolver.resolve("a/a.go", "example.com/m/b") == "b/b.go"
    assert resolver.go_modules == {"": "example.com/m"}


def test_go_modules_alone_still_make_a_context():
    resolver = ImportResolver(["a/a.go", "b/b.go"], go_modules={"": "example.com/m"})
    assert resolver.context.go_modules == {"": "example.com/m"}
    assert resolver.resolve_targets("a/a.go", "example.com/m/b") == ["b/b.go"]
