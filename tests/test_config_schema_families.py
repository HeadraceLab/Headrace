"""A key or section without effect for a family, in that family's file (review F1 of the brief schema): rules check
warns that it has no effect and reads nothing in it, so the family's schema takes any value there and says why in
its description. Generated from the table: every pair of a family and a per-language key without effect for it whose
parent has one (the place where rules check's warning stands), with a wrong value, and for a section an unknown key
and a wrong value of each of its keys."""
import pytest

from conformance.key_samples import bad, doc_with, unknown_name
from conformance.schema_subset import errors
from headrace.config_keys import FAMILIES, LANGUAGE, ROWS, RULES_FILE, children, row
from test_config_schema_truth import loader_errors, schemas, write_project

_R_ONLY = ("the loader reads r in the rules of the family r only (an error); any other section without effect for the "
           "family is a warning of rules check, and the table tells the two apart by no column (the report's D13)")


def _pairs():
    for key in ROWS:
        parent = key.path.rsplit(".", 1)[0] if "." in key.path else ""
        if RULES_FILE not in key.files or key.scope != LANGUAGE or "[]" in key.path:
            continue
        for family in FAMILIES:
            if family not in key.families and (not parent or family in row(parent).families):
                marks = [pytest.mark.xfail(strict=True, reason=_R_ONLY)] if key.path == "r" else []
                yield pytest.param(family, key.path, id=f"{family}-{key.path}", marks=marks)


def _value(path):
    """A wrong value, and for a section an unknown key and a wrong value of each key"""
    names = children(path)
    if not names:
        return bad(path)
    return {unknown_name(path): 1, **{name: bad(f"{path}.{name}") for name in names
                                      if "[]" not in name and row(f"{path}.{name}").scope == LANGUAGE}}


@pytest.mark.parametrize("family, path", list(_pairs()))
def test_a_key_without_effect_for_the_family_takes_any_value_in_its_file(family, path, tmp_path):
    doc = doc_with(path, _value(path))
    found = loader_errors(write_project(tmp_path, {f"rules.{family}.yaml": doc}))
    assert found == [] and errors(schemas()[2](family), doc) == [], found
    node = schemas()[2](family)["properties"]
    for part in path.split("."):
        node = node[part] if part in node else node["properties"][part]
    assert "No effect for the files of the family" in node["description"]


def test_every_family_has_a_pair():
    assert {param.values[0] for param in _pairs()} == set(FAMILIES)
