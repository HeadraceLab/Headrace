"""Projects whose OLD side holds a file that the scan cannot read, for the tests of the dependency_cycle step
(tests/test_old_side_unread_*.py; ledger row N-439). The old side is what a change is compared with: HEAD or the base
revision at a commit, the last scan before a write. "Broken" is a real syntax error in the head of a function."""
import json
import re

from headrace import Headrace

from cycle_commits import git, run
from unread_changed_files import answer

CANNOT = "it cannot be determined whether "
# The forms of what the sentence says of the files on which a group hangs: files that could not be read; before a write, files in
# conflict that the scan reads; and both, the first kind first
NOT_READ = re.compile("could not be read as (it was|they were) ")
NOT_TOLD = re.compile(r"what \S.* held before this change cannot be determined \(")
BOTH = re.compile(NOT_READ.pattern + r"before this change \(.*\), and " + NOT_TOLD.pattern)
NO_FINDING = "; no finding is made of it"
# What the line of a cycle of layers behind an unread C++ header ends with, where a road counts it as old
COUNTED = ("; the circular dependency was counted as old and no finding is made of it; this is a stated limit and not a "
           "pass")
WAY_OUT = "dependency_cycles.commits: false"
CLOSES = re.compile("closes? a circular dependency")
STAGED, BASE = "staged", "base"
COMMANDS = {STAGED: ("pre-commit", "--staged"), BASE: ("check", ".", "--base", "HEAD")}
TOOLS = ("check_new_code", "pre_flight_check", "enforcement_check", "safe_write")
PLAIN = {".gitignore": ".headrace/cache/\n"}


def fn(name, *imports, broken=False, more=""):
    """A small Python module: its imports, and a function name that returns them; more: lines at its end"""
    text = "".join(f"import {each}\n" for each in imports) + ("\n\n" if imports else "")
    return text + f"def {name}({':' if broken else '):'}\n    return {', '.join(imports) or '1'}\n" + more


def words(text):
    return set(re.findall(r"\w+", text))


def put(root, files):
    """files written below root: a text, bytes, or None for a file that is deleted"""
    for rel, content in files.items():
        place = root / rel
        if content is None:
            place.unlink()
            continue
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    return root


def project(tmp_path, *commits, change=None, rules="", language="python", name="repo"):
    """A repository of these commits, the last of them HEAD, with change written over it and staged"""
    root = tmp_path / name
    root.mkdir()
    git(root, "init", "-q")
    first = {**PLAIN, ".headrace/rules.yaml": f"language: {language}\n{rules}"}
    for files in ({**first, **commits[0]}, *commits[1:]):
        put(root, files)
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "a commit")
    put(root, change or {})
    git(root, "add", "-A")
    return root


def commit(root, message="the change"):
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)


# ---------- at a commit ----------

def judged(monkeypatch, capsys, repo, road):
    """(exit code, standard output) of one of the two commands that judge a commit, over what is staged"""
    return run(monkeypatch, capsys, repo, *COMMANDS[road])


def since(monkeypatch, capsys, repo, target=".", base="HEAD"):
    """(exit code, the JSON answer) of check <target> --base <base>"""
    if base == "HEAD":
        return answer(monkeypatch, capsys, repo, target)
    code, out = run(monkeypatch, capsys, repo, "check", target, "--base", base, "--format", "json")
    return code, json.loads(out)


def cycles(found):
    """The findings of a cycle. The answer of a write that took place has "violations" only when the pre-write check found
    something that only it finds (core_result_layouts.py, "written"); every other answer has the list"""
    listed = found.get("violations", []) if found.get("action") == "written" else found["violations"]
    return [each for each in listed if each["type"] == "dependency_cycle"]


def no_word(out):
    """No output says anything of a cycle"""
    text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
    return "circular dependency" not in text and CANNOT not in text


def is_undetermined(message, unread, *files, way_out=WAY_OUT, form=NOT_READ):
    """The true sentence: which files may have depended on each other before, and which could not be read, or (form) could not
    tell what they held. The form that is not due does not stand in it"""
    assert not CLOSES.search(message), message
    assert CANNOT in message and form.search(message), message
    assert form is BOTH or not (NOT_TOLD if form is NOT_READ else NOT_READ).search(message), message
    before, after = message.split(CANNOT, 1)[1].split(": ", 1)
    assert all(file in before for file in files), message
    assert all(file in after for file in ((unread,) if isinstance(unread, str) else unread)), message
    if way_out:
        assert way_out in message, message


def refused(outcome, unread, *files):
    """A road of a commit refuses, with the one true sentence and its way out in the output"""
    code, out = outcome
    told = [line for line in out.splitlines() if CANNOT in line]
    assert not CLOSES.search(out) and len(told) == 1, out
    is_undetermined(told[0], unread, *files)
    assert code == 1, out


def is_new(finding, file, line, *circle, level="error"):
    """The finding of a cycle that is certainly new: main's words, on file at line, naming circle"""
    assert CLOSES.search(finding["message"]) and " -> ".join(circle + circle[:1]) in finding["message"], finding
    assert (finding["file"], finding["line"], finding["severity"]) == (file, line, level), finding


# ---------- before a write ----------

def offer(root, tool, rel, text):
    """The answer of a tool that is offered text as rel; each call has a scan of its own"""
    from headrace.tools import get_all_tools
    made = next(each for each in get_all_tools() if each.get_name() == tool)
    key = "code" if tool in ("check_new_code", "pre_flight_check") else "content"
    return made.execute_tool(Headrace(str(root)), {"file_path": rel, key: text})


def passes(tool, found):
    """Whether the answer of a tool lets the write take place"""
    if tool == "safe_write":
        return found["action"] == "written"
    return found["passed"] if tool == "enforcement_check" else found["go_ahead"]


def records(found):
    """The records of an answer that say what could not be determined"""
    return [each for each in found.get("skips") or () if CANNOT in each["note"]]


def says_it_once(found, unread, *files, ending=NO_FINDING, form=NOT_READ):
    """One record, its line once, and no finding of a cycle; ending: the words after the reason; form: as for is_undetermined"""
    said = records(found)
    assert cycles(found) == [] and len(said) == 1, found
    note = said[0]["note"]
    is_undetermined(note, unread, *files, way_out="", form=form)
    assert note.endswith(")" + ending) and said[0]["checks"] == ["dependency_cycle"], note
    assert said[0]["rule"] == "old side of the cycle step", said
    assert [line for line in found["skipped_checks"] if CANNOT in line] == [note], found["skipped_checks"]


def written_with_the_record(root, tool, rel, text, unread, *files, form=NOT_READ):
    """The tool lets the write take place, and its answer says what could not be determined"""
    held = (root / rel).read_bytes() if (root / rel).exists() else None
    found = offer(root, tool, rel, text)
    assert passes(tool, found), found
    says_it_once(found, unread, *files, form=form)
    assert (root / rel).read_bytes() == (text.encode("utf-8") if tool == "safe_write" else held)
    return found


def refused_as_new(root, tool, rel, text, line, *circle):
    """The tool refuses the write for a cycle that is certainly new, and nothing is written"""
    held = (root / rel).read_bytes() if (root / rel).exists() else None
    found = offer(root, tool, rel, text)
    assert not passes(tool, found) and len(cycles(found)) == 1, found
    is_new(cycles(found)[0], rel, line, *circle)
    assert ((root / rel).read_bytes() if (root / rel).exists() else None) == held
    return found
