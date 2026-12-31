"""Step D4 of rules per language (the designer's third reply, D3 points 3, 5 and 6; rows R3-18, R3-20 and R3-21):
the families of the project languages (the primary, those the project's languages name; Python and JS/TS wherever the
scan finds their files only for what the user names, as the designer's answer Q11 of 2026-11-24 corrects R3-18:
tests/test_cli_init_q11_q12.py) are the families init and the template check consider; the shared file holds the
primary family's rules and init writes family rules for the other families only, the keys that differ from what is in
effect for them; init --force removes no family file and says which it kept, and init --force --single-file beside
a family file that is a source refuses."""
import pytest
import yaml

from headrace import Headrace
from headrace.cli_init_families import family_file_rules  # a family's rules but its size limits (design D)
import sys

from headrace import cli
from test_cli_init_families import CPP, GO, PYTHON, _family_files, _own_files, _init, _write
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)

NOTHING = "no family file for {families}: nothing in {their} rules differs from the rules already in effect"
CSHARP = {"app/App.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\"></Project>\n",
          "app/Program.cs": "namespace App;\n\npublic class Program\n{\n    public void Run() {}\n}\n"}
RUST = {"core/Cargo.toml": "[package]\nname = \"core\"\nversion = \"0.1.0\"\n", "core/src/lib.rs": "pub fn run() {}\n"}
STRAY_PY = {"scripts/build.py": "def build():\n    return 1\n"}
STRAY_JS = {"tools/gen.js": "function gen() { return 1; }\n"}
CPP_PRIMARY = {"CMakeLists.txt": CPP["native/CMakeLists.txt"], "src/lib.cpp": CPP["native/lib.cpp"],
               "src/a.cpp": CPP["native/lib.cpp"].replace("add_", "sub_")}


def _body(root, name="rules.yaml"):
    return yaml.safe_load((root / ".headrace" / name).read_text(encoding="utf-8"))


def _run(monkeypatch, capsys, root, *flags):
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement", *flags])
    capsys.readouterr()
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


# ---------- R3-18: the families the project checks ----------

def test_python_and_js_files_the_scan_finds_are_no_project_families_for_init_s_line(tmp_path, monkeypatch, capsys):
    """Q11 corrects R3-18: the line names only the project-language families"""
    root = _write(tmp_path / "p", CSHARP, RUST, STRAY_PY, STRAY_JS)
    assert {"python", "javascript"}.isdisjoint(Headrace(str(root)).languages)
    out = _init(monkeypatch, capsys, root)
    # design D: rust gets its family file (its size limits) and no line names it; python and js none either
    assert not [line for line in out.splitlines() if line.startswith("no family file")]
    assert _family_files(root) == ["rules.rust.yaml"]


def test_another_project_family_s_template_is_not_refused_when_the_scan_finds_its_files(tmp_path, monkeypatch, capsys):
    """--template python_standard in a project of C# and Rust that has Python files (D3 refused it): the user named
    Python, so it counts (Q11)"""
    root = _write(tmp_path / "p", CSHARP, RUST, STRAY_PY)
    code, out, err = _run(monkeypatch, capsys, root, "--template", "python_standard")
    assert code == 0 and "error" not in err
    assert _own_files(root) == ["rules.python.yaml"]
    assert "python_standard" in (root / ".headrace" / "rules.python.yaml").read_text(encoding="utf-8").splitlines()[0]


def test_generate_rules_considers_the_same_families(tmp_path):
    root = _write(tmp_path / "p", CSHARP, RUST, STRAY_PY)
    rules = Headrace(str(root)).generate_rules(template="python_standard")
    assert list(family_file_rules(rules["languages"])) == ["python"]


