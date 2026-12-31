"""The names of the repository in the sentences of generate_rules' answer are quoted (design K12, line Q; the designer's
answer to question 17 of 2026-12-22, step one: "quoting by the instructions' rule (`'` doubled)"; the lead's rulings
on line Q): one function quotes a name for an MCP sentence (visible.repository_name: each character on one line,
quoted; the width of a sentence that quotes the repository is visible.bounded_names', on every road), every sentence of the tool's answer that
names a directory or a file of the repository asks it, and the same note printed by headrace init keeps the command
line's own rule (cli_init.shown_name): one fact, two roads, each with the escape of its own output. Headrace's own
words in those sentences (a layer of the name inference, a pattern of its own table, its own fixed name of the rules
file) stand bare, so that a quoted word came from the repository (README.md, "Names shown as escapes"); every other
word (a directory, a file, a glob, a layer of the import graph, a rules file named at launch) reaches a note only
through the caller's shown (the guard at the end of this file)."""
import re
import sys
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.cli_init import shown_name
from headrace.visible import quoted, repository_name, unquoted

POSIX = sys.platform != "win32"
# A directory name with a quote, a blank, a line feed, an escape character and a backslash (no glob can name it)
ODD = "a\\b'c d\n\x1be"
ODD_IN_A_SENTENCE = "'a\\b''c d  e'"  # one line: the line feed and the escape character each a blank, quote doubled


def _write(root: Path, files) -> Path:
    for rel, text in (files.items() if isinstance(files, dict) else ((rel, "VALUE = 1\n") for rel in files)):
        path = root / rel
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        except OSError:
            pytest.skip(f"this file system holds no file {rel!r}")
    return root


def _tool(guard, **arguments):
    from headrace.tools.refactor_tools import GenerateRulesTool
    return GenerateRulesTool().execute_tool(guard, arguments)


def _init_lines(root: Path, monkeypatch, capsys, *options) -> str:
    from headrace import cli_init
    from headrace.cli import main
    monkeypatch.setenv("PATH", str(root.parent / "no-commands"))
    monkeypatch.setattr(cli_init, "_recorded_command", lambda name, windows: None)
    monkeypatch.setattr(cli_init, "_scripts_directory", lambda user: None)
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement", *options])
    capsys.readouterr()
    assert main() == 0
    return capsys.readouterr().out


def _quoted_words(note: str):
    """The words a note puts in single quotes, each as repository_name wrote it ('' inside a word)"""
    return [unquoted(word) for word in re.findall(r"'(?:[^']|'')*'", note)]


# ---------- the one function ----------

def test_a_name_is_written_on_one_line_and_quoted_with_its_quote_doubled_and_not_cut_by_the_quoting():
    """the quoting cuts nothing: the width of 22 (c) is the sentence's, applied where the sentence is made, on every
    road (visible.bounded_names; the lead's ruling on k12q-x2)"""
    assert repository_name(ODD) == ODD_IN_A_SENTENCE
    assert repository_name("src/views") == "'src/views'"
    long = "/".join(["d" * 90] * 5)  # 454 characters
    assert repository_name(long) == quoted(long)


# ---------- the one rule of width of 22 (c): the sentence's quoted part as a whole, on every road ----------

def test_one_name_is_cut_to_the_width_on_every_road():
    from headrace.visible import ELLIPSIS, NAMES_IN_A_SENTENCE_CHARS, bounded_names
    long = "d" * (NAMES_IN_A_SENTENCE_CHARS + 50)
    assert len(bounded_names([long])) == NAMES_IN_A_SENTENCE_CHARS and bounded_names([long]).endswith(ELLIPSIS)
    assert bounded_names([long], repository_name) == repository_name(bounded_names([long]))
    short = "d" * NAMES_IN_A_SENTENCE_CHARS
    assert bounded_names([short]) == short and bounded_names([short], repository_name) == quoted(short)


def test_a_list_is_bounded_as_a_whole_the_count_always_given():
    """the check's input: five globs of 400 characters each come out within the one width, with '...' counted in it,
    as many names as fit, the last one cut, and the count of all the others at the end; the quotes and their doubling
    are outside the width (the designer counts before the quotes)"""
    from headrace.visible import ELLIPSIS, NAMES_IN_A_SENTENCE_CHARS, bounded_names
    globs = [f"g{index}/" + "x" * 395 + "/**" for index in range(5)]
    raw = bounded_names(globs)
    assert len(raw) <= NAMES_IN_A_SENTENCE_CHARS, len(raw)
    assert raw.startswith("g0/") and ELLIPSIS in raw and raw.endswith(", and 4 more"), raw
    quoted_list = bounded_names(globs, repository_name)
    assert quoted_list == repository_name(raw[:-len(", and 4 more")]) + ", and 4 more"
    small = ["a", "b", "c", "d", "e", "f", "g"]
    assert bounded_names(small) == "a, b, c, d, e, and 2 more"  # within the width: the first five, the rest counted
    assert bounded_names(small[:5], repository_name) == "'a', 'b', 'c', 'd', 'e'"
    assert bounded_names([]) == ""


def test_every_note_of_generate_rules_is_bounded_on_the_api_road_too():
    """22 (c), "in every output": the API's note of a proposal with five long globs is bounded as the MCP's is; init
    prints the same bound (its proposal lines are proposal_sentence's)"""
    from headrace.config_proposals import VENDORED, Proposal, proposal_sentence
    from headrace.visible import NAMES_IN_A_SENTENCE_CHARS
    entries = [{"pattern": f"v{index}/" + "x" * 395 + "/**"} for index in range(5)]
    item = Proposal(VENDORED, "exemptions", entries, files=5, findings=5, not_named=0, marked=5,
                    directories=[], unmeasured=[])
    for shown in (str, repository_name, shown_name):
        sentence = proposal_sentence(item, shown)
        assert len(sentence) < NAMES_IN_A_SENTENCE_CHARS + 120, (shown, len(sentence))


