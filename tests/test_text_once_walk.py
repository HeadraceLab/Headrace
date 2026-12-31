"""Text shown to a person, at every place the command line's parser has (queue row TX-1, rounds 3 and 4; the table of
named sources and outputs is tests/test_text_once.py).

The walk: every command and every place the parser has, run with a hostile value and judged by what a person sees, deny
by default: a new command or option is walked without being listed. It changes when the parser's shapes change
(subparsers, choices, typed places) or when the judging of an output kind changes (the two layers of a JSON output),
not when a command is added. It also changes when a new place a person types needs a fixture of its own before its
command uses the value (a row of NEEDS). With it, what argparse itself refuses (an extra word, an unknown option, a
refused choice) at every command. The marker, the forged line and the run of the command line are
tests/test_text_once.py's.
"""
import argparse
import json
import os
import re
import subprocess
from pathlib import Path

from headrace import cli
from headrace.visible import visible
from test_text_once import FORGED, HIDDEN, MARKER, ONCE_FORGED, TWICE, _run, no_worker  # noqa: F401  (autouse fixture)


# ---------- Every value a person can type, at every command (round 3: the lead's ruling 1 of w41; round 4) ----------

HOSTILE = {"marker": MARKER, "forged": FORGED}


def _free(action) -> bool:
    """A place a person types a free value: not a flag, not one with choices (a number type is a free place too: a
    person may type text there, and the converter's refusal names it)"""
    return action.nargs != 0 and action.choices is None and not isinstance(
        action, (argparse._HelpAction, argparse._SubParsersAction, argparse._VersionAction))


def _choosers(parser) -> list:
    """The options of parser that take one of their choices (--format, --severity, --language, --source, ...)"""
    return [action for action in parser._actions if action.option_strings and action.choices is not None]


def _variants(parser) -> list:
    """The defaults, then each choice of each option with choices, one option varied at a time"""
    return [()] + [(action.option_strings[0], str(choice)) for action in _choosers(parser) for choice in action.choices]


def _commands(parser, prefix=()):
    """(the words that name a command, its parser) for every command of parser, the nested ones too: a subparser, and
    a required positional with choices (the action of sync, hooks, rules, graph), one command per choice"""
    subparsers = [action for action in parser._actions if isinstance(action, argparse._SubParsersAction)]
    for action in subparsers:
        for name, sub in action.choices.items():
            yield from _commands(sub, (*prefix, name))
    if subparsers:
        return
    verbs = [action for action in parser._actions if not action.option_strings and action.choices is not None]
    if verbs:
        for choice in verbs[0].choices:
            yield (*prefix, choice), parser
    else:
        yield prefix, parser


def _argv(words, parser, place, value):
    """The command line of words with value in place (a positional or an option) and plain values elsewhere: a
    required positional gets ".", every other place is left out"""
    argv = list(words)
    for action in parser._actions:
        if action.option_strings or action.choices is not None or not _free(action):
            continue
        slots = action.nargs if isinstance(action.nargs, int) else 1
        if action is place:
            argv += [value] * slots
        elif action.nargs not in ("?", "*"):
            argv += ["."] * slots
    if place.option_strings:
        argv += [place.option_strings[0]] + [value] * (place.nargs if isinstance(place.nargs, int) else 1)
    return argv


def walked_places():
    """(argv for each hostile value, the command's words, the place's name, the variants of the command) of every
    free place of every command"""
    for words, parser in _commands(cli.create_parser()):
        for place in [action for action in parser._actions if _free(action)]:
            name = place.option_strings[0] if place.option_strings else place.dest
            argvs = {kind: _argv(words, parser, place, value) for kind, value in HOSTILE.items()}
            yield argvs, words, name, _variants(parser)


def _hostile_lines(text: str, kind: str, json_asked: bool = False) -> list:
    """The lines of text that show the hostile value wrongly: a hidden character raw, an escape written twice, or
    (forged) a line that starts with the forged words. A JSON output (json_asked, the run asked for the JSON format,
    and text parses as one JSON document) is judged by its two layers (the lead's ruling of round 4): its bytes, what a
    terminal gets, for a hidden character raw and a forged line, not for TWICE (a backslash JSON's encoding doubles is
    JSON's); its decoded strings for TWICE alone (a raw value inside JSON is data, held for check and rules check by
    test_json_holds_the_raw_one_line_reason). Whether a message inside JSON is raw or escaped where composed is not
    one rule today (queue row TX-2): either passes, an escape written twice does not."""
    lines = text.split("\n")
    document = _json_document(text) if json_asked else None
    twice = [] if document is not None else [t for t in TWICE]
    bad = [line for line in lines if [c for c in HIDDEN if c in line] or [t for t in twice if t in line]]
    if document is not None:
        bad += [string for string in _strings(document[0]) if [t for t in TWICE if t in string]]
    if kind == "forged":
        # in a JSON output's bytes, JSON's encoding doubles the backslash: only a line that starts with it is forged
        written_once = (lambda line: line.count("\\nerror: FORGED")) if document is not None else (
            lambda line: len(ONCE_FORGED.findall(line)))
        bad += [line for line in lines if line.count("FORGED") != written_once(line)]
    return bad


