"""headrace init ends with the MCP server command of the running installation (E2E P-001).

After its own lines (created files, next steps), `headrace init` prints the absolute path of the `headrace-mcp` command
that belongs to the installation that runs it, and a ready-to-paste MCP client configuration in the `mcpServers`
shape of the GUIDE, with that path as the command and `HEADRACE_PROJECT` set to the project's absolute path. The
path is found from the running installation: the `headrace-mcp` script beside the running `headrace` script first, then
the one the RECORD of the running distribution lists, then the one in the interpreter's scripts directory when
headrace is imported from that environment (final check L1), then, for a user install, the one in the user scheme's
scripts directory (`headrace-mcp.exe` on Windows). A `headrace-mcp` found only in the first absolute directory of PATH
that holds one (empty and relative entries, which name the working directory, are skipped) is printed after its own
label, as it may belong to another installation. When there is none, one line says how to find it instead. One
lookup, labelled_mcp_command, gives the label and the command that init prints, and the tests below ask it, or init
itself (final check K3). The end-to-end campaign found that an MCP client started without the installation on PATH
(a GUI-launched app) cannot start the bare command of the GUIDE's block.
"""
import json
import os
import shutil
import stat
import sys
import sysconfig
from types import SimpleNamespace

import pytest

import headrace
from headrace import cli_init
from headrace.cli import main

import _changelog
from _size_block import FALLBACK_LINE  # the fallback init says (design D)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

OLD_LINES = [
    "created .headrace/rules.yaml",
    FALLBACK_LINE,  # the fallback and the ways to write a family's limits (design D)
    "created .headrace/enforcement.json",
    "next steps:",
    "  - review the layers in .headrace/rules.yaml, then run headrace rules check",
    "  - run headrace check . to see today's findings; headrace baseline . records them, so that later checks report only "
    "new ones",  # the baseline step of every init that writes the rules file (stream init-notes, H2)
    "  - commit .headrace/rules.yaml and .headrace/enforcement.json to the repository; .headrace/cache comes with its own "
    ".gitignore",
]
PATH_LINE = "the MCP server of this installation: "
ON_PATH_LINE = "the MCP server found on PATH, which may belong to another installation: "
CONFIG_LINE = "an MCP client configuration for this project, with that absolute path as its command:"
HOW_TO_FIND = ("the MCP server: write the absolute path of headrace-mcp as the command in the MCP client configuration; "
               "find it with command -v headrace-mcp (macOS and Linux) or where headrace-mcp (Windows)")


def _script(directory, name):
    if sys.platform == "win32":
        pytest.skip("relies on shebang execution")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src" / "views").mkdir(parents=True)
    (root / "src" / "views" / "page.py").write_text("def show():\n    return 1\n", encoding="utf-8")
    # services forbids presentation: layers from the names that forbid something, so the plain review step
    (root / "src" / "services").mkdir(parents=True)
    (root / "src" / "services" / "user.py").write_text("def get_user():\n    return 1\n", encoding="utf-8")
    return root


@pytest.fixture
def empty_scripts(tmp_path, monkeypatch):
    """The scripts directory of every scheme and PATH hold no headrace-mcp"""
    empty = tmp_path / "empty-scripts"
    empty.mkdir()
    monkeypatch.setattr(sysconfig, "get_path", lambda name, *a, **k: str(empty) if name == "scripts" else None)
    monkeypatch.setenv("PATH", str(empty))
    return empty


@pytest.fixture
def no_record(monkeypatch):
    """No installed distribution's RECORD names a headrace-mcp (whatever the test environment has installed)"""
    monkeypatch.setattr(cli_init, "_recorded_command", lambda name, windows: None)


@pytest.fixture
def nowhere(empty_scripts, no_record):
    """No headrace-mcp anywhere: the scripts directories, PATH and the RECORD of an installed distribution hold none"""
    return empty_scripts


def _init(monkeypatch, capsys, argv0, project):
    monkeypatch.setattr(sys, "argv", [argv0, "init", str(project)])
    code = main()
    return code, capsys.readouterr().out.splitlines()


def _config(lines):
    start = lines.index(CONFIG_LINE) + 1
    return json.loads("\n".join(lines[start:]))


