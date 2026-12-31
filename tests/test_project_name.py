"""The project is named Headrace: the distribution and import names, commands, MCP server name, environment
variable prefix and configuration directory all use the name, and the names the project had before no longer appear
in the repository. The company that makes it is Headrace AB: its former name, and the address under that name, no
longer appear in the repository either."""
import gzip
import io
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

import _changelog

ROOT = Path(__file__).resolve().parents[1]

# Spellings of the names the project had before (each split into pieces and joined, so this file does not match
# itself). The search ignores case, so one spelling of a name stands for its capitalised and upper-case forms too.
FIRST_NAME = "".join(("light", "-arch", "-guard"))
SECOND_NAME = "".join(("Loo", "mex"))
OLD_NAMES = tuple("".join(parts) for parts in (
    ("light", "-arch", "-guard"), ("light", "_arch", "_guard"), ("LIGHT", "_ARCH", "_GUARD"), ("LIGHT", "-ARCH", "-GUARD"),
    ("Light", "Arch", "Guard"), ("LIGHT", "_ARCH", "_AUTO_SENSING"), (".", "arch", "-guard"), ("arch", "_guard"),
    ("ARCH", "_GUARD"), ("loo", "mex"),
))
# The name the company had before (Headrace AB since 2026-12-20), written the same way: its contact address under that
# name holds it, and so does every spelling of the name, whatever its case
COMPANY_NAME = "".join(("Me", "mex"))
OLD_COMPANY_NAMES = tuple("".join(parts) for parts in (("me", "mex"),))
# Every name the search of the tracked files looks for
SEARCHED = OLD_NAMES + OLD_COMPANY_NAMES
# The CHANGELOG entries announcing a rename may mention the old names: the project's (the first) and the company's
CHANGELOGS = {"docs/CHANGELOG.md"}
RENAME_NOTES = ("- **Rename**:", "- **Company**:")
# What the search of the tracked files reads besides text: the text a gzip file packs. A file of another packed form
# is a hit in itself: the search does not read inside it, and a file it cannot read is not passed in silence.
GZIP = b"\x1f\x8b"
# An old name written the way this file writes it, in pieces side by side ("Loo" + "mex", ("loo", "mex"), and the
# company's former name likewise): any other tracked file that does so is a hit, so that the spelling of this file
# cannot be copied unseen
PIECES = re.compile("|".join(name[:cut] + r"""["'\s,+()]{1,12}""" + name[cut:]
                             for name, cut in ((SECOND_NAME, 3), (COMPANY_NAME, 2))), re.I)
THIS_FILE = "tests/test_project_name.py"


def _letter_by_letter(name: str) -> "re.Pattern":
    """name written letter by letter as a pattern that matches it in any case ([xX][yY]...), in either order"""
    return re.compile("".join(rf"\[(?:{c.lower()}{c.upper()}|{c.upper()}{c.lower()})\]" if c.isalpha()
                              else r"\\?" + re.escape(c) for c in name))


# An old name written letter by letter as a pattern of any case, as a generator of patterns writes a name into a
# schema or a regular expression: a committed copy of such an output holds the old name though no line spells it
# (schemas/rules.schema.v1.json did, in the name a second opinion may not take: found by the whole suite, 2026-12-09)
ANY_CASE = tuple(_letter_by_letter(old) for old in SEARCHED)
PACKED_UNREAD = {b"PK\x03\x04": "a zip archive", b"PK\x05\x06": "a zip archive", b"BZh": "a bzip2 file",
                 b"\xfd7zXZ\x00": "an xz file", b"\x28\xb5\x2f\xfd": "a zstd file"}


