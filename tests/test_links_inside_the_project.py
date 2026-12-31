"""A manifest, a build file or a graph file the repository holds follows a symbolic link only while the link's real
path stays inside the project (the designer's answer 3 (ii) B of 2026-12-12): one whose link leads outside is not
used, with a warning that names the link, and nothing of the outside file reaches the result. A link to another place
inside the project keeps working. A graph.json a person names on the command line keeps being followed. (Source files
the scan lists follow a link anywhere, as before: answer 3 (i).)

Every link here leads to a regular file; nothing is a named pipe or a device."""
import json
import os
import logging
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links of POSIX")

OUTSIDE = "a symbolic link that leads outside the project"


def _rust(root):
    from headrace.rust_crates import _read_manifest
    return _read_manifest(str(root), "")


def _rust_lints(root):
    from headrace.rust_lints import _read_manifest
    return _read_manifest(str(root / "Cargo.toml"), str(root))


def _rust_naming(root):
    from headrace.checkers.naming import NamingChecker
    from headrace.rust_crates import parse_manifest
    return NamingChecker._manifest_targets(str(root / "Cargo.toml"), parse_manifest, str(root))


def _go_mod(root):
    from headrace.go_modules import _read_module_path
    return _read_module_path(root, "")


def _go_work(root):
    from headrace.go_modules import _read_text
    return _read_text(root, "", "go.work")


def _composer(root):
    from headrace.php_composer import _read_manifest
    return _read_manifest(str(root), "")


def _csproj(root):
    from headrace.msbuild import _read_bytes
    return _read_bytes(str(root), "Ref.csproj")


def _r(name):
    def read(root):
        from headrace.r_manifests import _read
        return _read(str(root), "", name, 1 << 20, None)  # the words are the kind row's (line R-C, cae4e22f)
    return read


def _swift(root):
    from headrace.swift_package_files import _read_manifest
    return _read_manifest(str(root), "Package.swift")


def _compile_db(root):
    from headrace.cpp_projects import read_compile_database
    return read_compile_database(str(root), "compile_commands.json")["roots"]


def _gradle(root):
    from headrace.jvm_detection import _script_applies_plugin_build
    return _script_applies_plugin_build(root, "build.gradle")


def _solution(root):
    from headrace.detection import _csharp_markers
    return _csharp_markers(root, gitignore=None)


def _composer_detection(root):
    from headrace.detection import _composer_autoloads
    return _composer_autoloads(root, gitignore=None)


def _js_workspaces(root):
    from headrace.js_workspaces import _read
    return _read(str(root), "package.json")


def _js_config(root):
    from headrace.js_aliases import _Reader
    return _Reader(str(root), True)._read("tsconfig.json")


# (id, the manifest's name, its outside text, a word of it that must not reach the value, the reader)
READERS = [
    ("cargo", "Cargo.toml", '[package]\nname = "fromoutside"\n', "fromoutside", _rust),
    ("cargo_lints", "Cargo.toml", '[package]\nname = "fromoutside"\n', "fromoutside", _rust_lints),
    ("cargo_naming", "Cargo.toml", '[[bin]]\nname = "x"\npath = "fromoutside/x.rs"\n', "fromoutside", _rust_naming),
    ("go_mod", "go.mod", "module secret.example/fromoutside\n", "fromoutside", _go_mod),
    ("go_work", "go.work", "go 1.21\nuse ./fromoutside\n", "fromoutside", _go_work),
    ("composer", "composer.json", '{"name": "x/fromoutside", "autoload": {"psr-4": {"Fromoutside\\\\": "src/"}}}',
     "romoutside", _composer),
    ("csproj", "Ref.csproj", "<Project><PropertyGroup><RootNamespace>FromOutside</RootNamespace></PropertyGroup>"
                             "</Project>", "FromOutside", _csproj),
    ("description", "DESCRIPTION", "Package: fromoutside\n", "fromoutside", _r("DESCRIPTION")),
    ("namespace", "NAMESPACE", "export(fromoutside)\n", "fromoutside", _r("NAMESPACE")),
    ("renv", "renv.lock", '{"Packages": {"fromoutside": {}}}', "fromoutside", _r("renv.lock")),
    ("rbuildignore", ".Rbuildignore", "^fromoutside$\n", "fromoutside", _r(".Rbuildignore")),
    ("package_swift", "Package.swift", '// swift-tools-version:5.5\nlet package = Package(name: "FromOutside", '
                                       'targets: [.target(name: "FromOutside")])\n', "FromOutside", _swift),
    ("compile_db", "compile_commands.json", '[{"directory": "DIR", "file": "a.cpp", '
                                            '"command": "c++ -Ifromoutside a.cpp"}]', "fromoutside", _compile_db),
    ("gradle", "build.gradle", "plugins { id 'java-gradle-plugin' }\n", True, _gradle),
    ("solution", "App.sln", 'Project("{FAE04EC0-301F-11D3-BF4B-00C04F79EFBC}") = "App", "App\\App.csproj", "{1}"\n',
     True, _solution),
    ("composer_detection", "composer.json", '{"autoload": {"psr-4": {"A\\\\": "src/"}}}', True, _composer_detection),
    ("js_workspaces", "package.json", '{"name": "fromoutside", "workspaces": ["fromoutside/*"]}', "fromoutside",
     _js_workspaces),
    ("js_config", "tsconfig.json", '{"compilerOptions": {"paths": {"@x/*": ["fromoutside/*"]}}}', "fromoutside",
     _js_config),
]