def test_a_left_out_note_is_bounded_in_its_record_and_in_each_road():
    """the record of line G (layer_graph_units.LeftOutNote): its text (the API's note), init's sentence and the MCP's
    each show a long directory cut to the one width"""
    from headrace.config_infer import unnamed_layer_notes
    from headrace.visible import NAMES_IN_A_SENTENCE_CHARS, bounded_names
    directory = "a\\b/" + "d" * 600
    note = unnamed_layer_notes([("presentation", directory)])[0]
    assert note.startswith(f"the directory {bounded_names([directory])} is left out")
    assert note.sentence(repository_name).startswith(f"the directory {bounded_names([directory], repository_name)} is")
    words = len(unnamed_layer_notes([("presentation", "a\\b/x")])[0]) - len("a\\b/x")  # the note's own words
    assert len(note) == words + len(bounded_names([directory])) <= words + NAMES_IN_A_SENTENCE_CHARS


@pytest.mark.parametrize("name, shown", [(" a", "' a'"), ("a ", "'a '"), ("  ", "'  '"), (" a\tb ", "' a b '")])
def test_a_blank_at_either_end_is_part_of_the_name(name, shown):
    """a name's blanks are part of it: kept at its start, at its end, and in a name of blanks only (the instructions'
    _one_line strips them, which is their own rule, not a name's)"""
    assert repository_name(name) == shown


def test_the_function_is_the_quoting_of_the_instructions(monkeypatch):
    """the quote itself is decided in one place: repository_name asks quoted, as the instructions' writers do (a quote
    written by the function itself would pass the round trip but not this)"""
    from headrace import mcp_sections, visible
    assert unquoted(repository_name("it's")) == "it's"
    monkeypatch.setattr(visible, "quoted", lambda text: f"<{text}>")
    assert visible.repository_name("it's") == "<it's>"
    assert mcp_sections._value("a", mcp_sections.TEXT) == "<a>"  # the instructions ask the same one place


MOVED = ("quoted", "unquoted", "repository_name", "_plain", "_before_a_quote", "CONFUSABLES_OF_QUOTE",
         "CONFUSABLES_SOURCE", "WRITTEN_AS_QUOTE", "_WRITTEN_AS_QUOTE", "_DOUBLE_MARKS", "_LETTERS")


def test_the_quoting_rule_has_one_place():
    """the lead's ruling (a): the rule of a quoted word lives in visible, and no module of src/headrace but visible
    defines one of its names (a function, a class or a name assigned at module level): no second copy anywhere; what
    mcp_sections hands on under its old name is visible's own object"""
    import ast
    from headrace import mcp_sections, visible
    package = Path(visible.__file__).resolve().parent
    defined = {}
    for path in sorted(package.rglob("*.py")):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            names = [node.name] if isinstance(node, (ast.FunctionDef, ast.ClassDef)) else [
                target.id for target in getattr(node, "targets", [getattr(node, "target", None)])
                if isinstance(target, ast.Name)] if isinstance(node, (ast.Assign, ast.AnnAssign)) else []
            for name in names:
                if name in MOVED:
                    defined.setdefault(name, []).append(path.name)
    # three unrelated private functions share the name _plain (a C++ include path, a deviation's value, a second
    # opinion's argument); none of them writes a quoted word
    homonyms = {"_plain": ["config_deviations.py", "core_second_opinion_closed.py", "cpp_index.py"]}
    assert {name: sorted(set(files) - set(homonyms.get(name, []))) for name, files in defined.items()} == {
        name: ["visible.py"] for name in MOVED}, defined
    for name in ("quoted", "unquoted", "CONFUSABLES_OF_QUOTE", "CONFUSABLES_SOURCE", "WRITTEN_AS_QUOTE"):
        assert getattr(mcp_sections, name) is getattr(visible, name), name


def test_the_instructions_ask_the_one_rule_at_call_time(monkeypatch):
    """one patch of visible's rule reaches the instructions' one-line rule too (no name bound at import in
    mcp_sections: the look's k12qc-5)"""
    from headrace import mcp_sections, visible
    monkeypatch.setattr(visible, "_plain", lambda character: "#" if character == "x" else character)
    assert mcp_sections._one_line("axb")[0] == "a#b" and visible.repository_name("axb") == "'a#b'"
    monkeypatch.setattr(visible, "_before_a_quote", lambda character: character == "q")  # the second rule, too
    assert mcp_sections._one_line("aq'b")[0] == "a 'b" and visible.repository_name("aq'b") == "'a ''b'"


# ---------- the designer's answer 3 of 2026-12-23: Row A (b), 48 characters ----------

def test_the_width_of_names_in_a_sentence_is_48_and_its_own_number():
    """his Row A (b): 48 characters on the transformed value, a number of its own; SHOWN_LINE_CHARS stays the width
    of a whole sentence taken from the repository"""
    from headrace.visible import NAMES_IN_A_SENTENCE_CHARS, SHOWN_LINE_CHARS
    assert NAMES_IN_A_SENTENCE_CHARS == 48 and SHOWN_LINE_CHARS == 400


def test_a_list_under_48_shows_as_many_of_the_first_five_as_fit_then_the_count():
    """his condition 1 on Row A, the refinement of letter 22 (c): at most the first five, as many as fit, the last one
    shown cut with ... where it does not fit whole, ... counted in the width, then the count of ALL the others"""
    from headrace.visible import ELLIPSIS, bounded_names
    names = [f"n{index}" + "x" * 18 for index in range(7)]  # 20 characters each
    shown = bounded_names(names)
    assert len(shown) <= 48 and shown.startswith(names[0] + ", n1") and shown.endswith(", and 5 more"), shown
    assert ELLIPSIS in shown.split(", ")[1]
    assert bounded_names(["a", "b", "c", "d", "e", "f"]) == "a, b, c, d, e, and 1 more"
    assert bounded_names(["x" * 60]) == "x" * 45 + ELLIPSIS



