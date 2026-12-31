"""A commit refuses an R Markdown or Quarto document that holds a whole merge conflict, wherever it stands but in a string of an evaluated
R chunk (ledger row N-511; the designer's P1 of 2026-12-28, "a whole conflict left in a committed source file is not a sound source
file"): the knitted document puts its prose out as it stands, as a PHP page does its HTML (tests/test_conflict_at_a_commit.py), and no
reader of R says what is a string in its header or in its other chunks. Only the refusals of a change, at a commit and by check --base,
ask about them: no import that the scan reads stands there, so a cycle through the document is judged as ever (tests/test_conflict_in_r.py,
Q8), and a check before a write says nothing."""
import subprocess

import pytest

from conflict_texts import closing, conflict, middle, opening
from cycle_commits import git, git_env, run  # noqa: F401  (git_env: a fixture)
from headrace.source_decoding import whole_conflict, whole_conflicts
from old_side_unread import BASE, STAGED, judged, offer, passes, put
from old_side_unread import project as any_project
from test_conflict_at_a_commit import SAID, WAY_OUT, _page, _passes, _refused
from unread_changed_files import exempt, ignored, on

pytestmark = pytest.mark.usefixtures("git_env")
documents = pytest.mark.parametrize("end", ["Rmd", "qmd"])
writes = pytest.mark.parametrize("tool", ("check_new_code", "safe_write"))
CHUNK = "```{r}\nx <- 1\n```\n"
PROSE = conflict("One word.\n", "Another word.\n")
HEADER = "---\ntitle: A report\n---\n"


def lines(text):
    """The first and the last line of the first conflict"""
    each = text.split("\n")
    return tuple(next(at for at, line in enumerate(each, 1) if line.startswith(mark)) for mark in (opening()[:8], closing()[:8]))


def project(tmp_path, text, rel="a.Rmd", rules="", before="Nothing yet.\n"):
    return any_project(tmp_path, {rel: before, "b.R": "b <- 1\n"}, change={rel: text}, rules=rules, language="r")


# ---------- the refusal ----------

@documents
@pytest.mark.parametrize("road", ["staged", "tree", "hook"])
def test_a_conflict_round_one_line_of_prose_is_refused(tmp_path, monkeypatch, capsys, end, road):
    """The input of the two readers of 2026-12-29: one R chunk stands below the conflict"""
    text = "# Title\n\n" + PROSE + "\n" + CHUNK
    out = _refused(on(road, monkeypatch, capsys, project(tmp_path, text, f"a.{end}")), *lines(text))
    [said] = [line for line in out.splitlines() if SAID in line]
    assert WAY_OUT in said and "resolve the conflict" in said, said


SHOWN = {
    "no chunk at all": PROSE,
    "three parts": conflict("One.\n", "Two.\n", parent="None.\n"),
    "below a chunk": CHUNK + PROSE,
    "below the header": HEADER + PROSE + CHUNK,
    "round the header": conflict(HEADER, HEADER.replace("A report", "Another")) + CHUNK,
    "from the header into the prose": "---\n" + conflict("title: One\n---\n", "title: Two\n---\n") + CHUNK,
    "a header that does not close": "---\n" + PROSE,
    "a rule of the prose, which is no header": "Some text.\n\n---\n" + PROSE + "---\n",
    "round a chunk of another engine": conflict("```{python}\nx = 1\n```\n", "```{python}\nx = 2\n```\n"),
    "round a chunk that is not evaluated": conflict("```{r, eval=FALSE}\nx <- 1\n```\n", "```{r, eval=FALSE}\nx <- 2\n```\n"),
    "a listing, which is no chunk (THE COST: a sound text can show the lines so)": "```\n" + PROSE + "```\n",
    "a listing of a language": "```r\n" + PROSE + "```\n",
    "far apart, a title between two chunks (THE COST: a sound text)": "```{bash}\ncat <<'X'\n" + opening() + "X\n```\nTitle\n" + middle() + "```{bash}\ncat <<'X'\n" + closing() + "X\n```\n",
    "a comment of HTML": "<!--\n" + PROSE + "-->\n",
}


@pytest.mark.parametrize("name", SHOWN)
def test_marks_that_the_document_puts_out(tmp_path, monkeypatch, capsys, name):
    _refused(judged(monkeypatch, capsys, project(tmp_path, SHOWN[name]), STAGED), *lines(SHOWN[name]))


def chunk(opener, body, more=""):
    return f"Text.\n\n```{{{opener}}}\n{more}{body}```\n\n" + CHUNK


