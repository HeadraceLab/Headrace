"""The directory result of check <dir> is built below both front ends (the design of the directory tool, section 2,
"Files", first half; stream dir-move of 2026-11-29): the listing of the files, the call that checks them and the
result with its summary live in the engine layer (core_directory and its parts), where the command line and the MCP
tools may both use them; the command line keeps the lines each output format adds.

(a) In a fresh interpreter, the directory result of a small project built through these modules leaves no module of
the command-line layer imported, and it is the result check <dir> --format json gives.
(b) The command-line modules hold no second copy of the builder: each of its names is defined once, in its module of
the engine layer, and in no module of the command-line layer."""
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from _split import defined_names, headrace_imports

PACKAGE = Path(importlib.import_module("headrace").__file__).resolve().parent

# The names of the builder, by the module of the engine layer that defines them
BUILDER = {
    "core_directory_listing": ("_code_files_under", "_listing_index", "_is_checked_file", "directory_listing"),
    "core_directory": ("directory_results", "directory_result", "combine_results", "shown_results", "shown_result",
                       "add_vanished_fixed", "_gone", "vanished_fixed", "apply_neighbour_rule", "add_update_hint",
                       "REQUIREMENT_FILES", "_with_project_findings", "_all_files_pass", "at_least", "_skipped_of",
                       "_RANKS"),
    "core_directory_summary": ("check_summary", "_languages", "MISSING_FILE", "NO_LAYER_NAMES", "source_results",
                               "no_layer_note", "directory_skips", "counted_unclosed_notes", "report_skips",
                               "directory_reason", "add_not_checked", "_several_languages", "_subproject_roots",
                               "PRIMARY_OWN_LANGUAGES", "_checked_languages", "_shown"),
    "core_directory_counts": ("layer_violations", "add_counts", "add_layer_violations", "UNREAD_FUNCTIONS_NOTE",
                              "counted_unread_notes", "unmeasured_functions", "add_unmeasured_functions",
                              "add_unread_sources", "_unread_notes"),
    "core_not_checked": ("NOTHING_CHECKED", "NOT_CHECKED_COUNT", "NO_CHECKS_KIND", "SKIPPED_DIRECTORY_KIND",
                         "is_not_checked", "not_checked_kind", "not_checked_reason", "not_checked_counts",
                         "not_checked_line", "checked_files_pass", "no_file_checked", "nothing_checked",
                         "common_reason", "_kinds", "_field"),
}


def _cli_layer(module: str) -> bool:
    """A module of the cli layer of .headrace/rules.yaml: cli.py, cli_*.py, hooks.py, hooks_unreadable.py, hooks_others.py,
    __main__.py"""
    return module == "cli" or module.startswith("cli_") or module in ("hooks", "hooks_unreadable", "hooks_others",
                                                                         "__main__")


def _forbidden(module: str) -> bool:
    return _cli_layer(module) or module.startswith(("mcp_", "tools/"))


CLI_MODULES = sorted(path.stem for path in PACKAGE.glob("*.py") if _cli_layer(path.stem))

BUILD = """
import json, sys
from pathlib import Path
from headrace.guard import Headrace
from headrace.core_directory import directory_result, directory_results
from headrace.core_directory_listing import directory_listing
root = Path(sys.argv[1]).resolve()
guard = Headrace(str(root))
paths, unreadable = directory_listing(guard, root, root)
with guard.scan_snapshot() as scan:
    unread, checked, results = directory_results(guard, root, root, ".", paths)
result, summary = directory_result(guard, root, root, ".", ".", results, checked, scan, unread)
cli = sorted(name for name in sys.modules if name.startswith("headrace.")
             and (name[7:] in ("cli", "hooks", "hooks_unreadable", "hooks_others", "__main__") or name[7:].startswith("cli_")))
print(json.dumps({"cli": cli, "summary": result.summary, "risk_score": result.risk_score, "go_ahead": result.go_ahead,
                  "files": [item.file for item in results], "files_checked": summary["json"]["files_checked"]}))
"""


