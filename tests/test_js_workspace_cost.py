"""The cost of the workspace rule (design of the JS/TS workspaces, section 5 "constant-time lookup" and section 6
"Cost"): the paths an import may name are built once per package and subpath, and four times the packages and files
cost at most eight times the time for the model, the index and the file edges together (the recipe of
tests/_timing.py)."""
from headrace import Headrace
from headrace.js_workspaces import JsWorkspaceIndex, js_workspace_model

from _timing import in_turn
from _js_workspace_projects import chain, write_project


def test_the_paths_of_an_import_are_built_once_per_package_and_subpath(monkeypatch):
    index = JsWorkspaceIndex({"roots": {"": {"manifest": "package.json", "globs": ["packages/*"]}},
                              "packages": {"packages/ui": {"name": "ui", "root": "", "entries": [], "exports": {}}}})
    calls = []
    original = JsWorkspaceIndex._package_bases
    monkeypatch.setattr(JsWorkspaceIndex, "_package_bases",
                        lambda self, directory, subpath: calls.append((directory, subpath)) or original(
                            self, directory, subpath))
    for importer in ("apps/a.ts", "apps/b.ts", "packages/ui/x.ts", "apps/a.ts"):
        assert index.bases("ui", importer) == ["packages/ui/src/index", "packages/ui/index"]
        assert index.bases("ui/sub", importer) == ["packages/ui/sub", "packages/ui/src/sub"]
    assert calls == [("packages/ui", ""), ("packages/ui", "sub")]


def test_an_index_without_packages_answers_before_it_reads_the_import():
    index = JsWorkspaceIndex()
    assert index.package_of(None, None) is None and index.bases("ui", "apps/a.ts") is None


def test_four_times_the_packages_cost_at_most_eight_times_the_time(tmp_path):
    guards = []
    for name, packages in (("small", 10), ("large", 40)):
        root = write_project(chain(packages, 10), tmp_path / name)
        guard = Headrace(str(root))
        guards.append((root, guard, guard.project_map))

    def run(root, guard, scan):
        paths = [entry["path"] for entry in scan["files"]]
        assert len(js_workspace_model(root, paths)["packages"]) * 11 == len(paths)
        assert len(guard._checker.file_import_edges(scan)) >= len(paths) - 11
    small_time, large_time = in_turn(lambda: run(*guards[0]), lambda: run(*guards[1]))
    assert large_time < 8 * max(small_time, 0.1)