def _layout(tmp_path, name, text, inside):
    """proj/<name> a link to a file of the same name: outside the project, or in proj/elsewhere/"""
    root = tmp_path / "proj"
    target_dir = root / "elsewhere" if inside else tmp_path / "outside"
    (root / "src").mkdir(parents=True)
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / name).write_text(text.replace("DIR", str(root)), encoding="utf-8")
    (root / name).symlink_to(target_dir / name)
    return root


def _leaks(value, leaked) -> bool:
    if leaked is True:
        return value is True
    return leaked in json.dumps(value, default=lambda o: repr(o)) if not isinstance(value, bytes) \
        else leaked.encode() in value


@pytest.mark.parametrize("reader_id, name, text, leaked, reader", READERS, ids=[row[0] for row in READERS])
def test_a_manifest_linked_outside_the_project_is_not_used_and_the_warning_names_the_link(
        tmp_path, caplog, reader_id, name, text, leaked, reader):
    root = _layout(tmp_path, name, text, inside=False)
    with caplog.at_level(logging.INFO, logger="headrace"):
        value = reader(root)
    assert not _leaks(value, leaked), value
    said = [record.getMessage() for record in caplog.records if record.levelno >= logging.WARNING]
    assert any(name in words and OUTSIDE in words for words in said), said
    assert not any(str(tmp_path / "outside") in words for words in said), said  # the link is named, not its target


@pytest.mark.parametrize("reader_id, name, text, leaked, reader", READERS, ids=[row[0] for row in READERS])
def test_a_manifest_linked_inside_the_project_is_read_as_before(tmp_path, reader_id, name, text, leaked, reader):
    root = _layout(tmp_path, name, text, inside=True)
    assert _leaks(reader(root), leaked)


def test_the_external_graph_linked_outside_is_not_used_and_named(tmp_path):
    from headrace import Headrace
    from headrace.tools import get_all_tools
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (tmp_path / "outside.json").write_text('{"nodes": [{"id": "fromoutside"}], "links": []}', encoding="utf-8")
    (root / ".headrace" / "external-graph.json").symlink_to(tmp_path / "outside.json")
    tools = {tool.get_name(): tool for tool in get_all_tools()}
    answer = json.dumps(tools["sync_status"].execute(Headrace(str(root)), {}), default=str)
    answer += json.dumps(tools["graph_json_edge_types"].execute(Headrace(str(root)), {}), default=str)
    assert "fromoutside" not in answer
    assert ".headrace/external-graph.json" in answer and "outside" in answer


def test_a_graph_json_named_by_a_person_is_followed_wherever_it_leads(tmp_path):
    from headrace.graph_json import read_node_link
    (tmp_path / "outside.json").write_text('{"nodes": [{"id": "named"}], "links": []}', encoding="utf-8")
    (tmp_path / "link.json").symlink_to(tmp_path / "outside.json")
    assert [node["id"] for node in read_node_link(Path(tmp_path / "link.json"))["nodes"]] == ["named"]


def test_the_kinds_of_file_carry_the_link_rule_of_the_designer_s_answer():
    """the files a person names: anywhere; what the repository holds, its source files included (the designer's letter
    8 (a) of 2026-12-22): inside the project. Git's own
    files (a .git file, commondir, gitdir, Git's config: line R-C's kinds git_pointer and git_config) are none of the
    kinds his answer 3 names (rules files, manifests and build files, graph files): a worktree's .git file leads to
    Git's directory outside the project by Git's design, and they keep following it"""
    from headrace.repository_files import ANYWHERE, FILE_KINDS, INSIDE, NO_LINK
    # program (design K9 line A, the lead's ruling of 2026-12-22 on choice 3): the digest binds the bytes that would
    # run, wherever a link leads, and nothing of them is quoted or used as the project's: no file his answer 3 names
    anywhere = {"named_input", "named_rules_file", "named_graph_json", "graph_json_validate",
                "git_pointer", "git_config", "program"}
    for name, kind in FILE_KINDS.items():
        expected = ANYWHERE if name in anywhere else (NO_LINK if kind.links == NO_LINK else INSIDE)
        assert kind.links == expected, name


