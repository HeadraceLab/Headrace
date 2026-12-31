"""The MCP tool scan_project answers with a summary by default and with the full scan results on request
(detail "full"), and path narrows either to a directory or a file of the project (the designer's round, ruling D12.1). The Python
API (Headrace.scan_project) is unchanged.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import io
import json
import sys
from pathlib import Path

import pytest

from headrace import Headrace, mcp_server
from headrace.project_map import function_count
from headrace.tools import get_all_tools
from headrace.tools.base import validate_arguments
from headrace.tools.scan_tools import ScanProjectTool

SUMMARY_KEYS = ["detail", "total_files", "total_lines", "languages", "project_languages", "subprojects", "warnings",
                "warnings_count", "unread_sources", "functions_count", "classes_count", "imports_count", "directories", "largest_files", "omitted"]
PER_FILE_KEYS = ("files", "functions", "classes", "imports")
# The keys of the full result that path narrows (rework RF8 adds the last two)
NARROWED_KEYS = PER_FILE_KEYS + ("python_import_candidates", "warnings", "import_lines")

SHOP = {
    "pyproject.toml": "[project]\nname = 'shop'\n",
    "app.py": "import os\n\n\ndef main():\n    return os.getcwd()\n",
    "src/shop/__init__.py": "",
    "src/shop/views.py": "from shop import models\n\n\ndef show():\n    return models.make()\n\n\n"
                         "def render():\n    return show()\n",
    "src/shop/models.py": "class Item:\n    pass\n\n\ndef make():\n    return Item()\n",
    "src/shop/admin/panel.py": "import os\nimport sys\n\n\nclass Panel:\n    pass\n\n\ndef open_panel():\n"
                               "    return Panel()\n\n\ndef close_panel():\n    return None\n\n\n"
                               "def main():\n    return sys.argv\n",
    "tests/test_views.py": "def test_show():\n    assert True\n",
    "tools/gen.py": "def generate():\n    return 1\n",
    "tools/fmt.py": "def format_all():\n    return 2\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def guard(tmp_path):
    return Headrace(str(_write(tmp_path / "shop", SHOP)))


def _tool(guard, args):
    return ScanProjectTool().execute(guard, args)


def _server_call(guard, args):
    """Run scan_project through the server's real call path: (decoded result, isError, the result text)"""
    tool = ScanProjectTool()
    saved = sys.stdout
    sys.stdout = buffer = io.StringIO()
    try:
        mcp_server._handle_tool_call(1, {"name": "scan_project", "arguments": args}, guard, {"scan_project": tool})
    finally:
        sys.stdout = saved
    result = json.loads(buffer.getvalue())["result"]
    text = result["content"][0]["text"]
    return json.loads(text), result["isError"], text


# ---------- the summary ----------

def test_the_default_result_is_the_summary_with_exactly_the_ruled_keys(guard):
    """Mutant: the default of detail set to "full" -> the per-file keys come back"""
    result = _tool(guard, {})
    assert list(result) == SUMMARY_KEYS
    assert result["detail"] == "summary"
    assert not set(PER_FILE_KEYS) & set(result)
    assert _tool(guard, {"detail": "summary"}) == result


def test_the_summary_counts_are_the_counts_of_the_scan_results(guard):
    """Mutant: functions_count counted as the size of the functions table (names) -> 9 instead of 10 (main is
    declared in two files)"""
    scan = guard.scan_project()
    result = _tool(guard, {})
    assert result["total_files"] == len(scan["files"]) == 8
    assert result["total_lines"] == sum(entry["lines"] for entry in scan["files"]) == 44
    assert result["functions_count"] == function_count(scan) == 10
    assert len(scan["functions"]) == 9
    assert result["classes_count"] == len(scan["classes"]) == 2
    assert result["imports_count"] == sum(len(found) for found in scan["imports"].values()) == 4
    for key in ("languages", "project_languages", "subprojects"):
        assert result[key] == scan[key]
    assert result["languages"] == {"python": 8} and result["project_languages"] == ["python"]


def test_the_summary_lists_the_directories_directly_under_the_root_most_files_first(guard):
    """Mutant: the directories ordered by path only -> src, tests, tools"""
    assert _tool(guard, {})["directories"] == [
        {"path": "src", "files": 4, "lines": 33},
        {"path": "tools", "files": 2, "lines": 4},
        {"path": "tests", "files": 1, "lines": 2},
    ]


