"""
Core second opinion - the second opinion of a project in the result of a check (the designer's answer 40 of
2026-11-27; the design of 2026-11-28, sections 1 to 3)

A second opinion is a check the project configures (config_second_opinion): after the built-in checks of a file,
Headrace asks the program the rules name about that file and takes the findings it prints into the file's result, each
of the kind second_opinion and marked with its origin (source). The principles that decide every case here: a mistake
in a gate setting never loosens the gate, and a silence never reads as a pass. So anything but a valid answer is "not
checked" with a reason that names what happened (REASONS): a note in skipped_checks (NOTE), a word in the result's
field, and, with required: true, one error-level finding of the kind made by Headrace (REQUIRED), which fails the file by
the one verdict rule that exists. No row gives a pass and none guesses a finding.

The result of a file of a project whose rules name an opinion carries the field second_opinion (field):

    {"source": <name>, "state": "answered" | "not_checked" | "not_asked", "reason": <a word of REASONS, with
     not_checked>, "ended": "tree" | "child" <how Headrace ended the program at a limit, only then>, "findings": <the
     findings of the kind in the result>, "decides": <whether the verdict is not the one its other findings give alone>,
     "command": <the argument list as run>, "program": <the absolute path started>, "enabled_by": <what consented>
     <these three only where the outcome is the program's: it was started, or its answer is remembered>}

A directory's field names command, program and enabled_by once, beside its numbers; and every output for a person
gives one line per result, ran_line, made from the field (the designer's answer 6 of 2026-12-19: "a reader should see
which program ran in this result, not once per process"; the lead's ruling 8 on design K9: from the field, not by the
notes of what a check did not use).

not_asked is the state of a file the opinion is not asked about: one outside second_opinion.files, one an exemption
exempts from the check second_opinion, and one no check runs for. required reaches none of them. A result without the
field, or with decides false, has the verdict of the built-in engine.

This module holds what a result says (the host's consent: core_second_opinion_host; the run: core_second_opinion_run;
the words of an opinion that gives no answer: core_second_opinion_reasons);
a project whose rules name no opinion has no SecondOpinion, and nothing here runs for it.
"""
import hashlib
from contextlib import contextmanager
from contextvars import ContextVar
import os
from typing import Any, Callable, Dict, Iterator, List, NamedTuple, Optional, Tuple

from . import core_second_opinion_host as host
from .checkers.base import Violation, path_in_scope
from .config_second_opinion import SECTION, opinion_text, shown_command
from .core_second_opinion_reasons import (ABSENT, ADVICE, AGAIN, BAD_SETTING, DISABLED, ENABLE_ADVICE, FAILED,
                                          LIMIT_FAILURES, NOTE, NOT_ENABLED, NOT_KNOWN, NOT_KNOWN_HERE,
                                          NOT_STARTED, OUTSIDE_FILES_NOTE, OVER_BUDGET, PERSON, READ_ADVICE, REASONS,
                                          REQUIRED, SETTING_ADVICE, TOO_LARGE, WHY_NOT)

KIND = SECTION  # the type of every finding of a second opinion; no provider can use a built-in kind's name
ANSWERED, NOT_CHECKED, NOT_ASKED = "answered", "not_checked", "not_asked"
STATES = (ANSWERED, NOT_CHECKED, NOT_ASKED)

# The end of the reason of a result whose verdict the opinion decides (the design's D3.2)
DECIDES = "; the second opinion of '{name}' decides: without its findings this file passes"


def kind_shown(violation) -> str:
    """The kind of a finding as an output for a person shows it in its tag: its type, and for a finding of a second
    opinion its origin after it ("second_opinion: reviewer"; the design's D3.1)"""
    source = getattr(violation, "__dict__", {}).get("source")
    return f"{violation.type}: {source}" if source else violation.type


def origin_tag(violation) -> str:
    """The tag of a finding of a second opinion followed by a space ("[second_opinion: reviewer] "), for an output
    that lists findings without their type; "" for every other finding"""
    return f"[{kind_shown(violation)}] " if getattr(violation, "__dict__", {}).get("source") else ""


