"""A reader that leaves its pipe first, under pipefail (queue row MX-4 (a); review R2-M1 of f0ab1ba9, class C).

`scripts/test-matrix.sh` runs under `set -euo pipefail`. A pipeline whose last command stops reading before the end
of its input (`head -n 1`, `grep -q`, `sed ... q`, `awk ... exit`, `read`) makes the writer die of SIGPIPE once the
writer has more than a pipe buffer to give (16 KB on macOS, 64 KB on Linux); the pipeline's status is then 141 and
errexit ends the script there. The run alone's FAIL line took the first failing test that way: with about 150 timed
items failing three times (ids of about 110 characters) the script ended with status 141 before its tenth line.

The first tests run the case on the toy matrix of tests/_matrix_jobs.py: 400 failing items in every try, serial and
with --jobs=9, and a third log with no result line and 400 FAILED lines. The last test is the guard of the class: no
tracked shell script pipes into such a reader (comments and quoted text aside), but for the entries of an allow-list
that names its reason."""
import os
import re
import subprocess
from pathlib import Path

import pytest

from _matrix_jobs import SCRIPT, HOSTS, _bashes, failing_alone, many_ids

ROOT = SCRIPT.parent.parent


@pytest.mark.skipif(os.name != "posix" or not _bashes(), reason="the matrix script is a bash script")
@pytest.mark.parametrize("results", [True, False], ids=["result-lines", "failed-lines-only"])
@pytest.mark.parametrize("args", [(), ("--jobs=9",)], ids=["serial", "jobs-9"])
def test_many_timed_items_failing_three_times_still_give_the_tenth_line(matrix, args, results):
    ids = many_ids(400)
    matrix.set_timed(sorted({i.split("[")[0] for i in ids}))
    matrix.set_timing([(failing_alone(ids, results), 1)] * 3)
    done = matrix.run(*args, "--tree-sitter")
    log = matrix.work / "logs" / "timing.3.log"
    count = len(ids) if results else 0  # the tenth line counts the items its result lines name
    assert (done.returncode, done.stderr) == (1, ""), done.stdout[-2000:] + done.stderr
    assert done.stdout == matrix.expected(HOSTS) + matrix.timing(
        line=f"FAIL {count} tests alone in ts3.12 (3 of 3 runs failed: {ids[0]})") + f"  full output: {log}\n" + \
        matrix.tables(HOSTS)
    assert not (matrix.work / "tmp").exists()


# A pipe into a reader that can stop reading before the end of its input
READER = re.compile(r"""^\s*(?:
      head\b
    | grep\s+(?:[^|]*\s)?(?:-\w*[qml]\w*|--quiet|--silent|--max-count\b|--files-with(?:out)?-match(?:es)?)
    | sed\b.*(?:^|[\s;'"{0-9])[qQ](?:\d*)(?=[\s;'"}]|$)
    | awk\b.*\bexit\b
    | read\b
    )""", re.VERBOSE)
# (path, the pipeline's text after the pipe): readers allowed, each with its reason; none today
# ALLOWED counts the pipelines of a tracked shell script that end in a reader leaving its pipe first; an entry is added
# only by the lead, with a reason, seen by an independent look (L2).
ALLOWED = {}


def _shell_scripts():
    """The repository's tracked shell scripts: a name ending in .sh or .bash, or a first line that starts sh or bash"""
    listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, text=True)
    if listed.returncode == 0:
        paths = [ROOT / p for p in listed.stdout.split("\0") if p]
    else:  # a copy without git (a container's): every file but those of hidden directories
        paths = [Path(d) / f for d, dirs, files in os.walk(ROOT) for f in files
                 if not any(part.startswith(".") for part in Path(d).relative_to(ROOT).parts)]
    found = []
    for path in paths:
        if not path.is_file():
            continue
        if path.suffix in (".sh", ".bash"):
            found.append(path)
            continue
        with open(path, "rb") as handle:
            first = handle.readline(200)
        if re.match(rb"#!\s*\S*/(?:env\s+)?(?:ba)?sh\b", first) or re.match(rb"#!\s*/usr/bin/env\s+(?:ba)?sh\b", first):
            found.append(path)
    return sorted(found)