@pytest.mark.parametrize("name, shown", [
    ("a\\'b", "'a ''b'"),  # a backslash directly before a quote: a blank
    ("a\\", "'a '"),  # a backslash at the end, before the closing quote: a blank
    ("'\u0301x", "''' x'"),  # a combining mark on a quote: a blank
    ("\u0301x", "' x'"),  # a combining mark on nothing: a blank
    ("e\u0301", "'e\u0301'"),  # a combining mark of a letter stays
    ('a"b', "'a''b'"),  # the double quote written as a quote, then doubled
    ("a\u2019b", "'a''b'"),  # a look-alike of the quote written as a quote
    ("a\ud800b", "'a b'"),  # a lone surrogate (category C)
    ("a\u202eb", "'a b'"),  # a bidirectional control (a format character)
    ("a\u2028b", "'a b'"),  # a line separator (no category C, a line break)
])
def test_each_step_of_the_function(name, shown):
    """each step repository_name takes, as its docstring and the CHANGELOG say (the look's k12q-4)"""
    assert repository_name(name) == shown


# ---------- the sentences, by the MCP tool and by init ----------

@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_the_note_of_a_layer_directory_no_glob_can_name(tmp_path, monkeypatch, capsys):
    """line G's UNNAMED_LAYER_DIRECTORY_NOTE: the directory quoted in the tool's answer, the layer (one of the name
    inference's own) bare; init prints the same note with the name by its own rule, never the MCP's quotes"""
    root = _write(tmp_path / "p", [f"{ODD}/views/v.py", "c/views/w.py", "c/services/s.py", "pyproject.toml"])
    notes = _tool(Headrace(str(root)), layers_from="names")["notes"]
    said = [note for note in notes if note.startswith("the directory ")]
    assert said == [f"the directory {repository_name(ODD + '/views')} is left out of layer presentation: no glob of "
                    "the rules file can name it (it holds a backslash, which every reader of a glob of the rules file "
                    "takes for a separator), so its files belong to no layer"], notes
    out = _init_lines(root, monkeypatch, capsys)
    printed = [line for line in out.splitlines() if line.startswith("note: the directory ")]
    assert printed == [f"note: the directory {shown_name(ODD + '/views')} is left out of layer presentation: no glob "
                       "of the rules file can name it (it holds a backslash, which every reader of a glob of the rules "
                       "file takes for a separator), so its files belong to no layer"], out
    assert "''" not in printed[0]


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_the_notes_of_the_import_graph_quote_its_root_and_its_units(tmp_path, monkeypatch, capsys):
    """UNNAMED_UNIT_NOTE (line G) and the proposal note: the source root and the unit quoted in the tool's answer, bare
    by init's rule in the API's answer and init's lines"""
    from test_layer_graph_rework import backslash_project
    root = backslash_project(tmp_path / "p", odd="src/a\\b'c d")
    notes = _tool(Headrace(str(root)), layers_from="graph")["notes"]
    unit = [note for note in notes if note.startswith("the directory ")]
    assert len(unit) == 1 and unit[0].startswith(
        "the directory 'src/a\\b''c d' below 'src' is no candidate layer of the import graph: "), notes
    assert any(note.startswith("the layers are a proposal inferred from the import graph below 'src': ")
               for note in notes), notes
    out = _init_lines(root, monkeypatch, capsys, "--layers-from", "graph")
    assert "note: the directory src/a\\\\b'c d below src is no candidate layer of the import graph: " in out, out


def test_the_reason_a_proposal_of_the_graph_declined_quotes_its_root(tmp_path):
    """the decline reasons name the source root: quoted in the note of the tool's answer, raw in layer_inference's
    declined, a field (a name in a field stands as it is)"""
    files = {"pyproject.toml": ""}
    files.update({f"r's/{unit}/m{i}.py": "x = 1\n" for unit in ("a", "b") for i in range(12)})
    answer = _tool(Headrace(str(_write(tmp_path / "p", files))), layers_from="graph")
    reason = answer["layer_inference"]["declined"]
    assert reason == "no candidate layer below r's imports another", reason
    assert any("(no candidate layer below 'r''s' imports another)" in note for note in answer["notes"]), answer["notes"]


def test_the_layer_directories_left_out_are_quoted(tmp_path):
    from test_no_layers_inferred import _left_out
    root = _left_out(tmp_path)
    notes = _tool(Headrace(str(root)))["notes"]
    assert notes[0].startswith("no layers were inferred: each layer directory found ('api') was left out "), notes
    assert Headrace(str(root)).generate_rules()["notes"][0].startswith(
        "no layers were inferred: each layer directory found (api) was left out ")


def test_the_proposal_sentence_quotes_its_globs(tmp_path, monkeypatch, capsys):
    """C04-7: the globs of a proposal quoted in the tool's answer; init prints them by its own rule"""
    from test_init_proposals_trial import make_t_go
    root = make_t_go(tmp_path / "t_go")
    notes = _tool(Headrace(str(root)))["notes"]
    vendored = [note for note in notes if note.startswith("proposed exemptions for vendored code: ")]
    assert len(vendored) == 1 and vendored[0].endswith("('third_party/**')"), notes
    out = _init_lines(root, monkeypatch, capsys)
    assert any(line.startswith("note: proposed exemptions for vendored code: ") and line.endswith("(third_party/**)")
               for line in out.splitlines()), out


