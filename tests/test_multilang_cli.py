"""The project's language set at the entry points (multi-language design, sections 4, 7.1 and 8; tests 45-52 of
section 12): HEADRACE_LANGUAGE and --language with a list, directory mode and the pre-commit filter with the set and the
.h rule, report with one language and with several, check_dependency through the checker of the source's language,
safe_write of a file of another family of the set, rules check and init over the set, and the MCP keys and log."""
import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from headrace import Headrace, cli
from headrace import cli_commands, core_directory_listing

TS_GO = {
    "package.json": "{}\n", "tsconfig.json": "{}\n", "src/a.ts": "export const a = 1;\n",
    "pkg/x/go.mod": "module example.com/x\n\ngo 1.21\n",
    "pkg/x/x.go": "package x\n\nfunc F() int { return 1 }\n",
}
PY_CPP = {
    "pyproject.toml": "", "app/a.py": "A = 1\n",
    "native/CMakeLists.txt": "project(n)\n", "native/x.cc": "int f() { return 1; }\n",
    "native/x.h": "int f();\n", "objc/z.h": "int g(void);\n",
}
PY_ONLY = {"pyproject.toml": "", "src/a.py": "A = 1\n"}


def write_tree(root: Path, files: dict) -> Path:
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return root


def _main(argv, capsys):
    with patch("sys.argv", ["headrace", *argv]):
        code = cli.main()
    return code, capsys.readouterr()


# ---------- 45. HEADRACE_LANGUAGE ----------

def _env_guard(monkeypatch, root, value):
    from headrace.mcp_server import create_guard_from_env
    monkeypatch.setenv("HEADRACE_PROJECT", str(root))
    monkeypatch.setenv("HEADRACE_LANGUAGE", value)
    return create_guard_from_env()


def test_headrace_language_with_a_list_is_the_exact_set(monkeypatch, tmp_path):
    root = write_tree(tmp_path, TS_GO)
    assert _env_guard(monkeypatch, root, "go, typescript").languages == ("go", "typescript")
    assert _env_guard(monkeypatch, root, "typescript").languages == ("typescript",)


def test_an_unknown_name_in_headrace_language_leaves_the_detected_set(monkeypatch, tmp_path):
    root = write_tree(tmp_path, TS_GO)
    assert _env_guard(monkeypatch, root, "typescript,cobol").languages == ("typescript", "go")


# ---------- 46. -l on check and report ----------

def test_check_with_a_language_list_checks_each_named_language(tmp_path, capsys):
    root = write_tree(tmp_path, TS_GO)
    code, out = _main(["check", str(root), "-l", "typescript", "-f", "json"], capsys)
    assert "pkg/x/x.go" not in out.out
    code, out = _main(["check", str(root), "-l", "typescript,go", "-f", "json"], capsys)
    assert "pkg/x/x.go" in out.out and "src/a.ts" in out.out


def test_report_takes_the_language_option(tmp_path, capsys):
    args = cli.create_parser().parse_args(["report", ".", "-l", "Go,typescript"])
    assert args.language == "go,typescript"
    root = write_tree(tmp_path, TS_GO)
    code, out = _main(["report", str(root), "-f", "json", "-l", "typescript"], capsys)
    files = {entry["file"] for entry in json.loads(out.out)["files"]}
    assert "pkg/x/x.go" not in files and "src/a.ts" in files
    code, out = _main(["report", str(root), "-f", "json", "--language", "go"], capsys)
    files = {entry["file"] for entry in json.loads(out.out)["files"]}
    assert "pkg/x/x.go" in files


# ---------- 47. directory mode and the pre-commit filter ----------

def test_directory_mode_lists_the_files_of_every_language_of_the_set(tmp_path, capsys):
    root = write_tree(tmp_path, TS_GO)
    code, out = _main(["check", str(root), "-f", "json"], capsys)
    assert "pkg/x/x.go" in out.out and "src/a.ts" in out.out
    code, out = _main(["report", str(root), "-f", "json"], capsys)
    assert "pkg/x/x.go" in {entry["file"] for entry in json.loads(out.out)["files"]}


