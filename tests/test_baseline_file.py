"""The baseline file, format 4 (design "what the baseline takes a finding to be", section 3; rulings 4 and 5): the
command writes format 4 with `files`, the digest of each file with entries; formats 2, 3 and 4 are read; a format 3
file is used as it is (its duplicate-body subjects by the rule of 2.1) and becomes format 4 the first time the
command writes it; format 2 stays as today; a format 4 file with a malformed `files` cannot be used."""
import hashlib
import json

import pytest

from headrace import baseline as baseline_module
from headrace import baseline_file
from headrace.baseline import (BASELINE_VERSION, READ_VERSIONS, Baseline, BaselineError, entry_key, parse_baseline,
                             render)
from headrace.guard import Headrace

from _baseline_oracle import BASELINE, check_json, counts, document, run, take_baseline

BODY = "    total = 0\n" + "".join(f"    total = total + items[{i}] * {i + 2}\n" for i in range(12)) + "    return total\n"
ENTRY = {"file": "src/a.py", "type": "duplicate_content", "subject": "function 'f'", "severity": "warning"}


def _digest(path):
    return hashlib.sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()[:16]


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "p"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text(f"def f(items):\n{BODY}", encoding="utf-8")
    (root / "src" / "b.py").write_text(f"def g(items):\n{BODY}", encoding="utf-8")
    (root / "src" / "clean.py").write_text("def clean_one():\n    return 1\n", encoding="utf-8")
    (root / "tests").mkdir()
    (root / "tests" / "test_clean.py").write_text("def test_clean():\n    assert True\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text("duplication:\n  content:\n    severity: warning\n", encoding="utf-8")
    return root


def test_the_format_written_is_4_and_the_older_formats_are_read():
    assert BASELINE_VERSION == 4 and READ_VERSIONS == (2, 3, 4)
    assert baseline_file.BASELINE_VERSION is BASELINE_VERSION  # baseline.py re-exports the file module's names
    for name in ("parse_baseline", "render", "read_baseline", "Baseline", "BaselineError", "entry_key",
                 "text_digest", "body_subject", "DEFAULT_BASELINE_FILE", "ENTRY_KEYS", "TEST_FILE_SUBJECT"):
        assert getattr(baseline_module, name) is getattr(baseline_file, name), name


def test_the_command_writes_format_4_with_one_digest_line_per_file_with_entries(project, monkeypatch, capsys):
    """`files`: the first 16 hex digits of the SHA-256 of the text the check read, one line per file with entries,
    sorted; a file without entries (src/clean.py) gets no line. Mutant: the digest of the bytes with a BOM or of
    another text than the check read (killed by the digest of the text as written)"""
    take_baseline(monkeypatch, capsys, project)
    text = (project / BASELINE).read_text(encoding="utf-8")
    data = json.loads(text)
    assert data["headrace_baseline"] == 4
    assert data["files"] == {"src/a.py": _digest(project / "src" / "a.py"), "src/b.py": _digest(project / "src" / "b.py")}
    assert all(len(digest) == 16 and int(digest, 16) >= 0 for digest in data["files"].values())
    head, _, rest = text.partition(', "files": {\n')
    assert head.startswith('{"headrace_baseline": 4, "created": "') and '"thresholds"' in head
    lines, _, tail = rest.partition("\n}, \"findings\": [\n")
    assert lines.splitlines() == ['  "src/a.py": "%s",' % data["files"]["src/a.py"],
                                  '  "src/b.py": "%s"' % data["files"]["src/b.py"]]
    assert tail.endswith("]}\n") and all(line.startswith("  {") for line in tail.splitlines()[:-1])
    # The entries: a duplicate body is the function that has it (rule 2.1), the partner no part of the subject
    assert [e["subject"] for e in data["findings"] if e["type"] == "duplicate_content"] == ["function 'f'", "function 'g'"]


def test_render_writes_the_digests_of_the_files_with_entries_only():
    text = render([ENTRY], {}, "2026-11-25T00:00:00Z", True, 4, {"src/a.py": "0" * 16, "src/zz.py": "1" * 16})
    assert json.loads(text)["files"] == {"src/a.py": "0" * 16}
    assert '"files": {\n  "src/a.py": "0000000000000000"\n}, "findings": [' in text
    assert json.loads(render([], {}, "2026-11-25T00:00:00Z", True, 4, {"src/a.py": "0" * 16}))["files"] == {}
    assert "files" not in json.loads(render([ENTRY], {}, "2026-11-25T00:00:00Z", True, 2, {"src/a.py": "0" * 16}))
    assert "files" not in json.loads(render([ENTRY], {}, "2026-11-25T00:00:00Z", True, 3))


def test_a_format_4_file_is_read_with_its_digests_and_a_malformed_files_cannot_be_used():
    document = {"headrace_baseline": 4, "created": "2026-11-25T00:00:00Z", "tree_sitter": True, "thresholds": {},
                "files": {"src/a.py": "0" * 16, "src/gone.py": "1" * 16}, "findings": [ENTRY]}
    read = parse_baseline(json.dumps(document).encode())
    assert read.version == 4 and read.digests == document["files"]
    assert read.by_digest == {"0" * 16: ["src/a.py"]}  # a digest of a file without entries pairs nothing
    assert parse_baseline(json.dumps({**document, "files": {}}).encode()).by_digest == {}
    assert parse_baseline(json.dumps({k: v for k, v in document.items() if k != "files"}).encode()).digests == {}
    for files in ([], "x", {"src/a.py": 7}, {"src/a.py": None}):
        with pytest.raises(BaselineError, match="^files should be an object of strings$"):
            parse_baseline(json.dumps({**document, "files": files}).encode())
    # Another version answers the sentence with the versions read
    with pytest.raises(BaselineError, match="^format version 5, this Headrace reads versions 2, 3 and 4$"):
        parse_baseline(json.dumps({**document, "headrace_baseline": 5}).encode())
    with pytest.raises(BaselineError, match="^format version 1, this Headrace reads versions 2, 3 and 4$"):
        parse_baseline(json.dumps({**document, "headrace_baseline": 1}).encode())


def test_a_format_3_or_2_file_holds_no_digests_whatever_it_says():
    for version in (2, 3):
        document = {"headrace_baseline": version, "files": {"src/a.py": "0" * 16}, "findings": [ENTRY]}
        assert parse_baseline(json.dumps(document).encode()).digests == {}
        assert parse_baseline(json.dumps({**document, "files": 7}).encode()).version == version


def test_a_duplicate_body_subject_of_an_older_format_reads_as_the_function_that_has_it():
    """entry_key reads `function 'X' = 'Y' in P` as `function 'X'`, as it reads a test-file entry of any message as
    `test file`; a format 4 subject reads as it is; the rule is the kind's, not the format's"""
    old = {**ENTRY, "subject": "function 'f' = 'g' in src/b.py"}
    assert entry_key(old) == ("duplicate_content", "function 'f'")
    assert entry_key(ENTRY) == ("duplicate_content", "function 'f'")
    assert entry_key({**old, "subject": "function 'f' = 'g' in src/b.py (sub-project pkg)"}) == ("duplicate_content",
                                                                                                "function 'f'")
    assert entry_key({**old, "type": "size", "subject": "function 'f'", "measure": 60}) == ("size", "function 'f'")
    assert baseline_file.body_subject("function 'x = y' = 'g' in p.py") == "function 'x = y'"
    assert baseline_file.body_subject("function 'f'") == "function 'f'"
    held = Baseline([old, ENTRY], version=3)
    assert list(held.by_file["src/a.py"]) == [("duplicate_content", "function 'f'")]
    assert len(held.by_file["src/a.py"][("duplicate_content", "function 'f'")]) == 2


def _format_3_file(project, subject="function 'f' = 'g' in src/b.py"):
    guard = Headrace(str(project), baseline=False)
    found = []
    for rel in ("src/a.py", "src/b.py"):
        for v in guard.check_file(rel).violations:
            entry = baseline_module.finding_entry(v, rel)
            if v.type == "duplicate_content" and rel == "src/a.py":
                entry["subject"] = subject
            elif v.type == "duplicate_content":
                entry["subject"] = "function 'g' = 'f' in src/a.py"
            found.append(entry)
    (project / BASELINE).write_text(render(found, {}, "2026-11-25T00:00:00Z", True, 3), encoding="utf-8")
    return found


def test_a_format_3_file_is_used_as_it_is_and_becomes_format_4_when_the_command_writes_it(project, monkeypatch,
                                                                                           capsys):
    """Mutants: format 3 refused (every finding counted); the subjects of a format 3 file paired as written (the body
    findings new); the format kept at 3 by --update (killed by the version written)"""
    _format_3_file(project)
    answer = check_json(monkeypatch, capsys, project)
    assert counts(answer) == {"known": 4, "new": 0, "worsened": 0, "fixed": 0}
    assert "baseline (" not in " ".join(answer.get("skipped_checks") or [])
    # No digest in a format 3 file: a moved file is not recognised at the gates
    (project / "src" / "a.py").rename(project / "src" / "moved.py")
    moved = check_json(monkeypatch, capsys, project)
    assert moved["baseline"]["new"] == 2 and "moved_from" not in moved["baseline"]
    (project / "src" / "moved.py").rename(project / "src" / "a.py")
    code, out, _ = run(monkeypatch, capsys, project, "baseline", "--update")
    assert code == 0 and out.startswith("updated .headrace/baseline.json: removed 0 fixed, lowered 0;")
    data = document(project)
    assert data["headrace_baseline"] == 4 and sorted(data["files"]) == ["src/a.py", "src/b.py"]
    assert [e["subject"] for e in data["findings"] if e["type"] == "duplicate_content"] == ["function 'f'", "function 'g'"]
    assert data["created"] == "2026-11-25T00:00:00Z"
    _format_3_file(project)
    code, out, _ = run(monkeypatch, capsys, project, "baseline", "--force")
    assert code == 0 and out.startswith("replaced .headrace/baseline.json:") and document(project)["headrace_baseline"] == 4


def test_a_format_2_file_stays_format_2_under_update_and_pairs_its_body_subjects_by_the_rule(project, monkeypatch,
                                                                                               capsys):
    found = _format_3_file(project)
    (project / BASELINE).write_text(render(found, {}, "2026-11-25T00:00:00Z", True, 2), encoding="utf-8")
    assert counts(check_json(monkeypatch, capsys, project)) == {"known": 4, "new": 0, "worsened": 0, "fixed": 0}
    code, out, _ = run(monkeypatch, capsys, project, "baseline", "--update")
    assert code == 0 and document(project)["headrace_baseline"] == 2 and "files" not in document(project)
    code, out, _ = run(monkeypatch, capsys, project, "baseline", "--force")
    assert code == 0 and document(project)["headrace_baseline"] == 4


def test_the_digests_are_written_from_a_full_check_and_a_kept_file_keeps_its_line(project, monkeypatch, capsys):
    """--update writes the digest of a file it fully checked; a file whose entries are kept as they were (a parse
    error) keeps the line it had; a file whose entries all go has no line"""
    take_baseline(monkeypatch, capsys, project)
    before = document(project)["files"]
    (project / "src" / "a.py").write_text(f"def f(items):\n{BODY}\ndef oops(:\n", encoding="utf-8")
    (project / "src" / "b.py").write_text(f"def g(items):\n{BODY}\n\ndef other_one():\n    return 1\n", encoding="utf-8")
    code, out, _ = run(monkeypatch, capsys, project, "baseline", "--update")
    assert code == 0 and "left the entries of 1 file as they were" in out
    after = document(project)["files"]
    assert after["src/a.py"] == before["src/a.py"] and after["src/b.py"] == _digest(project / "src" / "b.py")
    assert after["src/b.py"] != before["src/b.py"]
    (project / "src" / "a.py").write_text(f"def f(items):\n{BODY}", encoding="utf-8")
    (project / "src" / "b.py").write_text("def other_one():\n    return 1\n", encoding="utf-8")
    code, out, _ = run(monkeypatch, capsys, project, "baseline", "--update")
    assert code == 0 and "removed 2 fixed" in out  # b's body and a's: no partner any more
    assert document(project)["files"]["src/b.py"] == _digest(project / "src" / "b.py")  # its test note stays
    (project / "src" / "b.py").unlink()
    code, out, _ = run(monkeypatch, capsys, project, "baseline", "--update")
    assert code == 0 and "removed 1 fixed" in out and "src/b.py" not in document(project)["files"]


def test_text_digest_is_of_the_text_as_the_check_read_it():
    from headrace.baseline_file import DIGEST_LENGTH, text_digest
    assert DIGEST_LENGTH == 16
    assert text_digest("def f():\n    return 1\n") == hashlib.sha256(b"def f():\n    return 1\n").hexdigest()[:16]
    assert text_digest("") == hashlib.sha256(b"").hexdigest()[:16]
    assert text_digest("ä\n") == hashlib.sha256("ä\n".encode("utf-8")).hexdigest()[:16]
    assert text_digest("a\udcff") != text_digest("a")  # a text with a lone surrogate (a byte that is not UTF-8) digests


def test_rules_check_says_the_entries_of_gone_files_are_moved_or_removed(project, monkeypatch, capsys):
    take_baseline(monkeypatch, capsys, project)
    (project / "src" / "a.py").unlink()
    code, out, _ = run(monkeypatch, capsys, project, "rules", "check")
    assert ("the baseline names 1 file that no longer exists (src/a.py); headrace baseline --update moves or removes "
            "its entries") in out