class Outcome(NamedTuple):
    """What asking gave: the state, with not_checked the reason's word and its sentence, with answered the findings
    as the provider printed them (each a mapping valid against the answer's schema)"""
    state: str
    reason: Optional[str] = None
    sentence: Optional[str] = None
    findings: Tuple[Dict[str, Any], ...] = ()
    advice: str = ""
    ended: str = ""  # how Headrace ended the program at a limit (core_second_opinion_run.Run.ended), "" where it did not
    # the consent under which the program gave this outcome (it was started, or its answer is remembered); None where
    # no program was started: the field names the command and the program from it (ran)
    ran: Optional[host.Consent] = None


LAST_OUTCOMES = 256
# Whether the asking in hand starts no program (starting_no_program): of the call, since a server may answer two at once
_NO_PROGRAM: ContextVar[bool] = ContextVar("headrace_second_opinion_no_program", default=False)


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def not_checked(reason: str, advice: str = "", **values) -> Outcome:
    """The outcome of an opinion that was not given, with the sentence of its reason"""
    return Outcome(NOT_CHECKED, reason, REASONS[reason].format(**values), advice=advice)


def named(config: Dict) -> bool:
    """Whether the rules name a second opinion"""
    return bool(config.get(SECTION))


class SecondOpinion:
    """The second opinion the rules of a project name: its settings, and the asking of it about one file"""

    def __init__(self, settings: Dict, project_path, consent: str = ""):
        self.settings = settings
        self.project_path = project_path
        self.name: str = settings["name"]
        self.command: Optional[List[str]] = settings.get("command")
        self.required: bool = bool(settings.get("required"))
        self.files: Optional[List[str]] = settings.get("files")
        # the host's consent given for this project by the caller: the words of what gave it (the option of the
        # command line, host.OPTION, or the argument of the API, host.ARGUMENT); "": the variable alone enables.
        # given: the digest of the command it names (host.BARE: none, which enables nothing and says what to give)
        self.consent = consent
        self.given: Optional[str] = None
        # the outcome of the last asking about each file, with the digest of the text asked about (the most recent
        # LAST_OUTCOMES files): what is known of a content without asking again (known)
        self._last: Dict[str, Tuple[str, Outcome]] = {}
        # within the recheck of a file the same write has just checked (carrying): the outcome of that asking is
        # given again, answer or failure, since the content is the same (the design's 4.2)
        self.carrying = False

    def consent_now(self) -> host.Consent:
        """The host's consent for the command the rules name, asked of the one place (host.consent_for)"""
        return host.consent_for(self.project_path, self.command, self.consent, self.given)

    def asked_about(self, rel: str) -> bool:
        """Whether the opinion is asked about the file (second_opinion.files; every file without the key)"""
        return path_in_scope(self.files, rel)

    def closed(self, paths, shown: str) -> Optional[str]:
        from .core_second_opinion_closed import closed_reason  # why a write to paths is refused (Q5), or None
        return closed_reason(self, self.project_path, paths, shown)

    def shown_command(self) -> str:
        return shown_command(self.command) if self.command else ""

    def ask(self, rel: str, text: str) -> Outcome:
        """The outcome for the file rel with the text the checks read: the setting first (a fact of the rules,
        whatever the host), then the host's consent, then the program. Within starting_no_program: the setting and the
        consent, then the last outcome of this very text, then what _run decides before it starts anything; nothing is
        kept of it, so no later asking takes it"""
        # once per asking: the consent that let it run is the one it ran under (k9a-5); an unusable setting has no
        # command to consent to, and _without_asking says so first
        consent = self.consent_now() if self.command is not None else None
        fixed = self._without_asking(consent)
        if fixed is not None:
            return fixed
        if _NO_PROGRAM.get():
            return self.known(rel, text) or self._run(rel, text, consent)
        if self.carrying and rel in self._last:
            return self._last[rel][1]
        outcome = self._run(rel, text, consent)
        self._last.pop(rel, None)
        self._last[rel] = (_digest(text), outcome)
        while len(self._last) > LAST_OUTCOMES:
            del self._last[next(iter(self._last))]
        return outcome

    def _without_asking(self, consent: Optional[host.Consent] = None) -> Optional[Outcome]:
        """The outcome that is known whatever the file: the setting is unusable, or the host has not enabled external
        commands for the project; None when the program is to be asked"""
        if self.command is None:
            return not_checked(BAD_SETTING, SETTING_ADVICE)
        consent = consent or self.consent_now()
        if not consent.given:
            digest = consent.identity.digest  # no path of this machine in the advice: the digest alone
            advice = (ENABLE_ADVICE.format(command=self.shown_command(), digest=digest) if digest else
                      READ_ADVICE.format(command=self.shown_command()))  # no identity: no option to type (k9a-11)
            outcome = not_checked(NOT_ENABLED, advice)
            if consent.why_not:  # the same word, with a sentence that says which (design K9, 2.1)
                outcome = outcome._replace(sentence=WHY_NOT.format(reason=outcome.sentence, why=consent.why_not))
            return outcome
        return None

    def known(self, rel: str, text: str) -> Optional[Outcome]:
        """The outcome for the file and its text as far as it is known without asking: the one every file has
        (_without_asking), or that of the last asking about this text; None when only asking would tell"""
        fixed = self._without_asking()
        if fixed is not None:
            return fixed
        digest, outcome = self._last.get(rel, ("", None))
        return outcome if digest == _digest(text) else None

    def _run(self, rel: str, text: str, consent: host.Consent) -> Outcome:
        """The program asked about the file: its answer, or why it gave none; an outcome of the program (started, or
        its answer remembered) carries the consent it ran under"""
        from .core_second_opinion_answer import read, request
        from .core_second_opinion_run import ENDED, run_program
        remembered_as = host.answer_key(self.project_path, rel, text, self.command)
        held = host.remembered(remembered_as)
        if held is not None:  # the same content, asked about in this process within the last 300 seconds
            return Outcome(ANSWERED, findings=held, ran=consent)
        if len(text.encode("utf-8", "replace")) > host.max_bytes():
            return self._not_given(TOO_LARGE)
        key = host.command_key(self.project_path, self.command)
        wait = host.left_alone(key)
        if wait is not None:  # the breaker: no process is started, and nobody waits
            return self._not_given(DISABLED, failures=host.MAX_FAILURES, seconds=wait)
        if host.over_budget():
            return self._not_given(OVER_BUDGET, seconds=host.budget_seconds())
        if _NO_PROGRAM.get():
            return Outcome(NOT_CHECKED, NOT_KNOWN, NOT_KNOWN_HERE)
        host.announce(opinion_text(self.shown_command()), self.name, self.project_path, consent.by)
        ran = run_program(self.command, self.project_path, request(rel, text), host.time_limit_seconds(),
                          int(host.memory_megabytes() * 1024 * 1024), host.max_bytes())
        host.note_run(key, ran.seconds, ran.end in LIMIT_FAILURES)
        started = None if ran.end in NOT_STARTED else consent  # a program not found or refused by the system ran not
        if ran.end != ENDED:
            return self._not_given(ran.end, detail=ran.detail, ended=ran.ended)._replace(ran=started)
        if ran.exit_code != 0:
            how = f"exit code {ran.exit_code}" if ran.exit_code > 0 else f"signal {-ran.exit_code}"
            return self._not_given(FAILED, detail=how)._replace(ran=consent)
        findings, reason, detail = read(ran.output, text)
        if reason is not None:
            return self._not_given(reason, detail=detail)._replace(ran=consent)
        host.remember(remembered_as, findings)  # an answer, never a failure; in this process, never on disk
        return Outcome(ANSWERED, findings=findings, ran=consent)

    def _not_given(self, reason: str, ended: str = "", **values) -> Outcome:
        """The outcome of a run that gave no answer, with the limits in its sentence, what a person does, and ended"""
        values = {"command": self.command[0], "seconds": host.time_limit_seconds(),
                  "megabytes": host.memory_megabytes(), "kilobytes": host.max_kilobytes(), **values}
        advice = ADVICE.get(reason, "").format(command=self.shown_command())
        sentence = REASONS[reason].format(**values).replace(" 1 seconds", " 1 second")  # one second, singular
        return Outcome(NOT_CHECKED, reason, sentence, advice=advice, ended=ended)

    def finding(self, rel: str, severity: str, message: str, line: int = 0, suggestion: str = "") -> Violation:
        """A finding of the kind: type, file and source are Headrace's, whatever a provider printed"""
        violation = Violation(type="second_opinion", severity=severity, message=message, line=line, file=rel,
                              suggestion=suggestion)  # the literal type, read by the completeness test
        violation.__dict__["source"] = self.name
        return violation

    def taken(self, rel: str, outcome: Outcome, violations: List[Violation], skipped: List[str]) -> None:
        """The outcome taken into a file's findings and notes: an answer's findings; of an opinion not given the
        note, and with required the finding beside it"""
        for item in outcome.findings:
            violations.append(self.finding(rel, item["severity"], item["message"], item.get("line", 0),
                                           item.get("suggestion", "")))
        if outcome.state != NOT_CHECKED:
            return
        skipped.append(NOTE.format(name=self.name, reason=outcome.sentence))
        if self.required:
            violations.append(self.finding(rel, "error", REQUIRED.format(name=self.name, reason=outcome.sentence),
                                           suggestion=outcome.advice))

    def field(self, state: str, reason: Optional[str] = None, ended: str = "",
              ran: Optional[host.Consent] = None) -> Dict[str, Any]:
        """The result's field before the verdict is known (findings and decides: decided); with ran, the consent an
        outcome of the program ran under, the command, the program and what consented (ran_fields)"""
        found: Dict[str, Any] = {"source": self.name, "state": state, **({} if reason is None else {"reason": reason}),
                                 **({"ended": ended} if ended else {})}
        return {**found, "findings": 0, "decides": False, **ran_fields(ran)}