def test_the_summary_lists_the_largest_files_with_their_lines_and_function_counts(guard):
    """Mutant: largest_files ordered by path -> app.py first"""
    largest = _tool(guard, {})["largest_files"]
    assert largest[:4] == [
        {"path": "src/shop/admin/panel.py", "lines": 18, "functions": 3},
        {"path": "src/shop/views.py", "lines": 9, "functions": 2},
        {"path": "src/shop/models.py", "lines": 6, "functions": 1},
        {"path": "app.py", "lines": 5, "functions": 1},
    ]
    # Ties by path; the empty __init__.py last
    assert [entry["path"] for entry in largest[4:]] == ["tests/test_views.py", "tools/fmt.py", "tools/gen.py",
                                                        "src/shop/__init__.py"]


def test_the_summary_holds_at_most_30_directories_and_20_files(tmp_path):
    """Mutants: the directory limit raised to 31; the file limit raised to 21"""
    files = {"pyproject.toml": ""}
    for number in range(35):
        for part in range(1 + number % 3):
            files[f"pkg{number:02d}/mod{part}.py"] = "def run():\n    return 1\n" * (1 + number)
    result = _tool(Headrace(str(_write(tmp_path / "many", files))), {})
    assert result["total_files"] == 69
    assert len(result["directories"]) == 30 and len(result["largest_files"]) == 20
    # Most files first, ties by path: the eleven directories of three files, then the first of those with two
    assert [entry["path"] for entry in result["directories"][:12]] == \
        [f"pkg{number:02d}" for number in range(2, 35, 3)] + ["pkg01"]
    assert [entry["files"] for entry in result["directories"]] == [3] * 11 + [2] * 12 + [1] * 7
    assert [entry["lines"] for entry in result["largest_files"][:4]] == [70, 70, 68, 66]
    assert [entry["path"] for entry in result["largest_files"][:3]] == \
        ["pkg34/mod0.py", "pkg34/mod1.py", "pkg33/mod0.py"]


def test_omitted_names_every_key_left_out_and_how_to_get_them(guard):
    """Mutant: the left-out keys written as a fixed list of the four per-file keys -> modules and the package
    models are not named"""
    result = _tool(guard, {})
    full = _tool(guard, {"detail": "full"})
    left_out = [key for key in full if key not in result]
    assert set(PER_FILE_KEYS) <= set(left_out) and "go_modules" in left_out and "modules" in left_out
    assert "import_lines" in left_out  # a per-file table (design-cycle-followups.md part 3): never in the summary
    assert result["omitted"] == (
        f"left out of the summary: {', '.join(left_out)}; call scan_project with detail \"full\" to get them, "
        "narrowed with path (a directory or a file of the project) to keep the result small")
    assert "\n" not in result["omitted"]


def test_the_summary_keeps_the_warnings_of_the_full_result(tmp_path):
    """Mutant: the summary's warnings taken from the scan results before the tool adds its own note -> on an
    environment without the grammar the tree-sitter note is missing; here: the scan warning must be there"""
    root = _write(tmp_path / "js", {"package.json": "{}", "web/app.js": "function run() {\n  return 1;\n}\n"})
    guard = Headrace(str(root), language="python")
    summary, full = _tool(guard, {}), _tool(guard, {"detail": "full"})
    assert summary["warnings"] == full["warnings"]
    assert summary["warnings"][-1] == \
        "no python source files found under the project; the scan covered 1 javascript file"


def test_the_summary_stays_small_for_a_project_of_hundreds_of_files(tmp_path):
    """The default result of 400 files with 20 functions each is under 10 KB of text, the full result over 300 KB.
    Mutant: the default of detail set to "full" """
    body = "".join(f"def function_number_{number}():\n    return {number}\n\n\n" for number in range(20))
    files = {"pyproject.toml": ""}
    for number in range(400):
        files[f"src/pkg{number % 40:02d}/module_{number:03d}.py"] = body
    guard = Headrace(str(_write(tmp_path / "large", files)))
    summary, is_error, text = _server_call(guard, {})
    assert is_error is False and summary["total_files"] == 400 and summary["functions_count"] == 8000
    assert len(text.encode("utf-8")) < 10_000
    assert len(_server_call(guard, {"detail": "full"})[2].encode("utf-8")) > 300_000