def test_the_note_of_override_bases_quotes_the_file_and_not_its_own_pattern(tmp_path, monkeypatch, capsys):
    """the file that imports the framework is the repository's word; the pattern is a row of Headrace's own table"""
    root = _write(tmp_path / "p", {"app/it's.py": "import PyQt6\n", "app/main.py": "X = 1\n", "pyproject.toml": ""})
    notes = _tool(Headrace(str(root)))["notes"]
    assert any(note.startswith("naming.override_bases lists Q[A-Z]* because 'app/it''s.py' imports PyQt6: ")
               for note in notes), notes
    _init_lines(root, monkeypatch, capsys)
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert "  # naming.override_bases lists Q[A-Z]* because app/it's.py imports PyQt6: " in text


def test_a_list_held_by_a_section_that_is_not_a_mapping_names_a_given_file_quoted(tmp_path, monkeypatch):
    """class C: the rules file named at launch is the user's word, quoted; at its default place its fixed name is
    Headrace's own, bare (as the instructions write it, mcp_sections.path_value). On this base the loader refuses a
    rules file whose section on the way is not a mapping (the file cannot be loaded), so the sentence is reached here
    by its producer, the place it is held at given (config_proposal_names._held_at)"""
    from headrace import config_proposal_names
    from proposal_projects import make_names_project, write
    root = make_names_project(tmp_path, "python", ("gain",))
    write(root, ".headrace/rules.yaml", "layers: []\n")
    write(root, "my rules.yaml", "layers: []\n")
    monkeypatch.setattr(config_proposal_names, "_held_at",
                        lambda data, path: "test_presence" if data is not None and path == ("test_presence", "patterns")
                        else None)
    for guard, file in ((Headrace(str(root)), ".headrace/rules.yaml"),
                        (Headrace(str(root), config_path=str(root / "my rules.yaml")), "'my rules.yaml'")):
        said = config_proposal_names._held(guard._config_manager, None, "python", True, repository_name)
        assert said == f"test_presence.patterns is not proposed for the Python files: test_presence in {file} is not " \
                       "a mapping", said


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_a_quoted_word_in_a_note_of_the_tool_came_from_the_repository(tmp_path):
    """docs/GUIDE.md, "Names shown as escapes": every word a note of generate_rules' answer quotes is a name of the
    repository (no quote of Headrace's own around its own words)"""
    root = _write(tmp_path / "p", [f"{ODD}/views/v.py", "c/views/w.py", "c/services/s.py", "app/qt.py"])
    (root / "app" / "qt.py").write_text("import PyQt6\n", encoding="utf-8")
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    notes = _tool(Headrace(str(root)), layers_from="names")["notes"]
    words = [word for note in notes for word in _quoted_words(note)]
    assert words and set(words) <= {"a\\b'c d  e/views", "app/qt.py"}, notes


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_the_grid_fixture_every_quoted_word_of_the_notes_is_a_name_of_the_fixture(tmp_path):
    """the shared table's fixture (conformance.output_syntaxes.write_fixture), each sentinel's directory holding a
    layer directory: in the notes of the tool's answer every quoted word is one of the fixture's names as repository_name
    shows it, and each directory no glob can name (a backslash in it) is said, quoted"""
    from conformance.output_syntaxes import write_fixture
    fixture = write_fixture(tmp_path / "p", with_rules=False)
    for directory in fixture.directories.values():
        _write(fixture.root, [f"{directory}/views/v.py"])
    _write(fixture.root, ["src/plain/services/s.py", "src/plain/views/w.py", "pyproject.toml"])
    notes = _tool(Headrace(str(fixture.root)), layers_from="names")["notes"]
    shown = {unquoted(repository_name(f"{directory}/views")) for directory in fixture.directories.values()}
    words = [word for note in notes for word in _quoted_words(note)]
    assert words and set(words) <= shown, (words, notes)
    unnamed = {unquoted(repository_name(f"{fixture.directories[key]}/views")) for key in ("backslash", "text_n")
               if key in fixture.directories}
    assert unnamed <= set(words), (unnamed, notes)


# ---------- line G's records (merged at 6f71bcaba): one record, two roads ----------

@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_the_held_note_quotes_the_directory_and_names_both_layers_bare(tmp_path, monkeypatch, capsys):
    """UNNAMED_LAYER_DIRECTORY_HELD_NOTE: the directory is the repository's word, the layer left out and the layer
    that holds it are the name inference's own; the tool's sentence is the record's sentence by repository_name, and
    init prints the record's sentence by shown_name"""
    from headrace.config_infer import UNNAMED_LAYER_DIRECTORY_HELD_NOTE, unnamed_layer_notes
    root = _write(tmp_path / "p", ["src/web/a.py", "src/web/x\\y'z/services/s.py", "app/repositories/r.py",
                                   "pyproject.toml"])
    guard = Headrace(str(root))
    api = guard.generate_rules(layers_from="names")
    record = [note for note in api["notes"] if note.startswith("the directory ")]
    assert len(record) == 1 and record[0].template == UNNAMED_LAYER_DIRECTORY_HELD_NOTE, api["notes"]
    notes = _tool(guard, layers_from="names")["notes"]
    said = [note for note in notes if note.startswith("the directory ")]
    assert said == [record[0].sentence(repository_name)], notes
    assert said[0].startswith("the directory 'src/web/x\\y''z/services' is left out of layer services: ")
    assert said[0].endswith("so its files belong to the layer presentation, whose pattern holds the directory")
    assert _quoted_words(said[0]) == ["src/web/x\\y'z/services"]
    assert unnamed_layer_notes([("services", "src/web/x\\y'z/services")], api["layers"], repository_name) == said
    out = _init_lines(root, monkeypatch, capsys, "--layers-from", "names")
    assert "note: " + record[0].sentence(shown_name) in out.splitlines(), out


