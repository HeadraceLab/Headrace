"""A path or directory name with a line break or another control character cannot break a diagram: the title comment
and every label write such a character as a Mermaid entity code (#10; for a line feed), so each statement keeps its
line (rework RF2, review round 2 C-2).

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import re
import sys

import pytest

from headrace import Headrace
from headrace.tools.visualization_tools import DependencyVisualizationTool
from headrace.visualization import DependencyVisualizer, mermaid_label

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="file names with control characters")

FILES = {
    "package.json": "{}",
    "src/a/m.js": "export const a = 1;\n",
    "src/b/m.js": "import {a} from '../a/m.js';\n",
    "src/nl\nx/m.js": "import {a} from '../a/m.js';\nexport const b = a;\n",
    "src/nl\nx/n.js": "import {a} from '../a/m.js';\n",
    "src/tab\tc/m.js": "import {a} from '../a/m.js';\n",
    "src/cr\rd/m.js": "import {a} from '../a/m.js';\n",
}

ID = r"[A-Za-z_][A-Za-z0-9_]*"
LABEL = r'\["[^"\x00-\x1f\x7f\x85  ]*"\]'


def _structure_problems(mermaid):
    """The lines of a diagram that are no statement of the shapes Headrace writes, and the edge ends no node defines"""
    lines = mermaid.split("\n")
    problems = [] if lines[0] == "```mermaid" and lines[-1] == "```" else ["fence"]
    defined, ends = set(), []
    for line in lines[1:-1]:
        text = line.strip()
        if not text or text.startswith(("%% ", "classDef ", "style ")) or text in ("graph TD", "graph LR", "end"):
            if re.search(r"[\x00-\x1f\x7f\x85  ]", text):
                problems.append(line)
            continue
        node = re.fullmatch(rf"(?:subgraph )?({ID})(?:{LABEL})?(?::::\w+)?", text)
        edge = re.fullmatch(rf"({ID}) (?:-->|==>)(?:\|\d+\|)? ({ID})", text)
        if node:
            defined.add(node.group(1))
        elif edge:
            ends += [edge.group(1), edge.group(2)]
        else:
            problems.append(line)
    return problems + [end for end in ends if end not in defined]


@pytest.fixture
def guard(tmp_path):
    root = tmp_path / "proj"
    for rel, text in FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Headrace(str(root))


def test_a_label_writes_control_characters_as_entity_codes():
    """Mutant: only the double quote escaped (e62d1e7a)"""
    assert mermaid_label("src/nl\nx/m.js") == '["src/nl#10;x/m.js"]'
    assert mermaid_label("a\tb\rc\x00d\x7fe f") == '["a#9;b#13;c#0;d#127;e#8232;f"]'
    assert mermaid_label('q"uote ünï') == '["q#quot;uote ünï"]'


@pytest.mark.parametrize("args", [
    {}, {"path": "src/nl\nx"}, {"path": "src/nl\nx/m.js"}, {"path": "src"}, {"path": "src", "max_nodes": 3},
    {"path": "src", "max_nodes": 2},
], ids=["whole", "dir-with-newline", "file-under-it", "src", "directory-diagram", "directories-left-out"])
def test_every_diagram_keeps_one_statement_per_line(guard, args):
    """Mutant: the path appended to the title comment as it is (e62d1e7a) -> the title comment breaks"""
    result = DependencyVisualizationTool().execute(guard, args)
    mermaid = result["mermaid"]
    assert _structure_problems(mermaid) == []
    assert "nl#10;x" in mermaid


def test_the_title_comment_names_the_path_on_one_line(guard):
    mermaid = DependencyVisualizationTool().execute(guard, {"path": "src/nl\nx"})["mermaid"]
    assert ("    %% Project dependency graph (paths relative to src/nl#10;x/; a path starting with / is relative to "
            "the project root)") in mermaid.split("\n")


def test_the_directory_labels_are_escaped(guard):
    mermaid = DependencyVisualizationTool().execute(guard, {"path": "src", "max_nodes": 3})["mermaid"]
    labels = re.findall(r'\["([^"]*)"\]', mermaid)
    assert labels and all(not re.search(r"[\x00-\x1f]", label) for label in labels)
    assert "%% Directories" in mermaid and "nl#10;x/ (2 files)" in labels


def test_a_cycle_through_such_a_directory_keeps_its_lines():
    """The cycle diagram labels its nodes with mermaid_label as well (no import can name such a path, so the
    diagram is drawn from a given cycle)"""
    mermaid = DependencyVisualizer().generate_cyclic_mermaid([["src/nl\nx/m.js", "src/b/m.js"]])
    assert _structure_problems(mermaid) == []
    assert '["src/nl#10;x/m.js"]:::cyclic' in mermaid
