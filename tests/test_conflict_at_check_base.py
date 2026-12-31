"""`headrace check [<path>] --base <ref>` refuses each file that it checks as one of the change and whose code holds a whole merge
conflict, by the finding of a commit (ledger row N-459; test_conflict_at_a_commit.py); every other finding stands, and the files
and the roads named here have no word of the marks. "The marked file" is changed and on the disk; the command is
`check . --base HEAD` unless a test says otherwise."""
import json
import os

import pytest

import test_conflict_at_a_commit as at_a_commit
from conflict_texts import JAVASCRIPT, LANGUAGES, PYTHON, case, conflict, in_strings
from cycle_commits import git, git_env, run  # noqa: F401  (git_env: a fixture)
from headrace import Headrace
from headrace.core import CoreChecker
from old_side_unread import BASE, CLOSES, COMMANDS, STAGED, commit, cycles, judged, project, put, since
from test_conflict_at_a_commit import (FILES, MARKED, REL, SAID, SIX, SOUND, WAY_OUT, _lines, _passes, _refused, _round_the_body,
                                       _told)
from test_old_side_conflict_write import GAP, _merge
from test_old_side_unread_layers import RULES as LAYER_CYCLES
from test_unmerged_files_named import _unmerged
from unread_changed_files import exempt, ignored

pytestmark = pytest.mark.usefixtures("git_env")
js = JAVASCRIPT.file
OTHER = {"src/d.js": js("d", number=1)}  # a sound change beside the marked file
IN_NO_CYCLE = JAVASCRIPT.beside(a=["b"], b=[])  # for a revision that holds the marks: MARKED over it closes no cycle


def _inputs_of(test):
    """The parametrize mark of a test of a commit: the same inputs here, and no copy of them"""
    [mark] = [each for each in test.pytestmark if each.name == "parametrize"]
    return pytest.mark.parametrize(*mark.args, **mark.kwargs)


# ---------- what the command finds beside the marks stays ----------

@pytest.mark.parametrize("language", ["javascript", "typescript", "go", "cpp"])
def test_a_new_cycle_that_the_marked_file_closes_is_refused_by_name(tmp_path, monkeypatch, capsys, language):
    texts = LANGUAGES[language]
    rel = texts.place("a")
    repo = project(tmp_path, texts.beside(a=[], b=["a"]), change={rel: texts.round_body("b")}, language=texts.language)
    code, found = since(monkeypatch, capsys, repo)
    assert [(each["file"], each["severity"]) for each in cycles(found)] == [(rel, "error")] and code == 1, found
    assert CLOSES.search(cycles(found)[0]["message"]) and texts.place("b") in cycles(found)[0]["message"], found


LAYERS = """layers:
  - name: views
    pattern: 'src/a.js'
    forbidden_dependencies: [stores]
  - name: stores
    pattern: 'src/b.js'
"""
PACKAGE = "import { get } from 'axios';\n"
# (the rules, the import that they forbid)
FORBIDDEN = {"a layer": (LAYERS, JAVASCRIPT.imports("b")), "a package": ("forbidden_packages: [axios]\n", PACKAGE)}
# the marked file, from the import that is forbidden
FORMS = {"outside the marks": lambda line: line + conflict(JAVASCRIPT.body(1), JAVASCRIPT.body(2)),
         "on one side": lambda line: conflict(line, "") + JAVASCRIPT.body(1)}


def _forbidden(tmp_path, kind, form, name="repo"):
    """A project whose marked file has an import that its rules forbid"""
    rules, line = FORBIDDEN[kind]
    return project(tmp_path, JAVASCRIPT.beside(a=[], b=[]), change={REL: FORMS[form](line)}, language="javascript", rules=rules, name=name)


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("kind", FORBIDDEN)
def test_a_forbidden_import_of_the_marked_file_is_refused(tmp_path, monkeypatch, capsys, kind, form):
    code, found = since(monkeypatch, capsys, _forbidden(tmp_path, kind, form))
    told = [(each["file"], each["severity"]) for each in found["violations"] if each["type"] == "dependency"]
    assert told == [(REL, "error")] and code == 1, found


