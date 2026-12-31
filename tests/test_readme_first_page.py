"""README.md is ONE PAGE: what Headrace is, how to start, and where to read on; everything in detail stands in
docs/GUIDE.md.

- Its sections come in the order in which the READMEs of other tools have them, and the guide is the first document
  its list names;
- it stays short: at most 300 lines and 1,800 words;
- it gives no command, setting or rule of its own: every line of its fenced blocks stands in a fenced block of the guide;
- every relative link and image of README.md, of the guide and of every other Markdown file of the repository leads to a
  file of the repository, and an anchor to a heading of that file;
- where a document names a section as one of the README, README.md has it: what stands in the guide alone is said to be
  in docs/GUIDE.md (the entries of the change log are history, and name the sections where they stood then);
- it is about what the product does: no heading and no link of it names limitations, faults or issues, which the guide
  has in full;
- the guide holds every section that README.md had before its text moved there, in the same order.

The logo and the title are held by test_readme_overview, the package's description by test_packaging.
"""
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "README.md").read_text(encoding="utf-8")
GUIDE = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
MAX_LINES, MAX_WORDS = 300, 1800

SECTIONS = ["Four core values", "What Headrace checks", "Quick start", "MCP server and AI agents", "Rules file",
            "Supported languages", "Other documents", "License"]
QUICK_START = ["1. Install", "2. Create the rules file", "3. Check the project", "4. Install the Git hooks"]
DOCUMENTS = ["docs/GUIDE.md", "CONFIG.md", "docs/API.md", "docs/AGENTS.md", "docs/GRAPH_JSON.md",
             "docs/COMPATIBILITY.md", "docs/CHANGELOG.md", "docs/CONTRIBUTING.md"]
# The sections of README.md on the day before its text became the guide (31 December 2026), in order
FORMER_SECTIONS = [
    "Why Headrace", "How architecture drifts", "Four core values", "What Headrace checks", "Rolling out Headrace",
    "With and without Headrace", "Quick start", "Rules file", "MCP server and AI agents", "CLI and Git hooks",
    "Uninstall", "Supported languages", "Security and reliability", "License", "Features", "Command line",
    "Python API", "MCP server", "Pre-write check and `safe_write`", "Caching and scanning", "Git hooks",
    "Continuous integration", "graph.json interoperability", "Known limitations", "Project layout", "Development"]

FENCED = re.compile(r"^[ \t]*```(\w*)\n(.*?)^[ \t]*```[ \t]*$", re.M | re.S)
LINK = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)\)")
IMAGE = re.compile(r"<img\b[^>]*\bsrc=\"([^\"]+)\"")
SHORTCOMING = re.compile(r"\b(?:limitations?|faults?|issues?|bugs?|defects?)\b", re.I)


def _prose(text):
    """The text without its fenced blocks and without the code spans that quote a link: neither holds a link"""
    return re.sub(r"`[^`\n]+`", lambda span: span.group(0) if "](" not in span.group(0) else "", FENCED.sub("", text))


def _headings(text, level=r"#{1,6}"):
    return re.findall(rf"^{level} (.+)$", FENCED.sub("", text), re.M)


def _fenced_lines(text):
    return [line.strip() for _, block in FENCED.findall(text) for line in block.splitlines() if line.strip()]


def _anchor(heading):
    """The anchor GitHub gives a heading: small letters, the marks gone, a hyphen for each space"""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def _anchors(text):
    """The anchors of the headings of a text: the second heading of one name ends in -1, the third in -2"""
    seen, anchors = {}, set()
    for anchor in map(_anchor, _headings(text)):
        anchors.add(f"{anchor}-{seen[anchor]}" if anchor in seen else anchor)
        seen[anchor] = seen.get(anchor, 0) + 1
    return anchors


def _tracked(*patterns):
    """The files of the repository that match the patterns; in an unpacked source archive, which has no .git, the files
    of the tree that do"""
    if (ROOT / ".git").exists():
        out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--", *patterns], capture_output=True, check=True)
        return sorted(name for name in out.stdout.decode("utf-8").split("\0") if name and (ROOT / name).is_file())
    return sorted({path.relative_to(ROOT).as_posix() for pattern in patterns for path in ROOT.rglob(pattern)
                   if path.is_file()})


MARKDOWN = _tracked("*.md")


