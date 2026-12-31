"""A command whose reader closes standard output early ends quietly (the designer's 13 and 14, row 2, of 2026-12-10:
"A command's output that is read by `head` must end quietly"): no line on standard error, exit status 141 (128 +
SIGPIPE), one handling for every command in headrace.cli.main. A broken pipe that is not standard output's is still
the internal error, and a reader that reads everything gets the whole output.

Each case is a real pipe: the test closes its end after the first bytes of an output larger than a pipe's buffer, or
before the command writes at all for a short output. Every subprocess call has a timeout, which only keeps a broken
run from hanging; no verdict rests on a clock."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
TIMEOUT = 120  # seconds: a run that hangs fails here instead of holding the suite; not a measure of time

# A command whose BrokenPipeError comes from a pipe of its own (to a child whose reader is gone), not standard output
OTHER_PIPE = """
import os, sys
from headrace import cli
def other_pipe(args):
    print("written before")
    read_end, write_end = os.pipe()
    os.close(read_end)
    os.write(write_end, b"to a child that is gone")
cli.cmd_trend = other_pipe
sys.argv = ["headrace", "trend"]
sys.exit(cli.main())
"""


# The same command line on a platform whose select has no poll (Windows): poll is taken away before headrace is imported
WITHOUT_POLL = """
import select, sys
del select.poll
from headrace import cli
assert not hasattr(select, "poll")  # one select module: none of headrace's finds poll
sys.argv = ["headrace", *sys.argv[1:]]
sys.exit(cli.main())
"""


def _env():
    return {**os.environ, "PYTHONPATH": str(SRC)}


def _tree(root: Path) -> Path:
    """A project whose `check --format json` is far larger than a pipe's buffer (every file has a long function)"""
    (root / "src").mkdir(parents=True)
    (root / "pyproject.toml").write_text('[project]\nname = "tree"\n', encoding="utf-8")  # the project's own root
    body = "\n".join(f"    x{j} = {j}" for j in range(60))
    for i in range(200):
        (root / "src" / f"m{i}.py").write_text(f"def f{i}():\n{body}\n    return 0\n", encoding="utf-8")
    return root


def _command(name, tmp_path):
    """The arguments and the working directory of each command the cases run"""
    if name == "rules schema":
        return ["-m", "headrace.cli", "rules", "schema"], tmp_path
    if name == "check --format json":
        return ["-m", "headrace.cli", "check", ".", "--format", "json"], _tree(tmp_path / "tree")
    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text("def main():\n    return 0\n", encoding="utf-8")
    return ["-m", "headrace.cli", "init", ".", "--schema"], project


def _closed_early(args, cwd, tmp_path, first_bytes):
    """Run python with args, its standard output a pipe whose reader closes after first_bytes bytes (0: before the
    command writes anything); the exit status and the whole of standard error"""
    err_path = tmp_path / "stderr.txt"
    read_end, write_end = os.pipe()
    with open(err_path, "wb") as err:
        if first_bytes == 0:
            os.close(read_end)
        proc = subprocess.Popen([sys.executable, *args], stdout=write_end, stderr=err, stdin=subprocess.DEVNULL,
                                cwd=cwd, env=_env())
        os.close(write_end)
        if first_bytes:
            with os.fdopen(read_end, "rb") as reader:
                assert len(reader.read(first_bytes)) == first_bytes
        code = proc.wait(timeout=TIMEOUT)
    return code, err_path.read_text(encoding="utf-8")


@pytest.mark.parametrize("name, first_bytes", [("rules schema", 4096), ("check --format json", 4096),
                                               ("init --schema", 0)])
def test_a_command_whose_reader_closes_early_ends_quietly_with_141(name, first_bytes, tmp_path):
    """No line on standard error (not Python's "Exception ignored ... BrokenPipeError" at exit either) and 141"""
    args, cwd = _command(name, tmp_path)
    code, err = _closed_early(args, cwd, tmp_path, first_bytes)
    assert (code, err) == (141, "")


