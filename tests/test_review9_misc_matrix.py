"""Review round 9 integration fix: scripts/test-matrix.sh must pass the parse isolation level into the Linux
containers.

--linux used to pass only HEADRACE_PRIVATE_TERMS into the container, not HEADRACE_TEST_PARSE_ISOLATION: a level given
on the host still left the container running the default level alone. This checks the script: when the variable
is set, it is passed into the container with -e (handled the same way as HEADRACE_PRIVATE_TERMS), and the su used
to run the tests as an ordinary user in the container has no -/-l (so the environment is kept). For an actual run,
see the podman verification in the report.
"""
import re
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "test-matrix.sh"


def _linux_block():
    text = SCRIPT.read_text(encoding="utf-8")
    return text[text.index("if [[ $WITH_LINUX == 1 ]]"):]


def test_parse_isolation_mode_is_passed_into_containers():
    block = _linux_block()
    assert re.search(r'if \[\[ -n "\$\{HEADRACE_TEST_PARSE_ISOLATION:-\}" \]\]', block)
    assert '-e "HEADRACE_TEST_PARSE_ISOLATION=$HEADRACE_TEST_PARSE_ISOLATION"' in block


def test_container_test_run_keeps_the_environment():
    block = _linux_block()
    su = re.findall(r"\bsu\s+(\S+)\s+(\S+)", block)
    assert su and all(flag not in ("-", "-l", "--login") for flag, _ in su), su


def test_usage_mentions_the_mode_variable():
    head = SCRIPT.read_text(encoding="utf-8").split("set -euo pipefail")[0]
    assert "HEADRACE_TEST_PARSE_ISOLATION" in head
