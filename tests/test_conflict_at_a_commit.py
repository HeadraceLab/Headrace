"""A commit refuses a changed file whose code holds a whole merge conflict (ledger row N-459; the designer's P1 of 2026-12-28,
section 3: "a whole conflict left in a committed source file is not a sound source file"), in every language that is checked. At
pre-commit, staged or not, and in the hook; check --base in test_conflict_at_check_base.py; a check of the disk and a check before
a write say nothing of the marks."""
import os
import subprocess
from pathlib import Path

import pytest

import headrace

from conflict_texts import JAVASCRIPT, LANGUAGES, PYTHON, closing, conflict, in_strings, middle, opening
from cycle_commits import git, git_env, run  # noqa: F401  (git_env: a fixture)
from cycle_projects import BASES, path, source
from headrace import Headrace
from headrace.hooks import GitHooks
from old_side_unread import CANNOT, CLOSES, STAGED, cycles, judged, offer, project, put, records
from test_old_side_conflict_write import GAP, _merge
from unread_changed_files import exempt, ignored

pytestmark = pytest.mark.usefixtures("git_env")
SAID = "a whole merge conflict stands in the file, lines "
WAY_OUT = "enforcement.ignore_patterns"
AT_ERROR = "dependency_cycles:\n  severity: error\n"
js = JAVASCRIPT.file


def _told(out):
    """The lines of an output that name the marks"""
    return [line for line in out.splitlines() if SAID in line]


def _refused(outcome, first, last, more=""):
    """Exit code 1, and one finding that names the lines"""
    code, out = outcome
    assert len(_told(out)) == 1 and f"{SAID}{first} to {last}{more}" in _told(out)[0], out
    assert code == 1 and "check did not pass" in out and "check passed" not in out, out
    return out


def _passes(outcome):
    code, out = outcome
    assert _told(out) == [] and code == 0, out
    return out


def _round_the_body(language):
    """(the files of HEAD, the path in conflict, its text): marks round the body, the imports as they were"""
    texts = LANGUAGES[language]
    return texts.beside(a=["b"], b=["a"]), texts.place("a"), texts.round_body("b")


def _body(before, one, two, after):
    return before + one + after, before + conflict(one, two) + after


# language -> (the path, the other files, the text in HEAD and the marked one)
SIX = {
    "csharp": ("src/A.cs", {}, *_body("namespace App;\n\npublic class A\n{\n    public int One()\n    {\n", "        return 1;\n",
                                      "        return 2;\n", "    }\n}\n")),
    "kotlin": ("src/A.kt", {}, *_body("fun one(): Int {\n", "    return 1\n", "    return 2\n", "}\n")),
    "swift": ("Sources/App/a.swift", {}, *_body("func one() -> Int {\n", "    return 1\n", "    return 2\n", "}\n")),
    "rust": ("src/lib.rs", {"Cargo.toml": '[package]\nname = "demo"\nversion = "0.1.0"\n'},
             *_body("pub fn one() -> i32 {\n", "    1\n", "    2\n", "}\n")),
    "php": ("src/a.php", {}, *_body("<?php\nfunction one()\n{\n", "    return 1;\n", "    return 2;\n", "}\n")),
    "php, in the HTML": ("page.php", {}, *_body("<html>\n<body>\n", "<h1>One</h1>\n", "<h1>Two</h1>\n", "<?php echo 1; ?>\n</body>\n")),
    "r": ("a.R", {}, *_body("one <- function() {\n", "  1\n", "  2\n", "}\n")),
}


def _lines(text):
    """The lines of the first conflict of text, counted from 1"""
    found = text.split("\n")
    return (next(n for n, line in enumerate(found, 1) if line.startswith("<" * 7)),
            next(n for n, line in enumerate(found, 1) if line.startswith(">" * 7)))


# ---------- refused ----------

@pytest.mark.parametrize("language", [name for name in LANGUAGES if name != "python"])
def test_a_staged_file_in_conflict_is_refused(tmp_path, monkeypatch, capsys, language):
    files, rel, text = _round_the_body(language)
    repo = project(tmp_path, files, change={rel: text}, language=LANGUAGES[language].language)
    out = _refused(judged(monkeypatch, capsys, repo, STAGED), *_lines(text))
    assert f"❌ {rel}: 1 error" in out and "circular dependency" not in out, out


def test_a_python_file_with_the_marks_in_strings_is_refused(tmp_path, monkeypatch, capsys):
    tail = "\n\n" + PYTHON.body(0)
    repo = project(tmp_path, PYTHON.beside(a=["b"], b=["a"]), change={"a.py": in_strings("import b\n", "import b\n", tail)})
    _refused(judged(monkeypatch, capsys, repo, STAGED), 2, 14)


