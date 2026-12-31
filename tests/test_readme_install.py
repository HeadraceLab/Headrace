"""The GUIDE's Install step works for the first command a macOS user copies (E2E P-008, P-019).

On a Mac, `pip` is often no command at all, `pip3` may be the system's own Python, older than the floor (which builds
an `UNKNOWN-0.0.0` package and reports success), and Homebrew's `pip3` refuses to install outside a virtual
environment (PEP 668), with `--break-system-packages` as its last suggestion. So the Install step opens with the
requirement, Python 3.10 or later, leads with pipx and uv tool, which work on a Python managed by the operating system
or by Homebrew, and gives pip only inside a virtual environment, as `python3 -m pip install .`. It states what works,
in positive terms.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
COMMAND = re.compile(r"^(?:pipx|uv tool|python3 -m pip|pip3?) install\b", re.M)


def _install_step():
    quick = README.split("\n### 1. Install\n", 1)[1]
    return quick.split("\n### 2. ", 1)[0]


def test_the_install_step_opens_with_the_requirement():
    """Mutant: the step opens with "Headrace is installed from a source checkout:" alone (the text at 79fd735a)"""
    first_paragraph = _install_step().strip().split("\n\n", 1)[0]
    assert "Python 3.10 or later" in first_paragraph


def test_the_first_install_commands_are_pipx_and_uv_tool():
    """Mutant: the first command block starts with pip install . (the text at 79fd735a)"""
    commands = [m.group(0) for m in COMMAND.finditer(_install_step())]
    assert commands[:2] == ["pipx install", "uv tool install"], commands
    step = _install_step()
    managed = step.index("managed by the operating system or by Homebrew")
    assert managed < step.index("pipx install"), "the managed Python is named before the commands that fit it"


def test_pip_is_run_as_python3_m_pip_inside_a_virtual_environment():
    step = _install_step()
    assert not re.search(r"^pip3? install", step, re.M), "a bare pip command"
    assert step.index("python3 -m venv") < step.index("python3 -m pip install .")


def test_the_install_step_states_what_works():
    step = _install_step()
    for phrase in ("refused", "not supported", "does not work", "--break-system-packages"):
        assert phrase not in step, phrase