def _source_env(*, without=("HEADRACE_",)):
    """The environment of a subprocess that runs the package from src: the subprocess does not see pytest's
    pythonpath setting, and headrace is not installed in the fresh environments of the test matrix."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(tuple(without))}
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT / "src"), env.get("PYTHONPATH")]))
    return env


def test_rename_notes_name_the_old_names_plainly():
    """Each rename note says what the project was called, without calling it an internal name; the newest note
    stands first in the file."""
    text = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    notes = [line for line in text.splitlines() if line.startswith(RENAME_NOTES[0])]
    assert len(notes) == 2, notes
    newest, oldest = notes
    assert newest.startswith(f"{RENAME_NOTES[0]} the project has been renamed from {SECOND_NAME} to Headrace, "), newest
    assert oldest.startswith(f"{RENAME_NOTES[0]} the project has been renamed from {FIRST_NAME} to {SECOND_NAME}, "), oldest
    for note in notes:
        assert "the old names are no longer recognized" in note, note
        assert "internal name" not in note


def test_the_company_note_names_the_company_and_its_address():
    """One note of the CHANGELOG's [Unreleased] section, under Changed, says that the company is now Headrace AB,
    what it was called before, and its contact address."""
    text = _changelog.text()
    changed = _changelog.subsection("0.1.0", "Changed")
    notes = [line for line in text.splitlines() if line.startswith(RENAME_NOTES[1])]
    assert len(notes) == 1, notes
    note = notes[0]
    assert note in changed.splitlines(), note
    assert note.startswith(f"{RENAME_NOTES[1]} the company that makes Headrace has been renamed from {COMPANY_NAME} AB "
                           "to Headrace AB"), note
    assert "info@headrace.ai" in note, note


def test_import_name_and_main_class():
    import headrace
    assert headrace.__version__
    assert headrace.Headrace.__name__ == "Headrace"


def test_distribution_name_and_commands():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^name = "headrace"$', text, re.M), "the distribution name should be headrace"
    assert re.search(r'^headrace = "headrace\.cli:main"$', text, re.M), "the command-line entry point should be headrace"
    assert re.search(r'^headrace-mcp = "headrace\.mcp_server:main"$', text, re.M), "the MCP server entry point should be headrace-mcp"


def test_module_runs_by_its_name(tmp_path):
    r = subprocess.run([sys.executable, "-m", "headrace", "--version"], env=_source_env(), capture_output=True,
                       text=True, timeout=60, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert r.stdout.startswith("headrace "), r.stdout


def test_mcp_server_name(capsys):
    from headrace.mcp_server import handle_request
    handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                    "params": {"protocolVersion": "2024-11-05"}}, None, {})
    data = json.loads(capsys.readouterr().out.strip())
    assert data["result"]["serverInfo"]["name"] == "headrace"


def test_config_dir_name():
    from headrace import enforcement, sync
    assert enforcement.GUARD_DIR_NAME == ".headrace"
    assert sync.EXPORT_GRAPH_JSON == Path(".headrace") / "graph.json"


def test_names_written_where_another_program_reads_them():
    """The names Headrace writes where another program or a later run reads them: the generator of an exported
    graph.json, the directory of the local cache keys, the command an MCP client starts, the hook of the pre-commit
    framework."""
    from headrace import cache_keys, cli_init, graph_json
    assert graph_json.HEADRACE_GENERATOR == "headrace"
    assert cache_keys._KEY_DIR_NAME == "headrace"
    assert cli_init.MCP_COMMAND == "headrace-mcp"
    hooks = (ROOT / ".pre-commit-hooks.yaml").read_text(encoding="utf-8")
    assert re.search(r"^- id: headrace$", hooks, re.M), hooks
    assert re.search(r"^  entry: headrace pre-commit --staged$", hooks, re.M), hooks


def test_project_env_var(tmp_path):
    env = _source_env()
    env["HEADRACE_PROJECT"] = str(tmp_path / "missing")
    r = subprocess.run([sys.executable, "-m", "headrace.mcp_server"], env=env, input="", capture_output=True,
                       text=True, timeout=60, cwd=tmp_path)
    assert r.returncode == 2, r.stderr
    assert "HEADRACE_PROJECT" in r.stderr


def test_a_rules_file_in_the_directory_of_an_old_name_is_not_read(tmp_path):
    """A rules file in the configuration directory of an old name is not read: the file is checked under the
    built-in default rules."""
    old_dir = tmp_path / ("." + SECOND_NAME.lower())
    old_dir.mkdir()
    (old_dir / "rules.yaml").write_text("size:\n  max_file_lines: 1\n", encoding="utf-8")
    (tmp_path / "a.py").write_text("x = 1\ny = 2\nz = 3\n", encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "headrace", "check", "a.py", "--format", "json"],
                       env=_source_env(without=("HEADRACE_", SECOND_NAME.upper() + "_")), capture_output=True,
                       text=True, timeout=120, cwd=tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    violations = json.loads(r.stdout)["violations"]
    assert violations, r.stdout
    assert {v["rule_source"] for v in violations} == {"built-in defaults"}, r.stdout
    assert "size.max_file_lines" not in {v["rule_id"] for v in violations}, r.stdout


def test_a_variable_of_an_old_prefix_is_not_read(tmp_path):
    """The MCP server does not take the project from a variable of an old prefix: with that variable naming a
    directory that does not exist, the server starts in its own directory and ends when its input ends (the variable
    of the name in use, set so, ends it with status 2: test_project_env_var)."""
    env = _source_env(without=("HEADRACE_", SECOND_NAME.upper() + "_"))
    env[SECOND_NAME.upper() + "_PROJECT"] = str(tmp_path / "missing")
    r = subprocess.run([sys.executable, "-m", "headrace.mcp_server"], env=env, input="", capture_output=True,
                       text=True, timeout=60, cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert str(tmp_path / "missing") not in r.stderr, r.stderr


def test_a_rules_file_named_by_a_variable_of_an_old_prefix_is_not_read(tmp_path):
    """The MCP server does not take the rules file from a variable of an old prefix: with that variable naming a
    rules file, the server's instructions are those of a project with no rules file (the variable of the name in
    use, set so, makes them name the file)."""
    rules = tmp_path / "shared.yaml"
    rules.write_text("size:\n  max_file_lines: 7\n", encoding="utf-8")
    project = tmp_path / "project"
    project.mkdir()
    request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                          "params": {"protocolVersion": "2024-11-05", "capabilities": {}}}) + "\n"

    def instructions(variable):
        env = _source_env(without=("HEADRACE_", SECOND_NAME.upper() + "_"))
        env.update({variable: str(rules), "HEADRACE_PROJECT": str(project), "HEADRACE_KEY_DIR": str(tmp_path / "keys")})
        r = subprocess.run([sys.executable, "-m", "headrace.mcp_server"], env=env, input=request, capture_output=True,
                           text=True, timeout=120, cwd=project)
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout.splitlines()[0])["result"]["instructions"]

    assert "no rules file was found" in instructions(SECOND_NAME.upper() + "_CONFIG")
    assert "7 lines per file" in instructions("HEADRACE_CONFIG")


def test_a_key_directory_named_by_a_variable_of_an_old_prefix_is_not_used(tmp_path, monkeypatch):
    """The directory of the local cache keys is not taken from a variable of an old prefix (the variable of the name
    in use, set so, is the directory)."""
    from headrace import cache_keys
    monkeypatch.delenv("HEADRACE_KEY_DIR", raising=False)
    monkeypatch.setenv(SECOND_NAME.upper() + "_KEY_DIR", str(tmp_path / "old"))
    assert cache_keys.cache_key_dir() != tmp_path / "old"
    monkeypatch.setenv("HEADRACE_KEY_DIR", str(tmp_path / "new"))
    assert cache_keys.cache_key_dir() == tmp_path / "new"


def test_a_baseline_written_under_an_old_name_is_not_read():
    """A baseline file that holds its records under the key of an old name is not a baseline of this tool."""
    from headrace.baseline_file import BaselineError, parse_baseline
    document = {SECOND_NAME.lower() + "_baseline": 4, "created": "2026-12-01", "findings": [], "thresholds": {}}
    with pytest.raises(BaselineError, match="not a Headrace baseline"):
        parse_baseline(json.dumps(document).encode("utf-8"))


def test_a_hook_installed_under_an_old_name_is_an_ordinary_hook(tmp_path):
    """A hook whose marker line says an old name is not this tool's: it is backed up and restored as a user hook."""
    from headrace.hooks import HOOK_MARKER, GitHooks
    ours, old = tmp_path / "ours", tmp_path / "old"
    ours.write_text(f"#!/bin/sh\n{HOOK_MARKER}\nexit 0\n", encoding="utf-8")
    old.write_text(f"#!/bin/sh\n{HOOK_MARKER.replace('headrace', SECOND_NAME.lower())}\nexit 0\n", encoding="utf-8")
    assert HOOK_MARKER.startswith("# headrace managed hook v")
    assert GitHooks._is_ours(ours) and not GitHooks._is_ours(old)


