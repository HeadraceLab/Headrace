"""The output syntaxes of Headrace (design K12, "one escape per output syntax", section 2, Fact B; the lead's ruling,
points 2 and 11): the shared table of the grid that the lines of K12 (E, G, Q, T, M) each test one syntax against.

Four lists, and the fixture they run on:
- SYNTAXES: each syntax a person or a program reads Headrace's output in, with the one escaper the design gives it
  (the target) and the escapers that write it today;
- ESCAPERS: every escaper of the table that exists today, (module, function) -> its syntax. A static guard
  (tests/test_output_syntaxes_conformance.py) fails when a module of src/headrace calls one of them and is not named
  for it in CALLERS, so a new caller of an escaper is a decision written here, not an accident;
- CALLERS: for each escaper, the modules other than its own that call it, each with its role: a writer of an output
  (it stays), or the line of K12 that takes the call away (a producer escaping a part of a sentence, Fact C; the line
  removes the row when it removes the call);
- OUTPUTS: every output, each with its syntaxes: the results' entry points derived from
  core_result_fields.ENTRY_POINTS (a new entry point gets its syntax from its name, and fails when its name gives
  none), and, written by hand, the outputs that are no result's (OTHER_OUTPUTS);
- the fixture project (write_fixture): its directories, files, layers, keys and values each carry one sentinel of
  SENTINELS, so that each syntax's grid can run an output on it and read it back with the syntax's own reader.

This module moves no output and imports nothing of the program at import time but core_result_fields."""
import ast
import os
from pathlib import Path
from typing import Dict, Iterable, List, NamedTuple, Optional, Set, Tuple

import yaml

# ---------- the syntaxes ----------

TERMINAL = "terminal"  # the text a terminal shows: standard output, standard error, the log's own handler
JSON = "json"  # the JSON of the command line, the API's dictionaries and the MCP answers
SARIF = "sarif"  # the SARIF log, built from the JSON answer (cli_sarif)
MARKDOWN = "markdown"  # check and report --format markdown
HTML = "html"  # report --format html and the RuleUI page
MERMAID = "mermaid"  # the diagrams
GLOB = "glob"  # a path glob written into a rules file (init, generate_rules)
YAML = "yaml"  # the YAML text of a rules file
COMMENT = "comment"  # the comment lines init writes into a rules file
VALUE = "value"  # a value quoted in a person's sentence
SECOND_OPINION = "second opinion"  # a second opinion's text and argument list (CONFIG.md, the second opinion's rule)
MCP = "mcp instructions"  # the MCP instructions (mcp_sections)
HOOKS = "hooks"  # the hook scripts headrace hooks install writes


class Syntax(NamedTuple):
    """A syntax: the one escaper the design gives it (module.function, None for a syntax with none of its own), the
    escapers that write it today (keys of ESCAPERS), and the reader a grid reads it back with, in words"""
    name: str
    target: Optional[str]
    today: Tuple[Tuple[str, str], ...]
    reader: str


