"""RuleUI writes the size section as it is given (the lead's answer of 2026-12-12 on design A: the leave-out of a
size.max_class_methods of 20, ruling 4 of round 2, existed only because load_config's fallback supplied a 20 nobody
wrote; under design A the fallback supplies no size, so a value a person writes is kept: written means chosen). The
round trip: a rules file that writes no size loads and saves with no size key; one that writes max_class_methods keeps
exactly what it wrote. Moved from tests/test_config_family_place.py of round 2, whose module round 3 took out."""
import os

import pytest
import yaml

from headrace.rule_ui import RuleUI

CLASS = "class Big:\n" + "".join(f"    def m{n}(self):\n        return {n}\n" for n in range(21))


def _python_project(tmp_path):
    (tmp_path / "pkg").mkdir(parents=True)
    (tmp_path / "pkg" / "big.py").write_text(CLASS, encoding="utf-8")
    return tmp_path

def _project(tmp_path, shared=None):
    root = _python_project(tmp_path)
    if shared is not None:
        (root / ".headrace").mkdir(exist_ok=True)
        (root / ".headrace" / "rules.yaml").write_text(shared, encoding="utf-8")
    return root


def _read(root, name):
    return yaml.safe_load((root / ".headrace" / name).read_text(encoding="utf-8"))


def test_save_config_of_load_config_writes_no_size_key_where_no_size_is_written(tmp_path):
    root = _project(tmp_path)
    ui = RuleUI(str(root))
    config = ui.load_config()
    assert "size" not in config  # the fallback supplies no size limit (design A)
    assert ui.save_config(config)
    assert "size" not in _read(root, "rules.yaml")
    written = _project(tmp_path / "written", "naming:\n  files: snake_case\n")
    ui = RuleUI(str(written))
    assert ui.save_config(ui.load_config()) and "size" not in _read(written, "rules.yaml")


@pytest.mark.parametrize("value", [20, 30, 7])
def test_save_config_keeps_exactly_the_max_class_methods_it_is_given(value, tmp_path):
    """Written means chosen: a value of max_class_methods is kept wherever it is written, also where the rules file
    did not write it before and also where it equals a built-in value"""
    root = _project(tmp_path, f"size:\n  max_class_methods: {value}\n")
    ui = RuleUI(str(root))
    assert ui.save_config(ui.load_config()) and _read(root, "rules.yaml")["size"] == {"max_class_methods": value}
    other = _project(tmp_path / "other", "size:\n  max_file_lines: 400\n")
    assert RuleUI(str(other)).save_config({"size": {"max_file_lines": 400, "max_class_methods": value}})
    assert _read(other, "rules.yaml")["size"] == {"max_file_lines": 400, "max_class_methods": value}
    fresh = _project(tmp_path / "fresh")
    assert RuleUI(str(fresh)).update_config({"size": {"max_class_methods": value}})
    assert _read(fresh, "rules.yaml")["size"] == {"max_class_methods": value}


def test_save_config_keeps_the_key_where_the_rules_file_cannot_be_read_as_written(tmp_path):
    """A rules file that cannot be read as a mapping says nothing of whether it holds the key: the key is written"""
    root = _project(tmp_path, "- a list\n")
    assert RuleUI(str(root)).save_config({"size": {"max_class_methods": 20}})
    assert _read(root, "rules.yaml")["size"] == {"max_class_methods": 20}


def test_a_family_file_s_save_config_leaves_nothing_out(tmp_path):
    root = _project(tmp_path)
    assert RuleUI(str(root), family="python").save_config({"size": {"max_class_methods": 20}})
    assert _read(root, "rules.python.yaml")["size"] == {"max_class_methods": 20}


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="a directory at mode 0 refuses a search on POSIX only, "
                    "and not for root")