@pytest.mark.parametrize("language", SIX)
def test_so_it_is_in_the_other_languages(tmp_path, monkeypatch, capsys, language):
    rel, beside, whole, marked = SIX[language]
    repo = project(tmp_path, {**beside, rel: whole}, change={rel: marked}, language=language.split(",")[0])
    _refused(judged(monkeypatch, capsys, repo, STAGED), *_lines(marked))


def _page(title):
    return "<!doctype html>\n<html>\n" + title + (
        "<?php if ($t) { ?>\n<p>it's `one` \"text\"</p>\n<?php } ?>\n</html>\n")


@pytest.mark.parametrize("staged", [("--staged",), ()], ids=["staged", "tree"])
def test_a_merge_of_the_html_of_a_php_page(tmp_path, monkeypatch, capsys, staged):
    """The marks stand in the inline HTML, which PHP puts out as it is: both branches changed the title. After git add for
    --staged"""
    before, ours, theirs = (_page(f"<h1>{title}</h1>\n<p>{title}</p>\n") for title in ("Title", "Ours", "Theirs"))
    root = project(tmp_path, {"page.php": before}, language="php")
    for branch, text in (("other", theirs), ("ours", ours)):
        git(root, "checkout", "-q", "-b", branch, *(() if branch == "other" else ("other~1",)))
        put(root, {"page.php": text})
        git(root, "commit", "-q", "-a", "-m", branch)
    assert subprocess.run(["git", "-C", str(root), "merge", "other"], capture_output=True).returncode == 1
    text = (root / "page.php").read_text(encoding="utf-8")
    if staged:
        git(root, "add", "-A")
    _refused(run(monkeypatch, capsys, root, "pre-commit", *staged), *_lines(text))


@pytest.mark.parametrize("text", [_page("<h1>Title</h1>\n"), _page("<h1>Title</h1>\n<?php $t = 1; ?>\n"),
                                  "<?php\n$shown = '\n" + conflict("a\n", "b\n") + "';\n", "<?php\n/*\n" + conflict("a\n", "b\n") + "*/\n",
                                  "<?php\n$shown = <<<TEXT\n" + conflict("a\n", "b\n") + "TEXT;\n",
                                  "<?php\n__halt_compiler();\n" + conflict("a\n", "b\n")],
                         ids=["HTML without marks", "HTML and code without marks", "a string", "a comment", "a heredoc", "data"])
def test_a_php_file_that_holds_no_conflict_passes(tmp_path, monkeypatch, capsys, text):
    repo = project(tmp_path, {"page.php": "<?php\n"}, change={"page.php": text}, language="php")
    _passes(judged(monkeypatch, capsys, repo, STAGED))


def _php(name, *imports, tail=""):
    return source("php", name, imports) + tail


HTML_MARKS = "?>\n" + conflict("<p>one</p>\n", "<p>two</p>\n")


@pytest.mark.parametrize("closes", [False, True], ids=["no cycle", "a new cycle"])
def test_the_marks_in_the_html_move_no_answer_about_a_cycle(tmp_path, monkeypatch, capsys, closes):
    """PHP is of the families of row N-476: a commit names the new cycle, a warning by default, as it did, and before a write
    neither the marks nor the cycle through the file have a record"""
    alpha, beta = path("php", "alpha"), path("php", "beta")
    base = {"composer.json": BASES["php"][1]["composer.json"], alpha: _php("alpha"), beta: _php("beta", "alpha")}
    imports = ("beta",) if closes else ()
    repo = project(tmp_path, base, change={alpha: _php("alpha", *imports, tail=HTML_MARKS)}, language="php")
    code, out = judged(monkeypatch, capsys, repo, STAGED)
    assert out.count("this commit closes a circular dependency") == closes and CANNOT not in out, out
    disk = project(tmp_path, {**base, alpha: _php("alpha", *imports, tail=HTML_MARKS)}, language="php", name="disk")
    found = offer(disk, "check_new_code", alpha, _php("alpha", "beta"))
    assert found["go_ahead"] and records(found) == [], found
    assert len(cycles(found)) == (not closes), found


FILES, REL, MARKED = _round_the_body("javascript")


def test_without_staged_the_file_of_the_disk_is_refused(tmp_path, monkeypatch, capsys):
    repo = put(project(tmp_path, FILES, language="javascript"), {REL: MARKED})
    _refused(run(monkeypatch, capsys, repo, "pre-commit"), 2, 6)


