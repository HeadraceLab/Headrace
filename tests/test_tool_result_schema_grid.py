"""The grid of the tools' result schemas (step 3 of the design of the tools' result schemas, rules R1 to R3): every
answer that is no error of every MCP tool that checks, in every conformance variant (run_all) and every project of
the state grid (run_states), and in the calls of its own that make what no project makes, read from the text the
server sends, against the schema the generator gives for the tool:

- R1: it validates;
- R2: the marks hold both ways: an optional property that every answer shows, or that no answer shows, is named
  below with its reason;
- R3: every key, at every depth outside a mapping keyed by data, is a declared property, the keys the server adds
  after the serialiser among them (mcp_answer.SESSION_KEYS, step 6; tests/test_mcp_session_keys.py makes each).

The schema of a tool is the one the MCP layer gives (mcp_answer.output_schema): the generator's
(core_result_schema) with the session keys the tool can carry.
"""
import sys
from collections import defaultdict
from pathlib import Path

import pytest

from conformance.entry_calls import tool as call_tool
from conformance.result_projects import run_all
from conformance.states import run_states
from headrace.core_result_schema import tools_with_a_result
from headrace.json_schema_subset import errors
from headrace.mcp_answer import output_schema
from headrace.tools.base import is_error_result

MCP = "mcp."


# The answers of check_project no project of the grid makes: a function tree-sitter cannot read (unmeasured_functions,
# with the extra and the grammar of PHP) and a directory that cannot be read (unreadable_dirs, POSIX modes)
from test_check_unmeasured_functions import PROJECT as UNMEASURED  # noqa: E402
UNREADABLE = {"pyproject.toml": "", "src/fine.py": "def fine_value():\n    return 1\n", "locked/x.py": "X = 1\n"}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _own_calls(base: Path):
    """(cell, tool, answer) of the calls of the grid's own"""
    from conformance.result_projects import GROWN, build
    root = build(base / "known", "baseline")  # the known findings, and a write blocked with a worsened finding
    found = [("own|known", "check_file", call_tool(root, "check_file", {"file_path": "src/grow.py", "known": True})),
             ("own|blocked", "safe_write", call_tool(root, "safe_write", {
                 "file_path": "src/grow.py", "content": GROWN + "\n\ndef run(text):\n    return eval(text)\n"}))]
    from conformance.states import build_state  # an opinion's program ended at its limit, in a directory's entries
    root = build_state(base / "ended", "opinion-timed-out")
    found.append(("own|ended", "check_project", call_tool(root, "check_project", {"detail": "full"})))
    if _php_measured():
        root = _write(base / "unmeasured", UNMEASURED)
        found += [(f"own|unmeasured|{detail}", "check_project", call_tool(root, "check_project", {"detail": detail}))
                  for detail in ("full", "summary")]
    if sys.platform != "win32":
        root = _write(base / "unreadable", UNREADABLE)
        (root / "locked").chmod(0)
        try:
            found += [(f"own|unreadable|{detail}", "check_project", call_tool(root, "check_project", {"detail": detail}))
                      for detail in ("full", "summary")]
        finally:
            (root / "locked").chmod(0o755)
        # the symbolic links the scan does not enter (links_not_entered, queue row AZ14-2): one to a directory outside
        # the project (one to a directory the scan enters is not counted: reading 8), and one that leads nowhere (its
        # reason)
        root = _write(base / "links", {"pyproject.toml": "", "src/fine.py": "def fine_value():\n    return 1\n"})
        (base / "elsewhere").mkdir()
        (root / "lib").symlink_to("../elsewhere")
        (root / "gone").symlink_to("nowhere")
        found += [(f"own|links|{detail}", "check_project", call_tool(root, "check_project", {"detail": detail}))
                  for detail in ("full", "summary")]
    return found


def _php_measured() -> bool:
    try:
        from headrace import tree_sitter_parser
        return "php" in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages()
    except Exception:  # noqa: BLE001 - no extra, no grammar: the call is not made, and its marks are named below
        return False