def test_a_python_file_that_does_not_parse_has_its_one_parse_error(tmp_path, monkeypatch, capsys):
    """Beside it stands the finding that the cycle step did not run for the file"""
    files, rel, text = _round_the_body("python")
    code, found = since(monkeypatch, capsys, project(tmp_path, files, change={rel: text}))
    told = [(each["type"], each["severity"], each["file"]) for each in found["violations"] if each["severity"] == "error"]
    assert told == [("parse_error", "error", rel), ("dependency_cycle", "error", rel)] and code == 1, found
    assert SAID not in json.dumps(found) and "cannot parse Python code" in found["violations"][0]["message"], found
    assert f"the dependency cycle check of the changes since HEAD did not run for {rel}" in cycles(found)[0]["message"], found


def test_a_new_cycle_beside_the_marked_file_is_refused_by_name(tmp_path, monkeypatch, capsys):
    """The marked file is in no cycle, and the changed file that closes one holds no marks"""
    files = JAVASCRIPT.beside(a=[], c=[], d=["c"])
    change = {REL: JAVASCRIPT.round_body(), "src/c.js": js("c", "d")}
    code, found = since(monkeypatch, capsys, project(tmp_path, files, change=change, language="javascript"))
    assert [each["file"] for each in cycles(found)] == ["src/c.js"] and code == 1, found
    assert CLOSES.search(cycles(found)[0]["message"]), found


# ---------- no word of the marks ----------

def test_a_marked_file_that_does_not_differ_has_no_word(tmp_path, monkeypatch, capsys):
    repo = project(tmp_path, {**IN_NO_CYCLE, REL: MARKED}, change=OTHER, language="javascript")
    _passes(judged(monkeypatch, capsys, repo, BASE))


@pytest.mark.parametrize("text", [MARKED, SOUND], ids=["marks", "a sound text"])
@pytest.mark.parametrize("rules", [ignored(REL), exempt(REL, checks=False)], ids=["ignore_patterns", "exemptions"])
def test_a_file_left_out_of_every_check_passes(tmp_path, monkeypatch, capsys, rules, text):
    repo = project(tmp_path, FILES, change={REL: text}, language="javascript", rules=rules)
    _passes(judged(monkeypatch, capsys, repo, BASE))


def test_a_file_outside_the_scope_passes_and_is_counted_as_not_checked(tmp_path, monkeypatch, capsys):
    """A stated limit: the exit code alone does not tell"""
    repo = project(tmp_path, FILES, change={REL: MARKED}, language="javascript", rules="scope: ['src/b.js']\n")
    out = _passes(judged(monkeypatch, capsys, repo, BASE))
    assert "outside the scope" in out, out


def test_no_road_without_a_base_says_a_word_of_the_marks(tmp_path, monkeypatch, capsys):
    repo = project(tmp_path, FILES, change={REL: MARKED}, language="javascript")
    for argv in (("check", "."), ("check", REL), ("report", ".")):
        _passes(run(monkeypatch, capsys, repo, *argv))
    assert Headrace(str(repo)).check_file(REL).go_ahead
    assert Headrace(str(repo)).check_bytes(REL, MARKED.encode()).go_ahead
    for tool, asked in (("check_project", {}), ("check_new_code", {"file_path": REL, "code": MARKED})):
        found = _tool(repo, tool, asked)
        assert found["go_ahead"] and SAID not in json.dumps(found), found


def _tool(repo, name, asked):
    """The answer of an MCP tool"""
    from headrace.tools import get_all_tools
    [tool] = [each for each in get_all_tools() if each.get_name() == name]
    return tool.execute_tool(Headrace(str(repo)), asked)


