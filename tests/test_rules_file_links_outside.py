"""A rules file the repository holds (.headrace/rules.yaml, a family file .headrace/rules.<family>.yaml,
.headrace/enforcement.json) follows a symbolic link only while the link's real path stays inside the project (the
designer's answer 3 (ii) B of 2026-12-12). One whose link leads outside "cannot be loaded": the `rules_file` error at
risk 100, with the reason exactly "a symbolic link that leads outside the project", and nothing of the outside file,
neither its text nor its path, in any output. A rules file kept as a link to another place inside the project works as
before; a file a person names with --config or HEADRACE_CONFIG keeps being followed wherever it leads, also when it is
the project's own .headrace/rules.yaml (the lead's ruling Q3 of repair/rc2), and so does a family file beside a named
file that lies in no .headrace directory."""
import json
import os
import sys

import pytest

from headrace.cli import main

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links of POSIX")

OUTSIDE = "a symbolic link that leads outside the project"
SECRET = "AKIAFAKEFAKE"
CREDENTIALS = f"[default]\naws_access_key_id = {SECRET}\nscope: [lib]\n"
SCOPED = 'scope: ["lib/**"]\n'  # src/app.py then lies outside the scope: the rules were read


def _project(tmp_path):
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (root / ".git").mkdir()
    (root / "src").mkdir()
    (root / "src" / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    return root, outside


def _cli(root, monkeypatch, capsys, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    try:
        code = main()
    except SystemExit as stop:
        code = stop.code
    printed = capsys.readouterr()
    return code, printed.out, printed.err


def _check(root, monkeypatch, capsys, *extra):
    code, out, err = _cli(root, monkeypatch, capsys, "check", "src/app.py", "--format", "json", *extra)
    return code, json.loads(out), out + err


def _no_trace_of(outside, text):
    assert SECRET not in text and str(outside) not in text, text


@pytest.mark.parametrize("name, text", [("rules.yaml", CREDENTIALS), ("rules.python.yaml", CREDENTIALS),
                                        ("enforcement.json", CREDENTIALS)],
                         ids=["rules", "family", "enforcement"])
def test_a_rules_file_linked_outside_cannot_be_loaded_and_shows_nothing_of_it(tmp_path, monkeypatch, capsys, name,
                                                                              text):
    root, outside = _project(tmp_path)
    (outside / "credentials").write_text(text, encoding="utf-8")
    (root / ".headrace" / name).symlink_to(outside / "credentials")
    code, answer, printed = _check(root, monkeypatch, capsys)
    found = [v for v in answer["violations"] if v["type"] == "rules_file"]
    assert (code, answer["go_ahead"], answer["risk_score"], len(found)) == (1, False, 100, 1), answer["violations"]
    assert f".headrace/{name}" in found[0]["message"] and OUTSIDE in found[0]["message"], found[0]["message"]
    _no_trace_of(outside, printed)
    code, out, err = _cli(root, monkeypatch, capsys, "rules", "check")
    assert code == 1
    _no_trace_of(outside, out + err)


def test_the_mcp_answer_shows_nothing_of_the_outside_file(tmp_path):
    from conformance.entry_calls import tool
    root, outside = _project(tmp_path)
    (outside / "credentials").write_text(CREDENTIALS, encoding="utf-8")
    (root / ".headrace" / "rules.yaml").symlink_to(outside / "credentials")
    answer = tool(root, "check_file", {"file_path": "src/app.py"})
    assert answer["go_ahead"] is False and any(OUTSIDE in v["message"] for v in answer["violations"])
    _no_trace_of(outside, json.dumps(answer))


def test_a_rules_file_linked_to_another_place_inside_the_project_works_as_before(tmp_path, monkeypatch, capsys):
    root, _ = _project(tmp_path)
    (root / "config").mkdir()
    (root / "config" / "rules.yaml").write_text(SCOPED, encoding="utf-8")
    (root / ".headrace" / "rules.yaml").symlink_to(os.path.join("..", "config", "rules.yaml"))
    code, answer, _ = _check(root, monkeypatch, capsys)
    assert code == 0 and answer["risk_level"] == "not_checked", answer
    assert not [v for v in answer["violations"] if v["type"] == "rules_file"]


def test_a_named_rules_file_linked_outside_is_followed(tmp_path, monkeypatch, capsys):
    root, outside = _project(tmp_path)
    (outside / "rules.yaml").write_text(SCOPED, encoding="utf-8")
    (root / "named.yaml").symlink_to(outside / "rules.yaml")
    code, answer, _ = _check(root, monkeypatch, capsys, "--config", "named.yaml")
    assert code == 0 and answer["risk_level"] == "not_checked", answer


def test_the_project_s_own_rules_file_named_with_config_is_followed(tmp_path, monkeypatch, capsys):
    """by his sentence a file a person names keeps being followed, also the project's own .headrace/rules.yaml"""
    root, outside = _project(tmp_path)
    (outside / "rules.yaml").write_text(SCOPED, encoding="utf-8")
    (root / ".headrace" / "rules.yaml").symlink_to(outside / "rules.yaml")
    code, answer, _ = _check(root, monkeypatch, capsys, "--config", ".headrace/rules.yaml")
    assert code == 0 and answer["risk_level"] == "not_checked", answer


def test_a_rules_file_named_by_headrace_config_is_followed(tmp_path):
    from headrace import Headrace
    root, outside = _project(tmp_path)
    (outside / "rules.yaml").write_text(SCOPED, encoding="utf-8")
    (root / "named.yaml").symlink_to(outside / "rules.yaml")
    result = Headrace(str(root), config_path=str(root / "named.yaml")).check_file("src/app.py")
    assert result.risk_level == "not_checked" and not [v for v in result.violations if v.type == "rules_file"]


def test_a_family_file_beside_a_named_file_outside_any_headrace_directory_is_followed(tmp_path, monkeypatch, capsys):
    root, outside = _project(tmp_path)
    configs = tmp_path / "configs"
    configs.mkdir()
    (configs / "rules.yaml").write_text("language: python\n", encoding="utf-8")
    (outside / "family.yaml").write_text("size:\n  max_file_lines: 1\n", encoding="utf-8")
    (configs / "rules.python.yaml").symlink_to(outside / "family.yaml")
    code, answer, _ = _check(root, monkeypatch, capsys, "--config", str(configs / "rules.yaml"))
    assert not [v for v in answer["violations"] if v["type"] == "rules_file"], answer["violations"]
    assert any(v["type"] == "size" for v in answer["violations"]), answer["violations"]


def _case_insensitive(directory) -> bool:
    other = str(directory).swapcase()
    return other != str(directory) and os.path.exists(other) and os.path.samefile(other, directory)


@pytest.mark.skipif(not _case_insensitive(os.path.dirname(os.path.abspath(__file__))),
                    reason="a file system that tells the case of a name apart has one spelling of a directory")
def test_a_rules_file_linked_inside_through_another_case_of_the_project_s_name_works_as_before(tmp_path, monkeypatch,
                                                                                              capsys):
    """inside is decided by the identity of the directories, not by the text of their paths: the same directory
    spelled in another case on a case-insensitive file system is the project (his answer 3: a link to another place
    inside the same project works today; do not break it)"""
    root, _ = _project(tmp_path)
    (root / "config").mkdir()
    (root / "config" / "rules.yaml").write_text(SCOPED, encoding="utf-8")
    (root / ".headrace" / "rules.yaml").symlink_to(os.path.join(str(tmp_path), "PROJ", "config", "rules.yaml"))
    code, answer, _ = _check(root, monkeypatch, capsys)
    assert code == 0 and answer["risk_level"] == "not_checked", answer
    assert not [v for v in answer["violations"] if v["type"] == "rules_file"]


def test_inside_is_decided_by_the_identity_of_the_directories_not_by_the_text_of_their_paths(tmp_path, monkeypatch):
    """the project reached by two spellings (here through a directory link, with a real path that does not make the
    two spellings one, as a case-insensitive file system's real path does not): the file is inside"""
    from headrace import repository_files
    root, _ = _project(tmp_path)
    (root / ".headrace" / "rules.yaml").write_text(SCOPED, encoding="utf-8")
    alias = tmp_path / "alias"
    alias.symlink_to(root, target_is_directory=True)
    monkeypatch.setattr(os.path, "realpath", lambda path, *args, **kwargs: os.path.abspath(path))
    found = repository_files.read_repository_file(str(alias), str(root / ".headrace" / "rules.yaml"),
                                                  repository_files.FILE_KINDS["rules_file"])
    assert found.refusal is None and found.data == SCOPED.encode(), found


def test_a_link_into_a_sibling_directory_whose_name_begins_with_the_project_s_name_leads_outside(tmp_path, monkeypatch,
                                                                                                 capsys):
    """proj-other is not inside proj, whatever their names share"""
    root, _ = _project(tmp_path)
    sibling = tmp_path / "proj-other"
    sibling.mkdir()
    (sibling / "rules.yaml").write_text(CREDENTIALS, encoding="utf-8")
    (root / ".headrace" / "rules.yaml").symlink_to(sibling / "rules.yaml")
    code, answer, text = _check(root, monkeypatch, capsys)
    found = [v for v in answer["violations"] if v["type"] == "rules_file"]
    assert code == 1 and found and OUTSIDE in found[0]["message"], answer
    assert SECRET not in text


def test_a_rules_file_named_for_one_api_instance_is_not_named_for_another(tmp_path):
    """a person who names B's rules file for a check of A has named it for that check only: B's own check judges its
    link against B, and one that leads outside cannot be loaded"""
    from headrace import Headrace
    root, outside = _project(tmp_path)
    (outside / "rules.yaml").write_text(SCOPED, encoding="utf-8")
    (root / ".headrace" / "rules.yaml").symlink_to(outside / "rules.yaml")
    other = tmp_path / "other"
    (other / "src").mkdir(parents=True)
    (other / "src" / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    named = Headrace(str(other), config_path=str(root / ".headrace" / "rules.yaml")).check_file("src/app.py")
    assert named.risk_level == "not_checked", named  # followed for the instance that named it
    result = Headrace(str(root)).check_file("src/app.py")
    found = [v for v in result.violations if v.type == "rules_file"]
    assert found and OUTSIDE in found[0].message, result.violations


def _stat_refusing(monkeypatch, refused):
    """os.stat that raises PermissionError for the paths refused names (by their absolute text), as a directory that
    cannot be examined does"""
    real_stat = os.stat

    def stat(path, *args, **kwargs):
        if os.path.abspath(os.fspath(path)) in refused:
            raise PermissionError(13, "Permission denied", os.fspath(path))
        return real_stat(path, *args, **kwargs)
    monkeypatch.setattr(os, "stat", stat)


def test_a_directory_on_the_way_up_that_cannot_be_examined_is_passed_and_the_project_above_it_found(tmp_path,
                                                                                                    monkeypatch):
    """inside is judged as cli_output_file.in_project judges it (the lead: the same semantics for the join): a
    directory on the real path's way up that cannot be examined is passed, and the project above it still makes the
    file inside; it is not "a symbolic link that leads outside the project\""""
    from headrace import repository_files
    root, _ = _project(tmp_path)
    (root / ".headrace" / "rules.yaml").write_text(SCOPED, encoding="utf-8")
    alias = tmp_path / "alias"
    alias.symlink_to(root, target_is_directory=True)
    monkeypatch.setattr(os.path, "realpath", lambda path, *args, **kwargs: os.path.abspath(path))
    _stat_refusing(monkeypatch, {str(root / ".headrace")})
    found = repository_files.read_repository_file(str(alias), str(root / ".headrace" / "rules.yaml"),
                                                  repository_files.FILE_KINDS["rules_file"])
    assert found.refusal is None and found.data == SCOPED.encode(), found


def test_a_project_that_cannot_be_examined_is_an_unreadable_file_not_a_link_that_leads_outside(tmp_path, monkeypatch):
    """as cli_output_file.in_project raises OSError when the project itself cannot be examined, the reader does not
    answer that the link leads outside (a reason that would be false): it refuses the file as one it cannot read,
    with the system's reason"""
    from headrace import repository_files
    root, _ = _project(tmp_path)
    (root / ".headrace" / "rules.yaml").write_text(SCOPED, encoding="utf-8")
    alias = tmp_path / "alias"
    alias.symlink_to(root, target_is_directory=True)
    monkeypatch.setattr(os.path, "realpath", lambda path, *args, **kwargs: os.path.abspath(path))
    _stat_refusing(monkeypatch, {str(alias)})
    found = repository_files.read_repository_file(str(alias), str(root / ".headrace" / "rules.yaml"),
                                                  repository_files.FILE_KINDS["rules_file"])
    assert found.refusal is not None and found.refusal.kind == repository_files.UNREADABLE, found
    assert OUTSIDE not in found.refusal.reason, found


_NAMED_RULES = "enforcement:\n  ignore_patterns:\n    - 'gen/**'\n"


def _named_project(tmp_path, name, linked):
    """A project whose own .headrace/rules.yaml holds an enforcement section, as a file of its own or as a link to the
    same text outside the project"""
    root = tmp_path / name
    (root / "gen").mkdir(parents=True)
    (root / ".headrace").mkdir()
    (root / "gen" / "x.py").write_text("x = 1\n", encoding="utf-8")
    if linked:
        (tmp_path / "outside").mkdir(exist_ok=True)
        (tmp_path / "outside" / "rules.yaml").write_text(_NAMED_RULES, encoding="utf-8")
        (root / ".headrace" / "rules.yaml").symlink_to(tmp_path / "outside" / "rules.yaml")
    else:
        (root / ".headrace" / "rules.yaml").write_text(_NAMED_RULES, encoding="utf-8")
    return root


def _named_check(root, road, monkeypatch, named=None):
    """(risk, the first skipped check) of gen/x.py, the rules file named on road (the API's config_path, --config,
    HEADRACE_CONFIG): named, by default the project's own .headrace/rules.yaml in the project's spelling"""
    return _named_verdict(root, road, monkeypatch, named)[:2]


def _named_verdict(root, road, monkeypatch, named=None):
    """(risk, the first skipped check, every skipped check, the types of the violations, standard error) of gen/x.py,
    the project opened in root's spelling, the rules file named on road as _named_check says"""
    named = str(root / ".headrace" / "rules.yaml") if named is None else str(named)
    if road == "api":
        from headrace import Headrace
        result = Headrace(str(root), named).check_file("gen/x.py")
        return (result.risk_score, result.skipped_checks[:1], list(result.skipped_checks),
                sorted(v.type for v in result.violations), "")
    if road == "cli":
        from test_scope_empty import run
        code, out, err = run(root, "check", "gen/x.py", "--config", named, "--format", "json")
        answer = json.loads(out)
        return (answer["risk_score"], answer["skipped_checks"][:1], list(answer["skipped_checks"]),
                sorted(v["type"] for v in answer["violations"]), err)
    from headrace import mcp_server
    from headrace.tools import get_all_tools
    monkeypatch.setenv("HEADRACE_CONFIG", named)
    tools = {tool.get_name(): tool for tool in get_all_tools()}
    answer = tools["check_file"].execute(mcp_server._guard_at(str(root)), {"file_path": "gen/x.py"})
    return (answer["risk_score"], answer["skipped_checks"][:1], list(answer["skipped_checks"]),
            sorted(v["type"] for v in answer["violations"]), "")


def _other_spelling(tmp_path, root, spelling):
    """root in another spelling of the same directory: through a directory link to it, or in another letter case
    (skipped where the file system tells the case of a name apart: there a directory has one spelling)"""
    if spelling == "link":
        alias = tmp_path / "alias"
        alias.symlink_to(root, target_is_directory=True)
        return alias
    other = root.parent / root.name.swapcase()
    if not (other.exists() and os.path.samefile(other, root)):
        pytest.skip("a file system that tells the case of a name apart has one spelling of a directory")
    return other


@pytest.mark.parametrize("road", ["api", "cli", "mcp"])
def test_a_named_rules_file_linked_outside_is_followed_whole(tmp_path, monkeypatch, caplog, capsys, road):
    """The lead's ruling 3 of w74 (the look's F3): a rules file a person names (the API's config_path, --config,
    HEADRACE_CONFIG) is followed wherever its link leads, WHOLE: its rules, its enforcement section and its
    ignore_patterns, so the file named gets the same verdict as the same text not linked; and no warning calls the
    person's own choice a link that leads outside (whether it is the named file is decided once, where the
    configuration is loaded: config_files.RulesFiles.given)"""
    import logging
    plain = _named_check(_named_project(tmp_path, "plain", False), road, monkeypatch)
    with caplog.at_level(logging.INFO, logger="headrace"):
        linked = _named_check(_named_project(tmp_path, "linked", True), road, monkeypatch)
    assert plain[1] == ["file exempted by ignore_patterns"], plain
    assert linked == plain, (linked, plain)
    said = [r.getMessage() for r in caplog.records] + [capsys.readouterr().err]
    assert not [text for text in said if OUTSIDE in text], said


@pytest.mark.parametrize("spelling", ["link", "case"])
@pytest.mark.parametrize("road", ["api", "cli", "mcp"])
def test_the_named_rules_file_is_the_file_whatever_the_spelling_of_the_project(tmp_path, monkeypatch, caplog, road,
                                                                               spelling):
    """The lead's ruling 1 of w79 (the second look's F2): the person names the project's own .headrace/rules.yaml, a
    link that leads outside, through another spelling of the project than the one it is opened by (a directory link on
    the way; another letter case). The file named is a FILE, not a text: its enforcement section is read as the named
    file's, so the verdict, the skipped checks and the warnings are those of the same text not linked, as on main (no
    rules_file error at risk 100; no warning that calls the person's own choice a link that leads outside)"""
    import logging
    plain = _named_verdict(_named_project(tmp_path, "plain", False), road, monkeypatch)
    root = _named_project(tmp_path, "linked", True)
    named = _other_spelling(tmp_path, root, spelling) / ".headrace" / "rules.yaml"
    with caplog.at_level(logging.INFO, logger="headrace"):
        linked = _named_verdict(root, road, monkeypatch, named)
    assert plain[1] == ["file exempted by ignore_patterns"] and plain[3] == [], plain
    assert linked[:4] == plain[:4], (linked, plain)
    said = [r.getMessage() for r in caplog.records] + [linked[4]]
    assert not [text for text in said if OUTSIDE in text], said


@pytest.mark.parametrize("how", ["the outside file itself", "another link to it"])
@pytest.mark.parametrize("road", ["api", "cli", "mcp"])
def test_a_repository_link_to_the_target_of_the_named_file_is_still_refused(tmp_path, monkeypatch, road, how):
    """The lead's ruling 1 of w79, the other direction (the second look's survivor n05): the person names a file that
    is not the project's own (the outside file itself, or another link to it, outside the project); the project's own
    .headrace/rules.yaml is a link of the REPOSITORY's that leads to the same outside target. It is not the file the
    person named (another directory entry, though both lead to one file), so its enforcement section cannot be loaded
    and says the link"""
    root = _named_project(tmp_path, "linked", True)
    target = tmp_path / "outside" / "rules.yaml"
    named = target
    if how == "another link to it":
        (tmp_path / "configs").mkdir()
        named = tmp_path / "configs" / "rules.yaml"
        named.symlink_to(target)
    risk, _, skipped, types, _ = _named_verdict(root, road, monkeypatch, named)
    assert "rules_file" in types and risk == 100, (risk, skipped, types)
    assert "file exempted by ignore_patterns" not in skipped, skipped


def test_rules_check_lints_a_named_rules_file_linked_outside(tmp_path):
    """The lead's ruling 3 of w74 (the look's m06): headrace rules check reads the rules file a person named with
    --config as the named file, though its link leads outside, and lints what it holds"""
    from test_scope_empty import run
    root = _named_project(tmp_path, "linked", True)
    (tmp_path / "outside" / "rules.yaml").write_text(_NAMED_RULES + "not_a_section_of_headrace: 1\n", encoding="utf-8")
    code, out, err = run(root, "rules", "check", "--config", str(root / ".headrace" / "rules.yaml"))
    assert "not_a_section_of_headrace" in out + err, (code, out, err)
    assert OUTSIDE not in out + err, (out, err)