def test_a_project_of_one_family_without_python_or_js_files_is_unchanged(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", RUST)
    out = _init(monkeypatch, capsys, root)
    assert not [line for line in out.splitlines() if line.startswith("no family file")] and _family_files(root) == []


# ---------- R3-20: one place ----------

def test_the_primary_family_s_rules_are_in_the_shared_file_only(tmp_path, monkeypatch, capsys):
    """nlohmann/json's case: a C++ primary whose code uses other styles, and a Rust family where nothing differs"""
    root = _write(tmp_path / "p", CPP_PRIMARY, RUST)
    assert Headrace(str(root)).languages[0] == "cpp"
    out = _init(monkeypatch, capsys, root)
    assert _own_files(root) == [] and "rules.cpp.yaml" not in _family_files(root)
    assert _body(root)["naming"]["functions"] == "snake_case"  # the shared file, as main writes it
    assert not [line for line in out.splitlines() if line.startswith("no family file")]  # rust: its size file
    assert family_file_rules(Headrace(str(root)).generate_rules().get("languages") or {}) == {}


def test_another_family_whose_styles_differ_still_gets_its_file(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON, GO, CPP)
    _init(monkeypatch, capsys, root)
    assert _own_files(root) == ["rules.cpp.yaml"]
    assert _body(root, "rules.cpp.yaml")["naming"] == {"functions": "snake_case"}


def test_a_template_of_the_primary_family_writes_into_the_shared_file(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", CPP_PRIMARY, RUST)
    code, out, _ = _run(monkeypatch, capsys, root, "--template", "cpp_standard")
    assert code == 0 and _own_files(root) == []
    assert "cpp_standard" in (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8").splitlines()[0]
    code, out, _ = _run(monkeypatch, capsys, root, "--force", "--template", "rust_standard")
    assert code == 0 and _own_files(root) == ["rules.rust.yaml"]  # another family's: its file, in full


# ---------- R3-21: what --force keeps, and what --force --single-file refuses ----------

KEPT = ("kept {files}: init --force removes no family file, and {they} still read")


def test_force_removes_no_family_file_and_says_which_it_kept(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON, GO, {".headrace/rules.go.yaml": "size: {max_file_lines: 9}\n",
                                               ".headrace/rules.r.yaml": "{}\n"})
    _init(monkeypatch, capsys, root)  # without --force: as built
    assert _body(root, "rules.go.yaml") == {"size": {"max_file_lines": 9}}  # an existing family file: left unchanged
    code, out, _ = _run(monkeypatch, capsys, root, "--force")
    assert code == 0
    # design D: init writes go's family file (its size limits), so --force overwrites it and keeps the r file alone
    assert KEPT.format(files=".headrace/rules.r.yaml", they="it is") in out.splitlines()
    assert "overwrote .headrace/rules.go.yaml" in out.splitlines()


def test_force_says_nothing_more_without_earlier_family_files(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON, GO, CPP)
    _init(monkeypatch, capsys, root)
    code, out, _ = _run(monkeypatch, capsys, root, "--force")
    assert code == 0 and not [line for line in out.splitlines() if line.startswith("kept ")]


REFUSAL = ("init --force --single-file writes the family rules into .headrace/rules.yaml, but the family file {files} "
           "beside it is read as well (it holds size.max_file_lines, which would have to move into languages.{family} "
           "of .headrace/rules.yaml); remove it first, or run init --force without --single-file")  # design D: the keys


def test_force_single_file_beside_family_files_that_are_read_refuses(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON, GO, {".headrace/rules.yaml": "size: {max_file_lines: 300}\n",
                                               ".headrace/rules.go.yaml": "size: {max_file_lines: 9}\n"})
    code, out, err = _run(monkeypatch, capsys, root, "--force", "--single-file")
    assert code == 2 and err.splitlines() == [f"error: {REFUSAL.format(files='.headrace/rules.go.yaml', family='go')}"]
    assert _body(root) == {"size": {"max_file_lines": 300}}  # nothing written


def test_force_single_file_without_family_files_writes_as_built(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON, GO, CPP)
    code, out, err = _run(monkeypatch, capsys, root, "--force", "--single-file")
    assert code == 0 and "languages" in _body(root)


# ---------- The designer's Part B 5 (D4 point 7): refused only beside a family file that is a source ----------

LEFT = "left {files} beside .headrace/rules.yaml: {it} no family rules, so {it2} not conflict with the rules file"
NO_SOURCE = {"empty": "", "empty-mapping": "{}\n", "unreadable": "size: [\n",
             "no-effect-key": "size: {max_class_methods: 9}\n", "shared-only-key": "layers: []\n"}


@pytest.mark.parametrize("text", list(NO_SOURCE.values()), ids=list(NO_SOURCE))
def test_force_single_file_beside_a_family_file_that_is_no_source_writes_and_names_it(tmp_path, monkeypatch, capsys,
                                                                                         text):
    """Readable with no allowed key that has an effect, or unreadable: no source, so the sections make no conflict
    (R3-10). Mutant: refuse beside every file that is read (main), or say nothing"""
    root = _write(tmp_path / "p", PYTHON, GO, CPP, {".headrace/rules.go.yaml": text})
    code, out, err = _run(monkeypatch, capsys, root, "--force", "--single-file")
    assert code == 0 and not err.strip() and "languages" in _body(root)
    lines = out.splitlines()
    assert LEFT.format(files=".headrace/rules.go.yaml", it="it holds", it2="it does") in lines
    assert not [line for line in lines if line.startswith(("kept ", "left "))][1:]  # one line, no kept line
    assert (root / ".headrace" / "rules.go.yaml").read_text(encoding="utf-8") == text  # left unchanged


def test_force_single_file_names_every_file_left_beside_in_one_line(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON, GO, CPP, {".headrace/rules.go.yaml": "{}\n", ".headrace/rules.r.yaml": ""})
    code, out, _ = _run(monkeypatch, capsys, root, "--force", "--single-file")
    files = ".headrace/rules.go.yaml and .headrace/rules.r.yaml"
    assert code == 0 and [line for line in out.splitlines() if line.startswith("left ")] == [
        LEFT.format(files=files, it="they hold", it2="they do")]


def test_force_single_file_beside_a_source_and_a_file_that_is_none_refuses_naming_the_source(tmp_path, monkeypatch,
                                                                                               capsys):
    root = _write(tmp_path / "p", PYTHON, GO, {".headrace/rules.yaml": "size: {max_file_lines: 300}\n",
                                               ".headrace/rules.go.yaml": "{}\n",
                                               ".headrace/rules.r.yaml": "size: {max_file_lines: 9}\n"})
    code, out, err = _run(monkeypatch, capsys, root, "--force", "--single-file")
    assert code == 2 and err.splitlines() == [f"error: {REFUSAL.format(files='.headrace/rules.r.yaml', family='r')}"]
    assert _body(root) == {"size": {"max_file_lines": 300}}  # nothing written
