"""
Config lint nesting - rules check's warning on a level of nesting that nothing uses (the designer's answer 24; design
design-nesting-and-detection section 1, the case of size.severity: {nesting: ...} with no limit, reply 8 item 7)

size.severity may set the kind nesting at three levels (the shared size section, a family's, an entry of the per-path
list); when no level sets size.max_nesting, no nesting check is made and the level has no effect.
"""

from typing import Dict, Iterator, Optional, Tuple

from .checkers.size import entry_source

NOT_SET = "has no effect: size.max_nesting is not set"


def _levels(config: Dict, family_files: Dict[str, str]) -> Iterator[Tuple[str, Dict, Optional[str]]]:
    """(the name of the place, its size settings, the family file it is read from or None) of every level of the
    normalized rules that holds size keys; a family read from its family file is named as the other lines name a
    key of that file ("rules file .headrace/rules.go.yaml: size...")"""
    size = config.get("size") if isinstance(config.get("size"), dict) else {}
    yield "size", size, None
    for family, rules in (config.get("languages") or {}).items():
        if isinstance(rules, dict) and isinstance(rules.get("size"), dict):
            shown = family_files.get(family)
            yield (f"rules file {shown}: size" if shown else f"languages.{family}.size"), rules["size"], shown
    for entry in size.get("overrides") or []:
        if isinstance(entry, dict) and "pattern" in entry:
            yield entry_source(entry["pattern"]), entry, None


def lint_nesting_level(config: Dict, add, family_files: Optional[Dict[str, str]] = None) -> None:
    """A warning for each level that sets the kind nesting of size.severity when no level sets size.max_nesting;
    family_files: family -> the shown path of the family file its rules are read from (the finding's file)"""
    levels = list(_levels(config, family_files or {}))
    if any("max_nesting" in settings for _, settings, _ in levels):
        return
    for place, settings, shown in levels:
        severity = settings.get("severity")
        if isinstance(severity, dict) and "nesting" in severity:
            prefix = f"{place}.severity" if place.endswith("size") else f"{place}: severity"
            add("warning", f"{prefix}.nesting {NOT_SET}", *([shown] if shown else []))