ECHO, NUMBER = conflict("echo 1\n", "echo 2\n"), conflict("x = 1\n", "x = 2\n")
NOT_READ_AS_R = {
    "the header": "---\n" + conflict("title: One\n", "title: Two\n") + "---\n" + CHUNK,
    "the header, a nested key": "---\nformat:\n  html:\n" + conflict("    toc: true\n", "    toc: false\n") + "---\n" + CHUNK,
    "below a rule at the top, before the next rule": "---\n\nText.\n\n" + PROSE + "\n---\n\nMore.\n" + CHUNK,
    "python": chunk("python", NUMBER), "python, three parts": chunk("python", conflict("x = 1\n", "x = 2\n", parent="x = 0\n")),
    "bash": chunk("bash", ECHO), "sql": chunk("sql, connection=con", conflict("SELECT 1\n", "SELECT 2\n")),
    "stan": chunk("stan, output.var='m'", conflict("real a;\n", "real b;\n")), "R by its opener, python by engine": chunk("r, engine='python'", NUMBER),
    "eval=FALSE": chunk("r, eval=FALSE", conflict("x <- 1\n", "x <- 2\n")), "#| eval: false": chunk("r", conflict("x <- 1\n", "x <- 2\n"), "#| eval: false\n"),
    "an indented chunk": "* Item\n\n  ```{bash}\n" + ECHO + "  ```\n",
    "from one chunk into the next": "```{bash}\n" + opening() + "echo 1\n" + middle() + "echo 2\n```\n\nText.\n\n```{python}\nx = 1\n" + closing() + "```\n",
}
SHOWS = {
    "a chunk that is not evaluated": chunk("r, eval=FALSE", PROSE), "a here-document of bash": chunk("bash", "cat <<'X'\n" + PROSE + "X\n"),
    "a verbatim chunk": chunk("verbatim", PROSE), "a string of python": chunk("python", 'text = """\n' + PROSE + '"""\n'),
    "a string of R that is not evaluated": chunk("r, eval=FALSE", "cat('\n" + PROSE + "')\n"),
    "each line in a chunk of its own": "It opens with\n\n```{verbatim}\n" + opening() + "```\n\nthe sides are parted by\n\n```{verbatim}\n" + middle() + "```\n\nit ends with\n\n```{verbatim}\n" + closing() + "```\n",
}


@documents
@pytest.mark.parametrize("name", NOT_READ_AS_R)
def test_a_conflict_where_no_reader_of_r_looks(tmp_path, monkeypatch, capsys, name, end):
    _refused(judged(monkeypatch, capsys, project(tmp_path, NOT_READ_AS_R[name], f"a.{end}"), STAGED), *lines(NOT_READ_AS_R[name]))


@pytest.mark.parametrize("name", SHOWS)
def test_the_cost_a_sound_chunk_that_shows_the_lines(tmp_path, monkeypatch, capsys, name):
    """THE COST: a tutorial on git; the ways out are those of every such file, or one space before each of the three lines"""
    _refused(judged(monkeypatch, capsys, project(tmp_path, SHOWS[name]), STAGED), *lines(SHOWS[name]))


def spaced(text):
    return "".join(f" {line}" for line in text.splitlines(keepends=True))


SOUND = {
    "a title": "A title\n" + middle() + "\nText.\n", "a rule in a block scalar of the header": "---\nabstract: |\n  One\n  " + middle() + "  Two\n---\n",
    "a conflict in a block scalar of the header": "---\nabstract: |\n" + spaced(PROSE) + "---\n",
    "tables": "=======  =======\n  a        b\n=======  =======\n\n+-------+\n| a     |\n+=======+\n| 1     |\n+-------+\n",
    "a diff in a chunk": chunk("bash", "git diff\n" + "".join(f"+{line}" for line in PROSE.splitlines(keepends=True))),
    "the answer of diff": chunk("bash", "diff a b\n< one\n---\n> two\n"), "a string of an evaluated chunk": chunk("r", "cat('\n" + PROSE + "')\n"),
    "comments": chunk("r, eval=FALSE", "".join(f"# {line}" for line in PROSE.splitlines(keepends=True))),
    "one space before each line, bash": chunk("bash", "cat <<'X'\n" + spaced(PROSE) + "X\n"), "one space before each line, eval=FALSE": chunk("r, eval=FALSE", spaced(PROSE)),
    "the first mark in a chunk, and a title": chunk("bash", opening()) + "Title\n" + middle(),
}


@pytest.mark.parametrize("name", SOUND)
def test_a_sound_document_passes(tmp_path, monkeypatch, capsys, name):
    _passes(judged(monkeypatch, capsys, project(tmp_path, SOUND[name] + CHUNK), STAGED))


