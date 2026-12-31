"""The shared header of the Swift duplicate-detection tests: the manifest, the stub module index that records
the calls to sees and compile_together, its fixture, the model and the scan and check helpers (split
out of tests/test_swift_duplication.py, whose docstring describes the rules;
tests/test_swift_duplication_modules.py uses them too)."""
import copy
import os
import time

import pytest

from headrace import swift_packages
from headrace.checkers.duplication import DuplicationChecker
from headrace.scanner import ProjectScanner
from headrace.swift_packages import SwiftModuleIndex

MANIFEST = "// swift-tools-version:5.9\nimport PackageDescription\nlet package = Package(name: \"App\")\n"


class _StubIndex(SwiftModuleIndex):
    """The module index (cluster B), with every call to sees and compile_together recorded"""
    calls: list = []

    def sees(self, a, b):
        type(self).calls.append(("sees", a, b))
        return super().sees(a, b)

    def compile_together(self, a, b):
        type(self).calls.append(("compile_together", a, b))
        return super().compile_together(a, b)


@pytest.fixture
def stub_index(monkeypatch):
    _StubIndex.calls = []
    monkeypatch.setattr(swift_packages, "SwiftModuleIndex", _StubIndex)
    return _StubIndex


def _target(path, dependencies=(), test=False):
    return {"kind": "testTarget" if test else "target", "path": path, "dependencies": list(dependencies),
            "test": test, "exported": []}


# Two packages: the root package App (targets Core, App depending on Core, Other, and the test target AppTests), and
# Vendor/Lib (target Lib, in the product Lib)
MODEL = {
    "packages": {
        ".": {"name": "App", "products": {}, "targets": {
            "Core": _target("Sources/Core"),
            "App": _target("Sources/App", ["Core"]),
            "Other": _target("Sources/Other"),
            "AppTests": _target("Tests/AppTests", ["App"], test=True),
        }},
        "Vendor/Lib": {"name": "Lib", "products": {"Lib": ["Lib"]}, "targets": {"Lib": _target("Sources/Lib")}},
    },
    "files": {},
}


def _model(files):
    model = {"packages": copy.deepcopy(MODEL["packages"]), "files": {}}
    for path in files:
        if path.startswith("Vendor/Lib/"):
            model["files"][path] = "Vendor/Lib/Lib"
        elif path.startswith("Sources/") or path.startswith("Tests/"):
            model["files"][path] = "./" + path.split("/")[1]
    return model


def _write(tmp_path, files, rules=""):
    root = tmp_path / "proj"
    root.mkdir(parents=True, exist_ok=True)
    (root / "Package.swift").write_text(MANIFEST, encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(rules + "test_presence:\n  enabled: false\n", encoding="utf-8")
    past = time.time() - 3600
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (past, past))
    return root


def _scan(tmp_path, files, model=True):
    """The scan results of the files, with the module model of _model (or none)"""
    root = _write(tmp_path, files)
    project_map = ProjectScanner(root, "swift", gitignore=None).scan()
    if model:
        project_map["swift_packages"] = _model(files)
    return project_map


def _dups(violations):
    return [(v.line, v.message) for v in violations if v.type == "duplication"]


def _check(project_map, files, rel, config=None):
    return _dups(DuplicationChecker("swift", config).check(files[rel], project_map, current_file=rel))


def _class(name, others):
    return f"class name '{name}' is already defined in other files: {others}"


def _both(guard, rel):
    code = (guard.project_path / rel).read_text(encoding="utf-8")
    return [_dups(guard.check_file(rel).violations), _dups(guard.check_new_code(rel, code).violations)]
