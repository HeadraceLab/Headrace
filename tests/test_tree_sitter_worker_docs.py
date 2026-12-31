"""The documents describe the tree-sitter worker process and the raised size limit the way the code behaves.

- GUIDE.md: the environment variable table has HEADRACE_TREE_SITTER_MAX_KB with the default 256,
  HEADRACE_TREE_SITTER_TIMEOUT (2), HEADRACE_TREE_SITTER_MEMORY_MB (512) and HEADRACE_TREE_SITTER_STARTUP_TIMEOUT (10);
  the size row of the feature table gives the default; the "Regex-based parsing is approximate" limitation says
  tree-sitter runs under a time limit and what happens on a timeout, that the worker starts with this process's
  sys.path, and what the circuit breaker does (in the one sentence every document uses, see BREAKER_SENTENCE at the
  end), and no longer lists the worker as a to-do; the project layout lists ts_worker.py;
- CONFIG.md: section 4 gives the default and quotes every function length note of the worker;
- docs/API.md: the CheckResult notes include every note of the worker, the function_lines paragraph gives the
  default, and the tree-sitter section names the worker module, its environment variables, the handshake, the
  reasons and the circuit breaker;
- docs/CHANGELOG.md: the Unreleased section records the worker, the new default, the handshake, the startup limit,
  the circuit breaker and the warning for an invalid size limit;
- docs/TESTING.md does not pin the old default.
"""
import re
from pathlib import Path

import _changelog
from headrace import ts_worker
from headrace.core import JS_FUNCTION_LENGTH_SKIPS
from headrace.tree_sitter_parser import DEFAULT_TREE_SITTER_MAX_KB, FAILURE_WARNINGS

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
TESTING = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
DOCS = {"docs/GUIDE.md": README, "CONFIG.md": CONFIG, "docs/API.md": API, "docs/TESTING.md": TESTING}


def _row(name):
    return next(line for line in README.splitlines() if line.startswith(f"| `{name}` |"))


def _bullet(start):
    return next(line for line in README.splitlines() if line.startswith(f"- **{start}**"))


def test_the_default_is_256_kb_everywhere():
    assert DEFAULT_TREE_SITTER_MAX_KB == 256
    for name, text in DOCS.items():
        assert "default 4 KB" not in text, name
        assert "(default 4)" not in text, name
    row = _row("HEADRACE_TREE_SITTER_MAX_KB")
    assert row.rstrip().endswith("| `256` |")
    assert "default 256 KB" in CONFIG
    assert "default 256 KB" in API
    assert "`HEADRACE_TREE_SITTER_MAX_KB` (default 256 KB)" in next(
        line for line in README.splitlines() if line.startswith("| Size limits |"))


def test_the_readme_lists_the_timeout_and_memory_variables():
    timeout = _row("HEADRACE_TREE_SITTER_TIMEOUT")
    assert timeout.rstrip().endswith(f"| `{ts_worker.DEFAULT_TIMEOUT:g}` |")
    assert "worker process" in timeout and "regex path" in timeout
    memory = _row("HEADRACE_TREE_SITTER_MEMORY_MB")
    assert memory.rstrip().endswith(f"| `{ts_worker.DEFAULT_MEMORY_MB}` |")
    assert "worker process" in memory
    size = _row("HEADRACE_TREE_SITTER_MAX_KB")
    assert "`HEADRACE_TREE_SITTER_TIMEOUT`" in size


def test_the_readme_lists_the_startup_limit():
    row = _row("HEADRACE_TREE_SITTER_STARTUP_TIMEOUT")
    assert row.rstrip().endswith(f"| `{ts_worker.DEFAULT_STARTUP_TIMEOUT:g}` |")
    assert "worker process" in row and "regex path" in row
    assert "`HEADRACE_TREE_SITTER_STARTUP_TIMEOUT`" in _row("HEADRACE_TREE_SITTER_TIMEOUT")  # the per-file limit counts from the request


def test_the_known_limitation_describes_the_handshake_and_the_circuit_breaker():
    bullet = _bullet("Regex-based parsing is approximate")
    assert "`sys.path`" in bullet
    assert "`HEADRACE_TREE_SITTER_STARTUP_TIMEOUT` (default 10 seconds)" in bullet
    assert ts_worker.MAX_CONSECUTIVE_FAILURES == 3 and "three in a row" in bullet
    assert JS_FUNCTION_LENGTH_SKIPS[ts_worker.GRAMMAR_MISSING] in bullet
    assert JS_FUNCTION_LENGTH_SKIPS[ts_worker.WORKER_DISABLED] in bullet