@_inputs_of(at_a_commit.test_a_text_that_is_no_conflict_passes)
def test_a_text_that_is_no_conflict_passes(tmp_path, monkeypatch, capsys, text):
    _passes(judged(monkeypatch, capsys, project(tmp_path, FILES, change={REL: text}, language="javascript"), BASE))


def test_open_a_tracked_file_that_gitignore_names_is_not_checked(tmp_path, monkeypatch, capsys):
    """OPEN, a stated limit: pre-commit asks no .gitignore, so it refuses the file"""
    repo = project(tmp_path, FILES, {".gitignore": f".headrace/cache/\n{REL}\n"}, change={REL: MARKED}, language="javascript")
    assert git(repo, "diff", "--cached", "--name-only").split() == [REL]
    code, found = since(monkeypatch, capsys, repo)
    assert (code, found["files"], found["violations"]) == (0, [], []) and SAID not in json.dumps(found), found
    _refused(judged(monkeypatch, capsys, repo, STAGED), 2, 6)


def test_a_marked_file_in_a_hidden_directory_is_refused_where_the_path_names_it(tmp_path, monkeypatch, capsys):
    """A stated limit: the scan skips hidden directories, so check . --base does not check the file; pre-commit refuses it"""
    rel = ".storybook/main.js"
    repo = project(tmp_path, {**FILES, rel: js("main")}, change={rel: MARKED, **OTHER}, language="javascript")
    assert [each["file"] for each in _unmarked(since(monkeypatch, capsys, repo))["files"]] == ["src/d.js"]
    _refused(judged(monkeypatch, capsys, repo, STAGED), 2, 6)
    for path in (".storybook", rel):
        _refuses(since(monkeypatch, capsys, repo, path), rel, MARKED)


def test_marks_that_only_the_index_holds_have_no_word(tmp_path, monkeypatch, capsys):
    """The command reads the disk; pre-commit --staged reads the index"""
    repo = project(tmp_path, FILES, change={REL: MARKED}, language="javascript")
    put(repo, {REL: js("a", "b", number=2)})
    code, found = since(monkeypatch, capsys, repo)
    assert [each["file"] for each in found["files"]] == [REL] and SAID not in json.dumps(found) and code == 0, found
    _refused(judged(monkeypatch, capsys, repo, STAGED), 2, 6)


def test_a_marked_file_outside_the_path_that_is_checked_has_no_word(tmp_path, monkeypatch, capsys):
    repo = project(tmp_path, {**FILES, "lib/m.js": js("m")}, change={"lib/m.js": JAVASCRIPT.round_body(), **OTHER},
                   language="javascript")
    code, found = since(monkeypatch, capsys, repo, "src")
    assert [each["file"] for each in found["files"]] == ["src/d.js"] and SAID not in json.dumps(found) and code == 0, found


def test_a_marked_file_above_the_project_has_no_word(tmp_path, monkeypatch, capsys):
    """The project lies below the top of the repository"""
    inner = {"sub/.headrace/rules.yaml": "language: javascript\n", "sub/src/d.js": js("d")}
    repo = project(tmp_path, {**FILES, **inner}, change={REL: MARKED, "sub/src/d.js": js("d", number=1)}, language="javascript")
    code, found = since(monkeypatch, capsys, repo / "sub")
    assert [each["file"] for each in found["files"]] == ["src/d.js"] and SAID not in json.dumps(found) and code == 0, found


@_inputs_of(at_a_commit.test_a_file_that_no_check_reads_is_not_asked)
def test_a_file_that_no_check_reads_is_not_asked(tmp_path, monkeypatch, capsys, rel, text):
    """A stated limit"""
    repo = project(tmp_path, {**FILES, rel: "{}\n"}, change={rel: text}, language="javascript")
    code, found = since(monkeypatch, capsys, repo)
    assert rel not in [each["file"] for each in found["files"]] and SAID not in json.dumps(found) and code == 0, found