def test_the_warning_of_a_manifest_linked_outside_reaches_the_check_s_result(tmp_path):
    """Not used must be visible in a CHECK's result, not only in a log (the lead's ruling on Q1): the refusal of a
    manifest whose link leads outside takes line R-C's one road to the result (result_notes: FileKind.named), and the
    note names the link by its project-relative path, with the reason and what is left out, never the target"""
    from headrace import Headrace
    root = _layout(tmp_path, "go.mod", "module secret.example/fromoutside\n", inside=False)
    (root / "main.go").write_text("package main\n\nfunc main() {}\n", encoding="utf-8")
    result = Headrace(str(root)).check_file("main.go")
    words = f"cannot read go.mod: {OUTSIDE}; its module is not used to resolve Go imports"
    assert words in result.skipped_checks, result.skipped_checks
    assert "fromoutside" not in json.dumps(vars(result), default=str)


_VCXPROJ_SOLUTION = 'Project("{8BC9CEB8-8B4A-11D0-8D11-00A0C91BC942}") = "App", "App.vcxproj", "{1}"\n'


def test_a_sub_directory_solution_linked_to_a_sibling_directory_is_followed(tmp_path, caplog):
    """a/App.sln -> ../b/App.sln stays inside the project: the C++ sub-project root is found, nothing is warned"""
    from headrace.cpp_projects import _strong_build_file
    root = tmp_path / "proj"
    (root / "a").mkdir(parents=True)
    (root / "b").mkdir()
    (root / "b" / "App.sln").write_text(_VCXPROJ_SOLUTION, encoding="utf-8")
    (root / "a" / "App.sln").symlink_to(Path("..", "b", "App.sln"))
    with caplog.at_level(logging.INFO, logger="headrace"):
        assert _strong_build_file(str(root), "a") == "App.sln"
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING], caplog.records


def test_a_sub_directory_solution_linked_outside_is_judged_against_the_project_and_named_by_its_path(tmp_path, caplog):
    """the project root, not the solution's own directory and not the file system's root, is what the link is judged
    against; the warning names the link by its project-relative path"""
    from headrace.cpp_projects import _strong_build_file
    root = tmp_path / "proj"
    (root / "a").mkdir(parents=True)
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "App.sln").write_text(_VCXPROJ_SOLUTION, encoding="utf-8")
    (root / "a" / "App.sln").symlink_to(tmp_path / "outside" / "App.sln")
    with caplog.at_level(logging.INFO, logger="headrace"):
        assert _strong_build_file(str(root), "a") is None
    said = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert any(words.startswith("cannot read a/App.sln: " + OUTSIDE) for words in said), said


@pytest.mark.parametrize("module, name, root", [("detection", "_solution_names", "root"),
                                                ("detection", "_names_csproj", "root"),
                                                ("detection", "_names_vcxproj", "root"),
                                                ("detection", "_cpp_build_file", "root"),
                                                ("jvm_detection", "_read_script_head", "project_path")])
def test_every_helper_that_judges_a_link_takes_the_project_root_as_a_required_argument(module, name, root):
    """no caller can judge a link against the file's own directory: the root is required (_read_script_head takes
    line R-C's form since the merge of 448df29b: the project and the path in it)"""
    import importlib
    import inspect
    parameter = inspect.signature(getattr(importlib.import_module(f"headrace.{module}"), name)).parameters[root]
    assert parameter.default is inspect.Parameter.empty


def test_detection_reads_a_file_once_a_run_and_warns_of_a_link_outside_once(tmp_path, caplog, monkeypatch):
    """the C# and the C++ markers, in the root step and again in the confirmation, read one solution once a
    detection run: one read and one warning, not four"""
    from headrace import detection
    from headrace.detected_languages import detect_languages
    root = _layout(tmp_path, "App.sln", _VCXPROJ_SOLUTION, inside=False)
    (root / "src" / "b.cpp").write_text("int f() { return 1; }\n", encoding="utf-8")
    reads, real = [], detection.load_repository_file  # the one load (line K4), which reads with the one reader
    monkeypatch.setattr(detection, "load_repository_file",
                        lambda base, path, kind, model, **how: reads.append(str(path)) or real(base, path, kind, model,
                                                                                               **how))
    with caplog.at_level(logging.INFO, logger="headrace"):
        detect_languages(root, gitignore=None)
    said = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING and "App.sln" in r.getMessage()]
    assert len(said) == 1, said
    assert len([path for path in reads if path.endswith("App.sln")]) == 1, reads


