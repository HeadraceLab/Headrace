"""Invariant 3 over every writer (the lead's ruling on the third look's L1 and N3, class B): each sync action asks
about every path it writes, from one tuple the writer and the asking share (the export, the sync marker, and
.headrace/.gitignore when none exists); RuleUI.export_config and TeamCollaboration.export_rules ask first like every
other writer of the API; and an AST scan of the package finds every place that writes a file (round 6's L1, class B:
the primitives themselves, os.open with a writing flag, os.write, an opener with a writing mode in any position,
Path.touch, links and renames, not the forms the package happens to use), each either asking first (through the
writer that reaches it) or listed with its reason: a place the list does not hold fails.

No provider runs here."""
import ast
import sys
from pathlib import Path

import pytest
import yaml

from conformance.entry_calls import tool

PY = sys.executable
PACKAGE = Path(__file__).resolve().parents[1] / "src" / "headrace"


def _project(root, protect):
    (root / "tools").mkdir(parents=True, exist_ok=True)
    (root / "tools" / "review.py").write_text("VALUE = 1\n", encoding="utf-8")
    (root / "src").mkdir(exist_ok=True)
    (root / "src" / "a.py").write_text("A = 1\n", encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    rules = {"second_opinion": {"name": "reviewer", "command": [PY, "-I", "tools/review.py"], "protect": protect}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    return root


@pytest.mark.parametrize("name, arguments", [("sync_export", {}), ("sync_auto", {"force": True})])
def test_a_closed_gitignore_refuses_the_sync_that_would_write_it(tmp_path, name, arguments):
    root = _project(tmp_path / "p", ["tools/**", ".headrace/.gitignore"])
    answer = tool(root, name, arguments)
    assert answer.get("success") is False and ".headrace/.gitignore" in answer.get("message", ""), answer
    assert not (root / ".headrace" / ".gitignore").exists() and not (root / ".headrace" / "graph.json").exists()


def test_a_closed_sync_marker_refuses_sync_auto(tmp_path):
    """r-16: the marker is a path sync_auto writes"""
    root = _project(tmp_path / "p", ["tools/**", ".headrace/.sync_marker"])
    answer = tool(root, "sync_auto", {"force": True})
    assert answer.get("success") is False and ".headrace/.sync_marker" in answer.get("message", ""), answer
    assert not (root / ".headrace" / ".sync_marker").exists()


@pytest.mark.parametrize("writer", ["rule_ui", "team"])
def test_the_api_s_exporters_ask_first(tmp_path, writer):
    root = _project(tmp_path / "p", ["tools/**"])
    target = root / "tools" / "review.py"
    if writer == "rule_ui":
        from headrace.rule_ui import RuleUI
        written = RuleUI(str(root)).export_config(str(target))
    else:
        from headrace.team import TeamCollaboration
        written = TeamCollaboration(str(root)).export_rules(str(target))
    assert written is False
    assert target.read_text(encoding="utf-8") == "VALUE = 1\n"


# ---------- the AST scan: every place of the package that writes a file ----------

_HELPERS = {"write_text", "write_bytes", "safe_write_text", "write_text_in_dir", "_replace_in_dir"}
# (module, function) -> why it writes without asking, or "asks: <the writer that asks before reaching it>"
SITES = {
    ("cache_keys.py", "_create_key"): "the own cache's key, under HEADRACE_KEY_DIR or .headrace/cache (no output)",
    ("cli_baseline.py", "_write"): "headrace baseline: a person's command",
    ("cli_pipe_closed.py", "quiet_stdout"): "os.open of the null device, put on standard output's descriptor: no file",
    ("cli_init.py", "init_project"): "headrace init: a person's command",
    ("cli_output_file.py", "write_output"): "report --output: a person's command",
    ("cli_output_file.py", "_opened"): "report and visualize --output: a person's command (write_output's file, opened)",
    ("core_second_opinion_run.py", "_Pipes._write"): "os.write of the request to the program's standard input: a pipe",
    ("enforcement.py", "EnforcementLayer.safe_write"): "asks: EnforcementLayer.safe_write",
    ("hooks.py", "GitHooks.install"): "headrace hooks install: a person's command (.git/hooks)",
    ("hooks.py", "GitHooks.uninstall"): "headrace hooks uninstall: a person's command (.git/hooks)",
    ("rule_ui.py", "RuleUI.save_config"): "the rules file: a hidden path under .headrace that safe_write never writes",
    ("rule_ui.py", "RuleUI.export_config"): "asks: RuleUI.export_config",
    ("safe_io.py", "_replace_in_dir"): "the helper every listed writer goes through",
    ("safe_io.py", "write_text_in_dir"): "the helper every listed writer goes through",
    ("safe_io.py", "link_in_dir"): "the own history under .headrace/cache, kept beside the new one (no output)",
    ("safe_io.py", "ensure_cache_dir"): "the own cache (no output)",
    ("safe_io.py", "safe_write_text"): "the helper every listed writer goes through",
    ("incremental.py", "IncrementalScanner._save_cache"): "the own scan cache under .headrace/cache (no output)",
    ("parallel.py", "OptimizedCache._write_entry"): "the own cache under .headrace/cache (no output)",
    ("sync.py", "DataSync._ensure_gitignore"): "asks: SyncManager.export, auto_sync, scanned (WRITTEN_BY)",
    ("sync.py", "DataSync.export_graph_json"): "asks: SyncManager.export, auto_sync, scanned (WRITTEN_BY)",
    ("sync.py", "DataSync._touch_marker"): "asks: SyncManager.auto_sync, scanned (WRITTEN_BY)",
    ("team.py", "TeamCollaboration._commit"): "the team rules data under .headrace: a hidden path",
    ("team.py", "TeamCollaboration._restore_rules_file"): "the rules file: a hidden path under .headrace",
    ("team.py", "TeamCollaboration.export_rules"): "asks: TeamCollaboration.export_rules",
    ("trend.py", "_record"): "the own history under .headrace/cache (no output)",
}


_OPENERS = {"open", "fdopen", "ZipFile", "TarFile", "GzipFile"}  # open, io.open, os.fdopen, Path.open, gzip.open, ...
_WRITING_FLAGS = {"O_WRONLY", "O_RDWR", "O_CREAT", "O_APPEND", "O_TRUNC"}
_PRIMITIVES = {("os", "write"), ("os", "link"), ("os", "symlink"), ("os", "truncate"), ("os", "renames"),
               ("os", "replace"), ("os", "rename"), ("tempfile", "mkstemp"), ("tempfile", "NamedTemporaryFile"),
               ("sqlite3", "connect")}
_PATH_METHODS = {"touch", "symlink_to", "hardlink_to"}  # Path methods of no other common type
_ONE_ARGUMENT = {"rename", "replace"}  # Path.rename(target), Path.replace(target); str.replace takes two


def _writing_mode(node) -> bool:
    """A mode that writes, in any position or as mode=; a mode that is not a constant is taken to write"""
    values = list(node.args) + [word.value for word in node.keywords if word.arg == "mode"]
    for value in values:
        if isinstance(value, ast.Constant) and isinstance(value.value, str) and value.value and set(
                value.value) <= set("rwaxbt+U:gzbx2") and len(value.value) <= 6:
            if set(value.value) & set("wax+"):
                return True
        elif any(word.arg == "mode" for word in node.keywords) and value is not None and not isinstance(
                value, ast.Constant):
            return True
    return False


def _writes(node) -> bool:
    """Whether a call writes a file: the helpers, shutil's copies and moves, os's write primitives (os.open with a
    writing flag, os.write, links, renames), an opener with a writing mode in any position (open, io.open, os.fdopen,
    Path.open, ZipFile, ...), Path.touch, links, and a one-argument rename or replace (round 6's L1: the
    primitives themselves, not a list of the forms the package happens to use)"""
    func = node.func
    name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
    owner = getattr(getattr(func, "value", None), "id", "")
    if name in _HELPERS or (owner == "shutil" and name.startswith(("copy", "move"))) or (owner, name) in _PRIMITIVES:
        return True
    if owner == "os" and name == "open":
        flags = {getattr(sub, "attr", getattr(sub, "id", "")) for arg in node.args[1:2] for sub in ast.walk(arg)}
        return bool(flags & _WRITING_FLAGS) or not flags & {"O_RDONLY"}
    if name in _OPENERS:
        return _writing_mode(node)
    if isinstance(func, ast.Attribute) and (name in _PATH_METHODS or (
            name in _ONE_ARGUMENT and len(node.args) == 1 and not node.keywords and owner not in ("os",))):
        return True
    return False


def _sites():
    found = set()
    for path in sorted(PACKAGE.rglob("*.py")):
        stack = []

        class Visitor(ast.NodeVisitor):
            def visit_FunctionDef(self, node):
                stack.append(node.name)
                self.generic_visit(node)
                stack.pop()
            visit_AsyncFunctionDef = visit_ClassDef = visit_FunctionDef

            def visit_Call(self, node):
                if _writes(node):
                    found.add((path.relative_to(PACKAGE).as_posix(), ".".join(stack)))
                self.generic_visit(node)
        Visitor().visit(ast.parse(path.read_text(encoding="utf-8")))
    return {site for site in found if site[1]}


def test_every_place_that_writes_a_file_asks_first_or_is_listed_with_its_reason():
    found = _sites()
    assert sorted(found - set(SITES)) == [], "a place that writes a file and neither asks nor is listed"
    assert sorted(set(SITES) - found) == [], "a listed place that no longer writes"
