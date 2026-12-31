"""Guard 2 of the systemic guards holds standard error as an output of every call (conformance.entry_calls.recorded):
what an entry point prints there must reach the record, never the real standard error (the second look at d70c56cf,
L2: the enforcement layer's loading warning escaped at three entry points). Walked over every one-file entry point
of the result table on the project whose rules file cannot be loaded, the state that prints the most."""
import pytest

from conformance.entry_calls import recorded
from conformance.result_calls import ONE_FILE
from conformance.states import build_state


@pytest.mark.parametrize("entry", sorted(ONE_FILE))
def test_every_entry_point_prints_into_the_record_only(tmp_path, capsys, entry):
    root = build_state(tmp_path, "unloadable")
    capsys.readouterr()
    _, side = recorded(ONE_FILE[entry], root, "src/case.py", (root / "src/case.py").read_text(encoding="utf-8"))
    leaked = capsys.readouterr()
    assert (leaked.out, leaked.err) == ("", ""), side