def test_init_ends_with_the_command_beside_the_running_script_and_a_configuration(project, tmp_path, monkeypatch,
                                                                                    capsys, nowhere):
    """Mutant: init_project prints nothing after the next steps"""
    bin_dir = tmp_path / "venv" / "bin"
    headrace = _script(bin_dir, "headrace")
    mcp = _script(bin_dir, "headrace-mcp")
    code, lines = _init(monkeypatch, capsys, str(headrace), project)
    assert code == 0
    assert lines[:len(OLD_LINES)] == OLD_LINES
    assert lines[len(OLD_LINES)] == PATH_LINE + str(mcp)
    assert lines[len(OLD_LINES) + 1] == CONFIG_LINE
    assert _config(lines) == {"mcpServers": {"headrace": {"command": str(mcp),
                                                        "env": {"HEADRACE_PROJECT": str(project.resolve())}}}}


def test_the_command_beside_the_running_script_comes_first(tmp_path, monkeypatch):
    """Mutant: the interpreter's scripts directory is searched before the running script's directory"""
    beside = _script(tmp_path / "pipx-bin", "headrace-mcp")
    headrace = _script(tmp_path / "pipx-bin", "headrace")
    scripts = tmp_path / "scripts"
    _script(scripts, "headrace-mcp")
    _script(tmp_path / "on-path", "headrace-mcp")
    monkeypatch.setattr(sysconfig, "get_path", lambda name, *a, **k: str(scripts))
    monkeypatch.setenv("PATH", str(tmp_path / "on-path"))
    assert cli_init.labelled_mcp_command(str(headrace), windows=False) == (PATH_LINE, str(beside))


def _interpreter_scheme(monkeypatch, scripts, site):
    """The interpreter's default scheme: its scripts directory and its site-packages (purelib and platlib)"""
    paths = {"scripts": str(scripts), "purelib": str(site), "platlib": str(site)}
    monkeypatch.setattr(sysconfig, "get_path", lambda name, *a, **k: None if a or k else paths.get(name))


def test_the_interpreter_scripts_directory_comes_before_path(tmp_path, monkeypatch, no_record):
    """Run as `python -m headrace.cli` (argv[0] is no headrace script) with headrace imported from the interpreter's
    site-packages: the scripts directory of the interpreter, not a headrace-mcp beside cli.py. Mutants: PATH is asked
    before the scripts directory; the directory of any argv[0] with a directory part counts (M03 of the review)"""
    scripts = tmp_path / "scripts"
    expected = _script(scripts, "headrace-mcp")
    _script(tmp_path / "src" / "headrace", "headrace-mcp")
    _script(tmp_path / "on-path", "headrace-mcp")
    site = tmp_path / "venv" / "lib" / "site-packages"
    _interpreter_scheme(monkeypatch, scripts, site)
    monkeypatch.setattr(headrace, "__file__", str(site / "headrace" / "__init__.py"))
    monkeypatch.setenv("PATH", str(tmp_path / "on-path"))
    argv0 = str(tmp_path / "src" / "headrace" / "cli.py")
    assert cli_init.labelled_mcp_command(argv0, windows=False) == (PATH_LINE, str(expected))


def test_a_source_run_over_a_venv_of_another_headrace_does_not_take_its_command(tmp_path, monkeypatch, no_record):
    """Final check L1: a source checkout run as `python -m headrace.cli` with the interpreter of a venv that holds another
    Headrace: headrace is not imported from the venv's site-packages, so the venv's headrace-mcp is not this installation's;
    found on PATH, it is printed with the label of a command found there. Mutant: the interpreter's scripts directory
    counts wherever headrace is imported from"""
    scripts = tmp_path / "venv" / "bin"
    other = _script(scripts, "headrace-mcp")
    _interpreter_scheme(monkeypatch, scripts, tmp_path / "venv" / "lib" / "site-packages")
    monkeypatch.setattr(headrace, "__file__", str(tmp_path / "checkout" / "src" / "headrace" / "__init__.py"))
    monkeypatch.setenv("PATH", str(tmp_path / "empty-path"))
    argv0 = str(tmp_path / "checkout" / "src" / "headrace" / "cli.py")
    assert cli_init.labelled_mcp_command(argv0, windows=False) == (None, None)
    monkeypatch.setenv("PATH", str(scripts))
    assert cli_init.labelled_mcp_command(argv0, windows=False) == (ON_PATH_LINE, str(other))


