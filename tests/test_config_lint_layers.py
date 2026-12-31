"""rules check's lint of allowed_dependencies (the designer's answer 39; design-rules-forms section 1, rows four to
seven of the table of cases and test 6): an entry the loader keeps but that allows nothing is a warning saying why,
with exit 0; an entry in effect is one info line with its reason. The loader is in tests/test_config_layers.py."""
from pathlib import Path

import pytest

from headrace import Headrace

from test_allowed_dependencies import PYTHON, _dependency
from test_config_layers import _allowed, _entry, _findings, _layers, _project


# ---------- test 5 and rows four to six: kept, allows nothing, a warning each, exit 0 ----------

def _warnings(root: Path):
    return [message for level, message in _findings(root, ("error", "warning"))]


def test_5_to_a_layer_the_layer_does_not_forbid_has_no_effect(tmp_path):
    root = _project(tmp_path, _layers([_entry(to="services")]))
    assert _warnings(root) == ["layer 'views': allowed dependency views/report.py on 'services' is not forbidden for "
                               "layer 'views', no effect"]
    from headrace.cli_rules import rules_check
    assert rules_check(root) == 0


@pytest.mark.parametrize("source, tail", [
    ("views/reprt.py", ""), ("views", ""), ("views/*.py", "; from names one file, by its project-relative path"),
    ("views/report.p?", "; from names one file, by its project-relative path"),
    ("views/[r]eport.py", "; from names one file, by its project-relative path"),
], ids=["misspelt", "directory", "star", "question-mark", "bracket"])
def test_5_from_naming_no_scanned_file_has_no_effect(source, tail, tmp_path):
    """Mutant: from matched as a glob (views/*.py would allow every file of the layer)"""
    root = _project(tmp_path, _layers([_entry(source=source)]))
    assert _warnings(root) == [f"layer 'views': allowed dependency {source} on 'repositories' names no scanned "
                               f"file{tail}"]
    assert not _allowed(root)
    assert len(_dependency(Headrace(str(root)), "views/other.py")) == 1


def test_5_from_a_file_outside_scope_or_ignored_names_no_scanned_file(tmp_path):
    rules = {**_layers([_entry(source="views/other.py"), _entry(source="views/gen.py")]), "scope": ["views/report.py",
                                                                                                   "views/gen.py",
                                                                                                   "repositories/**"]}
    files = {**PYTHON, ".gitignore": "views/gen.py\n", "views/gen.py": "from repositories.table import rows\n"}
    root = _project(tmp_path, rules, files)
    assert _warnings(root) == [
        "layer 'views': allowed dependency views/other.py on 'repositories' names no scanned file",
        "layer 'views': allowed dependency views/gen.py on 'repositories' names no scanned file (the files may be "
        "ignored by .gitignore)"]


def test_5_a_literal_bracket_in_a_file_name_is_named_as_written(tmp_path):
    """D1: pages/[id].tsx is named as written"""
    files = {**PYTHON, "views/[id].py": "from repositories.table import rows\n"}
    root = _project(tmp_path, _layers([_entry(source="views/[id].py")]), files)
    assert _warnings(root) == []
    assert _dependency(Headrace(str(root)), "views/[id].py") == []


@pytest.mark.parametrize("source, words", [("services/query.py", "belongs to layer 'services'"),
                                           ("tools/gen.py", "belongs to no layer")], ids=["other-layer", "no-layer"])
def test_5_from_a_file_of_another_layer_or_of_none_has_no_effect(source, words, tmp_path):
    files = {**PYTHON, "services/query.py": "from repositories.table import rows\n",
             "tools/gen.py": "from repositories.table import rows\n"}
    root = _project(tmp_path, _layers([_entry(source=source)]), files)
    assert _warnings(root) == [f"layer 'views': allowed dependency {source} on 'repositories' has no effect: the "
                               f"file {words}"]
    from headrace.cli_rules import rules_check
    assert rules_check(root) == 0


def test_an_unknown_key_of_an_entry_is_named(tmp_path):
    root = _project(tmp_path, _layers([_entry(note="x")]))
    assert _warnings(root) == ["unknown key 'note' in layer 'views': allowed dependency views/report.py on 'repositories' of "
                               ".headrace/rules.yaml has no effect"]
    assert _allowed(root)


# ---------- test 6: rules check names every allowance in effect ----------

def test_6_rules_check_prints_one_info_line_per_allowance_in_effect(tmp_path):
    """The reason on one line; an allowance with a problem gets its warning and no info line. Mutant: the info line
    for every entry"""
    rules = _layers([_entry(reason="reads the table\n  directly   for now"), _entry(source="views/other.py",
                                                                                  reason=" second "),
                     _entry(to="services")])
    root = _project(tmp_path, rules)
    infos = [message for level, message in _findings(root, ("info",)) if "may depend" in message]
    assert infos == ["layer 'views': views/report.py may depend on the 'repositories' layer: reads the table directly "
                     "for now",
                     "layer 'views': views/other.py may depend on the 'repositories' layer: second"]


def test_an_allowance_in_a_repeated_layer_entry_is_not_read_and_says_so(tmp_path):
    """The check reads the first entry of a layer name only (DependencyChecker._get_forbidden_deps): an allowance in a
    later entry of the same name gets no info line but the no-effect warning, and the import stays reported.
    Mutant: the info line for every entry whose name the file's layer carries"""
    rules = _layers(...)
    rules["layers"].append({"name": "views", "pattern": "views/**", "forbidden_dependencies": ["repositories"],
                            "allowed_dependencies": [_entry()]})
    root = _project(tmp_path, rules)
    assert [message for level, message in _findings(root, ("info",)) if "may depend" in message] == []
    # a second entry of a name is a refusal now (design K1, C04-3)
    assert [message for level, message in _findings(root, ("error",)) if "a second entry of the name" in message
            or "the name of an earlier entry" in message]
