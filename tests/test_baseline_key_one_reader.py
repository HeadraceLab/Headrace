"""The rules key baseline has one reader (line R-B of 2026-12-12, the lead's ruling 6; config_keys.LOADERS says
"baseline.baseline_setting, at each use"): where the place of the baseline file is decided, baseline.baseline_path,
and the functions of baseline.py built on it. Before, headrace baseline took the key's file raw when the key was
switched off (cli_baseline._target_file: `(raw or {}).get("file")`), so a key that reads no baseline still chose the
file the command replaced, un-normalised and unchecked.

The guard reads every module of src/headrace with ast. A value read from a configuration mapping by the key
"baseline" (`config.get("baseline")`, `self.config["baseline"]`, any receiver whose code names a config) is used only
as the argument of one of READERS, either in place or through a name bound to it whose every use is such an argument.
A result's own "baseline" field (`result.__dict__.get("baseline")`, the counts) is no rules key and is not found."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "src" / "headrace"
# The functions of baseline.py that read the key (baseline_path decides the place; the others are built on it)
READERS = {"baseline_setting", "baseline_path", "names_a_file"}


def _called(node) -> str:
    func = node.func
    return func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""


def _reads_the_key(node) -> bool:
    """`<config>.get("baseline")` or `<config>["baseline"]` where the receiver's code names a config"""
    if isinstance(node, ast.Call) and _called(node) == "get" and isinstance(node.func, ast.Attribute):
        receiver, key = node.func.value, node.args[0] if node.args else None
    elif isinstance(node, ast.Subscript):
        receiver, key = node.value, node.slice
    else:
        return False
    return (isinstance(key, ast.Constant) and key.value == "baseline" and "config" in ast.unparse(receiver)
            and "__dict__" not in ast.unparse(receiver))


def _parents(tree):
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
    return parents


def _an_argument_of_a_reader(node, parents) -> bool:
    parent = parents.get(node)
    return isinstance(parent, ast.Call) and _called(parent) in READERS and node in parent.args


def _function_of(node, parents):
    while node is not None and not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)):
        node = parents.get(node)
    return node


def wrong_reads(source: str, module: str = "<snippet>") -> list:
    """(module, line, code) of every read of the key whose value reaches anything but a reader"""
    tree = ast.parse(source)
    parents = _parents(tree)
    wrong = []
    for node in ast.walk(tree):
        if not _reads_the_key(node) or _an_argument_of_a_reader(node, parents):
            continue
        parent = parents.get(node)
        if isinstance(parent, ast.Assign) and len(parent.targets) == 1 and isinstance(parent.targets[0], ast.Name):
            name = parent.targets[0].id
            uses = [use for use in ast.walk(_function_of(parent, parents))
                    if isinstance(use, ast.Name) and use.id == name and isinstance(use.ctx, ast.Load)]
            if uses and all(_an_argument_of_a_reader(use, parents) for use in uses):
                continue
        wrong.append((module, node.lineno, ast.unparse(parents.get(node, node))))
    return wrong


def test_the_key_reaches_nothing_but_its_readers():
    wrong = []
    for path in sorted(PACKAGE.rglob("*.py")):
        wrong += wrong_reads(path.read_text(encoding="utf-8"), path.relative_to(PACKAGE).as_posix())
    assert wrong == []


def test_the_finder_finds_each_form_and_leaves_a_result_s_counts():
    found = wrong_reads(
        "def a(guard):\n    raw = guard.config.get('baseline')\n    rel = baseline_setting(raw)\n"
        "    return rel or (raw or {}).get('file')\n"
        "def b(self):\n    return self.config['baseline'].get('file')\n"
        "def c(config):\n    return isinstance(config.get('baseline'), dict)\n")
    assert sorted(line for _, line, _ in found) == [2, 6, 8]
    assert wrong_reads(
        "def d(guard):\n    raw = guard.config.get('baseline')\n    return baseline_setting(raw), names_a_file(raw)\n"
        "def e(self):\n    return baseline_path(self.config.get('baseline'))\n"
        "def f(result):\n    return result.__dict__.get('baseline')\n") == []