def of_rules(config: Dict, project_path) -> Optional[SecondOpinion]:
    """The second opinion the rules name, None when they name none"""
    return SecondOpinion(config[SECTION], project_path) if named(config) else None


def consented(checker, external_commands) -> None:
    """The consent of the Python API: Headrace(..., external_commands="sha256:<hex>") lets the second opinion of the
    checker's project run the command of that identity (core_second_opinion_host.program_identity, the digest headrace
    rules check prints), for that object alone; True names no command, so it enables nothing and the reason says what
    to give (question 10 (a) of 2026-12-22). Any other value (1, "yes" as a bool's word, None, False) is no consent;
    without it the variable HEADRACE_EXTERNAL_COMMANDS is the one way to enable, and no rules file can (CONFIG.md,
    section 18)"""
    if checker.second_opinion is None or not (external_commands is True or isinstance(external_commands, str)):
        return
    checker.second_opinion.consent = host.ARGUMENT
    checker.second_opinion.given = host.BARE if external_commands is True else external_commands


@contextmanager
def not_asked(guard) -> Iterator[None]:
    """Within the block the second opinion of guard's project is not asked and leaves no trace in a result: for a
    caller that reaches the file checks and is no check (headrace baseline, the benchmark), which starts no program"""
    checker = getattr(guard, "_checker", guard)
    opinion, checker.second_opinion = checker.second_opinion, None
    try:
        yield
    finally:
        checker.second_opinion = opinion