def test_a_file_named_headrace_mcp_in_the_working_directory_is_not_taken_for_the_installation(tmp_path, monkeypatch,
                                                                                            nowhere):
    """argv[0] is "-c" or a bare name: only the directory of a running headrace script counts, never the working
    directory. Mutant: the directory of any argv[0] is searched"""
    work = tmp_path / "work"
    _script(work, "headrace-mcp")
    monkeypatch.chdir(work)
    assert cli_init.labelled_mcp_command("-c", windows=False) == (None, None)
    assert cli_init.labelled_mcp_command("headrace", windows=False) == (None, None)


@pytest.mark.parametrize("argv0", ["./run.py", os.path.join("tools", "cli.py")], ids=["dot-slash", "subdirectory"])
def test_the_directory_of_an_argv0_that_is_no_headrace_script_does_not_count(argv0, tmp_path, monkeypatch, nowhere):
    """`python ./run.py init .`, a script that calls headrace.cli.main, run from a directory that holds an executable
    named headrace-mcp: argv[0] has a directory part but is no headrace script, so its directory does not count (review R4,
    F18). Mutant M03: the basename check is dropped (`if os.path.dirname(argv0 or ""):`)"""
    work = tmp_path / "work"
    script = work / argv0
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("from headrace.cli import main\nmain()\n", encoding="utf-8")
    _script(script.parent, "headrace-mcp")
    monkeypatch.chdir(work)
    assert cli_init.labelled_mcp_command(argv0, windows=False) == (None, None)


def test_path_is_the_fallback(tmp_path, monkeypatch, nowhere):
    """Mutant: no shutil.which fallback"""
    expected = _script(tmp_path / "on-path", "headrace-mcp")
    monkeypatch.setenv("PATH", str(tmp_path / "on-path"))
    assert cli_init.labelled_mcp_command("-c", windows=False) == (ON_PATH_LINE, str(expected))


def test_empty_and_relative_path_entries_do_not_count(tmp_path, monkeypatch, nowhere):
    """An empty PATH entry (a leading, doubled or trailing separator) and "." name the working directory, and a relative
    entry a directory below it; PATH is read in order and only its absolute directories count. Mutant: the walk over
    PATH keeps the relative entries (`if place:` in place of `if os.path.isabs(place):`), as shutil.which did"""
    work = tmp_path / "work"
    _script(work, "headrace-mcp")
    _script(work / "bin", "headrace-mcp")
    monkeypatch.chdir(work)
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", "bin", str(nowhere)]))
    assert cli_init.labelled_mcp_command("-c", windows=False) == (None, None)
    expected = _script(tmp_path / "on-path", "headrace-mcp")
    monkeypatch.setenv("PATH", os.pathsep.join(["", "bin", str(nowhere), str(expected.parent)]))
    assert cli_init.labelled_mcp_command("-c", windows=False) == (ON_PATH_LINE, str(expected))


def test_on_windows_only_headrace_mcp_exe_in_an_absolute_path_entry_counts(tmp_path, monkeypatch, nowhere):
    """On Windows, shutil.which looks in the working directory before PATH (unless NoDefaultCurrentDirectoryInExePath is
    set) and tries every PATHEXT extension, so a headrace-mcp.exe or headrace-mcp.bat in the directory where init runs was
    printed as the installation's command. The Windows branch of shutil.which is simulated here (sys.platform, its
    _winapi answer, PATHEXT; Windows counts any existing file as executable). PATH is read in order, its empty and
    relative entries skipped, and only headrace-mcp.exe counts, as in the first two places. Mutants R1c: the PATH
    fallback is shutil.which(MCP_COMMAND) again; R1b: the PATH fallback looks for headrace-mcp without the .exe suffix"""
    work = tmp_path / "work"
    for name in ("headrace-mcp.exe", "headrace-mcp.bat", "headrace-mcp.cmd", "headrace-mcp"):
        _script(work, name)
    _script(work / "rel", "headrace-mcp.exe")
    batch_only = tmp_path / "batch-only"
    _script(batch_only, "headrace-mcp.bat")
    _script(batch_only, "headrace-mcp.cmd")
    installed = _script(tmp_path / "Python" / "Scripts", "headrace-mcp.exe")
    monkeypatch.chdir(work)
    monkeypatch.setenv("PATHEXT", os.pathsep.join([".exe", ".bat", ".cmd"]))   # split at os.pathsep, as on Windows
    entries = ["", ".", "rel", str(nowhere), str(batch_only)]
    argv0 = str(tmp_path / "Python" / "Lib" / "site-packages" / "headrace" / "cli.py")   # python -m headrace.cli
    with monkeypatch.context() as windows:
        windows.setattr(sys, "platform", "win32")
        windows.setattr(shutil, "_winapi", SimpleNamespace(NeedCurrentDirectoryForExePath=lambda cmd: True),
                        raising=False)
        windows.setenv("PATH", os.pathsep.join(entries))
        assert cli_init.labelled_mcp_command(argv0, windows=True) == (None, None)
        windows.setenv("PATH", os.pathsep.join(entries + [str(installed.parent)]))
        assert cli_init.labelled_mcp_command(argv0, windows=True) == (ON_PATH_LINE, str(installed))