SYNTAXES: Tuple[Syntax, ...] = (
    Syntax(TERMINAL, "headrace.visible.visible",
           (("headrace.visible", "visible"), ("headrace.visible", "visible_lines"),
            ("headrace.visible", "visible_char"), ("headrace.visible", "one_line")),
           "no hidden character, each string escaped once"),
    Syntax(JSON, "headrace.visible.visible (for Headrace's lines only, at the JSON exits); in the sentences of an MCP "
                 "tool answer, each name of the repository by headrace.visible.repository_name, where the sentence "
                 "is made (the designer's answer to question 17 of 2026-12-22: step one, generate_rules' notes, line Q; "
                 "step two, the other tools, not designed yet)", (),
           "fields and messages equal to the fixture's names; lines and notes equal to visible of the raw line, once; "
           "in generate_rules' MCP notes every quoted word a name of the fixture (unquoted, as repository_name shows it)"),
    Syntax(SARIF, None, (), "as JSON (built from the JSON answer)"),
    Syntax(MARKDOWN, "headrace.shown_markup.markdown_text, markdown_cell",
           (("headrace.cli_check_output", "_md_cell"),),
           "cells per row equal, no heading or link made of a name, the rendered text equal to the text line"),
    Syntax(HTML, "headrace.shown_markup.html_text",
           (("headrace.cli_report", "_html_escaped"), ("html", "escape")),
           "no element beyond Headrace's own"),
    Syntax(MERMAID, "headrace.visualization.mermaid_text, mermaid_label, mermaid_id",
           (("headrace.visualization", "mermaid_text"), ("headrace.visualization", "mermaid_label"),
            ("headrace.visualization", "mermaid_id"), ("headrace.graph_json", "_one_line"),
            ("headrace.graph_json", "safe_title"), ("headrace.graph_json", "_edge_label")),
           "one statement per line, every id \\w+"),
    Syntax(GLOB, "headrace.checkers.path_globs.literal_glob",
           (("headrace.checkers.path_globs", "literal_glob"),),
           "a round trip: each glob read by every reader of its key matches exactly the files meant"),
    Syntax(YAML, "headrace.rule_ui.dump_rules_yaml", (("headrace.rule_ui", "dump_rules_yaml"),),
           "every value reads back as it was"),
    Syntax(COMMENT, "headrace.cli_init.rules_comment",
           (("headrace.cli_init", "rules_comment"), ("headrace.cli_init", "shown_name")),
           "a value never ends a comment line"),
    Syntax(VALUE, "headrace.visible.shown_value", (("headrace.visible", "shown_value"),),
           "'value', cut, raw; the writer escapes the sentence"),
    Syntax(SECOND_OPINION, "headrace.visible.visible (the designer's answers: Q1 (c), one character rule for names and a "
                           "second opinion's text; Q5 (b), its text shown apart keeps every backslash doubled, its program "
                           "and arguments inside Headrace's sentences follow the names' rule; a parameter of visible)",
           (("headrace.config_second_opinion", "opinion_text"), ("headrace.config_second_opinion", "for_person")),
           "as CONFIG.md states the second opinion's rule"),
    Syntax(MCP, "headrace.visible.quoted, headrace.mcp_sections._one_line (ruled for the instructions; a name in a "
                "tool answer's "
                "sentence: repository_name, the instructions' character rule and quote, cutting nothing; the width of a "
                "sentence that quotes the repository is visible.bounded_names', on every road; line Q)",
           (("headrace.visible", "_plain"), ("headrace.mcp_sections", "_one_line"),
            ("headrace.mcp_sections", "_value"), ("headrace.visible", "quoted"),
            ("headrace.visible", "repository_name")),
           "a value cannot be read as one of the server's own clauses"),
    Syntax(HOOKS, "headrace.visible.visible (a copy generated into the hook at install)",
           (), "no hidden character in a line the hook prints (today the script's own plain() swaps symbols only)"),
)
BY_SYNTAX = {syntax.name: syntax for syntax in SYNTAXES}

# Every escaper of the table that exists today -> its syntax
ESCAPERS: Dict[Tuple[str, str], str] = {escaper: syntax.name for syntax in SYNTAXES for escaper in syntax.today}

# ---------- who calls an escaper today ----------

WRITER = "writer"  # the module writes an output of the escaper's syntax: it keeps the call
LINE_E, LINE_G, LINE_M, LINE_T = "line E", "line G", "line M", "line T"  # the line of K12 that takes the call away
PRODUCER = "producer"  # escapes a part of a sentence; the line that moves it is not decided yet
# hands the one quoting function of a name to the producers of a tool answer's sentences, which quote each name of the
# repository where the sentence is made (the designer's answer to question 17 of 2026-12-22; K12, line Q): it stays
QUOTER = "producer that quotes"
# asks the escaper whether it would change a text, and writes nothing with the answer: the call stays
ASKER = "asks only"


def _writers(*modules: str) -> Dict[str, str]:
    return dict.fromkeys(modules, WRITER)


