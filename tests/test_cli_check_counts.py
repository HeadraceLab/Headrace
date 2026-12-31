"""The summary of headrace check <dir> counts the layer-rule violations per pair of layers (wish W8, rulings B2-B3; the
pair each finding carries is held by test_layer_pair): the JSON result carries layer_violations {"total", "by_pair"},
by_pair a list of {"source", "target", "count"} (rework RW5: by count, then source, then target; findings the baseline knows left out; absent when there is none), and the text and
Markdown outputs print one line, at most 10 pairs and then "and N more pairs". With --severity the counts are those of
the shown result.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import json
import sys
from pathlib import Path

from headrace import cli

RULES = """layers:
  - name: views
    pattern: "app/views/**"
    forbidden_dependencies: [repos]
  - name: services
    pattern: "app/services/**"
    forbidden_dependencies: [views]
    forbidden_packages: [requests]
  - name: repos
    pattern: "app/repos/**"
    forbidden_dependencies: [views, services]
test_presence:
  enabled: false
"""
PROJECT = {
    ".headrace/rules.yaml": RULES,
    "app/__init__.py": "",
    "app/views/__init__.py": "",
    "app/views/page.py": "from app.repos import store\n\n\ndef page():\n    return store.get()\n",
    "app/views/listing.py": "from app.repos import store\n\n\ndef listing():\n    return store.get()\n",
    "app/views/detail.py": "from app.repos.store import get\n\n\ndef detail():\n    return get()\n",
    "app/services/__init__.py": "",
    "app/services/svc.py": "import requests\nfrom app.views import page\n\n\ndef run():\n    return page, requests\n",
    "app/repos/__init__.py": "",
    "app/repos/store.py": "from app.services import svc\n\n\ndef get():\n    return svc\n",
}
LINE = "Layer violations by pair: views -> repos 3, repos -> services 1, services -> views 1"
BY_PAIR = [{"source": "views", "target": "repos", "count": 3}, {"source": "repos", "target": "services", "count": 1},
           {"source": "services", "target": "views", "count": 1}]


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def test_the_text_output_prints_one_line_by_pair(tmp_path, monkeypatch, capsys):
    """One line, pairs by count and then by name. Mutant: pairs ordered by name only"""
    root = _write(tmp_path, PROJECT)
    code, out = _run(monkeypatch, capsys, "check", str(root))
    assert code == 1
    assert LINE in out.splitlines()
    assert "must not import the package" in out  # the package finding is listed, but counted in no pair


def test_the_json_output_carries_layer_violations(tmp_path, monkeypatch, capsys):
    """layer_violations {"total", "by_pair"}, the package finding left out, pairs in the order of the text line.
    Mutant: the package-rule finding counted as a pair"""
    root = _write(tmp_path, PROJECT)
    _, out = _run(monkeypatch, capsys, "check", str(root), "--format", "json")
    data = json.loads(out)
    assert data["layer_violations"] == {"total": 5, "by_pair": BY_PAIR}


def test_the_markdown_output_prints_the_line(tmp_path, monkeypatch, capsys):
    """Markdown carries the same line with its label in bold. Mutant: the Markdown line left out"""
    root = _write(tmp_path, PROJECT)
    _, out = _run(monkeypatch, capsys, "check", str(root), "--format", "markdown")
    assert LINE.replace("Layer violations by pair:", "**Layer violations by pair**:") in out.splitlines()


def test_without_layer_violations_nothing_is_added(tmp_path, monkeypatch, capsys):
    """A project without layer violations: no line, no key. Mutant: an empty line and key always"""
    files = {rel: text for rel, text in PROJECT.items() if rel != "app/views/detail.py"}
    files.update({"app/views/page.py": "def page():\n    return 1\n", "app/views/listing.py": "X = 1\n",
                  "app/services/svc.py": "def run():\n    return 1\n", "app/repos/store.py": "def get():\n    return 1\n"})
    root = _write(tmp_path, files)
    code, out = _run(monkeypatch, capsys, "check", str(root))
    assert code == 0 and "Layer violations" not in out
    _, out = _run(monkeypatch, capsys, "check", str(root), "--format", "json")
    assert "layer_violations" not in json.loads(out)


def test_known_findings_are_left_out(tmp_path, monkeypatch, capsys):
    """After headrace baseline, the known layer findings are not counted; a new one is. Mutant: known findings counted"""
    root = _write(tmp_path, PROJECT)
    monkeypatch.chdir(root)
    code, _ = _run(monkeypatch, capsys, "baseline")
    assert code == 0
    code, out = _run(monkeypatch, capsys, "check", str(root), "--format", "json")
    assert "layer_violations" not in json.loads(out)
    _write(root, {"app/views/extra.py": "from app.repos import store\n\n\ndef extra():\n    return store\n"})
    _, out = _run(monkeypatch, capsys, "check", str(root), "--format", "json")
    assert json.loads(out)["layer_violations"] == {"total": 1, "by_pair": [{"source": "views", "target": "repos", "count": 1}]}
    _, out = _run(monkeypatch, capsys, "check", str(root))
    assert "Layer violations by pair: views -> repos 1" in out.splitlines()


def test_with_severity_the_counts_are_those_shown(tmp_path, monkeypatch, capsys):
    """Layer findings are errors: --severity error shows them all and counts them all. Mutant: the counts taken from
    the warnings and info only"""
    root = _write(tmp_path, PROJECT)
    _, out = _run(monkeypatch, capsys, "check", str(root), "--severity", "error", "--format", "json")
    assert json.loads(out)["layer_violations"] == {"total": 5, "by_pair": BY_PAIR}


def _many_layers(root: Path, count: int) -> Path:
    """count layers l00 .. l<count-1>, each forbidding every other, and one file in each importing the next layer's"""
    names = [f"l{i:02d}" for i in range(count)]
    rules = "layers:\n" + "".join(
        f"  - name: {name}\n    pattern: \"{name}/**\"\n    forbidden_dependencies: [{', '.join(n for n in names if n != name)}]\n"
        for name in names) + "test_presence:\n  enabled: false\n"
    files = {".headrace/rules.yaml": rules}
    for i, name in enumerate(names):
        other = names[(i + 1) % count]
        files[f"{name}/__init__.py"] = ""
        files[f"{name}/m.py"] = f"from {other} import m as other\n\n\ndef f():\n    return other\n"
    return _write(root, files)