def test_a_check_warns_of_each_solution_linked_outside_once(tmp_path, caplog):
    """detection and every road to the C++ sub-project roots read the solutions of one check: each link is warned
    of once, by its project-relative path"""
    from headrace import Headrace
    root = _layout(tmp_path, "App.sln", _VCXPROJ_SOLUTION, inside=False)
    (root / "lib").mkdir()
    (root / "lib" / "App.sln").symlink_to(tmp_path / "outside" / "App.sln")
    (root / "CMakeLists.txt").write_text("project(x)\n", encoding="utf-8")
    (root / "src" / "b.cpp").write_text("int f() { return 1; }\n", encoding="utf-8")
    (root / "lib" / "c.cpp").write_text("int g() { return 1; }\n", encoding="utf-8")
    with caplog.at_level(logging.INFO, logger="headrace"):
        Headrace(str(root)).check_file("src/b.cpp")
    said = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING and "App.sln" in r.getMessage()]
    assert sorted(words.split(":")[0] for words in said) == ["cannot read App.sln", "cannot read lib/App.sln"], said


_GRAPH_NOTE = ("cannot read .headrace/external-graph.json: a symbolic link that leads outside the project; "
               "it is not used by the graph tools")


def _graph_linked_outside(tmp_path):
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (root / "src").mkdir()
    (root / "src" / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (tmp_path / "outside.json").write_text('{"nodes": [{"id": "fromoutside_a"}, {"id": "fromoutside_b"}], '
                                           '"links": [{"source": "fromoutside_a", "target": "fromoutside_b"}]}',
                                           encoding="utf-8")
    (root / ".headrace" / "external-graph.json").symlink_to(tmp_path / "outside.json")
    return root


def _cli_visualize(root, monkeypatch, *extra):
    from headrace.cli import main
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "visualize", str(root), "--source", "graph-json", *extra])
    try:
        main()
    except SystemExit:
        pass


@pytest.mark.parametrize("road", ["cli visualize", "graph_json_visualize", "graph_json_cycles", "graph_json_edge_types",
                                  "sync_import"])
def test_the_repository_s_graph_linked_outside_is_the_road_s_error_in_the_reader_s_words(tmp_path, monkeypatch, capsys,
                                                                                         road):
    """The designer's answer 3: "A manifest or graph file in the repository whose link leads outside is not used, with
    a warning that names the link". No road goes on without the graph file, so its refusal is the road's error, and the
    error IS its result (README: a tool that returns data gives an error and no result): it says the refusal in the
    reader's own words, the link by its project-relative path, never the target, and no second sentence of the tool
    (the lead's ruling (a) of 2026-12-18); the kind is not named, so no note is collected that nothing gives"""
    from headrace import Headrace
    from headrace.core_road import road as one_road
    from headrace.repository_files import FILE_KINDS
    from headrace.tools import get_all_tools
    root = _graph_linked_outside(tmp_path)
    with one_road() as collector:
        if road == "cli visualize":
            _cli_visualize(root, monkeypatch)
            said = capsys.readouterr().out
            assert said.splitlines()[0] == f"❌ {_GRAPH_NOTE}", said  # the whole line: no sentence of its own around it
        else:
            tools = {tool.get_name(): tool for tool in get_all_tools()}
            answer = tools[road].execute(Headrace(str(root)), {})
            assert answer.get("error") == _GRAPH_NOTE, answer
            said = json.dumps(answer)
        assert collector.notes() == ()
    assert _GRAPH_NOTE in said, said
    assert "outside the project directory" not in said and "fromoutside" not in said and "outside.json" not in said
    assert FILE_KINDS["graph_json"].named is False


def test_a_graph_json_named_on_the_command_line_and_linked_outside_is_followed_and_not_named(tmp_path, monkeypatch,
                                                                                            capsys):
    """the exception he kept: a graph.json a person names on the command line is followed wherever it leads, and is
    no refusal to name"""
    from headrace import Headrace
    root = _graph_linked_outside(tmp_path)
    (root / ".headrace" / "external-graph.json").unlink()
    (root / "named.json").symlink_to(tmp_path / "outside.json")
    _cli_visualize(root, monkeypatch, "--graph-json", str(root / "named.json"))
    assert "fromoutside" in capsys.readouterr().out
    result = Headrace(str(root)).check_file("src/a.py")
    assert not [note for note in result.skipped_checks if "named.json" in note or "external-graph" in note]


