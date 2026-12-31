"""docs/API.md agrees with the code.

The eighth review round on 2026-10-30 found a number of places where the document did not match the code: statements
that were too broad ("file path parameters are always ... and absolute paths inside the project are also accepted",
checkers "apply to Python and JS/TS files", "construction and read-only operations do not write files"), missing
conditions (the source of the pass threshold, `import_rules` skipping rules with the same name, `get_enforcement`
not keeping callbacks after switching projects), and incomplete signatures (`benchmark_checker`, `safe_read_text`,
`get_logger`, `visualize_dependencies`).

- The wording table guards each corrected statement: the old wording no longer appears and the new wording does (the
  ids refer to the review record);
- where the code can be compared cheaply, there are further assertions: the documented signatures and defaults, and the
  actual behavior behind each new statement.
"""
import ast
import inspect
import re
from pathlib import Path

import pytest

from headrace import EnforcementLayer, Headrace
from headrace import utils
from headrace.benchmark import benchmark_checker
from headrace.checker import (
    DependencyChecker, DuplicationChecker, NamingChecker, SizeChecker, TestCoverageChecker,
)
from headrace.config import enforcement_config_path
from headrace.graph_json import find_cycles
from headrace.visualization import mermaid_id, mermaid_label

ROOT = Path(__file__).resolve().parents[1]
DOC = "docs/API.md"


def _doc(rel=DOC):
    return (ROOT / rel).read_text(encoding="utf-8")


# ---------- Wording: (id, wording that must no longer appear or None, wording that must appear or None) ----------

