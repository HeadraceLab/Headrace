"""The one place where a regular expression the repository writes is admitted and run (line R-D of the repair of
2026-12-12, change 2; rulings C3 and C4, and the POSIX classes of R, ledger row N-6): headrace.repository_regex.

No test runs a catastrophic regex in this process: the ones that cannot finish run only in the limited child, and the
child's limit is shown with a child that never answers (deterministic), not by a regex's speed.
"""
import re

import pytest

from headrace import repository_regex
from headrace.repository_regex import (POSIX_CLASSES, admitted_regex, nested_repetition, r_regex, search_written)

@pytest.fixture(autouse=True)
def _fresh_answers():
    """What the children said and which regexes did not finish are kept for the process: each test starts without"""
    kept = [repository_regex._known, getattr(repository_regex, "_unfinished", {})]  # the second: absent in the red run
    for memo in kept:
        memo.clear()
    yield
    for memo in kept:
        memo.clear()


# The three ways of C08-1 to C08-3 past the probe, 17-7's .Rbuildignore line, the negated set, and other shapes where one
# text can be cut into the group's iterations in many ways (the lead's ruling on C4, 2026-12-12: the narrowed refusal)
NESTED = [r"(?<=x)(a+)+$", r"(b+)?(c+)?(d+)?(e+)?(f+)?(g+)?(h+)?(i+)?(a+)+$", r"([^a0 !#~xZ_\x00]+)+$", r"(a+)+b",
          r"([^x]+)*!", r"(\w+,?)*", r"(?=(a+)+)", r"(?P<x>(?:a*)*)", r"(?i)(A+)+b",
          # the look at rd2: H1 (an outer repeat with a bound above 1 repeats too: 2.35 s, 6.73 s, then the wall on a
          # 37-byte file behind a lookbehind), L1 (the unbounded run in an alternative), L2 (a group that can be empty)
          r"(a+){2,64}$", r"(?<=x)(a+){2,64}$", r"(a+){2}$", r"(a+|b)+$", r"((?:xa*)?)*$", r"(?:(?:xa+)?)+!"]
# Kept: no repetition inside, or each iteration starts with a character the run that can end the one before cannot
# take (the two ORDINARY patterns of test_forbidden_patterns_limits.py among them), or a construct the analysis does
# not read inside the repeated group (a lookahead, a back-reference): such a regex goes on to the probe
FLAT = [r"^\.Rproj\.user$", r"^.*\.Rproj$", r"^data-raw$", r"eval\(", r"\bprint\(", r"(a|b)+c", r"a{2,5}b*",
        r"(ab)+", r"TODO:\s*\w+$", r"^import \w+(\.\w+)*;$", r"TODO:(\s+\w+)*$", r"(\w+\.)*\w+",
        r"(?:(?=a)a+)+$", r"((a)\2+)+", r"(a|ab)*c", r"(\w+\.){1,3}\w+", r"(a+b){2,64}$", r"(a+){1}$",
        r"(a+)?$"]


@pytest.mark.parametrize("regex", NESTED)
def test_a_group_cut_into_iterations_in_many_ways_is_refused(regex):
    """Behind a lookbehind (C08-1), after eight harmless groups (C08-2), in a negated set the probe gives nothing
    (C08-3), (a+)+b (17-7), a group that can be empty, in a lookahead. Mutant: a lookaround not entered, the walk
    stopped after eight groups, the empty group not refused"""
    assert nested_repetition(regex)
    compiled, why = admitted_regex(regex)
    assert compiled is None and why == "nests a repetition inside a repetition"


@pytest.mark.parametrize("regex", FLAT)
def test_a_regex_whose_iterations_cut_one_way_is_admitted(regex):
    """Mutant: every repetition inside a repetition refused (the two ordinary patterns would go), or a construct the
    analysis cannot read refused"""
    assert not nested_repetition(regex)
    compiled, why = admitted_regex(regex)
    assert why is None and compiled.pattern == regex


