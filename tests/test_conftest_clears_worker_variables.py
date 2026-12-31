"""Test isolation clears every environment variable the package reads: a value set in the developer's own shell must
not reach the tests (see TOOL_ENV_VARS in conftest). Each HEADRACE_* name the package source holds as a string is either
cleared before each test or listed in NOT_CLEARED with the reason it is left alone. Besides names written whole in
quotes, the guard reads the syntax tree: the first argument of os.environ.get, os.getenv and the like (and the key of
os.environ[...]) built from string fragments, f-strings and module-level constants, and every string expression that
starts with HEADRACE_; a HEADRACE_ fragment such a first argument starts with but the guard cannot complete is named as it
stands."""
import ast
import re
from pathlib import Path

import conftest

SRC = Path(__file__).resolve().parent.parent / "src" / "headrace"
WORKER_OR_PARSE = re.compile(r"[\"'](HEADRACE_(?:TREE_SITTER|PARSE)_[A-Z0-9_]+)[\"']")
ANY_HEADRACE = re.compile(r"[\"'](HEADRACE_[A-Z0-9_]+)[\"']")
# Names the package holds as strings that test isolation does not clear, each with its reason
NOT_CLEARED = {
    "HEADRACE_KEY_DIR": "conftest points it at the session's temporary directory for the whole run, so the cache "
                      "signing key never lands in the real user cache directory",
    "HEADRACE_HOOK": "the here-document delimiter of the Git hook script, not an environment variable",
}


# Calls that read an environment variable named by their first argument, and the mappings read by key
ENV_READERS = {f"{prefix}{name}" for prefix in ("os.", "") for name in
               ("environ.get", "environ.setdefault", "environ.pop", "getenv")}
ENV_MAPPINGS = {"os.environ", "environ"}
NAME_TOKEN = re.compile(r"HEADRACE_[A-Z0-9_]*")


def _dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        head = _dotted(node.value)
        return f"{head}.{node.attr}" if head else None
    return None


def _fold(node, constants):
    """The string a string expression always has (fragments joined with +, f-strings, module-level constants), or
    None"""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _fold(node.left, constants), _fold(node.right, constants)
        return left + right if left is not None and right is not None else None
    if isinstance(node, ast.JoinedStr):
        parts = [_fold(part, constants) for part in node.values]
        return "".join(parts) if None not in parts else None
    if isinstance(node, ast.FormattedValue) and node.conversion == -1 and node.format_spec is None:
        return _fold(node.value, constants)
    if isinstance(node, ast.Name):
        return constants.get(node.id)
    return None


def _leading(node, constants):
    """The string a string expression always starts with, as far as it can be folded"""
    whole = _fold(node, constants)
    if whole is not None:
        return whole
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _leading(node.left, constants)
    if isinstance(node, ast.JoinedStr):
        lead = ""
        for part in node.values:
            folded = _fold(part, constants)
            if folded is None:
                return lead + (_leading(part, constants) or "")
            lead += folded
        return lead
    if isinstance(node, ast.FormattedValue) and node.conversion == -1 and node.format_spec is None:
        return _leading(node.value, constants)
    return ""


def _string_expressions(tree):
    """The string expressions of the tree that are not part of a larger one"""
    inner = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            inner.update((id(node.left), id(node.right)))
        elif isinstance(node, (ast.JoinedStr, ast.FormattedValue)):
            inner.update(id(child) for child in ast.iter_child_nodes(node))
    return [node for node in ast.walk(tree) if id(node) not in inner
            and isinstance(node, (ast.Constant, ast.BinOp, ast.JoinedStr))]


def _names_in_source(text, pattern=None):
    """The HEADRACE_ names a source holds: written whole in quotes (pattern, ANY_HEADRACE by default), or read from the
    syntax tree (see the module docstring); a name read from the tree counts when pattern matches it in quotes, and a
    fragment left incomplete (ending with _) counts whatever the pattern"""
    pattern = pattern or ANY_HEADRACE
    found = set(pattern.findall(text))
    tree = ast.parse(text)
    constants = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            target, value = node.targets[0].id, node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            target, value = node.target.id, node.value
        else:
            continue
        folded = _fold(value, constants)
        if folded is not None:
            constants[target] = folded
    names, fragments = set(), set()
    for node in _string_expressions(tree):
        token = NAME_TOKEN.match(_leading(node, constants) or "")
        if token and not token.group().endswith("_"):
            names.add(token.group())
    for node in ast.walk(tree):
        key = None
        if isinstance(node, ast.Call) and _dotted(node.func) in ENV_READERS and node.args:
            key = node.args[0]
        elif isinstance(node, ast.Subscript) and _dotted(node.value) in ENV_MAPPINGS:
            key = node.slice
        # A key that folds whole is a string expression or a module-level constant, read above
        token = NAME_TOKEN.match(_leading(key, constants) or "") if key is not None else None
        if token and _fold(key, constants) is None:
            fragments.add(token.group())
    found.update(name for name in names if pattern.findall(f'"{name}"'))
    found.update(fragments)
    return found


def _names_in_the_package(pattern):
    found = set()
    for path in SRC.rglob("*.py"):
        found.update(_names_in_source(path.read_text(encoding="utf-8"), pattern))
    return found


# ---------- names built by concatenation ----------

