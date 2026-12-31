"""The seams between the features of batch 3 of the follow-up round of 2026-11-13 (A10-baseline, A10-templates, A7)
and batch 2's reworks, tested where they meet after the integration (branch feat/designer-followups-3).

The first group is the comment writer: after the merges, every comment `headrace init` writes goes through
cli_init.rules_comment (rework R2-1, R2-1b) and every text it prints that names a project directory is escaped as
R2 does it (control characters and line breaks as visible escapes, a backslash doubled), also in A7's comment above a
graph proposal or a decline and in A10's framework note."""
import json
import sys
from pathlib import Path

import pytest
import yaml

from headrace import layer_graph_infer
from headrace.cli import main
from headrace.layer_graph_infer import DECLINED_FEW_UNITS, GraphProposal

from test_layer_graph_infer import modules, write


@pytest.fixture(autouse=True)
def controlled_path(tmp_path_factory, monkeypatch):
    """init's output does not depend on the host (no headrace-mcp reachable)"""
    from headrace import cli_init
    monkeypatch.setenv("PATH", str(tmp_path_factory.mktemp("controlled-path")))
    monkeypatch.setattr(cli_init, "_recorded_command", lambda name, windows: None)
    monkeypatch.setattr(cli_init, "_scripts_directory", lambda user: None)


