"""Two sentences of the designer's answers of 2026-11-27, held to the program.

Answer 20: `enforcement.enabled` governs the write gate (`enforcement_check`, `safe_write`); `headrace check`,
`headrace pre-commit` and the installed pre-commit hook are checks whose exit code is the verdict, and a project that wants
the hook off uninstalls it. CONFIG.md section 8 says so by kind and GUIDE's gate 3 agrees; the test runs all of them
with `enforcement.enabled: false`.

Answer 42: in the one-file form a YAML anchor on the shared `naming` and an alias under `languages.<family>.naming`
carries the shared styles to a family; a family file is a YAML document of its own. The test runs the example of
CONFIG.md ("Rules per language") on a small Python and C++ project: one conforming function in each language passes
without a naming finding, and a camelCase C++ function is reported only with the alias.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from headrace.enforcement import EnforcementLayer

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
BROKEN = "from repositories.store import load\n\n\ndef show():\n    return load()\n"
GATE_SENTENCE = ("By kind, `enforcement.enabled` governs the write gate, `enforcement_check` and `safe_write`; "
                 "`headrace check`, `headrace pre-commit`, and the installed pre-commit hook are checks whose exit code is "
                 "the verdict, so with `enabled` set to `false` they still fail a file that does not pass, and a project "
                 "that wants the hook off uninstalls it (`headrace hooks uninstall`).")
README_SENTENCE = ("with `enforcement.enabled` set to false, `enforcement_check` and `safe_write`, the write gate, warn "
                   "instead of blocking, while the `go_ahead` of the check tools and the checks whose exit code is the "
                   "verdict, `headrace check`, `headrace pre-commit` and the pre-commit hook, still fail a file that does not "
                   "pass; a project that wants the hook off uninstalls it with `headrace hooks uninstall`")


def _text(name):
    return (ROOT / name).read_text(encoding="utf-8")


def _cli(root, *args, env=None):
    return subprocess.run([sys.executable, "-m", "headrace.cli", "--plain", *args], cwd=root, capture_output=True,
                          text=True, env=env or {**os.environ, "PYTHONPATH": str(SRC)})


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A Git repository whose enforcement layer is disabled, the hooks installed, a file that does not pass staged"""
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("HEADRACE_HOOK_LENIENT", raising=False)
    root = tmp_path / "repo"
    for rel, text in {"pyproject.toml": "[project]\nname = 'shop'\n",
                      "src/repositories/store.py": "def load():\n    return 1\n",
                      ".headrace/enforcement.json": '{"enforcement": {"enabled": false}}\n'}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-qm", "initial", "--no-verify"], check=True)
    assert _cli(root, "hooks", "install", "--path", str(root)).returncode == 0
    (root / "src" / "views").mkdir()
    (root / "src" / "views" / "broken.py").write_text(BROKEN, encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "src/views/broken.py"], check=True)
    return root


def _commit(root):
    return subprocess.run(["git", "-C", str(root), "commit", "-qm", "c"], capture_output=True, text=True,
                          env={**os.environ, "PYTHONPATH": str(SRC)})


def test_config_md_and_readme_say_the_gate_by_kind():
    config = _text("CONFIG.md")
    section = config.split("### Disabling the enforcement layer (`enforcement.enabled`)", 1)[1].split("\n### ", 1)[0]
    assert GATE_SENTENCE in section
    assert README_SENTENCE in _text("docs/GUIDE.md")


@pytest.mark.skipif(sys.platform == "win32", reason="runs the hooks through git and sh")
def test_with_enforcement_disabled_the_write_gate_warns_and_the_checks_fail(repo):
    # the write gate: a warning, the write allowed
    result = EnforcementLayer(str(repo)).check_before_write("src/views/broken.py", BROKEN)
    assert result.passed is True and result.action_taken == "warned"
    assert result.message.startswith("enforcement layer disabled (enforcement.enabled is false), not blocking:")
    # the checks: the exit code is the verdict
    assert _cli(repo, "check", ".", "--no-baseline").returncode == 1
    assert _cli(repo, "pre-commit", "--staged").returncode == 1
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout
    assert _commit(repo).returncode != 0
    assert subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout == head
    # a project that wants the hook off uninstalls it
    assert _cli(repo, "hooks", "uninstall", "--path", str(repo)).returncode == 0
    assert _commit(repo).returncode == 0