def test_a_conflict_in_the_prose_of_an_r_markdown_document_is_refused(tmp_path, monkeypatch, capsys):
    """As at a commit (ledger row N-511; tests/test_conflict_in_prose.py): no code stands between these marks, and the knitted
    document puts them out as they stand"""
    before, after = "# A title\n\n", "\n```{r}\none <- 1\n```\n"
    marked = before + conflict("One line.\n", "Another line.\n") + after
    repo = project(tmp_path, {"a.Rmd": before + "One.\n" + after}, language="r", change={"a.Rmd": marked})
    _refuses(since(monkeypatch, capsys, repo), "a.Rmd", marked)


# ---------- where the two commands of a change differ ----------

def _staged_and_not_checked(tmp_path):
    """The marks stand outside the path that check is given, and in a file that is staged"""
    files = {**FILES, "lib/m.js": js("m")}
    return project(tmp_path, files, change={"lib/m.js": JAVASCRIPT.round_body(), **OTHER}, language="javascript"), "src"


def _above_the_project(tmp_path):
    """The project lies below the top of the repository, and the marks above it; the commands run in the project"""
    inner = {"sub/.headrace/rules.yaml": "language: javascript\n", "sub/src/d.js": js("d")}
    change = {REL: MARKED, "sub/src/d.js": js("d", number=1)}
    return project(tmp_path, {**FILES, **inner}, change=change, language="javascript") / "sub", "."


def _on_the_disk_alone(tmp_path):
    """Another file is staged; the marks are not"""
    return put(project(tmp_path, FILES, change=OTHER, language="javascript"), {REL: MARKED}), "."


def _not_tracked(tmp_path):
    return put(project(tmp_path, FILES, change=OTHER, language="javascript"), {"src/n.js": MARKED}), "."


def _outside_the_scope(tmp_path):
    rules = "scope: ['src/d.js']\n"
    return project(tmp_path, FILES, change={REL: MARKED, **OTHER}, language="javascript", rules=rules), "."


@pytest.mark.parametrize("state, staged, with_a_base", [
    (_staged_and_not_checked, 1, 0), (_above_the_project, 1, 0), (_on_the_disk_alone, 0, 1), (_not_tracked, 0, 1),
    (_outside_the_scope, 0, 0)])
def test_the_two_commands_differ_in_the_files_that_they_ask(tmp_path, monkeypatch, capsys, state, staged, with_a_base):
    """STATED LIMITS: pre-commit --staged asks the index of the repository, check --base the disk below the path that it is given.
    Three more: a file that .gitignore names, one in a hidden directory, and marks that only the index holds (above)"""
    repo, target = state(tmp_path)
    code, out = run(monkeypatch, capsys, repo, *COMMANDS[STAGED])
    assert (code, len(_told(out))) == (staged, staged), out
    code, found = since(monkeypatch, capsys, repo, target)
    assert (code, len(_marks(found))) == (with_a_base, with_a_base), found


def test_an_unmerged_file_that_no_check_reads_is_named_at_a_commit_alone(tmp_path, monkeypatch, capsys):
    repo = _unmerged(tmp_path, {"README.md": "ours\n"}, {"README.md": "theirs\n"})
    code, out = run(monkeypatch, capsys, repo, *COMMANDS[STAGED])
    assert code == 1 and "1 file is unmerged in git's index: README.md" in out, out
    assert _unmarked(since(monkeypatch, capsys, repo))["files"] == []


# ---------- which roads ask ----------