@pytest.mark.parametrize("regex", ["a{4294967296}", "(", "[a", "a**", "(?P<x>a)(?P<x>b)"])
def test_every_error_of_the_compiler_is_a_refusal(regex):
    """17-8: OverflowError (a{4294967296}) ended the whole check as an internal error. Mutant: only re.error caught"""
    try:
        compiled, why = admitted_regex(regex)
    except Exception as error:  # noqa: BLE001 - the verdict of this test, not an error of it
        pytest.fail(f"refusal raised {error!r}")
    assert compiled is None and why.startswith("cannot be compiled")


def test_the_twelve_posix_classes_become_their_ascii_members():
    """N-6: PCRE (.Rbuildignore) and R's own engine (exportPattern) read [[:alpha:]]; Python reads it as the set of
    `[:alph` and a `]`. Each class matches its ASCII members, and only them"""
    import string
    members = {"alnum": string.ascii_letters + string.digits, "alpha": string.ascii_letters, "blank": " \t",
               "cntrl": "".join(map(chr, range(32))) + "\x7f", "digit": string.digits,
               "graph": "".join(map(chr, range(33, 127))), "lower": string.ascii_lowercase,
               "print": "".join(map(chr, range(32, 127))), "punct": string.punctuation, "space": " \t\n\r\f\v",
               "upper": string.ascii_uppercase, "xdigit": string.hexdigits}
    assert set(POSIX_CLASSES) == set(members)
    for name, chars in members.items():
        compiled = re.compile(r_regex(f"^[[:{name}:]]$"))
        assert {chr(code) for code in range(256) if compiled.match(chr(code))} == set(chars), name


@pytest.mark.parametrize("written, read", [
    ("^[[:alpha:]]+", "^[A-Za-z]+"), ("[^[:space:]]", r"[^ \t\n\r\f\v]"), ("[[:digit:]_.]", "[0-9_.]"),
    (r"\[[:alpha:]\]", r"\[[:alpha:]\]"), ("[]a]", "[]a]"), ("[^]a]", "[^]a]"), ("[a[b]", r"[a\[b]"),
    ("a[[:upper:][:digit:]]b", "a[A-Z0-9]b"), (r"[\][:alpha:]]", r"[\]A-Za-z]"), ("x[:alpha:]", "x[:alpha:]"),
    ("[]a[:digit:]]", "[]a0-9]"), ("[^][:digit:]]", "[^]0-9]"),
])
def test_a_class_is_translated_inside_a_bracket_expression_only(written, read):
    """Outside a bracket expression, after an escaped [, the text stays as written; a ] first in the set is a
    member. Mutant: a class translated outside brackets"""
    assert r_regex(written) == read


def test_an_unknown_class_is_refused():
    with pytest.raises(ValueError):
        r_regex("[[:word:]]")


def _never_answers(monkeypatch):
    """A child that says ready and then never answers (its stdin is kept open by this process)"""
    monkeypatch.setattr(repository_regex, "_CHILD_SCRIPT",
                        "\nsys.stdout.write('ready\\n')\nsys.stdout.flush()\nsys.stdin.readline()\nsys.stdin.read()\n")
    monkeypatch.setattr(repository_regex, "PATTERN_SECONDS", 0.2)


def test_a_regex_whose_child_does_not_answer_is_not_used(monkeypatch):
    """Each regex waits its own limit; one that gets no answer is not used, and the reason says so; the answers come
    from the child's road, never from this process (the look at rd2, M2: no verdict by how fast the child starts).
    Mutant: a regex that timed out kept"""
    _never_answers(monkeypatch)
    monkeypatch.setattr(repository_regex, "_in_process", lambda *args: pytest.fail("ran in this process"))
    answers = search_written([("^a", 0, ["a", "b"]), ("^b", 0, ["a", "b"]), ("^c", 0, ["c"])])
    assert answers[0] == (None, "did not finish within 0.2 seconds and is not tried again until Headrace is started "
                                "again")
    assert all(found is None and why for found, why in answers)