def _graph_newer_than_the_marker(tmp_path):
    """The repository's graph file linked outside, its outside target newer than the sync marker"""
    root = _graph_linked_outside(tmp_path)
    marker = root / ".headrace" / ".sync_marker"
    marker.write_text("", encoding="utf-8")
    os.utime(marker, (1_000_000_000, 1_000_000_000))
    os.utime(tmp_path / "outside.json", (2_000_000_000, 2_000_000_000))
    return root


def test_sync_status_says_the_refusal_of_the_graph_linked_outside_and_asks_nothing_of_its_target(tmp_path):
    """sync_status (MCP, and get_sync_status) asks the same look as the five graph roads (the lead's rulings of
    2026-12-18): the file is refused, so it does not "exist" for the status, it has no time (the outside target is
    never stat'ed), graph_json_error says the refusal in the reader's words, and needs_sync is false (a file not used
    holds nothing to take in), though the outside target is newer than the sync marker"""
    from headrace import Headrace
    from headrace.tools import get_all_tools
    root = _graph_newer_than_the_marker(tmp_path)
    tools = {tool.get_name(): tool for tool in get_all_tools()}
    for status in (tools["sync_status"].execute(Headrace(str(root)), {}), Headrace(str(root)).get_sync_status()):
        assert status["graph_json_exists"] is False, status
        assert status["graph_json_time"] is None, status
        assert status.get("graph_json_error") == _GRAPH_NOTE, status  # by an assertion (the look's m09)
        assert status["needs_sync"] is False, status
        assert "outside.json" not in json.dumps(status)


def test_the_command_line_s_sync_status_prints_the_refusal_of_the_graph_linked_outside(tmp_path, monkeypatch, capsys):
    """headrace sync status prints the reader's words on the external graph's line, and no sync is needed"""
    from headrace.cli import main
    root = _graph_newer_than_the_marker(tmp_path)
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "sync", "status"])
    try:
        main()
    except SystemExit:
        pass
    out = capsys.readouterr().out
    assert f"External graph.json: {_GRAPH_NOTE}" in out.splitlines(), out
    assert "Needs sync: no" in out.splitlines(), out


def test_the_sensing_after_a_call_runs_no_sync_because_of_the_graph_linked_outside(tmp_path, monkeypatch):
    """post_call_sensing_and_sync asks needs_sync: the outside target's time is never asked, so a link that stays costs
    no sync (the lead's ruling (i) of 2026-12-18)"""
    from headrace import Headrace
    from headrace.sync import SyncManager
    root = _graph_newer_than_the_marker(tmp_path)
    guard = Headrace(str(root))
    monkeypatch.setattr(guard._scanner, "has_changes", lambda: False, raising=False)
    ran = []
    monkeypatch.setattr(SyncManager, "auto_sync", lambda self, *a, **k: ran.append(1))
    answer = guard.post_call_sensing_and_sync()
    assert ran == [] and answer["sync_result"] is None, answer


@pytest.mark.parametrize("kind", ["cargo_manifest", "graph_json", "rules_file"])
def test_the_file_that_is_judged_is_the_file_that_is_opened(tmp_path, monkeypatch, kind):
    """The lead's ruling 2 of w74 (the look's F2): the one reader judges one real path, opens THAT, and requires the
    opened file to be the judged one. A hook of the test points the link inside only while "inside" is judged (no
    timing): the outside file is never read, and the refusal is the link's or a change's, never data"""
    from headrace import repository_files
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (root / "honest.toml").write_text("HONEST\n", encoding="utf-8")
    (tmp_path / "secret.toml").write_text("OUTSIDE-SECRET\n", encoding="utf-8")
    link = root / ".headrace" / "rules.yaml" if kind == "rules_file" else root / "Cargo.toml"
    link.symlink_to(tmp_path / "secret.toml")
    real_judge = repository_files._inside

    def judged_while_inside(project, path):
        link.unlink()
        link.symlink_to(root / "honest.toml")
        try:
            return real_judge(project, path)
        finally:
            link.unlink()
            link.symlink_to(tmp_path / "secret.toml")
    monkeypatch.setattr(repository_files, "_inside", judged_while_inside)
    read = repository_files.read_repository_file(root, link.relative_to(root).as_posix(),
                                                 repository_files.FILE_KINDS[kind]._replace(named=False))
    assert read.data != b"OUTSIDE-SECRET\n", read
    assert read.refusal is not None and read.refusal.kind in ("link_outside", "changed"), read


