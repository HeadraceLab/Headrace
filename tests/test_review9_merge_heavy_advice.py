"""Review round 9 wrap-up (merged tree): the suggestion when an import name's worst-case estimated memory is not
below the built-in budget and the name is rejected outright.

Parse isolation rejects such names outright without starting a subprocess. Originally the reason was
"code too complex: the name in the import statement is estimated, in the worst case, to take N MB of memory, not
below the memory limit of M MB" (transient=True); after the integration fix, the rejection is always by the built-in
budget (1 MB) with transient=False, the reason becomes "... to take N MB of memory, not below the built-in budget of
1 MB", and when the estimate is also not below HEADRACE_PARSE_MEMORY_MB, ", also not below the memory limit of M MB" is
appended. The suggestion is a category of its own (recognized by "in the worst case" in
the reason, checked before transient, accepting both the old and the new reason): the name is abnormally long
(real code is never like this) and was rejected outright; shorten the name or exempt the file with
enforcement.ignore_patterns. The budget is a constant, so raising the memory limit does not help and is no longer
suggested. The pre_flight_check suggestion still starts with "code too complex: ", and explain_violation lists this
case too.
"""
import re

import pytest

from headrace import parse_isolation as iso
from headrace import utils
from headrace.checkers.base import parse_python
from headrace.core import CoreChecker
from headrace.guard import Headrace
from headrace.tools.check_tools import PreFlightCheckTool
from headrace.tools.explain_tools import ExplainViolationTool

# English messages use ASCII punctuation: no full-width or CJK punctuation
FULL_WIDTH = re.compile("[\u3000-\u303f\uff00-\uffef]")
# The two reasons after the integration fix, plus the original reason (parse isolation before the merge): all
# must fall into this category
HEAVY_DETAILS = [
    pytest.param("code too complex: the name in the import statement is estimated, in the worst case, to take 4 MB of "
                 "memory, not below the built-in budget of 1 MB", False, id="budget"),
    pytest.param("code too complex: the name in the import statement is estimated, in the worst case, to take 4800 MB of "
                 "memory, not below the built-in budget of 1 MB, also not below the memory limit of 1024 MB",
                 False, id="budget-and-limit"),
    pytest.param("code too complex: the name in the import statement is estimated, in the worst case, to take 4800 MB of "
                 "memory, not below the memory limit of 1024 MB", True, id="before-merge"),
]
HEAVY_DETAIL = ("code too complex: the name in the import statement is estimated, in the worst case, to take 4 MB of "
                "memory, not below the built-in budget of 1 MB")
TRIAL_LIMIT_DETAIL = "code too complex: trial parse used more than 1024 MB of memory"
# 15 dots, 20479 a's per segment: the estimate is exactly 75 MB (see BOUNDARY in test_review9_iso_9d_guard.py),
# while the source is only 320,000 characters
HEAVY_IMPORT = "import " + ".".join(["a" * 20479] * 16) + "\n"
TRIAL_WORDING = "the trial parse did not finish within the limits"


class TransientComplexity(MemoryError):
    transient = True


class SettledComplexity(MemoryError):
    transient = False


def suggestion_for(monkeypatch, error):
    def fake(source, filename="<unknown>"):
        raise error
    monkeypatch.setattr(utils, "parse_python_ast", fake)
    tree, violation = parse_python("x = 1\n", "pkg/a.py")
    assert tree is None and violation.type == "parse_error"
    return violation.suggestion


def assert_heavy_advice(text):
    assert "abnormally long" in text and "real code" in text and "built-in budget" in text and "rejected outright" in text, text
    assert "enforcement.ignore_patterns" in text, text
    assert "HEADRACE_PARSE_MEMORY_MB" not in text, text                # the budget is a constant; raising the memory limit does not help
    assert TRIAL_WORDING not in text and "time" not in text, text            # no trial parse
    assert "HEADRACE_PARSE_TIMEOUT" not in text, text                 # raising the time limit does not help
    assert "syntax" not in text and not FULL_WIDTH.search(text), text


@pytest.fixture
def heavy_rejected(monkeypatch):
    """The real path: default level, memory limit 75 MB; HEAVY_IMPORT's estimate is exactly not below the limit,
    so it is rejected outright without a subprocess"""
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    monkeypatch.setenv(iso.MEMORY_ENV, "75")
    monkeypatch.setattr(iso, "_child_check", None)
    monkeypatch.setattr(iso.subprocess, "Popen", lambda *a, **k: pytest.fail("should not start a subprocess"))


# ---------- checkers/base.py: the suggestion on the violation itself ----------

@pytest.mark.parametrize("detail, transient", HEAVY_DETAILS)
def test_estimate_rejection_gets_its_own_advice(monkeypatch, detail, transient):
    error = (TransientComplexity if transient else SettledComplexity)(detail)
    assert_heavy_advice(suggestion_for(monkeypatch, error))


def test_trial_memory_limit_keeps_the_limits_advice(monkeypatch):
    """Control: a trial parse that really exceeds the memory limit still gets the "the trial parse did not finish within the limits" advice"""
    text = suggestion_for(monkeypatch, TransientComplexity(TRIAL_LIMIT_DETAIL))
    assert text.startswith(TRIAL_WORDING) and "HEADRACE_PARSE_TIMEOUT" in text


def test_real_estimate_rejection_through_the_checker(heavy_rejected, tmp_path):
    """A real estimate rejection (the reason comes from parse isolation): the classification relies on the wording
    of the reason, so this fails if the wording changes. When the estimate is not below the memory limit, the reason
    from parse isolation, both before and after the merge, contains the "in the worst case" and "not below the memory limit" wording"""
    with pytest.raises(MemoryError, match="not below the memory limit of 75 MB"):
        utils.parse_python_ast(HEAVY_IMPORT, "z.py")
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code("pkg/z.py", HEAVY_IMPORT, {"files": []})
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert len(errors) == 1 and "not below the memory limit of 75 MB" in errors[0].message and "in the worst case" in errors[0].message
    assert_heavy_advice(errors[0].suggestion)


# ---------- pre_flight_check recommendations ----------

def test_pre_flight_estimate_rejection_recommendation(heavy_rejected, tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    result = PreFlightCheckTool().execute(Headrace(str(root)), {"file_path": "src/pkg/x.py", "code": HEAVY_IMPORT})
    assert result["go_ahead"] is False
    text = result["recommendations"][0]
    assert text.startswith("code too complex: ") and not text.startswith("code too complex: code too complex")
    assert_heavy_advice(text)


# ---------- explain_violation fixes for parse_error ----------

def test_explain_parse_error_lists_the_estimate_rejection(tmp_path):
    fixes = ExplainViolationTool().execute(Headrace(str(tmp_path)),
                                           {"violation_type": "parse_error", "message": HEAVY_DETAIL})["fixes"]
    heavy = [f for f in fixes if "worst-case" in f]
    assert len(heavy) == 1, fixes
    assert "abnormally long" in heavy[0] and "built-in budget" in heavy[0] and "rejected outright" in heavy[0]
    assert "enforcement.ignore_patterns" in heavy[0]
    assert "HEADRACE_PARSE_MEMORY_MB" not in heavy[0] and "HEADRACE_PARSE_TIMEOUT" not in heavy[0]
    assert not FULL_WIDTH.search(heavy[0])