@pytest.mark.parametrize("rules", [ignored("a.Rmd"), exempt("a.Rmd", checks=False)], ids=["ignore_patterns", "an exemption that names no check"])
def test_the_ways_out_for_a_tutorial(tmp_path, monkeypatch, capsys, rules):
    _passes(judged(monkeypatch, capsys, project(tmp_path, SHOWS["a verbatim chunk"], rules=rules), STAGED))


@pytest.mark.parametrize("breaks", ["\r\n", "\r"], ids=["CRLF", "CR"])
def test_the_lines_of_the_header_with_other_line_ends(breaks):
    text = NOT_READ_AS_R["the header"].replace("\n", breaks)
    assert whole_conflicts(text, "r", "a.Rmd", prose=True) == [(2, 6)] and whole_conflicts(text, "r", "a.Rmd") == []


MERGED = {"the header": "---\ntitle: T\ndate: {}\n---\n\n" + CHUNK, "python": "Text.\n\n```{{python}}\nx = {}\n```\n", "eval=FALSE": "Text.\n\n```{{r, eval=FALSE}}\nx <- {}\n```\n"}


@pytest.mark.parametrize("name", MERGED)
def test_a_real_merge_where_no_reader_of_r_looks(tmp_path, monkeypatch, capsys, name):
    before, ours, theirs = (MERGED[name].replace("{}", each).replace("{{", "{").replace("}}", "}") for each in ("1", "2", "3"))
    root = any_project(tmp_path, {"a.Rmd": before}, language="r")
    for branch, text in (("other", theirs), ("ours", ours)):
        git(root, "checkout", "-q", "-b", branch, *(() if branch == "other" else ("other~1",)))
        git(put(root, {"a.Rmd": text}), "commit", "-q", "-a", "-m", branch)
    assert subprocess.run(["git", "-C", str(root), "merge", "other"], capture_output=True).returncode == 1
    git(root, "add", "-A")
    _refused(judged(monkeypatch, capsys, root, STAGED), *lines((root / "a.Rmd").read_text(encoding="utf-8")))


def test_two_conflicts_of_which_one_stands_in_a_chunk(tmp_path, monkeypatch, capsys):
    text = PROSE + "```{r}\n" + conflict("x <- 1\n", "x <- 2\n") + "```\n"
    _refused(judged(monkeypatch, capsys, project(tmp_path, text), STAGED), *lines(text), ", and 1 more")


@pytest.mark.parametrize("breaks", ["\r\n", "\r"], ids=["CRLF", "CR"])
def test_the_lines_with_other_line_ends(breaks):
    text = (HEADER + CHUNK + PROSE + CHUNK).replace("\n", breaks)
    assert whole_conflicts(text, "r", "a.Rmd", prose=True) == [(7, 11)] and whole_conflicts(text, "r", "a.Rmd") == []


def test_a_real_merge_of_the_prose(tmp_path, monkeypatch, capsys):
    before, ours, theirs = (f"# Title\n\n{word} words.\n\n" + CHUNK for word in ("Some", "Our", "Their"))
    root = any_project(tmp_path, {"a.Rmd": before}, language="r")
    for branch, text in (("other", theirs), ("ours", ours)):
        git(root, "checkout", "-q", "-b", branch, *(() if branch == "other" else ("other~1",)))
        git(put(root, {"a.Rmd": text}), "commit", "-q", "-a", "-m", branch)
    assert subprocess.run(["git", "-C", str(root), "merge", "other"], capture_output=True).returncode == 1
    git(root, "add", "-A")
    _refused(judged(monkeypatch, capsys, root, STAGED), 3, 7)


@pytest.mark.parametrize("rules", [ignored("a.Rmd"), exempt("a.Rmd", checks=False)], ids=["ignore_patterns", "an exemption that names no check"])
def test_the_ways_out_for_a_sound_document(tmp_path, monkeypatch, capsys, rules):
    _passes(judged(monkeypatch, capsys, project(tmp_path, PROSE, rules=rules), STAGED))


# ---------- pins: what does not change ----------

IN_CODE = {"a chunk": ("a.Rmd", "Text.\n\n```{r}\n" + conflict("x <- 1\n", "x <- 2\n") + "```\n"),
           "round whole chunks": ("a.Rmd", conflict(CHUNK, CHUNK.replace("1", "2"))),
           "a script": ("a.R", conflict("x <- 1\n", "x <- 2\n")), "a script, round comments": ("a.R", conflict("# one\n", "# two\n"))}


@pytest.mark.parametrize("name", IN_CODE)
def test_marks_in_code_are_refused_as_before(tmp_path, monkeypatch, capsys, name):
    rel, text = IN_CODE[name]
    _refused(judged(monkeypatch, capsys, project(tmp_path, text, rel, before="# nothing\n"), STAGED), *lines(text))