def _repository(root, monkeypatch):
    empty = root.parent / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    root.mkdir()
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    hooks = root / ".git" / "hooks"
    hooks.mkdir(exist_ok=True)
    return hooks


def test_install_keeps_a_hook_of_an_old_name_and_uninstall_puts_it_back(tmp_path, monkeypatch):
    """By its behaviour: `hooks install` does not delete a hook whose marker says an old name; it keeps it as it
    keeps any hook of the user, and `hooks uninstall` puts it back as it was. So a project that did not uninstall
    the old tool's hooks first has them again after `hooks uninstall` (the rename note says what to do)."""
    from headrace.hooks import BACKUP_SUFFIX, HOOK_MARKER, GitHooks
    hooks_dir = _repository(tmp_path / "repo", monkeypatch)
    old_hook = f"#!/bin/sh\n{HOOK_MARKER.replace('headrace', SECOND_NAME.lower())}\nexit 0\n"
    (hooks_dir / "pre-commit").write_text(old_hook, encoding="utf-8")
    hooks = GitHooks(str(tmp_path / "repo"))
    assert hooks.status()["installed"] == []
    hooks.install(["pre-commit"])
    kept = hooks_dir / ("pre-commit" + BACKUP_SUFFIX)
    assert kept.is_file(), "the hook of the old name was not kept beside the new one"
    assert kept.read_text(encoding="utf-8") == old_hook
    assert GitHooks._is_ours(hooks_dir / "pre-commit")
    hooks.uninstall(["pre-commit"])
    assert (hooks_dir / "pre-commit").is_file() and not kept.exists(), "the hook of the old name was not put back"
    assert (hooks_dir / "pre-commit").read_text(encoding="utf-8") == old_hook