CONCATENATED = """
import os
from os import environ, getenv

PREFIX = "HEADRACE_"
SITTER = PREFIX + "TREE_SITTER_"
WIDTH_ENV = SITTER + "WIDTH"
ZETA_ENV = f"{PREFIX}ZETA"
KAPPA = f"{PREFIX}KAPPA_"
NU: str = PREFIX + "NU_"
RHO_ENV = f"{PREFIX!r}RHO"


def _number(name):
    return float(os.environ.get(name, ""))


def read(suffix):
    os.environ.get("HEADRACE_" + "ALPHA")
    os.getenv(PREFIX + "BETA", "")
    environ.get(f"{PREFIX}GAMMA")
    getenv(WIDTH_ENV)
    os.environ["HEADRACE_" "DELTA"]
    os.environ[PREFIX + "EPSILON_" + suffix]
    getenv(ZETA_ENV)
    getenv(KAPPA + "THETA")
    _number(PREFIX + "IOTA")
    getenv(NU + "XI")
    getenv(RHO_ENV)
    getenv(f"{PREFIX!r}SIGMA_{suffix}")
    getenv(f"{PREFIX}OMEGA_{suffix}")
    os.environ.setdefault(PREFIX + "LAMBDA_" + suffix, "")
    environ.pop(PREFIX + "MU_" + suffix, None)
    return os.environ.get("HEADRACE_" + suffix)
"""


def test_names_built_from_headrace_fragments_are_recognized():
    """A name passed to os.environ.get or os.getenv (or read as os.environ[...]) is recognized when it is built from
    string fragments and module-level constants (annotated ones included); a HEADRACE_ fragment the guard cannot
    complete there (os.environ.setdefault and os.environ.pop included, and the leading part of an f-string) is kept
    as it stands, so the guard names it rather than missing the variable, while a prefix that is always completed is
    not. A value formatted with a conversion (f"{PREFIX!r}") is not the constant's string and is not folded"""
    found = _names_in_source(CONCATENATED)
    assert {"HEADRACE_ALPHA", "HEADRACE_BETA", "HEADRACE_GAMMA", "HEADRACE_TREE_SITTER_WIDTH", "HEADRACE_DELTA",
            "HEADRACE_ZETA", "HEADRACE_KAPPA_THETA", "HEADRACE_IOTA", "HEADRACE_NU_XI"} <= found
    assert {"HEADRACE_", "HEADRACE_EPSILON_", "HEADRACE_OMEGA_", "HEADRACE_LAMBDA_", "HEADRACE_MU_"} <= found
    assert not {"HEADRACE_RHO", "HEADRACE_SIGMA_"} & found
    completed = CONCATENATED
    for line in ('    os.environ[PREFIX + "EPSILON_" + suffix]\n', '    return os.environ.get("HEADRACE_" + suffix)\n',
                 '    getenv(f"{PREFIX}OMEGA_{suffix}")\n', '    os.environ.setdefault(PREFIX + "LAMBDA_" + suffix, "")\n',
                 '    environ.pop(PREFIX + "MU_" + suffix, None)\n'):
        assert line in completed
        completed = completed.replace(line, "")
    assert not any(name.endswith("_") for name in _names_in_source(completed))


def test_a_worker_name_built_by_concatenation_counts_as_a_worker_name():
    assert "HEADRACE_TREE_SITTER_WIDTH" in _names_in_source(CONCATENATED, WORKER_OR_PARSE)

def test_the_package_reads_the_retry_period_of_the_worker():
    assert "HEADRACE_TREE_SITTER_RETRY_SECONDS" in _names_in_the_package(WORKER_OR_PARSE)


def test_every_worker_and_parse_variable_is_cleared_before_each_test():
    missing = sorted(_names_in_the_package(WORKER_OR_PARSE) - set(conftest.TOOL_ENV_VARS))
    assert missing == []


def test_every_headrace_name_is_cleared_or_left_alone_for_a_stated_reason():
    missing = sorted(_names_in_the_package(ANY_HEADRACE) - set(conftest.TOOL_ENV_VARS) - set(NOT_CLEARED))
    assert missing == []


def test_the_names_left_alone_are_in_the_package_and_not_cleared():
    found = _names_in_the_package(ANY_HEADRACE)
    assert sorted(name for name in NOT_CLEARED if name not in found) == []
    assert sorted(set(NOT_CLEARED) & set(conftest.TOOL_ENV_VARS)) == []
    assert all(reason.strip() for reason in NOT_CLEARED.values())


def test_the_hook_leniency_variable_is_cleared_before_each_test():
    assert "HEADRACE_HOOK_LENIENT" in conftest.TOOL_ENV_VARS


def test_testing_md_lists_every_variable_cleared_before_each_test():
    testing = (SRC.parent.parent / "docs" / "TESTING.md").read_text(encoding="utf-8")
    line = next(line for line in testing.splitlines() if line.startswith("- **Environment variables**"))
    assert sorted(name for name in conftest.TOOL_ENV_VARS if f"`{name}`" not in line) == []


def test_testing_md_states_that_the_guard_reads_names_built_from_fragments():
    testing = (SRC.parent.parent / "docs" / "TESTING.md").read_text(encoding="utf-8")
    line = next(line for line in testing.splitlines() if line.startswith("- **Environment variables**"))
    assert "a name built from `HEADRACE_` fragments, f-strings, or module-level constants included" in line
