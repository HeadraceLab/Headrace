"""A `#[path = "..."]` on a `mod` declaration, and a `[lib]` or target `path` of Cargo.toml, is followed by the lint
chain only when it names a file inside the project (README: the attribute "is honoured when it names a scanned file
inside the project"): an absolute path or one that climbs out of the project is not opened (finding 14-6, line R-C of
2026-12-12). The reads are watched by an audit hook in a child process, so this process keeps no hook."""
import json
import os
import subprocess
import sys
from pathlib import Path


SRC = Path(__file__).resolve().parents[1] / "src"
LIMIT = 10

CHILD = r"""
import json, os, sys
root, path = sys.argv[1], sys.argv[2]
outside = os.path.realpath(sys.argv[3])
opened = []
def hook(event, args):
    if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
        name = os.fsdecode(args[0])
        if os.path.realpath(name).startswith(outside):
            opened.append(os.path.basename(name))
sys.addaudithook(hook)
from headrace.rust_lints import module_allowed_lints
lints = module_allowed_lints(root, path)
print(json.dumps({"lints": list(lints), "opened": opened}))
"""


def _run(root: Path, path: str, outside: Path) -> dict:
    done = subprocess.run([sys.executable, "-c", CHILD, str(root), path, str(outside)], capture_output=True, text=True,
                          timeout=LIMIT, env=dict(os.environ, PYTHONPATH=str(SRC)), stdin=subprocess.DEVNULL)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.strip().splitlines()[-1])


def _layout(tmp_path: Path):
    root, outside = tmp_path / "proj", tmp_path / "outside"
    (root / "src").mkdir(parents=True)
    outside.mkdir()
    (outside / "evil.rs").write_text("#![allow(dead_code)]\nmod inner;\n", encoding="utf-8")
    (root / "src" / "inner.rs").write_text("fn f() {}\n", encoding="utf-8")
    return root, outside


def test_an_absolute_path_attribute_is_not_followed_out_of_the_project(tmp_path):
    root, outside = _layout(tmp_path)
    (root / "src" / "main.rs").write_text(f'#[path = "{(outside / "evil.rs").as_posix()}"]\nmod evil;\nmod inner;\n',
                                          encoding="utf-8")
    assert _run(root, "src/inner.rs", outside)["opened"] == []


def test_a_path_attribute_that_climbs_out_of_the_project_is_not_followed(tmp_path):
    root, outside = _layout(tmp_path)
    (root / "src" / "main.rs").write_text('#[path = "../../outside/evil.rs"]\nmod evil;\nmod inner;\n',
                                          encoding="utf-8")
    assert _run(root, "src/inner.rs", outside)["opened"] == []


def test_an_absolute_lib_path_of_the_manifest_is_not_read(tmp_path):
    root, outside = _layout(tmp_path)
    (root / "Cargo.toml").write_text(f'[package]\nname = "p"\n\n[lib]\npath = "{(outside / "evil.rs").as_posix()}"\n',
                                     encoding="utf-8")
    (root / "src" / "main.rs").write_text("mod inner;\n", encoding="utf-8")
    assert _run(root, "src/inner.rs", outside)["opened"] == []


def test_a_path_attribute_inside_the_project_is_still_followed(tmp_path):
    root, outside = _layout(tmp_path)
    (root / "src" / "other").mkdir()
    (root / "src" / "other" / "lib_part.rs").write_text("#![allow(dead_code)]\n", encoding="utf-8")
    (root / "src" / "main.rs").write_text('#[allow(unused)]\n#[path = "other/lib_part.rs"]\nmod part;\nmod inner;\n',
                                          encoding="utf-8")
    assert _run(root, "src/other/lib_part.rs", outside)["lints"] == ["unused"]