def test_the_installed_hook_refuses_the_commit(tmp_path):
    repo = project(tmp_path, FILES, change={REL: MARKED}, language="javascript")
    assert GitHooks(str(repo)).install(["pre-commit"])["success"]
    head = git(repo, "rev-parse", "HEAD")
    env = dict(os.environ, PYTHONPATH=str(Path(headrace.__file__).resolve().parents[1]))  # the hook imports the checker
    done = subprocess.run(["git", "-C", str(repo), "commit", "-m", "the change"], env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 1 and git(repo, "rev-parse", "HEAD") == head, done
    assert len(_told(done.stdout + done.stderr)) == 1, done


def test_marks_that_the_last_commit_holds_already_are_refused_where_the_file_changes(tmp_path, monkeypatch, capsys):
    """The changed file still holds them, whatever line the commit changes. Beside it stands the line of the old cycle, of which the
    marked text cannot tell whether it is old (tests/test_conflict_in_the_base.py)"""
    repo = project(tmp_path, FILES, {REL: MARKED}, change={REL: MARKED + "// a comment\n"}, language="javascript")
    assert _refused(judged(monkeypatch, capsys, repo, STAGED), 2, 6).count(CANNOT) == 1


@pytest.mark.parametrize("conflicts, more", [(2, ", and 1 more"), (4, ", and 3 more")])
def test_several_conflicts_have_one_finding_that_counts_them(tmp_path, monkeypatch, capsys, conflicts, more):
    text = MARKED + "".join(conflict(f"export const m{n} = 1;\n", f"export const m{n} = 2;\n") for n in range(conflicts - 1))
    repo = project(tmp_path, FILES, change={REL: text}, language="javascript")
    _refused(judged(monkeypatch, capsys, repo, STAGED), 2, 6, more)


@pytest.mark.parametrize("language", ["javascript", "java 14"])
def test_a_merge_left_unresolved_is_refused_without_staged(tmp_path, monkeypatch, capsys, language):
    """git lists the unmerged file there. The scan reads the imports of both sides, so a new cycle is named beside the marks: an
    error in JavaScript, a warning in Java, where the marks alone refuse"""
    texts = LANGUAGES[language]

    def a(*names):
        return texts.imports(*names)
    gap = GAP if language == "javascript" else ""
    before, ours, theirs = (texts.whole(a(*names) + gap, texts.body(0)) for names in ((), ("b",), ("c",)))
    repo = _merge(tmp_path, texts, {**texts.beside(b=["a"], c=["a"]), texts.place("a"): before}, {texts.place("a"): ours},
                  {texts.place("a"): theirs})
    text = (repo / texts.place("a")).read_text(encoding="utf-8")
    out = _refused(run(monkeypatch, capsys, repo, "pre-commit"), *_lines(text))
    assert CLOSES.search(out) and ("2 errors" if language == "javascript" else "1 error, 1 warning") in out, out


def test_open_a_sound_text_with_the_lines_in_two_comments_is_refused(tmp_path, monkeypatch, capsys):
    """THE ACCEPTED COST of the rule; the way out is the file left out of every check (below)"""
    repo = project(tmp_path, FILES, change={REL: SOUND}, language="javascript")
    _refused(judged(monkeypatch, capsys, repo, STAGED), *_lines(SOUND))


@pytest.mark.parametrize("staged", [("--staged",), ()], ids=["staged", "tree"])
@pytest.mark.parametrize("kind", ["marks", "a sound text"])
def test_the_command_prints_the_way_out(tmp_path, monkeypatch, capsys, kind, staged):
    """Read from what pre-commit prints: a person who has only the output learns how a sound file is left out"""
    text = {"marks": MARKED, "a sound text": SOUND}[kind]
    repo = put(project(tmp_path, FILES, language="javascript"), {REL: text})
    if staged:
        git(repo, "add", REL)
    [line] = _told(run(monkeypatch, capsys, repo, "pre-commit", *staged)[1])
    assert line.count(WAY_OUT) == 1 and "resolve the conflict" in line, line


SOUND = js("a", "b") + "/*\n" + opening() + "*/\nexport const shown = 1;\n/*\n" + middle() + closing() + "*/\n"


@pytest.mark.parametrize("written", ["before", "with the marks on the disk"])
def test_a_baseline_does_not_cover_it(tmp_path, monkeypatch, capsys, written):
    """No baseline holds a parse_error, and a file that has one is judged as without a baseline"""
    repo = project(tmp_path, FILES, language="javascript")
    if written != "before":
        put(repo, {REL: MARKED})
    assert run(monkeypatch, capsys, repo, "baseline", "--force")[0] == 0
    put(repo, {REL: MARKED})
    git(repo, "add", REL)
    _refused(judged(monkeypatch, capsys, repo, STAGED), 2, 6)


def test_an_exemption_cannot_name_its_check(tmp_path, monkeypatch, capsys):
    rules = f"exemptions:\n  - pattern: '{REL}'\n    reason: test\n    checks: [parse_error]\n"
    repo = project(tmp_path, FILES, change={REL: MARKED}, language="javascript", rules=rules)
    _refused(judged(monkeypatch, capsys, repo, STAGED), 2, 6)


def test_the_finding_as_a_program_reads_it(tmp_path):
    """The verdict of the object that pre-commit makes; the suggestion does not say that the other checks were not made"""
    root = project(tmp_path, FILES, change={REL: MARKED}, language="javascript")
    found = Headrace(str(root), gitignore=False, tracked_paths=True).check_bytes(REL, MARKED.encode())
    [said] = [each for each in found.violations if each.type == "parse_error"]
    assert (said.severity, said.line, said.file) == ("error", 2, REL) and not found.go_ahead
    assert said.message == SAID + "2 to 6; " + said.suggestion
    assert WAY_OUT in said.suggestion and "not made" not in said.suggestion and "skipped" not in said.suggestion, said


# ---------- what stays ----------

def test_a_python_file_that_does_not_parse_has_its_one_parse_error(tmp_path, monkeypatch, capsys):
    """With it stands, as before, the finding that the cycle step did not run for the file"""
    files, rel, text = _round_the_body("python")
    code, out = judged(monkeypatch, capsys, project(tmp_path, files, change={rel: text}), STAGED)
    assert _told(out) == [] and out.count("cannot parse Python code") == 1 and code == 1, out
    assert f"the dependency cycle check of this commit did not run for {rel}" in out and f"❌ {rel}: 2 errors" in out, out


@pytest.mark.parametrize("text", [
    js("a", "b") + "export const shown = `\n" + conflict("a\n", "b\n") + "`;\n", js("a", "b") + "/*\n" + conflict("a\n", "b\n") + "*/\n",
    js("a", "b") + "export const shown = `\n" + conflict("${1}\n", "${2}\n") + "`;\n",
    JAVASCRIPT.round_body("b", length=10)], ids=["a template", "a comment", "a template with holes", "OPEN: marks of ten"])
def test_a_text_that_is_no_conflict_passes(tmp_path, monkeypatch, capsys, text):
    _passes(judged(monkeypatch, capsys, project(tmp_path, FILES, change={REL: text}, language="javascript"), STAGED))


def test_a_marked_file_that_the_commit_does_not_change_has_no_finding(tmp_path, monkeypatch, capsys):
    other = {"src/d.js": js("d")}
    repo = project(tmp_path, {**FILES, REL: MARKED, **other}, change={"src/d.js": js("d", number=1)}, language="javascript")
    assert _passes(judged(monkeypatch, capsys, repo, STAGED)).count(CANNOT) == 1  # the line of the old cycle through it


@pytest.mark.parametrize("text", [MARKED, SOUND], ids=["marks", "a sound text"])
@pytest.mark.parametrize("rules", [ignored(REL), exempt(REL, checks=False)], ids=["ignore_patterns", "exemptions"])
def test_a_file_left_out_of_every_check_passes(tmp_path, monkeypatch, capsys, rules, text):
    repo = project(tmp_path, FILES, change={REL: text}, language="javascript", rules=rules)
    _passes(judged(monkeypatch, capsys, repo, STAGED))


def test_no_other_road_says_a_word_of_the_marks(tmp_path, monkeypatch, capsys):
    """A check of the disk and one before a write are as they were"""
    repo = project(tmp_path, FILES, change={REL: MARKED}, language="javascript")
    _passes(run(monkeypatch, capsys, repo, "check", "."))
    assert Headrace(str(repo)).check_file(REL).go_ahead
    assert Headrace(str(repo)).check_bytes(REL, MARKED.encode()).go_ahead
    clean = project(tmp_path, FILES, language="javascript", name="clean")
    found = offer(clean, "check_new_code", REL, MARKED)
    assert found["go_ahead"] and SAID not in str(found), found


@pytest.mark.parametrize("rel, text", [("README.md", conflict("one\n", "two\n")), ("package.json", conflict('{"a": 1}\n', '{"a": 2}\n'))])
def test_a_file_that_no_check_reads_is_not_asked(tmp_path, monkeypatch, capsys, rel, text):
    """A stated limit"""
    repo = project(tmp_path, {**FILES, rel: "{}\n"}, change={rel: text}, language="javascript")
    _passes(judged(monkeypatch, capsys, repo, STAGED))