def _project(root: Path) -> Path:
    (root / "src").mkdir()
    (root / "src" / "cart.py").write_text("def ShowCart():\n    return 1\n", encoding="utf-8")
    (root / "src" / "pay.py").write_text("def pay():\n    return 1\n", encoding="utf-8")
    (root / "README.md").write_text("# shop\n", encoding="utf-8")
    return root


def _run(args, cwd):
    env = dict(os.environ, PYTHONPATH=str(PACKAGE.parent))
    return subprocess.run([sys.executable, *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=120)


# The branches of the builder whose imports are lazy (review L4): the r section's project findings, the baseline's
# update hint, the languages of a project of several languages; each project, and the key that shows the branch ran
BRANCH_BUILD = BUILD.replace('"files_checked": summary["json"]["files_checked"]}', '''"files_checked": summary["json"]["files_checked"],
                  "keys": sorted(summary["json"]), "update_hint": "update_hint" in summary}''')


def _r_project(root: Path) -> str:
    """The R pipeline example without renv.lock and with a result file at the root: project findings"""
    import shutil
    shutil.copytree(PACKAGE.parents[1] / "examples" / "r_pipeline" / "project", root, dirs_exist_ok=True)
    (root / "renv.lock").unlink()
    (root / "results.csv").write_text("a,b\n", encoding="utf-8")
    return "project_findings"


def _baseline_project(root: Path) -> str:
    """A baseline with the entries of a file deleted since, beside a new finding of a file without entries"""
    (root / "src").mkdir()
    (root / "src" / "old.py").write_text("def OldName():\n    return 1\n", encoding="utf-8")
    assert _run(["-m", "headrace.cli", "baseline", "."], root).returncode == 0
    (root / "src" / "old.py").unlink()
    (root / "src" / "new.py").write_text("def NewName():\n    return 1\n", encoding="utf-8")
    return "update_hint"


def _languages_project(root: Path) -> str:
    """Python, Go and TypeScript, each with its marker: the languages and the sub-projects"""
    (root / "pyproject.toml").write_text("[project]\nname = 'm'\n", encoding="utf-8")
    (root / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (root / "svc").mkdir()
    (root / "svc" / "go.mod").write_text("module example.com/svc\n\ngo 1.21\n", encoding="utf-8")
    (root / "svc" / "main.go").write_text("package main\n\nfunc main() {}\n", encoding="utf-8")
    (root / "web").mkdir()
    (root / "web" / "package.json").write_text('{"name": "web"}\n', encoding="utf-8")
    (root / "web" / "types.ts").write_text("export const value: number = 1\n", encoding="utf-8")
    return "languages"


@pytest.mark.parametrize("make", [_r_project, _baseline_project, _languages_project], ids=["r", "baseline", "languages"])
def test_the_lazy_imports_of_the_builder_s_branches_reach_no_module_of_the_command_line(tmp_path, make):
    """Review L4: the no-import test of (a) over the branches whose imports are lazy, each seen running"""
    root = tmp_path / "p"
    root.mkdir()
    shown = make(root)
    built = _run(["-c", BRANCH_BUILD, str(root)], tmp_path)
    assert built.returncode == 0, built.stderr
    found = json.loads(built.stdout)
    assert found["update_hint"] if shown == "update_hint" else shown in found["keys"]
    assert found["cli"] == []


def test_a_directory_result_built_below_the_command_line_imports_no_module_of_it(tmp_path):
    root = _project(tmp_path)
    built = _run(["-c", BUILD, str(root)], tmp_path)
    assert built.returncode == 0, built.stderr
    found = json.loads(built.stdout)
    assert found["cli"] == []
    check = _run(["-m", "headrace.cli", "check", str(root), "--format", "json"], tmp_path)
    answer = json.loads(check.stdout)
    assert {key: found[key] for key in ("summary", "risk_score", "go_ahead", "files_checked")} == \
        {key: answer[key] for key in ("summary", "risk_score", "go_ahead", "files_checked")}
    assert found["files"] == [entry["file"] for entry in answer["files"]] == ["src/cart.py", "src/pay.py"]


@pytest.mark.parametrize("module", sorted(BUILDER))
def test_no_module_of_the_builder_imports_the_command_line_or_the_mcp_server(module):
    assert not {name for name in headrace_imports(PACKAGE / f"{module}.py") if _forbidden(name)}


@pytest.mark.parametrize("module", sorted(BUILDER))
def test_each_name_of_the_builder_is_defined_in_its_module(module):
    assert sorted(set(BUILDER[module]) - defined_names(PACKAGE / f"{module}.py")) == []


def test_no_module_of_the_command_line_defines_a_name_of_the_builder():
    names = {name for found in BUILDER.values() for name in found}
    assert {module: sorted(names & defined_names(PACKAGE / f"{module}.py")) for module in CLI_MODULES
            if names & defined_names(PACKAGE / f"{module}.py")} == {}


def test_each_name_of_the_builder_is_defined_once():
    owners = {}
    for module, names in BUILDER.items():
        for name in names:
            owners.setdefault(name, []).append(module)
    assert {name: found for name, found in owners.items() if len(found) > 1} == {}


def test_the_command_line_s_severity_filter_and_skipped_notes_are_the_builder_s():
    """One rule, one place (review L1, L2): the command line's output filters the findings and reads the skipped notes
    with the builder's own functions, re-exported by cli_check_output (the same objects, no second copy)"""
    from headrace import cli_check_output, cli_commands, cli_report, core_directory
    assert cli_check_output._filter_violations is core_directory.at_least
    assert cli_check_output._skipped is core_directory._skipped_of
    assert cli_check_output.SEVERITY_ORDER is core_directory._RANKS
    for module in (cli_report, cli_commands):  # the older places that re-export them still offer the same objects
        assert (module._filter_violations, module._skipped, module.SEVERITY_ORDER) == (
            core_directory.at_least, core_directory._skipped_of, core_directory._RANKS)


def _calls(module: str, function: str = "") -> set:
    """The names a module (or one function of it) calls or reads"""
    import ast
    tree = ast.parse((PACKAGE / f"{module}.py").read_text(encoding="utf-8"))
    if function:
        tree = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == function)
    return {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)} | \
        {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)} | \
        {alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) for alias in node.names}


