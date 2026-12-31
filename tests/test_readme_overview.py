"""The GUIDE opens with an overview and keeps the full technical text under "Reference"; README.md is the first page.

- Both start with the logo, one image in docs/assets/ that carries its own dark background, so that the same
  file serves the light and the dark theme; it is the file the team gave, byte for byte;
- the overview sections come first, in order, and the "Reference" part follows with the detailed sections;
- installation is from a source checkout (`pip install .`), and neither README.md, the GUIDE, CONFIG.md, the documents under
  docs/, nor the string literals of the source install the package by name;
- the overview tool table covers all MCP tools, each exactly once.
"""
import ast
import hashlib
import re
from pathlib import Path

from headrace.tools import get_all_tools

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
FIRST_PAGE = (ROOT / "README.md").read_text(encoding="utf-8")
LOGO = "docs/assets/headrace-logo-horizontal.svg"
# The SHA-256 of the logo the team gave on 2026-12-20 (the wide one, with the slogan), without the block of metadata
# that the file came with: the drawing is kept as given
LOGO_SHA256 = "e2b99635aefcd357d95d6fec9debd75703f90ed97581ddfa4383caf3e1abf662"
# An install of the package by name from a package index ("pip install headrace", "pipx install 'headrace[tree-sitter]'",
# "uv tool install headrace", "uvx --from headrace ..."): the documents install from a source checkout
PACKAGE_INDEX_INSTALL = re.compile(r"(?:pip3?|pipx|uv tool) install (?:-\S+\s+)*(?:\"|')?headrace\b"
                                   r"|uvx (?:--from\s+)?(?:\"|')?headrace\b")

OVERVIEW = ["Why Headrace", "How architecture drifts", "Four core values", "What Headrace checks", "Rolling out Headrace",
            "With and without Headrace", "Quick start", "Rules file", "MCP server and AI agents",
            "CLI and Git hooks", "Uninstall", "Supported languages", "Security and reliability", "License"]
REFERENCE = ["Features", "Command line", "Python API", "MCP server", "Pre-write check and `safe_write`",
             "Caching and scanning", "Git hooks", "Continuous integration", "graph.json interoperability", "Known limitations", "Project layout",
             "Development"]


def _section(title):
    m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^#{{1,2}} |\Z)", README, re.S | re.M)
    assert m, f"GUIDE has no \"{title}\" section"
    return m.group(1)


def test_readme_starts_with_logo():
    first = FIRST_PAGE.split("\n\n")[0]
    assert first == f'<img src="{LOGO}" alt="Headrace" width="220">', first
    guide = README.split("\n\n")[0]
    assert guide == f'<img src="{LOGO.removeprefix("docs/")}" alt="Headrace" width="220">', guide
    assert (ROOT / LOGO).is_file(), f"missing {LOGO}"


def test_the_logo_is_the_file_the_team_gave():
    assert hashlib.sha256((ROOT / LOGO).read_bytes()).hexdigest() == LOGO_SHA256


def test_the_logo_is_the_only_image_in_the_assets():
    assert sorted(path.name for path in (ROOT / "docs" / "assets").glob("*.svg")) == [Path(LOGO).name]


def test_title_follows_logo():
    assert FIRST_PAGE.split("\n\n")[1] == "# Headrace"
    assert README.split("\n\n")[1] == "# Headrace: the guide"


def test_overview_then_reference_sections_in_order():
    top, sep, rest = README.partition("\n# Reference\n")
    assert sep, "GUIDE has no \"Reference\" part"
    top_titles = re.findall(r"^## (.+)$", top, re.M)
    rest_titles = re.findall(r"^## (.+)$", rest, re.M)
    assert top_titles == OVERVIEW, top_titles
    assert rest_titles == REFERENCE, rest_titles