def test_directory_mode_applies_the_h_rule(tmp_path, capsys):
    root = write_tree(tmp_path, PY_CPP)
    guard = Headrace(str(root))
    assert guard.languages == ("python", "cpp") and "native" in guard.cpp_roots
    paths, _ = core_directory_listing._code_files_under(root, root, guard.languages, None, manifests=True, gitignore=None,
                                              cpp_roots=guard.cpp_roots)
    assert "native/x.cc" in paths and "native/x.h" in paths and "app/a.py" in paths
    assert "objc/z.h" not in paths
    code, out = _main(["check", str(root), "-f", "json"], capsys)
    assert "native/x.h" in out.out and "objc/z.h" not in out.out
    code, out = _main(["report", str(root), "-f", "json"], capsys)
    files = {entry["file"] for entry in json.loads(out.out)["files"]}
    assert "native/x.h" in files and "objc/z.h" not in files


def test_the_checked_file_rule_takes_the_set():
    assert core_directory_listing._is_checked_file("a/x.go", ("typescript", "go"))
    assert not core_directory_listing._is_checked_file("a/x.go", ("typescript",))
    assert core_directory_listing._is_checked_file("ios/Package.swift", ("python", "swift"))
    assert not core_directory_listing._is_checked_file("ios/Package.swift", ("python",))
    assert core_directory_listing._is_checked_file("native/x.h", ("python", "cpp"), ("native",))
    assert not core_directory_listing._is_checked_file("objc/z.h", ("python", "cpp"), ("native",))
    # a string, as before
    assert core_directory_listing._is_checked_file("Package.swift", "swift")
    assert core_directory_listing._is_checked_file("a.py", "python")


def _git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.mark.parametrize("staged", [True, False])
def test_pre_commit_checks_the_files_of_every_language_of_the_set(tmp_path, monkeypatch, staged):
    root = write_tree(tmp_path, {**TS_GO, **{"native/CMakeLists.txt": "project(n)\n",
                                             "native/x.cc": "int f() { return 1; }\n"}})
    _git(root, "init", "-q")
    _git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "base")
    write_tree(root, {"pkg/x/y.go": "package x\n\nfunc G() int { return 2 }\n", "src/b.ts": "export const b = 2;\n",
                      "native/y.h": "int y();\n", "objc/z.h": "int z(void);\n"})
    _git(root, "add", "-A")
    if not staged:
        write_tree(root, {"pkg/x/y.go": "package x\n\nfunc G() int { return 3 }\n",
                          "src/b.ts": "export const b = 3;\n", "native/y.h": "int y(int);\n",
                          "objc/z.h": "int z(int);\n"})
    monkeypatch.chdir(root)
    seen = []
    monkeypatch.setattr(cli_commands, "_check_committed_files",
                        lambda guard, r, files, blobs, s, *rest: seen.extend(files) or [])
    assert cli_commands.run_pre_commit(staged=staged) == 0
    assert "pkg/x/y.go" in seen and "src/b.ts" in seen
    assert "objc/z.h" not in seen


# ---------- 48. report: one language as today, then several ----------

def _report(root, fmt, capsys):
    code, out = _main(["report", str(root), "-f", fmt], capsys)
    return out.out


