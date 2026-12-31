"""The Go wiring of the checks (design item 24, cluster C2, section 6 "Go wiring", H2 and M3).

- DependencyChecker._context builds every index through sync.RESOLUTION_INDEXES, so the Go modules come once, through
  GO_INDEX, and the separate go_modules= keyword is gone; the scan's manifest signature asks RESOLUTION_INDEXES too,
  so an edit of a go.mod alone rebuilds the scan results;
- the Go checks pass importer= and links= to go_modules.go_package_dir and is_go_external, so a sibling module the
  importer does not see through go.work or a local replace is external;
- the Go fallback for scan results without go_modules reads the go.mod files on the ancestor chain of every Go file,
  for the checker of any language of the set.

Design test 34.
"""
import os
from pathlib import Path

from headrace import Headrace
from headrace import sync
from headrace.resolution import FamilyIndex

SIBLINGS = {
    "a/go.mod": "module example.com/a\n",
    "a/x/x.go": 'package x\n\nimport "example.com/b/y"\n\nvar _ = y.Y\n',
    "b/go.mod": "module example.com/b\n",
    "b/y/y.go": "package y\n\nconst Y = 1\n",
}
RULES = """layers:
  - name: a
    pattern: "a/**"
    forbidden_dependencies: [b]
  - name: b
    pattern: "b/**"
test_presence:
  enabled: false
"""


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _guard(root: Path, files: dict, **kwargs) -> Headrace:
    return Headrace(str(_write(root, dict(files, **{".headrace/rules.yaml": RULES}))), **kwargs)


def test_the_go_modules_come_once_through_the_resolution_indexes(tmp_path, monkeypatch):
    calls = []
    real = sync.RESOLUTION_INDEXES["go"]

    def of_scan(project_map, files, given):
        calls.append(given is not None)
        return real.of_scan(project_map, files, given)

    monkeypatch.setitem(sync.RESOLUTION_INDEXES, "go",
                        FamilyIndex(real.field, real.manifests, real.of_project, of_scan, real.signature))
    guard = _guard(tmp_path, dict(SIBLINGS, **{"go.work": "go 1.21\n\nuse (\n\t./a\n\t./b\n)\n"}))
    assert guard.dep_checker.layer_of_import("a/x/x.go", "example.com/b/y", guard.project_map) == "b"
    assert calls == [True]


def test_a_sibling_module_without_a_declared_link_is_external(tmp_path):
    guard = _guard(tmp_path, SIBLINGS)
    assert guard.project_map["go_links"] == {"workspaces": {}, "replaces": {}}
    assert guard.dep_checker.layer_of_import("a/x/x.go", "example.com/b/y", guard.project_map) == "unknown"
    assert [v for v in guard.check_file("a/x/x.go").violations if v.type == "dependency"] == []


def test_a_local_replace_links_the_sibling(tmp_path):
    files = dict(SIBLINGS, **{"a/go.mod": "module example.com/a\n\nreplace example.com/b => ../b\n"})
    guard = _guard(tmp_path, files)
    assert guard.dep_checker.layer_of_import("a/x/x.go", "example.com/b/y", guard.project_map) == "b"
    assert [v.message for v in guard.check_file("a/x/x.go").violations if v.type == "dependency"] == [
        "dependency from the 'a' layer on the 'b' layer is forbidden (example.com/b/y)"]


def test_an_unseen_sibling_counts_as_an_external_package(tmp_path):
    rules = RULES + "forbidden_packages: [example.com/b]\n"
    root = _write(tmp_path, dict(SIBLINGS, **{".headrace/rules.yaml": rules}))
    guard = Headrace(str(root))
    found = guard.dep_checker.forbidden_package("a/x/x.go", "example.com/b/y", guard.project_map)
    assert found is not None and "example.com/b" in found.message


def test_an_edit_of_a_go_mod_alone_rebuilds_the_scan_results(tmp_path):
    guard = _guard(tmp_path, SIBLINGS)
    assert guard.project_map["go_links"]["replaces"] == {}
    go_mod = tmp_path / "a" / "go.mod"
    go_mod.write_text("module example.com/a\n\nreplace example.com/b => ../b\n", encoding="utf-8")
    later = os.stat(go_mod).st_mtime_ns + 5_000_000_000
    os.utime(go_mod, ns=(later, later))
    assert guard.project_map["go_links"]["replaces"] == {"a": {"example.com/b": "b"}}


NESTED = {
    "package.json": "{}\n", "tsconfig.json": "{}\n", "web/a.ts": "export const a = 1\n",
    "svc/go.mod": "module example.com/svc\n",
    "svc/api/api.go": 'package api\n\nimport "example.com/svc/db"\n\nvar _ = db.D\n',
    "svc/db/db.go": "package db\n\nconst D = 1\n",
}
NESTED_RULES = """layers:
  - name: api
    pattern: "svc/api/**"
  - name: db
    pattern: "svc/db/**"
"""


def test_the_go_fallback_reads_a_nested_module_for_any_checker_of_the_set(tmp_path):
    root = _write(tmp_path, dict(NESTED, **{".headrace/rules.yaml": NESTED_RULES}))
    guard = Headrace(str(root))
    assert guard.languages == ("typescript", "go")
    # Scan results without go_modules: the fallback reads the go.mod files from disk
    bare = {"files": [{"path": "svc/api/api.go"}, {"path": "svc/db/db.go"}], "imports": {}}
    assert guard.dep_checker.layer_of_import("svc/api/api.go", "example.com/svc/db", bare) == "db"
    go = guard.checker_for("svc/api/api.go")
    assert go.language == "go"
    assert go.layer_of_import("svc/api/api.go", "example.com/svc/db", bare) == "db"