def test_the_known_limitation_describes_the_time_limit():
    bullet = _bullet("Regex-based parsing is approximate")
    assert "to-do" not in bullet and "later version" not in bullet
    assert "worker process" in bullet
    assert "`HEADRACE_TREE_SITTER_TIMEOUT` (default 2 seconds)" in bullet
    assert "`HEADRACE_TREE_SITTER_MAX_KB` (default 256 KB)" in bullet
    assert "`HEADRACE_TREE_SITTER_MEMORY_MB`" in bullet
    assert JS_FUNCTION_LENGTH_SKIPS[ts_worker.TIMED_OUT] in bullet
    assert "the function length (lines) of JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ functions is likewise recorded as 0" in bullet
    assert "measured on the worst grammar library" in bullet


def test_the_project_layout_lists_the_worker_module():
    layout = re.search(r"^## Project layout\n+```\n(.*?)```", README, re.S | re.M).group(1)
    assert "ts_worker.py" in layout


def test_config_and_api_quote_every_function_length_note():
    reasons = (ts_worker.TIMED_OUT, ts_worker.OVER_MEMORY, ts_worker.ANSWER_TOO_LARGE, ts_worker.WORKER_FAILED,
               ts_worker.GRAMMAR_MISSING, ts_worker.WORKER_DISABLED)  # ANSWER_TOO_LARGE: line K8 L1
    assert set(reasons) == set(FAILURE_WARNINGS)
    for reason in reasons:
        note = JS_FUNCTION_LENGTH_SKIPS[reason]
        assert f'"{note}"' in CONFIG, note
        assert f'"{note}"' in API, note


def test_the_api_describes_the_worker():
    section = API[API.index("### Tree-sitter (`headrace.tree_sitter_parser`)"):API.index("### Benchmarks")]
    assert "`headrace.ts_worker`" in section
    assert "`HEADRACE_TREE_SITTER_TIMEOUT`" in section and "`HEADRACE_TREE_SITTER_MEMORY_MB`" in section
    assert "`TreeSitterFailure`" in section
    for reason in ("TIMED_OUT", "OVER_MEMORY", "ANSWER_TOO_LARGE", "WORKER_FAILED", "GRAMMAR_MISSING", "WORKER_DISABLED"):
        assert f"`ts_worker.{reason}`" in section, reason
    assert "`HEADRACE_TREE_SITTER_STARTUP_TIMEOUT`" in section and "`ts_worker.startup_timeout_seconds()`" in section
    assert "`sys.path`" in section and "`languages()`" in section and "`reset_failures()`" in section
    assert "`parser.grammar_installed(path)`" in section
    assert "`ts_worker.MAX_CONSECUTIVE_FAILURES`" in section
    assert "`parse_isolation.python_child_check()`" in section
    assert "`warning`" in API[API.index("### Scanning and analysis"):API.index("### graph.json sync")]


def test_the_changelog_records_the_worker_and_the_new_default():
    unreleased = _changelog.section("internal 0.1.1")
    assert "`HEADRACE_TREE_SITTER_TIMEOUT`" in unreleased
    assert "`HEADRACE_TREE_SITTER_MEMORY_MB`" in unreleased
    assert "256 KB" in unreleased
    assert JS_FUNCTION_LENGTH_SKIPS[ts_worker.TIMED_OUT] in unreleased


def test_the_changelog_records_the_handshake_the_startup_limit_and_the_circuit_breaker():
    unreleased = _changelog.section("internal 0.1.1")
    assert "`sys.path`" in unreleased
    assert "`HEADRACE_TREE_SITTER_STARTUP_TIMEOUT`" in unreleased
    assert ts_worker.MAX_CONSECUTIVE_FAILURES == 3 and "three in a row" in unreleased
    assert JS_FUNCTION_LENGTH_SKIPS[ts_worker.GRAMMAR_MISSING] in unreleased
    assert JS_FUNCTION_LENGTH_SKIPS[ts_worker.WORKER_DISABLED] in unreleased
    assert any("`HEADRACE_TREE_SITTER_MAX_KB`" in line and "invalid" in line and "warning" in line
               for line in unreleased.splitlines())


# ---------- the circuit breaker, in one sentence everywhere ----------

# What counts toward the breaker, what disables the worker, when it is retried, and what does not count: the GUIDE's
# known limitation, the CHANGELOG, the skipped-check note and the worker section of docs/API.md all say it this way
BREAKER_SENTENCE = ("requests that time out, exceed the memory limit, or end the worker process count toward the "
                    "breaker (three in a row disable the worker; it is retried after "
                    "`HEADRACE_TREE_SITTER_RETRY_SECONDS`); grammar-missing and error answers do not count")
FOR_GOOD = ("for the rest of this process", "for the rest of the process")


def _api_section():
    return API[API.index("### Tree-sitter (`headrace.tree_sitter_parser`)"):API.index("### Benchmarks")]