def test_a_unit_whose_name_would_be_trimmed_is_said_with_its_directory_quoted(tmp_path):
    """UNNAMED_UNIT_NOTE with the why NAME_NOT_READ_BACK (line G): the directory and the root quoted in the tool's answer,
    the why Headrace's words"""
    from headrace.layer_graph_infer import GraphProposal, unnamed_unit_notes
    from headrace.layer_graph_units import NAME_NOT_READ_BACK, LeftOutUnit
    proposal = GraphProposal([], "src", unnamed=(LeftOutUnit(" a", NAME_NOT_READ_BACK),))
    assert unnamed_unit_notes([proposal])[0].sentence(shown_name).startswith("the directory  a below src is ")
    assert unnamed_unit_notes([proposal], repository_name) == [
        f"the directory ' a' below 'src' is no candidate layer of the import graph: {NAME_NOT_READ_BACK}"]


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_no_layers_left_names_each_directory_in_a_note_of_its_own_quoted(tmp_path):
    """UNNAMED_NO_LAYERS_NOTE holds no name; each directory is named, quoted, by a note of its own"""
    root = _write(tmp_path / "p", ["a\\b/views/v.py", "a\\b/services/s.py", "pyproject.toml"])
    notes = _tool(Headrace(str(root)), layers_from="names")["notes"]
    assert any(note.startswith("no layers were inferred: each directory found that carries a name") and "'" not in note
               for note in notes), notes
    assert sorted(word for note in notes for word in _quoted_words(note)) == ["a\\b/services", "a\\b/views"], notes



# ---------- the one rule of a sentence that quotes the repository (the designer's letter 22 (c), through visible) ----

def test_a_long_list_of_names_is_the_first_five_and_the_rest_counted_in_every_road():
    """letter 22 (c): "a long list as the first five plus 'and N more', the count always given", by
    visible.named_then_counted, the same in the tool's answer (quoted) and in init's road (its own escape)"""
    from headrace.layer_subprojects import left_out_directories
    left_out = [("services", f"d{index}", ()) for index in range(7)]
    assert left_out_directories(left_out) == "d0, d1, d2, d3, d4, and 2 more"
    assert left_out_directories(left_out, repository_name) == "'d0', 'd1', 'd2', 'd3', 'd4', and 2 more"
    assert left_out_directories(left_out[:5], repository_name) == "'d0', 'd1', 'd2', 'd3', 'd4'"


def test_the_proposal_sentence_names_five_globs_and_counts_the_rest():
    from headrace.config_proposals import VENDORED, Proposal, proposal_sentence
    entries = [{"pattern": f"v{index}/**"} for index in range(7)]
    item = Proposal(VENDORED, "exemptions", entries, files=7, findings=7, not_named=0, marked=7,
                    directories=[f"v{index}" for index in range(7)], unmeasured=[])
    sentence = proposal_sentence(item, repository_name)
    assert sentence.endswith("('v0/**', 'v1/**', 'v2/**', 'v3/**', 'v4/**', and 2 more)"), sentence
    assert proposal_sentence(item).endswith("(v0/**, v1/**, v2/**, v3/**, v4/**, and 2 more)")


# ---------- the look of 2026-12-23 (k12q-1 to k12q-x3) ----------

def _graph_files(package: str, units=("low", "mid", "top")) -> dict:
    """a Python package below src with three units that import one way (low <- mid <- top), 21 source files: enough
    for the import graph to propose (layer_graph_infer.MIN_FILES, two units, a one-way import)"""
    low, mid, top = units
    files = {"pyproject.toml": "", f"src/{package}/__init__.py": "", f"src/{package}/app.py": f"import {package}.{top}.m0\n"}
    for unit, text in ((low, "x = 1\n"), (mid, f"import {package}.{low}.m0\n"), (top, f"import {package}.{mid}.m0\n")):
        files.update({f"src/{package}/{unit}/m{index}.py": text for index in range(6)})
    return files


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_the_holder_that_is_a_layer_of_the_import_graph_is_quoted(tmp_path, monkeypatch, capsys):
    """k12q-1: in auto, when no layer of the directory names forbids anything, the import graph's layers are written,
    each named after a directory of the repository: the layer whose pattern holds a directory no glob can name is then
    the repository's word, quoted in the tool's answer (written by init's own rule in its line)"""
    from headrace.config_infer import UNNAMED_LAYER_DIRECTORY_HELD_NOTE
    files = _graph_files("pkg")
    files["src/pkg/top/x\\y/views/v.py"] = "x = 1\n"
    root = _write(tmp_path / "p", files)
    guard = Headrace(str(root))
    api = guard.generate_rules()
    assert [layer["name"] for layer in api["layers"]] and "top" in [layer["name"] for layer in api["layers"]], api
    record = [note for note in api["notes"] if note.startswith("the directory src/pkg/top/x\\y/views ")]
    assert len(record) == 1 and record[0].template == UNNAMED_LAYER_DIRECTORY_HELD_NOTE, api["notes"]
    assert record[0].names == {"directory": "src/pkg/top/x\\y/views", "holder": "top"}
    said = [note for note in _tool(guard)["notes"] if note.startswith("the directory ")]
    assert said == [record[0].sentence(repository_name)]
    assert said[0].endswith("so its files belong to the layer 'top', whose pattern holds the directory"), said
    assert "left out of layer presentation:" in said[0]  # the name inference's own layer stays bare
    out = _init_lines(root, monkeypatch, capsys)
    assert "note: " + record[0].sentence(shown_name) in out.splitlines(), out


