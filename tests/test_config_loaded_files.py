"""The files Headrace loads as settings and the one function that says their state (headrace.config_loaded_files; stream
three-files, guard 5 of the plan of 2026-11-30): the table, present(), state_of() and the reader it rests on."""
import os

import sys

import pytest

from headrace.config_loaded_files import (ABSENT, LOADED, LOADS, PARSE, READ, SHAPE, UNLOADABLE, loaded_configuration,
                                        present, state_of)

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)")


def test_the_table_holds_the_three_files():
    """a family file's path is config_files.family_path's, the one spelling of its name (init-names' guard
    test_family_file_spelled_once, class A): the table does not spell it again"""
    assert {name: (row.path, row.kind) for name, row in LOADED.items()} == {
        "rules": (".headrace/rules.yaml", "rules file"), "family": (None, "rules file"),
        "enforcement": (".headrace/enforcement.json", "enforcement file"),
        # the project's rules file read for its enforcement section only (IT-1), named by its own noun (ruling (d))
        "enforcement-section": (".headrace/rules.yaml", "enforcement section of the rules file")}


def test_a_readable_object_loads(tmp_path):
    path = tmp_path / "enforcement.json"
    path.write_text('{"enforcement": {"enabled": false}}', encoding="utf-8")
    assert loaded_configuration(path) == ({"enforcement": {"enabled": False}}, None)
    assert state_of(path) == (LOADS, {"enforcement": {"enabled": False}}, None)


def test_an_empty_yaml_file_loads_as_nothing_and_an_empty_json_file_cannot_be_loaded(tmp_path):
    (tmp_path / "rules.yaml").write_text("", encoding="utf-8")
    (tmp_path / "e.json").write_text("", encoding="utf-8")
    assert loaded_configuration(tmp_path / "rules.yaml") == (None, None)
    assert state_of(tmp_path / "rules.yaml").state == LOADS and state_of(tmp_path / "rules.yaml").data == {}
    assert state_of(tmp_path / "e.json").failure.step == PARSE


def test_the_form_overrides_the_name(tmp_path):
    path = tmp_path / "rules.json"
    path.write_text("a: 1\n", encoding="utf-8")
    assert state_of(path, "yaml").data == {"a": 1} and state_of(path).state == UNLOADABLE


def test_each_step_and_its_reason(tmp_path):
    cases = {"bad.json": ('{"a": ', PARSE), "list.json": ("[1]", SHAPE), "dir.json": (None, READ)}
    for name, (text, step) in cases.items():
        path = tmp_path / name
        path.write_text(text, encoding="utf-8") if text is not None else path.mkdir()
        state = state_of(path)
        assert (state.state, state.failure.step) == (UNLOADABLE, step) and state.failure.reason, (name, state)


def test_a_link_that_leads_nowhere_is_present_and_cannot_be_loaded(tmp_path):
    os.symlink("missing.json", tmp_path / "e.json")
    os.symlink("self.json", tmp_path / "self.json")
    assert present(tmp_path / "e.json") and present(tmp_path / "self.json")
    assert state_of(tmp_path / "e.json").failure.step == READ
    assert state_of(tmp_path / "absent.json").state == ABSENT and not present(None)