def _api_disabled_note():
    return next(line for line in API.splitlines()
                if line.startswith(f'- "{JS_FUNCTION_LENGTH_SKIPS[ts_worker.WORKER_DISABLED]}"'))


def test_the_known_limitation_states_the_breaker_sentence():
    bullet = _bullet("Regex-based parsing is approximate")
    assert BREAKER_SENTENCE in bullet
    assert not any(phrase in bullet for phrase in FOR_GOOD)
    assert "`HEADRACE_TREE_SITTER_RETRY_SECONDS` (default 300 seconds)" in bullet


def test_the_changelog_states_the_breaker_sentence():
    unreleased = _changelog.section("internal 0.1.1")
    assert BREAKER_SENTENCE in unreleased
    assert not any(phrase in unreleased for phrase in FOR_GOOD)
    assert "`HEADRACE_TREE_SITTER_RETRY_SECONDS`" in unreleased and "300" in unreleased


def test_the_api_states_the_breaker_sentence_in_the_note_and_in_the_worker_section():
    assert BREAKER_SENTENCE in _api_disabled_note()
    section = _api_section()
    assert BREAKER_SENTENCE in section
    assert not any(phrase in section or phrase in _api_disabled_note() for phrase in FOR_GOOD)
    assert "`ts_worker.retry_seconds()`" in section and "`HEADRACE_TREE_SITTER_RETRY_SECONDS`" in section
    assert "one failure per file" in section or "one failure" in section


def test_the_readme_lists_the_retry_period():
    row = _row("HEADRACE_TREE_SITTER_RETRY_SECONDS")
    assert row.rstrip().endswith(f"| `{ts_worker.DEFAULT_RETRY_SECONDS:g}` |")
    assert "worker process" in row and "regex path" in row
    timeout = _row("HEADRACE_TREE_SITTER_TIMEOUT")
    assert "`HEADRACE_TREE_SITTER_RETRY_SECONDS`" in timeout
    assert not any(phrase in timeout for phrase in FOR_GOOD)


def test_the_readme_says_what_an_infinite_size_limit_means():
    row = _row("HEADRACE_TREE_SITTER_MAX_KB")
    assert "no limit" in row or "largest" in row


# ---------- the same content is not parsed again after a failure ----------

# The handle remembers the most recent failures by file path and content: the GUIDE's known limitation, the
# CHANGELOG and the worker section of docs/API.md say so in this sentence, next to "at most one failure"
SAME_CONTENT_SENTENCE = "the same content is not parsed again after a failure until it changes"


def test_the_known_limitation_states_that_the_same_content_is_not_parsed_again():
    bullet = _bullet("Regex-based parsing is approximate")
    # Failures are remembered by file path and content, so the limit is one failure per file content, as in CONFIG
    assert "each file content counts at most one failure" in bullet.lower()
    assert "Each file counts at most one failure" not in bullet
    assert SAME_CONTENT_SENTENCE in bullet
    assert "`HEADRACE_TREE_SITTER_RETRY_SECONDS`" in bullet[bullet.index(SAME_CONTENT_SENTENCE):]


def test_the_changelog_states_that_the_same_content_is_not_parsed_again():
    unreleased = _changelog.section("internal 0.1.1")
    assert "each file content counts at most one failure" in unreleased.lower()
    assert "Each file counts at most one failure" not in unreleased
    assert SAME_CONTENT_SENTENCE in unreleased


def test_the_api_states_that_the_same_content_is_not_parsed_again():
    section = _api_section()
    assert SAME_CONTENT_SENTENCE in section
    assert f"`ts_worker.RECENT_FAILURES`, {ts_worker.RECENT_FAILURES}" in section
    assert "counted" in section[section.index(SAME_CONTENT_SENTENCE):]


def test_the_readme_retry_row_covers_the_remembered_content():
    assert "remember" in _row("HEADRACE_TREE_SITTER_RETRY_SECONDS")


def test_config_section_4_describes_the_cooldown_and_the_remembered_content():
    section = CONFIG[CONFIG.index("## 4. Size limits"):CONFIG.index("## 5. Duplicate detection")]
    disabled_note = JS_FUNCTION_LENGTH_SKIPS[ts_worker.WORKER_DISABLED]
    after = section[section.index(disabled_note):]
    assert "`HEADRACE_TREE_SITTER_RETRY_SECONDS`" in after and "300" in after
    assert SAME_CONTENT_SENTENCE in section
    assert not any(phrase in section for phrase in FOR_GOOD)
    # Failures are remembered by file path and content, so the limit is one failure per file content
    assert "each file content counts at most one failure" in section.lower()
    assert "Each file counts at most one failure" not in section


def test_the_worker_module_points_at_the_readme_for_invalid_values():
    doc = ts_worker.__doc__
    assert '"Environment variables" in docs/GUIDE.md' in doc
    assert "CONFIG.md" not in doc
