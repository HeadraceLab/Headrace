"""The node ids of the directory diagram cannot be Mermaid keywords (the designer's round, rework RS6, review finding L3-6): since
rework RS12 they are d1, d2, ... in the order of the node list, which no keyword is. Before, a directory named like a keyword of Mermaid's flowchart syntax
(style, class, classDef, click, linkStyle, subgraph, graph) was a bare word as its node id, so a line such as
`style["style/ (2 files)"]` would be read as a style statement.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import re


from headrace import Headrace
from headrace.visualization import dependency_diagram

KEYWORDS = ["style", "class", "classDef", "click", "linkStyle", "subgraph", "graph", "end", "direction", "flowchart"]


def _ids(mermaid):
    """The id of each node and each end of each edge"""
    nodes = re.findall(r"^\s+(\S+)\[\"", mermaid, re.M)
    edges = re.findall(r"^\s+(\S+) -->\|\d+\| (\S+)$", mermaid, re.M)
    return nodes, [name for edge in edges for name in edge]


def test_keyword_directories_get_numbered_ids():
    """Mutant: the directory id is mermaid_id(name) (style stays a bare word)"""
    files = [f"{name}/m{number}.py" for name in KEYWORDS for number in range(2)] + ["main.py"]
    edges = [("main.py", f"{name}/m0.py") for name in KEYWORDS] + [("style/m0.py", "class/m1.py")]
    mermaid, granularity, _, _, _ = dependency_diagram(files, edges, lambda name: None, "t", ".", 5)
    assert granularity == "directory"
    nodes, ends = _ids(mermaid)
    assert len(nodes) == len(KEYWORDS) + 1 and len(set(nodes)) == len(nodes)
    for name in nodes + ends:
        assert re.fullmatch(r"d\d+", name), name
    # Every statement line of the diagram body starts with a numbered id
    body = [line.strip() for line in mermaid.splitlines()[3:-1] if line.strip() and not line.strip().startswith("%%")]
    assert body and all(re.match(r"d\d+[\[ ]", line) for line in body)


def test_the_ids_stay_distinct_for_names_that_differ_only_in_punctuation():
    files = ["a/b/x.py", "a_b/y.py", "a b/z.py", "w.py"]
    mermaid = dependency_diagram(files, [], lambda name: None, "t", ".", 1)[0]
    nodes, _ = _ids(mermaid)
    assert len(nodes) == len(set(nodes)) == 4


def test_the_tool_draws_a_style_directory_with_a_numbered_id(tmp_path):
    """The reviewer's case ($R/p1: a top-level directory style/ drawn with max_nodes 3)"""
    root = tmp_path / "p"
    for rel, text in {"pyproject.toml": "", "style/a.py": "import lib.b\n", "lib/b.py": "x = 1\n",
                      "src/c.py": "import style.a\n", "src/d.py": "y = 2\n"}.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    mermaid = Headrace(str(root)).dependency_diagram("t", ".", 3)[0]
    assert '    d3["style/ (1 file)"]' in mermaid
    assert "    d2 -->|1| d3" in mermaid
    assert not re.search(r"^\s+style\b", mermaid, re.M)