WORDING = [
    # H02, X04: exceptions to the path parameter rule, and what config_path and import/export files resolve against
    ("H02", "File path parameters are always relative to the project root",
     "Path parameters that point to files in the project (such as `file_path`) are relative to the project root, and "
     "absolute paths inside the project are also accepted"),
    ("H02", "the exceptions are `check_bytes` and checkers used on their own, which",
     "the exceptions are `check_bytes`, checkers used on their own, `update_cache` and `get_cached_result` of "
     "`IncrementalScanner`, and `ImportResolver`, which must be given project-relative paths and use them literally"),
    ("H02", "All returned paths are project-relative", "Paths in check, scan, and analysis results are project-relative, in POSIX form"),
    ("H02", None, "`resolve_in_project`, `safe_write_text`, and `safe_mkdir` return absolute paths"),
    ("H02", None, "and the same applies to the file paths for importing and exporting rules (`export_rules` and "
                  "`import_rules` of `TeamCollaboration`, `export_config` and `import_config` of `RuleUI`)"),
    ("H02", None, "in the result for a path error, `file` may be the path exactly as the caller gave it"),
    ("H02", None, "A relative `config_path` (`Headrace`, `ConfigManager`, `EnforcementLayer`) is resolved against "
                  "the process's current directory (see section 1 of CONFIG.md)"),
    ("X04", None, "When used on their own, they must be given file paths relative to the project root (convert an "
                  "absolute path inside the project first with `headrace.utils.to_project_relpath(project_path, path)`)"),
    ("X04", None, "checkers use the project-relative path to determine the file's layer and whether it is a test file, "
                  "and to tell the file apart from the other files in the scan results"),
    # M26, superseded by D3 of 2026-11-12: every project_path takes a str or an os.PathLike
    # (tests/test_api_project_path_forms.py)
    ("M26", "`project_path` must be a `Path`",
     "Detects the language from the marker files in the project root; `project_path` is a string or an `os.PathLike`"),
    ("M26", "`ConfigManager`, `ProjectScanning`, `IncrementalScanner`, and `detect_language` must be passed a `Path`",
     "every `project_path` accepts a string or any `os.PathLike`, such as a `pathlib.Path`"),
    # M14: which methods scan first and write the cache in the project
    ("M14", "so the first such call creates this directory as well",
     "`check_bytes`, `skipped_checks`, `suggest_refactoring`, `get_dependency_report`, and `visualize`, also scan first, so "
     "when the project has source files, the first such call creates this directory as well"),
    # skipped_checks: the list is the check's own (the designer's answer I2 (a) of 2026-12-25), in place of the measured
    # table of where the two differed and of every sentence that said it by hand
    ("words3", "The two answers can differ, either way",
     "The `skipped_checks` of the check of `code` as the content of `file_path`: what that check would leave out."),
    ("words1-6", "None of these commands gives the line of content the scan cannot read",
     "The line of content the scan cannot read is carried only where the recheck does not give it itself"),
    ("M14", "Construction and read-only operations do not write files in the project",
     "`check_naming` and `get_sync_status` neither scan nor write files, and neither does `generate_rules` with "
     "`proposals` false when the directory names give a layer that forbids another or `layers_from` is `names`; with "
     "`proposals` true (the default), for its proposals, and with `layers_from` `graph`, and with `auto` (the default) "
     "when the directory names give no layer that forbids anything, it scans the project first"),
    # M15: the source of the pass threshold
    ("M15", "Pass threshold (default 60, from `enforcement.json`)",
     "the lowest threshold among the blocking `pre-write` enforcement rules, read from `.headrace/enforcement.json` or, "
     "when that file does not exist, from the `enforcement` section of `.headrace/rules.yaml`"),
    # L26: path errors of check_new_code
    ("L26", "When the path is outside the project directory",
     "When the path is empty, is outside the project directory, points to a directory (the project root, "
     "an existing directory, or a path ending in `/`, `/.`, or `/..`)"),
    # X01: check_bytes takes only project-relative paths
    ("X01", "`file_path` is taken literally",
     "`file_path` must be a project-relative path, which is taken literally and only normalized lexically; resolving "
     "`file_path` reads nothing but the `.gitignore` files of its ancestors that are real directories"),
    ("X01", "when it is empty, absolute, or outside the project directory, the result is",
     "when it is empty, absolute, outside the project directory, or normalizes to the project root itself, "
     "the result is an error-level `path` violation with a risk score of 100"),
    # L27: force has no effect in scan_incremental
    ("L27", None, "(same as accessing `project_map`; `force` has no effect)"),
    # M16: in generate_rules only layers is inferred
    ("M16", "Inferred rules: `layers`, `naming`, `size`",
     "A starting point for a rules file: `layers` is inferred from directory names (`layers_from=\"names\"`)"),
    ("M16", None, "And `naming` and `size` are the current naming rules and size limits; returns the result only and "
     "does not write files"),
    # X02: visualize returns a Mermaid diagram wrapped in a Markdown code block
    ("X02", "returns Mermaid text",
     "returns the Mermaid diagram wrapped in a Markdown code block: the first line is the opening fence with the "
     "language tag `mermaid`, and the last line is the closing fence"),
    # L28: title of visualize_dependencies has a default
    ("L28", "`visualize_dependencies(title)`", "`visualize_dependencies(title=...)`"),
    # L29: when the reason is empty, message uses the type name as the reason; M17: references and parentheses
    ("L29", "does not include the type name (see section 7",
     "except that the type name serves as the reason when the reason is empty"),
    ("M17", "and system errors do not include absolute paths, for example",
     "for operating-system errors, the reason does not include absolute paths. Examples are"),
    ("M17", "more than 256 segments; parsing memory",
     "more than 256 segments (parsing memory grows with the square of the number of segments)`"),
    # L30: with auto sync on, the scan_project inside export still syncs
    ("L30", "(it does not read the external graph or write the sync marker",
     "once `enable_auto_sync` is on, the `scan_project()` call inside it still runs its usual sync"),
    # X03: get_sync_status refers to the external graph.json
    ("X03", None, "`graph_json_exists` and `graph_json_time` (the external graph.json, that is, `.headrace/external-graph.json`)"),
    ("X03", None, "`sync_marker_exists` and `sync_time` (the sync marker `.headrace/.sync_marker`)"),
    ("X03", None, "`needs_sync` (whether the external graph.json is newer than the sync marker)"),
    # H03: checkers handle code by the language they were created with
    ("H03", "apply to Python and JS/TS files and return an empty list for other files",
     "take the language of the code from the `language` they were created with, not from the file extension"),
    ("H03", None, "a checker created with `language=\"python\"` may return an error-level `parse_error` violation for "
                  "JS code or documentation text"),
    # L31: only the four checks that parse Python code take tree
    ("L31", "The check methods for Python all accept",
     "The `check` methods that parse Python code (those of `NamingChecker`, `DependencyChecker`, `DuplicationChecker`, "
     "and `SizeChecker`) all accept the optional parameter `tree`"),
    # L32, L33: the replacement in mermaid_id and the brackets of mermaid_label
    ("L32", "so different names get different ids",
     "so names that become identical after replacement (such as `a/b.py` and `a-b.py`) still get different ids"),
    ("L33", "a quoted node label", "returns the label of a rectangular node in the form `[\"…\"]`"),
    # M18: find_cycles goes through the smallest node
    ("M18", "gives one shortest cycle for each strongly connected component",
     "gives the shortest cycle through the component's node with the smallest id"),
    # M19: a single enforcement layer instance per process
    ("M19", "reuses the same instance for the same project and keeps the registered callbacks",
     "the process keeps a single instance: consecutive calls for the same project reuse it and keep the registered "
     "callbacks"),
    ("M19", None, "so returning to the first project later also gives a new instance without the callbacks registered "
                  "earlier"),
    # X05, M20 (document part): the pass threshold follows the Headrace instance
    ("X05", "exempt files are determined by the Headrace instance according to the project's own source",
     "the pass threshold and exempt files are still determined by the `Headrace` instance from the project's own source, "
     "and the pre-write check still blocks at that pass threshold"),
    ("M20", None, "Raising a rule's threshold does not relax the pass threshold of the `Headrace` instance"),
    # M21: references to CONFIG point to CONFIG.md
    ("M21", None, "see section 8 of CONFIG.md"),
    # L34, L35, L36: the risk score, spelling and scope of force in safe_write
    ("L34", None, "for `failed`, the risk score of the pre-write check (0 when no pre-write check ran, for example with "
                  "`force=True` or when the content cannot be encoded as UTF-8)"),
    ("L35", "re-check", "the post-write recheck"),
    ("L36", "restrictions (code files only", "(no paths outside the project directory, code files only"),
    # M22, X06: callback events and values of rule
    ("M22", "`path_confinement`, `hidden_path`", "`path_confinement`, `directory_path`, `hidden_path`"),
    ("X06", "and the callback receives a dictionary: `on_block`",
     "registers a callback for an event; the callback receives a dictionary. The events are `on_block`"),
    # X07: action_taken's fourth value; the recheck runs after every write, so it is never empty (step 2 of the result
    # design)
    ("X07", None, "\"blocked\", \"warned\", \"passed\", or \"not_checked\" (a file no check ran for)"),
    # M23: loaded_from is determined lazily
    ("M23", None, "(this and the next two attributes are set when config is first accessed)"),
    # X08, L37: the two sources of enforcement_config_path
    ("X08", "(the source file of the enforcement layer configuration; None when neither exists)",
     "(the source file of the enforcement layer configuration: `.headrace/enforcement.json`, or `.headrace/rules.yaml` when "
     "the former does not exist; None when neither exists)"),
    # L38, M24: the cache
    ("L38", None, "# default .headrace/cache; when given, it must also be a Path"),
    ("M24", "returns the entry only if its signature is valid",
     "returns the entry only if it is trusted (recorded in this process, or read from disk with a valid signature)"),
    ("L39", "limit settings in this way (", "This is how `ProjectScanning` records parse failures"),
    # X09, L40, M25, X10: team rules
    ("X09", "and `NotADirectoryError` when it is a regular file",
     "The constructor raises `FileNotFoundError` when the project path does not exist, and `NotADirectoryError` when it "
     "exists but is not a directory (for example, a regular file)"),
    ("M25", "`import_rules` either imports everything or writes nothing",
     "`import_rules` adds only new rules and keeps existing rules with the same name unchanged; it writes only when "
     "every rule in the file is valid, and otherwise writes nothing"),
    ("X10", "are either both updated or both left as they were",
     "if the restore also fails, the instance becomes read-only and `load_error` states that the two files are inconsistent"),
    # L42: validate_arguments returns all problems at once
    ("L42", "a description of the problem with the arguments", "a description of the problems with the arguments"),
    # X11: overwrite=False does not go through a temporary file
    ("X11", None, "Writes atomically inside `root` (to a temporary file in the same directory that then replaces the target)"),
    ("X11", None, "creates and writes the target directly (without a temporary file) only when it does not exist yet"),
]