def test_the_summary_does_not_change_the_cached_scan_results(guard):
    """Mutant: the summary built by popping the per-file keys from the scan results"""
    before = json.dumps(guard.scan_project(), sort_keys=True, default=str)
    first = _tool(guard, {})
    first["directories"].clear()
    first["warnings"].append("changed by the caller")
    assert _tool(guard, {})["directories"] and "changed by the caller" not in _tool(guard, {})["warnings"]
    assert json.dumps(guard.scan_project(), sort_keys=True, default=str) == before


# ---------- detail "full" ----------

def test_detail_full_is_the_result_of_before(guard):
    """The full result has the keys of the scan results and no key of the summary but unread_sources (follow-up ruling
    S1). Mutant: detail added to the full result"""
    full = _tool(guard, {"detail": "full"})
    # (warnings_count right after warnings: line N of design K6)
    scanned = list(guard.scan_project())
    at = scanned.index("warnings") + 1
    assert list(full) == scanned[:at] + ["warnings_count"] + scanned[at:] + ["unread_sources"]
    assert [entry["path"] for entry in full["files"]] == sorted(rel for rel in SHOP if rel.endswith(".py"))
    assert full["functions"]["show"] == {"file": "src/shop/views.py", "lines": 2, "function_kind": "leaf"}
    assert full["classes"] == {"Item": {"file": "src/shop/models.py"}, "Panel": {"file": "src/shop/admin/panel.py"}}
    assert full["imports"]["src/shop/views.py"] == ["shop.models"]


# ---------- path ----------

def test_path_narrows_the_per_file_keys_of_the_full_result(guard):
    """Mutant: the files narrowed and the functions table left whole"""
    whole = _tool(guard, {"detail": "full"})
    part = _tool(guard, {"detail": "full", "path": "src/shop/admin"})
    assert [entry["path"] for entry in part["files"]] == ["src/shop/admin/panel.py"]
    assert part["files"][0] == next(e for e in whole["files"] if e["path"] == "src/shop/admin/panel.py")
    # main is declared in app.py and in panel.py: the table names app.py, so the narrowed table has no row for it
    assert part["functions"] == {name: whole["functions"][name] for name in ("open_panel", "close_panel")}
    assert part["classes"] == {"Panel": {"file": "src/shop/admin/panel.py"}}
    assert part["imports"] == {"src/shop/admin/panel.py": ["os", "sys"]}
    assert part["import_lines"] == {"src/shop/admin/panel.py": whole["import_lines"]["src/shop/admin/panel.py"]}
    assert list(part) == list(whole)
    for key in whole:
        if key not in NARROWED_KEYS:
            assert part[key] == whole[key], key


def _file_references(value, files):
    """Every scanned file the value refers to, at any depth: a key that is a file path, an entry whose "path" or
    "file" is one, a string that is one, and a warning line "<file>: ..." of one"""
    found = []
    if isinstance(value, dict):
        for key, item in value.items():
            if key in files:
                found.append(key)
            for field in ("path", "file"):
                if key == field and isinstance(item, str) and item in files:
                    found.append(item)
            found += _file_references(item, files)
    elif isinstance(value, list):
        for item in value:
            found += _file_references(item, files)
    elif isinstance(value, str):
        found += [path for path in files if value == path or value.startswith(path + ": ")]
    return found


def _with_file_warnings(guard, warned):
    """guard whose scan results carry a per-file warning for each of the warned files, as a scan with the
    tree-sitter extra gives one ("<path>: <warning>" in warnings and on the file entry)"""
    scan = guard.scan_project

    def scan_with_warnings(*args, **kwargs):
        result = dict(scan(*args, **kwargs))
        result["files"] = [{**entry, "warning": "tree-sitter could not read 1 function of this file"}
                           if entry.get("path") in warned else entry for entry in result["files"]]
        result["warnings"] = list(result["warnings"]) + [
            f"{path}: tree-sitter could not read 1 function of this file" for path in warned]
        return result
    guard.scan_project = scan_with_warnings
    return guard


