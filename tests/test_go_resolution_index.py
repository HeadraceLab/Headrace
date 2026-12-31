"""The Go index of the resolution context (design test 43, section 6 "Go wiring", H2 and M3).

- sync.GO_INDEX is a FamilyIndex of the field go_modules; RESOLUTION_INDEXES is FAMILY_INDEXES plus the manifest
  indexes ("go", and "js" for the JS/TS workspaces), and FAMILY_INDEXES itself has no Go entry (the disk-index paths
  and today's callers that pass go_modules= keep working);
- ResolutionContext.from_project_map builds every field through RESOLUTION_INDEXES (go_modules once) and fills the new
  go_links field from the scan results' go_links, else from the go.mod and go.work files on disk; without either it
  stays None and the resolver keeps today's global rule;
- ImportResolver passes the importer and the links to go_package_dir, so the declared links reach resolution.
"""
from pathlib import Path

from headrace import Headrace
from headrace.checkers.dependency import DependencyChecker
from headrace.resolution import JS_INDEX, MANIFEST_INDEXES
from headrace.sync import FAMILY_INDEXES, GO_INDEX, RESOLUTION_INDEXES, ImportResolver, ResolutionContext

EMPTY_LINKS = {"workspaces": {}, "replaces": {}}

SIBLINGS = {
    "a/go.mod": "module example.com/a\n",
    "a/x/x.go": 'package x\n\nimport "example.com/b/y"\n\nvar _ = y.Y\n',
    "b/go.mod": "module example.com/b\n",
    "b/y/y.go": "package y\n\nconst Y = 1\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _map(paths, **extra):
    return dict({"files": [{"path": path} for path in paths], "imports": {}}, **extra)


def test_the_go_index_is_a_separate_table():
    assert GO_INDEX.field == "go_modules" and set(GO_INDEX.manifests) == {"go.mod", "go.work"}
    assert "go" not in FAMILY_INDEXES
    assert MANIFEST_INDEXES == {"go": GO_INDEX, "js": JS_INDEX}
    assert RESOLUTION_INDEXES == {**FAMILY_INDEXES, **MANIFEST_INDEXES}
    assert list(RESOLUTION_INDEXES)[:-2] == list(FAMILY_INDEXES)


def test_from_project_map_supplies_the_go_modules_once_and_fills_the_links_from_the_scan_results():
    links = {"workspaces": {"": ["a", "b"]}, "replaces": {}}
    context = ResolutionContext.from_project_map(_map(["a/x/x.go"], go_modules={"a": "example.com/a"},
                                                      go_links=links))
    assert context.go_modules == {"a": "example.com/a"}
    assert context.go_links == links
    # a plain value of its own: the scan results are not shared
    assert context.go_links is not links
    assert ResolutionContext().go_links is None


def test_from_project_map_reads_the_links_from_disk_when_the_scan_results_carry_none(tmp_path):
    root = _write(tmp_path, dict(SIBLINGS, **{"go.work": "use ./a\nuse ./b\n"}))
    context = ResolutionContext.from_project_map(_map(["a/x/x.go", "b/y/y.go"]), root)
    assert context.go_modules == {"a": "example.com/a", "b": "example.com/b"}
    assert context.go_links == {"workspaces": {"": ["a", "b"]}, "replaces": {}}
    # nothing to read: no links, the global rule
    assert ResolutionContext.from_project_map(_map(["a/x/x.go"], go_modules={"a": "example.com/a"})).go_links is None
    assert ResolutionContext.from_project_map(_map(["x.py"]), root).go_links == EMPTY_LINKS


def test_the_links_reach_the_resolver_from_disk(tmp_path):
    root = _write(tmp_path, SIBLINGS)
    paths = ["a/x/x.go", "b/y/y.go"]
    resolver = ImportResolver(paths, context=ResolutionContext.from_project_map(_map(paths), root))
    assert resolver.resolve_targets("a/x/x.go", "example.com/b/y") == []
    _write(tmp_path, {"go.work": "use (\n\t./a\n\t./b\n)\n"})
    resolver = ImportResolver(paths, context=ResolutionContext.from_project_map(_map(paths), root))
    assert resolver.resolve_targets("a/x/x.go", "example.com/b/y") == ["b/y/y.go"]


def test_the_links_reach_the_resolver_from_the_scan_results():
    paths = ["a/x/x.go", "b/y/y.go"]
    modules = {"a": "example.com/a", "b": "example.com/b"}
    for links, expected in ((EMPTY_LINKS, []), ({"workspaces": {"": ["a", "b"]}, "replaces": {}}, ["b/y/y.go"])):
        context = ResolutionContext.from_project_map(_map(paths, go_modules=modules, go_links=links))
        assert ImportResolver(paths, context=context).resolve_targets("a/x/x.go", "example.com/b/y") == expected
    # a context without links (go_modules alone, as today's callers build it) keeps the global rule
    assert ImportResolver(paths, go_modules=modules).resolve_targets("a/x/x.go", "example.com/b/y") == ["b/y/y.go"]


def test_a_go_dependency_check_with_scan_results_does_not_raise(tmp_path):
    root = _write(tmp_path, SIBLINGS)
    guard = Headrace(str(root), language="go")
    project_map = guard.project_map
    layers = [{"name": "a", "pattern": "a/**", "forbidden_dependencies": ["b"]}, {"name": "b", "pattern": "b/**"}]
    checker = DependencyChecker(layers, "go")
    assert isinstance(checker.check("a/x/x.go", SIBLINGS["a/x/x.go"], project_map), list)
    assert isinstance(guard.check_file("a/x/x.go").violations, list)
