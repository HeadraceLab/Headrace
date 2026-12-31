"""The documents say how the scan records `from pkg import name` (see test_from_import_submodule.py for the
behaviour): docs/API.md at the imports of the scan results, GUIDE.md under "Caching and scanning", CONFIG.md where
the layer-level cycles are described, and the docstring of the import resolver."""
from pathlib import Path

from headrace.resolution import ImportResolver

ROOT = Path(__file__).resolve().parent.parent


def _line(document: str, start: str) -> str:
    lines = [line for line in (ROOT / document).read_text(encoding="utf-8").splitlines()
             if line.lstrip().startswith(start)]
    assert len(lines) == 1, (document, start, len(lines))
    return lines[0]


def test_the_api_document_gives_the_record_of_a_from_import():
    line = _line("docs/API.md", '"imports": {"src/a.py"')
    assert "Python relative imports keep their leading dots" in line
    assert ("from pkg import name is recorded as pkg.name when name is a module or package of the project "
            "(pkg/name.py or pkg/name/__init__.py among the scanned files) and as pkg otherwise, and "
            "from .sub import name likewise") in line
    assert not line.rstrip().endswith("is recorded as pkg")


def test_the_readme_describes_imports_through_a_package():
    bullet = _line("docs/GUIDE.md", "- **Python imports through a package**")
    for sentence in (
            "`from pkg import name` is recorded in the scan results as `pkg.name` when `name` is a module or package "
            "of the project (`pkg/name.py` or `pkg/name/__init__.py` among the scanned files), and as `pkg` otherwise",
            "of several names, each module is recorded, and `pkg` once for the other names",
            "`from .sub import name`, is recorded the same way (`.sub.name` or `.sub`), and so is "
            "`from . import name` (`.name`, or `.`, the package itself, for a name its `__init__.py` defines)",
            "two files that import each other with `from pkg import b` and `from pkg import a` form a file-level "
            "cycle"):
        assert sentence in bullet, sentence
    text = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    section = text.split("\n## Caching and scanning\n")[1].split("\n## ")[0]
    assert bullet in section


def test_config_says_the_layer_cycles_follow_the_submodule():
    paragraph = _line("CONFIG.md", "In the scan results, a Python `from pkg import name`")
    assert ("is the import `pkg.name` when `name` is a module or package of the project, and `pkg` otherwise (a "
            "relative `from .sub import name` likewise), so the layer edges of the diagrams and the layer-level "
            "cycles follow such an import to the layer of the submodule") in paragraph
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    assert text.index("Circular dependencies between layers (layer-level cycles)") < text.index(paragraph) \
        < text.index("### Forbidden packages")


def test_the_resolver_docstring_gives_the_record():
    doc = " ".join(ImportResolver.__doc__.split())
    assert ("from pkg import name is recorded as pkg.name when that is a module or package of the project, "
            "python_scan.recorded_imports, else as pkg") in doc
    assert "is recorded as pkg, so the result is the package itself" not in doc