def test_sync_auto_says_the_refused_graph_on_every_run_and_never_takes_the_outside_time(tmp_path):
    """The lead's ruling 1 of w74 (the look's F1): sync auto is the seventh road. While the repository's graph file
    is a link that leads outside, every auto says the reader's words in external_error, whatever the outside file's
    time, and the sync marker never gets a time that was not taken from a file inside the project; once the link is
    replaced by an honest graph file inside, the next auto takes it in"""
    from headrace.sync import DataSync, _mtime
    root = _graph_newer_than_the_marker(tmp_path)  # the outside target is newer than the marker, and in the future
    os.utime(tmp_path / "outside.json", (4_000_000_000, 4_000_000_000))
    sync = DataSync(str(root))
    scan = {"files": [], "functions": {}, "classes": {}, "imports": {}}
    for _ in range(3):
        result = sync.auto(scan)
        assert result.details.get("external_error") == _GRAPH_NOTE, result
        assert _GRAPH_NOTE in result.message, result
        assert "external" not in result.details, result
        assert _mtime(sync.marker_path, follow_symlinks=False) < 3_000_000_000
    link = root / ".headrace" / "external-graph.json"
    link.unlink()
    link.write_text('{"nodes": [{"id": "inside_a"}], "links": []}', encoding="utf-8")
    result = sync.auto(scan)
    assert "external_error" not in result.details and "external" in result.details, result


def test_sync_auto_with_nothing_to_export_says_the_refused_graph(tmp_path):
    """auto without a scan result: nothing is synced, and the refusal is said, not "no sync needed", also when the
    outside file is older than the last sync"""
    from headrace.sync import DataSync
    root = _graph_newer_than_the_marker(tmp_path)
    os.utime(tmp_path / "outside.json", (500_000_000, 500_000_000))
    result = DataSync(str(root)).auto(None)
    assert result.details.get("external_error") == _GRAPH_NOTE and _GRAPH_NOTE in result.message, result


def _case_insensitive(path):
    return os.path.exists(str(path).swapcase()) if str(path) != str(path).swapcase() else False


def test_the_graph_roads_ask_the_reader_alone_whatever_the_spelling_of_the_project(tmp_path):
    """The lead's ruling 5 of w74 (the look's F8): the graph roads ask the one reader's look only, so an honest link
    inside the project is read also when the project is opened under another letter case (where the file system
    ignores case); no road refuses it in a sentence of its own"""
    from headrace import Headrace
    from headrace.graph_json import GraphJsonReader
    from headrace.sync import DataSync
    from headrace.tools import get_all_tools
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (root / "data").mkdir()
    (root / "data" / "g.json").write_text('{"nodes": [{"id": "a"}, {"id": "b"}], "links": [{"source": "a", '
                                          '"target": "b"}]}', encoding="utf-8")
    (root / ".headrace" / "external-graph.json").symlink_to(root / "data" / "g.json")
    other = tmp_path / "PROJ"
    if not _case_insensitive(root) or not other.exists():
        pytest.skip("the file system tells letter cases apart")
    tools = {tool.get_name(): tool for tool in get_all_tools()}
    for project in (root, other):
        answer = tools["graph_json_edge_types"].execute(Headrace(str(project)), {})
        assert "error" not in answer, (project.name, answer)
        assert GraphJsonReader(str(project)).load() is True, project.name
        scan, result = DataSync(str(project)).import_graph_json()
        assert result.success, (project.name, result)


@pytest.mark.parametrize("rel", ["../outside/t.json", "sub/../../outside/t.json", "ABSOLUTE"])
def test_a_path_that_leaves_the_project_by_its_text_is_not_called_a_symbolic_link(tmp_path, rel):
    """The lead's ruling 6 of w74 (the look's F7): a path whose text leaves the project (.., or an absolute path
    outside it), with no link on its way, is refused with its true words, not "a symbolic link that leads outside";
    a link that leads outside keeps its own words"""
    from headrace import repository_files
    root = tmp_path / "proj"
    (root / "sub").mkdir(parents=True)
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "t.json").write_text("{}", encoding="utf-8")
    (root / "linked.json").symlink_to(tmp_path / "outside" / "t.json")
    kind = repository_files.FILE_KINDS["graph_json"]
    path = str(tmp_path / "outside" / "t.json") if rel == "ABSOLUTE" else rel
    read = repository_files.read_repository_file(root, path, kind)
    assert read.data is None and read.refusal.reason == "a path that leads outside the project", read
    linked = repository_files.read_repository_file(root, "linked.json", kind)
    assert linked.refusal.reason == OUTSIDE, linked


