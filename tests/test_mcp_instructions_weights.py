"""The weights' sentence of the MCP instructions (rework RW1 of 2026-11-20, review finding F1; the fitting of
2026-12-06, headrace.mcp_fitting): the first piece of the one order, added to the pass line where the text with it
still fits, after the lines of the summary. The lists start at the length main gave them (the first length at which
the summary's lines fit, mcp_fitting._base_limit) and the weights come before every longer list, so the sentence never
costs a project an entry of the list as it starts; that length itself moves when the lines grow or shrink, as they
did when the values were quoted (the test of the nine layers holds the figure)."""
import re

import pytest

from headrace import Headrace
from headrace.mcp_sections import weights_sentence
from headrace.mcp_server import server_instructions
from _instructions_budget import DIRECTORY_CHARS
from _instructions_fitting import first_piece_fits, left_out, pointed, sent

NAMES = ("presentation", "application", "domain", "infrastructure", "persistence", "integration", "shared",
         "tooling", "adapters", "reporting", "scheduling", "messaging")


def rules(layers, extras=False):
    text = "layers:\n"
    for i, name in enumerate(NAMES[:layers]):
        text += (f"  - name: {name}\n    pattern: \"src/{name}/**\"\n"
                 f"    forbidden_dependencies: [{', '.join(NAMES[:min(i, 2)])}]\n")
    if extras:
        text += ("exemptions:\n" + "".join(f"  - pattern: legacy{i}/**\n    reason: frozen\n" for i in range(6))
                 + "size:\n  overrides:\n" + "".join(f"    - pattern: tests{i}/**\n      max_file_lines: 900\n"
                                                    for i in range(4)))
    return text


def project(root, layers, extras=False):
    (root / ".headrace").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(rules(layers, extras), encoding="utf-8")
    for name in NAMES[:layers]:
        (root / "src" / name).mkdir(parents=True)
        (root / "src" / name / "m.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    return root


def main_part(text: str) -> str:
    """text without the lines of ruling Q9 (the deviations and the pointer): they come after every sentence of the
    budget these tests hold and take only the room left (tests/test_mcp_deviations.py)"""
    from headrace.mcp_deviations import HEAD, POINTER, SHORT_POINTER
    return "\n".join(line for line in text.splitlines() if not line.startswith(HEAD)
                     and line not in (POINTER, SHORT_POINTER) and " changed from the built-in defaults: " not in line)


# A shown path of the width the budget counts every path at (AZ13-5, the designer's answer 5 B of 2026-12-03): the
# lengths these tests measure are then the lengths the budget counts
PATH_120 = "/" + "p" * (DIRECTORY_CHARS - 1)


@pytest.fixture(autouse=True)
def _width_120(monkeypatch):
    from headrace import mcp_sections
    monkeypatch.setattr(mcp_sections, "path_shown", lambda path: PATH_120)


def _weights_and_whether_they_fit(root, roots) -> tuple:
    """(whether the text has the weights, whether they fit at their turn) where every line of the summary is sent;
    (True, True) where nothing is left out"""
    guard, text = sent(root, roots)  # what every text of the fitting holds: tests/_instructions_fitting.py
    has = " " + weights_sentence(guard.config) in text
    if not pointed(text):
        return has, True
    assert not [name for name in left_out(guard, roots, text) if name.startswith("line ")], text
    return has, first_piece_fits(guard, roots, "weights")


@pytest.mark.parametrize("roots", [False, True], ids=["env", "roots"])
@pytest.mark.parametrize("extras", [False, True], ids=["plain", "exemptions-overrides"])
@pytest.mark.parametrize("layers", range(1, 13))
def test_the_sentence_is_sent_exactly_where_it_fits_after_the_lines(tmp_path, layers, extras, roots):
    """The weights are the first piece of the one order: with every line of the summary sent, they are in the text
    exactly when they fit beside the lines (the lists at the length main gave them), the count of the deviations and
    the short pointer; and no list is shorter than main sent it (sent)"""
    has, fits = _weights_and_whether_they_fit(project(tmp_path / "p", layers, extras), roots)
    assert has == fits


def test_both_sides_of_the_budget_s_edge_occur(tmp_path):
    seen = {_weights_and_whether_they_fit(project(tmp_path / f"{layers}{extras}{roots}", layers, extras), roots)[0]
            for layers in range(1, 13) for extras in (False, True) for roots in (False, True)}
    assert seen == {True, False}


def test_the_project_of_the_finding_lists_what_main_lists(tmp_path):
    """Nine layers: what the line leaves out is the last layers, by the fitting's own order, and the count of the rest
    ends the line: the designer's answer 1 of 2026-12-12, "drop the lowest priority first and keep the pointer ... not
    a silent cut". The figure is held (the independent look's M5): five are listed and the line ends "and 4 more
    layers.", since every value is quoted (announced; measured again on 2026-12-17 with the directory quoted). Main
    listed eight and ended "and 1 more layers.": a figure that moves with an announced change of the text's length,
    and a change that moves it again fails here. The project lies under a long name, so the text is the same on
    every machine"""
    guard, text = sent(project(tmp_path / ("p" * 170), 9))
    layers = next(line for line in text.splitlines() if line.startswith("Layers: "))
    shown = re.findall(r"'([a-z]+)' \('src/", layers)
    assert shown == list(NAMES[:5]), layers
    assert layers.endswith("; and 4 more layers.") and "adapters" not in layers


def test_a_small_project_gets_the_sentence(tmp_path):
    text = server_instructions(Headrace(str(project(tmp_path / "p", 2))))
    assert "A check passes when it has no error-level violation and its risk score is below 60. " + \
        weights_sentence({}) in text.splitlines()