def test_the_roads_whose_files_are_those_of_a_change(tmp_path, monkeypatch, capsys):
    """A closed list, read from the object that each command makes: (whether each file that it checks is one of a change, so that
    a whole conflict in it is a finding; whether its paths are those of git's index, which also turns .gitignore off)"""
    repo = project(tmp_path, {**FILES, "src/d.js": js("d")}, change=OTHER, language="javascript")
    made, original = [], Headrace.__init__

    def kept(self, *args, **kwargs):
        original(self, *args, **kwargs)
        made.append(self._checker)
    monkeypatch.setattr(Headrace, "__init__", kept)
    asked = {}
    for argv in (("pre-commit", "--staged"), ("pre-commit",), ("check", "."), ("check", REL), ("report", "."),
                 ("baseline", "--force"), ("check", ".", "--base", "HEAD"), ("check", "src/d.js", "--base", "HEAD")):
        made.clear()
        run(monkeypatch, capsys, repo, *argv)
        asked[" ".join(argv)] = {(checker.files_of_a_change, checker.tracked_paths) for checker in made}
        git(repo, "reset", "-q")  # pre-commit without --staged reads what is not staged
    made.clear()
    Headrace(str(repo)).check_file(REL)
    asked["Headrace(path)"] = {(checker.files_of_a_change, checker.tracked_paths) for checker in made}
    index, change, no = {(True, True)}, {(True, False)}, {(False, False)}
    assert asked == {"pre-commit --staged": index, "pre-commit": index, "check .": no, f"check {REL}": no, "report .": no,
                     "baseline --force": no, "check . --base HEAD": change, "check src/d.js --base HEAD": change,
                     "Headrace(path)": no}


# ---------- the marked file is refused ----------

def _marks(found):
    return [each for each in found["violations"] if SAID in each["message"]]


def _refuses(outcome, rel, text, more=""):
    """Exit code 1, and one finding on rel, in the words of a commit, that names the lines of the first conflict of text"""
    code, found = outcome
    first, last = _lines(text)
    [told] = _marks(found)
    assert (told["type"], told["severity"], told["file"], told["line"]) == ("parse_error", "error", rel, first), found
    assert told["message"] == f"{SAID}{first} to {last}{more}; {told['suggestion']}" and WAY_OUT in told["suggestion"], found
    assert code == 1 and found["go_ahead"] is False, found
    return found


def _unmarked(outcome):
    """Exit code 0, and no word of the marks"""
    code, found = outcome
    assert SAID not in json.dumps(found) and code == 0, found
    return found


@pytest.mark.parametrize("language", [name for name in LANGUAGES if name != "python"])
def test_a_marked_file_is_refused(tmp_path, monkeypatch, capsys, language):
    files, rel, text = _round_the_body(language)
    repo = project(tmp_path, files, change={rel: text}, language=LANGUAGES[language].language)
    found = _refuses(since(monkeypatch, capsys, repo), rel, text)
    assert cycles(found) == [], found


def test_a_python_file_with_the_marks_in_strings_is_refused(tmp_path, monkeypatch, capsys):
    text = in_strings("import b\n", "import b\n", "\n\n" + PYTHON.body(0))
    repo = project(tmp_path, PYTHON.beside(a=["b"], b=["a"]), change={"a.py": text})
    _refuses(since(monkeypatch, capsys, repo), "a.py", text)


@pytest.mark.parametrize("language", SIX)
def test_so_it_is_in_the_other_languages(tmp_path, monkeypatch, capsys, language):
    rel, beside, whole, marked = SIX[language]
    repo = project(tmp_path, {**beside, rel: whole}, change={rel: marked}, language=language.split(",")[0])
    _refuses(since(monkeypatch, capsys, repo), rel, marked)


@pytest.mark.parametrize("target", [REL, "src"])
def test_a_path_that_holds_the_marked_file(tmp_path, monkeypatch, capsys, target):
    repo = project(tmp_path, FILES, change={REL: MARKED}, language="javascript")
    _refuses(since(monkeypatch, capsys, repo, target), REL, MARKED)


def test_marks_that_the_revision_holds_already_are_refused_where_the_file_differs(tmp_path, monkeypatch, capsys):
    """Whatever line the change touches"""
    repo = project(tmp_path, IN_NO_CYCLE, {REL: MARKED}, change={REL: MARKED + "// a comment\n"}, language="javascript")
    _refuses(since(monkeypatch, capsys, repo), REL, MARKED)