def test_report_with_one_language_is_as_today(tmp_path, capsys):
    """Characterisation pin: one language keeps the Language line and the summary keys of today"""
    root = write_tree(tmp_path / "py", PY_ONLY)
    markdown = _report(root, "markdown", capsys)
    assert "- **Language**: python\n" in markdown
    assert "Languages" not in markdown and "Sub-projects" not in markdown
    html = _report(root, "html", capsys)
    assert "<p><strong>Language</strong>: python</p>" in html and "Sub-projects" not in html
    summary = json.loads(_report(root, "json", capsys))["summary"]
    assert list(summary) == ["total_files", "total_functions", "total_violations", "total_cycles", "go_ahead",
                             "failed_files", "max_risk_score", "verdict", "files_checked", "files_not_checked",
                             "unread_sources"]  # unread_sources: ruling S1; verdict and the counts: ruling RV3
    # a one-language repository with sub-projects lists none either
    go_root = write_tree(tmp_path / "go", {"go.mod": "module example.com/m\n\ngo 1.21\n", "m.go": "package m\n",
                                           "tools/go.mod": "module example.com/t\n\ngo 1.21\n",
                                           "tools/t.go": "package t\n"})
    markdown = _report(go_root, "markdown", capsys)
    assert "- **Language**: go\n" in markdown and "Sub-projects" not in markdown
    assert "Sub-projects" not in _report(go_root, "html", capsys)


def test_report_with_several_languages_names_them_and_the_sub_projects(tmp_path, capsys):
    root = write_tree(tmp_path, TS_GO)
    markdown = _report(root, "markdown", capsys)
    assert "- **Languages**: typescript (primary), go\n" in markdown
    assert "- **Language**:" not in markdown
    assert "## Sub-projects\n" in markdown
    assert "| go | pkg/x | pkg/x/go.mod |" in markdown
    html = _report(root, "html", capsys)
    assert "<p><strong>Languages</strong>: typescript (primary), go</p>" in html
    assert "<h2>Sub-projects</h2>" in html and "<td>pkg/x/go.mod</td>" in html
    summary = json.loads(_report(root, "json", capsys))["summary"]
    assert summary["languages"] == {"typescript": 1, "go": 1}
    assert summary["subprojects"] == {"go": 1}


# ---------- 49. check_dependency ----------

GO_LAYERS = {
    **TS_GO,
    "pkg/y/go.mod": "module example.com/y\n\ngo 1.21\n\nrequire example.com/x v0.0.0\n\nreplace example.com/x => ../x\n",
    "pkg/y/y.go": "package y\n\nimport \"example.com/x\"\n\nfunc G() int { return x.F() }\n",
    ".headrace/rules.yaml": "layers:\n  - name: low\n    pattern: 'pkg/x/**'\n    forbidden_dependencies: [high]\n"
                         "  - name: high\n    pattern: 'pkg/y/**'\n    forbidden_dependencies: [low]\n",
}


def test_check_dependency_uses_the_checker_of_the_source_language(tmp_path):
    from headrace.tools.check_tools import CheckDependencyTool
    guard = Headrace(str(write_tree(tmp_path, GO_LAYERS)))
    asked = []
    real = guard.checker_for
    guard.checker_for = lambda path: asked.append(path) or real(path)
    result = CheckDependencyTool().execute_tool(guard, {"source": "pkg/y/y.go", "target": "example.com/x"})
    assert asked and asked[0] == "pkg/y/y.go"
    assert result["target_layer"] == "low" and result["is_forbidden"] is True


