"""The readers of guard 1's assertions: from each output of a check, the verdict of a file and the counts of a
directory, read with the program's own sentences (headrace.core_not_checked) turned into patterns.

verdict(entry, output, side): True (passes), False (does not pass) or None (the output gives no verdict of its own):
`go_ahead` of a structured answer, the exit code of `check` (0 passes), the verdict line of `report` (whose exit code
is no verdict); a write's answer is read by written().
counts(entry, output): {"failing": n, "not_checked": {kind: n}} as far as the output says them; one reading per
place, so that a sentence and a field of one output are compared too (keys "<entry>" and "<entry>:fields")."""
import re
from typing import Dict, Optional

_NUMBER = r"(\d+)"


def _pattern(template: str, **groups: str) -> "re.Pattern":
    """A program sentence as a pattern: the text escaped, each {name} replaced by its group"""
    parts = re.split(r"(\{\w+\})", template)
    return re.compile("".join(groups[part[1:-1]] if part.startswith("{") else re.escape(part) for part in parts))


def _sentences():
    from headrace.cli_rules_fold import ITEM
    from headrace.core_not_checked import NOT_CHECKED_COUNT
    return {"not_checked": _pattern(NOT_CHECKED_COUNT, files=r"(\d+) files?", kinds=r"([^)]*)"),
            "failing": re.compile(r"(\d+)(?: of \d+(?: checked)?)? files? do(?:es)? not pass"),
            # the files no check ran for that do not pass at threshold 0, said after their count (among_failing)
            "refused": re.compile(r", of which (\d+) do(?:es)? not pass at threshold"),
            "folded": _pattern(ITEM, count=r"(\d+)", what=r"(?:[^\n]*?)"),
            "passing": re.compile(r"(?:all \d+ checked files pass|checked file passes|✅)")}


def kinds_of(text: str) -> Optional[Dict[str, int]]:
    """{kind: n} of the first not-checked count in text, None when it has none"""
    found = _sentences()["not_checked"].search(text)
    if not found:
        return None
    return {kind.rsplit(" ", 1)[0]: int(kind.rsplit(" ", 1)[1]) for kind in found.group(2).split(", ")}


def failing_of(text: str) -> Optional[int]:
    """The files that do not pass as text counts them: the checked ones and the files no check ran for that do not
    pass at threshold 0 (said apart); 0 where it says that nothing was checked; None when text says no count"""
    from headrace.core_not_checked import NOTHING_CHECKED
    found, refused = _sentences()["failing"].search(text), _sentences()["refused"].search(text)
    if not found and not refused and NOTHING_CHECKED.split("{path}")[0] in text:
        return 0
    extra = int(refused.group(1)) if refused else 0
    if found:
        return int(found.group(1)) + extra
    return extra if _sentences()["passing"].search(text) else None


def _verdict_line(text: str) -> str:
    for line in text.splitlines():
        if "Verdict" in line:
            return line
    return ""


def verdict(entry: str, output, side: Dict) -> Optional[bool]:
    if isinstance(output, dict):
        return output["go_ahead"] if isinstance(output.get("go_ahead"), bool) else None
    if entry.startswith("cli.check."):
        return side.get("exit", [None])[-1] == 0
    if entry.startswith("cli.report."):
        line = _verdict_line(output)
        return False if "❌" in line else True if "✅" in line else None
    return None


def closed_by_rules(output) -> bool:
    """Whether an answer (a write's, or a sentence) is the refusal of every write while the rules file cannot be loaded
    (core_second_opinion_closed.RULES_NOT_LOADED; the lead's ruling of 2026-12-22 on the look k1a1-2: a rules file that
    is there and cannot be loaded, or whose presence cannot be told, closes every path of the project to the agent's
    writes, the sync writers and the exporters included, whatever the gate's switches say)"""
    import json
    from headrace.core_second_opinion_closed import RULES_NOT_LOADED
    words = RULES_NOT_LOADED.split("({reason}), ", 1)[1].split(";")[0]
    return words in (output if isinstance(output, str) else json.dumps(output))


def written(output) -> Optional[bool]:
    """Whether a write's answer says the file was written; None for a write the write policy or the file system
    refused before any check (actions "rejected" and "failed": an extension safe_write does not write, the directory
    of the second opinion's program, ...), which is no verdict"""
    if not isinstance(output, dict) or output.get("action") in (None, "rejected", "failed"):
        return None
    return output["action"] == "written"