def test_a_backup_of_an_old_suffix_is_not_restored(tmp_path, monkeypatch):
    """A file `<hook name>` with the backup suffix of an old name (the user's own hook, set aside by the old tool) is
    not this tool's backup: `hooks uninstall` leaves it where it is and puts no hook back from it."""
    from headrace.hooks import BACKUP_SUFFIX, GitHooks
    hooks_dir = _repository(tmp_path / "repo", monkeypatch)
    old_backup = hooks_dir / ("pre-commit" + BACKUP_SUFFIX.replace("headrace", SECOND_NAME.lower()))
    old_backup.write_text("#!/bin/sh\necho mine\n", encoding="utf-8")
    hooks = GitHooks(str(tmp_path / "repo"))
    hooks.install(["pre-commit"])
    hooks.uninstall(["pre-commit"])
    assert not (hooks_dir / "pre-commit").exists()
    assert old_backup.read_text(encoding="utf-8") == "#!/bin/sh\necho mine\n"


def test_a_graph_exported_under_an_old_name_is_another_tool_s():
    """A graph.json whose generator is an old name is read as another tool's file: its cycles marks are not
    honoured, and the note says so."""
    from headrace import graph_validate
    data = {"graph": {"generator": SECOND_NAME.lower()}, "links": [{graph_validate.MARK_KEY: True}]}
    assert graph_validate._notes(data) == [graph_validate.MARK_NOTE.format(generator=SECOND_NAME.lower())]
    data["graph"]["generator"] = "headrace"
    assert graph_validate._notes(data) == []


