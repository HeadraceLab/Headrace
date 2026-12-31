"""The instructions of the initialize result (the banner) are sent once per session: the protocol has no way to
refresh them. The banner says that it gives the rules as they were read when the session started and that
enforcement_status says whether the rules file has changed since (ruling S3b), in one sentence without a clock time,
so the text stays the same from run to run. A second initialize in one process builds the banner anew.
"""
import json
import re

from _size_limits import limit
from headrace import Headrace
from headrace.mcp_server import INSTRUCTIONS_MAX_CHARS, handle_request, server_instructions
from _instructions_budget import budgeted_length

SESSION_SENTENCE = ("This summary gives the rules as they were read when the session started; enforcement_status "
                    "says whether the rules file has changed since.")

FIRST_RULES = "layers:\n  - name: api\n    pattern: src/api/**\n"
SECOND_RULES = "layers:\n  - name: web\n    pattern: src/web/**\nsize:\n  max_file_lines: 300\n"


def _project(root, rules):
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    (root / "src").mkdir(exist_ok=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


def _initialize(capsys, guard, req_id):
    handle_request({"jsonrpc": "2.0", "id": req_id, "method": "initialize",
                    "params": {"protocolVersion": "2025-06-18"}}, guard, {})
    return json.loads(capsys.readouterr().out.strip())["result"]["instructions"]


def test_the_banner_ends_with_the_session_sentence(tmp_path):
    lines = server_instructions(Headrace(str(_project(tmp_path / "p", FIRST_RULES)))).splitlines()
    assert lines[-1].startswith("Workflow: ")
    assert lines[-1].endswith(" " + SESSION_SENTENCE)
    assert sum(line.count(SESSION_SENTENCE) for line in lines) == 1


def test_the_banner_of_a_roots_session_ends_with_the_session_sentence(tmp_path):
    guard = Headrace(str(_project(tmp_path / "p", FIRST_RULES)))
    assert server_instructions(guard, client_roots=True).endswith(" " + SESSION_SENTENCE)


def test_the_session_sentence_survives_a_banner_that_is_cut(tmp_path):
    # each layer forbids the next one, so that every name it forbids is a layer of the file (design K1, line A1)
    many = "".join(f"  - name: layer{i}{'x' * 40}\n    pattern: src/l{i}/**\n"
                   f"    forbidden_dependencies: [layer{(i + 1) % 60}{'x' * 40}]\n" for i in range(60))
    root = _project(tmp_path / "p", "layers:\n" + many)
    text = server_instructions(Headrace(str(root)))
    # The list of layers is cut (its end says how many more), whatever the length of the project's path, which counts
    # at the width and is shown at it (tests/_instructions_budget.py; the designer's answer 9)
    assert re.search(r"and \d+ more", text) and budgeted_length(text, root) <= INSTRUCTIONS_MAX_CHARS
    assert text.endswith(" " + SESSION_SENTENCE)


def test_a_second_initialize_builds_the_banner_anew(tmp_path, capsys):
    root = _project(tmp_path / "p", FIRST_RULES)
    first = _initialize(capsys, Headrace(str(root)), 1)
    (root / ".headrace" / "rules.yaml").write_text(SECOND_RULES, encoding="utf-8")
    second = _initialize(capsys, Headrace(str(root)), 2)
    assert "'api' ('src/api/**')" in first and f"{limit('python')} lines per file" in first  # Python's (design A)
    assert "'web' ('src/web/**')" in second and "300 lines per file" in second
    assert first.endswith(SESSION_SENTENCE) and second.endswith(SESSION_SENTENCE)


def test_the_same_rules_give_the_same_banner_on_a_second_initialize(tmp_path, capsys):
    guard = Headrace(str(_project(tmp_path / "p", FIRST_RULES)))
    assert _initialize(capsys, guard, 1) == _initialize(capsys, guard, 2)
