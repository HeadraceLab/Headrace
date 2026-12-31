"""Review round 8, E1-4: explain_violation knows every violation type that can appear in check results.

Previously it knew only naming, dependency, size, duplication and test_presence, and returned
"unknown violation type" for parse_error, path and file. Two approaches ensure that every violation type that can
appear in results has an explanation:
- Static: walk every Violation(...) call in src/headrace; the type must be a literal and must be in the
  explanation table;
- Run time: produce each type with real checks and pass it to explain_violation; the two sets of types
  must be equal.
"""
import ast
import re
from pathlib import Path

import pytest

from _size_limits import over
from headrace import Headrace
from headrace.tools.explain_tools import ExplainViolationTool

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "headrace"
CJK = re.compile(r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")
UNKNOWN = "unknown violation type"


def _violation_types_in_source():
    """[(relative path, line number, type or None)]: the type argument of every Violation(...) call (None when it is not a literal)"""
    found = []
    for path in sorted(PACKAGE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
            if name != "Violation":
                continue
            arg = next((kw.value for kw in node.keywords if kw.arg == "type"), node.args[0] if node.args else None)
            value = arg.value if isinstance(arg, ast.Constant) and isinstance(arg.value, str) else None
            found.append((path.relative_to(PACKAGE).as_posix(), node.lineno, value))
    return found


def explain(guard, kind, message="m"):
    return ExplainViolationTool().execute(guard, {"violation_type": kind, "message": message})


@pytest.fixture
def guard(tmp_path):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    return Headrace(str(tmp_path))


# ---------- Static ----------

def test_every_violation_call_uses_a_literal_type():
    calls = _violation_types_in_source()
    assert len(calls) >= 10, calls  # the detector itself must find the calls
    dynamic = [(path, line) for path, line, kind in calls if kind is None]
    assert dynamic == [], f"violation types should be literals, so that each is guaranteed an explanation: {dynamic}"


def test_every_violation_type_in_source_has_an_explanation():
    kinds = {kind for _, _, kind in _violation_types_in_source() if kind}
    assert {"parse_error", "path", "file"} <= kinds  # the three types that previously had no explanation
    missing = sorted(kinds - set(ExplainViolationTool.VIOLATION_EXPLANATIONS))
    assert missing == [], f"these violation types have no explanation: {missing}"


@pytest.mark.parametrize("kind", sorted(ExplainViolationTool.VIOLATION_EXPLANATIONS))
def test_explanations_are_fluent_english(guard, kind):
    result = explain(guard, kind, "original message")
    assert result["type"] == kind and result["message"] == "original message"
    assert result["explanation"] != UNKNOWN and result["explanation"]
    assert len(result["fixes"]) >= 2
    for text in [result["explanation"], *result["fixes"]]:
        assert not CJK.search(text), text
        assert "  " not in text and text == text.strip() and not text.endswith("."), repr(text)


@pytest.mark.parametrize("kind", ["parse_error", "path", "file"])
def test_previously_unknown_types_are_explained(guard, kind):
    result = explain(guard, kind)
    assert result["explanation"] != UNKNOWN
    assert result["fixes"]


def test_unknown_type_still_reported_as_unknown_and_lists_known_types(guard):
    result = explain(guard, "no_such_kind")
    assert result["explanation"].startswith(UNKNOWN)
    assert result["fixes"] == []
    for kind in ExplainViolationTool.VIOLATION_EXPLANATIONS:
        assert kind in result["explanation"]


def test_schema_description_lists_every_known_type():
    schema = ExplainViolationTool().get_tool_schema()
    description = schema["inputSchema"]["properties"]["violation_type"]["description"]
    for kind in ExplainViolationTool.VIOLATION_EXPLANATIONS:
        assert kind in description, kind


# ---------- Run time: every type produced by real checks can be explained ----------

def _write(root: Path, rel: str, text: str):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _produced_types(root: Path):
    _write(root, "pyproject.toml", "")
    _write(root, "src/repositories/user.py", "def load_user():\n    return 1\n")
    _write(root, "pkg/shared.py", "def helper_function():\n    return 1\n")
    guard = Headrace(str(root))
    guard.scan_project()
    results = [
        guard.check_new_code("pkg/broken.py", "def broken(:\n"),                       # parse_error
        guard.check_new_code("../outside.py", "x = 1\n"),                              # path
        guard.check_file("pkg/missing.py"),                                            # file
        guard.check_new_code("pkg/names.py", "def BadName():\n    return 1\n"),        # naming, test_presence
        guard.check_new_code("pkg/big.py", "x = 1\n" * over("python")),                # size (design A)
        guard.check_new_code("pkg/other.py", "def helper_function():\n    return 2\n"),  # duplication
        guard.check_new_code("src/views/page.py", "from src.repositories.user import load_user\n"),  # dependency
        guard.check_new_code("pkg/copies.py", "".join(                                 # duplicate_content
            f"def {name}(items, limit):\n    total = 0\n    seen = set()\n    for item in items:\n"
            "        if item.key in seen:\n            continue\n        seen.add(item.key)\n"
            "        total += item.size * 2\n        if total > limit:\n            return total\n"
            "    return total\n\n" for name in ("first_copy", "second_copy"))),
    ]
    # pattern and unused_import need their sections in a rules file, so they come from a project of its own (a rules
    # file would replace the built-in default layers the dependency case above relies on)
    _write(root / "patterns", "pyproject.toml", "")
    _write(root / "patterns", ".headrace/rules.yaml",
           "forbidden_patterns:\n  dangerous_calls: true\nunused_imports:\n  enabled: true\n")
    results.append(Headrace(str(root / "patterns")).check_new_code("pkg/run.py", "import os\neval(s)\n"))  # pattern,
    # unused_import
    # The four R types need an r section, so they come from an R project of their own
    r_root = root / "rproject"
    _write(r_root, "renv.lock", "{}\n")
    _write(r_root, ".headrace/rules.yaml",
           "r:\n  top_level: [{paths: ['R/**'], max_ratio: 0.0}]\n  implicit_globals: {enabled: true}\n"
           "  side_effects: [{paths: ['R/**'], scope: anywhere}]\n  artifacts: {allowed: ['output/**']}\n")
    _write(r_root, "run.R", "source('scripts/a.R')\nsource('scripts/b.R')\n")
    _write(r_root, "scripts/a.R", "cutoff <- 5\n")
    _write(r_root, "scripts/b.R", "print(cutoff)\n")
    r_guard = Headrace(str(r_root))
    r_guard.scan_project()
    results += [
        r_guard.check_file("scripts/b.R"),                                                  # implicit_global
        r_guard.check_new_code("R/save.R", "save <- function(x) write.csv(x, 'x.csv')\nmessage('x')\n"),
        # side_effect, script_structure
        r_guard.check_new_code("plot.png", "png\n"),                                       # artifact_placement
    ]
    results.append(_closing_write(root / "cycle"))  # dependency_cycle
    results.append(_required_opinion(root / "opinion"))  # second_opinion
    _write(root / "unloadable", ".headrace/rules.yaml", "- a\n")  # rules_file: a rules file that cannot be loaded
    results.append(Headrace(str(root / "unloadable")).check_new_code("pkg/any.py", "VALUE = 1\n"))
    return guard, {v.type for r in results for v in r.violations}


def _required_opinion(root):
    """The check of a file whose second opinion is required and was not given (second_opinion, made by Headrace itself
    where the host has enabled nothing: no program is started)"""
    _write(root, "pyproject.toml", "")
    _write(root, ".headrace/rules.yaml", "second_opinion:\n  command: [tools/second-opinion]\n  required: true\n")
    return Headrace(str(root)).check_new_code("pkg/run.py", "VALUE = 1\n")


def _closing_write(root):
    """The check of a write that closes a cycle between two files (dependency_cycle)"""
    _write(root, "pyproject.toml", "")
    _write(root, "pkg/__init__.py", "")
    _write(root, "pkg/beta.py", "from pkg import alpha\n")
    _write(root, "pkg/alpha.py", "VALUE = 1\n")
    return Headrace(str(root)).check_new_code("pkg/alpha.py", "from pkg import beta\n")


def test_every_type_produced_by_real_checks_is_explained(tmp_path):
    guard, produced = _produced_types(tmp_path)
    static = {kind for _, _, kind in _violation_types_in_source() if kind}
    assert produced == static, (produced, static)  # the run-time cases cover every type that appears in the source
    for kind in sorted(produced):
        result = explain(guard, kind)
        assert result["explanation"] != UNKNOWN, kind
        assert result["fixes"], kind


def test_mcp_explain_violation_round_trip(tmp_path, capsys):
    """Calling explain_violation through tools/call on the MCP server gives an explanation for parse_error too"""
    import json
    from headrace import mcp_server
    from headrace.tools import get_all_tools
    _write(tmp_path, "pyproject.toml", "")
    guard = Headrace(str(tmp_path))
    registry = {t.get_name(): t for t in get_all_tools()}
    mcp_server._handle_tool_call(1, {"name": "explain_violation",
                                     "arguments": {"violation_type": "parse_error", "message": "cannot parse"}},
                                 guard, registry)
    response = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert response["result"]["isError"] is False
    payload = json.loads(response["result"]["content"][0]["text"])
    assert payload["type"] == "parse_error" and payload["explanation"] != UNKNOWN and payload["fixes"]
