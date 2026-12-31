"""With path, the scan_project summary narrows languages and warnings like the counts; project_languages and
subprojects stay those of the whole project, and the description and the documents say so (the designer's round, rework RS4,
review finding L3-4).

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
from pathlib import Path

import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.tools.scan_tools import ScanProjectTool

FILES = {
    "pyproject.toml": "[project]\nname = 'mixed'\n",
    "package.json": "{}\n",
    "src/app/a.py": "def run():\n    return 1\n",
    "src/app/b.py": "def other():\n    return 2\n",
    "web/app.js": "function start() {\n  return 1;\n}\n",
}


@pytest.fixture
def guard(tmp_path):
    root = tmp_path / "mixed"
    for rel, text in FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Headrace(str(root))


def _summary(guard, **args):
    return ScanProjectTool().execute(guard, args)


def test_languages_counts_the_files_under_path(guard):
    """Before: languages {"javascript": 1, "python": 2} beside total_files 1. Mutant: languages of the whole project"""
    whole = _summary(guard)
    assert whole["languages"] == {"javascript": 1, "python": 2}
    assert _summary(guard, path="src")["languages"] == {"python": 2}
    assert _summary(guard, path="src/app/a.py")["languages"] == {"python": 1}
    assert _summary(guard, path="web")["languages"] == {"javascript": 1}


def test_project_languages_and_subprojects_stay_those_of_the_project(guard):
    """Mutant: project_languages narrowed to the languages under path"""
    whole = _summary(guard)
    for path in ("src", "web/app.js"):
        part = _summary(guard, path=path)
        assert part["project_languages"] == whole["project_languages"]
        assert part["subprojects"] == whole["subprojects"]


def test_the_tree_sitter_note_names_the_languages_of_the_part(guard, monkeypatch):
    """The note that names the languages whose function lengths need the tree-sitter extra follows the files under
    path (here forced as if the grammar were missing). Mutant: the note of the whole project kept"""
    monkeypatch.setattr(tree_sitter_parser, "function_lengths_unavailable",
                        lambda path, content, parser=None: tree_sitter_parser.NOT_INSTALLED)
    note = [line for line in _summary(guard)["warnings"] if "tree-sitter extra" in line]
    assert len(note) == 1 and "JavaScript/TypeScript" in note[0]
    assert _summary(guard, path="web")["warnings"] == note
    assert [line for line in _summary(guard, path="src")["warnings"] if "tree-sitter extra" in line] == []


def test_the_description_says_which_keys_stay_project_wide():
    """Mutant: the sentence left out of the description"""
    description = ScanProjectTool().get_tool_schema()["description"]
    assert ("with path, the counts, languages, and warnings cover the files under it, while project_languages and "
            "subprojects stay those of the whole project") in description


def test_the_documents_say_which_keys_stay_project_wide():
    """Mutant: the GUIDE and docs/API.md sentences left as before"""
    root = Path(__file__).resolve().parent.parent
    readme = (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    api = (root / "docs" / "API.md").read_text(encoding="utf-8")
    sentence = "`project_languages` and `subprojects` stay those of the whole project"
    assert sentence in readme and sentence in api
    assert "the counts, `languages`, `warnings`, `directories`, and `largest_files` of the summary" in api