def test_install_is_from_a_source_checkout():
    quick = _section("Quick start")
    clone = "git clone https://github.com/HeadraceLab/Headrace.git headrace\n"
    assert clone in quick
    assert clone in (ROOT / "docs" / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "pip install .  " in quick or "pip install .\n" in quick
    assert '".[tree-sitter]"' in quick
    assert not PACKAGE_INDEX_INSTALL.search(README + "\n" + FIRST_PAGE), "the package is installed from a source checkout"


def test_install_section_gives_the_everyday_and_the_development_commands():
    """Both installs of the tree-sitter extra: a plain one for everyday use, next to python3 -m pip install . in a virtual
    environment (E2E P-008), and an editable one for development"""
    quick = _section("Quick start")
    assert re.search(r'^python3 -m pip install "\.\[tree-sitter\]" +# to use Headrace with function length \(lines\) '
                     r'for JS/TS', quick, re.M)
    assert re.search(r'^python3 -m pip install -e "\.\[tree-sitter\]" +# development:', quick, re.M)
    assert ("Everyday use installs Headrace with `python3 -m pip install .`, or with `python3 -m pip install "
            "'.[tree-sitter]'` for the optional extra; development uses an editable install, `python3 -m pip install -e "
            "'.[test]'`, and `python3 -m pip install -e '.[tree-sitter]'` for the extra.") in quick


def _string_literals(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
    return [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]


def test_no_document_or_message_installs_the_package_by_name():
    """README.md, CONFIG.md, the documents under docs/, and the string literals of the source (messages and notes users see) give
    the source checkout install as well"""
    texts = {name: (ROOT / name).read_text(encoding="utf-8") for name in ("README.md", "CONFIG.md")}
    for path in sorted((ROOT / "docs").glob("*.md")):
        texts[path.relative_to(ROOT).as_posix()] = path.read_text(encoding="utf-8")
    for path in sorted((ROOT / "src").rglob("*.py")):
        texts[path.relative_to(ROOT).as_posix()] = "\n".join(_string_literals(path))
    assert len(texts) > 30
    found = sorted(name for name, text in texts.items() if PACKAGE_INDEX_INSTALL.search(text))
    assert found == []


def test_overview_tool_table_covers_every_tool_once():
    section = _section("MCP server and AI agents")
    rows = [line for line in section.splitlines() if line.startswith("| ") and not line.startswith("| Category")]
    tool_cells = [line.strip().strip("|").split("|")[1] for line in rows]
    named = re.findall(r"`([a-z_]+)`", "\n".join(tool_cells))
    names = sorted(tool.get_tool_name() for tool in get_all_tools())
    assert sorted(named) == names, (sorted(set(names) - set(named)), sorted(set(named) - set(names)))
    assert f"{len(names)} tools" in section


def test_overview_names_no_other_tools_by_comparison():
    top = README.partition("\n# Reference\n")[0]
    for name in ("ESLint", "Ruff", "read-only graph"):
        assert name not in top, name
    assert "Linters check syntax and style; Headrace checks project-level architecture rules." in top


def test_every_pip_install_of_the_checkout_runs_in_a_virtual_environment():
    """The rerun after ee8bcd63 (O-2): the GUIDE's Development section, CONTRIBUTING and TESTING gave a bare
    `pip install -e ".[test]"`, which a Python managed by the operating system or by Homebrew refuses (PEP 668). Each
    shell block of these documents that installs the checkout with pip first creates and activates a virtual
    environment, as the Install step does. Mutant: the Development block as it was, `pip install -e ".[test]"` and
    `pytest` alone"""
    for name in ("README.md", "docs/GUIDE.md", "docs/CONTRIBUTING.md", "docs/TESTING.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        for block in re.findall(r"```bash\n(.*?)```", text, re.S):
            lines = block.splitlines()
            installs = [index for index, line in enumerate(lines) if re.match(r"(python3 -m )?pip install ", line)]
            if not installs:
                continue
            venv = next((index for index, line in enumerate(lines) if line.startswith("python3 -m venv .venv")), None)
            activate = next((index for index, line in enumerate(lines) if line.startswith(". .venv/bin/activate")),
                            None)
            assert venv is not None and activate is not None and venv < activate < installs[0], (name, block)
