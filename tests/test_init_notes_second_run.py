"""The stream init-notes of 2026-11-29 (design-init-proposals.md, section 5, first item, with the draft rulings H1 and
H2 it builds on; the refresh's wiring list; the lead's ruling L13): after `created .headrace/rules.yaml`, one note for
the proposed layers that import each other both ways and one per circle (at most five, then how many more), in the
wording of the comments above layers; the baseline step after the review step of every init that wrote a rules file;
a comment above the naming styles inferred from a C++ or R project's own code, with the counts behind each; and a
second init computes nothing, since a file that exists is found before its text is made. Each test names the mutant
it kills."""
import sys

import pytest

from headrace import cli, guard_analysis
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)
from test_layer_graph_infer import graph_project, modules, write
from test_layer_graph_rework import ring_project
from _size_block import without_fallback  # the fallback init says (design D)

BASELINE = ("  - run headrace check . to see today's findings; headrace baseline . records them, so that later checks report "
            "only new ones")
PAIRS = "note: of the proposed layers, these pairs import each other both ways and have no rule: "
CIRCLE = ("note: a, b and c depend on each other in a circle today; each rule among them keeps the direction the code "
          "has: c imports a (a forbids c), a imports b (b forbids a), b imports c (c forbids b)")
NAMING_HEAD = "# Naming styles inferred by headrace init from the names of this project's own {language} code (CONFIG.md, "


def _init(monkeypatch, capsys, root, *flags):
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement", *flags])
    capsys.readouterr()
    code = cli.main()
    captured = capsys.readouterr()
    assert code == 0, captured.err
    return captured.out.splitlines()