def _wording_ids():
    ids, seen = [], {}
    for finding, _, _ in WORDING:
        seen[finding] = seen.get(finding, 0) + 1
        ids.append(finding if seen[finding] == 1 else f"{finding}-{seen[finding]}")
    return ids


@pytest.mark.parametrize("finding, stale, fresh", WORDING, ids=_wording_ids())
def test_api_wording(finding, stale, fresh):
    text = _doc()
    if stale:
        assert stale not in text, f"{finding}: {DOC} still has the old wording {stale!r}"
    if fresh:
        assert fresh in text, f"{finding}: {DOC} is missing {fresh!r}"


def test_api_refers_to_config_by_section():
    """M21: references to CONFIG name a section of CONFIG.md (plain-text references are not caught by the link
    checks)."""
    text = _doc()
    assert re.search(r"section \d+ of CONFIG\.md", text)


# ---------- Documented signatures match the code (L28, L41, L43, L44, etc.) ----------

SIGNATURES = [
    ("visualize_dependencies(title=...)", Headrace.visualize_dependencies),
    ("visualize(chart_type=\"dependencies\", title=...)", Headrace.visualize),
    ("scan_incremental(force=False)", Headrace.scan_incremental),
    ("sync(action=\"status\", force=False)", Headrace.sync),
    ("check_new_code(file_path, code)", Headrace.check_new_code),
    ("check_bytes(file_path, data)", Headrace.check_bytes),
    ("register_callback(event, callback)", EnforcementLayer.register_callback),
    ("benchmark_checker(checker, test_codes, name=\"Checker\", iterations=10)", benchmark_checker),
    ("safe_write_text(root, path, text, encoding=\"utf-8\", overwrite=True)", utils.safe_write_text),
    ("safe_read_text(root, path, encoding=\"utf-8\")", utils.safe_read_text),
    ("write_log(msg, level=\"info\", own_lines=\"\")", utils.write_log),
    ("get_logger(name=\"headrace\")", utils.get_logger),
    ("detect_language(project_path, *, gitignore)", utils.detect_language),
    ("enforcement_config_path(project_path)", enforcement_config_path),
    ("find_cycles(edges)", find_cycles),
    ("mermaid_id(name)", mermaid_id),
    ("mermaid_label(text)", mermaid_label),
]