@pytest.mark.parametrize("language", ["javascript", "java 14"])
def test_marks_that_were_committed_past_the_hook_are_refused(tmp_path, monkeypatch, capsys, language):
    """THE CASE OF A CI: the disk is as the last commit, and the revision is the commit before"""
    files, rel, text = _round_the_body(language)
    repo = project(tmp_path, files, change={rel: text}, language=LANGUAGES[language].language)
    git(repo, "commit", "--no-verify", "-q", "-m", "the change")
    assert git(repo, "status", "--porcelain") == ""
    _refuses(since(monkeypatch, capsys, repo, base="HEAD~1"), rel, text)


@pytest.mark.parametrize("language", ["javascript", "java 14"])
def test_a_merge_left_unresolved_is_refused(tmp_path, monkeypatch, capsys, language):
    """The new cycle that the imports of both sides close is named beside the marks, as before: an error in JavaScript, a warning
    in Java"""
    texts = LANGUAGES[language]
    rel, gap = texts.place("a"), GAP if language == "javascript" else ""
    before, ours, theirs = (texts.whole(texts.imports(*names) + gap, texts.body(0)) for names in ((), ("b",), ("c",)))
    repo = _merge(tmp_path, texts, {**texts.beside(b=["a"], c=["a"]), rel: before}, {rel: ours}, {rel: theirs})
    found = _refuses(since(monkeypatch, capsys, repo), rel, (repo / rel).read_text(encoding="utf-8"))
    assert [each["severity"] for each in cycles(found)] == ["error" if language == "javascript" else "warning"], found


@_inputs_of(at_a_commit.test_several_conflicts_have_one_finding_that_counts_them)
def test_several_conflicts_have_one_finding_that_counts_them(tmp_path, monkeypatch, capsys, conflicts, more):
    text = MARKED + "".join(conflict(f"export const m{n} = 1;\n", f"export const m{n} = 2;\n") for n in range(conflicts - 1))
    repo = project(tmp_path, FILES, change={REL: text}, language="javascript")
    _refuses(since(monkeypatch, capsys, repo), REL, text, more)


def test_an_untracked_marked_file_is_refused(tmp_path, monkeypatch, capsys):
    repo = put(project(tmp_path, FILES, language="javascript"), {"src/n.js": MARKED})
    assert git(repo, "status", "--porcelain").split() == ["??", "src/n.js"]
    _refuses(since(monkeypatch, capsys, repo), "src/n.js", MARKED)


def _output(monkeypatch, capsys, repo, *more):
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", *more)
    assert code == 1, out
    return out


def test_each_output_names_the_marks(tmp_path, monkeypatch, capsys):
    repo = project(tmp_path, FILES, change={REL: MARKED}, language="javascript")
    text = _output(monkeypatch, capsys, repo)
    assert len(_told(text)) == 1 and f"{SAID}2 to 6" in text and WAY_OUT in text, text
    assert f"{SAID}2 to 6" in _output(monkeypatch, capsys, repo, "--format", "markdown")
    data = json.loads(_output(monkeypatch, capsys, repo, "--format", "json"))
    assert data["go_ahead"] is False and len(_marks(data)) == 1, data
    [entry] = data["files"]
    assert entry["file"] == REL and entry["go_ahead"] is False, data
    results = json.loads(_output(monkeypatch, capsys, repo, "--format", "sarif"))["runs"][0]["results"]
    [result] = [each for each in results if SAID in each["message"]["text"]]
    assert (result["ruleId"], result["level"]) == ("parse_error", "error"), result
    assert result["locations"][0]["physicalLocation"]["region"]["startLine"] == 2, result


