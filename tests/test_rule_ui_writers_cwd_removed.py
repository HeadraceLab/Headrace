"""RU-CWD: with the current directory removed under the process, every writer of the rules file answers as
save_config answers there, False with the warning "rule configuration save failed: No such file or directory", and
none raises (the project's rule for this state, tests/test_is_it_there_states.py: "nothing raises"). On main 0dac9fca
and the join 50da76ca, update_config, apply_template and reset_config of a RuleUI(".") raised FileNotFoundError from
load_config's fallback (config_fallback.fallback_config forms the project's absolute path), where save_config and
import_config answered False (probed 2026-12-07; the look at class-methods-rules, its H1)."""
import json
import os
import shutil

import pytest

from headrace import rule_ui
from headrace.rule_ui import RuleUI

pytestmark = pytest.mark.skipif(os.name == "nt", reason="a current directory cannot be removed on Windows")

# save_config's words in this state, as a probe of the join 50da76ca gave them (2026-12-07)
SAVE_GONE = "warning: rule configuration save failed: No such file or directory"
WRITTEN = "size:\n  max_file_lines: 400\n"

WRITERS = {
    "save_config": lambda ui, source: ui.save_config({"size": {"max_file_lines": 300}}),
    "update_config": lambda ui, source: ui.update_config({"naming": {}}),
    "apply_template": lambda ui, source: ui.apply_template("python_standard"),
    "apply_template relaxed": lambda ui, source: ui.apply_template("relaxed"),
    "reset_config": lambda ui, source: ui.reset_config(),
    "import_config": lambda ui, source: ui.import_config(source),
}


def _gone(tmp_path, monkeypatch, written, family=None):
    """A RuleUI(".") of a project made the current directory, then removed; the warnings logged after the removal"""
    root = tmp_path / "proj"
    root.mkdir()
    if written:
        (root / ".headrace").mkdir()
        (root / ".headrace" / "rules.yaml").write_text(WRITTEN, encoding="utf-8")
    monkeypatch.chdir(root)
    ui = RuleUI(".", family=family)
    shutil.rmtree(root)
    logs = []
    monkeypatch.setattr(rule_ui, "write_log", lambda message, level="info": logs.append(f"{level}: {message}"))
    return ui, logs


def _source(tmp_path):
    source = tmp_path / "import.json"
    source.write_text(json.dumps({"size": {"max_file_lines": 300}}), encoding="utf-8")
    return str(source)


@pytest.mark.parametrize("written", [False, True], ids=["no rules file", "rules file written"])
@pytest.mark.parametrize("writer", list(WRITERS))
def test_a_writer_of_the_rules_file_with_the_current_directory_removed_answers_as_save_config(writer, written,
                                                                                            tmp_path, monkeypatch):
    source = _source(tmp_path)
    ui, logs = _gone(tmp_path, monkeypatch, written)
    answer = WRITERS[writer](ui, source)
    assert (answer, logs) == (False, [SAVE_GONE])
    saved, logs[:] = logs[:], []
    assert (WRITERS["save_config"](ui, source), logs) == (answer, saved)  # the answer and the words save_config gives
    assert not (tmp_path / "proj").exists()


@pytest.mark.parametrize("writer", ["save_config", "update_config", "apply_template", "import_config"])
def test_a_family_file_s_writer_with_the_current_directory_removed_answers_as_save_config(writer, tmp_path,
                                                                                       monkeypatch):
    source = _source(tmp_path)
    ui, logs = _gone(tmp_path, monkeypatch, True, family="python")
    assert (WRITERS[writer](ui, source), logs) == (False, [SAVE_GONE])


def test_save_config_asks_first_so_a_value_yaml_cannot_write_is_refused_for_the_directory(tmp_path, monkeypatch):
    """save_config asks whether the directory can be reached before it writes the config as YAML, as update_config
    asks before it reads: with the current directory removed the directory's reason is said, whatever the config"""
    ui, logs = _gone(tmp_path, monkeypatch, False)
    assert (ui.save_config({"size": {"max_file_lines": object()}}), logs) == (False, [SAVE_GONE])


def test_save_config_says_a_config_that_is_no_mapping_before_it_asks_the_directory(tmp_path, monkeypatch):
    """save_config's mapping check comes first, as on 50da76ca: a config that is no mapping is said so, whether or not
    the directory can be reached (the look at ru-cwd, its R6)"""
    ui, logs = _gone(tmp_path, monkeypatch, False)
    assert (ui.save_config([1]), logs) == (False, ["warning: rule configuration must be a mapping, not saved"])


@pytest.mark.parametrize("writer", list(WRITERS))
def test_a_writer_of_a_relative_project_path_writes_while_the_current_directory_is_there(writer, tmp_path,
                                                                                       monkeypatch):
    """A RuleUI(".") of a present current directory is reachable: each writer answers True and writes the rules file
    (the look at ru-cwd, its R5: no other test writes through a relative project path)"""
    source = _source(tmp_path)
    root = tmp_path / "proj"
    root.mkdir()
    monkeypatch.chdir(root)
    logs = []
    monkeypatch.setattr(rule_ui, "write_log", lambda message, level="info": logs.append(f"{level}: {message}"))
    assert (WRITERS[writer](RuleUI("."), source), logs) == (True, [])
    assert (root / ".headrace" / "rules.yaml").is_file()


# A call that fails before it would write the file says what it says in any directory (the look at ru-cwd, LOW 1)
BEFORE = {
    "family reset_config": ("python", lambda ui, source: ui.reset_config(),
                            ["warning: only the family's own standard template applies to .headrace/rules.python.yaml, "
                             "not applied"]),
    "family apply_template relaxed": ("python", lambda ui, source: ui.apply_template("relaxed"),
                                      ["warning: only the family's own standard template applies to "
                                       ".headrace/rules.python.yaml, not applied"]),
    "import_config of a relative input": (None, lambda ui, source: ui.import_config("import.json"),
                                          ["warning: rule configuration import failed: No such file or directory"]),
    "update_config of no mapping": (None, lambda ui, source: ui.update_config([1]),
                                    ["warning: rule configuration update must be a mapping, not saved"]),
    "apply_template of no template": (None, lambda ui, source: ui.apply_template("no-such-template"), []),
}
API_SENTENCE = ("every writer of the file (`save_config`, `update_config`, `apply_template`, `reset_config`, "
                "`import_config`) returns False and writes no file; where the call would write the file, with the "
                "warning `rule configuration save failed: <reason>`, and where it fails before (a config that is no "
                "mapping, a template that is not the file's, an input file that cannot be read), with what it says in "
                "any directory.")


@pytest.mark.parametrize("call", list(BEFORE))
def test_a_call_that_fails_before_the_write_with_the_current_directory_removed_says_its_own_words(call, tmp_path,
                                                                                                monkeypatch):
    family, writer, words = BEFORE[call]
    source = _source(tmp_path)
    ui, logs = _gone(tmp_path, monkeypatch, True, family=family)
    assert (writer(ui, source), logs) == (False, words)
    assert not (tmp_path / "proj").exists()


def test_api_md_says_what_the_writers_answer_with_the_current_directory_removed():
    """docs/API.md's sentence on the writers with the current directory gone, held against the cells above"""
    from pathlib import Path
    api = (Path(__file__).resolve().parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    assert API_SENTENCE in api