@pytest.mark.parametrize("module", ["cli_baseline", "cli_baseline_neighbours"])
def test_the_baseline_commands_list_the_files_by_the_one_listing(module):
    """Review L3: the listing of check <dir> is composed once (directory_listing), not again by hand"""
    names = _calls(module)
    assert "directory_listing" in names and not {"_code_files_under", "_listing_index"} & names


def test_report_checks_the_files_of_a_directory_by_the_builder_s_steps():
    """Review L3: report <dir> checks its files, applies the neighbour rule and joins the project findings by the
    builder's one step (joined_results, which directory_results calls too), not again by hand"""
    names = _calls("cli_commands", "_report_results")
    assert "joined_results" in names and not {"apply_neighbour_rule", "_with_project_findings"} & names
    assert "joined_results" in _calls("core_directory", "directory_results")


def test_contributing_names_the_module_that_joins_the_project_findings():
    """Review L5: since the move the project findings are joined by core_directory (cli_r_findings re-exports it and
    keeps the artifact rule of pre-commit's staged paths)"""
    text = (PACKAGE.parents[1] / "docs" / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "`core_directory.py` joins the project findings to the results of `check <dir>` and `report`, and " \
           "`cli_r_findings.py` applies the artifact rule to the staged paths of the pre-commit check that are no " \
           "source files." in text