def _json_document(text: str):
    """(the decoded document,) when text is one JSON document, else None (an error line written instead is text)"""
    try:
        return (json.loads(text),)
    except ValueError:
        return None


def _strings(value):
    """Every string of a decoded JSON value: the keys and values of every dict, the items of every list"""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _asks_json(argv) -> bool:
    """Whether the command line asks for the JSON format"""
    argv = [str(arg) for arg in argv]
    return any(arg in ("--format", "-f") and argv[index + 1:index + 2] == ["json"] for index, arg in enumerate(argv))


def _git_repository(root, monkeypatch, capsys) -> list:
    """root made a git repository with one commit, all local (git's own and the system's configuration not read)"""
    for name in ("GIT_AUTHOR", "GIT_COMMITTER"):
        monkeypatch.setenv(f"{name}_NAME", "walk")
        monkeypatch.setenv(f"{name}_EMAIL", "walk@example.invalid")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for command in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "walk"]):
        subprocess.run(["git", *command], cwd=root, check=True, capture_output=True)
    return []


def _baseline_to_update(root, monkeypatch, capsys) -> list:
    """a baseline written first (headrace baseline), so that --update reads the value given"""
    _run(monkeypatch, capsys, "baseline")
    return ["--update"]


def _graph_json_source(root, monkeypatch, capsys) -> list:
    """--graph-json is read only with --source graph-json (or --type edge-types)"""
    return ["--source", "graph-json"]


# What a place needs before its command uses the value, given as a fixture: (command, place) -> a function of the
# project that prepares it and returns the options to add. A place that stops before it uses the value and has no
# cheap way is named in the walk's docstring with its reason.
NEEDS = {
    ("check", "--base"): _git_repository,
    ("baseline", "--only"): _baseline_to_update,
    ("baseline", "--moved"): _baseline_to_update,
    ("visualize", "--graph-json"): _graph_json_source,
}


def _small_project(root: Path) -> Path:
    root.mkdir()
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (root / "a.py").write_text("value = 1\n", encoding="utf-8")
    return root


