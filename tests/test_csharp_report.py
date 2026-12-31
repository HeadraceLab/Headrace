"""headrace report for C# projects: every format lists the .cs files and the project language, detected from a root
*.csproj, from a *.sln that names one, and from a *.csproj below the root, as for Java and Kotlin
(test_jvm_report.test_report_formats_for_a_jvm_project)."""
import json
import sys

import pytest

from headrace import cli

CSPROJ = '<Project Sdk="Microsoft.NET.Sdk">\n</Project>\n'
SLN = ('Microsoft Visual Studio Solution File, Format Version 12.00\r\n'
       'Project("{FAE04EC0-301F-11D3-BF4B-00C04F79EFBC}") = "App", "src\\App\\App.csproj", "{1}"\r\nEndProject\r\n')
FILES = {
    "src/App/Services/OrderService.cs": ("namespace App.Services;\n\npublic class OrderService\n{\n"
                                         "    public int Run(int x) => x * 2;\n}\n"),
    "src/App/Models/Order.cs": ("namespace App.Models\n{\n    public record Order(int Id)\n    {\n"
                                "        public int Twice() { return Id * 2; }\n    }\n}\n"),
}
MARKERS = {
    "csproj": {"App.csproj": CSPROJ},
    "sln": {"App.sln": SLN, "src/App/App.csproj": CSPROJ},
    "below": {"src/App/App.csproj": CSPROJ},
}


@pytest.mark.parametrize("markers", sorted(MARKERS))
@pytest.mark.parametrize("fmt", ["markdown", "json", "html"])
def test_report_formats_for_a_csharp_project(tmp_path, monkeypatch, capsys, markers, fmt):
    for rel, text in {**MARKERS[markers], **FILES}.items():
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
        assert "- **Language**: csharp" in text
    else:
        assert "<strong>Language</strong>: csharp" in text
    for rel in FILES:
        assert rel in text, rel