def test_check_dependency_passes_the_importer_and_the_links(tmp_path, monkeypatch):
    from headrace.tools import check_tools
    guard = Headrace(str(write_tree(tmp_path, GO_LAYERS)))
    calls = []
    real = check_tools.go_package_dir

    def spy(*args, **kwargs):
        calls.append(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(check_tools, "go_package_dir", spy)
    check_tools.CheckDependencyTool().execute_tool(guard, {"source": "pkg/y/y.go", "target": "example.com/x"})
    assert calls and calls[0]["importer"] == "pkg/y/y.go"
    assert calls[0]["links"] == guard.project_map["go_links"]


# ---------- 50. safe_write ----------

def test_safe_write_writes_a_file_of_another_language_of_the_set(tmp_path):
    from headrace.enforcement import EnforcementLayer
    root = write_tree(tmp_path, TS_GO)
    layer = EnforcementLayer(str(root))
    result = layer.safe_write("pkg/x/z.go", "package x\n\nfunc Z() int { return 3 }\n")
    assert result.get("rejection_kind") != "file_type", result
    assert (root / "pkg/x/z.go").exists()
    refused = EnforcementLayer(str(write_tree(tmp_path / "py", PY_ONLY))).safe_write("pkg/z.go", "package z\n")
    assert "only code files can be written" in str(refused)


# ---------- 51. rules check and init ----------

def test_rules_check_scans_the_set_of_the_language_key(tmp_path):
    from headrace.cli_commands import lint_rules
    files = {**PY_ONLY, "svc/m.go": "package m\n",
             ".headrace/rules.yaml": "layers:\n  - name: svc\n    pattern: 'svc/**'\n    forbidden_dependencies: []\n"}
    root = write_tree(tmp_path, files)
    warning = ("warning", "layer 'svc': pattern 'svc/**' matches no scanned file")
    assert warning in [(f["level"], f["message"]) for f in lint_rules(root)]
    write_tree(root, {".headrace/rules.yaml": "language: [python, go]\n"
                                            "layers:\n  - name: svc\n    pattern: 'svc/**'\n"
                                            "    forbidden_dependencies: []\n"})
    assert warning not in [(f["level"], f["message"]) for f in lint_rules(root)]


def test_rules_check_scans_the_detected_set(tmp_path):
    from headrace.cli_commands import lint_rules
    files = {**TS_GO, ".headrace/rules.yaml": "layers:\n  - name: x\n    pattern: 'pkg/x/**'\n"
                                            "    forbidden_dependencies: []\n"}
    findings = [(f["level"], f["message"]) for f in lint_rules(write_tree(tmp_path, files))]
    assert not any("matches no scanned file" in m for _, m in findings), findings


def test_init_leaves_the_layers_of_a_go_sub_project_to_the_user(tmp_path):
    """The layer directories inside the Go module of a TypeScript project are no layers of the inferred rules: the
    layers of a sub-project of another family are added by hand (end-to-end campaign 1, P-012, which replaces the
    earlier inference of pkg/x/services/** and pkg/x/models/** here), while the TypeScript layer stays"""
    root = write_tree(tmp_path, {**TS_GO, "pkg/x/services/s.go": "package services\n",
                                 "pkg/x/models/m.go": "package models\n", "src/services/b.ts": "export const b = 1;\n"})
    rules = Headrace(str(root)).generate_rules()
    patterns = {layer["name"]: layer["pattern"] for layer in rules["layers"]}
    assert patterns == {"services": "src/services/**"}


# ---------- 52. the MCP keys and the log ----------

def test_scan_project_returns_the_language_set_keys(tmp_path):
    from headrace.tools.scan_tools import ScanProjectTool
    result = ScanProjectTool().execute_tool(Headrace(str(write_tree(tmp_path, TS_GO))), {"detail": "full"})
    assert result["project_languages"] == ["typescript", "go"]
    assert result["subprojects"]["roots"]["go"][0]["root"] == "pkg/x"
    assert result["go_links"] == {"workspaces": {}, "replaces": {}}


def test_dependency_report_gains_the_keys_with_several_languages_only(tmp_path):
    from headrace.tools import get_all_tools
    tool = next(t for t in get_all_tools() if t.get_name() == "dependency_report")
    several = tool.execute_tool(Headrace(str(write_tree(tmp_path / "two", TS_GO))), {})
    assert several["languages"] == {"typescript": 1, "go": 1} and several["subprojects"] == {"go": 1}
    one = tool.execute_tool(Headrace(str(write_tree(tmp_path / "one", PY_ONLY))), {})
    assert "languages" not in one and "subprojects" not in one


def test_the_server_log_names_the_languages(tmp_path):
    from headrace.mcp_server import languages_log_line
    assert languages_log_line(Headrace(str(write_tree(tmp_path / "one", PY_ONLY)))) == "Language: python"
    assert languages_log_line(Headrace(str(write_tree(tmp_path / "two", TS_GO)))) == \
        "Languages: typescript (primary), go"
