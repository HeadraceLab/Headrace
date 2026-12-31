"""The precision of the identity harness's announcement of stream weights-a (tests/conformance/announced.json): the
designer's wording A of 2026-12-08 (his answer 3 (i)) changes the weights' sentence in the instructions line of every
mcp.out of the 42 copies, and in nine of them the room it gives back lets the cycles sentence's long form in. The
copies send one of three shapes of the line (the cycles sentence at level error, 17 copies; at level warning, 16; the
long form of the family levels, 9), and the matcher sees no adjacency, so there is one entry per shape naming its
copies alone (the look's M1 of 2026-12-08): a copy whose cycles sentence changes beside the weights' sentence is
stray. Each pattern is one whole instructions line with every character fixed but the directory. The entry is read through
conformance.announced.entry_or_skip (merge-to-main empties announced.json, so on main the tests skip)."""
from conformance import announced

SHAPES = {"error": "weights-a-sentence-harness-error", "warning": "weights-a-sentence-harness-warning",
          "family": "weights-a-sentence-harness-family"}
# The real lines of copies chi and Alamofire as the harness holds them, main 5464d09d (lead-5464d09d) and the head
# 2389f62e of this stream (lead-2389f62e), environment ts3.12; chi sends the cycles sentence at level error, clap at
# level warning, Alamofire in its long family form
CHI_MAIN = (
    '    "instructions": "Headrace checks this project (.../claude-work/infra/identity/work/work.<RUN>/ts3.'
    '12/chi) against the built-in default rules (no rules file was found).\\nRules files are written by ha'
    'nd (headrace rules check validates them).\\nLayers: views (src/views/**) must not depend on repositorie'
    's; services (src/services/**) must not depend on views; repositories (src/repositories/**) must not '
    'depend on views, services; models (src/models/**) has no forbidden dependencies.\\nNone of these buil'
    't-in default layers matches a file of this project, so no layer rule applies; run headrace init to wri'
    'te layers for it.\\nSize limits: 500 lines per file, 50 lines per function, 20 methods per class.\\nA '
    'check passes when it has no error-level violation and its risk score is below 60. Risk score: 30 poi'
    'nts per error, 10 per warning, 5 per info (a duplicate body at info 0, duplicate names at most 20 to'
    'gether), capped at 100; score_points gives the points per type.\\nDangerous-call patterns (forbidden_'
    'patterns.dangerous_calls): off. Unused imports check (unused_imports.enabled): off. New dependency c'
    'ycles (dependency_cycles.enabled): on, at level error (dependency_cycles.severity).\\nWorkflow: check'
    ' code with pre_flight_check before writing it, write the file with safe_write, and call explain_viol'
    'ation to understand a violation. This summary gives the rules as they were read when the session sta'
    'rted; enforcement_status says whether the rules file has changed since.",')
CHI_HEAD = (
    '    "instructions": "Headrace checks this project (.../claude-work/infra/identity/work/work.<RUN>/ts3.'
    '12/chi) against the built-in default rules (no rules file was found).\\nRules files are written by ha'
    'nd (headrace rules check validates them).\\nLayers: views (src/views/**) must not depend on repositorie'
    's; services (src/services/**) must not depend on views; repositories (src/repositories/**) must not '
    'depend on views, services; models (src/models/**) has no forbidden dependencies.\\nNone of these buil'
    't-in default layers matches a file of this project, so no layer rule applies; run headrace init to wri'
    'te layers for it.\\nSize limits: 500 lines per file, 50 lines per function, 20 methods per class.\\nA '
    'check passes when it has no error-level violation and its risk score is below 60. Risk score: error '
    '30, warning 10, info 5 (a duplicate body at info 0, duplicate names at most 20 together), cap 100; s'
    'core_points: points per type.\\nDangerous-call patterns (forbidden_patterns.dangerous_calls): off. Un'
    'used imports check (unused_imports.enabled): off. New dependency cycles (dependency_cycles.enabled):'
    ' on, at level error (dependency_cycles.severity).\\nWorkflow: check code with pre_flight_check before'
    ' writing it, write the file with safe_write, and call explain_violation to understand a violation. T'
    'his summary gives the rules as they were read when the session started; enforcement_status says whet'
    'her the rules file has changed since.",')
