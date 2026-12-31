"""The forms of a look the guard of the one function reads (tests/test_is_it_there_one_function.py, IT-3): every form
is found in a module made for it, so a narrowing of the scan fails here; and no probe is imported under another name,
which a scan of calls by their spelling would not see."""
import ast
from typing import Set, Tuple

import test_is_it_there_one_function as guard


def renamed_probes() -> Set[Tuple[str, str]]:
    """(module, the import) for each probe imported under another name than the scan reads: `from os.path import
    exists`, `from os import stat`, `from shutil import which`, `from glob import glob`, `import os.path as p`,
    `from os import path as p`; `from .safe_io import <probe>` is read by its own name and is not one"""
    found = set()
    for path in sorted(guard.SRC.rglob("*.py")):
        module = path.relative_to(guard.SRC).with_suffix("").as_posix()
        if module in guard.OWN:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module in guard.PROBE_MODULES:
                found.update((module, f"from {node.module} import {alias.name}") for alias in node.names
                             if alias.name in guard.PROBE_MODULES[node.module] or (node.module == "os" and alias.name == "path"))
            elif isinstance(node, ast.ImportFrom) and node.level and (node.module or "").endswith("safe_io"):
                found.update((module, f"from safe_io import {alias.name} as {alias.asname}") for alias in node.names
                             if alias.name in guard.SAFE_IO and alias.asname not in (None, alias.name))
            elif isinstance(node, ast.Import):
                found.update((module, f"import {alias.name} as {alias.asname}") for alias in node.names
                             if alias.name in guard.PROBE_MODULES and alias.asname not in (None, alias.name))
    return found


def test_no_probe_is_imported_under_another_name():
    """The scan reads os.path.exists, os.stat, shutil.which and safe_io's probes by their spelling: a probe imported
    under another name (`from os.path import exists`) would look unseen (IT-3)"""
    assert sorted(renamed_probes()) == [], "call the probe by its module (os.path.exists, os.stat, shutil.which)"


def test_the_scan_sees_every_form_of_a_look(tmp_path, monkeypatch):
    """Each form the scan names is found in a module made for it, so a narrowing of the scan fails here (IT-3)"""
    package = tmp_path / "headrace"
    package.mkdir()
    (package / "probes.py").write_text("\n".join([
        "import errno, os, shutil",
        "from pathlib import Path",
        "from .safe_io import _mode_of, is_real_dir, path_exists",
        "def called(p):",
        "    return os.path.exists(p) or os.path.getsize(p) or os.path.samefile(p, p) or shutil.which(p)",
        "def private(p):",
        "    return _mode_of(p, False) is not None or is_real_dir(p, p)",
        "def named(p):",
        "    checks = (os.path.isfile, path_exists)",
        "    return any(check(p) for check in checks)",
        "def handled(p):",
        "    try:",
        "        os.lstat(p)",
        "    except OSError as e:",
        "        return e.errno in (errno.ENOENT, errno.ENOTDIR)",
        "def made(p):",
        "    raise FileNotFoundError(errno.ENOENT, 'no', p)",
        "def method(p):",
        "    return Path(p).is_file()",
        ""]), encoding="utf-8")
    (package / "renamed.py").write_text("from os.path import exists\nimport os.path as osp\nfrom shutil import which\n"
                                        "from .safe_io import path_is_dir as is_a_directory\n", encoding="utf-8")
    monkeypatch.setattr(guard, "SRC", package)
    assert guard.sites() == {
        ("probes.called", "os.path.exists", 1), ("probes.called", "os.path.getsize", 1),
        ("probes.called", "os.path.samefile", 1), ("probes.called", "shutil.which", 1),
        ("probes.private", "_mode_of", 1), ("probes.private", "is_real_dir", 1),
        ("probes.named", "os.path.isfile (passed)", 1), ("probes.named", "path_exists (passed)", 1),
        ("probes.handled", "os.lstat", 1), ("probes.handled", "errno.ENOENT", 1), ("probes.handled", "errno.ENOTDIR", 1),
        ("probes.method", ".is_file()", 1)}
    assert renamed_probes() == {("renamed", "from os.path import exists"), ("renamed", "import os.path as osp"),
                                ("renamed", "from shutil import which"),
                                ("renamed", "from safe_io import path_is_dir as is_a_directory")}
