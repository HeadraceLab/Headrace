"""The shared header of the PHP docs guard, split out of tests/test_php_docs.py: the documents it reads, the skip
sentences, the dangerous calls and their suggestions, the keys of the Composer model, a sample composer.json, and the
helpers that hold no assert (those that do stay in the test modules, so that pytest rewrites their asserts)."""
import json
import re
from pathlib import Path

from headrace.core import PHP_FILE_OUTSIDE_PHP_PROJECT

import _changelog


ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
TESTING = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
CONTRIBUTING = (ROOT / "docs" / "CONTRIBUTING.md").read_text(encoding="utf-8")

OUTSIDE_NOTE = PHP_FILE_OUTSIDE_PHP_PROJECT.format(language="<language>")
# The skip sentences of PHP function length, in the Go pattern
INSTALL_NOTE = ("function length for PHP (install the tree-sitter extra: '/path/to/headrace[tree-sitter]' "
                "with pip install, pipx install --force or uv tool install)")
UNREADABLE_NOTE = "function length for PHP (tree-sitter could not read N functions of this file)"
# The dangerous calls of PHP and their suggestions
PHP_SHELL_CALLS = ("exec", "shell_exec", "system", "passthru", "popen", "proc_open", "pcntl_exec")
EVAL_SUGGESTION = "remove the dynamic code; use a data format or a dispatch table"
SHELL_SUGGESTION = ("pass the program and its arguments without a shell, for example through proc_open with an argument "
                    "array, and validate every argument")
UNSERIALIZE_SUGGESTION = "pass ['allowed_classes' => false] or use json_decode"
CREATE_FUNCTION_SUGGESTION = "use a closure"
# The Composer model of the scan results
PHP_PACKAGES_KEYS = ("manifests", "packages", "prefixes", "classmap", "files", "exclude-from-classmap")
COMPOSER = json.dumps({"autoload": {"psr-4": {"App\\": "src/"}}, "autoload-dev": {"psr-4": {"Tests\\": "tests/"}}})


def _section(text, heading):
    start = text.index(heading)
    level = len(heading) - len(heading.lstrip("#"))
    following = re.search(r"^#{1,%d} " % level, text[start + len(heading):], re.M)
    return text[start:start + len(heading) + (following.start() if following else len(text))]


def _cells(row):
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _unreleased(kind):
    """The entries of that kind in every section above 0.1.1: [Unreleased] and the version not yet released"""
    return _changelog.since("internal 0.1.1", kind)


def _readme_languages():
    return _section(README, "## Supported languages")


def _layers_section():
    return _section(CONFIG, "## 2. Layers (`layers`)")
