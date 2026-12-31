"""The conformance suite's lists (stage S0 of the structure plan): one module per cross-cutting thing (a kind of
finding, a field of a check result, a language, an argument of a tool, a key), each a list gathered out of today's
code that imports the program's own table where one exists and adds only the columns it lacks. The tests named
tests/test_conformance_*.py are generated from these lists; nothing here is imported by the program."""

try:  # the grid's cells assert inside conformance.state_cells: rewritten, a red cell prints its items (M2)
    import pytest
    pytest.register_assert_rewrite("conformance.state_cells")
except ImportError:  # a script of the package run without pytest (base_outputs.py) asserts nothing there
    pass