def test_a_catastrophic_regex_is_stopped_by_the_child_s_limit():
    """17-7: `(a+)+b` against a name of forty letters takes hours; in the child it is stopped after PATTERN_SECONDS,
    and the next regex of the batch still gets its answer"""
    answers = search_written([("(a+)+b", re.IGNORECASE, ["a" * 40]), ("^dat", re.IGNORECASE, ["data-raw", "R/a.R"])])
    assert answers[0] == (None, f"did not finish within {repository_regex.PATTERN_SECONDS:g} seconds and is not tried "
                                "again until Headrace is started again")
    assert answers[1] == ({0}, None)


def test_the_child_finds_what_this_process_finds():
    items = [(r"^.*\.Rproj$", re.IGNORECASE, ["pkg.Rproj", "R/a.R", "X.RPROJ"]), ("^tidy_", 0, ["tidy_a", "a"])]
    assert search_written(items) == [({0, 2}, None), ({0}, None)]


def test_a_regex_that_does_not_compile_is_not_sent(monkeypatch):
    sent = []
    real = repository_regex._in_child
    monkeypatch.setattr(repository_regex, "_in_child", lambda *args: sent.append(args[0]) or real(*args))
    answers = search_written([("a{4294967296}", 0, ["a"]), ("^a", 0, ["a"])])
    assert answers[0][0] is None and answers[0][1].startswith("cannot be compiled (") and answers[1] == ({0}, None)
    assert [regex for regex, _flags, _subjects in sent[0]] == ["^a"]


def test_without_a_child_the_regexes_are_admitted_in_this_process(monkeypatch):
    """Where no child can be started (PyInstaller packaging), a nested repetition is refused and the rest run here.
    Mutant: the fallback skips the admission"""
    from headrace import parse_isolation
    monkeypatch.setattr(parse_isolation, "python_child_check", lambda: (False, "no interpreter"))
    answers = search_written([("(a+)+b", 0, ["a" * 12]), ("^a", 0, ["ab", "b"])])  # short: fast even if run
    assert answers == [(None, "nests a repetition inside a repetition"), ({0}, None)]


# ---------- a child that is late is not "no child" (the lead's ruling of 2026-12-17 on the look at rd2, M3) ----------

def _never_ready(monkeypatch, seconds=0.3):
    """A child that the machine starts and that never says ready (it waits for the end of its input), with a short
    total: whatever the machine's speed, the wait for its start runs out"""
    monkeypatch.setattr(repository_regex, "_CHILD_SCRIPT", "\nsys.stdin.read()\n")
    monkeypatch.setattr(repository_regex, "TOTAL_SECONDS", seconds)
    monkeypatch.setattr(repository_regex, "_in_process", lambda *args: pytest.fail("ran in this process"))


def test_a_child_that_is_late_leaves_its_regexes_unused_and_runs_none_in_this_process(monkeypatch):
    """A child the machine can start but that does not say ready in its time is a limit reached, not a missing child:
    every regex "could not be tried", none is matched in this process without a limit. Mutant: a late child taken
    for no child (the regexes then run here)"""
    _never_ready(monkeypatch)
    answers = search_written([("(x|xx)+y", 0, ["x" * 12]), ("^a", 0, ["a", "b"])])
    assert answers == [(None, "could not be tried within 0.3 seconds")] * 2


def test_a_check_of_the_interpreter_that_gave_no_verdict_still_tries_the_child(monkeypatch):
    """parse_isolation.python_child_check says None when its own child could not be created or did not answer this
    time: no verdict that the machine cannot start one, so the child is tried, and a late one leaves the regexes
    unused. Mutant: None read as "cannot" (the regexes then run here)"""
    from headrace import parse_isolation
    monkeypatch.setattr(parse_isolation, "python_child_check", lambda: (None, "TimeoutExpired"))
    _never_ready(monkeypatch)
    assert search_written([("^a", 0, ["a"])]) == [(None, "could not be tried within 0.3 seconds")]