def test_every_value_a_person_types_is_shown_escaped_once_at_every_command(tmp_path, monkeypatch, capsys):
    """The walk: every command of create_parser() (the nested ones too), every positional and every option that takes
    a free value (a number-typed one too), run once with the marker and once with the forged line in that place and
    plain values elsewhere, in a small project (with what NEEDS gives the place); and that again once per choice of
    each option of the command that has choices (one option varied at a time, the others at their defaults: each
    format, each severity, each language, ...). Both streams together: no hidden character raw, no escape written
    twice, no line that starts with Headrace's own words unless Headrace wrote it; a JSON output by its bytes and its
    decoded strings (_hostile_lines). The exit code is not asserted, and neither is that the value is written at all.

    Facts of 2026-12-05 (round 4), not asserted: 18 commands (sync, hooks, rules and graph counted by their actions;
    pre-commit has no free place), 30 places, 396 runs, about four seconds. What stays outside: the two places of
    rules schema (its path and --config) print no value by design (the command refuses them by the option's name); a
    path place is walked at its first refusal only (a path that does not exist): an existing path with a hostile name
    is held by the hand-written forms (CELLS, test_a_line_feed_in_a_project_path_never_starts_a_line,
    test_a_line_feed_in_an_existing_directory_name_never_starts_a_line); each place gets one shape of value per
    hostile kind (a number place's second refusal, out of range, is the cell "trend (must be between)"); combinations
    of two options are not walked; baseline --moved gets the value in both of its slots. What argparse itself refuses
    is test_what_argparse_refuses_is_shown_escaped_once."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    found = []
    runs = 0
    for index, (argvs, words, name, variants) in enumerate(walked_places()):
        for kind, argv in argvs.items():
            for number, variant in enumerate(variants):
                root = _small_project(tmp_path / f"r{index}{kind}{number}")
                monkeypatch.chdir(root)
                need = NEEDS.get((" ".join(words), name))
                more = need(root, monkeypatch, capsys) if need else []
                capsys.readouterr()
                line = [*argv[:len(words)], *more, *variant, *argv[len(words):]]
                _, out, err = _run(monkeypatch, capsys, *line)
                runs += 1
                for stream, text in (("out", out), ("err", err)):
                    found += [(" ".join(words), name, variant, kind, stream, bad)
                              for bad in _hostile_lines(text, kind, _asks_json(line))]
    assert not found, "\n".join(map(repr, found))


def _shared_prefix(parser):
    """A prefix two or more long options of parser share that is no option itself (argparse's ambiguous abbreviation),
    the shortest, or None"""
    options = sorted(s for action in parser._actions for s in action.option_strings if s.startswith("--"))
    for length in range(3, max(map(len, options), default=0)):
        for prefix in sorted({option[:length] for option in options}):
            if prefix not in options and sum(option.startswith(prefix) for option in options) > 1:
                return prefix
    return None


def _refused_words(parser, prefix=()):
    """(the words before it, the positional) for every positional with choices: the command word at each level and the
    action of sync, hooks, rules and graph"""
    for action in parser._actions:
        if not action.option_strings and action.choices is not None:
            yield prefix, action
            if isinstance(action, argparse._SubParsersAction):
                for name, sub in action.choices.items():
                    yield from _refused_words(sub, (*prefix, name))


def _packaged(converter) -> bool:
    """Whether an option's type is a function of the package (its refusal is the program's own sentence, as
    --language's is), not None or a builtin such as int, whose refusal argparse writes with the value"""
    return getattr(converter, "__module__", "").startswith("headrace")


def refused_by_argparse():
    """(the command's words, what is refused, a function of the hostile value giving the command line) for every
    command: an extra word after every positional, an unknown option, an ambiguous abbreviation of two of its options,
    and a value for each option with choices; and a value for every positional with choices (a command word, an
    action). The last item says whether argparse's line must name the value: not where the option's type is a
    function of the package, whose refusal is the program's own sentence"""
    for words, parser in _commands(cli.create_parser()):
        positionals = [action for action in parser._actions
                       if not action.option_strings and action.choices is None and _free(action)]
        base = list(words) + ["." for action in positionals if action.nargs not in ("?", "*")]
        full = list(words) + ["."] * len(positionals)
        yield words, "an extra word", lambda value, full=full: [*full, value], True
        yield words, "an unknown option", lambda value, base=base: [*base, "--" + value], True
        shared = _shared_prefix(parser)
        if shared:
            yield (words, f"an ambiguous {shared}",
                   lambda value, base=base, shared=shared: [*base, f"{shared}={value}"], True)
        for action in _choosers(parser):
            option = action.option_strings[0]
            yield (words, f"a value of {option}", lambda value, base=base, option=option: [*base, option, value],
                   not _packaged(action.type))
    for before, action in _refused_words(cli.create_parser()):
        yield before, f"a value of {action.dest}", lambda value, before=before: [*before, value], True


# argparse's own error line: the program's (or the command's) name, then "error:" (a word with a blank given as an
# option is a positional to argparse: a command may then refuse it itself, as rules schema refuses a path)
ARGPARSE_ERROR = re.compile(r"headrace( [\w-]+)*: error: ")


def test_what_argparse_refuses_is_shown_escaped_once(tmp_path, monkeypatch, capsys):
    """What a person types that argparse refuses before any command runs (an extra word, an unknown option, an
    ambiguous abbreviation, a value an option or a positional with choices does not take), at every command found
    from the parser, with the marker and the forged line: one line, nothing hidden, nothing escaped twice, no line
    forged; and where argparse writes the refusal itself, its line names the value as visible writes it. Not where the
    option's type is a function of the package (on 2026-12-06: --language of check and report, whose sentence names
    the value as given, lower-cased and without the blanks around it, held at every entry point by
    tests/test_wrong_value_says_once.py)"""
    root = _small_project(tmp_path / "p")
    monkeypatch.chdir(root)
    found = []
    for words, refused, make, named in refused_by_argparse():
        for kind, value in HOSTILE.items():
            code, out, err = _run(monkeypatch, capsys, *make(value))
            assert code == 2 and "error:" in err, (words, refused, kind, code, err)
            refusal = [line for line in err.split("\n") if ARGPARSE_ERROR.match(line)]
            # argparse refused it (not the command after it ran), with a sentence of its own
            if named and refusal and visible(value) not in refusal[0]:
                found.append((" ".join(words), refused, kind, "the value is not named", refusal[0]))
            found += [(" ".join(words), refused, kind, line) for line in _hostile_lines(out + err, kind)]
    assert not found, "\n".join(map(repr, found))