def _code_params(func):
    params = []
    for p in inspect.signature(func).parameters.values():
        if p.name == "self":
            continue
        params.append((p.name, p.default))
    return params


def _doc_params(signature):
    inner = signature[signature.index("(") + 1:signature.rindex(")")]
    # a bare * marks the keyword-only parameters after it and is no parameter itself
    return [part.strip() for part in inner.split(",") if part.strip() != "*"] if inner.strip() else []


@pytest.mark.parametrize("signature, func", SIGNATURES, ids=[s.split("(")[0] for s, _ in SIGNATURES])
def test_documented_signature_matches_code(signature, func):
    assert "`" + signature in _doc(), f"{DOC} should give the full signature {signature}"
    documented = _doc_params(signature)
    actual = _code_params(func)
    assert len(documented) == len(actual), f"{signature} has a different number of parameters from the code: {actual}"
    for text, (name, default) in zip(documented, actual):
        doc_name, has_default, doc_default = text.partition("=")
        assert doc_name == name, f"{signature}: parameter name {doc_name} differs from {name} in the code"
        assert has_default == ("=" if default is not inspect.Parameter.empty else ""), f"{signature}: whether {name} has a default does not match the code"
        if has_default and doc_default != "...":
            assert ast.literal_eval(doc_default) == default, f"{signature}: the default of {name} should be {default!r}"


def test_only_python_parsing_checks_take_tree():
    """L31: tree is accepted by the four checks that parse Python code; TestCoverageChecker.check has no such parameter."""
    for cls in (NamingChecker, DependencyChecker, DuplicationChecker, SizeChecker):
        assert "tree" in inspect.signature(cls.check).parameters, cls.__name__
    assert "tree" not in inspect.signature(TestCoverageChecker.check).parameters


# ---------- Three additions after the merge (same kind as L30 and H01) ----------

def test_export_comment_says_the_export_itself_does_not_sync():
    """The comment in the SyncManager.export example agrees with L30: the export itself does not read the external
    graph or write the sync marker (with auto sync on, scan_project syncs as usual)."""
    line = next(text for text in _doc().splitlines() if "manager.export(guard)" in text)
    assert "the export itself does not read the external graph or write the sync marker" in line


def test_get_enforcement_signature_shows_default_project_path():
    import inspect
    from headrace.enforcement import get_enforcement
    assert inspect.signature(get_enforcement).parameters["project_path"].default == "."
    assert '`get_enforcement(project_path=".", guard=None)`' in _doc(), DOC



def test_returned_paths_of_utility_functions_are_absolute(tmp_path):
    """H02 narrows "returned paths": resolve_in_project returns an absolute path inside the project."""
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    resolved = utils.resolve_in_project(root, "src/a.py")
    assert Path(resolved).is_absolute()