# ---------- answer 42: the YAML anchor ----------

ANCHOR_SENTENCE = ("In the one-file form, a YAML anchor on the shared `naming` and an alias under "
                   "`languages.<family>.naming` carry the shared styles to a family without writing them again:")
FILES_SENTENCE = ("The anchor works within one file only: a family file is a YAML document of its own, so it writes "
                  "again the styles it shares, and a key the family does not read, such as `naming.enum_cases` for "
                  "C++, is reported by `headrace rules check` as a key that has no effect for the family's files.")
LANGUAGES = "language: [python, cpp]\n"
CAMEL = {"native/other.cpp": "int parseValue(int x) {\n    return x + 1;\n}\n"}


def _anchor_example() -> str:
    """The YAML example that follows the anchor sentence in CONFIG.md"""
    rest = _text("CONFIG.md").split(ANCHOR_SENTENCE, 1)[1]
    return re.search(r"```yaml\n(.*?)```", rest, re.S).group(1)


def _python_and_cpp(tmp_path, rules, family_file=None, extra=None):
    root = tmp_path / "p"
    files = {"pyproject.toml": "",
             "CMakeLists.txt": "cmake_minimum_required(VERSION 3.20)\nproject(m CXX)\nadd_library(m native/parse.cpp)\n",
             "app/store.py": "def load_data():\n    return 1\n",
             "native/parse.cpp": "int parse_value(int x) {\n    return x + 1;\n}\n",
             ".headrace/rules.yaml": rules, **({".headrace/rules.cpp.yaml": family_file} if family_file else {}),
             **(extra or {})}
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def test_config_md_states_the_anchor_in_rules_per_language():
    section = _text("CONFIG.md").split("### Rules per language (`languages`)", 1)[1].split("\n### ", 1)[0]
    assert ANCHOR_SENTENCE in section and FILES_SENTENCE in section
    assert "A C++ file is then checked with `snake_case` functions, as the Python files are, in place of C++'s " \
           "built-in `camelCase|snake_case`." in section
    example = _anchor_example()
    assert "naming: &" in example and "  cpp:\n    naming: *" in example


def test_the_anchor_example_checks_idiomatic_code_of_both_cleanly(tmp_path):
    root = _python_and_cpp(tmp_path, LANGUAGES + _anchor_example())
    checked = _cli(root, "check", ".", "--no-baseline")
    assert "Verdict: [OK] pass" in checked.stdout and "[naming]" not in checked.stdout
    families = _cli(root, "rules", "check", "--families")
    assert families.returncode == 0
    assert "cpp: naming.functions = snake_case (.headrace/rules.yaml: languages.cpp;" in families.stdout


def test_the_alias_carries_the_shared_style_to_cpp(tmp_path):
    with_alias = _cli(_python_and_cpp(tmp_path / "a", LANGUAGES + _anchor_example(), extra=CAMEL),
                      "check", ".", "--no-baseline")
    assert "(native/other.cpp:1) function name 'parseValue' does not follow the naming convention" in \
        with_alias.stdout
    shared_only = LANGUAGES + _anchor_example().split("languages:", 1)[0]
    without = _cli(_python_and_cpp(tmp_path / "b", shared_only, extra=CAMEL), "check", ".", "--no-baseline")
    assert "function name 'parseValue'" not in without.stdout


def test_an_alias_in_a_family_file_is_not_seen(tmp_path):
    shared = _anchor_example().split("languages:", 1)[0]
    root = _python_and_cpp(tmp_path, LANGUAGES + shared, family_file="naming: *shared_naming\n")
    result = _cli(root, "rules", "check")
    assert result.returncode == 1 and "found undefined alias 'shared_naming'" in result.stdout


def test_a_key_cpp_does_not_read_is_reported(tmp_path):
    rules = LANGUAGES + _anchor_example().replace("naming: &shared_naming\n",
                                                  "naming: &shared_naming\n  enum_cases: PascalCase\n")
    result = _cli(_python_and_cpp(tmp_path, rules), "rules", "check")
    assert "warning: languages.cpp.naming.enum_cases has no effect for the files of the family cpp" in result.stdout