def test_the_note_of_a_rules_file_named_at_launch_that_cannot_be_loaded_quotes_it(tmp_path):
    """k12q-2: the finding's sentence among generate_rules' notes names a rules file named at launch (the user's word)
    through the one function; at Headrace's default place its own fixed name stays bare; the other tools' notes are
    step two and keep it as it is"""
    from headrace.core_rules_file import Unloaded, finding
    given = Unloaded("my rules.yaml", "not YAML")
    own = Unloaded(".headrace/rules.yaml", "not YAML", own=True)
    assert finding(given, repository_name).message.startswith("the rules file 'my rules.yaml' cannot be loaded (")
    assert finding(own, repository_name).message.startswith("the rules file .headrace/rules.yaml cannot be loaded (")
    assert finding(given).message.startswith("the rules file my rules.yaml cannot be loaded (")
    root = _write(tmp_path / "p", {"a.py": "x = 1\n", "my rules.yaml": "layers: [\n", "pyproject.toml": ""})
    notes = _tool(Headrace(str(root), config_path=str(root / "my rules.yaml")))["notes"]
    said = [note for note in notes if "cannot be loaded" in note]
    assert len(said) == 1 and said[0].startswith("the rules file 'my rules.yaml' cannot be loaded ("), notes


def test_the_mcp_wrapper_does_not_say_the_unloaded_file_again_for_generate_rules(tmp_path):
    """generate_rules says the file that cannot be loaded itself (quoted); the wrapper of the data tools adds no second,
    unquoted copy (mcp_notes.with_unloaded_note)"""
    from headrace.mcp_notes import with_unloaded_note
    root = _write(tmp_path / "p", {"a.py": "x = 1\n", "my rules.yaml": "layers: [\n", "pyproject.toml": ""})
    guard = Headrace(str(root), config_path=str(root / "my rules.yaml"))
    answer = _tool(guard)
    assert with_unloaded_note("generate_rules", guard, answer) == answer
    assert len(with_unloaded_note("check_naming", guard, {"notes": []})["notes"]) == 1  # the twin: others still say it


def test_the_note_of_an_edge_cut_writes_its_files_through_shown():
    """k12q-x1: the note of a cut of the dependency edges (result_notes.Cut.note, rust_globs.edge_search_note) names
    its file and the importers through the caller's shown; as it is for every other output"""
    from headrace import resolution, rust_globs
    from headrace.result_notes import Cut
    cut = Cut(cause="budget", rule="r", words="words", file="src/a'b.rs")
    assert cut.note(repository_name) == "'src/a''b.rs': words" and cut.note() == "src/a'b.rs: words"
    one = rust_globs.edge_search_note("src/x.rs", repository_name)
    assert "'src/x.rs'" in one
    bare = rust_globs.edge_search_note("src/x.rs")  # every other output: the name as it is, unquoted
    assert "of src/x.rs stopped" in bare and "'src/x.rs'" not in bare
    [several] = resolution.edge_cut_notes({"files": [{"path": f"src/m{index}.rs", "cuts": [cut._replace(
        file=f"src/m{index}.rs").as_entry()]} for index in range(9)]}, shown=repository_name)
    assert "'src/m0.rs'" in several and "src/m0.rs," not in several


def test_init_s_list_of_the_directories_left_out_ends_with_its_count():
    """k12q-3: the comment init writes for no layers names the directories left out beside a sub-project and those no
    glob can name in ONE list, the first five and the count of all the others at its end"""
    from headrace.cli_init import gone_directories
    left_out = [("services", f"d{index}", ()) for index in range(7)]
    assert gone_directories(left_out, ["x\\y/views"]) == "d0, d1, d2, d3, d4, and 3 more"
    assert gone_directories(left_out[:2], ["x\\y/views"]) == "d0, d1, x\\y/views"
    assert gone_directories([], []) == ""


def test_the_names_proposal_names_five_patterns_and_counts_the_rest():
    """k12q-4: the third list bound (config_proposal_names.names_sentence), at six and at five"""
    from headrace.config_proposal_names import NamesProposal, names_sentence
    six = NamesProposal("test_file_names", "test_presence.patterns", [f"p{index}" for index in range(6)], 2, 2,
                        "python", True)
    assert names_sentence(six, repository_name).endswith("('p0', 'p1', 'p2', 'p3', 'p4', and 1 more)")
    five = six._replace(entries=[f"p{index}" for index in range(5)])
    assert names_sentence(five).endswith("(p0, p1, p2, p3, p4)")


def test_a_list_of_six_names_counts_one_more():
    from headrace.layer_subprojects import left_out_directories
    assert left_out_directories([("services", f"d{index}", ()) for index in range(6)]) == "d0, d1, d2, d3, d4, and 1 more"


def test_the_override_note_holds_no_apostrophe_of_headrace_s_own():
    """k12q-11: a quote in a note of generate_rules is a boundary of the repository's word, so Headrace's own sentence
    around a quoted name holds no apostrophe"""
    from headrace.config_override_bases import OVERRIDE_BASES_NOTE
    assert "'" not in OVERRIDE_BASES_NOTE


# ---------- the guard: every word of the repository reaches a note only through the caller's shown ----------

MARK = "rqx"  # every directory and file of the corpus below holds it, so a bare one shows outside the marks


def _marked(name) -> str:
    return f"\u27e6{name}\u27e7"


def _bare(note: str) -> str:
    """note without its marked words"""
    return re.sub("\u27e6[^\u27e7]*\u27e7", "", note)


