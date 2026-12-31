"""Every entry point gets the set of rules files from the one function (step D2 of rules per language, rulings F1
and F5; design 0.3, section 4; the brief's list): --config of check and rules check, HEADRACE_CONFIG for the server's
roots, config_path of the API and the default place; the server's instructions name the families with rules of their
own whichever source they come from, and a project root is still marked by the shared file only"""
import json
import sys

from headrace import Headrace, mcp_server
from headrace.project_roots import _marked_root

GO = "package svc\n\nfunc Make() int {\n\treturn 1\n}\n"


def _project(root):
    (root / "svc").mkdir(parents=True)
    (root / "svc" / "svc.go").write_text(GO, encoding="utf-8")
    (root / "app.py").write_text("X = 1\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text("language: [python, go]\n", encoding="utf-8")
    (root / ".headrace" / "rules.go.yaml").write_text("size: {max_file_lines: 400}\n", encoding="utf-8")
    alt = root / "alt"
    alt.mkdir()
    (alt / "team.yaml").write_text("language: [python, go]\n", encoding="utf-8")
    (alt / "rules.go.yaml").write_text("size: {max_file_lines: 4}\nnope: 1\n", encoding="utf-8")
    return root


def _cli(root, capsys, monkeypatch, *args):
    from headrace.cli import main
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    try:
        code = main()
    except SystemExit as exit_:
        code = exit_.code
    return code, capsys.readouterr().out


def test_config_of_check_and_rules_check_takes_the_family_files_beside_the_given_file(tmp_path, capsys, monkeypatch):
    root = _project(tmp_path)
    _, out = _cli(root, capsys, monkeypatch, "check", "svc/svc.go", "--config", "alt/team.yaml", "--format", "json")
    assert json.loads(out)["thresholds"]["sources"]["max_file_lines"] == "alt/rules.go.yaml"
    _, out = _cli(root, capsys, monkeypatch, "check", "svc/svc.go", "--format", "json")
    assert json.loads(out)["thresholds"]["sources"]["max_file_lines"] == ".headrace/rules.go.yaml"
    _, out = _cli(root, capsys, monkeypatch, "rules", "check", "--config", "alt/team.yaml", "--format", "json")
    messages = [finding["message"] for finding in json.loads(out)]
    assert "rules file of the family go: alt/rules.go.yaml" in messages
    assert "unknown top-level key 'nope' in alt/rules.go.yaml has no effect" in messages
    assert ".headrace/rules.go.yaml" not in out


def test_headrace_config_gives_the_server_s_guard_the_family_files_beside_it(tmp_path, monkeypatch):
    root = _project(tmp_path)
    monkeypatch.setenv("HEADRACE_CONFIG", str(root / "alt" / "team.yaml"))
    guard = mcp_server._guard_at(str(root))
    assert guard.check_file("svc/svc.go").thresholds["sources"]["max_file_lines"] == "alt/rules.go.yaml"
    monkeypatch.delenv("HEADRACE_CONFIG")
    assert mcp_server._guard_at(str(root)).check_file("svc/svc.go").thresholds["max_file_lines"] == 400


def test_config_path_of_the_api_and_the_default_place(tmp_path):
    root = _project(tmp_path)
    assert Headrace(str(root), str(root / "alt" / "team.yaml")).check_file("svc/svc.go").thresholds[
        "max_file_lines"] == 4
    assert Headrace(str(root)).check_file("svc/svc.go").thresholds["max_file_lines"] == 400


def test_the_instructions_name_a_family_whose_rules_come_from_a_file(tmp_path):
    """The review of D2, finding 3: the sentence says where the family rules come from (the section, the files, or
    both), in each of its forms; the section alone keeps D1's sentence"""
    from headrace.mcp_sections import LANGUAGES_POINTER, languages_sentence, with_pieces
    root = _project(tmp_path)
    text = mcp_server.server_instructions(Headrace(str(root)))
    assert "Rules per language (family files) apply to the files of go, laid over the rest of the rules." in text
    (root / ".headrace" / "rules.yaml").write_text("language: [python, go]\nlanguages: {python: {size: {max_file_lines: "
                                                 "90}}}\n", encoding="utf-8")
    config = Headrace(str(root)).config
    both = languages_sentence(config)
    assert both == ("Rules per language (languages and family files) apply to the files of python and go, laid over "
                    "the rest of the rules.")
    (root / ".headrace" / "rules.go.yaml").unlink()
    assert languages_sentence(Headrace(str(root)).config) == (
        "Rules per language (languages) apply to the files of python, laid over the rest of the rules.")
    assert with_pieces(["a", "b"], config, [], [], False, 1, None, ()) == [  # the shorter form says it too
        "a", "Family rules apply (languages and family files): see thresholds.sources of a checked file.", "b"]
    assert with_pieces(["a", "b"], {"languages": {"go": {}}}, [], [], False, 1, None, ()) == [
        "a", LANGUAGES_POINTER, "b"]
    assert "against the rules in .headrace/rules.yaml." in text  # the rules sentence names the shared file, as today


def test_a_project_root_is_still_marked_by_the_shared_file_only(tmp_path):
    inner = tmp_path / "outer" / "inner"
    (inner / ".headrace").mkdir(parents=True)
    (inner / ".headrace" / "rules.go.yaml").write_text("size: {max_file_lines: 4}\n", encoding="utf-8")
    (tmp_path / "outer" / ".git").mkdir()
    assert _marked_root(inner) == tmp_path / "outer"
    (inner / ".headrace" / "rules.yaml").write_text("{}\n", encoding="utf-8")
    assert _marked_root(inner) == inner