def test_at_most_ten_pairs_then_the_rest_counted(tmp_path, monkeypatch, capsys):
    """Twelve pairs of one violation each: the first ten by name, then "and 2 more pairs"; the JSON keeps all twelve.
    Mutant: every pair listed"""
    root = _many_layers(tmp_path, 12)
    code, out = _run(monkeypatch, capsys, "check", str(root))
    pairs = ", ".join(f"l{i:02d} -> l{(i + 1) % 12:02d} 1" for i in range(10))
    assert f"Layer violations by pair: {pairs}, and 2 more pairs" in out.splitlines()
    _, out = _run(monkeypatch, capsys, "check", str(root), "--format", "json")
    assert json.loads(out)["layer_violations"]["total"] == 12
    assert len(json.loads(out)["layer_violations"]["by_pair"]) == 12


def test_one_more_pair_is_named_in_the_singular(tmp_path, monkeypatch, capsys):
    """Eleven pairs: "and 1 more pair". Mutant: the plural always"""
    root = _many_layers(tmp_path, 11)
    _, out = _run(monkeypatch, capsys, "check", str(root))
    assert any(line.startswith("Layer violations by pair: ") and line.endswith(", and 1 more pair")
               for line in out.splitlines())


ODD = {".headrace/rules.yaml": """layers:
  - name: "odd, -> layer"
    pattern: "app/odd/**"
    forbidden_dependencies: [repos]
  - name: 'back\\slash'
    pattern: "app/back/**"
    forbidden_dependencies: [repos]
  - name: repos
    pattern: "app/repos/**"
    forbidden_dependencies: []
test_presence:
  enabled: false
""", "app/__init__.py": "", "app/repos/__init__.py": "", "app/repos/store.py": "def get():\n    return 1\n",
       "app/odd/__init__.py": "", "app/odd/a.py": "from app.repos import store\n\n\ndef a():\n    return store\n",
       "app/back/__init__.py": "", "app/back/b.py": "from app.repos import store\n\n\ndef b():\n    return store\n"}


def test_layer_names_are_kept_apart_in_the_json(tmp_path, monkeypatch, capsys):
    """A layer name holding " -> " and ", " stays one name: each pair is an object (rework RW5). Mutant: the pair
    split from a joined key"""
    root = _write(tmp_path, ODD)
    _, out = _run(monkeypatch, capsys, "check", str(root), "--format", "json")
    assert json.loads(out)["layer_violations"]["by_pair"] == [
        {"source": "back\\slash", "target": "repos", "count": 1},
        {"source": "odd, -> layer", "target": "repos", "count": 1}]


def test_the_line_prints_the_names_as_the_neighbours_do(tmp_path, monkeypatch, capsys):
    """The names go through cli_init.shown_name, as init prints names from the project: a backslash doubled, so that
    no escape is part of a name. Mutant: the names printed as they are"""
    root = _write(tmp_path, ODD)
    _, out = _run(monkeypatch, capsys, "check", str(root))
    assert ("Layer violations by pair: back\\\\slash -> repos 1, odd, -> layer -> repos 1"
            in out.splitlines())


def test_pairs_of_one_count_are_ordered_by_source_then_target(tmp_path):
    """Mutant: ordered by target first"""
    from headrace.core_directory_counts import layer_violations
    from headrace.checkers.layer_pair import layer_violation
    found = [layer_violation("x.py", 1, source, target, "m") for source, target in
             (("x", "y"), ("a", "c"), ("b", "a"), ("a", "b"), ("x", "y"))]
    result = type("R", (), {"violations": found})()
    assert layer_violations([result])["by_pair"] == [
        {"source": "x", "target": "y", "count": 2}, {"source": "a", "target": "b", "count": 1},
        {"source": "a", "target": "c", "count": 1}, {"source": "b", "target": "a", "count": 1}]