ALAMOFIRE_MAIN = (
    '    "instructions": "Headrace checks this project (.../infra/identity/work/work.<RUN>/ts3.12/Alamofire'
    ') against the built-in default rules (no rules file was found).\\nRules files are written by hand (lo'
    'omex rules check validates them).\\nLayers: views (src/views/**) must not depend on repositories; ser'
    'vices (src/services/**) must not depend on views; repositories (src/repositories/**) must not depend'
    ' on views, services; models (src/models/**) has no forbidden dependencies.\\nNone of these built-in d'
    'efault layers matches a file of this project, so no layer rule applies; run headrace init to write lay'
    'ers for it.\\nSize limits: 500 lines per file, 50 lines per function, 20 methods per class.\\nA check '
    'passes when it has no error-level violation and its risk score is below 60. Risk score: 30 points pe'
    'r error, 10 per warning, 5 per info (a duplicate body at info 0, duplicate names at most 20 together'
    '), capped at 100; score_points gives the points per type.\\nDangerous-call patterns (forbidden_patter'
    'ns.dangerous_calls): off. Unused imports check (unused_imports.enabled): off. New dependency cycles '
    '(dependency_cycles.enabled): on, family levels (dependency_cycles.severity).\\nWorkflow: check code w'
    'ith pre_flight_check before writing it, write the file with safe_write, and call explain_violation t'
    'o understand a violation. This summary gives the rules as they were read when the session started; e'
    'nforcement_status says whether the rules file has changed since.",')
ALAMOFIRE_HEAD = (
    '    "instructions": "Headrace checks this project (.../infra/identity/work/work.<RUN>/ts3.12/Alamofire'
    ') against the built-in default rules (no rules file was found).\\nRules files are written by hand (lo'
    'omex rules check validates them).\\nLayers: views (src/views/**) must not depend on repositories; ser'
    'vices (src/services/**) must not depend on views; repositories (src/repositories/**) must not depend'
    ' on views, services; models (src/models/**) has no forbidden dependencies.\\nNone of these built-in d'
    'efault layers matches a file of this project, so no layer rule applies; run headrace init to write lay'
    'ers for it.\\nSize limits: 500 lines per file, 50 lines per function, 20 methods per class.\\nA check '
    'passes when it has no error-level violation and its risk score is below 60. Risk score: error 30, wa'
    'rning 10, info 5 (a duplicate body at info 0, duplicate names at most 20 together), cap 100; score_p'
    'oints: points per type.\\nDangerous-call patterns (forbidden_patterns.dangerous_calls): off. Unused i'
    'mports check (unused_imports.enabled): off. New dependency cycles (dependency_cycles.enabled): on, a'
    't level set per language family (dependency_cycles.severity), other values per language (headrace rule'
    's check --families).\\nWorkflow: check code with pre_flight_check before writing it, write the file w'
    'ith safe_write, and call explain_violation to understand a violation. This summary gives the rules a'
    's they were read when the session started; enforcement_status says whether the rules file has change'
    'd since.",')
CLAP_MAIN = (
    '    "instructions": "Headrace checks this project (.../claude-work/infra/identity/work/work.<RUN>/ts3.'
    '12/clap) against the built-in default rules (no rules file was found).\\nRules files are written by h'
    'and (headrace rules check validates them).\\nLayers: views (src/views/**) must not depend on repositori'
    'es; services (src/services/**) must not depend on views; repositories (src/repositories/**) must not'
    ' depend on views, services; models (src/models/**) has no forbidden dependencies.\\nNone of these bui'
    'lt-in default layers matches a file of this project, so no layer rule applies; run headrace init to wr'
    'ite layers for it.\\nSize limits: 500 lines per file, 50 lines per function, 20 methods per class.\\nA'
    ' check passes when it has no error-level violation and its risk score is below 60. Risk score: 30 po'
    'ints per error, 10 per warning, 5 per info (a duplicate body at info 0, duplicate names at most 20 t'
    'ogether), capped at 100; score_points gives the points per type.\\nDangerous-call patterns (forbidden'
    '_patterns.dangerous_calls): off. Unused imports check (unused_imports.enabled): off. New dependency '
    'cycles (dependency_cycles.enabled): on, at level warning (dependency_cycles.severity).\\nWorkflow: ch'
    'eck code with pre_flight_check before writing it, write the file with safe_write, and call explain_v'
    'iolation to understand a violation. This summary gives the rules as they were read when the session '
    'started; enforcement_status says whether the rules file has changed since.",')