@pytest.mark.parametrize("path", ["src/shop", "src/shop/admin", "src/shop/views.py", "tools"])
def test_path_narrows_every_key_of_the_full_result_that_is_keyed_or_listed_by_file(guard, path):
    """Rework RF8 (review round 2, D-F1): the test walks the whole full result, so a key added later that is keyed
    or listed by file cannot be left whole. Every reference to a file outside path is gone, and every reference of
    the whole result to a file under path is kept. Mutant: python_import_candidates passed through whole (the
    state of e62d1e7a)"""
    _with_file_warnings(guard, {"src/shop/views.py", "tools/gen.py"})
    whole = _tool(guard, {"detail": "full"})
    files = {entry["path"] for entry in whole["files"]}
    part = _tool(guard, {"detail": "full", "path": path})
    assert list(part) == list(whole)
    # The walk sees the per-file keys of this fixture, the RL2 key and the per-file warnings among them
    keyed = {key for key in whole if _file_references(whole[key], files)}
    assert {"files", "functions", "classes", "imports", "python_import_candidates", "warnings"} <= keyed
    for key in whole:
        outside = [ref for ref in _file_references(part[key], files) if not (ref == path or ref.startswith(path + "/"))]
        assert outside == [], key
        kept = sorted(ref for ref in _file_references(whole[key], files) if ref == path or ref.startswith(path + "/"))
        assert sorted(_file_references(part[key], files)) == kept, key


# A project of several languages whose models hold per-file maps (follow-up ruling S2): csharp_projects.files,
# swift_packages.files, cpp_projects.files (a file listed by a compilation database) and rust_crates.modules (per crate
# root, the file of each module)
MULTI = {
    "pyproject.toml": "[project]\nname = 'multi'\n",
    "py/app/__init__.py": "",
    "py/app/m.py": "x = 1\n",
    "cs/App/App.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\"></Project>\n",
    "cs/App/A.cs": "namespace App { public class A {} }\n",
    "cs/App/Sub/B.cs": "namespace App.Sub { public class B {} }\n",
    "sw/Package.swift": ("// swift-tools-version:5.5\nimport PackageDescription\nlet package = Package(name: \"P\", "
                         "targets: [.target(name: \"Core\"), .target(name: \"Util\")])\n"),
    "sw/Sources/Core/c.swift": "import Util\npublic struct C {}\n",
    "sw/Sources/Util/u.swift": "public struct U {}\n",
    "cpp/CMakeLists.txt": "project(x)\n",
    "cpp/build/compile_commands.json": ('[{"directory": "..", "file": "src/a.cpp", '
                                        '"command": "c++ -Iinclude -Isrc -c src/a.cpp"}]\n'),
    "cpp/src/a.cpp": "#include \"a.h\"\nint f() { return 1; }\n",
    "cpp/include/a.h": "int f();\n",
    "rs/Cargo.toml": "[package]\nname = \"r\"\nversion = \"0.1.0\"\n",
    "rs/src/lib.rs": "mod m;\npub fn f() {}\n",
    "rs/src/m.rs": "pub fn g() {}\n",
    "php/composer.json": "{\"autoload\": {\"psr-4\": {\"App\\\\\": \"src/\"}, \"files\": [\"src/helpers.php\"]}}\n",
    "php/src/A.php": "<?php\nnamespace App;\nclass A {}\n",
    "php/src/helpers.php": "<?php\nfunction h() {}\n",
}
# The project-level facts of the models that name files: they stay whole with a path
PROJECT_FACTS = (("rust_crates", "packages"), ("php_packages", "files"), ("php_packages", "manifests"))
NESTED_MAPS = (("csharp_projects", "files"), ("swift_packages", "files"), ("cpp_projects", "files"),
               ("rust_crates", "modules"))


def _without_project_facts(result):
    """result with the PROJECT_FACTS taken out and the crate roots of rust_crates.modules (which group the module
    files of a crate) replaced by the list of their module maps"""
    copy = {key: dict(value) if isinstance(value, dict) else value for key, value in result.items()}
    for model, key in PROJECT_FACTS:
        copy[model].pop(key, None)
    copy["rust_crates"]["modules"] = list(copy["rust_crates"]["modules"].values())
    return copy


@pytest.mark.parametrize("path", ["cs/App/Sub", "sw/Sources/Core", "cpp/src", "cpp/include", "rs/src/m.rs", "rs",
                                  "py", "php/src/A.php"])