def test_the_reader_that_reads_everything_gets_the_whole_output(tmp_path):
    """The handling changes nothing for a reader that stays: each command's output read whole from a pipe is the one
    written to a file, with the same exit status"""
    for name in ("rules schema", "check --format json", "init --schema"):
        where = tmp_path / name.replace(" ", "_")
        (where / "piped").mkdir(parents=True)
        (where / "file").mkdir()
        args, cwd = _command(name, where / "piped")
        # init writes its files once, so its second run is in a project of its own; the others read the same tree
        cwd_file = _command(name, where / "file")[1] if name == "init --schema" else cwd
        piped = subprocess.run([sys.executable, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               stdin=subprocess.DEVNULL, cwd=cwd, env=_env(), timeout=TIMEOUT)
        with open(where / "out.txt", "wb") as out:
            to_file = subprocess.run([sys.executable, *args], stdout=out, stderr=subprocess.PIPE,
                                     stdin=subprocess.DEVNULL, cwd=cwd_file, env=_env(), timeout=TIMEOUT)
        assert piped.returncode == to_file.returncode != 141, name
        # init names its project's directory (the MCP entry's HEADRACE_PROJECT): each run's own, read as one name
        written = (where / "out.txt").read_bytes().replace(str(cwd_file).encode(), b"<project>")
        assert piped.stdout.replace(str(cwd).encode(), b"<project>") == written, name
        assert len(piped.stdout) > 0, name


def test_a_broken_pipe_that_is_not_standard_outputs_is_the_internal_error(tmp_path):
    """Standard output is whole (the test reads it to the end): the command's own broken pipe is today's internal
    error, one line and exit status 2, and what it printed before reaches the reader"""
    proc = subprocess.run([sys.executable, "-c", OTHER_PIPE], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          stdin=subprocess.DEVNULL, cwd=tmp_path, env=_env(), text=True, timeout=TIMEOUT)
    assert proc.returncode == 2
    assert proc.stdout == "written before\n"
    assert proc.stderr.startswith("error: internal error (BrokenPipeError)")
    assert proc.stderr.count("\n") == 1


@pytest.mark.parametrize("name, first_bytes", [("rules schema", 4096), ("check --format json", 4096),
                                               ("init --schema", 0)])
def test_without_poll_a_reader_that_closes_early_is_still_told(name, first_bytes, tmp_path):
    """Where select has no poll (Windows has none; no Windows lane runs, so the path is held here with poll taken
    away): the asking never raises, and a broken pipe met while the command wrote or flushed standard output is the
    reader gone, quiet and 141"""
    args, cwd = _command(name, tmp_path)
    code, err = _closed_early(["-c", WITHOUT_POLL, *args[2:]], cwd, tmp_path, first_bytes)
    assert (code, err) == (141, "")


def test_without_poll_another_pipes_break_is_the_internal_error(tmp_path):
    """Without poll, a broken pipe that no write or flush of standard output met stays the internal error"""
    script = OTHER_PIPE.replace("import os, sys\n", "import os, select, sys\ndel select.poll\n")
    assert "del select.poll" in script
    proc = subprocess.run([sys.executable, "-c", script], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          stdin=subprocess.DEVNULL, cwd=tmp_path, env=_env(), text=True, timeout=TIMEOUT)
    assert proc.returncode == 2
    assert proc.stdout == "written before\n"
    assert proc.stderr.startswith("error: internal error (BrokenPipeError)")
    assert proc.stderr.count("\n") == 1


@pytest.mark.parametrize("args, status", [(("rules", "check", "--families"), 0),
                                          (("graph", "validate", "bad.json"), 1)])
@pytest.mark.parametrize("poll", ["with poll", "without poll"])
def test_a_command_with_standard_output_closed_at_the_start_ends_as_before(args, status, poll, tmp_path):
    """Standard output closed before the program starts (`>&-`: Python's sys.stdout is None, and print writes
    nothing): a command that only prints ends as on main 7b2871a7, its own exit status and nothing on standard error
    (the independent look's HIGH on 15421ff7: the flush of the handling raised AttributeError there)"""
    (tmp_path / "bad.json").write_text('{"x": 1}\n', encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "p"\n', encoding="utf-8")  # the project's own root
    script = WITHOUT_POLL if poll == "without poll" else "import sys\nfrom headrace import cli\n" \
        "sys.argv = ['headrace', *sys.argv[1:]]\nsys.exit(cli.main())\n"
    proc = subprocess.run(["sh", "-c", 'exec "$0" "$@" >&-', sys.executable, "-c", script, *args],
                          stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, cwd=tmp_path, env=_env(), timeout=TIMEOUT)
    assert (proc.returncode, proc.stderr) == (status, b"")