@pytest.fixture(scope="module")
def answers(tmp_path_factory):
    """tool -> [(cell, answer)] of every answer that is no error"""
    found = defaultdict(list)
    runs = {**run_all(tmp_path_factory), **{f"state:{name}": run for name, run in run_states(tmp_path_factory).items()}}
    for project, run in runs.items():
        cells = [((entry, rel), output) for (entry, rel), output in run["file"].items()]
        cells += [((entry, ""), output) for entry, output in run["directory"].items()]
        for (entry, rel), output in cells:
            if entry.startswith(MCP) and isinstance(output, dict) and not is_error_result(output):
                found[entry[len(MCP):].split(".")[0]].append((f"{project}|{entry}|{rel}", output))
    for cell, name, output in _own_calls(tmp_path_factory.mktemp("schema-grid")):
        assert not is_error_result(output), cell
        found[name].append((cell, output))
    return found


TOOLS = sorted(tools_with_a_result())


@pytest.mark.parametrize("tool", TOOLS)
def test_r1_every_answer_validates_against_its_tool_s_schema(tool, answers):
    """Mutant: risk_score typed str"""
    schema = output_schema(tool)
    assert answers[tool]
    failed = [(cell, problem) for cell, output in answers[tool] for problem in errors(output, schema)]
    assert failed[:20] == []


def _undeclared(instance, node, where, found):
    if isinstance(instance, dict):
        properties, extra = node.get("properties", {}), node.get("additionalProperties")
        for key, value in instance.items():
            if key in properties:
                _undeclared(value, properties[key], f"{where}.{key}" if where else key, found)
            elif isinstance(extra, dict):
                _undeclared(value, extra, f"{where}.*", found)
            else:
                found.add(f"{where}.{key}" if where else key)
    elif isinstance(instance, list) and isinstance(node.get("items"), dict):
        for item in instance:
            _undeclared(item, node["items"], f"{where}[]", found)


@pytest.mark.parametrize("tool", TOOLS)
def test_r3_every_key_of_an_answer_is_a_declared_property(tool, answers):
    """Mutant: the server adds a key"""
    schema, found = output_schema(tool), set()
    for _, output in answers[tool]:
        _undeclared(output, schema, "", found)
    assert sorted(found) == []


def _properties(node, where=""):
    """(path, container path, required) of every property reached through properties and items"""
    for key, child in node.get("properties", {}).items():
        path = f"{where}.{key}" if where else key
        yield path, where, key in node.get("required", ())
        yield from _properties(child, path)
    if isinstance(node.get("items"), dict):
        yield from _properties(node["items"], f"{where}[]")


def _instances(value, where):
    """The values at the path where ("a.b[].c"), each list's items in turn"""
    if not where:
        return [value]
    head, _, rest = where.partition(".")
    name, many = (head[:-2], True) if head.endswith("[]") else (head, False)
    if not isinstance(value, dict) or name not in value:
        return []
    inner = value[name]
    if many:
        return [found for item in (inner if isinstance(inner, list) else []) for found in _instances(item, rest)]
    return _instances(inner, rest)


# R2's named marks: an optional property that every answer of the grid shows, and one that no answer shows, each with
# why it is optional or why nothing shows it
SHOWN_ALWAYS = {
    **{f"check_naming:violations[].{key}": ("every naming finding is made by a rule; the row is on_some since a parse "
                                            "error or an unusable path carries none, which check_naming does not list")
       for key in ("rule_id", "rule_source")},
    "check_file:known_violations[].baseline": ("each known finding carries the mark known; the row's condition is a "
                                               "usable baseline, which a list of known findings implies"),
    **{f"check_file:known_violations[].{key}": ("the known findings of the grid are made by rules; a known parse "
                                                 "error carries none") for key in ("rule_id", "rule_source")},
}
NEVER_SHOWN = {
    "check_file:known_violations[].was": "was marks a worsened finding, and a known finding is not worsened",
    "check_file:known_violations[].source": "no project of the grid has a baseline that knows a second opinion's finding",
    # design A: a size finding within the range above its limit (check_file shows one)
    "check_file:known_violations[].within_range": "no project of the grid has a baseline that knows a size finding "
                                                  "within the range above its limit",
    "safe_write:violations[].within_range": "no content safe_write writes in the grid lies within the range above a "
                                            "size limit",
}
# the records of cuts (design K3): no project of the grid holds a cut, so no answer shows a record's keys or the
# bound of an MCP answer's list (tests/test_skips_in_every_output.py holds both)
_SKIP_KEYS = ("cause", "rule", "words", "consequence", "checks", "file", "source", "covers", "at", "limit", "measure",
              "note")