def test_save_config_in_a_rules_directory_that_cannot_be_searched_answers_false_as_main_does(tmp_path):
    """Whether the rules file is there is asked of the one function (unsearchable.presence): cannot tell is not "no
    rules file", and the write is refused with False, as save_config answers on main, never a PermissionError"""
    root = _project(tmp_path, "size:\n  max_file_lines: 400\n")
    ui = RuleUI(str(root))
    os.chmod(root / ".headrace", 0)
    try:
        assert ui.save_config({"size": {"max_class_methods": 20, "max_file_lines": 500}}) is False
    finally:
        os.chmod(root / ".headrace", 0o755)
    assert _read(root, "rules.yaml") == {"size": {"max_file_lines": 400}}


# Each writer of the rules file where unsearchable.presence answers "cannot tell", as main 0dac9fca answers (probed on
# a git archive of 0dac9fca, 2026-12-07): False with main's warning. update_config, apply_template and reset_config
# with the current directory removed raised FileNotFoundError on main as well (load_config's fallback): main's own
# defect, RU-CWD, held by tests/test_rule_ui_writers_cwd_removed.py.
SAVE_NOT_FOUND = "warning: rule configuration save failed: No such file or directory"
SAVE_DENIED = "warning: rule configuration save failed: Permission denied"
EXPORT_DENIED = "warning: rule configuration export failed: cannot read .headrace/rules.yaml (Permission denied)"
SAVES = {"cwd removed": SAVE_NOT_FOUND, "cwd removed, rules file written": SAVE_NOT_FOUND,
         ".headrace at mode 0": SAVE_DENIED, ".headrace at mode 600": SAVE_DENIED, "parent at mode 0": SAVE_DENIED}
AS_MAIN = {
    "save": SAVES,
    "import": SAVES,  # import_config writes through save_config
    "export": {"cwd removed": "warning: rule configuration export failed: No such file or directory",
               "cwd removed, rules file written": "warning: rule configuration export failed: No such file or directory",
               ".headrace at mode 0": EXPORT_DENIED, ".headrace at mode 600": EXPORT_DENIED,
               "parent at mode 0": EXPORT_DENIED},
}


# The exporter where it cannot be told whether the rules file is there because the current directory is removed: it
# closes, with the refusal of a rules file that cannot be loaded, where main tried the write and failed with the
# system's words ("cannot tell" is not "absent": the lead's ruling of 2026-12-22 on the look k1a1-2, the exporters
# included; announced in docs/CHANGELOG.md under Changed)
CLOSED_CANNOT_TELL = {("export", "cwd removed"), ("export", "cwd removed, rules file written")}


def _cannot_tell(state, tmp_path, monkeypatch):
    """A RuleUI of the rules file, then the state made; the directory whose mode is to be put back, if any"""
    import shutil

    from headrace.unsearchable import CANNOT_TELL, presence
    root = tmp_path / "parent" / "proj"
    root.mkdir(parents=True)
    _project(root, None if state == "cwd removed" else "size:\n  max_file_lines: 400\n")
    if state.startswith("cwd removed"):
        monkeypatch.chdir(root)
        ui, restore = RuleUI("."), None
        shutil.rmtree(root)
    else:
        ui = RuleUI(str(root))
        restore = {".headrace at mode 0": (root / ".headrace", 0), ".headrace at mode 600": (root / ".headrace", 0o600),
                   "parent at mode 0": (tmp_path / "parent", 0)}[state]
        os.chmod(*restore)
    assert presence(ui.config_file, follow=True).answer == CANNOT_TELL, state
    return ui, restore and restore[0]


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="a removed current directory and the modes hold on "
                    "POSIX only, and the modes not for root")
