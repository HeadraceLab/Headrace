"""docs/COMPATIBILITY.md (G-02, G-04) states the program's facts, each read from the program's own table or constant,
so that a changed table or constant fails this test until the document is changed with it.

Held: the table of entry points equals core_result_fields.ENTRY_POINTS (name, scope, structured, kind, how; the how
column with its code spans unwrapped); the fields of the reference result equal the table's top-level fields that
are always present for a file and a directory, and the table of the verdict entry points that leave one of them out or
give it another value today equals core_result_facts.LEAVES_OUT and DIFFERS for those fields (H1 of the review), none
of them a reference entry point; every committed schema copy (config_schema.copies, and the files under schemas/) is
named with the format version of its file; the rules file's format is config_keys.FORMAT_VERSION; the
graph.json format is graph_json_format.GRAPH_JSON_FORMAT; the baseline's format and the formats read are
baseline_file.BASELINE_VERSION and READ_VERSIONS; the exchange tools named are every tool of the tools' table whose name
is of graph.json or sync; the structured formats are core_result_fields.STRUCTURED_FORMATS and the SARIF version is
cli_sarif.SARIF_VERSION; the exit codes are cli.EXIT_OK, EXIT_FAILED and EXIT_ERROR and the code cli.main returns when
a command is interrupted, and equal GUIDE's table "Exit codes"; the baseline's sentences on the format the command
writes and on a baseline that cannot be used name the command that takes a new one (--force), and the format 2 case of
--update. The cache may change in any release, as its section says, and has no format number to name: its entries are
keyed by the program itself (derived.program_token).
"""
import re
from pathlib import Path

from headrace.baseline_file import BASELINE_VERSION, READ_VERSIONS
from headrace.cli_sarif import SARIF_VERSION
from headrace import cli
from headrace.config_keys import FORMAT_VERSION
from headrace.config_schema import COPIES_DIR, DOCUMENTS, copies
from headrace.core_result_facts import DIFFERS, LEAVES_OUT
from headrace.core_result_fields import (ALWAYS, BOTH, CHECK_FORMATS, ENTRY_POINTS, FIELDS, STRUCTURED_FORMATS,
                                       VERDICT)
from headrace.graph_json_format import GRAPH_JSON_FORMAT
from headrace.tools.argument_rows import TOOLS

import _changelog

ROOT = Path(__file__).resolve().parents[1]
DOCUMENT = (ROOT / "docs" / "COMPATIBILITY.md").read_text(encoding="utf-8")
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    """The text under a heading (## or ###) up to the next heading of the same or a higher level"""
    match = re.search(rf"^(#+) {re.escape(heading)}$", text, re.M)
    assert match, f"no section {heading!r}"
    body = text[match.end():]
    end = re.search(rf"^#{{1,{len(match[1])}}} ", body, re.M)
    return body[:end.start()] if end else body


def _rows(section: str):
    """The cells of each body row of the Markdown tables of a section"""
    for line in section.splitlines():
        if line.startswith("|") and not re.match(r"^\|[-| ]+\|$", line):
            yield [cell.strip() for cell in line.strip("|").split("|")]


def _plain(cell: str) -> str:
    return cell.replace("`", "")


def _english_list(items) -> str:
    items = [str(item) for item in items]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def test_entry_point_table_equals_the_result_table():
    rows = [row for row in _rows(_section(DOCUMENT, "The entry points")) if row[0].startswith("`")]
    documented = sorted((_plain(name), scope, structured, kind, _plain(how))
                        for name, scope, structured, kind, how in rows)
    program = sorted((entry.name, entry.scope, "yes" if entry.structured else "no", entry.kind, entry.how)
                     for entry in ENTRY_POINTS)
    assert documented == program


_REFERENCE = [field.path for field in FIELDS
              if field.when == ALWAYS and field.scope == BOTH and not re.search(r"[.\[]", field.path)]


def _list(cell: str):
    return [] if cell in ("", "none") else re.findall(r"`([^`]+)`", cell)