NEVER_SHOWN.update({f"{tool}:{place}{key}": "no project of the grid holds a cut (tests/test_skips_in_every_output.py)"
                    for tool in ("check_file", "check_new_code", "pre_flight_check", "enforcement_check", "safe_write",
                                 "check_naming", "check_dependency", "check_project")
                    for place in ("", "files[].", "check.")
                    for key in ("skips_omitted", *(f"skips[].{name}" for name in _SKIP_KEYS))})
# the bound of the notes (design K6, C2c): no answer of the grid has more than 20 notes (tests/test_mcp_notes_bounded.py
# makes them, tool by tool)
NEVER_SHOWN.update({f"{place}skipped_checks_omitted": "no answer of the grid has more than 20 notes "
                    "(tests/test_mcp_notes_bounded.py)"
                    for place in (*(f"{tool}:" for tool in (
                        "check_file", "check_new_code", "pre_flight_check", "enforcement_check", "safe_write",
                        "check_naming", "check_dependency", "check_project")),
                        "check_project:files[].", "safe_write:check.")})
# the directories a file switched off (design K5, line L1): no project of the grid holds one
# (tests/test_check_dot_names_switched_off_directories.py holds them)
NEVER_SHOWN.update({f"check_project:{path}": "no project of the grid holds a directory a file switched off"
                    for path in ("directories_not_entered", "directories_not_entered[].path",
                                 "directories_not_entered[].by", "directories_not_entered[].rule",
                                 "directories_not_entered[].note", "directories_not_entered_count",
                                 "directories_not_entered_omitted")})
NEVER_SHOWN.update({} if _php_measured() else {
    f"check_project:{path}": "no function is unreadable without the tree-sitter extra and the grammar of PHP"
    for path in ("unmeasured_functions", "unmeasured_functions.total", "unmeasured_functions.files",
                 "unmeasured_functions.by_language")})
if sys.platform == "win32":  # the grid's call that makes a directory unreadable uses POSIX modes
    NEVER_SHOWN["check_project:unreadable_dirs"] = "no directory is made unreadable on Windows"
    NEVER_SHOWN.update({f"check_project:links_not_entered{name}": "no symbolic link is made on Windows"
                        for name in ("", "[].path", "[].target", "[].state", "[].reason")})


@pytest.mark.parametrize("tool", TOOLS)
def test_r2_the_marks_hold_both_ways(tool, answers):
    """A required key absent fails R1; here, an optional property every answer shows, or none, is named. Mutants:
    block_reason required (R1 fails), risk_score made optional (shown always, not named)"""
    from headrace.mcp_answer import SESSION_KEYS, carriers
    # a key the server adds in a session state no project of the grid is in: its own call makes it
    # (tests/test_mcp_session_keys.py)
    never = {**NEVER_SHOWN, **{f"{tool}:{row.key}": "made by its own call (tests/test_mcp_session_keys.py)"
                               for row in SESSION_KEYS if tool in carriers(row.key)}}
    unnamed = []
    for path, container, required in _properties(output_schema(tool)):
        holders = [item for _, output in answers[tool] for item in _instances(output, container)
                   if isinstance(item, dict)]
        shown = sum(1 for item in holders if path.rsplit(".", 1)[-1].removesuffix("[]") in item) if holders else 0
        key = f"{tool}:{path}"
        if not required and holders and shown == len(holders) and key not in SHOWN_ALWAYS:
            unnamed.append(f"optional and shown always: {key}")
        if shown == 0 and key not in never:
            unnamed.append(f"never shown: {key}")
    assert unnamed == [], "\n".join(unnamed)