CLAP_HEAD = (
    '    "instructions": "Headrace checks this project (.../claude-work/infra/identity/work/work.<RUN>/ts3.'
    '12/clap) against the built-in default rules (no rules file was found).\\nRules files are written by h'
    'and (headrace rules check validates them).\\nLayers: views (src/views/**) must not depend on repositori'
    'es; services (src/services/**) must not depend on views; repositories (src/repositories/**) must not'
    ' depend on views, services; models (src/models/**) has no forbidden dependencies.\\nNone of these bui'
    'lt-in default layers matches a file of this project, so no layer rule applies; run headrace init to wr'
    'ite layers for it.\\nSize limits: 500 lines per file, 50 lines per function, 20 methods per class.\\nA'
    ' check passes when it has no error-level violation and its risk score is below 60. Risk score: error'
    ' 30, warning 10, info 5 (a duplicate body at info 0, duplicate names at most 20 together), cap 100; '
    'score_points: points per type.\\nDangerous-call patterns (forbidden_patterns.dangerous_calls): off. U'
    'nused imports check (unused_imports.enabled): off. New dependency cycles (dependency_cycles.enabled)'
    ': on, at level warning (dependency_cycles.severity).\\nWorkflow: check code with pre_flight_check bef'
    'ore writing it, write the file with safe_write, and call explain_violation to understand a violation'
    '. This summary gives the rules as they were read when the session started; enforcement_status says w'
    'hether the rules file has changed since.",')
OLD = 'Risk score: 30 points per error, 10 per warning, 5 per info (a duplicate body at info 0, duplicate names at most 20 together), capped at 100; score_points gives the points per type.'
NEW = 'Risk score: error 30, warning 10, info 5 (a duplicate body at info 0, duplicate names at most 20 together), cap 100; score_points: points per type.'
SHORT_CYCLES = 'on, family levels (dependency_cycles.severity).'


ERROR, WARNING = "on, at level error (dependency_cycles.severity).", "on, at level warning (dependency_cycles.severity)."
FAMILY = ("on, at level set per language family (dependency_cycles.severity), other values per language (headrace rules "
          "check --families).")


def _entries() -> list:
    return [announced.entry_or_skip(name) for name in SHAPES.values()]


def _stray(key: str, before: str, after: str) -> list:
    """The stray lines of a change of the harness output key, by the entries that name it (as the classifier reads them)"""
    return announced.stray_lines(before + "\n", after + "\n", announced.matching(key, _entries(), announced.HARNESS))


def test_the_entries_allow_the_real_pair_of_each_shape():
    assert _stray("ts3.12/chi/mcp.out", CHI_MAIN, CHI_HEAD) == []
    assert _stray("py3.12/clap/mcp.out", CLAP_MAIN, CLAP_HEAD) == []
    assert _stray("ts3.12/Alamofire/mcp.out", ALAMOFIRE_MAIN, ALAMOFIRE_HEAD) == []


def test_the_entries_allow_no_other_change_of_the_instructions():
    """A pair whose pass rule changes besides the sentence, a new line that keeps the old sentence and changes
    something else, a new line whose cycles sentence goes long while the weights stay, and a new line with another
    weight or cap are each stray"""
    chi = "ts3.12/chi/mcp.out"
    assert _stray(chi, CHI_MAIN, CHI_HEAD.replace("is below 60.", "is below 90.", 1)) != []
    assert _stray(chi, CHI_MAIN, CHI_MAIN.replace("is below 60.", "is below 90.", 1)) != []
    assert _stray("ts3.12/Alamofire/mcp.out", ALAMOFIRE_MAIN, ALAMOFIRE_HEAD.replace(NEW, OLD, 1)) != []
    assert _stray(chi, CHI_MAIN, CHI_HEAD.replace("error 30", "error 31", 1)) != []
    assert _stray(chi, CHI_MAIN, CHI_HEAD.replace("cap 100", "cap 90", 1)) != []