@contextmanager
def starting_no_program() -> Iterator[None]:
    """Within the block an asking starts no program: every decision before the start is made as always (SecondOpinion.ask), and
    where a check would start the program the outcome is that it is not known here. For the list of what a check leaves out
    (CoreChecker.listed_result), which is no check: a program that hangs, started for lists, would leave the command alone
    and so change what a later check says of a required opinion"""
    token = _NO_PROGRAM.set(True)
    try:
        yield
    finally:
        _NO_PROGRAM.reset(token)


@contextmanager
def carrying(guard, pre_checked: bool) -> Iterator[None]:
    """Within the block, the recheck of a file a write has just checked and written (pre_checked: the write made a
    pre-write check) carries the pre-write outcome of the second opinion, answer or failure, and starts no program:
    one safe_write starts the provider at most once. A forced write, which made no pre-write check, asks here"""
    opinion = getattr(getattr(guard, "_checker", guard), "second_opinion", None)
    if opinion is None or not pre_checked:
        yield
        return
    opinion.carrying = True
    try:
        yield
    finally:
        opinion.carrying = False


def decides_words(result) -> str:
    """DECIDES for a result (a CheckResult or an enforcement result) whose verdict its second opinion decides, ""
    for every other: the end of a sentence that says why the result does not pass"""
    field = getattr(result, "second_opinion", None)
    return DECIDES.format(name=field["source"]) if isinstance(field, dict) and field.get("decides") is True else ""