def _walk(text, start=0, state=None):
    """(index, character, whether it is code, line number, depth of parentheses) of each character of shell text from
    start: inside quotes and comments a character is no code (a quote in a comment opens nothing); `$'...'` is a
    quote whose backslash takes the next character; a command substitution `$(...)` is code again, inside double
    quotes too; a backslash takes the next character with it. A dict given as state gets, once the walk is done,
    "open": the quotes and parentheses still open at the end, each with the line it opened on"""
    stack, opened, line, counted, i = [], [], 1, 0, start
    while i < len(text):
        char, top = text[i], (stack[-1] if stack else "(")
        line, counted = line + text.count("\n", counted, i), i
        if top == "(" and char == "#" and (i == 0 or text[i - 1] in " \t\n;("):
            while i < len(text) and text[i] != "\n":
                yield i, text[i], False, line, stack.count("(")
                i += 1
            continue
        if top == "$'":
            yield i, char, False, line, stack.count("(")
            if char == "\\":
                i += 1
            elif char == "'":
                stack.pop(), opened.pop()
        elif top in ("'", '"'):
            yield i, char, False, line, stack.count("(")
            if char == top:
                stack.pop(), opened.pop()
            elif top == '"' and char == "\\":
                i += 1
            elif top == '"' and text[i:i + 2] == "$(":
                stack.append("("), opened.append(line)
                i += 1
        else:
            yield i, char, True, line, stack.count("(")
            if text[i:i + 2] == "$'":
                stack.append("$'"), opened.append(line)
                i += 1
            elif char in "'\"" or char == "(":
                stack.append(char), opened.append(line)
            elif char == ")" and stack:
                stack.pop(), opened.pop()
            elif char == "\\":
                i += 1
        i += 1
    if state is not None:
        state["open"] = list(zip(stack, opened))


def unread_forms(text):
    """[(line number, the form)] of what the reader cannot follow, so that a guard that reads nothing after it does
    not pass in silence: a here-document (its lines would be read as code), and a quote or parenthesis still open
    when the text ends (everything after it was read as quoted)"""
    found, state = [], {}
    for i, char, code, line, _ in _walk(text, state=state):
        if code and text[i:i + 2] == "<<" and text[i - 1:i] != "<" and text[i + 2:i + 3] != "<":
            found.append((line, "a here-document"))
    if state["open"]:
        found.append((state["open"][0][1], "a quote that does not close"))
    return found


def pipe_readers(text):
    """[(line number, the command after the pipe)] of every pipe of shell text whose reader can leave early. Quoted
    text (a pipe inside quotes is no pipe) and comments are passed over; the command after a pipe is read up to the
    next `|`, `;`, `&`, `)` or end of line that is code, its quoted arguments kept (an awk program's `exit`)."""
    found = []
    for i, char, code, line, _ in _walk(text):
        if code and char == "|" and text[i + 1:i + 2] != "|" and text[i - 1:i] != "|":
            command = _command_after(text, i + 1 + (text[i + 1:i + 2] == "&"))
            if READER.match(command):
                found.append((line, command.strip()))
    return found


def _command_after(text, start):
    end = len(text)
    for i, char, code, _, depth in _walk(text, start):
        if code and depth == 0 and (char in "|;&)\n") and not (char == "\n" and text[i - 1:i] == "\\"):
            end = i
            break
    return text[start:end].replace("\\\n", " ")


