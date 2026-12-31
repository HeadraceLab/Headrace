"""Go modules across sub-projects (design test 35, section 6): an import resolves into another module of the
repository only where Go itself declares the link.

- find_go_links reads go.work files (use, replace) and the local replace directives of each go.mod: a replace whose
  target is ./ or ../ inside the repository and names a module directory of the project;
- go_package_dir(import, modules, importer=, links=) takes the longest prefix over every module and the importer's
  replace prefixes; among equal-length matches the importer's own module wins, then a visible one; the match is
  accepted only when it is visible (the importer's own module, the use list of the nearest go.work that lists it,
  its local replace targets), anything else is external;
- without an importer (or without links) the global rule of today applies.
"""
from pathlib import Path

from headrace.go_modules import find_go_links, find_go_modules, go_package_dir, is_go_external


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _project(root: Path, files: dict):
    _write(root, files)
    paths = [rel for rel in files if rel.endswith(".go")]
    modules = find_go_modules(root, paths)
    return modules, find_go_links(root, modules, paths)


SIBLINGS = {
    "a/go.mod": "module example.com/a\n",
    "a/x/x.go": "package x\n",
    "b/go.mod": "module example.com/b\n",
    "b/y/y.go": "package y\n",
}


def test_sibling_modules_without_a_declared_link_are_external(tmp_path):
    modules, links = _project(tmp_path, SIBLINGS)
    assert links == {"workspaces": {}, "replaces": {}}
    assert go_package_dir("example.com/b/y", modules, importer="a/x/x.go", links=links) is None
    assert is_go_external("example.com/b/y", modules, importer="a/x/x.go", links=links)
    # its own module resolves as before
    assert go_package_dir("example.com/a/x", modules, importer="a/x/x.go", links=links) == "a/x"


def test_without_an_importer_the_global_rule_of_today_applies(tmp_path):
    modules, links = _project(tmp_path, SIBLINGS)
    assert go_package_dir("example.com/b/y", modules) == "b/y"
    assert go_package_dir("example.com/b/y", modules, links=links) == "b/y"
    assert go_package_dir("example.com/b/y", modules, importer="a/x/x.go") == "b/y"
    assert not is_go_external("example.com/b/y", modules)


def test_go_work_use_makes_the_listed_modules_visible(tmp_path):
    modules, links = _project(tmp_path, dict(SIBLINGS, **{
        "go.work": "go 1.22\n\nuse (\n\t./a\n\t./b // the second module\n)\n",
        "c/go.mod": "module example.com/c\n", "c/z/z.go": "package z\n"}))
    assert links["workspaces"] == {"": ["a", "b"]}
    assert go_package_dir("example.com/b/y", modules, importer="a/x/x.go", links=links) == "b/y"
    # c is not in the use list: it sees only itself, and nobody sees it
    assert go_package_dir("example.com/a/x", modules, importer="c/z/z.go", links=links) is None
    assert go_package_dir("example.com/c/z", modules, importer="a/x/x.go", links=links) is None


def test_the_nearest_go_work_that_lists_the_module_decides(tmp_path):
    modules, links = _project(tmp_path, dict(SIBLINGS, **{
        "go.work": "go 1.22\nuse ./a\nuse ./b\n",
        "a/go.work": "go 1.22\nuse .\n"}))
    assert links["workspaces"] == {"": ["a", "b"], "a": ["a"]}
    assert go_package_dir("example.com/b/y", modules, importer="a/x/x.go", links=links) is None
    assert go_package_dir("example.com/a/x", modules, importer="b/y/y.go", links=links) == "a/x"


def test_a_local_replace_makes_its_target_visible_under_the_left_hand_path(tmp_path):
    modules, links = _project(tmp_path, dict(SIBLINGS, **{
        "a/go.mod": "module example.com/a\n\nrequire example.com/other v1.0.0\n\n"
                    "replace example.com/other => ../b\n"}))
    assert links["replaces"] == {"a": {"example.com/other": "b"}}
    assert go_package_dir("example.com/other/y", modules, importer="a/x/x.go", links=links) == "b/y"
    # the target's own module path reaches it too, since it is visible
    assert go_package_dir("example.com/b/y", modules, importer="a/x/x.go", links=links) == "b/y"
    # the replace is a's: b does not see a
    assert go_package_dir("example.com/a/x", modules, importer="b/y/y.go", links=links) is None


def test_a_version_replace_and_a_block_replace_are_read(tmp_path):
    modules, links = _project(tmp_path, dict(SIBLINGS, **{
        "a/go.mod": 'module example.com/a\n\nreplace (\n\texample.com/b v1.2.3 => ../b v0.0.0 // pinned\n'
                    '\t"example.com/q" => ./vendor-q\n\tgolang.org/x/text => golang.org/x/text v0.3.0\n)\n'}))
    assert links["replaces"] == {"a": {"example.com/b": "b"}}
    assert go_package_dir("example.com/b/y", modules, importer="a/x/x.go", links=links) == "b/y"


