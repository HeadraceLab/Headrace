"""The keys of .headrace/enforcement.json (stage S0, brief b; brief cfg of 2026-11-23, item 1): the rows of the table of
keys (src/headrace/config_keys.py) whose files column holds enforcement.json, the enforcement section (which rules.yaml
may hold too) and safe_write (enforcement.json alone). The list adds only what the table does not hold: the keys
whose reading shows in an effect, and the entry a rule's key is written into.

How the table's rows were checked (b324e59d, S0): the readers of the file, config_enforcement.py
(_read_enforcement_section, load_enforcement_config, rule_problem, rule_blocking), config_enforcement_keys.py (the
rule's keys and safe_write), enforcement.py (_rule_from_config, EnforcementLayer.DEFAULT_RULES) and
enforcement_policy.py (_allowed_extensions: safe_write.allow_extensions, read from enforcement.json alone);
cli_rules.py (ENFORCEMENT_TOP_LEVEL_KEYS); CONFIG.md section 8 (the full example, the Fields table of
enforcement.rules, the table of the default rules). tests/test_conformance_enforcement_keys.py finds the keys again
from the source, from what init writes and from the documents."""
from headrace.config_keys import DEFAULT_ENFORCEMENT_RULES, ENFORCEMENT_FILE, KEY_PATHS, REQUIRED, RULE_POSITION, ROWS as TABLE

ROWS = tuple(key for key in TABLE if ENFORCEMENT_FILE in key.files)
BY_PATH = {key.path: key for key in ROWS}
DEFAULT_RULES = DEFAULT_ENFORCEMENT_RULES
# The levels a key can be written at: the top level, the two sections, and a rule
LEVELS = tuple(sorted({key.path.rsplit(".", 1)[0] if "." in key.path else "" for key in ROWS}))
# The keys whose reading shows only in an effect as well: safe_write and its allow_extensions are read by the write
# policy (enforcement_policy._allowed_extensions)
SHOWN_BY_EFFECT = ("safe_write", "safe_write.allow_extensions")
# A rule with its required key and its name (which falls back to the rule's position), the entry a rule's key is
# written into
RULE = {"name": "strict", "check_type": "pre-write"}
assert set(RULE) == {key.path.rsplit(".", 1)[1] for key in ROWS if key.default in (REQUIRED, RULE_POSITION)}
assert set(BY_PATH) <= KEY_PATHS


def leaf(path: str) -> str:
    return path.rsplit(".", 1)[-1]