@pytest.mark.parametrize("text, readers", [
    ('first="$(results x | head -n 1)"\n', [(1, "head -n 1")]),
    ("a | grep -q x\nb | grep -cE x\n", [(1, "grep -q x")]),
    ("a | grep -m 1 x\na | grep --max-count=1 x\n", [(1, "grep -m 1 x"), (2, "grep --max-count=1 x")]),
    ("a | sed -n 1p\na | sed '1q'\na | sed -n '/x/{p;q}'\n", [(2, "sed '1q'"), (3, "sed -n '/x/{p;q}'")]),
    ("a | awk 'NR == 1 { print; exit }'\na | awk '{ print $3 }'\n", [(1, "awk 'NR == 1 { print; exit }'")]),
    ("a | read x\na | while read -r x; do :; done\n", [(1, "read x")]),
    ("# a | head -n 1\necho 'a | head -n 1' \"b | head\"\n", []),
    ("a || head -n 1\na |& head -n 1\n", [(2, "head -n 1")]),
    ("x=$(a | \\\n  head -n 1)\nb | head\n", [(1, "head -n 1"), (3, "head")]),
    ("a | sort -u | tail -n 1 | wc -l\n", []),
    ("# the run's own\nx=1  # one\na | head -n 1\necho \"${#x}\" | head\n", [(3, "head -n 1"), (4, "head")]),
], ids=["head", "grep-q", "grep-m", "sed-q", "awk-exit", "read", "comments-and-quotes", "or-and-pipe-stderr",
        "continued-line", "readers-to-the-end", "apostrophes-in-comments"])
def test_the_reader_of_the_guard(text, readers):
    assert pipe_readers(text) == readers


@pytest.mark.parametrize("text, readers, unread", [
    ("x=$'it\\'s'\na | head -1\n", [(2, "head -1")], []),
    ("x=$'a\\tb' y=${x%%'}'*}\na | head -1\n", [(2, "head -1")], []),
    ("cat <<EOF\nit's here\nEOF\na | head -1\n", [], [(1, "a here-document"), (2, "a quote that does not close")]),
    ("cat <<'EOF'\nx | head -1\nEOF\n", [(2, "head -1")], [(1, "a here-document")]),
    ("cat <<<'one'\na | head -1\n", [(2, "head -1")], []),
    ("echo 'open\na | head -1\n", [], [(1, "a quote that does not close")]),
    ("echo \"$(a | grep -q x\n", [(1, "grep -q x")], [(1, "a quote that does not close")]),
], ids=["ansi-c-escaped-quote", "ansi-c-and-expansion", "here-document", "quoted-here-document", "here-string",
        "open-single-quote", "open-substitution"])
def test_the_reader_of_the_guard_says_what_it_cannot_read(text, readers, unread):
    """Round 3, review L-5 of f81ea721: a form the reader does not follow (a here-document) or a walk that ends inside
    a quote is named, never passed over in silence; `$'...'` with an escaped quote is read"""
    assert (pipe_readers(text), unread_forms(text)) == (readers, unread)


def test_no_shell_script_pipes_into_a_reader_that_can_leave_early():
    """The guard of the class: under pipefail such a pipeline fails with status 141 once its writer has more than a
    pipe buffer to give, and errexit ends the script there. Read every line, or take the first line with `sed -n 1p`
    or `awk 'NR == 1'` without `exit`"""
    scripts = _shell_scripts()
    assert ROOT / "scripts" / "test-matrix.sh" in scripts
    unread = [f"{path.relative_to(ROOT).as_posix()}:{line}: {form}" for path in scripts
              for line, form in unread_forms(path.read_text(encoding="utf-8"))]
    assert unread == [], "the guard cannot read past these lines (it would see no pipe after them):\n" + "\n".join(unread)
    found = [(path.relative_to(ROOT).as_posix(), line, command) for path in scripts
             for line, command in pipe_readers(path.read_text(encoding="utf-8"))]
    assert [f"{path}:{line}: | {command}" for path, line, command in found if (path, command) not in ALLOWED] == []
    still = {(path, command) for path, _, command in found}
    assert sorted(set(ALLOWED) - still) == []  # an entry names a reader that is still there