def _swap_layout(tmp_path):
    """proj/Cargo.toml -> sub/honest.toml (inside); an outside directory evil/ holding honest.toml with a secret"""
    root = tmp_path / "proj"
    (root / "sub").mkdir(parents=True)
    (root / "sub" / "honest.toml").write_text("HONEST\n", encoding="utf-8")
    (tmp_path / "evil").mkdir()
    (tmp_path / "evil" / "honest.toml").write_text("OUTSIDE-SECRET\n", encoding="utf-8")
    (root / "Cargo.toml").symlink_to(root / "sub" / "honest.toml")
    return root


def _swap_sub_for_a_link_outside(root):
    (root / "sub").rename(root.parent / "sub-saved")
    (root / "sub").symlink_to(root.parent / "evil", target_is_directory=True)


def test_a_directory_swapped_for_a_link_outside_after_the_real_path_is_taken_is_not_read(tmp_path, monkeypatch):
    """The lead's ruling 2 of w74: the real path is judged and opened, and after the open it must still be its own
    real path and the opened file: a directory on it swapped for a link outside right after the real path was taken
    (a hook of the test, no timing) has the read refused as changed, never the outside file read"""
    from headrace import repository_files
    root = _swap_layout(tmp_path)
    real_realpath, swapped = os.path.realpath, []

    def realpath_then_swap(path, *args, **kwargs):
        answer = real_realpath(path, *args, **kwargs)
        if not swapped and os.fspath(path).endswith("Cargo.toml"):
            swapped.append(True)
            _swap_sub_for_a_link_outside(root)
        return answer
    monkeypatch.setattr(os.path, "realpath", realpath_then_swap)
    read = repository_files.read_repository_file(root, "Cargo.toml",
                                                 repository_files.FILE_KINDS["cargo_manifest"]._replace(named=False))
    monkeypatch.undo()
    assert swapped and read.data != b"OUTSIDE-SECRET\n", read
    assert read.refusal is not None and read.refusal.kind in ("changed", "link_outside"), read


def test_the_judged_real_path_is_what_is_opened_though_the_link_moves_after_the_judgement(tmp_path, monkeypatch):
    """The lead's ruling 2 of w74: the file judged inside is the file opened: the link pointed outside right after the
    judgement changes nothing, the judged file (its real path) is read"""
    from headrace import repository_files
    root = _swap_layout(tmp_path)
    real_judge = repository_files._inside

    def judged_then_moved(project, path):
        answer = real_judge(project, path)
        (root / "Cargo.toml").unlink()
        (root / "Cargo.toml").symlink_to(tmp_path / "evil" / "honest.toml")
        return answer
    monkeypatch.setattr(repository_files, "_inside", judged_then_moved)
    read = repository_files.read_repository_file(root, "Cargo.toml",
                                                 repository_files.FILE_KINDS["cargo_manifest"]._replace(named=False))
    assert read.data == b"HONEST\n", read


def test_a_directory_swapped_back_and_forth_around_the_judgement_is_not_read(tmp_path, monkeypatch):
    """The lead's ruling 2 of w74, the case the check after the open is for: the link leads outside when it is looked
    at, a directory of the judged real path is a link outside when that path is looked at again and when it is opened,
    and is put back only while "inside" is judged (hooks of the test, no timing): after the open the path must still
    be its own real path and the opened file, so the read is refused as changed, never the outside file read"""
    from headrace import repository_files
    root = _swap_layout(tmp_path)
    (root / "Cargo.toml").unlink()
    (root / "Cargo.toml").symlink_to(tmp_path / "evil" / "honest.toml")  # outside when it is looked at
    real_realpath, real_judge, done = os.path.realpath, repository_files._inside, []

    def realpath_inside_then_swapped(path, *args, **kwargs):
        if not done and os.fspath(path).endswith("Cargo.toml"):
            done.append(True)
            (root / "Cargo.toml").unlink()
            (root / "Cargo.toml").symlink_to(root / "sub" / "honest.toml")
            answer = real_realpath(path, *args, **kwargs)
            _swap_sub_for_a_link_outside(root)
            return answer
        return real_realpath(path, *args, **kwargs)

    def judged_with_sub_put_back(project, path):
        (root / "sub").unlink()
        (root.parent / "sub-saved").rename(root / "sub")
        try:
            return real_judge(project, path)
        finally:
            _swap_sub_for_a_link_outside(root)
    monkeypatch.setattr(os.path, "realpath", realpath_inside_then_swapped)
    monkeypatch.setattr(repository_files, "_inside", judged_with_sub_put_back)
    read = repository_files.read_repository_file(root, "Cargo.toml",
                                                 repository_files.FILE_KINDS["cargo_manifest"]._replace(named=False))
    monkeypatch.undo()
    assert done and read.data != b"OUTSIDE-SECRET\n", read
    assert read.refusal is not None and read.refusal.kind == "changed", read