def _old_names_in(rel: str, data: bytes) -> list:
    """Where one tracked file says an old name, whatever its case: in its path; in a line of its text (the rename
    notes of the CHANGELOG excepted), written whole, in pieces side by side (this file excepted, which writes it
    so) or letter by letter as a pattern of any case; and, for a file that is not text, in its bytes as they are (UTF-8 or UTF-16) and in the text a gzip file
    packs. A file of a packed form the search does not read is a hit in itself.

    What the search does not see, stated so that it is found by reading: a name inside a stream packed within
    another format (an image, a PDF); a name encoded (base64, an escape such as \\u006c); a digest of a text that
    holds the name (tests/conformance/second_opinion_base.json holds such digests: tests/test_second_opinion_no_command.py
    compares each with the program's output); a name put together at run time from parts that do not stand side by
    side."""
    olds = tuple(old.lower() for old in SEARCHED)
    hits = [f"{rel} (path)"] if any(old in rel.lower() for old in olds) else []
    unread = next((what for magic, what in PACKED_UNREAD.items() if data.startswith(magic)), None)
    if unread:
        return hits + [f"{rel} ({unread}: the search does not read inside it)"]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        parts = [("its bytes", data)] + ([("the text it packs", gzip.decompress(data))] if data.startswith(GZIP) else [])
        for label, blob in parts:
            low = blob.lower()   # bytes.lower() lowers the ASCII letters, in UTF-8 and in UTF-16 alike
            if any(old.encode(coding) in low for old in olds for coding in ("utf-8", "utf-16-le", "utf-16-be")):
                hits.append(f"{rel} ({label})")
        return hits
    for n, line in enumerate(text.splitlines(), 1):
        if rel in CHANGELOGS and line.startswith(RENAME_NOTES):
            continue
        if any(old in line.lower() for old in olds):   # case-insensitive: upper-case spellings of the old directory name count too
            hits.append(f"{rel}:{n}: {line.strip()[:100]}")
        elif rel != THIS_FILE and PIECES.search(line):
            hits.append(f"{rel}:{n}: (in pieces) {line.strip()[:100]}")
        elif any(spelling.search(line) for spelling in ANY_CASE):
            hits.append(f"{rel}:{n}: (letter by letter, in any case) {line.strip()[:100]}")
    return hits


def test_no_old_names_in_tracked_files():
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, check=True).stdout
    hits = []
    for rel in filter(None, out.decode("utf-8").split("\0")):
        path = ROOT / rel
        try:
            data = os.readlink(path).encode("utf-8") if path.is_symlink() else path.read_bytes()
        except OSError:
            data = b""   # not a file on this tree: its path is searched still
        hits += _old_names_in(rel, data)
    assert not hits, f"{len(hits)} occurrence(s) of the old names remain, for example:\n" + "\n".join(hits[:20])


