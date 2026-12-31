"""Review round 6, F4: the messages the enforcement layer returns to callers, and the docstrings of the
enforcement layer (enforcement.py and the modules split out of it) and its tool classes, read cleanly.

The messages are checked to be English with ASCII punctuation (no CJK characters or full-width punctuation),
and the strings, comments and docstrings of the enforcement layer sources are checked to be free of CJK text as well.
The tool class docstrings are checked to be English.
"""
import io
import json
import re
import tokenize
from pathlib import Path

import pytest

from headrace import enforcement, enforcement_policy, git_config, git_state
from headrace.enforcement import EnforcementLayer
from headrace.tools import enforcement_tools

NOT_ENGLISH = re.compile(r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")
# The enforcement layer is enforcement.py and the modules split out of it (git_config, git_state, enforcement_policy)
ENFORCEMENT_MODULES = [enforcement, git_config, git_state, enforcement_policy]
SOURCES = [Path(module.__file__) for module in ENFORCEMENT_MODULES] + [Path(enforcement_tools.__file__)]


def _code(warnings):
    """`warnings` naming warnings (10 points each) in __main__.py, which needs no test file"""
    return "".join(f"def BadName{i}():\n    pass\n\n\n" for i in range(warnings))


def _layer(root, rules=None):
    root.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    if rules is not None:
        (root / ".headrace").mkdir(exist_ok=True)
        (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": {"rules": rules}}),
                                                               encoding="utf-8")
    return EnforcementLayer(str(root))


def _assert_english(text, where):
    assert text.strip(), f"{where} is empty"
    assert not NOT_ENGLISH.search(text), f"{where} should be English with ASCII punctuation: {text}"
    assert "  " not in text and text == text.strip(), f"{where} has stray spaces: {text!r}"


def _messages(tmp_path):
    """The messages each enforcement-layer path returns to the caller: (scenario, message)"""
    out = []
    default = _layer(tmp_path / "default")
    out.append(("check does not pass", default.check_before_write("pkg/x.py", "def broken(:\n").message))
    out.append(("passed", default.check_before_write("pkg/__main__.py", _code(1)).message))
    written = default.safe_write("pkg/__main__.py", _code(8), force=True)
    out.append(("written", written["message"]))
    out.append(("post-write recheck warns", written["post_check"]))
    written = default.safe_write("pkg/ok.py", "def ok():\n    return 1\n")
    out.append(("post-write recheck passes", written["post_check"]))
    out.append(("hidden path", default.safe_write(".hidden/x.py", "x = 1\n")["message"]))
    out.append(("not a code file", default.safe_write("notes.md", "x\n")["message"]))
    out.append(("outside the project", default.safe_write("../outside.py", "x = 1\n")["message"]))
    out.append(("content cannot be encoded", default.safe_write("pkg/bad.py", "x = '\ud800'\n")["message"]))

    rules = [{"name": "strict_gate", "description": "strict gate", "check_type": "pre-write", "threshold": 30,
              "blocking": True},
             {"name": "soft_gate", "description": "reminder", "check_type": "pre-write", "threshold": 10,
              "blocking": False}]
    custom = _layer(tmp_path / "custom", rules)
    out.append(("blocked by rule", custom.check_before_write("pkg/__main__.py", _code(3)).message))
    out.append(("warned by rule", custom.check_before_write("pkg/__main__.py", _code(1)).message))
    out.append(("no post-write recheck rules", custom.check_after_write("pkg/__main__.py").message))
    return out


def test_enforcement_messages_are_english(tmp_path):
    messages = _messages(tmp_path)
    assert len(messages) == 12
    for where, text in messages:
        _assert_english(text, where)


def test_rule_messages_name_the_rule_and_its_threshold(tmp_path):
    rules = [{"name": "strict_gate", "description": "strict gate", "check_type": "pre-write", "threshold": 30,
              "blocking": True}]
    blocked = _layer(tmp_path, rules).check_before_write("pkg/__main__.py", _code(3))
    assert blocked.action_taken == "blocked"
    assert "30" in blocked.message and "strict_gate" in blocked.message and "(strict gate)" in blocked.message
    assert str(blocked.risk_score) in blocked.message


def test_default_rule_descriptions_are_english():
    for rule in EnforcementLayer.DEFAULT_RULES:
        _assert_english(rule.description, rule.name)


def _docstrings(module):
    yield module.__name__, module.__doc__
    for name, value in vars(module).items():
        if getattr(value, "__module__", None) != module.__name__:
            continue
        if isinstance(value, type) or callable(value):
            yield name, value.__doc__
        if isinstance(value, type):
            for attr, member in vars(value).items():
                target = member.fget if isinstance(member, property) else getattr(member, "__func__", member)
                if callable(target):
                    yield f"{name}.{attr}", target.__doc__


@pytest.mark.parametrize("module", ENFORCEMENT_MODULES + [enforcement_tools], ids=lambda m: m.__name__)
def test_docstrings_have_no_cjk_text(module):
    checked = 0
    for where, doc in _docstrings(module):
        if doc:
            checked += 1
            assert not NOT_ENGLISH.search(doc), f"the docstring of {where} contains CJK text: {doc}"
    assert checked > 5


def _text_tokens(path):
    """Strings and comments in the source (from 3.12 on, f-strings are split into FSTRING_MIDDLE)"""
    kinds = {tokenize.STRING, tokenize.COMMENT}
    if hasattr(tokenize, "FSTRING_MIDDLE"):
        kinds.add(tokenize.FSTRING_MIDDLE)
    source = path.read_text(encoding="utf-8")
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type in kinds:
            yield token.start[0], token.string


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.name)
def test_strings_and_comments_have_no_cjk_text(path):
    found = [(line, text) for line, text in _text_tokens(path) if NOT_ENGLISH.search(text)]
    assert not found, f"strings or comments in {path.name} that contain CJK text: {found}"


def test_tool_class_docstrings_are_english():
    """The tool class docstrings are in English."""
    for tool in enforcement_tools.get_enforcement_tools():
        doc = type(tool).__doc__ or ""
        assert doc.strip(), f"{type(tool).__name__} has no docstring"
        assert not NOT_ENGLISH.search(doc), f"{type(tool).__name__} docstring should be English: {doc}"
