"""The agreement of the two readings of the JavaScript/TypeScript class-method note on a corpus of real classes (queue
row AZ14-1, condition 3 of the designer's answer 1 of 2026-12-04): the own reader (core_function_shapes.js_class_method,
the note without the tree-sitter extra) against the syntax tree (the class walk's records, the note with it).

The corpus is not in the repository: it is built from the class members of real files, as the review of shape-readers
built it (round 3, point 1 (a)): tree-sitter cuts every member out of the class bodies of the listed .js/.ts files;
groups of two or three random members (a fixed seed) are written as classes without semicolons, plain, with a line
break added or moved at each token boundary of the first member's last line and the last member's first line, and
joined on one line. A class the grammar reads with an error is left out. The forms on which the readings disagree are
the constructed samples of tests/test_shape_readers.py (JS_KNOWN_CORNERS, named expected failures of the own reader).

Run where the reference copies are, with the tree-sitter extra (the figure of 2026-12-03 and 2026-12-04: TypeScript
13,667 of 13,935 classes, 98.1 %; JavaScript 13,781 of 13,781):

    python tests/conformance/js_class_agreement.py --seed 20261203 --groups 1500 --files <list> [--show N]

The list holds one file per line; a relative path is read from the repository's root."""
import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[2]
_ATOMIC = {"string", "template_string", "regex", "comment", "string_fragment"}
_METHODS = {"method_definition"}


def _leaves(node):
    if node.child_count == 0 or node.type in _ATOMIC:
        yield node
        return
    for child in node.children:
        yield from _leaves(child)


def members_of(path: Path, parsers) -> List[Dict]:
    """The members of the class bodies of a file: their kind, text (a trailing ; dropped) and the token boundaries of
    their first and last lines"""
    try:
        source = path.read_bytes()
    except OSError:
        return []
    if len(source) > 300_000 or b"\n" not in source[:5000]:
        return []
    tree = parsers["typescript" if path.name.endswith(".ts") else "javascript"].parse(source)
    found, pending = [], [tree.root_node]
    while pending:
        node = pending.pop()
        if node.type == "class_body":
            for member in node.named_children:
                if member.type == "comment" or member.has_error:
                    continue
                text = source[member.start_byte:member.end_byte].decode("utf-8", "replace")
                if text.rstrip().endswith(";"):
                    text = text.rstrip()[:-1].rstrip()
                if len(text) > 1500 or not text.strip():
                    continue
                encoded = len(text.encode())
                leaves = [leaf for leaf in _leaves(member) if leaf.end_byte <= member.start_byte + encoded]
                head = source[member.start_byte:member.start_byte + encoded]

                def offset(at, base=member.start_byte, head=head):
                    return len(head[:at - base].decode("utf-8", "replace"))
                pairs = list(zip(leaves, leaves[1:]))
                first, last = member.start_point[0], member.end_point[0]
                found.append({"kind": member.type, "text": text,
                              "first": sorted({offset(a.end_byte) for a, b in pairs
                                               if a.end_point[0] == first and b.start_point[0] == first}),
                              "last": sorted({offset(a.end_byte) for a, b in pairs
                                              if a.end_point[0] == last and b.start_point[0] == last})})
        pending.extend(node.children)
    return found