def _mcp_lines(lines):
    """The lines init prints from the first MCP line on"""
    return lines[next(index for index, line in enumerate(lines) if "MCP server" in line):]


def test_init_skips_empty_dot_and_relative_path_entries(project, tmp_path, monkeypatch, capsys, nowhere):
    """Final check K3, through headrace init itself: with PATH ':.:bin:<absolute>' and a headrace-mcp in the working
    directory and in its bin/, init ends with the how-to line; a headrace-mcp in an absolute entry after them is printed
    with the label of a command found on PATH. Mutant R1c: the PATH fallback init runs is shutil.which(MCP_COMMAND)"""
    work = tmp_path / "work"
    _script(work, "headrace-mcp")
    _script(work / "bin", "headrace-mcp")
    monkeypatch.chdir(work)
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", "bin", str(nowhere)]))
    code, lines = _init(monkeypatch, capsys, "-c", project)
    assert code == 0 and lines == OLD_LINES + [HOW_TO_FIND]
    expected = _script(tmp_path / "on-path", "headrace-mcp")
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", "bin", str(expected.parent)]))
    _, lines = _init(monkeypatch, capsys, "-c", project)
    assert _mcp_lines(lines)[:2] == [ON_PATH_LINE + str(expected), CONFIG_LINE]


def test_init_on_windows_counts_only_headrace_mcp_exe_in_an_absolute_path_entry(project, tmp_path, monkeypatch, capsys,
                                                                             nowhere):
    """Final check K3, through the lines init prints (print_mcp_configuration, which init_project calls) with the
    Windows branch simulated as above: a headrace-mcp.exe, .bat, .cmd or suffix-less headrace-mcp in the working directory,
    a headrace-mcp.exe in a relative entry and a suffix-less headrace-mcp in an absolute entry give the how-to line; a
    headrace-mcp.exe in an absolute entry is printed with its label. Mutants R1c: the PATH fallback is
    shutil.which(MCP_COMMAND); R1b: the PATH fallback looks for headrace-mcp without the .exe suffix"""
    work = tmp_path / "work"
    for name in ("headrace-mcp.exe", "headrace-mcp.bat", "headrace-mcp.cmd", "headrace-mcp"):
        _script(work, name)
    _script(work / "rel", "headrace-mcp.exe")
    suffixless = _script(tmp_path / "suffixless", "headrace-mcp")
    installed = _script(tmp_path / "Python" / "Scripts", "headrace-mcp.exe")
    monkeypatch.chdir(work)
    monkeypatch.setenv("PATHEXT", os.pathsep.join([".exe", ".bat", ".cmd"]))
    monkeypatch.setattr(sys, "argv", [str(tmp_path / "Python" / "Lib" / "site-packages" / "headrace" / "cli.py"), "init",
                                      str(project)])
    entries = ["", ".", "rel", str(nowhere), str(suffixless.parent)]
    with monkeypatch.context() as windows:
        windows.setattr(sys, "platform", "win32")
        windows.setattr(shutil, "_winapi", SimpleNamespace(NeedCurrentDirectoryForExePath=lambda cmd: True),
                        raising=False)
        windows.setenv("PATH", os.pathsep.join(entries))
        cli_init.print_mcp_configuration(project)
        assert capsys.readouterr().out.splitlines() == [HOW_TO_FIND]
        windows.setenv("PATH", os.pathsep.join(entries + [str(installed.parent)]))
        cli_init.print_mcp_configuration(project)
        assert capsys.readouterr().out.splitlines()[:2] == [ON_PATH_LINE + str(installed), CONFIG_LINE]