@pytest.mark.parametrize("look_only", [True, False], ids=["look", "read"])
def test_the_look_refuses_as_the_read_does_when_the_judged_file_is_not_the_file_looked_at(tmp_path, monkeypatch,
                                                                                          look_only):
    """look_repository_file's promise: the refusal the reader would make of the file (the second look's n01, the
    lead's ruling 4 of w79). The link leads outside when the file is looked at and inside while its real path is
    taken (a hook of the test, no timing): the file judged inside is not the file looked at, so the read refuses it as
    changed, and the look, which opens nothing, says the same refusal rather than nothing to refuse"""
    from headrace import repository_files
    root = _swap_layout(tmp_path)
    link = root / "Cargo.toml"
    link.unlink()
    link.symlink_to(tmp_path / "evil" / "honest.toml")  # outside when it is looked at
    real_realpath, done = os.path.realpath, []

    def realpath_inside(path, *args, **kwargs):
        if not done and os.fspath(path) == str(link):
            done.append(True)
            link.unlink()
            link.symlink_to(root / "sub" / "honest.toml")
        return real_realpath(path, *args, **kwargs)
    monkeypatch.setattr(os.path, "realpath", realpath_inside)
    kind = repository_files.FILE_KINDS["cargo_manifest"]._replace(named=False)
    if look_only:
        refusal = repository_files.look_repository_file(root, "Cargo.toml", kind)
    else:
        read = repository_files.read_repository_file(root, "Cargo.toml", kind)
        assert read.data is None, read
        refusal = read.refusal
    monkeypatch.undo()
    assert done and refusal is not None and refusal.kind == "changed", refusal


@pytest.mark.xfail(strict=True, reason="ledger row N-47 (open): the check after the open is two more lookups by path, "
                   "not the opened file's own place; a directory that is a link outside except while realpath runs "
                   "beats it. Only a process beside Headrace on the same machine can do this; a cloned repository "
                   "cannot. The real mend (a walk of descriptors that follows no link, or the opened descriptor's own "
                   "path) is a design of its own; this test turns when it is built")
def test_a_directory_that_is_a_link_outside_except_while_realpath_runs_is_not_read(tmp_path, monkeypatch):
    """The second look's F1 (its probe_judged2.py), written down by the lead's ruling 2 of w79 and NOT mended on line
    rc2: the link leads inside while the reader's one realpath runs; a directory of the judged real path is a link
    outside from then on, at the look, the open and the stat after it, and a real directory again only while each
    realpath runs (the first and the one after the open). Hooks on os.path.realpath only, no timing; the product is not
    patched. Today the outside file is read; the mend of row N-47 makes it a refusal"""
    from headrace import repository_files
    root = _swap_layout(tmp_path)
    link, sub, saved = root / "Cargo.toml", root / "sub", root.parent / "sub-saved"
    link.unlink()
    link.symlink_to(tmp_path / "evil" / "honest.toml")  # outside when it is looked at
    real_realpath, calls = os.path.realpath, []

    def sub_is_dir():
        if sub.is_symlink():
            sub.unlink()
            saved.rename(sub)

    def realpath_with_sub_real_while_it_runs(path, *args, **kwargs):
        text = os.fspath(path)
        if text == str(link) and not calls:  # the reader's one realpath: the link points inside while it runs
            calls.append("first")
            link.unlink()
            link.symlink_to(sub / "honest.toml")
            answer = real_realpath(path, *args, **kwargs)
            _swap_sub_for_a_link_outside(root)
            return answer
        if calls and text.endswith(os.path.join("sub", "honest.toml")):  # the realpath after the open
            calls.append("after-open")
            sub_is_dir()
            try:
                return real_realpath(path, *args, **kwargs)
            finally:
                _swap_sub_for_a_link_outside(root)
        return real_realpath(path, *args, **kwargs)
    monkeypatch.setattr(os.path, "realpath", realpath_with_sub_real_while_it_runs)
    read = repository_files.read_repository_file(root, "Cargo.toml",
                                                 repository_files.FILE_KINDS["cargo_manifest"]._replace(named=False))
    monkeypatch.undo()
    sub_is_dir()
    assert calls == ["first", "after-open"], calls  # the case the probe makes, not another
    assert read.data != b"OUTSIDE-SECRET\n", read
    assert read.refusal is not None and read.refusal.kind in ("changed", "link_outside"), read