def test_a_child_that_ends_before_it_is_ready_is_no_child(monkeypatch):
    """A child that ends without saying ready did not start at all on this machine: the regexes are admitted and
    matched in this process, as where the interpreter cannot run as a child. Mutant: its end taken for lateness (an
    honest package would lose every pattern on such a machine)"""
    monkeypatch.setattr(repository_regex, "_CHILD_SCRIPT", "\nsys.exit(3)\n")
    answers = search_written([("(a+)+b", 0, ["a" * 12]), ("^a", 0, ["ab", "b"])])
    assert answers == [(None, "nests a repetition inside a repetition"), ({0}, None)]


def test_a_process_that_cannot_be_created_is_no_child(monkeypatch):
    """The system refusing to create the process (OSError) is "no child can be started": matched in this process"""
    def refuse(*args, **kwargs):
        raise OSError("no more processes")
    monkeypatch.setattr(repository_regex.subprocess, "Popen", refuse)
    assert search_written([("^a", 0, ["ab", "b"])]) == [({0}, None)]


# ---------- the memo of what the children said never holds more than its limit ----------

def test_the_memo_never_holds_more_answers_than_its_limit(monkeypatch):
    """One batch larger than KNOWN_LIMIT (a scan of a large package) is answered whole and remembered only as far as
    there is room, so the memo's memory is bounded by the limit and not by the batch. Mutant: the whole batch stored
    after the memo was cleared"""
    monkeypatch.setattr(repository_regex, "KNOWN_LIMIT", 5)
    subjects = [f"a{index}" for index in range(20)] + ["b"]
    assert search_written([("^a", 0, subjects), ("^b", 0, subjects)]) == [(set(range(20)), None), ({20}, None)]
    assert len(repository_regex._known) == 5


def test_a_full_memo_is_cleared_for_the_next_look_up(monkeypatch):
    """The memo serves the single-file look-ups: when it is full, the next look-up clears it and is remembered, so a
    session does not start a child for the same path again and again. Mutant: a full memo never takes an answer"""
    monkeypatch.setattr(repository_regex, "KNOWN_LIMIT", 3)
    search_written([("^a", 0, ["a1", "a2", "a3", "a4"])])
    assert len(repository_regex._known) == 3
    assert search_written([("^a", 0, ["b"])]) == [(set(), None)]
    assert repository_regex._known == {("^a", 0, "b"): False}
    started = []
    monkeypatch.setattr(repository_regex, "_in_child", lambda *args: started.append(args) or pytest.fail("asked"))
    assert search_written([("^a", 0, ["b"])]) == [(set(), None)] and not started


# ---------- a regex that did not finish is not tried again while the process lives ----------

def _unfinished_reason(seconds="0.2"):
    return f"did not finish within {seconds} seconds and is not tried again until Headrace is started again"


def test_a_regex_that_did_not_finish_is_not_tried_again_and_is_said_again(monkeypatch):
    """The verdict of a regex that ran out of its time is kept for the process, as the probe keeps its own: the next
    look-up, with other subjects, starts no child for it and gives the same reason again (a kept verdict is no
    silence), which says how long it stays unused. Mutants: the verdict not kept (a child for every look-up); the
    kept verdict answered with nothing found"""
    _never_answers(monkeypatch)
    assert search_written([("^a", 0, ["a"])]) == [(None, _unfinished_reason())]
    monkeypatch.setattr(repository_regex, "_in_child", lambda *args: pytest.fail(f"asked again: {args}"))
    assert search_written([("^a", 0, ["ab", "b"])]) == [(None, _unfinished_reason())]
    assert search_written([("^a", 0, ["a"])]) == [(None, _unfinished_reason())]