IN_A_STRING = "x <- '\n" + conflict("one\n", "two\n") + "'\n"
NO_CONFLICT = {
    "a string of a chunk": ("a.Rmd", "Text.\n\n```{r}\n" + IN_A_STRING + "```\n"),
    "the comments of a chunk": ("a.Rmd", "```{r}\n" + "".join(f"# {line}\n" for line in PROSE.splitlines()) + "```\n"),
    "the first mark alone": ("a.Rmd", opening() + "Text.\n" + CHUNK), "the middle one, a title": ("a.Rmd", "A title\n" + middle() + "Text.\n"),
    "the last one": ("a.Rmd", closing() + CHUNK), "the first two": ("a.Rmd", opening() + "One.\n" + middle() + CHUNK),
    "the last two": ("a.Rmd", "One.\n" + middle() + "Two.\n" + closing()), "the first and the last": ("a.Rmd", opening() + "One.\n" + closing()),
    "the three in another order": ("a.Rmd", closing() + "One.\n" + middle() + "Two.\n" + opening()),
    "marks of ten, a stated limit": ("a.Rmd", conflict("One.\n", "Two.\n", length=10)),
    "OPEN, the stated limit of every language: a query in a string of an evaluated chunk": ("a.Rmd", '```{r}\nq <- dbGetQuery(con, "\n  SELECT id\n  FROM t\n' + conflict("  WHERE year = 2025\n", "  WHERE year = 2026\n") + '")\n```\n'),
    "a string of a script": ("a.R", IN_A_STRING),
}


@pytest.mark.parametrize("name", NO_CONFLICT)
def test_no_conflict_is_found(tmp_path, monkeypatch, capsys, name):
    rel, text = NO_CONFLICT[name]
    _passes(judged(monkeypatch, capsys, project(tmp_path, text, rel, before="# nothing\n"), STAGED))


@pytest.mark.parametrize("text", [PROSE + CHUNK, *(NOT_READ_AS_R[name] for name in ("the header", "python", "eval=FALSE"))],
                         ids=["the prose", "the header", "python", "eval=FALSE"])
def test_check_base_refuses_the_marks_and_the_check_of_the_disk_says_nothing_of_them(tmp_path, monkeypatch, capsys, text):
    repo = project(tmp_path, text)
    code, out = judged(monkeypatch, capsys, repo, BASE)
    first, last = lines(text)
    assert code == 1 and out.count(SAID) == 1 and f"{SAID}{first} to {last}" in out, out
    _passes(run(monkeypatch, capsys, repo, "check", "."))


def test_the_scan_does_not_take_the_document_for_one_in_conflict():
    """So it is unread on no old side, and no answer about a cycle moves"""
    assert whole_conflict(PROSE + CHUNK, "r", "a.Rmd") is None


PAGE = _page(conflict("<h1>One</h1>\n", "<h1>Two</h1>\n"))
BEFORE_A_WRITE = {"the prose, resolved": ("r", "a.Rmd", PROSE + CHUNK, "One.\n" + CHUNK), "the HTML, resolved": ("php", "page.php", PAGE, _page("<h1>One</h1>\n")),
                  "the header, resolved": ("r", "a.Rmd", NOT_READ_AS_R["the header"], CHUNK), "a chunk, marks brought in": ("r", "a.Rmd", CHUNK, NOT_READ_AS_R["python"]),
                  "the prose, marks brought in": ("r", "a.Rmd", CHUNK, PROSE + CHUNK), "the HTML, marks brought in": ("php", "page.php", _page(""), PAGE)}


def marks_told(found):
    return [each["note"] for each in found.get("skips") or () if "merge conflict" in each["note"]]


@writes
@pytest.mark.parametrize("name", BEFORE_A_WRITE)
def test_before_a_write_there_is_no_word_as_of_the_html_of_php(tmp_path, name, tool):
    language, rel, held, text = BEFORE_A_WRITE[name]
    found = offer(any_project(tmp_path, {rel: held}, language=language), tool, rel, text)
    assert passes(tool, found) and marks_told(found) == [], found


@writes
@pytest.mark.parametrize("language, rel, held, more, told", [("r", "a.Rmd", PROSE + CHUNK, "More.\n", 0), ("php", "page.php", PAGE, "<p>more</p>\n", 1)],
                         ids=["the prose", "the HTML of PHP"])
def test_open_a_text_that_still_holds_the_conflict(tmp_path, language, rel, held, more, told, tool):
    """OPEN: over a page in conflict, PHP has the line of a text whose conflict is still open (tests/test_open_conflict_written.py), which the
    prose has not, since the scan does not take the document for one in conflict. Both are written"""
    found = offer(any_project(tmp_path, {rel: held}, language=language), tool, rel, held + more)
    assert passes(tool, found) and len(marks_told(found)) == told, found