def _cli(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _init(root: Path, monkeypatch, capsys, *options):
    code, out, err = _cli(monkeypatch, capsys, "init", str(root), *options)
    assert code == 0 and err == "", err
    return out, (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")


def _head_is_comments(text: str):
    head = text[:text.index("\nlayers:")]
    assert all(line.startswith("#") for line in head.splitlines() if line), head


def _project(root: Path, name: str) -> Path:
    files = {"pyproject.toml": ""}
    for unit in (name, "c", "low"):
        files.update(modules(f"{name}/{unit}", 7, "x = 1\n"))
    return write(root, files)


HOSTILE = "we\nird\\x y"
SHOWN = "we\\nird\\\\x\\u2028y"   # as rules_comment writes it: \n, a doubled backslash,  


# ---------- A7's proposal and decline (layers_from left at its default, auto) ----------

def test_a_graph_proposal_names_a_hostile_directory_through_the_rules_writer(tmp_path, monkeypatch, capsys):
    texts = {}
    for label, name in (("plain", "weirdxy"), ("odd", HOSTILE)):
        root = _project(tmp_path / label, name)
        proposal = GraphProposal([{"name": name, "pattern": f"{name}/{name}/**", "forbidden_dependencies": []},
                                  {"name": "c", "pattern": f"{name}/c/**", "forbidden_dependencies": []},
                                  {"name": "low", "pattern": f"{name}/low/**", "forbidden_dependencies": ["c"]}],
                                 name, ((name, "c"),))
        monkeypatch.setattr(layer_graph_infer, "propose_layers", lambda guard, p=proposal: p)
        out, text = _init(root, monkeypatch, capsys)
        texts[label] = (out, text, yaml.safe_load(text))
    out, text, rules = texts["odd"]
    assert list(rules) == list(texts["plain"][2])
    assert rules["layers"][0]["name"] == HOSTILE
    assert f"below {SHOWN} (headrace init --layers-from graph)" in text and f"{SHOWN}<->c" in text
    _head_is_comments(text)
    assert HOSTILE not in out and "weird" not in out


def test_a_graph_decline_names_a_hostile_root_in_the_comment_and_the_printed_step(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path / "odd", HOSTILE)
    monkeypatch.setattr(layer_graph_infer, "propose_layers", lambda guard: GraphProposal(
        [], HOSTILE, declined=DECLINED_FEW_UNITS.format(root=HOSTILE)))
    out, text = _init(root, monkeypatch, capsys)
    assert f"fewer than two candidate layers below {SHOWN}): the layer check stays off" in text
    _head_is_comments(text)
    assert yaml.safe_load(text)["layers"] == []
    step = [line for line in out.splitlines() if line.startswith("  - no layers were inferred (")]
    assert len(step) == 1 and f"below {SHOWN})" in step[0], out
    assert " " not in out


# ---------- A10's framework note and template (a template matches) ----------

DJANGO = {"pyproject.toml": "", "manage.py": "import sys\n"}


@pytest.mark.parametrize("directory", ["back\\slash", "tab\there"])
def test_the_framework_note_shows_a_marker_directory_as_the_rules_writer_does(tmp_path, monkeypatch, capsys,
                                                                             directory):
    root = write(tmp_path / "p", {"pyproject.toml": "", f"{directory}/manage.py": "import sys\n",
                                  f"{directory}/shop/models.py": "x = 1\n"})
    out, text = _init(root, monkeypatch, capsys)
    notes = [line for line in out.splitlines() if line.startswith("note: this looks like a Django project")]
    shown = directory.replace("\\", "\\\\").replace("\t", "\\t")
    if directory.isprintable():
        assert notes == [f"note: this looks like a Django project ({shown}/manage.py); headrace init --template "
                         "django writes its layers"], out
    else:
        assert notes == [] and directory not in out


def test_a_template_over_a_project_with_hostile_directory_names(tmp_path, monkeypatch, capsys):
    texts = {}
    for label, name in (("plain", "weirdxy"), ("odd", HOSTILE)):
        root = write(tmp_path / label, {**DJANGO, "shop/models.py": "x = 1\n", "shop/views.py": "x = 2\n",
                                        f"{name}/m.py": "x = 3\n", f"go/{name}/go.mod": "module m\n",
                                        f"go/{name}/a.go": "package a\n"})
        out, text = _init(root, monkeypatch, capsys, "--template", "django")
        texts[label] = (out, text, yaml.safe_load(text))
    out, text, rules = texts["odd"]
    assert rules == texts["plain"][2]
    _head_is_comments(text)
    assert HOSTILE not in text and HOSTILE not in out


# ---------- (d) a baseline with size.overrides ----------

OVERRIDE_RULES = "size:\n  overrides:\n    - pattern: 'tests/**'\n      max_file_lines: {limit}\n"


def _rules_check(root: Path, monkeypatch, capsys) -> list:
    monkeypatch.chdir(root)
    code, out, _ = _cli(monkeypatch, capsys, "rules", "check", "--format", "json")
    return [item for item in json.loads(out) if item["level"] != "info"]


@pytest.mark.parametrize("change", ["limit", "pattern", "new entry", "none"])
def test_a_baseline_under_an_override_keeps_its_finding_known_and_rules_check_names_other_limits(
        tmp_path, monkeypatch, capsys, change):
    """A known size finding of a file under an override stays known when the override's limit changes (the measure is
    the file's length); rules check warns that the baseline was taken under other size limits (design A10 ruling 10)
    whenever a limit in effect differs, also the limit of an override; not when nothing changed"""
    from headrace.baseline import OTHER_LIMITS
    root = write(tmp_path / "p", {"pyproject.toml": "", "src/app.py": "def run():\n    return 1\n",
                                  "tests/test_app.py": "".join(f"x_{i} = {i}\n" for i in range(12)),
                                  ".headrace/rules.yaml": OVERRIDE_RULES.format(limit=10)})
    monkeypatch.chdir(root)
    assert _cli(monkeypatch, capsys, "baseline")[0] == 0
    assert _rules_check(root, monkeypatch, capsys) == []
    rules = {"limit": OVERRIDE_RULES.format(limit=8), "none": OVERRIDE_RULES.format(limit=10),
             "pattern": OVERRIDE_RULES.format(limit=10).replace("tests/**", "tests/*.py"),
             "new entry": OVERRIDE_RULES.format(limit=10) + "    - pattern: 'src/**'\n"
                          "      max_file_lines: 900\n"}[change]
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    code, out, _ = _cli(monkeypatch, capsys, "check", "tests/test_app.py", "--format", "json")
    sizes = [v for v in json.loads(out)["violations"] if v["type"] == "size"]
    assert len(sizes) == 1 and sizes[0]["baseline"] == "known", sizes
    expected = [] if change == "none" else [{"level": "warning", "message": OTHER_LIMITS, "file": ".headrace/baseline.json"}]
    assert _rules_check(root, monkeypatch, capsys) == expected


def test_config_md_says_the_limits_of_the_overrides_count():
    text = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    assert ("warns when it was taken under other size limits (those of `size` and of each entry of `size.overrides`;"
            in text)


# ---------- (a) init's graph proposal, then headrace baseline, then check ----------

def test_a_graph_proposal_starts_clean_and_a_new_reverse_import_blocks_beside_the_baseline(tmp_path, monkeypatch,
                                                                                            capsys):
    from test_layer_graph_infer import graph_project
    root = graph_project(tmp_path / "g")
    out, text = _init(root, monkeypatch, capsys)
    layers = yaml.safe_load(text)["layers"]
    assert [layer["name"] for layer in layers] == ["cyc1", "cyc2", "top", "mid", "low", "pkg_files"]
    monkeypatch.chdir(root)
    code, out, _ = _cli(monkeypatch, capsys, "check", ".", "--format", "json")
    before = json.loads(out)
    assert code == 0 and not [v for v in before["violations"] if v["type"] == "dependency"]
    assert _cli(monkeypatch, capsys, "baseline")[0] == 0
    held = json.loads((root / ".headrace" / "baseline.json").read_text(encoding="utf-8"))["findings"]
    assert held and {entry["type"] for entry in held} == {v["type"] for v in before["violations"]}
    (root / "src" / "pkg" / "low" / "m1.py").write_text("import pkg.mid.m0\n", encoding="utf-8")
    code, out, _ = _cli(monkeypatch, capsys, "check", ".", "--format", "json")
    after = json.loads(out)
    new = [v for v in after["violations"] if v["type"] == "dependency"]
    assert code == 1 and len(new) == 1 and new[0]["baseline"] == "new" and new[0]["severity"] == "error", new
    assert new[0]["file"] == "src/pkg/low/m1.py"
    assert {v.get("baseline") for v in after["violations"] if v["type"] != "dependency"} == {"known"}


# ---------- (b), (c) the django template and plain init on a Django-shaped fixture ----------

def test_the_template_wins_and_no_graph_inference_runs(tmp_path, monkeypatch, capsys):
    from test_framework_templates import DJANGO_TREE
    from headrace.rule_ui import RuleUI
    def no_inference(guard):
        raise AssertionError("the graph inference ran")
    monkeypatch.setattr(layer_graph_infer, "propose_layers", no_inference)
    root = write(tmp_path / "dj", DJANGO_TREE)
    out, text = _init(root, monkeypatch, capsys, "--template", "django")
    template = next(t.config for t in RuleUI.TEMPLATES if t.name == "django")
    assert yaml.safe_load(text)["layers"] == template["layers"]
    assert "Proposed layers" not in text and "note: layer 'models' matches" in out


def test_plain_init_notes_the_template_and_applies_only_the_inference(tmp_path, monkeypatch, capsys):
    from test_framework_templates import DJANGO_TREE
    from headrace import Headrace
    from headrace.rule_ui import RuleUI
    root = write(tmp_path / "dj", DJANGO_TREE)
    expected = Headrace(str(root)).generate_rules()["layers"]
    out, text = _init(root, monkeypatch, capsys)
    assert ("note: this looks like a Django project (manage.py); headrace init --template django writes its layers"
            in out.splitlines())
    layers = yaml.safe_load(text)["layers"]
    template = next(t.config for t in RuleUI.TEMPLATES if t.name == "django")
    assert layers == expected and layers != template["layers"]


# ---------- (e) the MCP server: layers_from and known over stdio, one thread with HEADRACE_PROJECT ----------

def test_layers_from_and_known_over_stdio_with_headrace_project_set(tmp_path):
    import os
    import subprocess
    from test_layer_graph_infer import graph_project
    from test_mcp_transport import _DRIVER, _PARSE_THREAD, SRC
    root = graph_project(tmp_path / "g")
    env = {k: v for k, v in os.environ.items() if not k.startswith("HEADRACE_") or k == "HEADRACE_PRIVATE_TERMS"}
    env.update(PYTHONPATH=str(SRC), HEADRACE_KEY_DIR=str(tmp_path / "keys"), HEADRACE_PROJECT=str(root))

    def call(id_, name, arguments):
        return {"jsonrpc": "2.0", "id": id_, "method": "tools/call", "params": {"name": name, "arguments": arguments}}

    def session(record):
        messages = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
                     "params": {"protocolVersion": "2025-06-18", "capabilities": {}}},
                    {"jsonrpc": "2.0", "method": "notifications/initialized"},
                    call(2, "generate_rules", {"layers_from": "graph"}),
                    call(3, "generate_rules", {"layers_from": "names"}),
                    call(4, "check_file", {"file_path": "src/pkg/low/m0.py"}),
                    call(5, "check_file", {"file_path": "src/pkg/low/m0.py", "known": True})]
        proc = subprocess.run([sys.executable, "-c", _DRIVER, str(record)], cwd=str(root), env=env, timeout=120,
                              input="\n".join(json.dumps(m) for m in messages) + "\n", capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr[-2000:]
        answers = {m["id"]: m for m in map(json.loads, proc.stdout.splitlines()) if "id" in m}
        threads = json.loads(record.read_text(encoding="utf-8"))
        others = {"headrace-parse"} if _PARSE_THREAD else set()
        assert all(read["reader"] == "MainThread" for read in threads["reads"])
        assert set(threads["started"]) <= others, threads
        sizes = {id_: len(answer["result"]["content"][0]["text"]) for id_, answer in answers.items() if id_ != 1}
        assert all(size < 20_000 for size in sizes.values()), sizes
        return {id_: json.loads(answer["result"]["content"][0]["text"]) for id_, answer in answers.items() if id_ != 1}

    first = session(tmp_path / "r1.json")
    assert first[2]["layer_inference"]["from"] == "graph" and first[3]["layers"] == []
    assert "baseline" not in first[4] and "known_violations" not in first[5]
    assert subprocess.run([sys.executable, "-m", "headrace.cli", "baseline"], cwd=str(root), env=env,
                          capture_output=True, timeout=120).returncode == 0
    second = session(tmp_path / "r2.json")
    assert second[4]["violations"] == [] and second[4]["baseline"]["known"] >= 1
    assert "known_violations" not in second[4] and second[5]["known_violations"], second[5]


# ---------- (f) a result for which no check ran stays not checked beside a baseline ----------

def test_a_not_checked_result_stays_not_checked_with_a_baseline(tmp_path, monkeypatch, capsys):
    root = write(tmp_path / "p", {"pyproject.toml": "", "src/app.py": "def run():\n    return 1\n",
                                  "native/x.c": "int x;\n", "node_modules/q/q.py": "x = 1\n"})
    monkeypatch.chdir(root)
    assert _cli(monkeypatch, capsys, "baseline")[0] == 0
    for target in ("native/x.c", "node_modules/q/q.py"):
        code, out, _ = _cli(monkeypatch, capsys, "check", target, "--format", "json")
        result = json.loads(out)
        assert code == 0 and result["risk_level"] == "not_checked" and result["summary"].startswith("⏭️")
        assert "baseline" not in result, result
