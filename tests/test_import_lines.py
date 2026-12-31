"""The line of the import (design-cycle-followups.md, part 3): every reader keeps the line of each import statement, the
scan result carries the table import_lines beside imports (a list parallel to each file's imports), a Python from
import's records keep their statement's line when the build expands them by module, the line is a measure (an edit
that only moves an import costs the write-time step no search), and the dependency_cycle finding carries the line of
the import that makes the cycle's first edge in every family."""
import os
import time

import pytest

from headrace import Headrace
from headrace.scan_cache import _MEASURES

from cycle_projects import BASES, FAMILIES, path, project, source, write

# family -> (the file, its text, the imports it records with their lines, in the order of the scan's imports)
SAMPLES = {
    "python": ("app/alpha.py",
               "import os\n\nfrom . import beta, gamma\nfrom .delta import (\n    thing,\n)\nimport json, sys\n",
               [("os", 1), (".beta", 3), (".gamma", 3), (".delta", 4), ("json", 7), ("sys", 7)]),
    "js": ("src/alpha.js",
           "import x from './beta.js';\nimport {\n  b,\n} from './gamma.js';\n\nconst c = require('./delta.js');\n",
           [("./beta.js", 1), ("./gamma.js", 2), ("./delta.js", 6)]),
    "go": ("alpha/alpha.go",
           'package alpha\n\nimport "fmt"\n\nimport (\n\t"example.com/m/beta"\n\tg "example.com/m/gamma"\n)\n',
           [("fmt", 3), ("example.com/m/beta", 6), ("example.com/m/gamma", 7)]),
    "jvm": ("src/main/java/com/acme/alpha/Alpha.java",
            "package com.acme.alpha;\n\nimport com.acme.beta.Beta;\n\nimport com.acme.gamma.*;\npublic class Alpha {}\n",
            [("com.acme.beta.Beta", 3), ("com.acme.gamma.*", 5)]),
    "rust": ("src/alpha.rs",
             "use crate::beta::Beta;\nuse crate::{\n    gamma::Gamma,\n    delta::Delta,\n};\nmod inner {\n"
             "    use crate::beta::Other;\n}\n",
             [("crate::beta::Beta", 1), ("crate::gamma::Gamma", 2), ("crate::delta::Delta", 2),
              ("crate::beta::Other", 7)]),
    "php": ("src/Alpha.php",
            "<?php\nnamespace App;\n\nuse App\\Beta;\nuse App\\{\n    Gamma,\n    Delta as D\n};\nrequire 'x.php';\n",
            [("App\\Beta", 4), ("App\\Gamma", 5), ("App\\Delta", 5), ("./x.php", 9)]),
    "csharp": ("src/App/Alpha.cs",
               "using System;\n\nusing App.Beta;\nnamespace App.Alpha {\n    using App.Gamma;\n    class A {}\n}\n",
               [("System", 1), ("App.Beta", 3), ("App.Gamma", 5)]),
    "swift": ("Sources/App/Alpha.swift", "import Foundation\n\n@testable import App\nstruct AlphaType {}\n",
              [("Foundation", 1), ("testable:App", 3)]),
    "cpp": ("src/alpha.hpp", '#pragma once\n#include "beta.hpp"\n\n#include <vector>\n',
            [("local:beta.hpp", 2), ("system:vector", 4)]),
    "r": ("analysis/alpha.R",
          'library(dplyr)\n\nsource("analysis/beta.R")\nlibrary(dplyr)\nx <- stats::median(1)\n',
          [("package:dplyr", 1), ("source:analysis/beta.R", 3), ("package:stats::median", 5)]),
}


@pytest.mark.parametrize("family", FAMILIES)
def test_the_scan_result_holds_the_line_of_each_import(tmp_path, family):
    rel, text, expected = SAMPLES[family]
    neighbours = {"app/beta.py": "", "app/gamma.py": ""} if family == "python" else {}  # modules: .beta and .gamma
    root = write(tmp_path / "p", dict(BASES[family][1], **neighbours, **{rel: text}))
    scan = Headrace(str(root), language=BASES[family][0]).project_map
    imports, lines = scan["imports"][rel], scan["import_lines"][rel]
    assert len(lines) == len(imports)
    assert [(record, line) for record, line in zip(imports, lines) if record in dict(expected)] == expected


def test_the_table_is_beside_imports_and_parallel_for_every_file(tmp_path):
    root = project(tmp_path, "python", {"alpha": ["beta"], "beta": []})
    scan = Headrace(str(root)).project_map
    keys = list(scan)
    assert keys.index("import_lines") == keys.index("imports") + 1
    assert set(scan["import_lines"]) == set(scan["imports"])
    assert all(len(scan["import_lines"][rel]) == len(scan["imports"][rel]) for rel in scan["imports"])


def test_a_file_that_does_not_parse_has_no_line(tmp_path):
    root = write(tmp_path / "p", {"app/__init__.py": "", "app/alpha.py": "import os\ndef broken(:\n"})
    scan = Headrace(str(root)).project_map
    assert scan["imports"]["app/alpha.py"] == scan["import_lines"]["app/alpha.py"] == []


def test_the_lines_come_back_from_both_caches(tmp_path):
    rel, text, expected = SAMPLES["python"]
    root = write(tmp_path / "p", {"app/__init__.py": "", rel: text, "app/beta.py": "", "app/gamma.py": ""})
    for written in root.rglob("*.py"):  # older than the racy window, so that both caches keep their records
        os.utime(written, (time.time() - 3600, time.time() - 3600))
    first = Headrace(str(root)).project_map["import_lines"]
    again = Headrace(str(root)).project_map["import_lines"]  # a new process: the warm start from the record
    from headrace.scanning import ProjectScanning
    parallel = ProjectScanning(root, languages="python", gitignore=None)
    assert first == again == parallel.scan_parallel()["import_lines"] == parallel.scan_parallel()["import_lines"]
    assert first[rel][:3] == [1, 3, 3]


def test_the_line_is_a_measure():
    assert "import_lines" in _MEASURES


def test_an_edit_that_only_moves_an_import_costs_the_write_time_step_no_search(tmp_path):
    root = project(tmp_path, "python", {"alpha": ["beta"], "beta": []})
    guard = Headrace(str(root))
    moved = "\n\n" + (root / "app" / "alpha.py").read_text(encoding="utf-8")
    assert guard._scanner.map_with("app/alpha.py", moved.encode(), guard.project_map) is None


@pytest.mark.parametrize("family", [family for family in FAMILIES if family not in ("csharp", "swift")])
def test_the_write_time_finding_carries_the_line_of_the_import_of_its_first_edge(tmp_path, family):
    """C# and Swift files of one module refer to each other without an import: those edges keep line 0"""
    root = project(tmp_path, family, {"alpha": [], "beta": ["alpha"]})
    text = source(family, "alpha", ["beta"])
    found = [v for v in Headrace(str(root)).check_new_code(path(family, "alpha"), text).violations
             if v.type == "dependency_cycle"]
    assert len(found) == 1
    line = found[0].line
    statement = text.splitlines()[line - 1] if line > 0 else ""
    assert "beta" in statement.lower(), (line, text)
