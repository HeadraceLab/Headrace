"""Assertion 2 of guard 1's grid (one count): the files that do not pass, the files checked, the files not checked by
kind and the findings by level are the same number wherever a directory output says them, pre-commit's closing line
over the same files included; the trend's files_over_limit is the number of files with a file-length finding.

A reader that reads nothing where the output must say a count is a failure, never a skip (the lead's ruling M1 on
the review of 2026-11-30): every place says how many files do not pass, every place with fields says the files
checked and not checked."""
import json
from pathlib import Path
from typing import Dict, List

from conformance.entry_calls import cli, git_staged
from conformance.state_readers import closing_line, counts
from conformance.states import build_state

FACTS = ("failing", "checked", "not_checked", "findings")


def others(base: Path, state: str, files) -> Dict:
    """pre-commit over the files check <dir> lists, staged, and the size trend, on a copy of their own"""
    root = build_state(base, state)
    git_staged(root, ".headrace", forced=tuple(files))
    return {"cli.pre-commit": cli(root, "pre-commit", "--staged")[1],
            "trend": cli(root, "trend", "--format", "json", ".")[1]}


def readings(run: Dict, extra: Dict) -> Dict[str, Dict]:
    found: Dict[str, Dict] = {}
    for entry, output in run["directory"].items():
        found.update(counts(entry, output))
    found.update(counts("cli.pre-commit", closing_line(extra["cli.pre-commit"])))
    return found


def one_count(run: Dict, state: str, extra: Dict) -> List[str]:
    read = readings(run, extra)
    wrong = [f"assertion 2 (one count): {place} says no count of the files that do not pass"
             for place, value in read.items() if "failing" not in value]
    wrong += [f"assertion 2 (one count): {place} gives no {fact}" for place, value in read.items()
              if place.endswith(":fields") for fact in ("checked", "not_checked") if fact not in value]
    for fact in FACTS:
        values = {place: value[fact] for place, value in read.items() if fact in value}
        if len({json.dumps(value, sort_keys=True) for value in values.values()}) > 1:
            wrong.append(f"assertion 2 (one count): {fact} differs: {values}")
    answer = run["directory"]["cli.check.json"]
    over = {item["file"] for item in answer.get("violations", []) if item.get("rule_id") == "size.max_file_lines"}
    trend = json.loads(extra["trend"])
    if not trend or trend[-1].get("files_over_limit") != len(over):
        wrong.append(f"assertion 2 (one count): trend files_over_limit "
                     f"{trend[-1].get('files_over_limit') if trend else None}, check {len(over)}")
    return wrong