def test_the_same_regex_twice_in_one_batch_waits_once(monkeypatch):
    """Two sub-projects with the same slow line: the second is answered by the first's verdict, not by another wait.
    Mutant: the kept verdicts not looked at when a new child takes the rest"""
    _never_answers(monkeypatch)
    started = []
    real = repository_regex._start_reader  # called once for each child of the regexes, and for nothing else

    def counted(proc, lines, **named):
        started.append(proc)
        real(proc, lines, **named)
    monkeypatch.setattr(repository_regex, "_start_reader", counted)
    answers = search_written([("^a", 0, ["a"]), ("^a", 0, ["b"]), ("^a", re.IGNORECASE, ["a"])])
    assert answers == [(None, _unfinished_reason())] * 3
    assert len(started) == 2  # one child for "^a", one for the same text with other flags: another regex


def test_a_regex_that_could_not_be_tried_is_tried_again(monkeypatch):
    """ "Could not be tried" says nothing of the regex (the total ran out, or the child was late): it is not kept, and
    the next look-up asks a child again. Mutant: every reason kept"""
    monkeypatch.setattr(repository_regex, "_CHILD_SCRIPT", "\nsys.stdin.read()\n")
    monkeypatch.setattr(repository_regex, "TOTAL_SECONDS", 0.3)
    assert search_written([("^a", 0, ["a"])]) == [(None, "could not be tried within 0.3 seconds")]
    monkeypatch.undo()
    assert search_written([("^a", 0, ["a", "b"])]) == [({0}, None)]


def test_a_regex_that_answered_before_and_then_did_not_finish_is_unused_for_every_subject(monkeypatch):
    """One verdict for a regex: once it did not finish on some subjects, its earlier answers are not served either,
    so a package is not read half with the pattern and half without. Mutant: the memo of answers asked first"""
    assert search_written([("^a", 0, ["a"])]) == [({0}, None)]
    _never_answers(monkeypatch)
    assert search_written([("^a", 0, ["b"])]) == [(None, _unfinished_reason())]
    assert search_written([("^a", 0, ["a"])]) == [(None, _unfinished_reason())]


def test_the_kept_verdicts_never_number_more_than_the_limit(monkeypatch):
    """Mutant: the verdicts kept without a bound"""
    _never_answers(monkeypatch)
    monkeypatch.setattr(repository_regex, "PATTERN_SECONDS", 0.05)
    monkeypatch.setattr(repository_regex, "KNOWN_LIMIT", 2)
    for name in ("^a", "^b", "^c"):
        search_written([(name, 0, ["x"])])
    assert len(repository_regex._unfinished) <= 2


# ---------- the first look of 2026-12-18 (order w72): the request, the one exchange, the kinds of the reasons ----------

def _request_size(monkeypatch, tmp_path, patterns, subjects):
    """The characters of the request the child reads, for patterns regexes over one list of subjects (a .Rbuildignore
    of that many lines in a package of that many paths): the stand-in child writes the length of its line to a file
    and answers each item with nothing found"""
    out = tmp_path / f"size-{patterns}-{subjects}"
    monkeypatch.setattr(repository_regex, "_CHILD_SCRIPT", (
        "\nimport json\nsys.stdout.write('ready\\n')\nsys.stdout.flush()\nline = sys.stdin.readline()\n"
        f"open({str(out)!r}, 'w').write(str(len(line)))\n"
        "for _ in json.loads(line)['items']:\n    sys.stdout.write('[]\\n')\n    sys.stdout.flush()\n"))
    names = [f"R/file{index:04d}.R" for index in range(subjects)]
    answers = search_written([(f"^line{index:04d}$", 0, names) for index in range(patterns)])
    assert answers == [(set(), None)] * patterns
    return int(out.read_text())