def test_windows_looks_for_the_exe_beside_the_running_script(tmp_path, monkeypatch, nowhere):
    """Mutant: the .exe suffix is not added on Windows"""
    scripts = tmp_path / "venv" / "Scripts"
    _script(scripts, "headrace-mcp")   # a POSIX script of the same name does not count on Windows
    expected = _script(scripts, "headrace-mcp.exe")
    headrace = _script(scripts, "headrace.exe")
    assert cli_init.labelled_mcp_command(str(headrace), windows=True) == (PATH_LINE, str(expected))


@pytest.mark.parametrize("script", ["HEADRACE.EXE", "headrace-script.py"], ids=["upper-case-exe", "legacy-script"])
def test_windows_names_of_the_running_script_find_the_exe_beside_it(script, tmp_path, monkeypatch, nowhere):
    """Final check L8: on Windows the running script can be HEADRACE.EXE (the file system ignores case) or the legacy
    headrace-script.py beside its launcher; both name the directory that holds headrace-mcp.exe. Mutants: argv[0]'s
    basename compared without .lower(); 'headrace-script.py' left out of HEADRACE_SCRIPT_NAMES"""
    scripts = tmp_path / "venv" / "Scripts"
    expected = _script(scripts, "headrace-mcp.exe")
    argv0 = _script(scripts, script)
    assert cli_init.labelled_mcp_command(str(argv0), windows=True) == (PATH_LINE, str(expected))


@pytest.mark.skipif(sys.platform == "win32", reason="the executable bit is a POSIX notion")
def test_a_file_that_is_not_executable_is_not_the_command(tmp_path, monkeypatch, nowhere):
    """Mutant: any file named headrace-mcp counts"""
    bin_dir = tmp_path / "venv" / "bin"
    headrace = _script(bin_dir, "headrace")
    (bin_dir / "headrace-mcp").write_text("not a script\n", encoding="utf-8")
    os.chmod(bin_dir / "headrace-mcp", 0o644)
    assert cli_init.labelled_mcp_command(str(headrace), windows=False) == (None, None)


def _distribution(site, version="0.1.1"):
    """An installed headrace distribution in the directory site: its dist-info, whose RECORD lists headrace/__init__.py and
    the headrace-mcp script three directories up, in bin (as pip writes it for a user or prefix install)"""
    dist_info = site / f"headrace-{version}.dist-info"
    dist_info.mkdir(parents=True)
    (dist_info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: headrace\nVersion: {version}\n",
                                        encoding="utf-8")
    (dist_info / "RECORD").write_text(f"headrace/__init__.py,,\n../../../bin/headrace-mcp,,\n"
                                      f"headrace-{version}.dist-info/RECORD,,\n", encoding="utf-8")
    return site.parent.parent.parent / "bin"


def test_the_record_of_the_running_distribution_names_its_command(tmp_path, monkeypatch, empty_scripts):
    """pip install --user, run as `python -m headrace.cli`: its headrace-mcp is in the user scheme's bin directory, neither
    beside argv[0] nor in the interpreter's scripts directory, and the RECORD of the running distribution lists it; it
    comes before the interpreter's scripts directory. Mutants: the RECORD is not read; it is read after the
    interpreter's scripts directory"""
    site = tmp_path / "userbase" / "lib" / "python" / "site-packages"
    expected = _script(_distribution(site), "headrace-mcp")
    monkeypatch.syspath_prepend(str(site))
    monkeypatch.setattr(headrace, "__file__", str(site / "headrace" / "__init__.py"))
    assert cli_init.labelled_mcp_command("-c", windows=False) == (PATH_LINE, str(expected))
    _script(empty_scripts, "headrace-mcp")
    assert cli_init.labelled_mcp_command("-c", windows=False) == (PATH_LINE, str(expected))


def test_the_record_of_another_installation_does_not_count(tmp_path, monkeypatch, empty_scripts):
    """A headrace distribution on sys.path whose headrace/__init__.py is not the running headrace (a source checkout run
    beside an installed release) names another installation's command. Mutant: the RECORD of any headrace distribution
    counts"""
    site = tmp_path / "other" / "lib" / "python" / "site-packages"
    _script(_distribution(site), "headrace-mcp")
    monkeypatch.syspath_prepend(str(site))
    monkeypatch.setattr(headrace, "__file__", str(tmp_path / "checkout" / "src" / "headrace" / "__init__.py"))
    assert cli_init.labelled_mcp_command("-c", windows=False) == (None, None)


