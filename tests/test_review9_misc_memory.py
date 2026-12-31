"""Review round 9 supplement (9c): advice for a MemoryError with no message, the 3.10 size limit and parse
thread problems.

None of these parse_errors is a syntax error, yet the advice used to be "fix the syntax error, then check again" for all of them, and
pre_flight_check said "fix the syntax errors first":
- before 3.12, the parser's own nesting limit raises a MemoryError with no message, indistinguishable from
  genuinely running out of memory; at the default level, files within 1 MB are parsed directly in this process,
  so this is a common path that the limit settings (HEADRACE_PARSE_*) cannot reach;
- on Python 3.10, the MemoryError raised when the source exceeds the size limit, when the parse thread
  cannot be created, or when the parse thread exits unexpectedly carries its own message.
Now each cause gets actionable advice (split up or split into smaller files, check again, use a newer
interpreter, exempt with ignore_patterns), and the explain_violation fixes list these cases too; a "code too complex"
with no recognizable category no longer repeats the prefix in pre_flight_check.
Exceptions we construct ourselves simulate each message, and real inputs are also run on the relevant versions.
"""
import re
import sys
import threading
import time

import pytest

from headrace import utils
from headrace.checkers.base import parse_python
from headrace.core import CoreChecker
from headrace.guard import Headrace
from headrace.tools.check_tools import PreFlightCheckTool
from headrace.tools.explain_tools import ExplainViolationTool

# English messages use ASCII punctuation: no full-width or CJK punctuation
FULL_WIDTH = re.compile("[\u3000-\u303f\uff00-\uffef]")
OLD_SUGGESTION = ("fix the syntax errors, then check again; when parsing fails, the naming, dependency, duplication, and "
                  "other checks cannot be performed")
SKIPPED_CHECKS = "when parsing fails, the naming, dependency, duplication, and other checks cannot be performed"
SYNTAX_RECOMMENDATION = "the code cannot be parsed; fix the syntax errors first"
LIMIT_SETTINGS = ("HEADRACE_PARSE_TIMEOUT", "HEADRACE_PARSE_MEMORY_MB")
PARSER_STACK = "Parser stack overflowed - Python source too complex to parse"
TOO_LARGE = "source exceeds 4 MB, Python 3.10 cannot safely parse it"
NO_THREAD = "cannot create the parse thread, Python 3.10 cannot safely parse source larger than 64 KB"
THREAD_DIED = "the parse thread exited unexpectedly, Python 3.10 did not finish parsing"
DEEP_UNARY = "x = " + "-" * 10000 + "1\n"       # before 3.12 a MemoryError with no message; from 3.12 on, Parser stack overflowed
BEFORE_312 = sys.version_info < (3, 12)
BIG_STACK_VERSIONS = sys.version_info < (3, 11)   # 3.10: big-stack thread, size limit
MEMORY_ERRORS = [
    pytest.param(MemoryError(), id="bare"),
    pytest.param(MemoryError("cannot allocate memory"), id="unknown-message"),
    pytest.param(MemoryError(TOO_LARGE), id="too-large"),
    pytest.param(MemoryError(NO_THREAD), id="no-thread"),
    pytest.param(MemoryError(THREAD_DIED), id="thread-died"),
]


def raising(monkeypatch, error):
    def fake(source, filename="<unknown>"):
        raise error
    monkeypatch.setattr(utils, "parse_python_ast", fake)


def suggestion_for(monkeypatch, error):
    raising(monkeypatch, error)
    tree, violation = parse_python("x = 1\n", "pkg/a.py")
    assert tree is None and violation.type == "parse_error"
    return violation.suggestion


def assert_not_syntax_advice(text):
    assert "syntax" not in text, text
    assert not FULL_WIDTH.search(text), text


def assert_memory_advice(text):
    """A MemoryError with no message: raised while parsing directly in this process, beyond the reach of the limit
    settings; before 3.12 the advice must mention that it may be nesting too deep"""
    assert_not_syntax_advice(text)
    assert "out of memory" in text and "ignore_patterns" in text
    assert not any(name in text for name in LIMIT_SETTINGS), text
    if BEFORE_312:
        assert "nesting too deep" in text and "split up" in text and "3.12" in text
    else:
        assert "nesting too deep" not in text and "3.12" not in text
        assert "split" in text


# ---------- checkers/base.py: the suggestion on the violation itself ----------


@pytest.mark.parametrize("error", [MemoryError(), MemoryError("cannot allocate memory")], ids=["bare", "unknown"])
def test_bare_memory_error_explains_memory_and_nesting(monkeypatch, error):
    assert_memory_advice(suggestion_for(monkeypatch, error))