def test_path_narrows_the_per_file_maps_nested_in_the_language_models(tmp_path, path):
    """Follow-up ruling S2: the RF8 walk over a project of several languages, the maps nested in the models included;
    the project-level facts stay whole. Mutant: the nested maps passed through whole (the state of ccbb226c)"""
    guard = Headrace(str(_write(tmp_path / "multi", MULTI)))
    whole = _tool(guard, {"detail": "full"})
    files = {entry["path"] for entry in whole["files"]}
    assert {"cs/App/A.cs", "sw/Sources/Core/c.swift", "cpp/src/a.cpp", "rs/src/m.rs"} <= files
    for model, key in NESTED_MAPS:  # the fixture fills every nested map
        assert _file_references(whole[model][key], files), (model, key)
    part = _tool(guard, {"detail": "full", "path": path})
    for model, key in PROJECT_FACTS:
        assert part[model][key] == whole[model][key], (model, key)
    roots = {root for root, modules in whole["rust_crates"]["modules"].items()
             if any(name == path or name.startswith(path + "/") for name in modules.values())}
    assert set(part["rust_crates"]["modules"]) == roots
    whole, part = _without_project_facts(whole), _without_project_facts(part)
    for key in whole:
        outside = [ref for ref in _file_references(part[key], files) if not (ref == path or ref.startswith(path + "/"))]
        assert outside == [], key
        kept = sorted(ref for ref in _file_references(whole[key], files) if ref == path or ref.startswith(path + "/"))
        assert sorted(_file_references(part[key], files)) == kept, key


def test_the_api_document_names_the_nested_maps():
    """Mutant: docs/API.md left as before"""
    api = (Path(__file__).resolve().parent.parent / "docs" / "API.md").read_text(encoding="utf-8")
    assert ("narrows `files`, `functions`, `classes`, `imports`, and `python_import_candidates` of the full result, the "
            "per-file maps of the language models (`csharp_projects.files`, `swift_packages.files`, "
            "`cpp_projects.files`, and the module files of `rust_crates.modules`, whose crate roots without a module "
            "file under `path` are left out), and its `warnings`") in api
    assert ("`project_languages` and `subprojects` stay those of the whole project, and so do the other facts of the "
            "language models") in api

def test_the_narrowed_full_result_keeps_the_project_warnings(guard):
    """A warning about the project (naming no file) stays; the per-file lines are those of the files under path"""
    _with_file_warnings(guard, {"src/shop/views.py", "tools/gen.py"})
    whole = _tool(guard, {"detail": "full"})
    whole_warnings = whole["warnings"]
    project = [line for line in whole_warnings if not line.startswith(("src/", "tools/"))]
    part = _tool(guard, {"detail": "full", "path": "src"})
    assert part["warnings"] == project + ["src/shop/views.py: tree-sitter could not read 1 function of this file"]
    assert part["python_import_candidates"] == {
        key: value for key, value in whole["python_import_candidates"].items() if key.startswith("src/")}


def test_path_narrows_the_summary_to_the_files_under_it(guard):
    """Mutant: the directories listed under the root whatever the path"""
    result = _tool(guard, {"path": "src"})
    assert list(result) == SUMMARY_KEYS
    assert (result["total_files"], result["total_lines"]) == (4, 33)
    assert (result["functions_count"], result["classes_count"], result["imports_count"]) == (6, 2, 3)
    assert result["directories"] == [{"path": "src/shop", "files": 4, "lines": 33}]
    assert [entry["path"] for entry in result["largest_files"]] == \
        ["src/shop/admin/panel.py", "src/shop/views.py", "src/shop/models.py", "src/shop/__init__.py"]
    deeper = _tool(guard, {"path": "src/shop"})
    assert deeper["directories"] == [{"path": "src/shop/admin", "files": 1, "lines": 18}]
    # project_languages and subprojects stay those of the project; languages and warnings are narrowed (rework RS4)
    whole = _tool(guard, {})
    for key in ("project_languages", "subprojects", "warnings", "omitted"):
        assert result[key] == whole[key], key
    assert (result["languages"], whole["languages"]) == ({"python": 4}, {"python": 8})


def test_path_may_name_one_file(guard):
    """Mutant: a file path matched as a directory prefix only -> no file"""
    full = _tool(guard, {"detail": "full", "path": "src/shop/views.py"})
    assert [entry["path"] for entry in full["files"]] == ["src/shop/views.py"]
    assert sorted(full["functions"]) == ["render", "show"] and list(full["imports"]) == ["src/shop/views.py"]
    summary = _tool(guard, {"path": "src/shop/views.py"})
    assert (summary["total_files"], summary["total_lines"], summary["functions_count"]) == (1, 9, 2)
    assert summary["directories"] == []
    assert summary["largest_files"] == [{"path": "src/shop/views.py", "lines": 9, "functions": 2}]


