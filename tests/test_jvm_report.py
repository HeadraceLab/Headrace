"""headrace report for Java and Kotlin projects: every format lists the .java and .kt files and the project language, as
for Go (test_go_integration.test_report_formats_for_go_project)."""
import json
import sys

import pytest

from headrace import cli

FILES = {
    "src/main/java/com/acme/service/OrderService.java": ("package com.acme.service;\n\npublic class OrderService {\n"
                                                         "    void run() {}\n}\n"),
    # beside the Java sources, so that pom.xml gives java (a src/main/kotlin directory would mark a Kotlin project)
    "src/main/java/com/acme/util/Prices.kt": "package com.acme.util\n\nfun price(x: Int) = x * 2\n",
}


@pytest.mark.parametrize("marker, language", [("pom.xml", "java"), ("build.gradle.kts", "kotlin")])
@pytest.mark.parametrize("fmt", ["markdown", "json", "html"])
def test_report_formats_for_a_jvm_project(tmp_path, monkeypatch, capsys, marker, language, fmt):
    for rel, text in {marker: "", **FILES}.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    out = tmp_path / f"report.{fmt}"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "report", ".", "--format", fmt, "--output", str(out)])
    assert cli.main() == 0, capsys.readouterr()
    text = out.read_text(encoding="utf-8")
    if fmt == "json":
        data = json.loads(text)
        assert {entry["file"] for entry in data["files"]} == set(FILES)
        assert data["summary"]["total_files"] == 2
    elif fmt == "markdown":
        assert f"- **Language**: {language}" in text
    else:
        assert f"<strong>Language</strong>: {language}" in text
    for rel in FILES:
        assert rel in text, rel