def test_size_limit_suggests_splitting_the_file_or_a_newer_python(monkeypatch):
    text = suggestion_for(monkeypatch, MemoryError(TOO_LARGE))
    assert_not_syntax_advice(text)
    assert "smaller ones" in text and "3.11" in text and "ignore_patterns" in text
    assert "nesting too deep" not in text and "check again" not in text
    assert not any(name in text for name in LIMIT_SETTINGS), text


def test_missing_parse_thread_suggests_lifting_limits_or_a_newer_python(monkeypatch):
    text = suggestion_for(monkeypatch, MemoryError(NO_THREAD))
    assert_not_syntax_advice(text)
    assert "thread" in text and "smaller ones" in text and "3.11" in text and "ignore_patterns" in text
    assert "nesting too deep" not in text


def test_dead_parse_thread_suggests_checking_again(monkeypatch):
    text = suggestion_for(monkeypatch, MemoryError(THREAD_DIED))
    assert_not_syntax_advice(text)
    assert "check again" in text and "3.11" in text
    assert "split" not in text and "nesting too deep" not in text


@pytest.mark.parametrize("error", MEMORY_ERRORS)
def test_memory_errors_keep_the_skipped_checks_note(monkeypatch, error):
    text = suggestion_for(monkeypatch, error)
    assert text.endswith("; " + SKIPPED_CHECKS) and text != OLD_SUGGESTION


def test_parser_stack_overflow_is_still_nesting(monkeypatch):
    """From 3.12 on, the parser stack limit, which carries a message, is still treated as nesting too deep, not as
    ordinary memory exhaustion"""
    text = suggestion_for(monkeypatch, MemoryError(PARSER_STACK))
    assert "nesting too deep" in text and "split up" in text and "out of memory" not in text


@pytest.mark.parametrize("error", [SyntaxError("invalid syntax"), ValueError("source code string cannot contain null bytes")],
                         ids=["syntax", "null-bytes"])
def test_syntax_and_value_errors_keep_the_syntax_advice(monkeypatch, error):
    assert suggestion_for(monkeypatch, error) == OLD_SUGGESTION


# ---------- real inputs ----------


@pytest.mark.skipif(not BEFORE_312, reason="from 3.12 on, the parser's own nesting limit raises Parser stack overflowed "
                                           "with a message")
@pytest.mark.parametrize("mode", ["off", "suspicious"])
def test_real_bare_memory_error_before_312(monkeypatch, tmp_path, mode):
    """Files within 1 MB are parsed directly at the default level too, so both off and suspicious reach this
    path"""
    monkeypatch.setenv("HEADRACE_PARSE_ISOLATION", mode)
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code("pkg/deep.py", DEEP_UNARY, {"files": []})
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert len(errors) == 1 and errors[0].message.endswith(": MemoryError")
    assert_memory_advice(errors[0].suggestion)


@pytest.mark.skipif(not BIG_STACK_VERSIONS, reason="only 3.10 has the size limit")
def test_real_size_limit_before_311(monkeypatch, tmp_path):
    monkeypatch.setenv("HEADRACE_PARSE_ISOLATION", "off")
    monkeypatch.setattr(utils, "SAFE_PARSE_MAX_CHARS", 100)
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code("pkg/z.py", "x = 1\n" * 50, {"files": []})
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert len(errors) == 1 and "source exceeds" in errors[0].message
    assert "smaller ones" in errors[0].suggestion and "3.11" in errors[0].suggestion
    assert_not_syntax_advice(errors[0].suggestion)