def test_a_user_install_finds_its_command_in_the_user_scheme_scripts_directory(tmp_path, monkeypatch, nowhere):
    """When headrace is imported from the user scheme's site-packages (pip install --user), that scheme's scripts
    directory counts as well; for a headrace imported from anywhere else it does not, so the user install of another
    Headrace is not taken for this one. Mutants: the user scheme's scripts directory is not searched; it is searched
    wherever headrace was imported from"""
    user = tmp_path / "userbase"
    site = user / "lib" / "python" / "site-packages"
    expected = _script(user / "bin", "headrace-mcp")
    paths = {("scripts", "test_user"): user / "bin", ("purelib", "test_user"): site, ("platlib", "test_user"): site}
    monkeypatch.setattr(sysconfig, "get_preferred_scheme", lambda key: "test_user")
    monkeypatch.setattr(sysconfig, "get_path", lambda name, scheme=None, *a, **k: str(paths.get((name, scheme),
                                                                                                 nowhere)))
    monkeypatch.setattr(headrace, "__file__", str(site / "headrace" / "__init__.py"))
    assert cli_init.labelled_mcp_command("-c", windows=False) == (PATH_LINE, str(expected))
    monkeypatch.setattr(headrace, "__file__", str(tmp_path / "checkout" / "src" / "headrace" / "__init__.py"))
    assert cli_init.labelled_mcp_command("-c", windows=False) == (None, None)


def test_a_command_found_only_on_path_is_printed_with_its_own_label(project, tmp_path, monkeypatch, capsys, nowhere):
    """The installation's places hold no headrace-mcp, and PATH holds one that may be another installation's or another
    program: it is printed after its own label, and the configuration names it. Mutant: it is printed after the label of
    the installation's own command, PATH_LINE"""
    foreign = _script(tmp_path / "otherbin", "headrace-mcp")
    monkeypatch.setenv("PATH", str(foreign.parent))
    code, lines = _init(monkeypatch, capsys, "-c", project)
    assert code == 0
    assert lines[len(OLD_LINES):len(OLD_LINES) + 2] == [ON_PATH_LINE + str(foreign), CONFIG_LINE]
    assert _config(lines)["mcpServers"]["headrace"]["command"] == str(foreign)


def test_find_mcp_command_gives_the_command_of_the_lookup_init_prints(tmp_path, monkeypatch, nowhere):
    """Final check K3: find_mcp_command (API.md) is the command of labelled_mcp_command, the one lookup whose label and
    command init prints. Mutant: find_mcp_command looks up the installation's command alone"""
    expected = _script(tmp_path / "on-path", "headrace-mcp")
    monkeypatch.setenv("PATH", str(expected.parent))
    assert cli_init.find_mcp_command("-c", windows=False) == str(expected)
    assert cli_init.labelled_mcp_command("-c", windows=False) == (ON_PATH_LINE, str(expected))


def test_the_readme_and_the_api_reference_quote_the_label_of_a_command_found_on_path():
    """The GUIDE's MCP section and API.md quote the label of a command found only on PATH (review R2). Mutant: the
    GUIDE says the command is printed after its own label without quoting it"""
    with open(os.path.join(ROOT, "docs/GUIDE.md"), encoding="utf-8") as f:
        readme = f.read()
    with open(os.path.join(ROOT, "docs", "API.md"), encoding="utf-8") as f:
        api = f.read()
    section = readme[readme.index("\n## MCP server and AI agents\n"):readme.index("\n## CLI and Git hooks\n")]
    label = "`" + ON_PATH_LINE.rstrip() + "`"
    assert label in section and label in api



def test_the_api_reference_and_the_changelog_name_the_one_lookup(nowhere):
    """Last T2: API.md says that labelled_mcp_command() in headrace.cli_init returns the label and the command as a pair,
    (None, None) when it finds none, and the CHANGELOG's [Unreleased] section names it; the function is there and
    gives that pair when no headrace-mcp is found. Mutants: API.md's sentence on labelled_mcp_command() removed; the
    CHANGELOG's sentence on it removed"""
    with open(os.path.join(ROOT, "docs", "API.md"), encoding="utf-8") as f:
        api = f.read()
    unreleased = _changelog.since("internal 0.1.1")
    assert "(`print_mcp_configuration(root)` in `headrace.cli_init`, which prints the label and the command that " \
           "`labelled_mcp_command()` there returns as a pair, `(None, None)` when it finds none;" in api
    assert "The Python API gives the label and the command init prints as one pair, `labelled_mcp_command()` in " \
           "`headrace.cli_init`." in unreleased
    assert cli_init.labelled_mcp_command("-c", windows=False) == (None, None)