def absent_words(result) -> str:
    """ABSENT for a result whose required opinion was not given, "" for every other"""
    field = getattr(result, "second_opinion", None)
    if not isinstance(field, dict) or field.get("state") != NOT_CHECKED:
        return ""
    head = REQUIRED.format(name=field["source"], reason="")
    for violation in getattr(result, "violations", None) or ():
        message = violation.get("message", "") if isinstance(violation, dict) else getattr(violation, "message", "")
        kind = violation.get("type") if isinstance(violation, dict) else getattr(violation, "type", None)
        if kind == KIND and message.startswith(head):
            reason = field.get("reason")
            tail = AGAIN if reason in LIMIT_FAILURES else PERSON if reason in (DISABLED, OVER_BUDGET) else ""
            return ABSENT.format(name=field["source"], reason=message[len(head):], tail=tail)
    return ""


def directory_field(guard, file_results) -> Optional[Dict[str, Any]]:
    """The field second_opinion of a directory's result, numbers of its files: how many were answered, not checked
    and not asked, and for how many the opinion decides the verdict; None in a project whose rules name none"""
    opinion = getattr(getattr(guard, "_checker", guard), "second_opinion", None)
    if opinion is None:
        return None
    fields = [getattr(result, "second_opinion", None) for result in file_results]
    fields = [field for field in fields if isinstance(field, dict)]
    counts = {state: sum(1 for field in fields if field.get("state") == state) for state in STATES}
    named = next((field for field in fields if RAN_KEYS[0] in field), {})  # one command per call: named once
    return {"source": opinion.name, **counts, "decides": sum(1 for field in fields if field.get("decides") is True),
            **{key: named[key] for key in RAN_KEYS if key in named}}


# The keys of the field that name what ran (a file's field where the outcome is the program's; a directory's once)
RAN_KEYS = ("command", "program", "enabled_by")
# The one line of a result that ran a program (the designer's answer 6 of 2026-12-19), for every output for a person
RAN_LINE = "Second opinion: ran {command} ({program}) for {files}, enabled by {by}"
# Where the program of a remembered answer is no longer found on this host (the field then has no key program)
NOT_FOUND_NOW = "its program not found now"


def ran_fields(consent: Optional[host.Consent]) -> Dict[str, Any]:
    """The keys RAN_KEYS of a file's field for an outcome of the program run under consent; {} for none"""
    if consent is None:
        return {}
    found = {"command": list(consent.identity.command), "program": consent.identity.program, "enabled_by": consent.by}
    return {key: value for key, value in found.items() if value is not None}  # a program not found now: no key (k9a-4)


def ran_line(results) -> Optional[str]:
    """RAN_LINE of results (one file's result, or a directory's files), made from their fields second_opinion: the
    command, the program and what consented, and the number of files whose outcome is the program's; None when no
    program ran. The one function every output for a person calls, once per result (check's text and Markdown, both
    reports, pre-commit)"""
    from .visible import count_noun
    fields = [getattr(result, "second_opinion", None) for result in results]
    fields = [field for field in fields if isinstance(field, dict) and RAN_KEYS[0] in field]
    if not fields:
        return None
    first = fields[0]
    program = opinion_text(first["program"]) if "program" in first else NOT_FOUND_NOW  # an answer remembered (k9a-4)
    return RAN_LINE.format(command=opinion_text(shown_command(first["command"])), program=program,
                           files=count_noun(len(fields), "file"), by=first.get("enabled_by"))


# The line of an option that did not enable the checked project (the lead's ruling on the security review)
OPTION_ELSEWHERE = ("[headrace] --external-commands did not enable {root}: it is neither the project of the current "
                    "directory nor the path given; give that directory as the path, or add the item headrace rules "
                    "check prints there to HEADRACE_EXTERNAL_COMMANDS")