@pytest.mark.parametrize("state", list(SAVES))
@pytest.mark.parametrize("writer", list(AS_MAIN))
def test_a_writer_where_presence_cannot_tell_answers_as_main(writer, state, tmp_path, monkeypatch):
    """Cannot tell is not "no rules file" and is not read: save_config and import_config of a max_class_methods of 20
    answer False with main's words, not the FileNotFoundError of load_config's fallback with the current directory
    removed (the look of 2026-12-07)"""
    import json

    from headrace import rule_ui
    logs = []
    from headrace import utils
    monkeypatch.setattr(rule_ui, "write_log", lambda message, level="info": logs.append(f"{level}: {message}"))
    monkeypatch.setattr(utils, "write_log", lambda message, level="info": logs.append(f"{level}: {message}"))
    source = tmp_path / "import.json"
    source.write_text(json.dumps({"size": {"max_class_methods": 20, "max_file_lines": 500}}), encoding="utf-8")
    ui, restore = _cannot_tell(state, tmp_path, monkeypatch)
    try:
        answer = {"save": lambda: ui.save_config({"size": {"max_class_methods": 20, "max_file_lines": 500}}),
                  "import": lambda: ui.import_config(str(source)),
                  "export": lambda: ui.export_config(str(tmp_path / "export.json"))}[writer]()
    finally:
        if restore is not None:
            os.chmod(restore, 0o755)
    expected = AS_MAIN[writer][state]
    if (writer, state) in CLOSED_CANNOT_TELL:
        from headrace.core_second_opinion_closed import RULES_NOT_LOADED
        expected = "warning: rule configuration export refused: " + RULES_NOT_LOADED.format(
            path=os.path.abspath(str(tmp_path / "export.json")), file=".headrace/rules.yaml",
            reason="the current directory cannot be found (No such file or directory)")
    assert (answer, logs) == (False, [expected])
    assert not (tmp_path / "export.json").exists()


# The rules file a symbolic link into a directory at mode 0: presence cannot tell (the stat is refused), yet the write
# goes through, replacing the link with a file (found by the look of 2026-12-07). What each writer answers and what the
# rules file then holds, as main 0dac9fca has it (probed on a git archive of 0dac9fca): cannot tell is not "no rules
# file", so save_config keeps the 20 it is given.
NOT_READ = "cannot read .headrace/rules.yaml (file is a symlink, refusing to read: .headrace/rules.yaml)"
THROUGH = {
    "save": (True, [], False, {"size": {"max_class_methods": 20, "max_file_lines": 500}}),
    "import": (True, [], False, {"size": {"max_class_methods": 20, "max_file_lines": 500}}),
    "update": (False, [f"warning: {NOT_READ}, not changed"], True, {"size": {"max_file_lines": 400}}),
    "export": (False, [f"warning: rule configuration export failed: {NOT_READ}"], True,
               {"size": {"max_file_lines": 400}}),
}


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="symbolic links and a directory at mode 0 hold on "
                    "POSIX only, and the mode not for root")
@pytest.mark.parametrize("writer", list(THROUGH))
def test_a_rules_file_linked_into_a_directory_that_cannot_be_searched_is_written_as_main_writes_it(writer, tmp_path,
                                                                                                    monkeypatch):
    import json

    from headrace import rule_ui
    from headrace.unsearchable import CANNOT_TELL, presence
    logs = []
    monkeypatch.setattr(rule_ui, "write_log", lambda message, level="info": logs.append(f"{level}: {message}"))
    root = _project(tmp_path / "proj")
    (root / "hidden").mkdir()
    (root / "hidden" / "r.yaml").write_text("size:\n  max_file_lines: 400\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").symlink_to("../hidden/r.yaml")
    source = tmp_path / "import.json"
    source.write_text(json.dumps({"size": {"max_class_methods": 20, "max_file_lines": 500}}), encoding="utf-8")
    ui = RuleUI(str(root))
    os.chmod(root / "hidden", 0)
    try:
        assert presence(ui.config_file, follow=True).answer == CANNOT_TELL
        answer = {"save": lambda: ui.save_config({"size": {"max_class_methods": 20, "max_file_lines": 500}}),
                  "import": lambda: ui.import_config(str(source)),
                  "update": lambda: ui.update_config({"size": {"max_class_methods": 20}}),
                  "export": lambda: ui.export_config(str(tmp_path / "export.json"))}[writer]()
    finally:
        os.chmod(root / "hidden", 0o755)
    answered, said, still_a_link, held = THROUGH[writer]
    assert (answer, logs) == (answered, said)
    assert (root / ".headrace" / "rules.yaml").is_symlink() is still_a_link
    assert _read(root, "rules.yaml") == held
    assert (root / "hidden" / "r.yaml").read_text(encoding="utf-8") == "size:\n  max_file_lines: 400\n"
    assert not (tmp_path / "export.json").exists()