# For each escaper, the modules of src/headrace other than its own that call it (dotted, without "headrace."), each
# with its role (WRITER, or the line that takes the call away: design K12, section 1 and section 3)
CALLERS: Dict[Tuple[str, str], Dict[str, str]] = {
    ("headrace.visible", "visible"): {
        **_writers("cli", "cli_base", "cli_baseline", "cli_check_output", "cli_check_summary", "cli_commands",
                   "cli_cycles", "cli_git", "cli_graph", "cli_init", "cli_init_families", "cli_output_file", "cli_r_findings",
                   "cli_report", "cli_report_languages", "cli_rules", "cli_rules_fold", "config",
                   "core_directory_counts", "core_result_json", "core_second_opinion_host", "hooks_others", "log",
                   "project_roots", "trend"),
        # producers that escape a part of a sentence, or compare escaped notes (Fact C: section 1, "Producers escape at
        # their own sites" and "they compare escaped notes")
        **dict.fromkeys(("config_deviations", "config_not_read", "config_scope", "core", "core_class_methods",
                         "core_second_opinion_closed", "graph_validate", "guard_checks",
                         "languages", "result_notes"), LINE_E),
        # compares only: safe_write's answer leaves out a record whose line is among those the check before the write gave
        # (line K16 Qt); what it writes is escaped where the record and the answer are made (result_notes, core_result_json)
        "tools.enforcement_tools": LINE_E,
        # the names of the note of several cut edges, before its width is counted (the designer's answer 3 of 2026-12-23:
        # 48 characters "on the transformed value"; resolution._counted_cut); the line's own escape then adds nothing
        "resolution": PRODUCER,
        # the places of the further imports in the line of a stated entry, for the same reason (row C07-5)
        "checkers.stated_imports": PRODUCER,
        # whether the baseline's name can be printed in a command as it is: a name visible would escape gets no command
        # (ledger N-101); the sentence itself goes out raw, and the command that prints it escapes it once
        "baseline": ASKER,
        # the place of a .git in the line of a hooks command: a directory's name may hold a line break, which the command's own
        # escape (visible_lines) would take for one of Headrace's lines
        "hooks": PRODUCER,
        "core_second_opinion": PRODUCER,
    },
    ("headrace.visible", "visible_lines"): _writers("cli", "log"),
    ("headrace.visible", "visible_char"): _writers("cli_init"),
    ("headrace.visible", "one_line"): {"config_lint_problems": WRITER, "config_loaded_files": WRITER,
                                       "config_not_read": LINE_E},
    ("headrace.visible", "shown_value"): dict.fromkeys(
        ("checkers.coverage_rules", "checkers.dependency_packages", "config_enforcement", "config_enforcement_keys",
         "config_lint_languages", "config_not_read", "config_scope", "core_second_opinion_host",
         "core_second_opinion_lines", "languages", "mcp_switches", "parse_isolation", "ts_worker_io"), WRITER),
    ("headrace.config_second_opinion", "opinion_text"): dict.fromkeys(
        ("config_lint_second_opinion", "core_second_opinion", "core_second_opinion_host", "core_second_opinion_lines"),
        LINE_T),
    ("headrace.config_second_opinion", "for_person"): _writers("cli_check_output", "cli_report"),
    ("headrace.cli_check_output", "_md_cell"): _writers("cli_report"),
    ("headrace.mcp_sections", "_value"): _writers("mcp_deviations", "mcp_server"),
    ("headrace.visible", "repository_name"): {"tools.refactor_tools": QUOTER},
    ("headrace.visible", "quoted"): _writers("mcp_sections"),  # the instructions' values (moved to visible, line Q)
    ("headrace.visible", "_plain"): _writers("mcp_sections"),
    ("headrace.visualization", "mermaid_label"): _writers("dep_graph", "graph_json"),
    ("headrace.visualization", "mermaid_id"): _writers("dep_graph", "graph_json"),
    ("headrace.graph_json", "safe_title"): _writers("tools.visualization_tools"),
    ("headrace.cli_init", "shown_name"): _writers("cli_check_counts"),
    ("headrace.rule_ui", "dump_rules_yaml"): _writers("cli_init_families", "cli_init_proposals"),
    ("html", "escape"): {"cli_report": LINE_M, "rule_ui": LINE_M},
    ("headrace.checkers.path_globs", "literal_glob"): _writers("config_infer", "config_proposal_cover",
                                                               "config_proposal_marks", "layer_graph_units"),
}


