"""A missing PyYAML (feature wishes of 2026-11-20, ruling A14): the import in config.py raises ModuleNotFoundError
(name kept) whose message is one line saying what to do and for which interpreter, still contains
"No module named 'yaml'", and is raised from None. The child interpreter runs with -S, so its site-packages (and
PyYAML in them) are not on the path, while PYTHONPATH still brings this checkout's src."""
import os
import subprocess
import sys
from pathlib import Path

from headrace.visible import visible

SRC = Path(__file__).resolve().parents[1] / "src"
PROBE = """
import sys
try:
    import headrace
except ModuleNotFoundError as e:
    print(type(e).__name__, e.name, e.__cause__ is None, e.__suppress_context__, sep="|")
    print(e)
"""


def child(code):
    env = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, "-S", "-c", code], capture_output=True, text=True, env=env, timeout=60)


def expected():
    return (f"Headrace needs PyYAML, which this interpreter ({visible(sys.executable)}) does not have: install it with "
            "\"pip install pyyaml\" or run Headrace with another interpreter (No module named 'yaml')")


def test_the_error_keeps_its_type_and_name_and_is_raised_from_none():
    out = child(PROBE).stdout.splitlines()
    assert out[0] == "ModuleNotFoundError|yaml|True|True"


def test_the_message_is_one_line_that_says_what_to_do():
    out = child(PROBE).stdout.splitlines()
    assert out[1:] == [expected()]


# From Python 3.15 on the interpreter itself appends a hint to the shown line of any ModuleNotFoundError when site
# initialization is disabled, as -S (this test's own way to hide PyYAML) does; the message of the error is unchanged
SITE_HINT = ". Site initialization is disabled, did you forget to add the site-packages directory to sys.path or to"


def test_the_traceback_ends_with_that_line():
    proc = child("import headrace.cli")
    assert proc.returncode == 1
    line, shown = proc.stderr.splitlines()[-1], f"ModuleNotFoundError: {expected()}"
    assert line == shown or (sys.version_info >= (3, 15) and line.startswith(shown + SITE_HINT)), line