def _rules(root):
    return (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")


def _after_created(lines):
    """The notes init prints straight after `created .headrace/rules.yaml`"""
    lines = without_fallback(lines)  # design D's fallback line, held by tests/test_size_defaults_at_init.py
    start = lines.index("created .headrace/rules.yaml") + 1
    end = next(i for i in range(start, len(lines)) if not lines[i].startswith("note: "))
    return lines[start:end]


# ---------- the pairs and circles (H1) ----------

def test_the_both_ways_pairs_get_one_note_after_the_rules_file(tmp_path, monkeypatch, capsys):
    """Mutant: the pairs in the comment only (main)"""
    lines = _init(monkeypatch, capsys, graph_project(tmp_path / "p"), "--layers-from", "graph")
    assert _after_created(lines) == [PAIRS + "cyc1<->cyc2"]


def test_the_note_names_the_first_ten_pairs_and_counts_the_rest(tmp_path, monkeypatch, capsys):
    """Six units that all import each other: 15 pairs. Mutant: every pair named"""
    files = {"pyproject.toml": ""}
    names = [f"u{i}" for i in range(6)]
    for name in names:
        imports = "".join(f"import {other}.m0\n" for other in names if other != name)
        files.update(modules(name, 3, imports + ("import base.m0\n" if name == "u0" else "")))
    files.update(modules("base", 3))
    lines = _init(monkeypatch, capsys, write(tmp_path / "p", files), "--layers-from", "graph")
    pairs = [f"{a}<->{b}" for i, a in enumerate(names) for b in names[i + 1:]]
    assert [line for line in lines if line.startswith(PAIRS)] == [PAIRS + ", ".join(pairs[:10]) + ", and 5 more"]


def test_a_circle_gets_one_note_in_the_comment_s_words(tmp_path, monkeypatch, capsys):
    """Mutants: no circle note (main); the note in other words than the comment"""
    root = ring_project(tmp_path / "cyc3", ["a", "b", "c"])
    lines = _init(monkeypatch, capsys, root)
    assert _after_created(lines) == [CIRCLE]
    assert "# " + CIRCLE[len("note: "):] + "\n" in _rules(root)


def test_a_layer_with_a_long_name_stands_whole_in_the_pairs_and_the_circles(tmp_path, monkeypatch, capsys):
    """A pin of the text of today, green before line Q of design K12 as after it: a layer of the import graph whose name
    has 60 characters stands whole in the pairs and in the circle, in the notes and in the comment above layers.
    The designer's 22 (c) of 2026-12-22 (a sentence that quotes the repository is bounded in every output) is not
    yet met here: owed by the ordered line of the ledger row N-284 ("22 (c) is not yet met in init's own
    sentences", critic-ledger-20261212.md, due 2027-01-15). The line that bounds these lists turns this test knowingly.
    Mutant: a name of the pairs, of the circle's layers or of its rules cut"""
    long = "b" * 60
    root = ring_project(tmp_path / "pair", ["a", long, "c"])
    (root / "pkg" / long / "m2.py").write_text("from pkg.a import m0\n", encoding="utf-8")
    pairs = "these pairs import each other both ways and have no rule: a<->" + long
    circle = (f"a, {long} and c depend on each other in a circle today; each rule among them keeps the direction the "
              f"code has: c imports a (a forbids c), {long} imports c (c forbids {long})")
    lines = _init(monkeypatch, capsys, root)
    assert _after_created(lines) == ["note: of the proposed layers, " + pairs, "note: " + circle]
    text = _rules(root)
    assert "; " + pairs + "\n" in text and "\n# " + circle + "\n" in text


def test_at_most_five_circles_are_noted_then_how_many_more():
    """Mutant: every circle noted"""
    from headrace.cli_init import shown_name
    from headrace.cli_init_notes import layer_inference_notes
    circles = [[f"a{i}", f"b{i}"] for i in range(7)]
    layers = [{"name": f"a{i}", "forbidden_dependencies": [f"b{i}"]} for i in range(7)]
    inference = {"from": "graph", "root": ".", "both_ways": [], "both_ways_count": 0, "circles": circles}
    notes = layer_inference_notes(inference, layers, shown_name)
    assert len(notes) == 6 and notes[0].startswith("note: a0 and b0 depend on each other in a circle today")
    assert notes[-1] == "note: and 2 more circles, named in the comment above layers in .headrace/rules.yaml"


@pytest.mark.parametrize("inference", [None, {"from": "graph", "declined": "fewer than 20 source files"},
                                       {"from": "graph", "root": ".", "both_ways": [], "both_ways_count": 0}],
                         ids=["names", "declined", "no-pairs"])
def test_no_pair_and_no_circle_no_note(inference):
    """Mutant: a note for every graph proposal"""
    from headrace.cli_init import shown_name
    from headrace.cli_init_notes import layer_inference_notes
    assert layer_inference_notes(inference, [], shown_name) == []


def test_a_name_from_the_project_is_shown_as_the_comment_shows_it():
    """Mutant: the name printed raw (a line break would end the note)"""
    from headrace.cli_init import shown_name
    from headrace.cli_init_notes import layer_inference_notes
    inference = {"from": "graph", "root": ".", "both_ways": [["a\nb", "c"]], "both_ways_count": 1}
    assert layer_inference_notes(inference, [], shown_name) == [PAIRS + "a\\nb<->c"]


# ---------- the baseline step (H2) ----------

def _steps(lines):
    start = lines.index("next steps:")
    return lines[start + 1:start + 4]


@pytest.mark.parametrize("project, flags, review", [
    ("names", (), "  - review the layers in .headrace/rules.yaml, then run headrace rules check"),
    ("names-forbid-nothing", (), "  - review the layers in .headrace/rules.yaml (the layers the directory names give "
                                 "forbid nothing, and the import graph gives no proposal: fewer than 20 source "
                                 "files), then run headrace rules check"),
    ("graph", ("--layers-from", "graph"), "  - review the proposed layers in .headrace/rules.yaml (inferred from the "
                                          "import graph), then run headrace rules check"),
    ("flat", ("--layers-from", "names"), "  - no layers were inferred: write them by hand in .headrace/rules.yaml for "
                                         "the layer check to run, then run headrace rules check"),
    ("flat", (), "  - no layers were inferred (no directory carries a name the inference knows, and the import graph "
                 "gives no proposal: fewer than 20 source files): write them by hand in .headrace/rules.yaml for the "
                 "layer check to run, then run headrace rules check"),
    ("flat", ("--template", "django"), "  - none of the layers of the template django matches a directory of this "
                                       "project: write layers by hand in .headrace/rules.yaml for the layer check to run, "
                                       "then run headrace rules check"),
], ids=["review", "kept-names", "proposal", "no-layers", "declined", "template-no-layers"])
def test_the_baseline_step_follows_every_review_step(tmp_path, monkeypatch, capsys, project, flags, review):
    """Mutant: the step missing from one variant of the review step"""
    root = {"names": lambda p: write(p, {"pyproject.toml": "", **modules("app/services", 2), **modules("app/views", 2)}),
            "names-forbid-nothing": lambda p: write(p, {"pyproject.toml": "", **modules("app/services", 2)}),
            "graph": graph_project, "flat": lambda p: write(p, {"pyproject.toml": "", "a.py": "x = 1\n"})}[project](
        tmp_path / "p")
    steps = _steps(_init(monkeypatch, capsys, root, *flags))
    assert steps[:2] == [review, BASELINE] and steps[2].startswith("  - commit .headrace/rules.yaml")


def test_a_kept_rules_file_gets_no_baseline_step(tmp_path, monkeypatch, capsys):
    """The step is for an init that wrote a rules file. Mutant: the step in every init"""
    root = write(tmp_path / "p", {"pyproject.toml": "", "a.py": "x = 1\n", ".headrace/rules.yaml": "layers: []\n"})
    assert BASELINE not in _init(monkeypatch, capsys, root)


# ---------- the comment above inferred naming styles ----------

CPP = {"CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\n",
       "src/lib.cpp": "namespace my_lib {\n" + "".join(f"int add_{n}(int a) {{ return a; }}\n" for n in
                                                       ("one", "two", "three", "four", "five", "six"))
       + "class WidgetOne {}; class WidgetTwo {}; class Gadget_three {}; class WidgetFour {}; class WidgetFive {};\n}\n"}
R = {"DESCRIPTION": "Package: p\nVersion: 0.1\n",
     "R/f.R": "".join(f"my.fun.{n} <- function(x) x\n" for n in ("one", "two", "three", "four", "five", "six"))}


@pytest.mark.parametrize("files, language, styles", [
    (CPP, "C++", "classes: PascalCase (4 of 5 names), functions: snake_case (6 of 6 names)"),
    (R, "R", "functions: dot.case (6 of 6 names)")], ids=["cpp", "r"])
def test_inferred_naming_styles_are_said_above_naming(tmp_path, monkeypatch, capsys, files, language, styles):
    """Mutants: no comment (main); a key without its counts; a key the inference did not decide"""
    root = write(tmp_path / "p", files)
    _init(monkeypatch, capsys, root)
    lines = _rules(root).splitlines()
    at = lines.index("naming:")
    assert lines[at - 2].startswith(NAMING_HEAD.format(language=language))
    assert lines[at - 1] == "# " + styles


@pytest.mark.parametrize("files", [{"pyproject.toml": "", "a.py": "x = 1\n"},
                                   {"go.mod": "module x\n\ngo 1.22\n", "a.go": "package a\n"}], ids=["python", "go"])
def test_a_project_without_inferred_styles_gets_no_naming_comment(tmp_path, monkeypatch, capsys, files):
    """Mutant: the comment for every project"""
    root = write(tmp_path / "p", files)
    _init(monkeypatch, capsys, root)
    assert "Naming styles inferred" not in _rules(root)


# ---------- a second init computes nothing (L13) ----------

def _spied(monkeypatch):
    calls = []
    original = guard_analysis.generated_rules
    monkeypatch.setattr(guard_analysis, "generated_rules", lambda *a, **k: calls.append(1) or original(*a, **k))
    return calls


def test_a_second_init_computes_nothing(tmp_path, monkeypatch, capsys):
    """Mutants: the text made before the file is found (main); --force no longer computes"""
    root = graph_project(tmp_path / "p")
    _init(monkeypatch, capsys, root)
    calls = _spied(monkeypatch)
    lines = _init(monkeypatch, capsys, root)
    assert calls == [] and ".headrace/rules.yaml exists, left unchanged (use --force to overwrite)" in lines
    _init(monkeypatch, capsys, root, "--force")
    assert calls == [1]


def test_a_second_init_with_a_template_whose_files_exist_computes_nothing(tmp_path, monkeypatch, capsys):
    """k7 of R1: the rules file and the template's family file exist. Mutant: the rules computed to name a file that
    is left unchanged; a refused template still refused (exit 2) on a second run"""
    root = write(tmp_path / "p", {"app/a.py": "def run():\n    return 1\n",
                                  ".headrace/rules.yaml": "language: [python, go]\n"})
    _init(monkeypatch, capsys, root, "--template", "go_standard")
    calls = _spied(monkeypatch)
    lines = _init(monkeypatch, capsys, root, "--template", "go_standard")
    assert calls == [] and ".headrace/rules.go.yaml exists, left unchanged (use --force to overwrite)" in lines
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement", "--template", "rust_standard"])
    assert cli.main() == 2


# ---------- the lead's ruling on question 2: the comment wherever init writes inferred styles ----------

def test_a_family_file_and_a_languages_section_of_inferred_styles_carry_the_comment(tmp_path, monkeypatch, capsys):
    """rules.cpp.yaml, and its languages section with --single-file. Mutant: the comment in the shared file only"""
    from test_cli_init_families import CPP as CPP_FAMILY, GO, PYTHON
    head = NAMING_HEAD.format(language="C++")
    root = write(tmp_path / "p", {**PYTHON, **GO, **CPP_FAMILY})
    _init(monkeypatch, capsys, root)
    lines = (root / ".headrace" / "rules.cpp.yaml").read_text(encoding="utf-8").splitlines()
    at = lines.index("naming:")
    assert lines[at - 2].startswith(head) and lines[at - 1] == "# functions: snake_case (6 of 6 names)"
    assert "Naming styles inferred" not in _rules(root)
    single = write(tmp_path / "q", {**PYTHON, **GO, **CPP_FAMILY})
    _init(monkeypatch, capsys, single, "--single-file")
    lines = _rules(single).splitlines()
    at = lines.index("  cpp:") + 1
    assert lines[at].startswith("    " + head) and lines[at + 1] == "    # functions: snake_case (6 of 6 names)"
    assert lines[at + 2] == "    naming:"


def test_the_config_document_names_what_the_baseline_step_names():
    """The review's L2: the step names headrace check . and headrace baseline . Mutant: "the first two" of the workflow"""
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "CONFIG.md").read_text(encoding="utf-8")
    assert "name the first two, `run headrace check ." not in text
    assert "the next steps `headrace init` prints after writing the rules file name `headrace check .` and `headrace baseline .`" in text


