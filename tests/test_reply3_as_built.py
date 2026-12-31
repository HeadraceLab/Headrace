"""Step D4 of rules per language (the designer's third reply): rows confirmed as built that no test held in the
reply's words yet. R3-09 (D2 point 2; C2 withdrawn): rules check --config prints nothing new, and CONFIG.md says that
the other commands read the rules files of .headrace/."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# rules check --config of a project without family rules, as main 8e0761d6 prints it (R1/scratch/d4/t3, main's tree)
MAIN = ["info: rules file: alt/team.yaml", "info: no enforcement configuration, the built-in enforcement rules apply",
        "info: the layer dependency check is off because no layers are configured"]


def test_rules_check_with_config_prints_nothing_new(tmp_path, monkeypatch, capsys):
    from headrace.cli import main
    (tmp_path / ".git").mkdir()
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "main.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (tmp_path / "alt").mkdir()
    (tmp_path / "alt" / "team.yaml").write_text("size: {max_file_lines: 300}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", ".", "--config", "alt/team.yaml"])
    capsys.readouterr()
    assert main() == 0
    from test_rules_check_version import _extra_lines  # second without the extra (class-methods-check, NS4)
    assert capsys.readouterr().out.splitlines()[1:] == _extra_lines() + MAIN


def test_config_md_says_that_the_other_commands_read_the_rules_files_of_headrace():
    text = " ".join((ROOT / "CONFIG.md").read_text(encoding="utf-8").split())
    assert "`--config` is an option of `check` and `rules check`; the other commands read the rules files of" in text


def test_the_view_prints_a_mapping_such_as_size_severity_as_written(tmp_path):
    """R3-23 (D3 point 12)"""
    from headrace.cli_rules import lint_rules
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "main.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("size: {severity: {file: error}}\n", encoding="utf-8")
    assert any(f["message"].startswith('python: size.severity = {"file": "error"} (.headrace/rules.yaml; ')
               for f in lint_rules(tmp_path, families=True))


def test_java_with_kotlin_and_javascript_with_typescript_are_one_family_each_and_get_one_file(
        tmp_path, monkeypatch, capsys):
    """R3-23 (D3 point 14): a project of Java and Kotlin, or of JavaScript and TypeScript, is a project of one family"""
    from test_cli_init_families import _family_files, _init, _write
    from test_cli_init_families import controlled_path  # noqa: F401
    jvm = _write(tmp_path / "jvm", {"pom.xml": "<project><modelVersion>4.0.0</modelVersion></project>\n",
                                    "src/main/java/App.java": "public class App {\n    public void run() {}\n}\n",
                                    "src/main/kotlin/Util.kt": "fun helper(): Int = 1\n"})
    js = _write(tmp_path / "js", {"package.json": "{\"name\": \"web\"}\n", "tsconfig.json": "{}\n",
                                  "src/app.ts": "export function run(): number { return 1; }\n",
                                  "src/util.js": "function helper() { return 2; }\n"})
    for root in (jvm, js):
        out = _init(monkeypatch, capsys, root)
        assert _family_files(root) == [] and not [line for line in out.splitlines()
                                                  if line.startswith("no family file")]
