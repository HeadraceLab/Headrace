"""On export, relative paths that start with ./ or ../ and spell out the full file name resolve to file nodes in the project, whatever the importer's language.

C++ #include "./x.h" is recorded in the scan results as local:./x.h and resolves through the C++ project index
(cpp_projects.CppProjectIndex: the includer's directory first, ./ and ../ following the path); PHP require './x.php'
is recorded verbatim as ./x.php, and ImportResolver handles it the same way as JS/TS relative paths, resolving against
the importer's directory. Both keep the original string when the path leaves the project root.
These two languages are not public in 0.1.0 (they will be listed in the README in a later version); this guards the code's behavior against regressions.
The docs/CHANGELOG.md entry on resolving imports during export mentions only Python and JS/TS, matching the code.
"""
import json
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.cpp_projects import CppProjectIndex
from headrace.sync import ImportResolver, ResolutionContext, SyncManager

ROOT = Path(__file__).resolve().parents[1]
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")

FILES = ["src/a.cpp", "src/b.h", "include/c.hpp", "lib/x.php", "lib/y.php", "app/z.php"]


@pytest.mark.parametrize("importer, imp, expected", [
    ("src/a.cpp", "local:./b.h", "src/b.h"),
    ("src/a.cpp", "local:../include/c.hpp", "include/c.hpp"),
    ("src/b.h", "local:../include/./c.hpp", "include/c.hpp"),
    ("src/a.cpp", "local:../../b.h", "local:../../b.h"),
    ("lib/x.php", "./y.php", "lib/y.php"),
    ("lib/x.php", "../app/z.php", "app/z.php"),
    ("lib/x.php", "../../y.php", "../../y.php"),
])
def test_resolver_resolves_relative_paths_of_cpp_and_php(importer, imp, expected):
    context = ResolutionContext(cpp_projects=CppProjectIndex(None, FILES))
    assert ImportResolver(FILES, context=context).resolve(importer, imp) == expected


# One small project per language: the importer, the import string recorded in the scan results, and the file node the exported imports edge points to
PROJECTS = {
    "cpp": (
        {
            "src/a.cpp": "#include \"./b.h\"\n#include \"../include/c.hpp\"\n\nint run_a() { return run_b() + run_c(); }\n",
            "src/b.h": "int run_b();\n",
            "include/c.hpp": "int run_c();\n",
        },
        "src/a.cpp", ["local:./b.h", "local:../include/c.hpp"], {"src/b.h", "include/c.hpp"},
    ),
    "php": (
        {
            "lib/x.php": "<?php\nrequire './y.php';\nrequire_once('../app/z.php');\n\n"
                         "function run_x() { return run_y() + run_z(); }\n",
            "lib/y.php": "<?php\nfunction run_y() { return 1; }\n",
            "app/z.php": "<?php\nfunction run_z() { return 2; }\n",
        },
        "lib/x.php", ["./y.php", "../app/z.php"], {"lib/y.php", "app/z.php"},
    ),
}


@pytest.mark.parametrize("language", sorted(PROJECTS))
def test_export_resolves_relative_includes_to_file_nodes(language, tmp_path):
    files, importer, recorded, targets = PROJECTS[language]
    for rel, text in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    guard = Headrace(str(tmp_path), language=language)
    result = SyncManager(str(tmp_path)).export(guard)
    assert result.success, result.message
    # The scan results record paths starting with ./ or ../ as written (a C++ include with its local: prefix)
    assert guard.project_map["imports"][importer] == recorded
    graph = json.loads((tmp_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))
    file_nodes = {node["id"] for node in graph["nodes"] if node["kind"] == "file"}
    edges = {link["target"] for link in graph["links"] if link["relation"] == "imports" and link["source"] == importer}
    assert edges == targets
    assert targets <= file_nodes


def test_changelog_states_relative_path_resolution():
    line = next(line for line in CHANGELOG.splitlines() if line.startswith("- On export, imports are resolved to file nodes in the project"))
    for word in ("Python modules and relative imports", "JS/TS", "`./`", "`../`", "the directory of the importing file"):
        assert word in line, f"the CHANGELOG entry on resolving imports during export is missing: {word}"
    assert "other languages" not in line, "this CHANGELOG entry mentions only Python and JS/TS"
