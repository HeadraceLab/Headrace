"""headrace baseline --force over a file that is no baseline (ledger row N-4; design K9, section 2.4; the lead's
ruling 3).

The designer, answers of 2026-12-12 (on the items for his information): "Leaving `--force` able to replace another
project `.json` for the next round is fine, as long as it is recorded as left open." It is closed here. Before:
`baseline.file: package.json` and `headrace baseline --force` replaced the project's package.json with a baseline,
since a file that cannot be used as a baseline was taken as no baseline at all (cli_baseline._old_baseline).

Now the fact is decided where the format lives: parse_baseline's BaselineError has a kind, and
baseline_file.may_replace answers whether --force replaces the file. A file a rule names that holds no baseline (the
baseline's own key, headrace_baseline, appears nowhere in it), JSON or not (strict JSON, JSON with a comment or a
byte-order mark, or no JSON at all), or that is larger than 64 MiB (whether it is one cannot be told), is not replaced:
exit 2 and one sentence on standard error. A file that cannot be read as a baseline is not thereby free to be
replaced (the look of 2026-12-22, k9c-2). The file at the default place, .headrace/baseline.json, is replaced whatever
it holds, as before, so a project that wrote no rule sees no change (the designer's rule 1); a file a rule names is
replaced, as before, when it is a baseline that cannot be used (conflict markers, cut short, another format, a bad
entry) or empty. And --update, which cannot use such a file, gives the way on that --force then takes (k9c-1): the
two sentences come from one place."""
import sys

import pytest

from headrace import baseline_file, cli
from headrace.baseline_file import MAX_BASELINE_BYTES, BaselineError, parse_baseline

LONG = "def long_one():\n" + "\n".join(f"    x{i} = {i}" for i in range(54)) + "\n"
TAIL = "; headrace baseline --force does not replace it: remove it, or name another file\n"
NOT_A_BASELINE = "error: baseline.file names {rel}, which is not a Headrace baseline" + TAIL
TOO_LARGE = ("error: baseline.file names {rel}, which is larger than 64 MiB, so whether it is a Headrace baseline "
             "cannot be told" + TAIL)
CONFLICT = ('<<<<<<< HEAD\n{"headrace_baseline": 4, "findings": []}\n=======\n'
            '{"headrace_baseline": 4, "findings": [], "files": {}}\n>>>>>>> other\n')
CUT_SHORT = '{"headrace_baseline": 4, "created": "", "findings": [\n  {"file": "a.py", "ty'
COMMENTED = '{\n  // the compiler reads comments\n  "compilerOptions": {"strict": true}\n}\n'  # a tsconfig.json
WITH_BOM = '\ufeff{"name": "x/y", "require": {}}\n'  # as some editors write a composer.json or appsettings.json
# Files that hold no baseline: valid JSON (an object without the key, a list, a string, a number, null), JSON with a
# comment or a byte-order mark, and no JSON at all
NO_BASELINE = ['{"name": "x", "version": "1.0.0"}\n', "{}\n", "[]\n", '"text"\n', "3\n", "null\n", COMMENTED,
               WITH_BOM, "not json at all\n", "name = 'x'\n"]
# A baseline that cannot be used, and an empty file: replaced, as before (pins)
OTHER_UNUSABLE = [CONFLICT, CUT_SHORT, "", '{"headrace_baseline": 9, "findings": []}\n',
                  '{"headrace_baseline": 4, "findings": [{"file": "a.py"}]}\n']


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "p"
    (root / ".headrace").mkdir(parents=True)
    (root / "a.py").write_text(LONG, encoding="utf-8")
    monkeypatch.chdir(root)
    return root


def _planted(root, rel, text):
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target.read_bytes()


def _too_large(root, rel):
    """A file one byte over the bound, made sparse (no 64 MiB written)"""
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "wb") as handle:
        handle.truncate(MAX_BASELINE_BYTES + 1)
    return target


def _named(root, rel):
    (root / ".headrace" / "rules.yaml").write_text(f"baseline:\n  file: {rel}\n", encoding="utf-8")


def _is_a_baseline(root, rel):
    parse_baseline((root / rel).read_bytes())  # raises when it is none
    return True


# ---------- a file a rule names that is valid JSON and no baseline, or too large: not replaced ----------

@pytest.mark.parametrize("text", NO_BASELINE)
@pytest.mark.parametrize("rel", ["package.json", "debt/known.json"])
def test_force_does_not_replace_a_named_file_that_holds_no_baseline(project, monkeypatch, capsys, rel, text):
    before = _planted(project, rel, text)
    _named(project, rel)
    code, out, err = _run(monkeypatch, capsys, "baseline", "--force")
    # before: 0, "replaced <rel>: ..."; the sentence is the last line (a package.json that does not parse as a
    # manifest may be said before it by the project's detection)
    assert (code, out) == (2, ""), err
    assert err.endswith(NOT_A_BASELINE.format(rel=rel)) and "replaced" not in err, err
    assert (project / rel).read_bytes() == before