_CHECKED = (re.compile(r"\d+ of (\d+) checked files?"), re.compile(r"all (\d+) checked files? pass"),
            re.compile(r"\d+ of (\d+) files? do(?:es)? not pass"))
_FINDINGS = re.compile(r"(\d+) errors?, (\d+) warnings?, (\d+) info")


def checked_of(text: str) -> Optional[int]:
    """The files checked as a sentence says them (none said: None)"""
    from headrace.core_not_checked import NOTHING_CHECKED
    for pattern in _CHECKED:
        found = pattern.search(text)
        if found:
            return int(found.group(1))
    if "checked file passes" in text:
        return 1
    return 0 if NOTHING_CHECKED.split("{path}")[0] in text else None


def findings_of(text: str) -> Optional[Dict[str, int]]:
    """{level: n} of a sentence "E errors, W warnings, I info"; None where it says none or counts against a baseline
    (its numbers are of the new findings, which a list of findings does not mark apart)"""
    found = _FINDINGS.search(text)
    if not found or "known" in text:
        return None
    return dict(zip(("error", "warning", "info"), map(int, found.groups())))


def closing_line(text: str) -> str:
    """pre-commit's closing line: its last line that gives a verdict"""
    lines = [line for line in text.splitlines() if line.startswith(("❌", "✅", "⏭️"))]
    return lines[-1] if lines else ""


def _fields(output: Dict, summary, shows_all: bool = True) -> Dict:
    """The counts a structured answer holds in its fields"""
    held = output.get("files_not_checked", summary.get("files_not_checked") if isinstance(summary, dict) else None)
    checked = output.get("files_checked", summary.get("files_checked") if isinstance(summary, dict) else None)
    fields = {key: value for key, value in (("checked", checked), ("not_checked", dict(held.get("by_kind", {}))
                                                                     if isinstance(held, dict) else None))
              if value is not None}
    if isinstance(output.get("files"), list):  # the summary detail lists the files that do not pass ("omitted")
        fields["failing"] = sum(1 for item in output["files"] if item.get("go_ahead") is False)
    if isinstance(summary, dict) and "failed_files" in summary:
        fields["failing"] = summary["failed_files"]
    if isinstance(output.get("violations"), list) and not isinstance(summary, dict) and shows_all:
        levels = [item.get("severity") for item in output["violations"] if isinstance(item, dict)]
        fields["findings"] = {level: levels.count(level) for level in ("error", "warning", "info")}
    return fields


def _shows_all(entry: str) -> bool:
    """Whether the directory entry point lists every finding (core_result_fields: "shows"), so that its list counts"""
    from headrace.core_result_fields import ALL, BY_NAME
    point = BY_NAME.get(("directory", entry))
    return point is not None and point.shows == ALL


def counts(entry: str, output) -> Dict[str, Dict]:
    """The readings of a directory output: {place: {fact: value}} for the sentence ("<entry>") and the fields
    ("<entry>:fields") of a structured answer, the text of another"""
    found: Dict[str, Dict] = {}
    if isinstance(output, dict):
        summary = output.get("summary")
        text = summary.get("verdict", "") if isinstance(summary, dict) else summary or ""
        found[entry] = _said(failing_of(text), kinds_of(text), checked_of(text), findings_of(text))
        found[f"{entry}:fields"] = _fields(output, summary, _shows_all(entry))
        return found
    if entry == "cli.check.text":
        listed = re.search(r"^Files that do not pass \((\d+)\)", output, re.M)
        failing = int(listed.group(1)) if listed else (0 if "Verdict: ✅" in output or "Verdict: ⏭️" in output
                                                      else None)
    elif entry == "cli.check.markdown":
        block = output.split("## Files that do not pass", 1)
        items = block[1].split("\n#", 1)[0] if len(block) > 1 else ""
        folded = _sentences()["folded"].search(items)
        failing = int(folded.group(1)) if folded else len(re.findall(r"^- ", items, re.M))
    elif entry == "cli.pre-commit" and output.startswith("⏭️"):
        failing = 0  # "no staged file was checked" (cli_not_checked)
    else:
        failing = failing_of(_verdict_line(output) if entry != "cli.pre-commit" else output)
    found[entry] = _said(failing, kinds_of(output), None, None)
    return found


def _said(failing, kinds, checked, findings) -> Dict:
    """The counts a place says (a place that says no count of a kind is not compared on it)"""
    return {key: value for key, value in (("failing", failing), ("not_checked", kinds), ("checked", checked),
                                          ("findings", findings)) if value is not None}