# ---------- the join with auto-graph: L13 where auto would take the graph ----------

@pytest.mark.parametrize("flags", [(), ("--template", "strict"), ("--template", "python_standard")],
                         ids=["plain", "strict", "python-standard"])
def test_beside_a_rules_file_init_scans_nothing_where_auto_would_take_the_graph(tmp_path, monkeypatch, capsys, flags):
    """The review of auto-graph: where the directory names forbid nothing, auto reads the import graph (a scan), and
    a second init beside the rules file must not: no scan, no .headrace/cache, no scan warning, with and without a
    template. Mutants: the text made before the file is found; the graph proposed on a second run"""
    import shutil
    from headrace import layer_graph_infer
    root = write(tmp_path / "p", {"pyproject.toml": "", **modules("app/services", 25, "import app.services.m0\n")})
    _init(monkeypatch, capsys, root)
    assert "layer_inference" in __import__("headrace").Headrace(str(root)).generate_rules()  # auto reads the graph here
    shutil.rmtree(root / ".headrace" / "cache", ignore_errors=True)
    scans = []
    monkeypatch.setattr(layer_graph_infer, "propose_layers", lambda *a, **k: scans.append(1))
    calls = _spied(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement", *flags])
    capsys.readouterr()
    assert cli.main() == 0
    captured = capsys.readouterr()
    assert (scans, calls) == ([], []) and not (root / ".headrace" / "cache").exists()
    assert "WARNING" not in captured.err + captured.out
    assert ".headrace/rules.yaml exists, left unchanged (use --force to overwrite)" in captured.out.splitlines()


@pytest.mark.skipif(sys.platform == "win32" or getattr(__import__("os"), "geteuid", lambda: 1)() == 0,
                    reason="a mode that keeps the owner out (POSIX, not root)")
@pytest.mark.parametrize("flags", [(), ("--template", "strict"), ("--template", "python_standard")],
                         ids=["plain", "strict", "python-standard"])
def test_an_unreadable_kept_rules_file_is_said_once_without_a_scan(tmp_path, monkeypatch, capsys, flags):
    """The lead's ruling on the join: beside a kept rules file init reads the enforcement configuration (no inference,
    no scan, no .headrace/cache), so that a rules file nobody can read is said on standard error, once. Mutants: no
    read (silence); the read beside the guard that already said it (twice)"""
    import shutil
    from headrace import layer_graph_infer
    root = write(tmp_path / "p", {"pyproject.toml": "", **modules("app/services", 25, "import app.services.m0\n")})
    _init(monkeypatch, capsys, root)
    shutil.rmtree(root / ".headrace" / "cache", ignore_errors=True)
    (root / ".headrace" / "enforcement.json").unlink(missing_ok=True)
    rules = root / ".headrace" / "rules.yaml"
    rules.chmod(0)
    scans = []
    monkeypatch.setattr(layer_graph_infer, "propose_layers", lambda *a, **k: scans.append(1))
    calls = _spied(monkeypatch)
    try:
        monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement", *flags])
        capsys.readouterr()
        assert cli.main() == 0
        captured = capsys.readouterr()
    finally:
        rules.chmod(0o600)
    said = [line for line in captured.err.splitlines() if "cannot be read" in line]
    assert len(said) == 1 and "rules.yaml" in said[0]
    assert (scans, calls) == ([], []) and not (root / ".headrace" / "cache").exists()
    assert "WARNING" not in captured.out


def test_a_readable_kept_rules_file_gets_no_warning(tmp_path, monkeypatch, capsys):
    """Mutant: the read warns for a project whose files are all readable"""
    root = write(tmp_path / "p", {"pyproject.toml": "", "a.py": "x = 1\n"})
    _init(monkeypatch, capsys, root)
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement"])
    capsys.readouterr()
    assert cli.main() == 0
    assert capsys.readouterr().err == ""