def test_the_request_names_each_list_of_subjects_once(monkeypatch, tmp_path):
    """F3 of the look (w72 point 1): the request holds the patterns once and the subjects once, so doubling both
    doubles it; the product (every pattern on every subject) is walked in the child only. Measured by a count, not a
    clock. Mutant: the subjects written out again for every pattern"""
    small = _request_size(monkeypatch, tmp_path, 20, 20)
    large = _request_size(monkeypatch, tmp_path, 40, 40)
    assert large < 2.5 * small, (small, large)


def test_a_batch_past_its_bound_of_pairs_says_so_and_sends_nothing_more(monkeypatch):
    """F3 (w72 point 1): what one batch may ask is a stated bound (BATCH_PAIRS: a regex times a subject); a regex that
    would pass it is not tried, not walked in this process either, and the reason says the bound, with a kind of the
    run. Mutants: the bound not asked; the bound counted per regex instead of per batch"""
    monkeypatch.setattr(repository_regex, "BATCH_PAIRS", 5, raising=False)
    seen = []
    real = repository_regex._in_child
    monkeypatch.setattr(repository_regex, "_in_child", lambda *args: seen.append(args) or real(*args))
    answers = search_written([("^a", 0, ["a", "b", "c"]), ("^b", 0, ["a", "b", "c"]), ("^c", 0, ["c", "d"])])
    assert answers[0] == ({0}, None) and answers[2] == ({0}, None)
    assert answers[1][0] is None and "5 " in answers[1][1] and "bound" in answers[1][1]
    assert answers[1][1].kind == repository_regex.OVER_BOUND
    assert all("^b" not in str(args) for args in seen)


def _ends_after_ready(monkeypatch):
    """A child that says ready, reads the request, and ends (the system's kill, a memory limit): no regex ran out of
    time"""
    monkeypatch.setattr(repository_regex, "_CHILD_SCRIPT",
                        "\nsys.stdout.write('ready\\n')\nsys.stdout.flush()\nsys.stdin.readline()\nsys.exit(0)\n")


def test_a_child_that_ends_is_said_to_have_ended_and_nothing_is_kept(monkeypatch):
    """F10 (w72 point 2): the end of a child is not a regex's time-out; the regexes left are "could not be tried",
    nothing is kept for the process, and the next look-up asks a child again. Mutant: the end read as the head's
    time-out"""
    _ends_after_ready(monkeypatch)
    answers = search_written([("^data-raw$", 0, ["data-raw"]), ("^docs$", 0, ["docs"])])
    reason = "could not be tried (the child process ended before it answered)"
    assert answers == [(None, reason)] * 2
    assert all(why.kind == repository_regex.CHILD_ENDED for _, why in answers)
    assert repository_regex._unfinished == {}
    monkeypatch.undo()
    assert search_written([("^docs$", 0, ["docs"])]) == [({0}, None)]


def test_the_probe_s_child_that_ends_is_said_to_have_ended_and_nothing_is_kept(monkeypatch):
    """F10's twin in the probe of the custom patterns, through the same one exchange: the regexes left are skipped
    as not tested (the child ended), and no verdict is kept. Mutant: the end read as the head's time-out"""
    from headrace.checkers import regex_probe
    monkeypatch.setattr(regex_probe, "_PROBE_SCRIPT",
                        "\nsys.stdout.write('ready\\n')\nsys.stdout.flush()\nsys.stdin.readline()\nsys.exit(0)\n")
    regex = "^look-f10-probe$"
    regex_probe._probe_verdicts.pop(regex, None)
    assert regex_probe.probe_custom_regexes([regex]) == {
        regex: "regex could not be tested for backtracking (its test process ended before it answered)"}
    assert regex not in regex_probe._probe_verdicts


def _answers_then_ends(monkeypatch, module, name, written):
    """A child that says ready, reads the request, writes the lines written, and ends"""
    monkeypatch.setattr(module, name, "\nsys.stdout.write('ready\\n')\nsys.stdout.flush()\nsys.stdin.readline()\n"
                                      f"sys.stdout.write({written!r})\nsys.stdout.flush()\nsys.exit(0)\n")