def test_fields_of_the_reference_result():
    sentence = re.search(r"The reference result carries, for a file and for a directory: (.*?)\.\s", DOCUMENT)
    assert sentence, "the sentence that names the fields of the reference result"
    assert re.findall(r"`([^`]+)`", sentence[1]) == _REFERENCE


def test_entry_points_that_differ_today_equal_the_facts():
    """Every verdict entry point that leaves out one of the reference fields or gives it another value today
    (core_result_facts), with those fields; a closed gap or a new one fails here"""
    rows = [row for row in _rows(_section(DOCUMENT, "Where an entry point differs today")) if row[0].startswith("`")]
    documented = sorted((_plain(name), scope, tuple(_list(leaves)), tuple(_list(differs)))
                        for name, scope, leaves, differs in rows)
    program = []
    for entry in ENTRY_POINTS:
        if entry.kind != VERDICT:
            continue
        key = (entry.scope, entry.name)
        leaves = tuple(path for path in _REFERENCE if path in LEAVES_OUT.get(key, {}))
        differs = tuple(path for path in _REFERENCE if path in DIFFERS.get(key, {}))
        if leaves or differs:
            program.append((entry.name, entry.scope, leaves, differs))
    assert documented == sorted(program)
    references = re.search(r"the reference is (.*?) \(", _section(DOCUMENT, "What a project may rely on"))
    named = set(re.findall(r"`([a-z.]+)`", references[1]))
    assert named and not named & {name for name, *_ in program}


def test_every_schema_copy_is_named_with_its_version():
    section = _section(DOCUMENT, "The schemas")
    listed = re.findall(r"^- `([^`]+)`: (.*)$", section, re.M)
    from headrace.core_second_opinion_answer import COPY_NAME, FORMAT  # the answer of a second opinion (answer 40)
    names = [name for name, _ in listed]
    assert sorted(names) == sorted([*(name for name, _, _ in copies()), COPY_NAME])
    assert sorted(names) == sorted(path.name for path in (ROOT / COPIES_DIR).glob("*.json"))
    assert COPY_NAME.endswith(f".schema.v{FORMAT}.json") and dict(listed)[COPY_NAME].endswith(f"format {FORMAT}")
    described = dict(listed)
    for name, document, _family in copies():
        assert described[name].endswith(f"format {FORMAT_VERSION}")
        assert name.endswith(f".schema.v{FORMAT_VERSION}.json")
        if document == DOCUMENTS[2]:
            assert "(no version key)" in described[name]


def test_rules_file_format():
    assert f"**Format {FORMAT_VERSION}.** The rules file" in _section(DOCUMENT, "The rules file")


def test_graph_json_format():
    section = _section(DOCUMENT, "graph.json")
    assert f"the current format is format {GRAPH_JSON_FORMAT} (the `format` attribute" in section
    assert "`.headrace/graph.json` is the exchange format" in section
    assert "every format from 1 up to its own" in section


def test_baseline_formats():
    section = _section(DOCUMENT, "The baseline file")
    assert f"is written in format {BASELINE_VERSION}." in section
    assert f"This Headrace reads formats {_english_list(READ_VERSIONS)}." in section
    assert BASELINE_VERSION in READ_VERSIONS


def test_exchange_tools_are_every_graph_json_and_sync_tool():
    line = next(line for line in _section(DOCUMENT, "The MCP tools").splitlines()
                if line.startswith("- **The exchange tools"))
    named = set(re.findall(r"`([a-z_]+)`", line))
    exchange = {tool.name for tool in TOOLS if tool.name.startswith(("sync_", "graph_json_"))}
    assert named == exchange


def test_structured_formats_and_sarif_version():
    line = next(line for line in _section(DOCUMENT, "The command line").splitlines()
                if line.startswith("- **Formats**"))
    machine, _, person = line.partition("are machine-readable")
    assert set(re.findall(r"`--format (\w+)`", machine)) == set(STRUCTURED_FORMATS)
    assert set(re.findall(r"`(\w+)`", person)) >= set(CHECK_FORMATS) - set(STRUCTURED_FORMATS)
    assert f"SARIF {SARIF_VERSION} log" in line