def _targets(text):
    """Every target of a link or an image of the text that is no address of the web"""
    found = [target for _, _, target in LINK.findall(_prose(text))] + IMAGE.findall(text)
    return [target for target in found if not re.match(r"[a-z][a-z0-9+.-]*:", target)]


def test_sections_in_order():
    assert _headings(PAGE, "##") == SECTIONS
    assert _headings(PAGE, "###") == QUICK_START


def test_the_list_of_documents_begins_with_the_guide():
    listed = PAGE.split("\n## Other documents\n", 1)[1].split("\n## ", 1)[0]
    assert re.findall(r"^- \[[^\]]+\]\(([^)]+)\)", listed, re.M) == DOCUMENTS


def test_the_page_is_short():
    """A first page is read before a tool is tried. The READMEs of the tools of this kind that were measured on 31
    December 2026 have 150 to 450 lines and 500 to 1,900 words; README.md had 1,319 lines and 78,225 words before its
    text became the guide. What does not fit belongs in the guide, not in a higher number here"""
    lines, words = len(PAGE.splitlines()), len(PAGE.split())
    assert lines <= MAX_LINES and words <= MAX_WORDS, (lines, words)


def test_every_command_of_the_page_stands_in_the_guide():
    """A command, a configuration or a rule that stands on the page alone would be described nowhere"""
    lines = _fenced_lines(PAGE)
    assert {"headrace init .", "headrace check .", "headrace hooks install"} <= set(lines), "the page has no quick start"
    known = set(_fenced_lines(GUIDE))
    assert [line for line in lines if line not in known] == []


def test_the_markdown_files_are_found():
    assert {"README.md", "CONFIG.md", "docs/GUIDE.md", "docs/API.md", "docs/CONTRIBUTING.md"} <= set(MARKDOWN)


@pytest.mark.parametrize("doc", MARKDOWN)
def test_every_relative_link_leads_to_a_file_of_the_repository(doc):
    """Mutants: a link of docs/CONTRIBUTING.md to a file that is not there, and one to a section that is not there"""
    path = ROOT / doc
    targets = _targets(path.read_text(encoding="utf-8"))
    assert targets or doc not in ("README.md", "docs/GUIDE.md"), f"{doc} has no relative link"
    broken = []
    for target in targets:
        name, _, anchor = target.partition("#")
        file = (path.parent / name).resolve() if name else path
        if ROOT not in file.parents or not file.exists():
            broken.append(target)
        elif anchor and anchor not in _anchors(file.read_text(encoding="utf-8")):
            broken.append(target)
    assert broken == []


# A section said to be one of the README: "X" in the README, "X" under "Y" in the README, README, "X" and README's "X"
OF_THE_README = re.compile(r"""(["'])([^"'\n]+)\1(?: under (["'])([^"'\n]+)\3)? in the (?:Headrace )?README\b"""
                           r"""|\bREADME(?:\.md)?(?:'s|,)? (["'])([^"'\n]+)\5""")


@pytest.mark.parametrize("doc", [name for name in _tracked("*.md", "*.json", "*.yml", "*.yaml", "*.toml")
                                 if not name.startswith("tests/") and name != "docs/CHANGELOG.md"])
def test_a_section_said_to_be_in_the_readme_is_on_the_page(doc):
    """Mutant: the pointer of docs/AGENTS.md to "Pre-write check and `safe_write`" names the README again"""
    text = (ROOT / doc).read_text(encoding="utf-8")
    named = [name for found in OF_THE_README.findall(text) for name in (found[1], found[3], found[5]) if name]
    if doc in ("docs/AGENTS.md", ".mcp.json"):
        assert named, f"{doc} names no section of the README: the form of the pointers is not read"
    assert [name for name in named if name not in _headings(PAGE)] == []


def test_the_page_names_no_shortcoming_in_a_heading_or_a_link():
    named = _headings(PAGE) + [part for _, words, target in LINK.findall(_prose(PAGE)) for part in (words, target)]
    assert named, "the page has neither a heading nor a link"
    assert [text for text in named if SHORTCOMING.search(text.replace("-", " "))] == []


def test_the_guide_holds_every_former_section_in_order():
    """Nothing was lost when the text moved. Mutant: a section taken out of the guide, or two of them exchanged"""
    headings = _headings(GUIDE, "##")
    assert [heading for heading in headings if heading in FORMER_SECTIONS] == FORMER_SECTIONS, headings