def test_force_does_not_replace_a_named_file_too_large_to_tell(project, monkeypatch, capsys):
    target = _too_large(project, "debt/known.json")
    _named(project, "debt/known.json")
    code, out, err = _run(monkeypatch, capsys, "baseline", "--force")
    assert (code, out, err) == (2, "", TOO_LARGE.format(rel="debt/known.json"))
    assert target.stat().st_size == MAX_BASELINE_BYTES + 1


def test_the_refusal_names_the_file_escaped(project, monkeypatch, capsys):
    rel = "debt/k\x1bnown.json"
    _planted(project, rel, "{}\n")
    (project / ".headrace" / "rules.yaml").write_text('baseline:\n  file: "debt/k\\enown.json"\n', encoding="utf-8")
    code, out, err = _run(monkeypatch, capsys, "baseline", "--force")
    assert (code, out) == (2, "")
    assert err.endswith(NOT_A_BASELINE.format(rel="debt/k\\x1bnown.json")), err


# ---------- the twins: every other file a rule names is replaced, as before ----------

@pytest.mark.parametrize("text", OTHER_UNUSABLE)
def test_force_replaces_a_named_file_for_every_other_reason_as_before(project, monkeypatch, capsys, text):
    _planted(project, "debt/known.json", text)
    _named(project, "debt/known.json")
    code, out, err = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 0, (out, err)
    assert out.startswith("replaced debt/known.json: "), out
    assert _is_a_baseline(project, "debt/known.json")


def test_force_replaces_a_named_baseline_as_before(project, monkeypatch, capsys):
    _planted(project, "debt/known.json", '{"headrace_baseline": 4, "files": {}, "findings": []}\n')
    _named(project, "debt/known.json")
    code, out, _ = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 0 and out.startswith("replaced debt/known.json: ")


# ---------- the default file: replaced whatever it holds, as before (a project that wrote no rule) ----------

@pytest.mark.parametrize("text", NO_BASELINE + OTHER_UNUSABLE)
@pytest.mark.parametrize("rules", [None, ".headrace/baseline.json", "./.headrace/baseline.json"])
def test_force_replaces_the_default_file_whatever_it_holds(project, monkeypatch, capsys, text, rules):
    _planted(project, ".headrace/baseline.json", text)
    if rules is not None:
        _named(project, rules)
    code, out, err = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 0, (out, err)
    assert out.startswith("replaced .headrace/baseline.json: "), out
    assert _is_a_baseline(project, ".headrace/baseline.json")


def test_force_replaces_the_default_file_however_large(project, monkeypatch, capsys):
    _too_large(project, ".headrace/baseline.json")
    code, out, err = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 0, (out, err)
    assert _is_a_baseline(project, ".headrace/baseline.json")


# ---------- without --force nothing changes ----------

def test_without_force_a_named_file_is_left_unchanged_as_before(project, monkeypatch, capsys):
    before = _planted(project, "package.json", '{"name": "x"}\n')
    _named(project, "package.json")
    code, out, err = _run(monkeypatch, capsys, "baseline")
    assert (code, out) == (0, "package.json already exists, left unchanged (use --update or --force)\n"), err
    assert (project / "package.json").read_bytes() == before


# ---------- --update gives the way on that --force takes (k9c-1) ----------

@pytest.mark.parametrize("rel, text, refusal", [
    ("package.json", '{"name": "x"}\n', NOT_A_BASELINE), ("tsconfig.json", COMMENTED, NOT_A_BASELINE)])
def test_update_does_not_send_the_person_to_a_force_that_refuses(project, monkeypatch, capsys, rel, text, refusal):
    """Before the mend: --update said "headrace baseline --force takes a new one", and --force then refused"""
    before = _planted(project, rel, text)
    _named(project, rel)
    code, out, err = _run(monkeypatch, capsys, "baseline", "--update")
    assert (code, out) == (1, "")
    advice = refusal.format(rel=rel).split("; ", 1)[1]  # the way on that --force's refusal gives
    assert err.endswith(f"; {advice}"), err
    assert "takes a new one" not in err
    code, _, err = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 2 and err.endswith(advice), err
    assert (project / rel).read_bytes() == before


@pytest.mark.parametrize("rel, rules", [(".headrace/baseline.json", None), ("debt/known.json", "debt/known.json")])
def test_update_still_says_force_takes_a_new_one_where_it_does(project, monkeypatch, capsys, rel, rules):
    """The twin: the default file whatever it holds, and a named baseline that cannot be used: --force replaces it"""
    _planted(project, rel, '{"name": "x"}\n' if rules is None else CONFLICT)
    if rules is not None:
        _named(project, rules)
    code, out, err = _run(monkeypatch, capsys, "baseline", "--update")
    assert (code, out) == (1, "")
    assert err.endswith("; headrace baseline --force takes a new one\n"), err
    code, out, err = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 0 and out.startswith(f"replaced {rel}: "), (out, err)