@pytest.mark.skipif(not BIG_STACK_VERSIONS, reason="only 3.10 uses the parse thread")
def test_real_missing_parse_thread_before_311(monkeypatch, tmp_path):
    monkeypatch.setenv("HEADRACE_PARSE_ISOLATION", "off")
    monkeypatch.setattr(utils, "_parse_state", None)

    def refuse(self):
        raise RuntimeError("can't start new thread")
    monkeypatch.setattr(threading.Thread, "start", refuse)
    large = "x = 1\n" * (utils.DIRECT_PARSE_MAX_CHARS // 6 + 10)
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code("pkg/z.py", large, {"files": []})
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert len(errors) == 1 and "cannot create the parse thread" in errors[0].message
    assert "thread" in errors[0].suggestion and "3.11" in errors[0].suggestion
    assert_not_syntax_advice(errors[0].suggestion)


@pytest.mark.skipif(not BIG_STACK_VERSIONS, reason="only 3.10 uses the parse thread")
def test_real_dead_parse_thread_before_311(monkeypatch, tmp_path):
    """The parse thread exits while the caller waits for the result (see test_review8_safe_parse): this check
    records a parse_error and the advice is to check again"""
    monkeypatch.setenv("HEADRACE_PARSE_ISOLATION", "off")
    monkeypatch.setattr(utils, "_parse_state", None)
    utils.parse_python_ast("x = 1\n", "m.py")
    gate, busy = threading.Event(), threading.Event()

    def blocking(request):
        busy.set()
        gate.wait(10)
    monkeypatch.setattr(utils, "_serve_parse_request", blocking)
    requests = utils._parse_channel().requests
    requests.put(("x = 1\n", "m.py", {}, threading.Event()))   # keep the parse thread busy
    assert busy.wait(5)
    requests.put(None)                                          # then make it exit
    outcome = {}

    def call():
        outcome["result"] = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code(
            "pkg/z.py", "y = 2\n", {"files": []})
    caller = threading.Thread(target=call, daemon=True)
    caller.start()
    time.sleep(0.2)
    gate.set()
    caller.join(10)
    assert not caller.is_alive(), "the caller keeps waiting for a parse thread that has already exited"
    errors = [v for v in outcome["result"].violations if v.type == "parse_error"]
    assert len(errors) == 1 and "the parse thread exited unexpectedly" in errors[0].message
    assert "check again" in errors[0].suggestion
    assert_not_syntax_advice(errors[0].suggestion)


# ---------- pre_flight_check recommendations ----------


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    return root


def gate_for(project, monkeypatch, error):
    raising(monkeypatch, error)
    result = PreFlightCheckTool().execute(Headrace(str(project)), {"file_path": "src/pkg/x.py", "code": "x = 1\n"})
    assert result["go_ahead"] is False
    assert any(v["type"] == "parse_error" for v in result["violations"])
    return result["recommendations"][0]


@pytest.mark.parametrize("error", MEMORY_ERRORS)
def test_pre_flight_memory_errors_do_not_say_fix_the_syntax(project, monkeypatch, error):
    text = gate_for(project, monkeypatch, error)
    assert text != SYNTAX_RECOMMENDATION
    assert_not_syntax_advice(text)
    assert not text.startswith("code too complex"), text    # these are not "code too complex"
    assert text.startswith("the code cannot be parsed: "), text   # the prefix stated in section 7 of CONFIG.md
    assert not text.endswith(SKIPPED_CHECKS)


def test_pre_flight_dead_parse_thread_recommends_checking_again(project, monkeypatch):
    text = gate_for(project, monkeypatch, MemoryError(THREAD_DIED))
    assert "check again" in text


def test_pre_flight_general_advice_has_a_single_prefix(project, monkeypatch):
    """A "code too complex" with no recognizable category and no transient attribute: the advice itself already starts
    with these words, so the prefix is not added again"""
    text = gate_for(project, monkeypatch, MemoryError("code too complex: trial parse exceeded 5 seconds"))
    assert text.count("code too complex") == 1, text
    assert text.startswith("code too complex for the parser to handle")
    assert all(name in text for name in LIMIT_SETTINGS) and "ignore_patterns" in text


@pytest.mark.parametrize("error", [SyntaxError("invalid syntax"), ValueError("source code string cannot contain null bytes")],
                         ids=["syntax", "null-bytes"])
def test_pre_flight_syntax_and_value_errors_keep_their_recommendation(project, monkeypatch, error):
    assert gate_for(project, monkeypatch, error) == SYNTAX_RECOMMENDATION


# ---------- explain_violation fixes for parse_error ----------


def test_explain_parse_error_covers_memory_size_and_thread_causes(tmp_path):
    result = ExplainViolationTool().execute(Headrace(str(tmp_path)),
                                            {"violation_type": "parse_error", "message": "MemoryError"})
    fixes = result["fixes"]
    memory = [f for f in fixes if "MemoryError without a message" in f]
    size = [f for f in fixes if "size limit" in f]
    thread = [f for f in fixes if utils.PARSE_THREAD_DIED_PREFIX in f]
    assert len(memory) == 1 and "split up" in memory[0] and "smaller" in memory[0] and "3.12" in memory[0]
    assert len(size) == 1 and "smaller" in size[0] and "3.11" in size[0] and utils.NO_PARSE_THREAD_PREFIX in size[0]
    assert utils.SOURCE_TOO_LARGE_PREFIX in size[0]
    assert len(thread) == 1 and "check again" in thread[0] and "3.11" in thread[0]
    for text in fixes:
        assert not FULL_WIDTH.search(text), text