@pytest.mark.parametrize("written", ["before", "with the marks on the disk"])
def test_a_baseline_does_not_cover_it(tmp_path, monkeypatch, capsys, written):
    """The known findings of the file count as new beside it, as at a commit (baseline.match_file)"""
    repo = project(tmp_path, FILES, language="javascript")
    if written != "before":
        put(repo, {REL: MARKED})
    assert run(monkeypatch, capsys, repo, "baseline", "--force")[0] == 0
    put(repo, {REL: MARKED})
    found = _refuses(since(monkeypatch, capsys, repo), REL, MARKED)
    assert {each["type"]: each["baseline"] for each in found["violations"]} == {"parse_error": "new", "test_presence": "new"}
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--no-baseline", "--format", "json")
    _refuses((code, json.loads(out)), REL, MARKED)


def test_severity_error_shows_it(tmp_path, monkeypatch, capsys):
    repo = project(tmp_path, FILES, change={REL: MARKED}, language="javascript")
    data = json.loads(_output(monkeypatch, capsys, repo, "--severity", "error", "--format", "json"))
    _refuses((1, data), REL, MARKED)


@pytest.mark.parametrize("rules", [
    f"exemptions:\n  - pattern: '{REL}'\n    reason: test\n    checks: [parse_error]\n",
    "dependency_cycles:\n  enabled: false\n", "dependency_cycles:\n  commits: false\n"],
    ids=["an exemption that names it", "enabled: false", "commits: false"])
def test_no_rule_but_a_file_left_out_of_every_check_switches_it_off(tmp_path, monkeypatch, capsys, rules):
    repo = project(tmp_path, FILES, change={REL: MARKED}, language="javascript", rules=rules)
    _refuses(since(monkeypatch, capsys, repo), REL, MARKED)


def test_open_a_sound_text_with_the_lines_in_two_comments_is_refused(tmp_path, monkeypatch, capsys):
    """THE ACCEPTED COST of the rule, as at a commit; the way out is the file left out of every check (above)"""
    repo = project(tmp_path, FILES, change={REL: SOUND}, language="javascript")
    _refuses(since(monkeypatch, capsys, repo), REL, SOUND)


def test_a_marked_file_that_was_only_renamed_is_refused(tmp_path, monkeypatch, capsys):
    repo = project(tmp_path, {**FILES, "src/m.js": MARKED}, language="javascript")
    git(repo, "mv", "src/m.js", "src/n.js")
    assert git(repo, "diff", "--cached", "--name-status", "-M").split() == ["R100", "src/m.js", "src/n.js"]
    _refuses(since(monkeypatch, capsys, repo), "src/n.js", MARKED)


@pytest.mark.skipif(os.name == "nt", reason="no executable bit there")
def test_a_marked_file_of_which_only_the_mode_changed_is_refused(tmp_path, monkeypatch, capsys):
    repo = project(tmp_path, {**FILES, REL: MARKED}, language="javascript")
    (repo / REL).chmod(0o755)
    assert "old mode 100644" in git(repo, "diff") and "@@" not in git(repo, "diff")
    _refuses(since(monkeypatch, capsys, repo), REL, MARKED)


@pytest.mark.skipif(os.name == "nt", reason="symbolic links need a right there")
def test_the_file_behind_a_changed_link_is_refused_where_the_link_is_named(tmp_path, monkeypatch, capsys):
    """The link changed, and the marked file that it now leads to did not. Below a directory a link is no changed file"""
    repo = project(tmp_path, {**IN_NO_CYCLE, REL: MARKED}, language="javascript")
    (repo / "src/l.js").symlink_to("b.js")
    commit(repo, "a link")
    (repo / "src/l.js").unlink()
    (repo / "src/l.js").symlink_to("a.js")
    code, found = since(monkeypatch, capsys, repo, "src/l.js")
    assert len(_marks(found)) == 1 and f"{SAID}2 to 6" in _marks(found)[0]["message"] and code == 1, found
    assert _unmarked(since(monkeypatch, capsys, repo))["files"] == []


