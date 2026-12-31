"""docs/CHANGELOG.md as the tests read it (test support): a section by its version ("Unreleased" or a release number),
a subsection by its heading, an entry by its first words, never by position, so that a stream which adds a section or
a subsection above another reader's entry does not move that reader (tests/test_changelog_reader.py; the guard that no
test reads the file by position is tests/test_changelog_read_by_name.py).

The first public release holds, below its own entries, what was written for the internal versions that were never
published, each under a line "**Internal version <version>, <date>**". Such a part is read as a section of its own, by
the name "internal <version>"; the release's name gives its own entries, from its heading to the first such line.

Every function takes `path`, the CHANGELOG by default, so a test can read a copy."""
import re
from pathlib import Path
from typing import List, Optional

PATH = Path(__file__).resolve().parents[1] / "docs" / "CHANGELOG.md"
_SECTION = re.compile(r"(?m)^(?:## \[([^\]]+)\]|\*\*Internal version ([^,*]+), [^*\n]+\*\*)")
INTERNAL = "internal "
_SUBSECTION = re.compile(r"(?m)^### ")


def text(path: Optional[Path] = None) -> str:
    """The whole file"""
    return (PATH if path is None else Path(path)).read_text(encoding="utf-8")


def _sections(path: Optional[Path]) -> List[tuple]:
    """(name, text) of each section and of each part of an internal version, in the file's order; a text runs from its
    heading (or its line "**Internal version ...**") to the next one"""
    whole = text(path)
    heads = list(_SECTION.finditer(whole))
    ends = [head.start() for head in heads[1:]] + [len(whole)]
    return [(head.group(1) or INTERNAL + head.group(2), whole[head.start():end].rstrip("\n") + "\n")
            for head, end in zip(heads, ends)]


def versions(path: Optional[Path] = None) -> List[str]:
    """The sections' versions in the file's order: "Unreleased", then the releases, newest first"""
    return [version for version, _ in _sections(path) if not version.startswith(INTERNAL)]


def internal_versions(path: Optional[Path] = None) -> List[str]:
    """The internal versions whose entries the first public release holds, in the file's order, newest first"""
    return [name[len(INTERNAL):] for name, _ in _sections(path) if name.startswith(INTERNAL)]


def releases(path: Optional[Path] = None) -> List[str]:
    """The released versions, newest first ([Unreleased] left out wherever it stands)"""
    return [version for version in versions(path) if version != "Unreleased"]


def section(version: str, path: Optional[Path] = None) -> str:
    """The section of that version, or the part of that internal version ("internal 0.1.3"), its heading line included
    (KeyError when the file has none)"""
    for name, body in _sections(path):
        if name == version:
            return body
    raise KeyError(f"docs/CHANGELOG.md has no section [{version}]")


def _parts(body: str, heading: str) -> List[str]:
    """The text under each `### <heading>` of a section, to the next `### ` (its `#### ` groups included), trimmed"""
    chunks = _SUBSECTION.split(body)[1:]
    return [chunk.split("\n", 1)[1].strip("\n") if "\n" in chunk else "" for chunk in chunks
            if chunk.split("\n", 1)[0].rstrip() == heading]


def subsection(version: str, heading: str, path: Optional[Path] = None) -> str:
    """The text under `### <heading>` of that version's section ("" when the section has no such subsection)"""
    return "\n".join(_parts(section(version, path), heading))


def since(release: str, heading: Optional[str] = None, path: Optional[Path] = None) -> str:
    """Every section above the release or the internal version named (the newer ones and [Unreleased]), joined; with a
    heading, the text of each such subsection of them, newest first: an entry is found whether it stands under
    [Unreleased] or has been moved into a release cut since (KeyError when the file has no section of that release)"""
    above = []
    for name, body in _sections(path):
        if name == release:
            return "\n".join(above)
        above.extend([body] if heading is None else _parts(body, heading))
    raise KeyError(f"docs/CHANGELOG.md has no section [{release}]")


def entries(block: str) -> List[str]:
    """The entries (`- ` items, each with its continuation lines) of a text the functions above return"""
    found = []
    for line in block.splitlines():
        if line.startswith("- "):
            found.append([line])
        elif found and found[-1] is not None and line[:1].isspace() and line.strip():
            found[-1].append(line)  # a continuation line, indented
        elif found and found[-1] is not None:
            found.append(None)  # a blank line, a heading or text ends the entry
    return ["\n".join(item) for item in found if item is not None]


def entry(first_words: str, version: Optional[str] = None, heading: Optional[str] = None,
          path: Optional[Path] = None) -> str:
    """The one entry that begins with those words, in the version's section (every section by default) and under the
    heading (every subsection by default); LookupError when no entry or more than one begins so"""
    bodies = [body for name, body in _sections(path) if version is None or name == version]
    blocks = bodies if heading is None else [part for body in bodies for part in _parts(body, heading)]
    found = [item for block in blocks for item in entries(block) if item[2:].startswith(first_words)]
    if len(found) != 1:
        raise LookupError(f"{len(found)} entries of docs/CHANGELOG.md begin with {first_words!r}")
    return found[0]