@pytest.mark.parametrize("path_arg", [".", os.path.join("src", "..")], ids=["dot", "src-dot-dot"])
def test_a_relative_project_path_is_written_as_the_absolute_path(path_arg, project, tmp_path, monkeypatch, capsys,
                                                                 nowhere):
    """`headrace init .` in the project root, the GUIDE's form: HEADRACE_PROJECT is the project's absolute path, since
    the client starts the server in a working directory of its own (review R4, F17). Mutant M08: the configuration
    writes str(root), "." here"""
    bin_dir = tmp_path / "venv" / "bin"
    headrace = _script(bin_dir, "headrace")
    _script(bin_dir, "headrace-mcp")
    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", [str(headrace), "init", path_arg])
    assert main() == 0
    config = _config(capsys.readouterr().out.splitlines())
    assert config["mcpServers"]["headrace"]["env"]["HEADRACE_PROJECT"] == str(project.resolve())


def test_the_readme_and_the_api_reference_say_what_init_prints_when_it_finds_no_command():
    """Mutant: both say only that init ends with the path and the configuration (the text at 992f53e4; review R9,
    F9, F16)"""
    with open(os.path.join(ROOT, "docs/GUIDE.md"), encoding="utf-8") as f:
        readme = f.read()
    with open(os.path.join(ROOT, "docs", "API.md"), encoding="utf-8") as f:
        api = f.read()
    section = readme[readme.index("\n## MCP server and AI agents\n"):readme.index("\n## CLI and Git hooks\n")]
    assert "When it finds no `headrace-mcp`, `headrace init` ends with one line on how to find it instead" in section
    init = api[api.index("`init_project(root, force=False, template=None, enforcement=True, layers_from=\"auto\", "
                         "single_file=False, schema=False, proposals=True)`"):]
    assert "when it finds no `headrace-mcp`, it prints one line on how to find it instead" in init.split("\n", 1)[0]


def test_without_a_command_init_says_how_to_find_it_in_one_line(project, tmp_path, monkeypatch, capsys, nowhere):
    """Mutant: the JSON configuration is printed with an empty command"""
    code, lines = _init(monkeypatch, capsys, str(tmp_path / "elsewhere" / "headrace"), project)
    assert code == 0
    assert lines == OLD_LINES + [HOW_TO_FIND]


def test_a_failing_init_prints_no_mcp_lines(project, tmp_path, monkeypatch, capsys, nowhere):
    (project / ".headrace").write_text("not a directory", encoding="utf-8")
    code, lines = _init(monkeypatch, capsys, "headrace", project)
    assert code == 1 and not [line for line in lines if "MCP" in line]


def test_the_mcp_lines_follow_the_message_style(project, tmp_path, monkeypatch, capsys, nowhere):
    """The lines before the JSON block follow init's message style (lower case first, no full stop, ASCII)"""
    bin_dir = tmp_path / "venv" / "bin"
    headrace = _script(bin_dir, "headrace")
    _script(bin_dir, "headrace-mcp")
    for argv0, path in ((str(headrace), str(nowhere)), ("-c", str(nowhere)), ("-c", str(bin_dir))):
        monkeypatch.setenv("PATH", path)
        _, lines = _init(monkeypatch, capsys, argv0, project)
        for line in lines[len(OLD_LINES):]:
            if line == "{":
                break
            assert line[0].islower() and not line.endswith(".") and line.isascii(), line


def test_the_readme_layout_says_that_cli_init_prints_the_mcp_configuration():
    """Final check L7: the GUIDE's project layout says that cli_init.py also finds headrace-mcp and prints the MCP
    configuration. Mutant: the comment names init and init --template alone, as before"""
    with open(os.path.join(ROOT, "docs/GUIDE.md"), encoding="utf-8") as f:
        readme = f.read()
    assert "│   ├── cli_init.py            # init and init --template, and the headrace-mcp path and MCP configuration " \
           "init prints\n" in readme