def _corpus(root: Path):
    """(the project, layers_from, config_path) of each kind of note generate_rules says with a name of the repository"""
    projects = []
    projects.append((_write(root / "names", [f"{MARK}\\a/views/v.py", f"{MARK}c/views/w.py", f"{MARK}c/services/s.py",
                                             f"{MARK}c/views/{MARK}d\\e/services/s.py", "pyproject.toml"]),
                     "names", None))
    files = _graph_files(f"{MARK}pkg", (f"{MARK}low", f"{MARK}mid", f"{MARK}top"))
    files[f"src/{MARK}pkg/{MARK}top/{MARK}x\\y/views/v.py"] = "x = 1\n"
    projects.append((_write(root / "graph", files), "auto", None))
    files = {"pyproject.toml": ""}
    files.update({f"{MARK}r/{unit}/m{index}.py": "x = 1\n" for unit in (f"{MARK}a", f"{MARK}b") for index in range(12)})
    projects.append((_write(root / "declined", files), "graph", None))
    files = {f"{MARK}core/m{index}.py": "def f():\n    return 1\n" for index in range(5)}
    files.update({f"{MARK}/api/h.py": "x = 1\n", f"{MARK}/api/{MARK}inv/go.mod": "module example.com/inv\n\ngo 1.21\n",
                  f"{MARK}/api/{MARK}inv/f.go": "package inv\n\nfunc F() {}\n"})
    projects.append((_write(root / "left", files), "auto", None))
    projects.append((_write(root / "qt", {f"{MARK}app/{MARK}qt.py": "import PyQt6\n", "pyproject.toml": ""}), "auto", None))
    broken = _write(root / "broken", {f"{MARK}a.py": "x = 1\n", f"{MARK} rules.yaml": "layers: [\n", "pyproject.toml": ""})
    projects.append((broken, "auto", broken / f"{MARK} rules.yaml"))
    return projects


@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_every_word_of_the_repository_reaches_a_note_only_through_shown(tmp_path):
    """The rule behind the look's k12q-1, k12q-2 and k12q-x1: generate_rules is run on a corpus of projects, one for
    each kind of note that names the repository (the names' layers with directories no glob can name, held or not;
    the import graph's proposal with a unit's directory left out and its holder; a declined proposal with its root;
    the layer directories left out beside a sub-project; a framework's override bases; a rules file named at launch
    that cannot be loaded), with a shown that marks each name it is given. Every name of the corpus holds MARK, so a
    producer that writes a repository word into a note by any other road (a str.format of the raw value, a join, a
    record of another module) leaves MARK outside the marks, and this fails. It finds a new road on these notes; a
    new KIND of note is found when its project is added here (the roads searched are listed in the line's account)"""
    from headrace.guard_analysis import generated_rules
    for project, layers_from, config in _corpus(tmp_path):
        guard = Headrace(str(project), config_path=str(config) if config else None)
        notes = generated_rules(guard, None, layers_from, shown=_marked)["notes"]
        assert any("\u27e6" in note for note in notes), (project.name, notes)
        leaked = [note for note in notes if MARK in _bare(note)]
        assert leaked == [], (project.name, leaked)


def test_the_guard_finds_a_word_written_by_another_road():
    """the twin of the guard: a note that writes a name by its own road is found"""
    assert MARK in _bare(f"the directory {MARK}a is left out of {_marked(MARK + 'b')}")
    assert MARK not in _bare(f"the directory {_marked(MARK + 'a')} is left out")


def test_init_s_comment_of_a_vendored_proposal_names_its_directories_as_one_bounded_list():
    """k12q-9 (the lead's ruling): the directories of the comment init writes above a vendored proposal are a list of
    the repository's names, bounded like every list, worded so that the count reads right"""
    from headrace.cli_init_proposals import _where
    from headrace.config_proposals import VENDORED, Proposal
    item = Proposal(VENDORED, "exemptions", [], files=7, findings=7, not_named=0, marked=7,
                    directories=[f"d{index}" for index in range(7)], unmeasured=[])
    assert _where(item, shown_name, "vendored files") == (
        "in 7 files below a directory named one of d0, d1, d2, d3, d4, and 2 more")
    one = item._replace(directories=["third_party"], files=1, marked=1)
    assert _where(one, shown_name, "vendored files") == "in 1 file below a directory named third_party"
    two = item._replace(directories=["a", "b"], other=True)
    assert _where(two, shown_name, "vendored files") == (
        "in 7 files that the scan marks vendored or below a directory named one of a, b")  # the count ends its list



@pytest.mark.skipif(not POSIX, reason="a backslash is a separator on Windows")
def test_the_edge_notes_of_generate_rules_go_through_shown(tmp_path, monkeypatch):
    """k12qb-2: the wiring of the edge notes: with a cut of the dependency edges (its importer patched in, as a Rust
    tree cut at its budget would give it), every note generate_rules says of it, from the graph's scan and from the
    proposals' measurement, writes the importer through shown, never bare"""
    from headrace import resolution
    from headrace.guard_analysis import generated_rules
    root = _write(tmp_path / "p", _graph_files(f"{MARK}pkg", (f"{MARK}low", f"{MARK}mid", f"{MARK}top")))
    monkeypatch.setattr(resolution, "edge_cut_files", lambda project_map, root=None: frozenset({f"src/{MARK}.rs"}))
    notes = generated_rules(Headrace(str(root)), None, "graph", shown=_marked)["notes"]
    edge = [note for note in notes if "search through glob uses" in note]
    assert edge and all(_marked(f"src/{MARK}.rs") in note for note in edge), notes
    assert [note for note in notes if MARK in _bare(note)] == [], notes


def test_init_s_comments_show_the_source_root_and_the_graph_s_reason_bounded():
    """k12qb-1: the comments init writes from the graph inference (the proposal's root, the decline reason in the
    no-layers comment, the kept-names clause and the unnamed directories' clause) take the root bounded by the one
    rule of width, as the notes do (a root of 1,000 characters)"""
    from headrace.cli_init import _bounded_inference, _layer_inference_comment
    from headrace.layer_graph_infer import DECLINED_FEW_UNITS, GraphProposal
    from headrace.visible import NAMES_IN_A_SENTENCE_CHARS, bounded_names
    root = "/".join(["r" * 99] * 10)  # 999 characters
    declined = GraphProposal([], root, declined=DECLINED_FEW_UNITS.format(root=root), declined_as=DECLINED_FEW_UNITS)
    shown = _bounded_inference(declined.summary(), [declined])
    assert shown["root"] == bounded_names([root]) and shown["declined"] == declined.reason()
    assert shown["root"] == "r" * 45 + "..."  # the same as literals (k12q48c-5)
    assert shown["declined"] == "fewer than two candidate layers below " + "r" * 45 + "..."
    assert len(shown["declined"]) < NAMES_IN_A_SENTENCE_CHARS + 60
    comment = _layer_inference_comment(shown, "graph", [], ())
    assert root not in comment and bounded_names([root]) in comment.replace("\n# ", "").replace("\n", ""), comment
    proposed = {"from": "graph", "root": root, "both_ways": [], "both_ways_count": 0}
    head = _layer_inference_comment(_bounded_inference(proposed, []), "graph", [], ())
    assert root not in head.replace("\n# ", "").replace("\n", "")
    assert _bounded_inference(None, []) is None