def _module_name(path: Path, package_root: Path) -> str:
    """The dotted name of a module of src/headrace (headrace.x.y; a package's __init__ is the package)"""
    parts = list(path.relative_to(package_root.parent).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _absolute(module: str, level: int, here: str, is_package: bool) -> str:
    """The absolute name a relative import of module at level names, from the module here"""
    if not level:
        return module
    base = here.split(".") if is_package else here.split(".")[:-1]
    base = base[:len(base) - (level - 1)] if level > 1 else base
    return ".".join(base + ([module] if module else []))


def escapers_called(source: str, here: str, is_package: bool = False,
                    escapers: Iterable[Tuple[str, str]] = ESCAPERS) -> Set[Tuple[str, str]]:
    """The escapers (of escapers) the module here (dotted) with source reaches by an import: a name imported from the
    escaper's module (from M import f, from .M import f as g), or an attribute of the module imported whole (import
    M, import M as m, from P import M: m.f); a module's own escapers are not counted (the table names them by their
    module)"""
    wanted = set(escapers)
    modules = {module for module, _ in wanted}
    tree = ast.parse(source)
    found: Set[Tuple[str, str]] = set()
    whole: Dict[str, str] = {}  # a local name -> the escaper module it holds
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in modules:
                    whole[alias.asname or alias.name] = alias.name
        elif isinstance(node, ast.ImportFrom):
            source_module = _absolute(node.module or "", node.level, here, is_package)
            for alias in node.names:
                if (source_module, alias.name) in wanted:
                    found.add((source_module, alias.name))
                joined = f"{source_module}.{alias.name}" if source_module else alias.name
                if joined in modules:
                    whole[alias.asname or alias.name] = joined
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in whole:
            if (whole[node.value.id], node.attr) in wanted:
                found.add((whole[node.value.id], node.attr))
    return {escaper for escaper in found if escaper[0] != here}


def callers_today(package_root: Path) -> Dict[Tuple[str, str], Set[str]]:
    """For each escaper of ESCAPERS, the modules of package_root (src/headrace) that call it (escapers_called), by
    their dotted name without the package's"""
    found: Dict[Tuple[str, str], Set[str]] = {escaper: set() for escaper in ESCAPERS}
    prefix = package_root.name + "."
    for path in sorted(package_root.rglob("*.py")):
        here = _module_name(path, package_root)
        for escaper in escapers_called(path.read_text(encoding="utf-8"), here, path.name == "__init__.py"):
            found[escaper].add(here[len(prefix):] if here.startswith(prefix) else here)
    return found


def unnamed_callers(found: Dict[Tuple[str, str], Set[str]],
                    named: Dict[Tuple[str, str], Dict[str, str]] = CALLERS) -> List[Tuple[str, str, str]]:
    """(escaper module, escaper, caller) for every caller of found that named does not name, sorted"""
    return sorted((escaper[0], escaper[1], caller) for escaper, callers in found.items() for caller in callers
                  if caller not in named.get(escaper, {}))


# ---------- the outputs ----------

class Output(NamedTuple):
    """An output: its name (an entry point's, or one of OTHER_OUTPUTS), the scope of an entry point ("" for the
    others), its syntaxes, and how it is reached"""
    name: str
    scope: str
    syntaxes: Tuple[str, ...]
    how: str


_FORMAT_SYNTAX = {"json": JSON, "sarif": SARIF, "markdown": MARKDOWN, "html": HTML, "text": TERMINAL}


def entry_syntax(name: str) -> Optional[str]:
    """The syntax of a result's entry point, from its name: api.* and mcp.* JSON; cli.<command>.<format> its format's;
    cli.pre-commit* the terminal; None for a name that gives none (a new kind of entry point: add it here)"""
    if name.startswith(("api.", "mcp.")):
        return JSON
    if name.startswith("cli.pre-commit"):
        return TERMINAL
    parts = name.split(".")
    if parts[0] == "cli" and len(parts) == 3:
        return _FORMAT_SYNTAX.get(parts[2])
    return None


def derived_outputs() -> Tuple[Output, ...]:
    """The results' entry points (core_result_fields.ENTRY_POINTS), each with the syntax its name gives"""
    from headrace.core_result_fields import ENTRY_POINTS
    return tuple(Output(entry.name, entry.scope, (entry_syntax(entry.name),), entry.how) for entry in ENTRY_POINTS)


# The outputs that are no result's (design K12, section 2, "The guard"), written by hand
OTHER_OUTPUTS: Tuple[Output, ...] = (
    Output("cli.visualize", "", (MERMAID,), "headrace visualize"),
    Output("mcp.visualize_dependencies", "", (MERMAID,), "the MCP tool visualize_dependencies"),
    Output("mcp.visualize_cycles", "", (MERMAID,), "the MCP tool visualize_cycles"),
    Output("mcp.graph_json_visualize", "", (MERMAID,), "the MCP tool graph_json_visualize"),
    Output("rule_ui", "", (HTML,), "the RuleUI page (rule_ui.RuleUI)"),
    Output("cli.rules.check.text", "", (TERMINAL,), "headrace rules check"),
    Output("cli.rules.check.json", "", (JSON,), "headrace rules check --format json"),
    Output("cli.init", "", (YAML, GLOB, COMMENT, TERMINAL), "headrace init: the rules file and the lines it prints"),
    Output("mcp.generate_rules", "", (JSON, GLOB), "the MCP tool generate_rules"),
    Output("api.generate_rules", "", (GLOB,), "Headrace.generate_rules"),
    Output("hooks", "", (HOOKS,), "the hook scripts headrace hooks install writes"),
    Output("cli.hooks.status", "", (TERMINAL,), "headrace hooks status"),
    Output("log", "", (TERMINAL,), "Headrace's log on standard error"),
    Output("mcp.instructions", "", (MCP,), "the MCP server's instructions"),
)


def outputs() -> Tuple[Output, ...]:
    """Every output: the derived ones, then OTHER_OUTPUTS"""
    return derived_outputs() + OTHER_OUTPUTS


# ---------- the fixture ----------

# The sentinels of the grid (design K12, section 2, "The guard"): a key, and the text a name carries
SENTINELS: Tuple[Tuple[str, str], ...] = (
    ("esc", "\x1b"), ("line_feed", "\n"), ("right_to_left", "\u202e"), ("grapheme_joiner", "\u034f"),
    ("private_use", "\ue000"), ("tag", "\U000e0001"), ("text_n", "\\n"), ("backslash", "\\"), ("bar", "|"),
    ("star", "*"), ("bracket", "["), ("backtick", "`"), ("element", "<a>"), ("url", "https://x.test"),
    ("entity", "#quot;"), ("comma", ","), ("leading_blank", " "), ("bang", "!"), ("quote", "'"),
)
# The sentinels a name begins with rather than holds (a leading blank and a leading ! are read at the start only)
LEADING = frozenset(("leading_blank", "bang"))


def sentinel_name(key: str, text: str, stem: str = "d") -> str:
    """The name that carries a sentinel: at its start for LEADING, else between two letters"""
    return f"{text}{stem}" if key in LEADING else f"a{text}{stem}"


class Fixture(NamedTuple):
    """A fixture project written: its root, the directory of each sentinel (project-relative; one per key), the file in
    it, the sentinels whose names this platform cannot hold (a / inside, or refused by the file system), and the rules
    file's data as written"""
    root: Path
    directories: Dict[str, str]
    files: Dict[str, str]
    skipped: Tuple[str, ...]
    rules: Dict


def fixture_rules(directories: Dict[str, str]) -> Dict:
    """The rules file of the fixture: a layer whose name holds each sentinel (its pattern a plain directory, src/plain),
    an exemption whose reason holds each sentinel, and a key no table holds, named with a sentinel"""
    layers = [{"name": f"layer{text}", "pattern": "src/plain/**"} for _, text in SENTINELS[:3]]
    exemptions = [{"pattern": "src/plain/kept.py", "reason": f"reason {text}"} for _, text in SENTINELS]
    return {"layers": layers, "exemptions": exemptions, "unknown\x1bkey": "value\u202e"}


def write_fixture(root: Path, with_rules: bool = True) -> Fixture:
    """Write the fixture project at root: src/plain/kept.py, and for each sentinel a directory src/<name> holding a
    Python file m.py (sentinel_name); a name the platform cannot hold is skipped, never an error; with_rules, the
    rules file .headrace/rules.yaml (fixture_rules) written by yaml.safe_dump"""
    root = Path(root)
    (root / "src" / "plain").mkdir(parents=True, exist_ok=True)
    (root / "src" / "plain" / "kept.py").write_text("VALUE = 1\n", encoding="utf-8")
    directories: Dict[str, str] = {}
    files: Dict[str, str] = {}
    skipped: List[str] = []
    for key, text in SENTINELS:
        name = sentinel_name(key, text)
        if "/" in name or (os.sep != "/" and os.sep in name):
            skipped.append(key)
            continue
        try:
            (root / "src" / name).mkdir(exist_ok=True)
            (root / "src" / name / "m.py").write_text("VALUE = 1\n", encoding="utf-8")
        except (OSError, ValueError):
            skipped.append(key)
            continue
        directories[key] = f"src/{name}"
        files[key] = f"src/{name}/m.py"
    rules = fixture_rules(directories) if with_rules else {}
    if with_rules:
        (root / ".headrace").mkdir(exist_ok=True)
        (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, allow_unicode=True), encoding="utf-8")
    return Fixture(root, directories, files, tuple(skipped), rules)