def by_option(guard, args, path_arg: Optional[str] = None) -> None:
    """The consent of the command line: with --external-commands among args, the second opinion of guard's project
    may run its command for this call (nothing without the option, or without an opinion). path_arg, the path the
    command was given: the option then enables the project only when it is the project of the current directory or
    path_arg is its root directory, never a project found on the way to a file (the lead's ruling, 2026-11-30)"""
    opinion = getattr(getattr(guard, "_checker", guard), "second_opinion", None)
    given = getattr(args, "external_commands", None)
    if opinion is None or not isinstance(given, str):  # absent: None; the option alone: host.BARE
        return
    if path_arg is not None and not _option_reaches(opinion.project_path, path_arg):
        import sys
        from .visible import visible
        print(visible(OPTION_ELSEWHERE.format(root=os.path.realpath(opinion.project_path))), file=sys.stderr)
        return
    opinion.consent, opinion.given = host.OPTION, given


def _option_reaches(project_path, path_arg: str) -> bool:
    from pathlib import Path
    from .project_roots import _find_project_root
    from .unsearchable import here
    from .project_place import same_file  # the same directory by identity, else by real path (K2)
    current = here()  # a current directory that is gone reaches nothing
    if current is not None and same_file(_find_project_root(Path(current)), project_path):
        return True
    return os.path.isdir(path_arg) and same_file(path_arg, project_path)


class _CoreSecondOpinion:
    """The second opinion in the check of a file (a mixin of CoreChecker): second_opinion is the project's
    SecondOpinion, None when the rules name none or the caller is no check (asking_second_opinion)"""

    second_opinion: Optional[SecondOpinion] = None

    def _opinion_asked(self, rel: str, code: str, violations: List[Violation],
                       skipped: List[str]) -> Optional[Dict[str, Any]]:
        """After the built-in checks of a file: the opinion asked about it, its findings and notes taken into
        violations and skipped; the result's field as far as it is known (None without an opinion)"""
        opinion = self.second_opinion
        if opinion is None:
            return None
        if KIND in self.partly_exempt(rel):  # the exemption's note stands for it (make_result)
            return opinion.field(NOT_ASKED)
        if not opinion.asked_about(rel):
            skipped.append(OUTSIDE_FILES_NOTE)
            return opinion.field(NOT_ASKED)
        outcome = opinion.ask(rel, code)
        opinion.taken(rel, outcome, violations, skipped)
        return opinion.field(outcome.state, outcome.reason, outcome.ended, outcome.ran)

    def _opinion_decided(self, result, field: Optional[Dict[str, Any]]):
        """result with its field second_opinion: the findings of the kind counted, and decides, whether the verdict
        is not the one the other findings give alone; the reason and the summary of a result the opinion decides end
        with DECIDES. A result of a project with an opinion that was built without asking (no check ran for the
        file) says not_asked"""
        opinion = self.second_opinion
        if opinion is None:
            return result
        field = dict(field) if field is not None else opinion.field(NOT_ASKED)
        own = [v for v in result.violations if v.type == KIND]
        field["findings"] = len(own)
        if own:
            from .core_score import decide
            others = [v for v in result.violations if v.type != KIND]
            alone = decide(others, self.go_ahead_threshold, self.duplication_max_score, self.size_max_score)[1]
            field["decides"] = alone != result.go_ahead
        clause = DECIDES.format(name=opinion.name)
        if field["decides"] and result.block_reason and not result.block_reason.endswith(clause):
            result.block_reason += clause
        if field["decides"] and result.summary and not result.summary.endswith(clause):
            result.summary += clause  # last, after the summary's parentheses (the lead's ruling on the second review)
        result.second_opinion = field
        return result


def carried(guard, made, raw):
    """made, a result rebuilt from the findings of raw's check (joined with others, as the r section's project
    findings and the new cycles of check --base are): the opinion of raw's check, with the findings and decides of
    made. guard: a Headrace or a CoreChecker"""
    checker = getattr(guard, "_checker", guard)
    field = getattr(raw, "__dict__", {}).get("second_opinion")
    if field is None or getattr(checker, "second_opinion", None) is None:
        return made
    return checker._opinion_decided(made, field)


