"""The known exceptions of line LH of design K13 (the holes) leave with their family's mend: the frame L0 wrote rows
that recorded today's reading of these forms as known exceptions naming their ledger rows, and "the known-exception
frames record today's reading until the family moves, and leave with it" (the designer, 2026-12-22, his letter 4).
For each family of the line, no row of its family's file names one of its ledger rows and says "known exception"."""
import re

import pytest

from conformance import lexical_forms

# The family of the table of languages (its file tests/conformance/lexical_forms_<family>.py) -> the ledger rows of
# line LH whose forms that family's lexer reads
LINE_LH = {"js": ("N-60",), "php": ("N-58", "N-197"), "jvm": ("N-56", "N-81")}


@pytest.mark.parametrize("family", sorted(LINE_LH))
def test_no_row_of_the_line_s_ledger_rows_is_left_a_known_exception(family):
    rows = lexical_forms.family_module(family).ROWS
    left = [(row.language, row.kind, row.name) for row in rows
            if "known exception" in row.note
            and any(re.search(r"\b" + re.escape(row_id) + r"\b", row.note) for row_id in LINE_LH[family])]
    assert left == []