@pytest.mark.parametrize("value", ["30", "20", 30.0, 20.0, -5, [30], True, 0])
@pytest.mark.parametrize("writer", ["save", "update", "import"])
@pytest.mark.parametrize("shared", [None, "size:\n  max_file_lines: 400\n"], ids=["no rules file", "rules file"])
def test_a_wrong_max_class_methods_is_written_as_it_is_given_as_main_writes_it(shared, writer, value, tmp_path):
    """A max_class_methods that is no positive integer (a number written as a string, a float, a negative, a list,
    true, 0) is written as given by every writer, as main 0dac9fca does
    (probed on a git archive of it); class_methods_limit then reads it as a wrong value (S5)"""
    import json
    root = _project(tmp_path / "proj", shared)
    ui = RuleUI(str(root))
    source = tmp_path / "import.json"
    source.write_text(json.dumps({"size": {"max_file_lines": 500, "max_class_methods": value}}), encoding="utf-8")
    answer = {"save": lambda: ui.save_config({"size": {"max_file_lines": 500, "max_class_methods": value}}),
              "update": lambda: ui.update_config({"size": {"max_class_methods": value}}),
              "import": lambda: ui.import_config(str(source))}[writer]()
    assert answer is True
    assert _read(root, "rules.yaml")["size"]["max_class_methods"] == value
    assert type(_read(root, "rules.yaml")["size"]["max_class_methods"]) is type(value)


@pytest.mark.skipif(os.name == "nt", reason="a symbolic link needs a privilege on Windows")
def test_save_config_over_a_rules_file_that_is_a_link_leading_nowhere_writes_what_it_is_given(tmp_path):
    """A link that leads nowhere is no rules file to read: save_config writes what it is given, the 20 included (as
    main 0dac9fca writes it), the link replaced by a regular file, the place it named still empty"""
    root = _project(tmp_path / "proj")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").symlink_to("nowhere.yaml")
    assert RuleUI(str(root)).save_config({"size": {"max_class_methods": 20, "max_file_lines": 500}}) is True
    assert not (root / ".headrace" / "rules.yaml").is_symlink()
    assert _read(root, "rules.yaml") == {"size": {"max_class_methods": 20, "max_file_lines": 500}}
    assert not (root / ".headrace" / "nowhere.yaml").exists()


@pytest.mark.parametrize("written", [30, 20])
def test_update_and_export_keep_a_max_class_methods_the_rules_file_writes(written, tmp_path):
    """update_config and export_config over a rules file that writes max_class_methods keep it, as main does (a fast
    form of what the presets' grid holds)"""
    import json
    root = _project(tmp_path / "proj", f"size:\n  max_class_methods: {written}\n  max_file_lines: 400\n")
    ui = RuleUI(str(root))
    assert ui.export_config(str(tmp_path / "export.json")) is True
    assert json.loads((tmp_path / "export.json").read_text(encoding="utf-8"))["size"] == {
        "max_class_methods": written, "max_file_lines": 400}
    assert ui.update_config({"size": {"max_file_lines": 450}}) is True
    assert _read(root, "rules.yaml")["size"] == {"max_class_methods": written, "max_file_lines": 450}
