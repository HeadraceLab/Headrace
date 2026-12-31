"""headrace report -f html shows the cycle count and the cycle list that the Markdown report shows (wishlist F25,
ruling R1): the same data in the same order, escaped.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import html
import json
import re
import sys

from headrace import cli

TWO_CYCLES = {
    "pyproject.toml": "[project]\nname = 'app'\n",
    "pkg/__init__.py": "",
    "pkg/a.py": "from pkg import b\n",
    "pkg/b.py": "from pkg import a\n",
    "pkg/c.py": "from pkg import d\n",
    "pkg/d.py": "from pkg import c\n",
}
NO_CYCLE = {
    "pyproject.toml": "[project]\nname = 'app'\n",
    "pkg/__init__.py": "",
    "pkg/a.py": "from pkg import b\n",
    "pkg/b.py": "x = 1\n",
}


def _write(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _report(monkeypatch, capsys, root, fmt):
    monkeypatch.setattr(sys, "argv", ["headrace", "report", str(root), "--format", fmt])
    cli.main()
    return capsys.readouterr().out


def _three(monkeypatch, capsys, root):
    """(count, cycle lines) of the Markdown, JSON and HTML reports of root"""
    md = _report(monkeypatch, capsys, root, "markdown")
    md_count = int(re.search(r"\*\*Circular dependencies\*\*: (\d+)", md).group(1))
    md_cycles = re.findall(r"^- \*\*circular_dependency\*\*: (.*)$", md, re.M)
    data = json.loads(_report(monkeypatch, capsys, root, "json"))
    js_cycles = [s["suggestion"] for s in data["suggestions"] if s["type"] == "circular_dependency"]
    page = _report(monkeypatch, capsys, root, "html")
    found = re.search(r"<strong>Circular dependencies</strong>: (\d+)</p>", page)
    html_count = int(found.group(1)) if found else None
    html_cycles = [html.unescape(item) for item in re.findall(r'<li class="cycle">(.*?)</li>', page)]
    return (md_count, md_cycles), (data["summary"]["total_cycles"], js_cycles), (html_count, html_cycles), page


def test_the_html_report_shows_the_cycles_of_the_markdown_report(tmp_path, monkeypatch, capsys):
    """Two cycles: the count and the list agree in all three formats, in the same order, and the arrows are escaped
    in the page. Mutant: the cycle list left out of the page (killed); the count paragraph left out (killed)"""
    root = _write(tmp_path / "proj", TWO_CYCLES)
    md, js, page_data, page = _three(monkeypatch, capsys, root)
    assert md[0] == 2 and len(md[1]) == 2
    assert md == js == page_data
    assert "pkg/a.py -&gt; pkg/b.py -&gt; pkg/a.py" in page and "pkg/a.py -> pkg/b.py" not in page


def test_the_html_report_of_a_project_without_cycles_says_none(tmp_path, monkeypatch, capsys):
    """No cycle: the count 0 in all three formats, no cycle list (the Markdown report shows none either)"""
    root = _write(tmp_path / "proj", NO_CYCLE)
    md, js, page_data, page = _three(monkeypatch, capsys, root)
    assert md == js == page_data == (0, [])
    assert "<h2>Circular dependencies</h2>" not in page