def test_a_copy_whose_cycles_sentence_changes_beside_the_weights_is_stray():
    """The look's M1: each copy is named by the entry of its own shape alone, so a change of its cycles level (or of
    the form of the sentence) made beside the weights' sentence is stray"""
    assert _stray("ts3.12/chi/mcp.out", CHI_MAIN, CHI_HEAD.replace(ERROR, WARNING, 1)) != []
    assert _stray("ts3.12/chi/mcp.out", CHI_MAIN, CHI_HEAD.replace(ERROR, FAMILY, 1)) != []
    assert _stray("py3.12/clap/mcp.out", CLAP_MAIN, CLAP_HEAD.replace(WARNING, ERROR, 1)) != []
    assert _stray("py3.12/clap/mcp.out", CLAP_MAIN, CLAP_HEAD.replace("level warning", "level info", 1)) != []
    assert _stray("ts3.12/Alamofire/mcp.out", ALAMOFIRE_MAIN, ALAMOFIRE_HEAD.replace(FAMILY, ERROR, 1)) != []


def test_each_copy_is_named_by_the_entry_of_its_shape_alone_and_no_other_output():
    for key, shape in (("ts3.12/chi/mcp.out", "error"), ("py3.12/clap/mcp.out", "warning"),
                       ("py3.12/Alamofire/mcp.out", "family")):
        assert [entry["id"] for entry in announced.matching(key, _entries(), announced.HARNESS)] == [SHAPES[shape]]
    assert not announced.matching("ts3.12/chi/rules.out", _entries(), announced.HARNESS)
    assert not announced.matching("ts3.12/a-copy-not-of-the-42/mcp.out", _entries(), announced.HARNESS)


# The conformance suite's instructions (scripts/outputs_diff.py against main f8a23172): the pass line of 22 outputs
# changes by the sentence alone; in two (state:opinion, state:unloadable) the room it gives back lets the cycles
# sentence in and the pointer go (a second entry, of those two alone)
SUITE = "weights-a-sentence-suite"
ROOM = "weights-a-room-given-back-suite"
PASS = "A check passes when it has no error-level violation and its risk score is below 60. "
SWITCHES = ("Dangerous-call patterns (forbidden_patterns.dangerous_calls): off. Unused imports check "
            "(unused_imports.enabled): off.")
CYCLES = " New dependency cycles (dependency_cycles.enabled): on, at level error (dependency_cycles.severity)."
POINTER = "For the rest: headrace rules check --families and enforcement_status."


def _suite_stray(key: str, before: str, after: str) -> list:
    entries = announced.matching(key, [announced.entry_or_skip(SUITE), announced.entry_or_skip(ROOM)])
    return announced.stray_lines(before, after, entries)


def test_the_suite_entries_allow_the_real_changes_and_no_other():
    old, new = PASS + OLD + "\n", PASS + NEW + "\n"
    assert _suite_stray("plain|other|instructions", old, new) == []
    assert _suite_stray("plain|other|instructions", old, new.replace("below 60", "below 90")) != []
    unloadable = (old + SWITCHES + "\n" + POINTER + "\n", new + SWITCHES + CYCLES + "\n")
    assert _suite_stray("state:unloadable|other|instructions", *unloadable) == []
    switches_on = SWITCHES.replace("dangerous_calls): off.", "dangerous_calls): on.", 1)
    opinion = (old + switches_on + "\n" + POINTER + "\n", new + switches_on + CYCLES + "\n")
    assert _suite_stray("state:opinion|other|instructions", *opinion) == []
    # the room entry's lines fix the cycles sentence's level (the look's M1, its r06)
    assert _suite_stray("state:opinion|other|instructions", opinion[0],
                        opinion[1].replace("at level error", "at level warning", 1)) != []
    assert _suite_stray("state:unloadable|other|instructions", unloadable[0],
                        unloadable[1].replace("at level error", "at level warning", 1)) != []
    # the room given back is the two outputs' alone: another output that loses the pointer is stray
    assert _suite_stray("plain|other|instructions", *unloadable) != []
    assert not announced.matching("plain|other|check", [announced.entry_or_skip(SUITE)])