# ---------- k12q48-x1: a list that fits is shown whole; only the last one shown is cut, only where it does not fit ----


@pytest.mark.parametrize("names, shown", [
    (["name0001", "name0002", "name0003", "name0004", "name0005"],
     "name0001, name0002, name0003, name0004, name0005"),  # 48 joined: the whole list, no count
    (["a" * 40, "b" * 5], "a" * 40 + ", " + "b" * 5),  # 47 joined: both whole
    (["x" * 20, "y" * 20, "z" * 4], "x" * 20 + ", " + "y" * 20 + ", " + "z" * 4),  # 48 joined
    (["d" * 48], "d" * 48),  # one name of exactly 48: whole
    (["d" * 49], "d" * 45 + "..."),  # one of 49: cut, the ... counted
    (["n1abcdefg", "n2abcdefg", "n3abcdefg", "n4abcdefg", "n5abcdefg"],  # five of 9 (53 joined)
     "n1abcdefg, n2abcdefg, n3abcdefg, n4abcdefg, n..."),  # four whole and the fifth cut fit (k12q48b-1)
    (["a", "b", "c", "d", "e", "f"], "a, b, c, d, e, and 1 more"),  # a sixth name: counted
])
def test_as_many_of_the_first_five_as_fit_are_shown_whole(names, shown):
    """the designer's condition 1 on his answer 3 (Row A): "as many of the first five as fit, then the count of all
    the others, always given", the last shown name cut with ... only "where it does not fit whole" """
    from headrace.visible import bounded_names
    assert bounded_names(names) == shown
    assert len(bounded_names(names)) <= 48


# ---------- k12q48b-1: the answer DEFINED, and tested over the whole space ----------

LENGTHS = (1, 9, 12, 20, 40, 48, 49)  # the edges: one character, short, the five-of-9 case, half, near, at and over 48


def _rendering(names, k):
    """the oracle, written apart from the product (k12q48c-4): it asks nothing of headrace, its words are literals, and
    it computes no room: it WRITES the text that shows the first k names and measures it. The text with the k-th name
    whole when that is at most 48; else the text with as many first characters of the k-th name before ... as make 48,
    one at least; None when even one character and ... make more than 48"""
    rest = len(names) - k
    count = f", and {rest} more" if rest else ""

    def text(last):
        return ", ".join(names[:k - 1] + [last]) + count

    last = names[k - 1]
    if len(text(last)) <= 48:
        return text(last)
    shortest = text(last[:1] + "...")
    return None if len(shortest) > 48 else text(last[:1 + 48 - len(shortest)] + "...")


@pytest.mark.parametrize("count", range(1, 7))
def test_every_list_of_one_to_six_names_is_rendered_by_the_definition(count):
    """k12q48b-1, the lead's definition of the designer's condition 1: among the renderings "the first k names, the
    k-th cut by ... only where it does not fit whole, then the count of all the others whenever others are left", for
    k from five (or the list's length) down to one, the answer is the one with the LARGEST k that fits in 48. Over
    every list of `count` names with lengths from LENGTHS, the text is that rendering, character for character (so the
    length a name is cut to is pinned too), and four sentences are read from the text itself: it is at most 48 before
    the quotes; no rendering that shows more names fits; a name is cut only if it is the last one shown and does not
    fit whole; the count stands exactly when names are left out"""
    import itertools
    import re as regex
    from headrace.visible import bounded_names
    for lengths in itertools.product(LENGTHS, repeat=count):
        names = [chr(ord("a") + index) * length for index, length in enumerate(lengths)]
        text = bounded_names(names)
        fitting = [found for k in range(min(5, count), 0, -1) if (found := _rendering(names, k)) is not None]
        assert text == fitting[0], (lengths, text)
        assert len(text) <= 48, (lengths, text)
        counted = regex.search(r"(?:^|, )and (\d+) more$", text)
        shown = text[:counted.start()] if counted else text
        parts = shown.split(", ") if shown else []
        assert (counted is not None) == (len(parts) < count), (lengths, text)
        if counted:
            assert int(counted.group(1)) == count - len(parts), (lengths, text)
        for index, part in enumerate(parts):
            if part != names[index]:  # cut: only the last shown, and only where it does not fit whole
                assert index == len(parts) - 1 and part.endswith("...") and names[index].startswith(
                    part[:-3]), (lengths, text)
                assert len(text) - len(part) + len(names[index]) > 48, (lengths, text)  # whole, it would not fit
        for more in range(len(parts) + 1, min(5, count) + 1):
            assert _rendering(names, more) is None, (lengths, more, text)


@pytest.mark.parametrize("names, shown", [
    (["a" * 40, "b" * 9], "a" * 40 + ", bbb..."),  # the second look: a name that fits whole is not cut for a count
    (["name0001", "name0002", "name0003", "name0004", "name00051"],
     "name0001, name0002, name0003, name0004, name0..."),
])
def test_the_inputs_of_the_second_look(names, shown):
    from headrace.visible import bounded_names
    assert bounded_names(names) == shown