# ---------- the one place: the kind of the error and may_replace ----------

def _kind(data: bytes):
    try:
        parse_baseline(data)
    except BaselineError as e:
        return getattr(e, "kind", "no kind")
    return None


@pytest.mark.parametrize("text", NO_BASELINE)
def test_parse_baseline_says_a_file_that_holds_no_baseline(text):
    assert _kind(text.encode("utf-8")) == getattr(baseline_file, "NOT_A_BASELINE", "no NOT_A_BASELINE")


@pytest.mark.parametrize("text", OTHER_UNUSABLE)
def test_every_other_reason_keeps_the_default_kind(text):
    assert _kind(text.encode("utf-8")) == getattr(baseline_file, "UNUSABLE", "no UNUSABLE")


def test_reading_a_file_too_large_says_so(tmp_path):
    _too_large(tmp_path, "debt/known.json")
    with pytest.raises(BaselineError) as raised:
        baseline_file.read_baseline(tmp_path, "debt/known.json")
    assert str(raised.value) == "cannot be read (larger than 64 MiB)"
    assert getattr(raised.value, "kind", "no kind") == getattr(baseline_file, "TOO_LARGE", "no TOO_LARGE")


def _may_replace(root, rel, error):
    decide = getattr(baseline_file, "may_replace", None)
    return decide(root, rel, error) if decide is not None else "no baseline_file.may_replace"


@pytest.mark.parametrize("rel, text, refused", [
    ("package.json", "{}", True), ("debt/known.json", "[]", True), (".headrace/baseline.json", "{}", False),
    ("debt/known.json", "not json", True), ("debt/known.json", '{"headrace_baseline": 9}', False),
    ("debt/known.json", "", False), (".headrace/baseline.json", "", False),
])
def test_may_replace_is_the_one_answer(tmp_path, rel, text, refused):
    _planted(tmp_path, rel, text)
    with pytest.raises(BaselineError) as raised:
        parse_baseline(text.encode("utf-8"))
    answer = _may_replace(tmp_path, rel, raised.value)
    if refused:
        assert answer == NOT_A_BASELINE.format(rel=rel)[len("error: "):-1]
    else:
        assert answer is None


def _case_blind(root) -> bool:
    """Whether the disk under root does not tell letter case apart (the default file then has other names)"""
    return (root / ".HEADRACE" / "baseline.json").exists()


def test_the_default_file_named_in_another_letter_case_is_replaced_as_before(project, monkeypatch, capsys):
    """The lead's mend of 2026-12-22: "the default place" is not decided by the path's text. On a disk that does not
    tell case apart, .HEADRACE/baseline.json IS the default file, which --force replaces whatever it holds (main);
    whether two names are one file is asked of the one judge, project_place.same_file"""
    _planted(project, ".headrace/baseline.json", "{}\n")
    if not _case_blind(project):
        pytest.skip("this disk tells letter case apart: .HEADRACE/baseline.json is another file")
    _named(project, ".HEADRACE/baseline.json")
    code, out, err = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 0, (out, err)  # on the head before the mend: 2, the refusal
    assert out.startswith("replaced .HEADRACE/baseline.json: "), out
    assert _is_a_baseline(project, ".headrace/baseline.json")


def test_a_file_of_another_name_beside_the_default_file_is_refused(project, monkeypatch, capsys):
    """The twin: same directory, another name, valid JSON and no baseline: refused, the default file untouched"""
    kept = _planted(project, ".headrace/baseline.json", "{}\n")
    before = _planted(project, ".headrace/baseline-old.json", "{}\n")
    _named(project, ".headrace/baseline-old.json")
    code, out, err = _run(monkeypatch, capsys, "baseline", "--force")
    assert (code, out) == (2, ""), err
    assert err.endswith(NOT_A_BASELINE.format(rel=".headrace/baseline-old.json")), err
    assert (project / ".headrace" / "baseline-old.json").read_bytes() == before
    assert (project / ".headrace" / "baseline.json").read_bytes() == kept


@pytest.mark.parametrize("named, refused", [(".HEADRACE/baseline.json", False), (".headrace/BASELINE.json", False),
                                            (".headrace/baseline-old.json", True)])
def test_may_replace_asks_whether_the_named_file_is_the_default_file(tmp_path, named, refused):
    _planted(tmp_path, ".headrace/baseline.json", "{}")
    _planted(tmp_path, ".headrace/baseline-old.json", "{}")
    if not refused and not _case_blind(tmp_path):
        pytest.skip("this disk tells letter case apart")
    with pytest.raises(BaselineError) as raised:
        parse_baseline(b"{}")
    answer = _may_replace(tmp_path, named, raised.value)
    assert (answer is not None) == refused, answer


def test_the_documents_say_it():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    config = (root / "CONFIG.md").read_text(encoding="utf-8")
    sentence = ("baseline.file names <file>, which is not a Headrace baseline; headrace baseline --force does not "
                "replace it: remove it, or name another file")
    assert sentence in config