# The one sentence of the MCP instructions on the opinion the rules name (the design's D3.6; its place among the
# deviations: mcp_deviations, the designer's addition A3): what it is, whether this host asks it, and with required
# what that does to the gate
# by its name alone, so that the gate-tier sentence of a required opinion stays short (the lead's ruling on the second
# review, 2026-11-30); enforcement_status gives the argument list
# The opinion's sentence in the MCP instructions; its name is a value of the rules file, written by the caller's
# writer of values (instruction_sentence's shown: mcp_sections._value), never quoted here (the lead's work order w70 of
# 2026-12-18, ruling 4: one writer, so that a change of its rule reaches the name too)
INSTRUCTION = "second_opinion {name}: {state}{required}"
ASKED_WORDS = "asked about each checked file"
REQUIRED_ASKED = ", and it is required: a file whose opinion is not given does not pass"
# A required opinion blocks the files it would be asked about (the scope and the exemptions say which files anything
# judges, the opinion included: the lead's ruling on G-3 of 2026-12-02; an exemption of the check second_opinion
# leaves the checks running and the opinion unasked: M4 of the review of mcp-13), within second_opinion.files
REQUIRED_BLOCKS = (", and it is required: no file the opinion is asked for passes, so safe_write blocks every write of "
                   "such a file")
# with the gate off the sentence follows the switch, and says so itself (the lead's ruling on the third look, T-3)
GATE_OFF = ", and it is required: no file the opinion is asked for passes, but enforcement is off: safe_write warns and writes"
# Whether each form of the required clause carries the gate's words (that enforcement is off), marked once, here,
# beside the forms (the lead's work order w81 of 2026-12-19 for line ra2, ruling 1; mcp_notes.GATE_WORDS for the
# sentences of the files that cannot be loaded): the instructions leave the deviation enforcement.enabled out only
# where a line made with a form marked True was sent
GATE_WORDS = {REQUIRED_ASKED: False, REQUIRED_BLOCKS: False, GATE_OFF: True}


def instruction_stated(guard, shown: Callable[[Any], str], gate_off: bool = False) -> Tuple[str, bool]:
    """(INSTRUCTION for the opinion of guard's project, "" when its rules name none, its name written by shown (the
    instructions' writer of a value of the rules file, as baseline.instruction_lines takes it); whether its required
    clause carries the gate's words, GATE_WORDS); gate_off: enforcement.enabled is false"""
    opinion = getattr(getattr(guard, "_checker", guard), "second_opinion", None)
    if opinion is None:
        return "", False
    consent = opinion.consent_now() if opinion.command is not None else None
    fixed = opinion._without_asking(consent)
    blocks = GATE_OFF if gate_off else REQUIRED_BLOCKS if fixed is not None else REQUIRED_ASKED
    within = blocks.replace("no file the opinion", "no file of second_opinion.files the opinion")
    required = "" if not opinion.required else blocks if opinion.files is None else within
    state = ASKED_WORDS if fixed is None else fixed.sentence
    if fixed is not None and consent is not None and consent.why_not is not None:  # the command by this road's writer
        state = WHY_NOT.format(reason=REASONS[NOT_ENABLED], why=consent.why_not.text(shown))  # (k9ab-1)
    return INSTRUCTION.format(name=shown(opinion.name), state=state,
                              required=required), bool(required) and GATE_WORDS[blocks]


def instruction_sentence(guard, shown: Callable[[Any], str], gate_off: bool = False) -> str:
    """INSTRUCTION for the opinion of guard's project (instruction_stated), "" when its rules name none"""
    return instruction_stated(guard, shown, gate_off)[0]


def status_key(guard) -> Dict[str, Any]:
    """{"second_opinion": {name, command, required, enabled, files, protected}} of enforcement_status (D3.6, Q5) for a
    project whose rules name an opinion (command None: unusable; files None: not written), {} for every other"""
    from .core_second_opinion_closed import protected_list
    opinion = getattr(getattr(guard, "_checker", guard), "second_opinion", None)
    if opinion is None:
        return {}
    return {SECTION: {"name": opinion.name, "command": list(opinion.command) if opinion.command else None,
                      "required": opinion.required,
                      "enabled": opinion.command is not None and opinion.consent_now().given,
                      "files": list(opinion.files) if opinion.files is not None else None,
                      "protected": protected_list(opinion, opinion.project_path)}}
