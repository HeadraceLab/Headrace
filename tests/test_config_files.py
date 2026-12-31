"""The set of rules files in use: the shared file and the family files beside it, found by one function
(headrace.config_files.rules_files; step D2 of rules per language, ruling F1; design 0.3, section 4)"""
import os
from pathlib import Path

from headrace.config_enforcement import rules_file_path
from headrace.config_files import rules_files


def _write(path: Path, text: str = "{}\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_the_family_files_lie_beside_the_shared_file_in_the_default_place(tmp_path):
    shared = _write(tmp_path / ".headrace" / "rules.yaml")
    go, js = _write(tmp_path / ".headrace" / "rules.go.yaml"), _write(tmp_path / ".headrace" / "rules.js.yaml")
    found = rules_files(None, tmp_path)
    assert found.shared == str(shared)
    assert found.family == {"js": str(js), "go": str(go)}
    assert list(found.family) == ["js", "go"]  # in the order of the families
    assert found.reserved == {} and found.unknown == {}


def test_without_a_shared_file_the_family_files_of_the_default_place_are_used(tmp_path):
    go = _write(tmp_path / ".headrace" / "rules.go.yaml")
    found = rules_files(None, tmp_path)
    assert found.shared is None
    assert found.family == {"go": str(go)}


def test_a_shared_file_given_elsewhere_takes_the_family_files_of_its_own_directory(tmp_path):
    _write(tmp_path / ".headrace" / "rules.yaml")
    _write(tmp_path / ".headrace" / "rules.go.yaml")
    team = _write(tmp_path / "alt" / "team.yaml")
    go = _write(tmp_path / "alt" / "rules.go.yaml")
    found = rules_files(str(team), tmp_path)
    assert found.shared == str(team)
    assert found.family == {"go": str(go)}


def test_two_shared_files_in_one_directory_share_its_family_files(tmp_path):
    one, two = _write(tmp_path / "alt" / "one.yaml"), _write(tmp_path / "alt" / "two.yaml")
    go = _write(tmp_path / "alt" / "rules.go.yaml")
    assert rules_files(str(one), tmp_path).family == rules_files(str(two), tmp_path).family == {"go": str(go)}


def test_a_shared_file_given_that_does_not_exist_falls_back_to_the_default_place_with_its_family_files(tmp_path):
    go = _write(tmp_path / ".headrace" / "rules.go.yaml")
    _write(tmp_path / "alt" / "rules.go.yaml")
    found = rules_files(str(tmp_path / "alt" / "missing.yaml"), tmp_path)
    assert found.shared is None
    assert found.family == {"go": str(go)}


def test_a_shared_file_given_by_a_family_file_s_name_is_the_shared_file_and_no_family_file(tmp_path):
    shared = _write(tmp_path / "alt" / "rules.go.yaml")
    js = _write(tmp_path / "alt" / "rules.js.yaml")
    found = rules_files(str(shared), tmp_path)
    assert found.shared == str(shared)
    assert found.family == {"js": str(js)}


def test_reserved_and_unknown_names_are_told_apart_and_are_no_family_files(tmp_path):
    _write(tmp_path / ".headrace" / "rules.yaml")
    names = ["rules.java.yaml", "rules.javascript.yaml", "rules.old.yaml", "rules.go.bak.yaml", "rules..yaml",
             "rules.Go.yaml", "rules.go.yml", "other.go.yaml", "rules.go.yaml.orig"]
    for name in names:
        _write(tmp_path / ".headrace" / name)
    found = rules_files(None, tmp_path)
    headrace = tmp_path / ".headrace"
    assert found.family == {}
    assert found.reserved == {"java": str(headrace / "rules.java.yaml"),
                              "javascript": str(headrace / "rules.javascript.yaml")}
    assert found.unknown == {"": str(headrace / "rules..yaml"), "Go": str(headrace / "rules.Go.yaml"),
                             "go.bak": str(headrace / "rules.go.bak.yaml"), "old": str(headrace / "rules.old.yaml")}


def test_a_directory_named_as_a_family_file_is_found_so_that_it_is_reported(tmp_path):
    (tmp_path / ".headrace" / "rules.go.yaml").mkdir(parents=True)
    assert rules_files(None, tmp_path).family == {"go": str(tmp_path / ".headrace" / "rules.go.yaml")}


def test_no_directory_no_files(tmp_path):
    found = rules_files(None, tmp_path)
    assert (found.shared, found.family, found.reserved, found.unknown) == (None, {}, {}, {})


def test_the_shared_file_is_the_one_rules_file_path_gives(tmp_path):
    """rules_file_path is what it was: the shared part of the set"""
    assert rules_file_path(None, tmp_path) is None
    shared = _write(tmp_path / ".headrace" / "rules.yaml")
    team = _write(tmp_path / "team.yaml")
    assert rules_file_path(None, tmp_path) == rules_files(None, tmp_path).shared == str(shared)
    assert rules_file_path(str(team), tmp_path) == rules_files(str(team), tmp_path).shared == str(team)


def test_a_relative_shared_file_takes_the_family_files_beside_it_relative_as_well(tmp_path, monkeypatch):
    team = _write(tmp_path / "alt" / "team.yaml")
    _write(tmp_path / "alt" / "rules.go.yaml")
    monkeypatch.chdir(tmp_path)
    found = rules_files(os.path.join("alt", "team.yaml"), tmp_path / "project")
    assert found.shared == os.path.join("alt", "team.yaml") and str(team).endswith(found.shared)
    assert found.family == {"go": os.path.join("alt", "rules.go.yaml")}