def test_a_child_that_ends_after_it_answered_some_items_is_replaced_for_the_rest(monkeypatch):
    """The second look's l-01: a child that answered an item and then ended is replaced by a new child for the items
    left (only a child that ends before any answer stops the exchange). Mutant: every end stops the exchange"""
    _answers_then_ends(monkeypatch, repository_regex, "_CHILD_SCRIPT", "[0]\n")
    assert search_written([("^look2-l01-a$", 0, ["look2-l01-a"]), ("^look2-l01-b$", 0, ["look2-l01-b"])]) == \
        [({0}, None), ({0}, None)]


def test_after_a_line_that_is_no_answer_the_child_is_not_trusted_any_more(monkeypatch):
    """The second look's l-03: after a line that is no answer the child is not asked again: its next line is not
    taken for the next item, a new child takes the rest (and says no answer again here). Mutant: the child kept"""
    _answers_then_ends(monkeypatch, repository_regex, "_CHILD_SCRIPT", "{}\n[0]\n")
    answers = search_written([("^look2-l03-c$", 0, ["look2-l03-c"]), ("^look2-l03-d$", 0, ["look2-l03-d"])])
    assert answers == [(None, "got no answer the child could give")] * 2, answers
    assert all(why.kind == repository_regex.NO_ANSWER for _, why in answers)


@pytest.mark.parametrize("written", ['"x"\nnull\n', "garbage\nnull\n", "[1, 2, 3]\nnull\n", '["slow", 3]\nnull\n'])
def test_the_probe_reads_a_line_that_is_no_answer_as_the_r_side_does(monkeypatch, written):
    """The second look's F10-b (brief w77, ruling 5): one exchange, one reading of an answer. A line of the probe's
    child that is no verdict (no JSON, or not a number, [a number, a length] or null) is no answer: the regex is
    skipped and its verdict not kept, and the child is not trusted any more (its next line, a verdict, is not taken
    for the next regex: the new child's first line is no answer again), as the R side reads such a line; never
    "passed", never an error that leaves the exchange (and the general line's "no separate process could be started").
    Mutants: such a line read as passed; the child kept"""
    from headrace.checkers import regex_probe
    _answers_then_ends(monkeypatch, regex_probe, "_PROBE_SCRIPT", written)
    regexes = ["^look2-f10b-1$", "^look2-f10b-2$"]
    for regex in regexes:
        regex_probe._probe_verdicts.pop(regex, None)
    said = "regex could not be tested for backtracking (its test process gave no answer it could read)"
    assert regex_probe.probe_custom_regexes(regexes) == {regex: said for regex in regexes}
    assert not set(regexes) & set(regex_probe._probe_verdicts)


def test_both_sides_read_an_answer_by_the_same_code():
    """F10-b: the reading of a child's line is written once (repository_regex.read_answer), and both callers of the
    one exchange use it"""
    import inspect
    from headrace.checkers import regex_probe
    assert callable(getattr(repository_regex, "read_answer", None))
    assert "read_answer(" in inspect.getsource(regex_probe._probe)
    assert "read_answer(" in inspect.getsource(repository_regex._in_child)
    for source in (inspect.getsource(regex_probe._probe), inspect.getsource(repository_regex._in_child)):
        assert "json.loads" not in source


def test_one_exchange_with_a_limited_child_serves_both():
    """F10 (w72 point 2): asking a limited child item by item is written once (repository_regex.ask_limited_children);
    the probe has no reader or line-waiter of its own and starts no process itself"""
    import inspect
    from headrace.checkers import regex_probe
    assert callable(getattr(repository_regex, "ask_limited_children", None))
    source = inspect.getsource(regex_probe)
    for own in ("def _start_reader", "def _await_line", "subprocess.Popen", "lines.get("):
        assert own not in source, own
    assert "ask_limited_children" in source and "ask_limited_children" in inspect.getsource(repository_regex._in_child)