def test_a_replace_leaving_the_repository_or_naming_no_module_is_not_read(tmp_path):
    modules, links = _project(tmp_path, dict(SIBLINGS, **{
        "a/go.mod": "module example.com/a\nreplace example.com/b => ../../b\nreplace example.com/c => ./c\n"
                    "replace example.com/d => /abs/d\n"}))
    assert links["replaces"] == {}
    assert go_package_dir("example.com/b/y", modules, importer="a/x/x.go", links=links) is None


def test_go_work_replace_applies_to_every_module_it_lists(tmp_path):
    modules, links = _project(tmp_path, dict(SIBLINGS, **{
        "go.work": "go 1.22\nuse ./a\nreplace example.com/other v1.0.0 => ./b\n"}))
    assert links["workspaces"] == {"": ["a"]}
    assert links["replaces"] == {"a": {"example.com/other": "b"}}
    assert go_package_dir("example.com/other/y", modules, importer="a/x/x.go", links=links) == "b/y"


def test_a_use_outside_the_repository_or_of_no_module_is_left_out(tmp_path):
    modules, links = _project(tmp_path, dict(SIBLINGS, **{"go.work": "use ../elsewhere\nuse ./a\nuse ./nothing\n"}))
    assert links["workspaces"] == {"": ["a"]}


def test_a_nested_module_not_visible_through_its_parent_is_external(tmp_path):
    # H5: the parent's prefix covers the import, but the longest prefix is the nested module, which is not visible
    files = {"go.mod": "module example.com/m\n", "main.go": "package main\n",
             "api/go.mod": "module example.com/m/api\n", "api/v1/v.go": "package v1\n"}
    modules, links = _project(tmp_path, files)
    assert go_package_dir("example.com/m/api/v1", modules, importer="main.go", links=links) is None
    assert go_package_dir("example.com/m/api/v1", modules) == "api/v1"  # today's global rule
    # with a go.work listing both, it resolves
    modules, links = _project(tmp_path, dict(files, **{"go.work": "use (\n\t.\n\t./api\n)\n"}))
    assert go_package_dir("example.com/m/api/v1", modules, importer="main.go", links=links) == "api/v1"


def test_equal_length_twins_prefer_the_own_module_then_a_visible_one(tmp_path):
    # L6: two directories declare one module path
    modules, links = _project(tmp_path, {
        "one/go.mod": "module example.com/x\n", "one/p/p.go": "package p\n",
        "two/go.mod": "module example.com/x\n", "two/p/p.go": "package p\n",
        "three/go.mod": "module example.com/t\nreplace example.com/x => ../two\n", "three/t.go": "package t\n"})
    assert go_package_dir("example.com/x/p", modules, importer="two/p/p.go", links=links) == "two/p"
    assert go_package_dir("example.com/x/p", modules, importer="one/p/p.go", links=links) == "one/p"
    assert go_package_dir("example.com/x/p", modules, importer="three/t.go", links=links) == "two/p"
    assert go_package_dir("example.com/x/p", modules) == "one/p"  # today: the first in path order


def test_a_loose_importer_outside_every_module_keeps_the_global_rule(tmp_path):
    modules, links = _project(tmp_path, dict(SIBLINGS, **{"tools/gen.go": "package main\n"}))
    assert go_package_dir("example.com/b/y", modules, importer="tools/gen.go", links=links) == "b/y"


def test_a_go_work_replace_wins_over_the_go_mod_replace_of_the_same_prefix(tmp_path):
    # review L4a: go.mod replaces example.com/lib with ./old, the go.work that lists the module with ./new; as in Go,
    # the workspace's replace wins for that prefix
    modules, links = _project(tmp_path, {
        "go.work": "go 1.22\n\nuse (\n\t./app\n)\n\nreplace example.com/lib => ./new\n",
        "app/go.mod": "module example.com/app\n\ngo 1.22\n\nreplace example.com/lib => ../old\n",
        "app/main.go": 'package main\n\nimport "example.com/lib/x"\n\nfunc main() { x.F() }\n',
        "old/go.mod": "module example.com/lib\n", "old/x/x.go": "package x\n\nfunc F() {}\n",
        "new/go.mod": "module example.com/lib\n", "new/x/x.go": "package x\n\nfunc F() {}\n"})
    assert links["replaces"]["app"] == {"example.com/lib": "new"}
    assert go_package_dir("example.com/lib/x", modules, "app/main.go", links) == "new/x"
