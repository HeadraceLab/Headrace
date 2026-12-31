"""Review round 6, F5: when CLI sync auto fails to read the external graph, the failure reason appears
only once.

Previously the first line printed the whole combined message (which already contained the reason),
and the second line printed the reason again on its own. Now the first line reports only the export
result, and the reason comes from the structured details["external_error"] and appears only on the
second line; the combined message is not split on a semicolon, so a reason that itself contains one
does not leave half of it on the first line.
"""
import sys

import pytest

from headrace import cli
from headrace.sync import DataSync, SyncResult


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src" / "ok.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "external-graph.json").write_text("{broken", encoding="utf-8")
    return root


def _run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out, out.err


def _external_error(project):
    _, result = DataSync(str(project)).import_graph_json()
    assert not result.success
    return result.message


def test_broken_external_graph_reason_is_printed_once(project, monkeypatch, capsys):
    reason = _external_error(project)
    code, out, err = _run(["sync", "auto", "--path", str(project), "--force"], monkeypatch, capsys, project)
    assert code == 0, out + err
    lines = out.splitlines()
    assert len(lines) == 2, out
    assert lines[0].startswith("⚠️") and "exported to .headrace/graph.json" in lines[0], out
    assert reason not in lines[0] and "external-graph" not in lines[0], out
    assert lines[1].strip() == f"⚠️ {reason}", out
    assert out.count(reason) == 1 and out.count(".headrace/external-graph.json") == 1, out
    assert (project / ".headrace" / "graph.json").is_file()


def test_reason_containing_the_separator_is_not_split(project, monkeypatch, capsys):
    """The failure reason itself contains the "; " separator: no part of it may remain on the first line"""
    reason = "import failed: .headrace/external-graph.json (part one; part two)"

    def failing_import(self, graph_json_path=None):
        return None, SyncResult(success=False, message=reason)

    monkeypatch.setattr(DataSync, "import_graph_json", failing_import)
    code, out, err = _run(["sync", "auto", "--path", str(project), "--force"], monkeypatch, capsys, project)
    assert code == 0, out + err
    lines = out.splitlines()
    assert len(lines) == 2, out
    assert "part one" not in lines[0] and "part two" not in lines[0], out
    assert lines[1].strip() == f"⚠️ {reason}", out
    assert out.count("part two") == 1, out


def test_successful_auto_sync_is_one_line(project, monkeypatch, capsys):
    (project / ".headrace" / "external-graph.json").unlink()
    code, out, err = _run(["sync", "auto", "--path", str(project)], monkeypatch, capsys, project)
    assert code == 0, out + err
    assert out.splitlines() == ["✅ exported to .headrace/graph.json"], out