def test_every_reason_is_made_with_its_kind():
    """w72 point 6: a reason is given its kind where it is made, and a road asks the kind, never the words"""
    assert admitted_regex("(")[1].kind == repository_regex.NOT_COMPILED
    assert admitted_regex("(a+)+$")[1].kind == repository_regex.NESTED
    kinds = {repository_regex.NOT_COMPILED, repository_regex.NESTED, repository_regex.DID_NOT_FINISH,
             repository_regex.OUT_OF_TIME, repository_regex.NO_CHILD, repository_regex.CHILD_ENDED,
             repository_regex.NO_ANSWER, repository_regex.OVER_BOUND}
    assert len(kinds) == 8


def test_no_road_reads_the_kind_of_a_reason_back_from_its_words():
    """w72 point 6: r_manifests and config_normalize choose a road by the reason's kind"""
    import inspect
    from headrace import config_normalize, r_manifests
    for module in (r_manifests, config_normalize):
        source = inspect.getsource(module)
        for read_back in ('why.startswith(', 'why[len('):
            assert read_back not in source, (module.__name__, read_back)


@pytest.mark.parametrize("regex", [r"(Ω+)+$", "(\u4e2d+)+$", r"([α-ω]+)+$", r"(\u0416+)+$"])  # \u4e2d: an ideograph
def test_the_reading_tries_the_characters_the_regex_names(regex):
    """F11 (w72 point 4): a set is tried on the fixed characters AND on every character the regex itself names (each
    literal, both ends of each range and their neighbours), so the plainest nested repetition in another script is
    seen to meet itself. Mutant: the reading tries the fixed characters only"""
    assert nested_repetition(regex) is True
    assert admitted_regex(regex)[0] is None


def test_an_answer_of_the_child_that_is_no_list_leaves_the_regex_unused(monkeypatch):
    """The first look at rd3, m-07 (w72 point 9): a line that is no answer is a regex not used, never "nothing found".
    Mutant: such a line read as an empty answer"""
    monkeypatch.setattr(repository_regex, "_CHILD_SCRIPT", (
        "\nsys.stdout.write('ready\\n')\nsys.stdout.flush()\nsys.stdin.readline()\nsys.stdout.write('\"x\"\\n')\n"
        "sys.stdout.flush()\nsys.stdin.read()\n"))
    monkeypatch.setattr(repository_regex, "TOTAL_SECONDS", 1.0)
    answers = search_written([("^a", 0, ["a"])])
    assert answers[0][0] is None and answers[0][1] == "got no answer the child could give"
    assert answers[0][1].kind == repository_regex.NO_ANSWER


def test_a_regex_cut_off_by_the_batch_s_time_is_not_kept_as_unfinished(monkeypatch):
    """The first look at rd3, m-13 (w72 point 9): the batch's total ran out before the regex's own time did, so the
    reason is the batch's, of the run, and nothing is kept. Mutant: every wait that ended kept as the regex's own"""
    _never_answers(monkeypatch)
    monkeypatch.setattr(repository_regex, "PATTERN_SECONDS", 5.0)
    monkeypatch.setattr(repository_regex, "TOTAL_SECONDS", 0.5)
    answers = search_written([("^a", 0, ["a"])])
    assert answers == [(None, "could not be tried within 0.5 seconds")]
    assert answers[0][1].kind == repository_regex.OUT_OF_TIME and repository_regex._unfinished == {}


def test_the_reading_tries_more_than_ascii():
    """The first look at rd3, m-09 (w72 point 9): a set of letters outside ASCII that the regex does not name (only
    the letters it excludes) meets itself on Latin-1 letters. Mutant: the fixed characters cut to ASCII"""
    assert nested_repetition(r"([^\W\d_\x00-\x7f]+)+$") is True  # word characters outside ASCII