def test_a_branch_that_is_behind_is_asked_by_the_revision_it_is_given(tmp_path, monkeypatch, capsys):
    """main has resolved the marks, and the branch, which still holds them, did not touch the file: it differs from main, and not
    from the merge base"""
    repo = project(tmp_path, {**IN_NO_CYCLE, REL: MARKED, "src/d.js": js("d")}, language="javascript")
    git(repo, "branch", "-M", "main")
    git(repo, "checkout", "-q", "-b", "behind")
    commit(put(repo, OTHER), "another file")
    git(repo, "checkout", "-q", "main")
    commit(put(repo, {REL: js("a", "b")}), "resolved")
    git(repo, "checkout", "-q", "behind")
    _refuses(since(monkeypatch, capsys, repo, base="main"), REL, MARKED)
    found = _unmarked(since(monkeypatch, capsys, repo, base=git(repo, "merge-base", "HEAD", "main").strip()))
    assert [each["file"] for each in found["files"]] == ["src/d.js"], found


# ---------- the finding is added, and takes nothing away ----------

def _over(tmp_path, language, number):
    """The project of an input of the table without its marked file, which is the change"""
    files, _, _, marked, _ = case(language, number)
    whole = {rel: text for rel, text in files.items() if rel != marked}
    return project(tmp_path, whole, change={marked: files[marked]}, language=LANGUAGES[language].language)


def _a_cycle_of_layers(tmp_path):
    """The marked file closes a new cycle between two layers, and none between files"""
    def of(name, *imports):
        return "".join(f"import {{ x{each[-1]} }} from '../{each}.js';\n" for each in imports) + JAVASCRIPT.body(0, name)
    whole = {"one/a.js": of("a"), "one/d.js": of("d"), "two/b.js": of("b", "one/d"), "two/c.js": of("c")}
    marked = of("a", "two/c").replace(JAVASCRIPT.body(0), conflict(JAVASCRIPT.body(1), JAVASCRIPT.body(2)))
    return project(tmp_path, whole, change={"one/a.js": marked}, language="javascript", rules=LAYER_CYCLES)


ADDED = {**{f"{language} {number}": (lambda path, at=(language, str(number)): _over(path, *at))
            for language in ("javascript", "go", "cpp") for number in range(1, 13)},
         **{f"python {number}": (lambda path, at=("python", str(number)): _over(path, *at)) for number in (1, 2, 8)},
         **{f"{kind} {form}": (lambda path, at=(kind, form): _forbidden(path, *at)) for kind in FORBIDDEN for form in FORMS},
         "a cycle of layers": _a_cycle_of_layers}
FORBIDDEN_FORMS = [f"{kind} {form}" for kind in FORBIDDEN for form in FORMS]
# The parser refuses these two, and a file that has a parse_error of its own keeps that one alone
OF_THE_PARSER = ("python 1", "python 2")


@pytest.mark.parametrize("given", ADDED)
def test_every_other_finding_stands_word_for_word(tmp_path, monkeypatch, capsys, given):
    """THE GUARD: the answer of the command, less the findings of the marks, is its answer where the marks are not asked"""
    repo = ADDED[given](tmp_path)
    code, found = since(monkeypatch, capsys, repo)
    monkeypatch.setattr(CoreChecker, "_conflicts_of_a_change", lambda self, rel, code, language: [])
    code_without, without = since(monkeypatch, capsys, repo)
    assert len(_marks(found)) == (0 if given in OF_THE_PARSER else 1) and _marks(without) == [], found
    assert [each for each in found["violations"] if each not in _marks(found)] == without["violations"]
    assert [each["file"] for each in found["files"]] == [each["file"] for each in without["files"]]
    assert code >= code_without
    if given in FORBIDDEN_FORMS:
        assert "dependency" in [each["type"] for each in without["violations"]], without
    if given == "a cycle of layers":
        assert ["between layers" in each["message"] for each in cycles(without)] == [True] and code_without == 1, without