def test_the_search_for_old_names_reads_what_is_not_text():
    """The search of the tracked files finds an old name where reading a file as text would pass over it: in the
    text a gzip file packs (the records of the conformance grids are such files), in the name its header keeps, in
    the bytes of a binary file in either case and in UTF-16, in a pattern that spells it letter by letter in any
    case (a committed schema); and a packed file it does not read is a hit itself.
    The same file under the name in use is no hit, and a rename note is one only outside the CHANGELOG."""
    old = SECOND_NAME.lower()
    assert _old_names_in("t/record.json.gz", gzip.compress(f"run {old} check\n".encode("utf-8"), mtime=0)) == [
        "t/record.json.gz (the text it packs)"]
    assert _old_names_in("t/record.json.gz", gzip.compress(b"run headrace check\n", mtime=0)) == []
    named = io.BytesIO()
    with gzip.GzipFile(filename=f"{old}.json", fileobj=named, mode="wb", mtime=0) as handle:
        handle.write(b"{}")
    assert _old_names_in("t/b.gz", named.getvalue()) == ["t/b.gz (its bytes)"]
    assert _old_names_in("t/b.bin", b"\0\xff" + SECOND_NAME.upper().encode("utf-8")) == ["t/b.bin (its bytes)"]
    assert _old_names_in("t/b.bin", SECOND_NAME.encode("utf-16")) == ["t/b.bin (its bytes)"]
    assert _old_names_in("t/b.bin", b"\0\xffheadrace") == []
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as handle:
        handle.writestr("a.txt", "run headrace check\n" * 40)
    assert _old_names_in("t/b.zip", archive.getvalue()) == ["t/b.zip (a zip archive: the search does not read inside it)"]
    assert _old_names_in(f"src/{old}/x.py", b"x = 1\n") == [f"src/{old}/x.py (path)"]
    assert _old_names_in("docs/x.md", f"one\nThe {SECOND_NAME} check\n".encode("utf-8")) == [
        f"docs/x.md:2: The {SECOND_NAME} check"]
    note = f"{RENAME_NOTES[0]} the project has been renamed from {SECOND_NAME} to Headrace\n".encode("utf-8")
    assert _old_names_in("docs/CHANGELOG.md", note) == []
    assert len(_old_names_in("README.md", note)) == 1
    first, rest = SECOND_NAME[:3], SECOND_NAME[3:]
    for pieces in (f'NAME = "{first}" + "{rest}"', f"NAME = ''.join(('{first.lower()}', '{rest}'))",
                   f'old = "." + "{first.lower()}" + "{rest}_baseline"'):
        assert _old_names_in("src/headrace/x.py", pieces.encode("utf-8")) == [f"src/headrace/x.py:1: (in pieces) {pieces}"]
        assert _old_names_in(THIS_FILE, pieces.encode("utf-8")) == []
    company = f"{COMPANY_NAME} AB"
    address = f"info@{COMPANY_NAME.lower()}.nu"
    assert _old_names_in("NOTICE", f"Copyright 2026 {company}\n".encode("utf-8")) == [f"NOTICE:1: Copyright 2026 {company}"]
    assert _old_names_in("t/x.py", f'AT = "{address}"\n'.encode("utf-8")) == [f't/x.py:1: AT = "{address}"']
    assert _old_names_in(f"docs/assets/{COMPANY_NAME.lower()}-logo.svg", b"<svg/>") == [
        f"docs/assets/{COMPANY_NAME.lower()}-logo.svg (path)"]
    split = f"HOLDER = '{COMPANY_NAME[:2]}' + '{COMPANY_NAME[2:]} AB'"
    assert _old_names_in("t/x.py", split.encode("utf-8")) == [f"t/x.py:1: (in pieces) {split}"]
    assert _old_names_in(THIS_FILE, split.encode("utf-8")) == []
    company_note = f"{RENAME_NOTES[1]} renamed from {company} to Headrace AB\n".encode("utf-8")
    assert _old_names_in("docs/CHANGELOG.md", company_note) == []
    assert len(_old_names_in("README.md", company_note)) == 1
    assert _old_names_in("NOTICE", b"Copyright 2026 Headrace AB\ninfo@headrace.ai\n") == []
    assert _old_names_in("src/headrace/x.py", b'bloom = "x"; examples = 1\n') == []
    classes = "".join(f"[{char.lower()}{char.upper()}]" for char in SECOND_NAME)
    pattern = f'"pattern": "^(?!(?:{classes})$)[A-Za-z0-9._-]{{1,40}}$"'
    assert _old_names_in("schemas/x.json", pattern.encode("utf-8")) == [
        f"schemas/x.json:1: (letter by letter, in any case) {pattern}"]
    in_use = pattern.replace(classes, "".join(f"[{char.lower()}{char.upper()}]" for char in "headrace"))
    assert in_use != pattern and _old_names_in("schemas/x.json", in_use.encode("utf-8")) == []