def _interrupted_code(monkeypatch, capsys) -> int:
    """What cli.main returns when a command is interrupted (Ctrl-C), after checking the line it prints"""
    def interrupted(args):
        raise KeyboardInterrupt
    monkeypatch.setattr(cli, "cmd_trend", interrupted)
    monkeypatch.setattr("sys.argv", ["headrace", "trend"])
    code = cli.main()
    assert capsys.readouterr().err == "error: interrupted\n"
    return code


def test_an_interrupted_command_exits_130(monkeypatch, capsys):
    assert _interrupted_code(monkeypatch, capsys) == 130


def test_exit_codes_are_the_programs_and_readmes(monkeypatch, capsys):
    documented = {int(row[0]) for row in _rows(_section(DOCUMENT, "The command line")) if row[0].isdigit()}
    program = {cli.EXIT_OK, cli.EXIT_FAILED, cli.EXIT_ERROR, _interrupted_code(monkeypatch, capsys),
               cli.EXIT_PIPE_CLOSED}  # a reader that closed standard output early (tests/test_cli_pipe_closed.py)
    readme = {int(row[0]) for row in _rows(_section(README, "Exit codes")) if row[0].isdigit()}
    assert documented == program == readme


def test_baseline_command_sentences():
    section = _section(DOCUMENT, "The baseline file")
    assert "`headrace baseline --update` and `--force` write the current format, except that a format 2 file stays " \
           "format 2" in section
    assert "a new one with `headrace baseline --force`" in section
    assert "a key added to an entry raises the format" in section


def test_the_cache_may_change_in_any_release():
    assert "may change in any release" in _section(DOCUMENT, "The cache")


def test_readme_links_the_document_and_the_changelog_names_it():
    assert "](COMPATIBILITY.md)" in README
    added = _changelog.section("internal 0.1.3")
    assert "docs/COMPATIBILITY.md" in added


def test_the_deprecated_section_names_every_deprecation_entry_of_the_two_tables():
    """Step 6 of the design of the result: the document agrees with the deprecation entries of the result table
    (core_result_fields.DEPRECATED) and of the table of keys (config_deprecated.DEPRECATED_KEYS), each with its
    replacement or "no replacement" and the release that removes it"""
    from headrace.config_deprecated import DEPRECATED_KEYS
    from headrace.core_result_fields import DEPRECATED, NEXT_RELEASE
    section = _section(DOCUMENT, "Deprecated in this release")
    lines = [line for line in section.splitlines() if line.startswith("- ")]
    for row in DEPRECATED:
        if row.path.startswith("summary."):  # the keys of the object, named with it
            continue
        line = next((line for line in lines if line.startswith(f"- `{row.name}`")), None)
        assert line, row.name
        assert (f"replaced by `{row.replacement}`" if row.replacement else "no replacement") in line, line
        assert f"removed in {NEXT_RELEASE}" in line, line
    for entry in DEPRECATED_KEYS:
        if "." in entry.old.split("[]")[0] and not entry.old.startswith("size.overrides"):
            continue  # a key of a renamed section, named with the section
        if entry.old.startswith("size.overrides") and entry.old != "size.overrides":
            continue  # the keys of its entries, named with the list
        line = next((line for line in lines if line.startswith(f"- `{entry.old}`")), None)
        assert line, entry.old
        assert f"replaced by `{entry.new}`" in line and f"removed in {NEXT_RELEASE}" in line, line


def test_the_deprecated_name_of_the_body_hashes_follows_the_policy():
    """CONTENT_HASH_VERSION, a name docs/API.md gave at v0.1.3: kept for one release, listed under "Deprecated" with what
    replaces it (nothing) and the release that removes it"""
    from headrace.content_hash import CONTENT_HASH_VERSION
    from headrace.core_result_fields import NEXT_RELEASE
    changelog = _changelog.since("internal 0.1.3", "Deprecated")
    for text in (_section(DOCUMENT, "Deprecated in this release"), changelog):
        line = next(line for line in text.splitlines() if line.startswith("- `CONTENT_HASH_VERSION`"))
        assert "no replacement" in line and f"removed in {NEXT_RELEASE}" in line, line
    assert "no longer takes part in the key" in changelog and isinstance(CONTENT_HASH_VERSION, int)
