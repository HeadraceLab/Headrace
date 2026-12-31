"""UnusedImportsChecker: without a tree, the code is parsed with checkers.base.parse_python (as ForbiddenPatternChecker
does), so a leading BOM is accepted and code that does not parse yields no finding; the strings of a Literal[...]
annotation, and the strings from the second argument of Annotated[...] on, are values, not names, so they do not use an
import."""
import pytest

from headrace.checkers.unused_imports import UnusedImportsChecker


def _unused(code, tree=None):
    return [v.message for v in UnusedImportsChecker({"enabled": True}).check(code, "src/a.py", tree=tree)]


# ---------- parsing without a tree ----------

@pytest.mark.parametrize("code", ["import os\ndef f(:\n", "import os\nx = (\n", "import os\n\x00\n"])
def test_code_that_does_not_parse_yields_no_finding(code):
    assert _unused(code) == []


def test_a_leading_bom_is_accepted():
    assert _unused("﻿import os\nimport re\nre.compile('x')\n") == ["unused import 'os'"]


# ---------- strings that are values ----------

@pytest.mark.parametrize("annotation", [
    "Literal['os']",
    "typing.Literal['os', 'json']",
    "Optional[Literal['os']]",
    "'Literal[\"os\"]'",
    "Annotated[int, 'os']",
    "Annotated['Path', 'os', 'json']",
    "typing.Annotated[int, 'os']",
])
def test_strings_of_literal_and_annotated_metadata_are_not_references(annotation):
    code = (f"import typing\nfrom typing import Annotated, Literal, Optional\nfrom pathlib import Path\nimport os\n"
            f"import json\n\ndef f(x: {annotation}) -> None:\n    return typing, Annotated, Literal, Optional, Path\n")
    found = _unused(code)
    assert "unused import 'os'" in found, found
    assert "unused import 'Path' from 'pathlib'" not in found, found


def test_the_first_argument_of_annotated_is_still_read():
    code = ("from typing import Annotated\nfrom pathlib import Path\n\n"
            "def f(x: Annotated['Path', 'meta']) -> None:\n    return Annotated\n")
    assert _unused(code) == []


def test_names_inside_literal_still_count():
    code = ("import enum\nfrom typing import Literal\nimport colors\n\n"
            "def f(x: 'Literal[colors.RED]') -> None:\n    return enum, Literal\n")
    assert _unused(code) == []


def test_literal_named_only_inside_a_string_annotation_is_used():
    code = "from typing import Literal\n\ndef f(x: 'Literal[\"a\"]') -> None:\n    return x\n"
    assert _unused(code) == []
