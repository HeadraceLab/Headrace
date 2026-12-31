"""Projects whose dependency edges are cut, for the tests of the one note of the cut edges (ledger row N-258): files
with one Rust use tree past the limit of a statement each, one file with many of them, files with a use statement longer
than that limit, and a link that leads outside the project."""
import json
import os
import sys

# A use tree of 150 paths of 18 segments: it expands to more than 20,000 characters, the limit of a statement
TREE = "::".join(f"segment_{i:03d}" for i in range(18)) + "::{" + ", ".join(f"leaf{i}" for i in range(150)) + "}"
# A use statement longer than that limit as it is written
LONG_USE = "use" + " " * 20100 + "crate::other::Thing;\n"
CARGO = '[package]\nname = "p"\nversion = "0.1.0"\nedition = "2021"\n'
# Two files that import each other: one file cycle, whose suggestion carries the note of the cut edges
CYCLE = {"src/lib.rs": "pub mod x;\npub mod y;\n", "src/x.rs": "use crate::y::Y;\npub struct X;\n",
         "src/y.rs": "use crate::x::X;\npub struct Y;\n"}
COMMITS = {".headrace/rules.yaml": "dependency_cycles:\n  enabled: true\n  commits: true\n"}


def write(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def many_files(count, more=None):
    """count files src/m0.rs, src/m1.rs, ... with one use tree past the limit each, beside the cycle of CYCLE"""
    return {"Cargo.toml": CARGO, **CYCLE, **{f"src/m{index}.rs": f"use {TREE};\n" for index in range(count)},
            **(more or {})}


def one_file(count, more=None):
    """One file, src/a.rs, with count use trees past the limit, one on each line"""
    return {"Cargo.toml": CARGO, **CYCLE, "src/a.rs": f"use {TREE};\n" * count, **(more or {})}


def names(count):
    """The files many_files cuts, in the order of their names"""
    return sorted(f"src/m{index}.rs" for index in range(count))


def link_outside(root):
    """src/away.rs, a link to a file outside the project, which the scan lists and does not read"""
    outside = root.parent / "outside.rs"
    outside.write_text("pub fn f() {}\n", encoding="utf-8")
    os.symlink(outside, root / "src" / "away.rs")
    return root


def guard(root):
    from headrace import Headrace
    return Headrace(str(root), language="rust")


def cli(root, monkeypatch, capsys, *args):
    """(exit status, standard output, standard error) of headrace run in root with args"""
    from headrace.cli import main
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    code = main()
    said = capsys.readouterr()
    return code, said.out, said.err


def as_json(root, monkeypatch, capsys, *args):
    return json.loads(cli(root, monkeypatch, capsys, *args, "--format", "json")[1])


def tool(guard, name, **arguments):
    """The answer of the MCP tool name, with the notes the server adds (mcp_notes.with_notes)"""
    from headrace.mcp_notes import with_notes
    from headrace.tools import get_all_tools
    found = next(item for item in get_all_tools() if item.get_name() == name)
    return with_notes(name, guard, found.execute_tool(guard, arguments))


def objects(value):
    """Every mapping inside value, at any depth"""
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from objects(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from objects(item)