@pytest.mark.parametrize("spelling", ["src/shop", "src/shop/", "./src/shop", "src//shop", "src/../src/shop"])
def test_path_is_read_as_a_project_relative_path(guard, spelling):
    """Mutant: the path compared as written -> "./src/shop" and "src/shop/" match no file"""
    assert _tool(guard, {"path": spelling}) == _tool(guard, {"path": "src/shop"})
    assert _tool(guard, {"path": spelling})["total_files"] == 4


def test_an_absolute_path_inside_the_project_and_the_root_itself(guard):
    absolute = str(Path(guard.project_path).resolve() / "tools")
    assert _tool(guard, {"path": absolute}) == _tool(guard, {"path": "tools"})
    assert _tool(guard, {"path": "."}) == _tool(guard, {})
    assert _tool(guard, {"detail": "full", "path": "."}) == _tool(guard, {"detail": "full"})


def test_path_matches_whole_path_components(guard):
    """"src/sh" (a directory of one file: a path the scan does not cover is an error, follow-up ruling S4) is no part
    of "src/shop". Mutant: startswith without the separator"""
    (Path(guard.project_path) / "src" / "sh").mkdir()
    (Path(guard.project_path) / "src" / "sh" / "one.py").write_text("x = 1\n", encoding="utf-8")
    result = _tool(guard, {"path": "src/sh"})
    assert result["total_files"] == 1 and result["directories"] == []
    assert [entry["path"] for entry in result["largest_files"]] == ["src/sh/one.py"]
    assert [entry["path"] for entry in _tool(guard, {"detail": "full", "path": "src/sh"})["files"]] == ["src/sh/one.py"]


# ---------- the arguments ----------

def test_an_unknown_detail_is_the_usual_argument_error(guard):
    """Mutant: the enum taken out of the schema -> the call runs"""
    result, is_error, _ = _server_call(guard, {"detail": "everything"})
    assert is_error is True
    assert result == {"error": "invalid arguments: argument detail must be one of: 'summary', 'full'"}
    # The tool called directly (without the server's validation) answers the same
    assert _tool(guard, {"detail": "everything"}) == result


@pytest.mark.parametrize("outside", ["../elsewhere", "/usr/lib", "src/../../elsewhere"])
def test_a_path_outside_the_project_is_the_usual_path_error(guard, outside):
    """Mutant: the path error caught and the whole project returned"""
    for detail in ("summary", "full"):
        result, is_error, _ = _server_call(guard, {"detail": detail, "path": outside})
        assert is_error is True
        assert result == {"error": f"path is outside the project directory: {outside}"}


@pytest.mark.parametrize("args, problem", [
    ({"path": 3}, "argument path should be a string, got an integer"),
    ({"detail": None}, "argument detail should be a string, got null"),
])
def test_the_schema_types_the_arguments(guard, args, problem):
    result, is_error, _ = _server_call(guard, args)
    assert is_error is True
    assert result == {"error": f"invalid arguments: {problem}"}


@pytest.mark.parametrize("empty", ["", " "])
def test_an_empty_or_blank_path_is_the_whole_project(guard, empty):
    """Q6 row b: an empty path, or one of blanks, is the default "." (it was refused with "path is empty")"""
    result, is_error, _ = _server_call(guard, {"path": empty})
    assert is_error is False and result == _server_call(guard, {"path": "."})[0]


def test_the_schema_and_the_description():
    """The description tells the agent to start with the summary. Mutant: the sentence left out"""
    tool = {t.get_name(): t for t in get_all_tools()}["scan_project"]
    schema = tool.get_schema()
    properties = schema["inputSchema"]["properties"]
    assert sorted(properties) == ["detail", "path"] and schema["inputSchema"]["required"] == []
    assert properties["detail"]["enum"] == ["summary", "full"] and properties["detail"]["default"] == "summary"
    assert validate_arguments(schema["inputSchema"], {}) is None
    assert validate_arguments(schema["inputSchema"], {"detail": "full", "path": "src"}) is None
    description = schema["description"]
    assert "Start with the summary" in description
    assert 'detail "full"' in description and "path" in description