def corpus(files: List[Path], seed: int, groups: int, parsers) -> List[Dict]:
    """The classes built from the members of the files (the review's realgen.py, the same order of random draws)"""
    pool: Dict[str, List[Dict]] = {"javascript": [], "typescript": []}
    for path in files:
        family = "typescript" if path.name.endswith(".ts") else "javascript"
        members = members_of(path, parsers)
        pool[family].extend(members)
        if family == "typescript":  # a TypeScript member that is valid JavaScript joins the JavaScript pool too
            for member in members:
                if not parsers["javascript"].parse(("class A {\n  " + member["text"] + "\n}\n").encode()).root_node.has_error:
                    pool["javascript"].append(dict(member, kind=member["kind"].replace("public_field_definition",
                                                                                         "field_definition")))
    draw = random.Random(seed)
    classes: List[Dict] = []

    def pick(family, bias):
        want = draw.random() < bias
        for _ in range(50):
            member = draw.choice(pool[family])
            if (member["kind"] in _METHODS) == want:
                return member
        return draw.choice(pool[family])

    def emit(family, how, code):
        classes.append({"id": len(classes), "family": family, "how": how, "code": code})

    for _ in range(groups):
        family = "javascript" if draw.random() < 0.4 else "typescript"
        if not pool[family]:  # a small corpus may hold one family only (the draws of a full one are unchanged)
            continue
        size = 2 if draw.random() < 0.7 else 3
        members = [pick(family, 0.15)] + [pick(family, 0.35) for _ in range(size - 2)] + [pick(family, 0.55)]
        body = "\n  ".join(member["text"] for member in members[:-2])
        before = "class A {\n  " + (body + "\n  " if body else "")
        a, b = members[-2], members[-1]
        emit(family, "plain", before + a["text"] + "\n  " + b["text"] + "\n}\n")
        for at in a["last"]:
            if 0 < at < len(a["text"]):
                broken = a["text"][:at].rstrip() + "\n    " + a["text"][at:].lstrip()
                emit(family, "add-first", before + broken + "\n  " + b["text"] + "\n}\n")
                emit(family, "move-first", before + broken + " " + b["text"] + "\n}\n")
        for at in b["first"]:
            if 0 < at < len(b["text"]):
                broken = b["text"][:at].rstrip() + "\n    " + b["text"][at:].lstrip()
                emit(family, "add-second", before + a["text"] + "\n  " + broken + "\n}\n")
                emit(family, "move-second", before + a["text"] + " " + broken + "\n}\n")
        emit(family, "join", before + a["text"] + " " + b["text"] + "\n}\n")
    return classes


def readings(item: Dict, parsers):
    """(the own reader's answer, the tree's answer) of a class, the tree's None where the grammar reads an error"""
    from headrace.core_function_shapes import js_class_method
    from headrace.ts_class_walk import class_records
    source = item["code"].encode("utf-8")
    tree = parsers[item["family"]].parse(source)
    if tree.root_node.has_error:
        return js_class_method(item["code"]), None
    records = class_records(tree.root_node, item["family"], source, "corpus" + (".ts" if item["family"] == "typescript"
                                                                               else ".js"))
    return js_class_method(item["code"]), any(record["bodies"] for record in records)


def main(argv=None) -> int:
    sys.path.insert(0, str(ROOT / "src"))
    arguments = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    arguments.add_argument("--seed", type=int, default=20261203)
    arguments.add_argument("--groups", type=int, default=1500)
    arguments.add_argument("--files", required=True, help="a list of .js/.ts files, one per line")
    arguments.add_argument("--show", type=int, default=0, help="print this many disagreeing classes")
    options = arguments.parse_args(argv)
    from headrace import tree_sitter_parser
    parsers = tree_sitter_parser.TreeSitterParser(use_worker=False)._parsers
    if not {"javascript", "typescript"} <= set(parsers):
        print("the tree-sitter extra is not installed: no figure", file=sys.stderr)
        return 2
    lines = [line.strip() for line in Path(options.files).read_text(encoding="utf-8").splitlines() if line.strip()]
    files = [path if path.is_absolute() else ROOT / path for path in map(Path, lines)]
    counts: Counter = Counter()
    disagreeing = []
    for item in corpus(files, options.seed, options.groups, parsers):
        own, tree = readings(item, parsers)
        if tree is None:
            continue
        counts[(item["family"], "read")] += 1
        counts[(item["family"], "agree")] += own == tree
        if own != tree:
            disagreeing.append(dict(item, own=own, tree=tree))
    for family in ("typescript", "javascript"):
        read, agree = counts[(family, "read")], counts[(family, "agree")]
        share = 100.0 * agree / read if read else 0.0
        print(f"{family}: the readings agree on {agree:,} of {read:,} classes ({share:.1f} %)")
    for item in sorted(disagreeing, key=lambda row: len(row["code"]))[:options.show]:
        print(json.dumps(item))
    return 0


if __name__ == "__main__":
    sys.exit(main())
