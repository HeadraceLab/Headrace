"""Every reader of a manifest or build file the repository names refuses what is no regular file once links are
resolved (a named pipe, a device such as /dev/stdin) before it opens anything, so it never blocks (line R-C of
2026-12-12: findings 14-3, 16-5, 17-5, and the third Cargo.toml reader, go.work and solution files found by its
design). A refusal is said: by the warning an oversize manifest gets, never as "nothing found" in silence.

Each call runs in a child process with a hard time limit: the named pipe is made in tmp_path and only ever looked at
by this process, never opened; the child is what opens it when a reader is wrong, and the limit ends the child."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system"),
              pytest.mark.skipif(sys.platform == "win32", reason="named pipes and symbolic links of POSIX")]

SRC = Path(__file__).resolve().parents[1] / "src"
LIMIT = 10

# The child: run one reader on the project at argv[1] and print what it gave and the warnings logged
CHILD = r"""
import json, logging, sys
from pathlib import Path
root = sys.argv[1]
said = []
class Keep(logging.Handler):
    def emit(self, record):
        if record.levelno >= logging.WARNING:
            said.append(record.getMessage())
logging.getLogger("headrace").addHandler(Keep())
logging.getLogger("headrace").setLevel(logging.INFO)
CALLS = {
    "cargo": lambda: __import__("headrace.rust_crates", fromlist=["x"])._read_manifest(root, ""),
    "cargo_lints": lambda: __import__("headrace.rust_lints", fromlist=["x"])._read_manifest(str(Path(root, "Cargo.toml")), root),
    "cargo_naming": lambda: __import__("headrace.checkers.naming", fromlist=["x"]).NamingChecker._manifest_targets(
        str(Path(root, "Cargo.toml")), __import__("headrace.rust_crates", fromlist=["x"]).parse_manifest, root),
    "go_mod": lambda: __import__("headrace.go_modules", fromlist=["x"])._read_module_path(Path(root), ""),
    "go_work": lambda: __import__("headrace.go_modules", fromlist=["x"])._read_text(Path(root), "", "go.work"),
    "composer": lambda: __import__("headrace.php_composer", fromlist=["x"])._read_manifest(root, ""),
    "csproj": lambda: __import__("headrace.msbuild", fromlist=["x"])._read_bytes(root, "Ref.csproj"),
    "description": lambda: __import__("headrace.r_manifests", fromlist=["x"])._read(root, "", "DESCRIPTION", 1 << 20, None),
    "renv": lambda: __import__("headrace.r_manifests", fromlist=["x"])._read(root, "", "renv.lock", 4 << 20, None),
    "package_swift": lambda: __import__("headrace.swift_package_files", fromlist=["x"])._read_manifest(root, "Package.swift"),
    "solution": lambda: (lambda d: d._solution_names(root, str(Path(root, "App.sln")), d._SLN_CSPROJ, d._SLNX_CSPROJ))(__import__("headrace.detection", fromlist=["x"])),
    "gradle_head": lambda: __import__("headrace.jvm_detection", fromlist=["x"])._read_script_head(Path(root), "build.gradle"),
}
try:
    value = CALLS[sys.argv[2]]()
    if isinstance(value, bytes):
        value = value.decode("latin-1")
    elif isinstance(value, tuple):
        value = list(value)
    elif not isinstance(value, (str, bool, type(None))):
        value = "other"
    print(json.dumps({"value": value, "said": said}))
except Exception as error:
    print(json.dumps({"raised": type(error).__name__, "message": str(error), "said": said}))
"""

# (the reader, the manifest's name, what the reader gives for no manifest, the words of the warning after the reason)
READERS = [
    ("cargo", "Cargo.toml", None, "its crates are not used to resolve Rust imports"),
    ("cargo_lints", "Cargo.toml", "", "its crates are not used to resolve Rust imports"),
    ("cargo_naming", "Cargo.toml", [], "its crates are not used to resolve Rust imports"),
    ("go_mod", "go.mod", None, "its module is not used to resolve Go imports"),
    ("go_work", "go.work", None, "its modules are not used to resolve Go imports"),
    ("composer", "composer.json", None, "its autoload tables are not used to resolve PHP imports"),
    ("csproj", "Ref.csproj", None, "its project facts are not used to resolve C# usings"),
    ("description", "DESCRIPTION", "", "its declared packages are not known"),  # the row's words (r_description)
    ("renv", "renv.lock", "", "its packages are not known"),
    ("package_swift", "Package.swift", "other", "its targets are not used to resolve Swift imports"),
]


def _run(root: Path, reader: str) -> dict:
    env = dict(os.environ, PYTHONPATH=str(SRC))
    try:
        done = subprocess.run([sys.executable, "-c", CHILD, str(root), reader], capture_output=True, text=True,
                              timeout=LIMIT, env=env, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        pytest.fail(f"{reader}: reading a named pipe blocked (the child was stopped after {LIMIT} s)")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.strip().splitlines()[-1])


def _pipe(root: Path, name: str, through_link: bool) -> None:
    """A named pipe at name, or a link at name to a named pipe elsewhere in the project; only made, never opened"""
    if through_link:
        os.mkfifo(root / "elsewhere.pipe")
        (root / name).symlink_to("elsewhere.pipe")
    else:
        os.mkfifo(root / name)


@pytest.mark.parametrize("through_link", [False, True], ids=["pipe", "link-to-pipe"])
@pytest.mark.parametrize("reader, name, nothing, what", READERS, ids=[row[0] for row in READERS])
def test_a_manifest_that_is_a_named_pipe_never_blocks_and_is_said(tmp_path, reader, name, nothing, what,
                                                                  through_link):
    root = tmp_path / "proj"
    root.mkdir()
    _pipe(root, name, through_link)
    got = _run(root, reader)
    assert "raised" not in got, got
    assert got["value"] == nothing  # "other": the empty manifest record a Swift reader gives
    assert f"cannot read {name}: not a regular file; {what}" in got["said"]


@pytest.mark.parametrize("through_link", [False, True], ids=["pipe", "link-to-pipe"])
def test_a_solution_file_that_is_a_named_pipe_never_blocks(tmp_path, through_link):
    root = tmp_path / "proj"
    root.mkdir()
    _pipe(root, "App.sln", through_link)
    assert _run(root, "solution")["value"] is False


@pytest.mark.parametrize("through_link", [False, True], ids=["pipe", "link-to-pipe"])
def test_a_build_script_that_is_a_named_pipe_is_refused_without_blocking(tmp_path, through_link):
    root = tmp_path / "proj"
    root.mkdir()
    _pipe(root, "build.gradle", through_link)
    got = _run(root, "gradle_head")
    assert (got.get("raised"), got.get("message")) == ("NotRegularFile", "not a regular file")
